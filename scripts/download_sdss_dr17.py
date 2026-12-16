#!/usr/bin/env python3
"""Download SDSS DR17 single-fibre spectra, ugriz model and cModel fluxes and WISE forced
photometry of clean passive galaxies, and count the galaxies that pass the same cuts.

Selection, DR17 CAS (column definitions from the CAS table DBColumns):
- SpecObj (science-primary spectra) with SURVEY = 'sdss': the SDSS-I/II spectrographs,
  3 arcsec fibres, 3800-9200 A, R = 1500 at 3800 A to 2500 at 9000 A
  (https://www.sdss4.org/dr17/spectro/spectro_basics/).
- CLASS = 'GALAXY' and ZWARNING = 0 ("0 means all is well").
- 0.02 <= z < 0.30: [O II] 3727 inside the 3800 A blue limit.
- velDisp > 100 km/s and velDispErr > 0: smaller dispersions are below the resolution
  limit, and a negative error marks a fit at the edge of the template grid
  (https://www.sdss4.org/dr17/algorithms/redshifts/).
- MPA-JHU galSpecInfo RELIABLE = 1 (https://www.sdss4.org/dr17/spectro/galaxy_mpajhu/).
- Passive, with the emission cuts of the LEGA-C production selection
  (scripts/run_ceridwen_vast_multi_gpu.py): [O II] 3726+3729 EW > -5 A and no 3 sigma
  [O II] or [O III] 5007 line; MPA-JHU galSpecLine EWs, emission negative. No 3 sigma
  H-alpha line replaces the LEGA-C rest-frame NUV-r, r-J colour cut, which the CAS
  does not carry for every galaxy.
- PhotoObj CLEAN = 1 for the bestObjID photometric match; wiseForcedTarget
  HAS_WISE_PHOT = 1 with W1 and W2 detected at S/N > 5.
- Per redshift bin (Z_EDGES), the --per-bin spectra with the highest median r-band
  S/N per pixel (snMedian_r).
- --sigma250, a second selection with the same cuts and velDisp >= 250 km/s (the trial
  widths of the velocity-dispersion fit are 100 to 850 km/s, same page), in bins of 0.05
  from z = 0.05, without the spectra of targets.csv.

Output in data/raw/sdss_dr17/: counts.csv (galaxies passing the cuts per bin),
targets.csv (CAS rows of the selected spectra) and spectra/spec-PLATE-MJD-FIBER.fits
(spec-lite files, https://dr17.sdss.org/sas/dr17/sdss/spectro/redux/<run2d>/spectra/lite/).
--sigma250 writes counts_sigma250.csv and targets_sigma250.csv.
--hunt retrieves only the SDSS and WISE photometry of the GAMA matches.
It applies the same photometric quality cuts without selecting galaxies by
age, emission or spectral signal-to-noise a second time.
--populations matches published FIREFLY and Gallazzi measurements by
plate, MJD and fibre for the SDSS and GAMA samples in the clock viewer.
--apertures matches DR17 imaging to the same samples by bestObjID.
--control takes the next 250 objects by r signal-to-noise per 0.01 of
redshift, excluding all previous SDSS targets and GAMA matches. control.csv
is separate from the targets*.csv inputs of the photometric fitter.
--control-populations retrieves FIREFLY fits for control.csv.
--control-repeats retrieves other SDSS exposures matched to control.csv by bestObjID.
--random-control keeps the same redshift quotas as --control, ranking the
eligible imaging IDs by a seeded hash. The two samples can overlap.
--control-imaging records fibre ratios above one and differences between
the position and flux matches across both selections.

Running this twice downloads nothing the second time.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import http.client
import io
import math
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW = PROJECT_ROOT / "data/raw/sdss_dr17"
SAS = "https://dr17.sdss.org/sas/dr17/sdss/spectro/redux"
CAS = "https://skyserver.sdss.org/dr17/SkyServerWS/SearchTools/SqlSearch"
Z_EDGES = (0.02, 0.10, 0.15, 0.20, 0.25, 0.30)
COLUMNS = ", ".join([
    "s.specObjID", "s.bestObjID", "s.plate", "s.mjd", "s.fiberID", "s.run2d", "s.ra", "s.dec",
    "s.z", "s.zErr", "s.velDisp", "s.velDispErr", "s.snMedian_r",
    *(f"p.cModelFlux_{b}, p.cModelFluxIvar_{b}, p.modelFlux_{b}, p.modelFluxIvar_{b}, p.extinction_{b}"
      for b in "ugriz"),
    "w.w1_nanomaggies", "w.w1_nanomaggies_ivar", "w.w2_nanomaggies", "w.w2_nanomaggies_ivar",
    "w.treated_as_pointsource",
    "l.oii_3726_eqw", "l.oii_3729_eqw", "l.oiii_5007_eqw", "l.oiii_5007_eqw_err",
    "l.h_alpha_eqw", "l.h_alpha_eqw_err",
])
FROM_WHERE = """
FROM SpecObj s
JOIN PhotoObj p ON p.objID = s.bestObjID
JOIN wiseForcedTarget w ON w.objID = s.bestObjID
JOIN galSpecInfo g ON g.specObjID = s.specObjID
JOIN galSpecLine l ON l.specObjID = s.specObjID
WHERE s.survey = 'sdss' AND s.class = 'GALAXY' AND s.zWarning = 0
  AND s.velDisp > 100 AND s.velDispErr > 0
  AND g.reliable = 1 AND p.clean = 1 AND w.has_wise_phot = 1
  AND w.w1_nanomaggies * SQRT(w.w1_nanomaggies_ivar) > 5
  AND w.w2_nanomaggies * SQRT(w.w2_nanomaggies_ivar) > 5
  AND l.oii_3726_eqw + l.oii_3729_eqw > -5
  AND ABS(l.oii_3726_eqw + l.oii_3729_eqw) < 3 * SQRT(SQUARE(l.oii_3726_eqw_err) + SQUARE(l.oii_3729_eqw_err))
  AND ABS(l.oiii_5007_eqw) < 3 * l.oiii_5007_eqw_err
  AND ABS(l.h_alpha_eqw) < 3 * l.h_alpha_eqw_err
