"""Download the DESI DR1 selection and spectra of the noise check into data/raw/desi_dr1/.

catalogue: massive galaxies with weak [O II] and [O III] from the DESI DR1 Stellar Mass and
Emission Line Catalog v1.0 (https://data.desi.lbl.gov/doc/releases/dr1/vac/stellar-mass-emline/),
table desi_dr1.stellar_mass_emline at Astro Data Lab, one TARGETID block per query, with the
count after each cut (steps-*.csv). Re-run to resume; finished blocks are skipped.
spectra: coadded spectra from SPARCL (https://astrosparcl.datalab.noirlab.edu), one npz per
galaxy, for the TARGETIDs in results/desi-noise-check-2026-12-21/spectra-targets.csv. Needs
sparclclient: uv run --with sparclclient python scripts/download_desi_dr1.py spectra.
resolution: SPARCL wave_sigma per pixel (Gaussian sigma in A) of the galaxies in --targets, one npz
per galaxy in resolution/. Needs sparclclient too.
dispersion: VDISP (km/s) and VDISP_IVAR of FastSpecFit v4.0
(https://data.desi.lbl.gov/doc/releases/dr1/vac/fastspecfit/) of the galaxies in --targets, in
fastspecfit-v4.0.csv. Needs numpy and astropy. --targets is a CSV with the columns targetid, survey,
program and healpix; finished galaxies are skipped.
"""
import argparse
import csv
import io
import random
import time
import urllib.parse
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/desi_dr1"
QUERY = "https://datalab.noirlab.edu/query/query"
HEADERS = {"X-DL-AuthToken": "anonymous.0.0.anon_access", "User-Agent": "python-client"}
FASTSPECFIT = "https://data.desi.lbl.gov/public/dr1/vac/dr1/fastspecfit/iron/v4.0"
TABLE = "desi_dr1.stellar_mass_emline"
BASE = "zcat_primary='t' and z>=0.05 and z<0.85 and mass_cg>3.1623e10"
OII = "(oii3726_ew+oii3729_ew)"
OII_ERR = "sqrt(oii3726_ewerr*oii3726_ewerr+oii3729_ewerr*oii3729_ewerr)"
WEAK = f"{OII}<5"
UNDETECTED = f"not ({OII}>3*{OII_ERR}) and not (oiii5007_ew>3*oiii5007_ewerr)"
PASSIVE = "sfr_cg<1e-11*mass_cg"
ROWS = f"""select targetid,survey,program,healpix,round(z::numeric,5) as z,
round(log(mass_cg::numeric),3) as logm,sfr_cg/mass_cg as ssfr,round(vd_sl::numeric,1) as vd_sl,
round(snr_med::numeric,3) as snr_med,round(dn4000::numeric,3) as dn4000,
round(flux_r::numeric,2) as flux_r,coadd_numexp
from {TABLE} where {BASE} and {WEAK} and {UNDETECTED} and """
STEPS = f"""select floor(z*20) as zbin,count(*) as mass,
sum(case when {WEAK} then 1 else 0 end) as oii_weak,
sum(case when {WEAK} and {UNDETECTED} then 1 else 0 end) as no_lines,
sum(case when {WEAK} and {UNDETECTED} and {PASSIVE} then 1 else 0 end) as low_ssfr
from {TABLE} where {BASE} and """


def query(sql, attempts=4):
    url = QUERY + "?" + urllib.parse.urlencode({"sql": sql, "ofmt": "csv", "async": "False"})
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers=HEADERS)
            text = urllib.request.urlopen(request, timeout=300).read().decode()
            if text.startswith(("targetid", "zbin")):
                return text
            error = text[:200]
        except Exception as exception:
            error = repr(exception)
        time.sleep(15 * (attempt + 1))
    raise RuntimeError(error)


def blocks():
    """TARGETID ranges in random order: blocks of 5e9, all others below and above.

    No DR1 target of this table lies between 39628560000000000 and 39632900000000000.
    """
    first, last, width = 39627000000000000, 39638000000000000, 5_000_000_000
    out = [(0, first), (last, 9 * 10**18)]
    out += [(low, low + width) for low in range(first, last, width)
            if not 39628560000000000 <= low < 39632900000000000]
    random.Random(20261221).shuffle(out)
    return out


def catalogue(workers):
    folder = RAW / "stellar_mass_emline"
    folder.mkdir(parents=True, exist_ok=True)

    def one(block):
        name = f"{block[0]}-{block[1]}.csv"
        if (folder / f"steps-{name}").exists():
            return
        where = f"targetid>={block[0]} and targetid<{block[1]}"
        try:
            rows, steps = query(ROWS + where), query(STEPS + where + " group by floor(z*20)")
        except RuntimeError as error:
            print("FAILED", block, error, flush=True)
            return
        (folder / f"rows-{name}").write_text(rows)
        (folder / f"steps-{name}").write_text(steps)
        if rows.count("\n") > 1:
            print(block[0], rows.count("\n") - 1, time.strftime("%H:%M:%S"), flush=True)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, blocks()))


