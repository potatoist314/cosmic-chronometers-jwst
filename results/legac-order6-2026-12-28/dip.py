"""Does the 4645 A dip stay at one rest wavelength? The 468 galaxies in six redshift groups of equal number.

    ceridwen/.venv/bin/python results/legac-order6-2026-12-28/dip.py

Level: mean over the group of the median (data - model) / model [per cent] in the three 4 A bins at 4639 to 4651 A rest.
Lowest: the lowest 4 A bin of the group mean between 4607 and 4667 A. Errors: bootstrap over galaxies (1000, seed 1).
Writes dip.csv.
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


d = pd.read_csv(HERE / "comparison.csv").sort_values("z", kind="stable").reset_index(drop=True)
pick = np.random.default_rng(1)
out = []
for n in ("6", "10"):
    rows = np.array([residual(f, z) for f, z in zip(d["folder" + n], d.z)])
    for i in np.array_split(np.arange(len(d)), 6):
        level = np.nanmean(rows[i][:, CORE], 1)
        level, z = level[np.isfinite(level)], d.z[i]
        out.append(dict(order=n, z_min=z.min(), z_max=z.max(), observed_min=4645 * (1 + z.min()), observed_max=4645 * (1 + z.max()), galaxies=len(level),
                        level=level.mean(), error=pick.choice(level, (1000, len(level))).mean(1).std(), below_zero=(level < 0).sum(),
                        lowest=EDGE[np.argmin(np.nanmean(rows[i], 0))] + 2))
t = pd.DataFrame(out).round(3)
t.to_csv(HERE / "dip.csv", index=False)
print(t.to_string())
