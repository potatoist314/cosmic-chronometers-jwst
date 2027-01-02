"""Which Ceridwen fits are stored for each survey, and with which settings. Counts files only; runs no fits.

    nice -n 5 ceridwen/.venv/bin/python results/fit-coverage-2027-01-02/coverage.py

Reads every results/**/manifest.json and every ceridwen_result.h5 in results/ and archive/results/, puts each stored fit in
exactly one set, and writes coverage.json (read by page.py) and sets.csv (one row per set, with its runs).
Settings come from the manifest; photometry catalogue, polynomial order, fitted range and sampler come from the fit file.
"""
import csv
import json
import re
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

import h5py
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = ROOT / "results"
SURVEY = {"legac_dr3": "LEGA-C", "sdss_dr17": "SDSS", "sdss_dr17_model": "SDSS", "gama_dr4": "GAMA", "desi_dr1": "DESI",
          "jwst_ito2026": "JWST", "legac_dr2": "LEGA-C DR2", "manga_dr17": "MaNGA", "vandels_dr4": "VANDELS"}
CARBON = ["CN4150", "G4300", "Fe4383", "C4668"]
# Runs that repeat a few galaxies to test the sampler, the speed or a machine, not a modelling choice.
SOFTWARE = re.compile(r"hillclimb|speedup|gpu-bench|bench-5090|modal-smoke|colab-backend|per-fit-save|credit-robust|upstream|inner-steps|"
                      r"steps-control|rtx-|repeat700|confirm700|m1-210210|compact-image")
# LEGA-C DR2 work of September, before experiment.py wrote manifests.
EARLY = re.compile(r"dr2-quiescent|absorption-mask|calibration|fit-accuracy|refit-static|a100-feature|dust|emission|redshift-sigma|cosmos-photometry")


def read(path):
    """Settings that only the fit file states, for one stored fit."""
    with h5py.File(path) as h:
        m, s, x = h["model"].attrs, h["samples"].attrs, h["obs/spectrum"]
        rest, used = x["wavelength"][:] / (1 + float(m["zred"])), x["mask"][:].astype(bool)
        out = {"path": str(path.parent.relative_to(ROOT)), "photometry": str(m.get("photometry_source")), "z": float(m["zred"]),
               "order": int(m.get("calibration_order", -1)), "steps": int(s["num_inner_steps"]), "live": int(s["num_live"]),
               "rest": [float(rest[used].min()), float(rest[used].max())], "bands": int(h["obs/photometry/mask"][:].sum())}
    derived = path.parent / "ceridwen_derived_outputs.h5"
    with h5py.File(derived) as h:
        g = h["diagnostics"].attrs
        out["finite"] = str(g.get("passed")) == "True" and np.isfinite(float(g.get("photometry_chi2", np.nan)))
    return out


def safe_read(path):
    try:
        return read(path)
    except (KeyError, OSError, ValueError) as e:  # fits of August and September lack some of these fields
        return {"path": str(path.parent.relative_to(ROOT)), "unread": str(e)[:80]}


def cells():
    """Every requested fit of every manifest, with the stored fit that answers it (None: never finished)."""
    for manifest in sorted(RESULTS.glob("**/manifest.json")):
        if {".modal", "fits"} & set(manifest.parts):
            continue
        data = json.loads(manifest.read_text())
        for c in data.get("source", {}).get("experiment", []):
            arm = manifest.parent / "fits" / c["arm"]
            t = c["target"]
            hit = [p for p in (arm.iterdir() if arm.is_dir() else ()) if (p.name in (t, c["name"].split("/")[-1]) or p.name.endswith("-" + t))
                   and (p / "ceridwen_result.h5").exists()]
            assert len(hit) < 2, (manifest, t)
            yield {"run": str(manifest.parent.relative_to(RESULTS)), "arm": c["arm"], "target": t, "s": c["settings"],
                   "p": c.get("priors") or {}, "fit": str(hit[0].relative_to(ROOT)) if hit else None}


def galaxy(target):
    """LEGA-C spectra are M<mask>_<object>: two masks can hold one galaxy."""
    return target.split("_", 1)[1] if re.match(r"M\d+_\d+$", target) else target


