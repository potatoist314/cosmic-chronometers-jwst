"""Does the 4645 A dip stay at one rest wavelength? Near galaxies in 2 and far galaxies in 3 redshift groups.

    ceridwen/.venv/bin/python results/legac-order6-2026-12-28/dip.py

Level: mean over the group of the median (data - model) / model [per cent] in the three 4 A bins at 4639 to 4651 A rest.
Lowest: the lowest 4 A bin of the group mean between 4607 and 4667 A. Errors: bootstrap over galaxies (1000, seed 1).
"""
import numpy as np
import pandas as pd
from compare import HERE, ROOT, read

EDGE = np.arange(4607, 4667, 4.0)
CORE = (EDGE >= 4639) & (EDGE < 4651)


def residual(folder, z):
    s = read(ROOT / folder)[1]
    m = s["mask"] > 0
    w, r = s["wavelength"][m] / (1 + z), 100 * (s["observed"] / s["posterior_q50"] - 1)[m]
    return [np.median(r[(w >= a) & (w < a + 4)]) if ((w >= a) & (w < a + 4)).sum() > 3 else np.nan for a in EDGE]


d = pd.read_csv(HERE / "comparison.csv").sort_values("z")
pick = np.random.default_rng(1)
for n in ("6", "10"):
    for end, parts in (("near", 2), ("far", 3)):
        g = d[d.end == end]
        rows = np.array([residual(f, z) for f, z in zip(g["folder" + n], g.z)])
        for i in np.array_split(np.arange(len(g)), parts):
            level = np.nanmean(rows[i][:, CORE], 1)
            level = level[np.isfinite(level)]
            z = g.z.iloc[i]
            print(f"order {n:>2} {end:4} z {z.min():.3f} to {z.max():.3f}, dip at {4645 * (1 + z.min()):.0f} to {4645 * (1 + z.max()):.0f} A observed: "
                  f"level {level.mean():+.1f} +- {pick.choice(level, (1000, len(level))).mean(1).std():.1f} %, below zero {(level < 0).sum()} of {len(level)}, "
                  f"lowest at {EDGE[np.argmin(np.nanmean(rows[i], 0))] + 2:.0f} A")