"""


def fetch(url: str, path: Path) -> None:
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    with urllib.request.urlopen(url, timeout=600) as response, partial.open("wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)
    partial.rename(path)


def cas(query: str) -> list[dict]:
    url = CAS + "?" + urllib.parse.urlencode({"cmd": query, "format": "csv"})
    text = urllib.request.urlopen(url, timeout=600).read().decode()
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    return list(csv.DictReader(io.StringIO("\n".join(lines))))


def write_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def hunt_photometry() -> None:
    root = RAW.parent / "gama_hunt2026"
    output = root / "sdss_photometry.csv"
    if output.exists():
        return
    with (root / "targets.csv").open() as table:
        targets = {row["sdss_specObjID"]: row["CATAID"] for row in csv.DictReader(table)}
    columns = ", ".join([
        "s.specObjID", "s.bestObjID",
        *(f"p.modelFlux_{b}, p.modelFluxIvar_{b}, p.extinction_{b}" for b in "ugriz"),
        "w.w1_nanomaggies", "w.w1_nanomaggies_ivar", "w.w2_nanomaggies", "w.w2_nanomaggies_ivar",
    ])
    ids = list(targets)
    rows = []
    for i in range(0, len(ids), 40):
        batch = ", ".join(str(int(key)) for key in ids[i:i + 40])
        matches = cas(f"""SELECT {columns} FROM SpecObj s
            JOIN PhotoObj p ON p.objID = s.bestObjID
            JOIN wiseForcedTarget w ON w.objID = s.bestObjID
            WHERE s.specObjID IN ({batch}) AND p.clean = 1 AND w.has_wise_phot = 1
            AND w.w1_nanomaggies * SQRT(w.w1_nanomaggies_ivar) > 5
            AND w.w2_nanomaggies * SQRT(w.w2_nanomaggies_ivar) > 5""")
        rows.extend(dict(CATAID=targets[row["specObjID"]], **row) for row in matches)
    write_csv(sorted(rows, key=lambda row: int(row["CATAID"])), output)


FIREFLY_COLUMNS = ["PLATE", "MJD", "FIBERID", "Z_NOQSO", "CLASS_NOQSO"] + [
    f"Chabrier_{lib}_{field}_massW" for lib in ("MILES", "ELODIE") for field in ("age", "metallicity")
]


def firefly(rows: list[dict]) -> dict:
    """DR16 v1_1_1, served in DR17 CAS. Comparat et al. (2017), appendix on the catalogue units."""
    result = {}
    for entry in rows:
        key = tuple(int(entry[k]) for k in ("PLATE", "MJD", "FIBERID"))
        if entry["CLASS_NOQSO"] != "GALAXY":
            continue
        values = {"z_firefly": float(entry["Z_NOQSO"])}
        for library in ("MILES", "ELODIE"):
            age = float(entry[f"Chabrier_{library}_age_massW"])
            z = float(entry[f"Chabrier_{library}_metallicity_massW"])
            if age > 0 and z > 0:
                values[f"{library}_age_gyr"] = age / 1e9
                values[f"{library}_log_z_solar"] = math.log10(z)
        result[key] = values
    return result


def gallazzi(lines, keys: set, *, age: bool) -> dict:
    """DR4 column six, https://wwwmpa.mpa-garching.mpg.de/SDSS/DR4/Data/stellarmet.html."""
    values = {}
    for line in lines:
        fields = line.split()
        key = tuple(map(int, fields[:3]))
        if key in keys:
            median = float(fields[5])
            if median != -99:
                values[key] = 10 ** (median - 9) if age else median - math.log10(0.02)
    return values