def row_range(survey, s):
    """Matched-pixel tests sit in the row of their parent range; a LEGA-C spectrum ends before 7079 A, so both ways to ask for all of it are one row."""
    r = s.get("rest_range")
    if survey == "LEGA-C" and r in (None, [3604.0, 7079.3]):
        return "whole"
    return json.dumps({"[3674.0, 6738.0]": [3673.0, 6829.0], "[4030.0, 6868.0]": [3604.0, 7079.3]}.get(json.dumps(r), r))


def column(s):
    if s.get("sfh_delayed_tau_max_gyr"):
        return "burst"
    if s.get("sfh_grid_h0"):
        return "other"
    age = s.get("sfh_grid_age")
    if age is None:
        return "planck"
    return "free" if age == (5.0 if s.get("data_source") == "jwst_ito2026" else 15.0) else "other"


def label(c, f):
    """(kind, tag) of one real-galaxy fit: kind is main, test or old (a setting Liu Hao has since ruled out); tag is what differs."""
    s, arm, run = c["s"], c["arm"], c["run"].split("/")[0]
    survey, col = SURVEY[s["data_source"]], column(s)
    free = bool(s.get("abundance_response"))
    mock = s.get("mock_data") or ""
    masks = s.get("masked_absorption_features") or []
    excluded = s.get("photometry_excluded") or []
    tags = []
    if survey == "LEGA-C":
        wide = s.get("rest_range") != [4074.5, 4666.1] or "NaD" in masks
        if col == "free" and free and not wide and not mock:
            tags.append(f"order {f['order']}, " + ("COSMOS2020" if f["photometry"] == "cosmos2020_classic" else "COSMOS2025"))
        if col != "free" or not wide or not free:
            tags += [] if free else ["C, N fixed"]
        if s.get("rest_range") == [4074.5, 4666.1] and "NaD" in masks and not mock:
            tags.append("0.1 % noise floor")
        if "Mgb" in masks:
            tags.append("Mg b masked")
    if survey == "SDSS" and s["data_source"] == "sdss_dr17" and col == "free":
        tags.append("cModel photometry" + ("" if masks == ["NaD"] else ", Na D kept" if not masks else ", carbon bands masked"))
    if set(CARBON) <= set(masks) and survey == "LEGA-C":
        tags.append("carbon bands masked")
    if col == "other":
        tags.append(f"H0 = {s['sfh_grid_h0']:g}" if s.get("sfh_grid_h0") else f"bins to {s['sfh_grid_age']:g} Gyr")
    if s.get("sfh_nbins") != 14:
        tags.append(f"{s['sfh_nbins']} bins")
    if s.get("sfh_old_bins") == [3, 8]:
        tags.append("finer old bins")
    if s.get("sfh_recent_log10_fraction"):
        tags.append("plus recent stars")
    if s.get("sfh_recent_edges_gyr"):
        tags.append("recent bin edges moved")
    if (s.get("abundance_normals") or {}).get("afe"):
        tags.append("abundance priors")
    if "scale=1.0" in c["p"].get("logsfr_ratios", ""):
        tags.append("history prior 1 dex")
    if survey == "GAMA":
        tags += {"sdss_dr17_model": ["SDSS photometry"]}.get(s["data_source"], [])
        if {"Y", "J"} <= set(excluded):
            tags.append("7 bands")
        elif "NUV" in excluded:
            tags.append("no NUV")
        elif "g" in excluded:
            tags.append("no g band")
    if survey == "JWST":
        if s.get("jwst_resolving_power_scale", 1.0) != 1.0:
            tags.append("resolution × 1.3")
        if "1.6*" in c["p"].get("diffuse_tau_noll", "") or "np.log(10.0))" == c["p"].get("diffuse_tau_noll", "")[-13:]:
            tags.append("more dust allowed")
        if s.get("gas_kinematics") and col == "free":
            tags.append("separate gas redshift")
        elif s.get("stellar_redshifts") and col == "free":
            tags.append("stellar redshift")
        if f["live"] == 1500:
            tags.append("1500 live points")
    if survey == "DESI" and f["order"] != 18 and s["rest_range"][0] == 3520:
        tags.append(f"order {f['order']}")
    for pattern, text in {"/galex/|/recent-galex/": "GALEX NUV flux", "/paired_cells/": "matched pixels", "/correct(10|50)/|/signed36/": "spectrum corrected",
                          "/localpair/": "spectrum corrected", "/weights\\d/|/remaining_weights/": "S/N set to 14", "/match\\d/": "noise added to S/N 14",
                          "/noise-clock/pilot/": "spectrum perturbed", "/defects\\d/": "odd pixels masked", "/repeat-overlap/": "repeat spectra, shared pixels",
                          "/aperture/": "flux rescaled", "/tfloor\\d/": "residual added to errors", "/preferred/": "other photometry tile"}.items():
        if re.search(pattern.replace("/noise-clock/", "/sdss-noise-clock/"), mock):
            tags.append(text)
    mixed = survey == "LEGA-C" and s["photometry"] != "cosmos2020_classic" and not (tags and tags[0].endswith("COSMOS2020"))
    main = {"LEGA-C": arm == "order_auto", "SDSS": run == "sdss-500-2026-11-26", "GAMA": arm == "hunt15" and not mock,
            "DESI": run.startswith("desi-full") and f["order"] == 18, "JWST": arm == "fixed5" and not mock}.get(survey, False)
    kind = "main" if main else "old" if col in ("planck",) or s.get("sfh_grid_h0") or not free or mixed else "test"
    return kind, ", ".join(tags)


