"""Trends of the fitted populations with velocity dispersion and redshift inside each survey. No new fits.

    ceridwen/.venv/bin/python results/population-trends-2027-01-01/trends.py

y = a + b log10(sigma / 200) + c z + d log10(S/N), one line per survey and quantity; errors from resampling galaxies.
b is the change per dex of sigma. Partial Spearman correlation at fixed z and S/N beside it.
Writes sample.csv (main.csv with dispersion, mass, fibre and eye verdicts) and trends.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = ROOT / "results"
Y = ["age", "t50", "t90", "span", "afe", "feh", "zh", "cfe", "nfe", "tau"]


def key(t):
    import sys
    sys.path[:0] = [str(R / "survey-systematics-2026-12-26"), str(R / "sandro-deck-2026-12-23")]
    from inputs import key as k
    return k(t)


def load():
    t = pd.read_csv(HERE / "main.csv", dtype={"target": str})
    extra = []
    for s, f in (("legac", "legac-systematics-2026-12-26"), *((s, f"survey-systematics-2026-12-26/{s}") for s in ("sdss", "gama", "jwst", "desi"))):
        g = pd.read_csv(R / f / "galaxies.csv", dtype={"target": str})
        g["arm"] = s
        if s == "jwst":  # this table holds the mass, the others its logarithm
            g["log_mass"] = np.log10(g.log_mass)
        extra.append(g[[c for c in ("arm", "target", "log_dispersion", "log_mass", "no_visible_misfit", "group") if c in g]])
    t = t.merge(pd.concat(extra), on=["arm", "target"], how="left", validate="1:1")
    look = pd.read_csv(R / "legac-order6-2026-12-28/look.csv")
    d = pd.read_csv(R / "desi-full-2026-12-26/ages.csv", dtype={"targetid": str})
    t["fibre"] = np.nan
    i = t.arm == "desi"
    t.loc[i, "fibre"] = t[i].target.map(np.log10(d.set_index("targetid").aperture_scale))
    a = pd.read_csv(R / "chronometer-results/SDSS-apertures.csv", dtype={"target": str}).drop_duplicates("target").set_index("target")
    i = t.arm.isin(["sdss"])
    t.loc[i, "fibre"] = t[i].target.map(np.log10(a.modelFlux_r / a.fiberFlux_r))
    g = pd.read_csv(ROOT / "data/raw/gama_hunt2026/targets.csv", dtype={"CATAID": str}).set_index("CATAID")
    i = t.arm == "gama"
    t.loc[i, "log_mass"] = t[i].target.map(g.logmstar + np.log10(g.fluxscale))
    t["log_sigma"] = t.log_dispersion - np.log10(200)
    t["log_sn"] = np.log10(t.sn)
    return t, look


def residual(a, c):
    c = np.column_stack([np.ones(len(a)), *c])
    return a - c @ np.linalg.lstsq(c, a, rcond=None)[0]


def fit(g, y, x, controls, n=2000):
    g = g[[y, x, *controls]].dropna()
    a = np.column_stack([np.ones(len(g)), *[g[k] - g[k].mean() for k in (x, *controls)]])
    v = g[y].to_numpy()
    b = np.linalg.lstsq(a, v, rcond=None)[0][1]
    w = np.random.default_rng(20270101).multinomial(len(g), np.full(len(g), 1 / len(g)), n).astype(float)
    boot = np.linalg.solve(np.einsum("bi,ij,ik->bjk", w, a, a, optimize=True) + 1e-12 * np.eye(a.shape[1]), (w @ (a * v[:, None]))[..., None])[:, 1, 0]
    r = {k: rankdata(g[k]) for k in g}
    rho = np.corrcoef(residual(r[y], [r[k] for k in controls]), residual(r[x], [r[k] for k in controls]))[0, 1]
    return len(g), b, boot.std(), rho


if __name__ == "__main__":
    t, look = load()
    t.to_csv(HERE / "sample.csv", index=False, float_format="%.6g")
    print(look.columns.tolist())
    print(t.groupby("arm")[["log_dispersion", "log_mass", "fibre", "no_visible_misfit", "young"]].describe(percentiles=[.16, .5, .84]).T.round(3).to_string())
    print(t.groupby("arm").passed.value_counts().to_string())
    rows = []
    for s, g in t.groupby("arm"):
        for x in ("log_sigma", "log_mass", "z"):
            if g[x].notna().sum() < 30 or g[x].std() == 0:
                continue
            for y in Y:
                c = [k for k in ("z", "log_sn", "log_sigma") if k != x and (x != "log_mass" or k != "log_sigma") and g[k].std() > 0 and g[k].notna().all()]
                rows.append((s, x, y, *fit(g, y, x, c)))
    o = pd.DataFrame(rows, columns=["survey", "x", "y", "n", "slope", "error", "rho"])
    o["signif"] = o.slope / o.error
    o.to_csv(HERE / "trends.csv", index=False, float_format="%.4g")
    for x, g in o.groupby("x"):
        print("\n", x)
        g = g.assign(text=[f"{a:+.2f}±{b:.2f} ({c:+.2f})" for a, b, c in zip(g.slope, g.error, g.rho)])
        print(g.pivot(index="y", columns="survey", values="text").reindex(Y).to_string())