def aperture_matches() -> None:
    """Store measured aperture fluxes and sizes separately from the photometry used for fitting."""
    result = PROJECT_ROOT / "results/chronometer-results/SDSS-apertures.csv"
    if result.exists():
        return
    with (PROJECT_ROOT / "results/sdss-500-prep-2026-11-26/sample.csv").open() as handle:
        sdss = {r["target"]: r["objid"] for r in csv.DictReader(handle)}
    plates = {k: k.split("-")[0] for k in sdss}
    with (PROJECT_ROOT / "data/raw/gama_hunt2026/targets.csv").open() as handle:
        gama = {}
        for r in csv.DictReader(handle):
            target = "hunt-" + r["CATAID"]
            gama[target] = r["sdss_bestObjID"]
            plates[target] = r["sdss_plate"]
    columns = [f"{col}_{band}" for band in "ugriz" for col in ("fiberFlux", "fiberFluxIvar", "modelFlux")]
    columns.extend(["petroR50_r", "petroFlux_r"])
    targets = sdss | gama
    identifiers = sorted(set(targets.values()))
    photometry = {}
    for start in range(0, len(identifiers), 90):
        ids = ",".join(identifiers[start:start + 90])
        for item in cas(f"SELECT objID,{','.join(columns)} FROM PhotoObjAll WHERE objID IN ({ids})"):
            photometry[item["objID"]] = item
    shared = set(sdss.values()) & set(gama.values())
    rows = [dict(target=target, plate=plates[target], shared=int(key in shared), **photometry[key])
            for target, key in sorted(targets.items())]
    write_csv(rows, result)
    print(result)


def population_matches() -> None:
    """One record per target. The same observed spectrum can occur in both samples."""
    result = PROJECT_ROOT / "results/chronometer-results/SDSS-literature.csv"
    if result.exists():
        return
    with (PROJECT_ROOT / "results/sdss-500-prep-2026-11-26/sample.csv").open() as handle:
        lookup = {r["target"]: tuple(map(int, r["target"].split("-"))) for r in csv.DictReader(handle)}
    with (PROJECT_ROOT / "data/processed/gama_dr4/hunt_summary.csv").open() as handle:
        hunt = {r["target"] for r in csv.DictReader(handle)}
    with (PROJECT_ROOT / "data/raw/gama_hunt2026/targets.csv").open() as handle:
        for r in csv.DictReader(handle):
            target = "hunt-" + r["CATAID"]
            if target in hunt:
                lookup[target] = tuple(int(r[f"sdss_{k}"]) for k in ("plate", "mjd", "fiberID"))
    keys = sorted(set(lookup.values()))
    # The official DR16 release warns that SPECOBJID is corrupted.
    # https://www.sdss4.org/dr17/spectro/eboss-firefly-value-added-catalog/
    ff = {}
    for first in range(0, len(keys), 65):
        subset = keys[first:first + 65]
        where = " OR ".join(f"(PLATE={p} and MJD={m} and FIBERID={f})" for p, m, f in subset)
        ff.update(firefly(cas(f"SELECT {','.join(FIREFLY_COLUMNS)} FROM sdssEbossFirefly WHERE {where}")))
    base = "https://wwwmpa.mpa-garching.mpg.de/SDSS/DR4/Data/Gallazzi/"
    dr4 = {}
    for k, filename in [("r_age_gyr", "all_stat_age.dat.gz"), ("log_z_solar", "all_stat_z_log.dat.gz")]:
        with urllib.request.urlopen(base + filename, timeout=180) as response, gzip.GzipFile(fileobj=response) as handle:
            dr4[k] = gallazzi(handle, set(keys), age=k == "r_age_gyr")
    rows = []
    for target, key in sorted(lookup.items()):
        p, m, f = key
        rows.append({"target": target, "plate": p, "mjd": m, "fibre": f,
                     **{k: ff.get(key, {}).get(k) for k in ("z_firefly", "MILES_age_gyr", "MILES_log_z_solar",
                                                           "ELODIE_age_gyr", "ELODIE_log_z_solar")},
                     **{"dr4_" + k: v.get(key) for k, v in dr4.items()}})
    result.parent.mkdir(parents=True, exist_ok=True)
    write_csv(rows, result)
    print(result)


