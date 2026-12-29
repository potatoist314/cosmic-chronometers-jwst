"""Marginal posteriors of every galaxy of a review, for looking at by eye: one row per galaxy, one column per parameter.

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/posterior_sheets.py results/desi-full-2026-12-26/review/part-1

Reads galaxies.csv of scripts/review_fits.py; writes posteriors-1.png ... beside it. Each panel spans the prior range. Black
line: median. Blue line (dispersion): the catalogue value. Dotted line (age): the age of the Universe at that redshift.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "external/sedpy_jax")]
from per_galaxy_diagnostics import load_galaxy  # noqa: E402

NAMES = {"logzsol": "[Fe/H]", "afe": r"[$\alpha$/Fe]", "cfe": "[C/Fe]", "nfe": "[N/Fe]", "diffuse_tau_noll": r"$\tau_V$", "diffuse_delta": "dust slope",
         "diffuse_Ebump": "UV bump", "dust_ratio": "young dust ratio", "zh_beta_unit": "Z history slope", "sigma_smooth": "dispersion", "log_f_calib": "ln noise floor"}
ROWS = 16
out = Path(sys.argv[1])
table = pd.read_csv(out / "galaxies.csv")
for page, start in enumerate(range(0, len(table), ROWS), 1):
    part = table.iloc[start:start + ROWS]
    fig, axes = plt.subplots(len(part), len(NAMES) + 1, figsize=(22, 1.05 * len(part) + .6), squeeze=False)
    for (_, r), line in zip(part.iterrows(), axes):
        g = load_galaxy(Path(r.folder))
        w = np.exp(g.log_weights - g.log_weights.max())
        for ax, (k, name) in zip(line[1:], NAMES.items()):
            x = g.samples[k].reshape(len(w), -1)[:, 0]
            lo, hi = r[k + "_lo"], r[k + "_hi"]
            ax.hist(x, np.linspace(lo, hi, 41), weights=w, color="0.65")
            ax.axvline(r[k], color="k", lw=1)
            if k == "sigma_smooth":
                ax.axvline(r.sigma_catalogue, color="tab:blue", lw=1.3)
            ax.set_xlim(lo, hi)
            ax.set_xticks([lo, hi], [f"{lo:.3g}", f"{hi:.3g}"], fontsize=6.5)
            for tick, side in zip(ax.get_xticklabels(), ("left", "right")):
                tick.set_ha(side)
        ax = line[0]
        ax.hist(g.mass_weighted_age_draws, np.linspace(0, 15, 46), color="tab:red", alpha=.6)
        ax.axvline(r.universe, color="k", ls=":")
        ax.set(xlim=(0, 15), xticks=[0, 5, 10, 15])
        ax.tick_params(labelsize=6.5)
        ax.set_ylabel(f"{r.target.split('-')[0]}\nz {r.z:.3f}", rotation=0, ha="right", va="center", fontsize=8)
        for ax in line:
            ax.set_yticks([])
            ax.tick_params(axis="x", pad=1, length=2)
    for ax, name in zip(axes[0], ["age [Gyr]", *NAMES.values()]):
        ax.set_title(name, fontsize=10)
    fig.subplots_adjust(left=.075, right=.995, top=1 - .35 / fig.get_figheight(), bottom=.25 / fig.get_figheight(), hspace=.42, wspace=.08)
    fig.savefig(out / f"posteriors-{page}.png", dpi=75)
    plt.close(fig)
