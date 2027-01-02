"""The correction curves of three galaxies at order 10 and order 35, in the layout of ../legac-order6-2026-12-28 (polynomials).

    MPLBACKEND=Agg nice -n 5 ceridwen/.venv/bin/python results/sdss-order35-2027-01-02/curves.py
"""
from pathlib import Path

import h5py
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
plt.style.use(Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle")
COLOUR = {"10": "#A36F00", "35": "#2271B5"}
d = pd.read_csv(HERE / "pairs.csv").sort_values("z")
mid = d.iloc[(d.z - d.z.median()).abs().argmin()]
old = {p.name.split("-", 1)[1]: p for p in HERE.parent.glob("sdss-500-2026-11-26/*/fits/age15_nad/*")}
new = {p.name.split("-", 1)[1]: p for p in HERE.glob("*/run/fits/age15_nad/*")}

fig, axes = plt.subplots(3, 1, figsize=(7.2, 7.4), sharey=True)
for ax, name, t in zip(axes, ("Nearest", "Middle", "Farthest"), (d.iloc[0], mid, d.iloc[-1])):
    for n, folder in (("10", old[t.target]), ("35", new[t.target])):
        with h5py.File(folder / "ceridwen_derived_outputs.h5") as h:
            w, m = h["spectrum/wavelength"][:], h["spectrum/mask"][:] > 0
            q = np.array([h[f"calibration/polynomial_{k}"][:] for k in ("q16", "q50", "q84")])
        q /= q[1, m].mean()
        i = np.flatnonzero(m)
        q[:, :i[0]] = q[:, i[-1] + 1:] = np.nan
        for a, b in zip(i[:-1], i[1:]):
            if b - a > 20:
                q[:, a + 1:b] = np.nan
        ax.fill_between(w, q[0], q[2], color=COLOUR[n], alpha=.17, lw=0)
        ax.plot(w, q[1], color=COLOUR[n], lw=1.6, label=f"order {n}")
    ax.set_xlim(w[i[0]], w[i[-1]])
    ax.grid(axis="y", color="#D8DADD", lw=.6)
    ax.text(.985, .05, f"{name}, $z$ = {t.z:.3f}", transform=ax.transAxes, ha="right", fontsize=11)
    top = ax.secondary_xaxis("top", functions=(lambda x, z=t.z: x / (1 + z), lambda x, z=t.z: x * (1 + z)))
    if ax is axes[0]:
        top.set_xlabel("Rest-frame wavelength (Å)")
        ax.legend(loc="lower center", ncols=2, frameon=False)
axes[-1].set_xlabel("Observed vacuum wavelength (Å)")
fig.supylabel("Flux correction ÷ its mean", fontsize=10)
fig.tight_layout()
fig.savefig(HERE / "curves.png", dpi=200)
print([(t.target, round(t.z, 3)) for t in (d.iloc[0], mid, d.iloc[-1])])