# Follow the 501-object selection independently of any age measurement.
CONTROL_COLUMNS = ", ".join([
    "s.specObjID", "s.bestObjID", "s.plate", "s.mjd", "s.fiberID", "s.run2d",
    "s.ra", "s.dec", "s.z", "s.zErr", "s.velDisp", "s.velDispErr", "s.snMedian_r",
    "p.fiberFlux_r", "p.modelFlux_r", "p.extinction_r", "p.petroR50_r",
    "l.oii_3726_eqw", "l.oii_3729_eqw", "l.oii_3726_eqw_err", "l.oii_3729_eqw_err",
    "l.oiii_5007_eqw", "l.oiii_5007_eqw_err", "l.h_alpha_eqw", "l.h_alpha_eqw_err",
])


def control_selection(candidates, excluded, per_bin=250, *, randomized=False):
    """Keep one observation per object, then rank objects within each redshift interval."""
    used = set(excluded)
    eligible = []
    for row in sorted(candidates, key=lambda r: (-float(r["snMedian_r"]), int(r["specObjID"]))):
        if row["bestObjID"] not in used:
            used.add(row["bestObjID"])
            eligible.append(row)
    if randomized:
        eligible.sort(key=lambda r: hashlib.sha256(f"20261216:{r['bestObjID']}".encode()).digest())
    counts = dict.fromkeys(range(5, 30), 0)
    chosen = []
    for row in eligible:
        k = int(Decimal(row["z"]) * 100)
        if counts[k] < per_bin:
            chosen.append(row)
            counts[k] += 1
    return sorted(chosen, key=lambda r: (float(r["z"]), int(r["specObjID"])))


def control_rows(*, randomized=False):
    """Exclude previously selected galaxies even if they have new plate IDs."""
    used = set()
    for path in ("targets.csv", "targets_sigma250.csv", "targets_sigma250_new.csv"):
        with (RAW / path).open() as f:
            used.update(r["bestObjID"] for r in csv.DictReader(f))
    with (RAW.parent / "gama_hunt2026/targets.csv").open() as f:
        used.update(r["sdss_bestObjID"] for r in csv.DictReader(f))
    candidates = []
    for start in range(5, 30, 5):
        query = (f"SELECT {CONTROL_COLUMNS} {FROM_WHERE} AND s.velDisp BETWEEN 250 AND 420 "
                 f"AND s.z >= {start / 100:.2f} AND s.z < {(start + 5) / 100:.2f}")
        rows = retry_sdss(cas, query)
        print(f"DR17 bin {start / 100:.2f} to {(start + 5) / 100:.2f} · {len(rows)} candidates", flush=True)
        candidates.extend(rows)
    return control_selection(candidates, used, randomized=randomized)


def retry_sdss(fn, *args):
    """SkyServer and SAS occasionally close the connection before a response."""
    for pause in (5, 15, 30, 60):
        try:
            return fn(*args)
        except (OSError, http.client.HTTPException) as exc:
            print(f"SDSS · {exc} · retry in {pause} s", flush=True)
            time.sleep(pause)
    return fn(*args)


