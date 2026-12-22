"""Mean residual of each redshift group, rest and observed frame: python plot_stacked.py OUT.png.

Reads stacked_residuals.csv of check_fits.py. Band: 16-84% of a bootstrap over the galaxies of the group. Bins with fewer than 3 galaxies are blank.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
data = pd.read_csv(HERE / "stacked_residuals.csv", dtype={"targetid": str})
groups = sorted(data.redshift_group.unique())
rng = np.random.default_rng(20261222)
fig, axes = plt.subplots(len(groups), 2, figsize=(13, 1.95 * len(groups) + 0.8), sharey="row", sharex="col", squeeze=False)
for row, group in zip(axes, groups):
    for ax, frame in zip(row, ("rest", "observed")):
        part = data[(data.redshift_group == group) & (data.frame == frame)]
        grid = part.pivot(index="targetid", columns="wave", values="residual_pct")
        grid = grid.reindex(columns=np.arange(grid.columns.min(), grid.columns.max() + 5, 5.0))
        x, y = grid.columns.values, grid.values
        few = np.isfinite(y).sum(0) < min(3, len(y))
        with np.errstate(all="ignore"):
            mean = np.where(few, np.nan, np.nanmean(y, 0))
            boot = np.array([np.nanmean(y[rng.integers(0, len(y), len(y))], 0) for _ in range(400)])
            low, high = np.where(few, np.nan, np.nanpercentile(boot, [16, 84], 0))
        ax.fill_between(x, low, high, color="#0072B2", alpha=0.25, lw=0)
        ax.plot(x, mean, color="#0072B2", lw=0.9)
        ax.axhline(0, color="k", lw=0.7)
        ax.margins(x=0.01)
        ax.tick_params(direction="in", top=True, right=True)
    z = data[data.redshift_group == group].z
    row[0].set_ylabel("residual [%]")
    top = 1.05 * max(np.nanmax(np.abs(line.get_ydata())) for ax in row for line in ax.lines)  # whole mean line visible
    row[0].set_ylim(-top, top)
    row[0].text(0, 1.03, f"$z$ = {'\u2013'.join(dict.fromkeys(f'{v:.2f}' for v in (z.min(), z.max())))}, {(n := part.targetid.nunique())} {'galaxy' if n == 1 else 'galaxies'}", transform=row[0].transAxes, va="bottom")
axes[-1, 0].set_xlabel("rest-frame vacuum wavelength [angstrom]")
axes[-1, 1].set_xlabel("observed vacuum wavelength [angstrom]")
fig.tight_layout()
fig.savefig(sys.argv[1], dpi=130)
