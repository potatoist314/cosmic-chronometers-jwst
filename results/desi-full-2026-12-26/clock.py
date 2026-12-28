"""DESI clock: slope of the mass weighted age against the age of the Universe, and what else changes with redshift.

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/clock.py < /dev/null

Reads review/galaxies.csv (scripts/review_fits.py over every part; part-17 is the pilot), candidates.csv and inputs.csv.
Age: posterior median of the mass weighted age. Young cut: under 10 % of the mass formed in the last 1 Gyr. Errors:
bootstrap over galaxies, 10,000 resamples, seed 20261213. Writes ages.csv, clock.csv and trends.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BINS = [.05, .15, .25, .35, .45, .55, .65, .76]

d = pd.read_csv(HERE / "review/galaxies.csv", dtype={"target": str})
d["targetid"] = d.target.str.split("-").str[0]
about = pd.read_csv(HERE / "candidates.csv", dtype={"targetid": str})[["targetid", "logm", "sigma", "snr_wide", "exposures", "pilot"]]
fibre = pd.read_csv(HERE / "inputs.csv", dtype={"targetid": str})[["targetid", "aperture_scale"]]
d = d.merge(about, on="targetid", validate="1:1").merge(fibre, on="targetid", validate="1:1")
d["old"] = d.finite & (d["share_1gyr"] < .1)
d.round(4).to_csv(HERE / "ages.csv", index=False)


def slope(g, extra=()):
    """Slope of age against the age of the Universe with its bootstrap error, other properties held fixed if named."""
    x = np.column_stack([np.ones(len(g)), g.universe - g.universe.mean(), *[g[k] - g[k].mean() for k in extra]])
    y = g.age.to_numpy()
    pick = np.random.default_rng(20261213).integers(0, len(g), (10000, len(g)))
    a = np.einsum("bni,bnj->bij", x[pick], x[pick])
    b = np.einsum("bni,bn->bi", x[pick], y[pick])
    return np.linalg.lstsq(x, y, rcond=None)[0][1], np.linalg.solve(a, b[..., None])[:, 1, 0].std()


d["log_sigma"], d["log_sn"], d["log_fibre"] = np.log10(d.sigma), np.log10(d.snr_wide), np.log10(d.aperture_scale)
rows = []
for cut, keep in (("no cut", d.finite), ("young cut", d.old)):
    for where, part in (("all z", d.z > 0), ("z >= 0.15", d.z >= .15), ("z < 0.15", d.z < .15)):
        g = d[keep & part]
        for name, extra in (("none", ()), ("dispersion", ("log_sigma",)), ("mass", ("logm",)), ("S/N", ("log_sn",)), ("fibre", ("log_fibre",))):
            rows.append((cut, where, name, len(g), *slope(g, extra)))
t = pd.DataFrame(rows, columns=["cut", "redshift", "held_fixed", "n", "slope", "error"]).round(3)
t.to_csv(HERE / "clock.csv", index=False)
print(t.to_string())

g = d[d.old].copy()
g["bin"] = pd.cut(g.z, BINS, right=False)
rows = []
for name, s in g.groupby("bin", observed=True):
    r = dict(z_bin=str(name), n=len(s))
    for k in ("z", "age", "universe", "sigma", "snr_wide", "aperture_scale", "logm"):
        r[k] = s[k].median()
    r["age_error"] = 1.2533 * s.age.std() / np.sqrt(len(s))
    rows.append(r)
trends = pd.DataFrame(rows).round(3)
trends.to_csv(HERE / "trends.csv", index=False)
print(trends.to_string())
print(g[["z", "sigma", "snr_wide", "aperture_scale", "logm", "age"]].corr("spearman").round(2)["z"].to_string())