def control_firefly():
    """The DR16 catalogue requires the observing coordinates for a unique match."""
    output = RAW / "control_firefly.csv"
    if output.exists():
        return
    with (RAW / "control.csv").open() as f:
        redshifts = {tuple(int(r[k]) for k in ("plate", "mjd", "fiberID")): r["z"] for r in csv.DictReader(f)}
    join = "JOIN sdssEbossFirefly f ON f.PLATE=s.plate AND f.MJD=s.mjd AND f.FIBERID=s.fiberID"
    columns = ",".join("f." + k for k in FIREFLY_COLUMNS)
    source = FROM_WHERE.replace("WHERE s.survey", join + " WHERE s.survey")
    matches = {}
    for start in range(5, 30, 5):
        query = (f"SELECT {columns} {source} AND s.velDisp BETWEEN 250 AND 420 "
                 f"AND s.z >= {start / 100:.2f} AND s.z < {(start + 5) / 100:.2f}")
        matches.update(firefly(retry_sdss(cas, query)))
    fields = ("z_firefly", "MILES_age_gyr", "MILES_log_z_solar", "ELODIE_age_gyr", "ELODIE_log_z_solar")
    rows = []
    for key in sorted(redshifts.keys() & matches.keys()):
        p, m, f = key
        rows.append(dict(target=f"{p:04d}-{m}-{f:04d}", z=redshifts[key],
                         **{k: matches[key].get(k) for k in fields}))
    write_csv(rows, output)


def control_imaging():
    """Flag the original position matches without substituting a different imaging object."""
    output = RAW / "control_flags.csv"
    if output.is_file():
        return
    selected = set()
    for sample in ("control.csv", "control_random.csv"):
        with (RAW / sample).open() as source:
            selected.update(r["specObjID"] for r in csv.DictReader(source))
    fields = ("s.specObjID,s.bestObjID,s.fluxObjID,p.parentID,p.type AS imageType,"
              "par.nChild AS siblings,p.fiberFlux_r,p.modelFlux_r")
    joined = FROM_WHERE.replace("WHERE s.survey", "LEFT JOIN PhotoObjAll par ON p.parentID=par.objID WHERE s.survey")
    rows = []
    for start in range(5, 30, 5):
        query = (f"SELECT {fields} {joined} AND s.velDisp BETWEEN 250 AND 420 "
                 f"AND s.z >= {start / 100:.2f} AND s.z < {(start + 5) / 100:.2f} "
                 "AND (s.bestObjID <> s.fluxObjID OR p.fiberFlux_r > p.modelFlux_r)")
        rows.extend(r for r in retry_sdss(cas, query) if r["specObjID"] in selected)
    write_csv(sorted(rows, key=lambda r: int(r["specObjID"])), output)
    print(f"{len(rows)} imaging flags in {output}")


def control_repeat_rows(targets):
    """Raw secondary spectra and the FIREFLY results for these same observations."""
    keep = {r["bestObjID"] for r in targets}
    fields = ",".join("f." + k for k in FIREFLY_COLUMNS[3:])
    cols = ("v.plate,v.mjd,v.fiberID,v.bestObjID,v.run2d,v.snMedian_r,v.snMedian,v.z,v.velDisp,"
            "v.zWarning,v.sciencePrimary,v.specObjID," + fields)
    joined = ("JOIN SpecObjAll v ON v.bestObjID=s.bestObjID LEFT JOIN sdssEbossFirefly f "
              "ON f.PLATE=v.plate AND f.MJD=v.mjd AND f.FIBERID=v.fiberID")
    source = FROM_WHERE.replace("WHERE s.survey", joined + " WHERE s.survey")
    visits = []
    for start in range(5, 30, 5):
        query = (f"SELECT {cols} {source} AND s.velDisp BETWEEN 250 AND 420 "
                 f"AND s.z >= {start / 100:.2f} AND s.z < {(start + 5) / 100:.2f} "
                 "AND v.sciencePrimary=0 AND v.survey='sdss' AND v.zWarning=0 AND v.class='GALAXY'")
        visits.extend(r for r in retry_sdss(cas, query) if r["bestObjID"] in keep)
    return sorted(visits, key=lambda r: int(r["specObjID"]))


