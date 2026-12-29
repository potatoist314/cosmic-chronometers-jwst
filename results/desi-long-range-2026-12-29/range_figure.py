"""Stacked residuals of check_range.py against observed and rest wavelength. Scratch-style check, not for the paper."""
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
HERE = Path(__file__).resolve().parent
r = np.load(HERE / "range_residuals.npz"); w = r["wave"]
t = pd.read_csv(HERE / "targets.csv")
fig, ax = plt.subplots(6, 1, figsize=(22, 24))
smooth = lambda y, n=7: pd.Series(y).rolling(n, center=True, min_periods=2).mean().to_numpy()
for k, name in enumerate(("near", "far")):
    ids = t[t.group == name]
    p = np.array([r[f"{i}_percent"] for i in ids.targetid]); s = np.array([r[f"{i}_sigma"] for i in ids.targetid])
    n = np.isfinite(p).sum(0) >= 8
    med = np.where(n, np.nanmedian(p, 0), np.nan)
    wid = np.where(n, (np.nanpercentile(s, 84, 0) - np.nanpercentile(s, 16, 0)) / 2, np.nan)
    ax[k].plot(w, smooth(med, 5), lw=.7); ax[k].axhline(0, color="k", lw=.5); ax[k].set(ylim=(-5, 5), xlim=(3700, 9800), title=f"{name}: median residual, % (observed A)")
    ax[k].set_xticks(np.arange(3800, 9801, 200))
    ax[2 + k].plot(w, smooth(wid, 5), lw=.7); ax[2 + k].set(ylim=(0, 4), xlim=(3700, 9800), title=f"{name}: scatter of residual / error"); ax[2 + k].set_xticks(np.arange(3800, 9801, 200))
    g = np.arange(3604, 7079, 1.)
    q = np.array([np.interp(g, w / (1 + z), r[f"{i}_percent"], left=np.nan, right=np.nan) for i, z in zip(ids.targetid, ids.z)])
    ax[4 + k].plot(g, smooth(np.nanmedian(q, 0), 5), lw=.7); ax[4 + k].axhline(0, color="k", lw=.5); ax[4 + k].set(ylim=(-5, 5), xlim=(3600, 7080), title=f"{name}: median residual, % (rest A)"); ax[4 + k].set_xticks(np.arange(3600, 7081, 100))
    b = [(x, x + 20) for x in range(3780, 9780, 20)]
    m = [(lo, np.nanmean(med[(w >= lo) & (w < hi)]), np.nanmedian(wid[(w >= lo) & (w < hi)])) for lo, hi in b if np.isfinite(med[(w >= lo) & (w < hi)]).any()]
    print(name, "20 A observed bins over 1.2 % or scatter over 1.8:", [(a, round(c, 1), round(d, 1)) for a, c, d in m if abs(c) > 1.2 or d > 1.8])
for a in ax: a.grid(alpha=.3)
fig.tight_layout(); fig.savefig(HERE / "range_check.png", dpi=75)
