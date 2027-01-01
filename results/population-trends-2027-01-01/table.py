"""One row per galaxy from the stored fits: medians, errors and joint draws of age, history, abundances and dust. No new fits.

    nice -n 5 ceridwen/.venv/bin/python results/population-trends-2027-01-01/table.py main   (and: checks)

Arms: the accepted sample of each survey, then other fits of the same galaxies used as checks.
Writes main.csv and checks.csv (weighted medians and half 16-84 % widths), main.npz and checks.npz (400 joint equal-weight draws per galaxy).
tXX is the lookback time from the galaxy [Gyr] when XX % of the stars had formed; span = t20 - t80.
feh is log10 of the formed-mass-weighted metallicity of the grid, which is [Fe/H]; zh = feh + 0.94 afe (Thomas et al. 2003, eq. 4).
_p2 and _p5: medians with the star formation history prior width at 0.2 and 0.5 dex in place of 0.3 (reweighted samples).
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = ROOT / "results"
sys.path[:0] = [str(R / "sandro-deck-2026-12-23"), str(R / "survey-systematics-2026-12-26")]
from inputs import key, pixel_sn  # noqa: E402
from prior_width import log_prior  # noqa: E402

NAMES = ["age", "t20", "t50", "t80", "t90", "span", "young", "old", "afe", "feh", "zh", "cfe", "nfe", "tau", "sigma_fit", "logmass"]


def quantile(x, w, q):
    i = np.argsort(x)
    c = np.cumsum(w[i])
    return np.interp(q, (c - w[i] / 2) / c[-1], x[i])


def crossing(younger, edges, level):
    i = np.clip((younger <= level).sum(1), 1, len(edges) - 1)
    a, b = np.take_along_axis(younger, i[:, None] - 1, 1)[:, 0], np.take_along_axis(younger, i[:, None], 1)[:, 0]
    return edges[i - 1] + (level - a) / (b - a) * (edges[i] - edges[i - 1])


def read(job):
    arm, target, folder = job
    with h5py.File(folder / "ceridwen_result.h5") as h:
        s = {k: h[f"samples/{k}"][:] for k in ("log_weights", "logsfr_ratios", "afe", "cfe", "nfe", "logzsol", "diffuse_tau_noll", "sigma_smooth", "logmass") if f"samples/{k}" in h}
        edges = h["model/sfh_times_yr"][:] / 1e9
        o = h["obs/spectrum"]
        m = o["mask"][:].astype(bool)
        z = float(h["model"].attrs["zred"])
        wave = o["wavelength"][:][m] / (1 + z)
        order = int(h["model"].attrs["calibration_order"])
    lw = s["log_weights"] - s["log_weights"].max()
    keep = lw > -16
    lw, r = lw[keep], s["logsfr_ratios"][keep]
    rate = 10 ** -np.concatenate([np.zeros((len(r), 1)), np.cumsum(r, 1)], 1)
    if rate.shape[1] == len(edges):  # the mocks of November keep rates at the bin edges
        rate = (rate[:, 1:] + rate[:, :-1]) / 2
    mass = rate * np.diff(edges)
    mass /= mass.sum(1, keepdims=True)
    v = {"age": mass @ ((edges[1:] + edges[:-1]) / 2)}
    younger = np.concatenate([np.zeros((len(r), 1)), np.cumsum(mass, 1)], 1)
    for p in (20, 50, 80, 90):  # XX % formed: 1 - XX % of the stars are younger
        v[f"t{p}"] = crossing(younger, edges, 1 - p / 100)
    v["span"] = v["t20"] - v["t80"]
    v["young"] = np.array([np.interp(1, edges, y) for y in younger])
    v["old"] = mass[:, -1]
    one = lambda k: s[k][keep].reshape(len(r)) if k in s else np.zeros(len(r))  # noqa: E731
    v |= {"afe": one("afe"), "feh": one("logzsol"), "cfe": one("cfe"), "nfe": one("nfe"), "tau": one("diffuse_tau_noll"),
          "sigma_fit": one("sigma_smooth"), "logmass": one("logmass")}
    v["zh"] = v["feh"] + .94 * v["afe"]
    w = np.exp(lw)
    row = {"arm": arm, "target": target, "z": z, "order": order, "sn": pixel_sn(folder), "rest_first": wave.min(), "rest_last": wave.max(),
           "ess": w.sum() ** 2 / (w ** 2).sum(), "folder": str(folder.relative_to(ROOT))}
    base = log_prior(r, .3)
    wide = {}
    for tag, width in (("_p2", .2), ("_p5", .5)):
        q = lw + log_prior(r, width) - base
        wide[tag] = np.exp(q - q.max())
        row["ess" + tag] = wide[tag].sum() ** 2 / (wide[tag] ** 2).sum()
    for k in NAMES:
        lo, mid, hi = quantile(v[k], w, [.16, .5, .84])
        row |= {k: mid, k + "_err": (hi - lo) / 2}
        if k in ("age", "t50", "t90", "span", "afe", "feh", "zh", "cfe", "nfe"):
            row |= {k + tag: quantile(v[k], x, .5) for tag, x in wide.items()}
    with h5py.File(folder / "ceridwen_derived_outputs.h5") as h:
        d = h["diagnostics"].attrs
        row |= {"passed": str(d["passed"]), "phot_chi2": float(d["photometry_chi2"]), "phot_n": int(d["photometry_ndof"]),
                "spec_chi2": float(d["spectrum_chi2"]), "spec_n": int(d["spectrum_ndof"]), "photometry_source": str(h.attrs.get("photometry_source", ""))}
    pick = np.random.default_rng(20270101).choice(len(w), 400, p=w / w.sum())
    return row, np.column_stack([v[k][pick] for k in NAMES]).astype("f4")


def jobs():
    out = []
    c = pd.read_csv(R / "legac-order6-2026-12-28/comparison.csv")
    out += [("legac", t, ROOT / f) for t, f in zip(c.target, c.folder6)]
    out += [("legac_order10", t, ROOT / f) for t, f in zip(c.target, c.folder10)]
    for arm in ("sdss", "gama", "jwst"):
        g = pd.read_csv(R / f"fit-review-2026-12-24/{arm}/galaxies.csv")
        out += [(arm, key(t), ROOT / f) for t, f in zip(g.target, g.folder)]
    g = pd.read_csv(R / "desi-full-2026-12-26/ages.csv", dtype={"target": str})
    out += [("desi", key(t), ROOT / f) for t, f in zip(g.target, g.folder)]
    for arm, patterns in {
        "legac_wide": ["legac-wide-clock/part*/run/fits/wide15", "legac-wide-clock/pilot/run/fits/wide15"],
        "sdss_50": ["sdss-mask-nad-2026-11-24/run/fits/age15_nad"],
        "sdss_50_no_carbon": ["sdss-carbon-mask-15gyr-2026-11-25/part-*/run/fits/age15_nad_carbon"],
        "sdss_50_narrow": ["sdss-50-2026-11-24/run/fits/sdss"],
        "sdss_50_planck": ["sdss-wide-range-2026-11-24/run/fits/planck18"],
        "desi_long": ["desi-long-range-2026-12-29/proof/run/fits/desi_cn_free_age15_long", "desi-long-range-2026-12-29/long-*/run/fits/desi_cn_free_age15_long"],
        "gama_no_nuv": ["gama-hunt-clock/nouv*/run/fits/nouv"],
        "legac_mock_cn": ["mock-chronometer-cn-free-2026-11-16/runs/*/fits/mock_cn_free_w"],
    }.items():
        found = {}
        for p in patterns:
            for f in sorted(R.glob(p + "/*/ceridwen_result.h5")):
                name = f.parent.name.split("-", 1)[1] if arm.startswith("legac") else key(f.parent.name)
                found[name] = f.parent
        out += [(arm, t, f) for t, f in found.items()]
    return [j for j in out if (j[2] / "ceridwen_result.h5").exists() and (j[2] / "ceridwen_derived_outputs.h5").exists()]


if __name__ == "__main__":
    part = sys.argv[1]  # main or checks
    todo = [j for j in jobs() if (j[0] in ("legac", "sdss", "gama", "jwst", "desi")) == (part == "main")]
    print(pd.Series([j[0] for j in todo]).value_counts().to_string(), flush=True)
    with ProcessPoolExecutor(4) as pool:
        got = list(pool.map(read, todo, chunksize=8))
    t = pd.DataFrame([g[0] for g in got])
    t.to_csv(HERE / f"{part}.csv", index=False, float_format="%.6g")
    np.savez_compressed(HERE / f"{part}.npz", names=NAMES, draws=np.stack([g[1] for g in got]))
    print(t.groupby("arm")[["z", "sn", "age", "afe", "feh", "cfe", "nfe", "order", "ess", "rest_first", "rest_last"]].median().round(2).to_string())