def fetch_control(row, repeats=False):
    plate = f"{int(row['plate']):04d}"
    name = f"spec-{plate}-{row['mjd']}-{int(row['fiberID']):04d}.fits"
    root = "https://data.sdss.org/sas/dr17/sdss/spectro/redux"
    directory = RAW / "control"
    if repeats:
        directory = directory / "repeats"
    retry_sdss(fetch, f"{root}/{row['run2d']}/spectra/lite/{plate}/{name}", directory / name)


def control_sample(repeats=False, randomized=False):
    output = RAW / ("control_random.csv" if randomized else "control.csv")
    if not output.exists():
        write_csv(control_rows(randomized=randomized), output)
    with output.open() as f:
        rows = list(csv.DictReader(f))
    if repeats:
        secondary = RAW / "control_repeats.csv"
        if not secondary.exists():
            write_csv(control_repeat_rows(rows), secondary)
        with secondary.open() as f:
            rows = list(csv.DictReader(f))
    with ThreadPoolExecutor(max_workers=2 if repeats else 4) as pool:
        for i, _ in enumerate(pool.map(fetch_control, rows, [repeats] * len(rows)), start=1):
            if i % 50 == 0 or i == len(rows):
                print(f"SDSS control spectra {i}/{len(rows)}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--per-bin", type=int, default=2, help="spectra per redshift bin")
    parser.add_argument("--sigma250", action="store_true",
                        help="velDisp >= 250 km/s, z from 0.05, without the spectra of targets.csv")
    parser.add_argument("--hunt", action="store_true", help="photometry for the GAMA chronometer matches")
    parser.add_argument("--populations", action="store_true", help="match literature ages and metallicities")
    parser.add_argument("--apertures", action="store_true", help="match SDSS aperture fluxes and sizes")
    parser.add_argument("--control", action="store_true", help="independent SDSS spectra for the gradient test")
    parser.add_argument("--control-populations", action="store_true", help="FIREFLY matches to control.csv")
    parser.add_argument("--control-repeats", action="store_true", help="secondary spectra and FIREFLY matches")
    parser.add_argument("--random-control", action="store_true", help="same DR17 quotas, random imaging IDs")
    parser.add_argument("--control-imaging", action="store_true", help="flags for both DR17 imaging matches")
    args = parser.parse_args()
    if args.control_imaging:
        control_imaging()
        return
    if args.random_control:
        control_sample(randomized=True)
        return
    if args.control_populations:
        control_firefly()
        return
    if args.control or args.control_repeats:
        control_sample(repeats=args.control_repeats)
        return
    if args.apertures:
        aperture_matches()
        return
    if args.populations:
        population_matches()
        return
    if args.hunt:
        hunt_photometry()
        return

    edges, cut, suffix = Z_EDGES, "", ""
    if args.sigma250:
        with (RAW / "targets.csv").open() as first:
            selected = ", ".join(row["specObjID"] for row in csv.DictReader(first))
        edges, suffix = (0.05, *Z_EDGES[1:]), "_sigma250"
        cut = f"AND s.velDisp >= 250 AND s.specObjID NOT IN ({selected}) "
    counts, targets = [], []
    for low, high in pairwise(edges):
        z_cut = f"{cut}AND s.z >= {low} AND s.z < {high}"
        counts.append({"z_low": low, "z_high": high,
                       "galaxies": int(cas(f"SELECT COUNT(*) AS n {FROM_WHERE} {z_cut}")[0]["n"])})
        targets += cas(f"SELECT TOP {args.per_bin} {COLUMNS} {FROM_WHERE} {z_cut} ORDER BY s.snMedian_r DESC")
        print(counts[-1], flush=True)
    write_csv(counts, RAW / f"counts{suffix}.csv")
    write_csv(targets, RAW / f"targets{suffix}.csv")
    for row in targets:
        plate, mjd, fiber = int(row["plate"]), int(row["mjd"]), int(row["fiberID"])
        name = f"spec-{plate:04d}-{mjd}-{fiber:04d}.fits"
        fetch(f"{SAS}/{row['run2d']}/spectra/lite/{plate:04d}/{name}", RAW / "spectra" / name)
        print(f"{name} z={float(row['z']):.3f} S/N_r={float(row['snMedian_r']):.1f}", flush=True)


if __name__ == "__main__":
    main()