def spectra():
    import numpy as np
    from sparcl.client import SparclClient

    folder = RAW / "spectra"
    folder.mkdir(parents=True, exist_ok=True)
    with open(ROOT / "results/desi-noise-check-2026-12-21/spectra-targets.csv") as handle:
        wanted = [row for row in csv.DictReader(handle)
                  if not (folder / f"{row['targetid']}.npz").exists()]
    client = SparclClient(connect_timeout=20, read_timeout=600)
    include = ["specid", "survey", "program", "redshift", "wavelength", "flux", "ivar", "mask"]

    def fetch(start):
        batch = {(int(row["targetid"]), row["survey"], row["program"]) for row in wanted[start:start + 20]}
        found = client.retrieve_by_specid(specid_list=[key[0] for key in batch], include=include,
                                          dataset_list=["DESI-DR1"], limit=200)
        for record in found.records:
            if (record.specid, record.survey, record.program) in batch:
                np.savez_compressed(folder / f"{record.specid}.npz", z=record.redshift,
                                    **{key: record[key] for key in include[4:]})
        print(start, len(found.records), flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, range(0, len(wanted), 20)))


def resolution(targets):
    import numpy as np
    from sparcl.client import SparclClient

    folder = RAW / "resolution"
    folder.mkdir(parents=True, exist_ok=True)
    wanted = [(int(row["targetid"]), row["survey"], row["program"]) for row in targets
              if not (folder / f"{row['targetid']}.npz").exists()]
    client = SparclClient(connect_timeout=20, read_timeout=600)
    for start in range(0, len(wanted), 50):
        batch = set(wanted[start:start + 50])
        found = client.retrieve_by_specid(
            specid_list=[key[0] for key in batch],
            include=["specid", "survey", "program", "wavelength", "wave_sigma"],
            dataset_list=["DESI-DR1"], limit=500)
        for record in found.records:
            if (record.specid, record.survey, record.program) in batch:
                np.savez_compressed(folder / f"{record.specid}.npz", wavelength=record.wavelength,
                                    wave_sigma=record.wave_sigma)
        print(start, len(found.records), flush=True)


def fastspecfit_row(row):
    """Read the galaxy's row of SPECPHOT, the second table of its healpix file.

    The model spectra after it are most of the file, so the download stops at the end of SPECPHOT.
    """
    from astropy.io import fits

    survey, program, pixel = row["survey"], row["program"], int(row["healpix"])
    url = (f"{FASTSPECFIT}/healpix/{survey}/{program}/{pixel // 100}/{pixel}/"
           f"fastspec-{survey}-{program}-{pixel}.fits.gz")
    unzip, data = zlib.decompressobj(wbits=31), b""
    with urllib.request.urlopen(url, timeout=100) as response:
        while b"EXTNAME = 'FASTSPEC'" not in data:
            block = response.read(1 << 18)
            if not block:
                break
            data += unzip.decompress(block)
    with fits.open(io.BytesIO(data), ignore_missing_end=True, lazy_load_hdus=True) as hdus:
        table = hdus["SPECPHOT"].data
        match = table[table["TARGETID"] == int(row["targetid"])]
        assert len(match) == 1
        return {"targetid": row["targetid"], "survey": survey, "program": program,
                "vdisp": float(match["VDISP"][0]), "vdisp_ivar": float(match["VDISP_IVAR"][0])}


def dispersion(targets, workers):
    path = RAW / "fastspecfit-v4.0.csv"
    done = {}
    if path.exists():
        with path.open() as handle:
            done = {row["targetid"]: row for row in csv.DictReader(handle)}
    with ThreadPoolExecutor(workers) as pool:
        for row in pool.map(fastspecfit_row, [t for t in targets if t["targetid"] not in done]):
            done[row["targetid"]] = row
            with path.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, ["targetid", "survey", "program", "vdisp", "vdisp_ivar"])
                writer.writeheader()
                writer.writerows(done.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["catalogue", "spectra", "resolution", "dispersion"])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--targets", type=Path, help="CSV of the galaxies for resolution and dispersion")
    args = parser.parse_args()
    if args.what in ("resolution", "dispersion"):
        with args.targets.open() as handle:
            targets = list(csv.DictReader(handle))
        resolution(targets) if args.what == "resolution" else dispersion(targets, args.workers)
    else:
        spectra() if args.what == "spectra" else catalogue(args.workers)