def survey_of(c):
    """The SDSS photometry fits of gama-hunt-clock are GAMA galaxies."""
    name = SURVEY.get(c["s"].get("data_source"), "LEGA-C DR2")
    return "GAMA" if c["run"].startswith("gama-hunt-clock") else name


def main():
    files = [p for base in (RESULTS, ROOT / "archive/results") for p in base.rglob("ceridwen_result.h5")]
    with Pool(6) as pool:
        fits = {f["path"]: f for f in pool.map(safe_read, files, chunksize=20)}
    sets, asked, answered, left = defaultdict(list), defaultdict(set), set(), dict(fits)
    for c in cells():
        survey, s = survey_of(c), c["s"]
        mock = s.get("mock_data") or ""
        simulated = "mocks" in mock
        f = fits.get(c["fit"])
        if f:
            left.pop(c["fit"])
        if SOFTWARE.search(c["run"]):
            key = ("software", "", "", "", "", "")
        elif simulated:
            changed = [t for t, on in (("finer old bins", s.get("sfh_old_bins") == [3, 8]), ("fewer emission lines", s.get("emission_line_subset")),
                                       ("redshift fixed", s.get("zred_half_width") == 0), ("one metallicity", s.get("metallicity_evolution") is False), ("history prior 1 dex", "scale=1.0" in c["p"].get("logsfr_ratios", "")),
                                       ("C, N fixed", not s.get("abundance_response"))) if on]
            same = not changed and column(s) == "free" and survey in ("SDSS", "GAMA", "JWST")  # every setting of the main fit
            key = ("simulated", survey, "cn" if "cn-mocks" in mock else row_range(survey, s), column(s), "main" if same else "test", ", ".join(changed))
        elif survey in ("LEGA-C DR2", "MaNGA", "VANDELS"):
            tags = ["C, N free" if s.get("abundance_response") else "C, N fixed"]
            key = ("older", survey, json.dumps(s.get("rest_range")), column(s), "old", tags[0])
        else:
            g = f or {"order": s["calibration_order"] if s["calibration_order"] != "auto" else {"DESI": 18}.get(survey), "live": s["sampler"]["num_live"],
                      "photometry": s["photometry"]}
            kind, tag = label_for(c, g, survey)
            key = ("real", survey, row_range(survey, s), column(s), kind, tag)
        request = (survey, c["arm"], json.dumps(s.get("rest_range")), column(s), re.sub(r"\\d*/[^/]*$", "", mock), c["target"])
        if f:
            sets[key].append((c, f))
            answered.add(request)
        else:
            asked[key].add(request)
    rows = []
    for key in sorted(set(sets) | set(asked)):
        members = sets[key]
        targets = {(c["s"]["mock_data"] if key[0] == "simulated" else c["target"]) for c, _ in members}
        rows.append(dict(zip(("group", "survey", "range", "column", "kind", "tag"), key)) | {
            "galaxies": len({galaxy(c["target"]) for c, _ in members}), "spectra": len(targets), "fits": len(members),
            "unfinished": len({r[-1] for r in asked[key] - answered} - {c["target"] for c, _ in members}), "order": sorted({f.get("order") for _, f in members}), "steps": sorted({f.get("steps") for _, f in members}),
            "bad": [c["target"] for c, f in members if not f.get("finite", True)],
            "runs": sorted({c["run"].split("/")[0] + ":" + c["arm"] for c, _ in members})})
    other = Counter("software" if SOFTWARE.search(p) else "early" if EARLY.search(p) else p.split("/")[1] for p in left)
    total = sum(r["fits"] for r in rows) + sum(other.values())
    assert total == len(fits), (total, len(fits))
    mains, totals = {}, {}
    for survey in ("LEGA-C", "SDSS", "GAMA", "DESI", "JWST"):
        m = [c for k, v in sets.items() if k[:2] == ("real", survey) for c, _ in v]
        totals[survey] = {"galaxies": len({galaxy(c["target"]) for c in m}), "fits": len(m)}
    spans = defaultdict(list)  # fitted rest-frame range and the order its length asks for, per row
    for k, v in sets.items():
        if k[0] in ("real", "simulated"):
            spans[f"{k[0]}|{k[1]}|{k[2]}"] += [f["rest"] for _, f in v]
    spans = {k: {"low": float(np.median([a for a, _ in v])), "high": float(np.median([b for _, b in v])), "max": max(b for _, b in v),
                 "rule": [int(np.percentile([round((b - a) / 100) for a, b in v], q)) for q in (5, 50, 95)]} for k, v in spans.items() if v}
    for key, members in sets.items():
        if key[0] != "real" or key[4] != "main":
            continue
        f = [x for _, x in members]
        s = members[0][0]["s"]
        lo, hi = np.array([x["rest"] for x in f]).T
        rule = [round((b - a) / 100) for a, b in zip(lo, hi)]
        mains[key[1]] = {"galaxies": len(f), "z": [min(x["z"] for x in f), max(x["z"] for x in f)], "rest_median": [float(np.median(lo)), float(np.median(hi))],
                         "order": sorted(Counter(x["order"] for x in f).items()), "rule": sorted(Counter(rule).items()), "steps": sorted({x["steps"] for x in f}),
                         "live": sorted({x["live"] for x in f}), "bands": [min(x["bands"] for x in f), max(x["bands"] for x in f)],
                         "photometry": sorted({x["photometry"] for x in f}), "settings": {k: v for k, v in s.items() if k not in ("stellar_redshifts", "gas_kinematics", "mock_data")},
                         "priors": members[0][0]["p"]}
    (HERE / "coverage.json").write_text(json.dumps({"stored": len(fits), "sets": rows, "no_manifest": other, "main": mains, "totals": totals, "rows": spans}, indent=1, default=int))
    with (HERE / "sets.csv").open("w", newline="") as h:
        w = csv.DictWriter(h, rows[0].keys())
        w.writeheader()
        w.writerows({k: " ".join(map(str, v)) if isinstance(v, list) else v for k, v in r.items()} for r in rows)
    for r in rows:
        print(r["group"], r["survey"], r["range"], r["column"], r["kind"], "|", r["tag"], "|", r["galaxies"], "gal", r["spectra"], "spec", r["fits"], "fits", "unf", r["unfinished"], r["order"], r["bad"], r["runs"][:3])
    print(other, total)


def label_for(c, f, survey):
    c = c | {"s": dict(c["s"])}
    if survey == "GAMA" and c["s"]["data_source"] == "sdss_dr17_model":
        kind, tag = label(c | {"s": c["s"] | {"data_source": "gama_dr4"}}, f)
        return "test", ", ".join(filter(None, ["SDSS photometry", tag]))
    return label(c, f)


if __name__ == "__main__":
    main()
