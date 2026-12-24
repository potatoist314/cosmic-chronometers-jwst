"""Deck figures for the week of 21 December 2026, from stored fits. Style of results/sandro-deck-2026-11-27/plot_deck3.py.

Ages are mass weighted posterior medians, cosmology independent bins, C and N free. Universe age: astropy Planck18.
  legac_clock  results/legac-bad-data-prep-2026-12-22/ages_546.csv and clock.csv (546 galaxies, 74 refitted without bad data, rest 4075-4666 A)
  desi_ages    results/desi-30-prep-2026-12-22/parameters.csv and results/sdss-500-2026-11-26/validation.csv (rest 3604-7079 A)
  sfh_prior    prior_width.csv from prior_width.py (stored fits reweighted to other prior widths, no refit)

Usage: MPLBACKEND=Agg ceridwen/.venv/bin/python results/sandro-deck-2026-12-23/plot_deck4.py < /dev/null
"""
import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
R = ROOT / "results"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "scripts"), str(R / "sandro-deck-2026-11-26")]
from plot_deck2 import save  # noqa: E402
from spectral_figures import FIT_FIGURE_RCPARAMS  # noqa: E402

INK, GOLD, BLUE, TINT, UNIVERSE, DESI = "#262626", "#A66F00", "#1F5F9E", "#9AB7D3", "#7A7A7A", "#2E7D5B"
STYLE = {**FIT_FIGURE_RCPARAMS, "text.color": INK, "axes.edgecolor": INK, "axes.labelcolor": INK,
         "xtick.color": INK, "ytick.color": INK, "legend.fontsize": 8}
AGE = "Age, mass weighted [Gyr]"
universe = lambda z: Planck18.age(np.asarray(z, float)).value  # noqa: E731
dots = lambda color, label, **k: Line2D([], [], marker="o", ms=3.5, mew=0, color=color, **{"ls": "none", **k}, label=label)  # noqa: E731
planck = Line2D([], [], ls="--", color=UNIVERSE, lw=0.8, label="Universe age (Planck 2018)")


def legac_clock():
    folder = R / "legac-bad-data-prep-2026-12-22"
    d = pd.read_csv(folder / "ages_546.csv").rename(columns={"new_age_gyr": "age_gyr"})
    c = pd.read_csv(folder / "clock.csv").set_index("sample").loc["under 10 % of mass formed in the last 1 Gyr"]
    keep = d.new_in_young_cut
    assert keep.sum() == c.n_new
    slope, intercept = np.polyfit(universe(d.z[keep]), d.age_gyr[keep], 1)
    assert abs(slope - c.new) < 0.001
    z = np.linspace(d.z.min(), d.z.max(), 100)
    fig, ax = plt.subplots(figsize=(7.6, 3.15), layout="constrained")
    ax.plot(z, universe(z), "--", color=UNIVERSE, lw=1)
    ax.plot(d.z[keep], d.age_gyr[keep], "o", ms=2.6, color=BLUE, mew=0, alpha=0.7)
    ax.plot(d.z[~keep], d.age_gyr[~keep], "o", ms=2.9, mfc="white", mec=GOLD, mew=0.8)
    ax.plot(z, intercept + slope * universe(z), color=INK, lw=1.5, zorder=4)
    ax.set(xlabel="$z$", ylabel=AGE, xlim=(0.595, 1.005), ylim=(0, 14))
    ax.set_title("LEGA-C", loc="left")
    fig.legend(handles=[dots(BLUE, f"{keep.sum()} galaxies"),
                        Line2D([], [], color=INK, lw=1.5, label=f"clock value {slope:.2f} ± {c.new_error:.2f}"),
                        Line2D([], [], marker="o", ls="none", ms=3.5, mfc="white", mec=GOLD, mew=0.8,
                               label=f"{(~keep).sum()} left out: 10% or more young stars"), planck],
               loc="outside upper right", ncol=2, frameon=False)
    save(fig, "legac_clock", HERE, 400)
    print("legac", c.n_new, slope, "above Universe age", (d.age_gyr[keep] > universe(d.z[keep])).sum())


def desi_ages():
    d = pd.read_csv(R / "desi-30-prep-2026-12-22/parameters.csv").sort_values("z")
    s = pd.read_csv(R / "sdss-500-2026-11-26/validation.csv")
    age = next(k for k in ("mwage_q50", "age_q50", "mass_weighted_age_q50", "tmw_q50") if k in s)
    last = d.z.max() + 0.03
    z = np.linspace(0.03, last, 100)
    fig, ax = plt.subplots(figsize=(7.6, 3.15), layout="constrained")
    ax.plot(z, universe(z), "--", color=UNIVERSE, lw=1)
    ax.plot(s.z, s[age], "o", ms=2.2, color=GOLD, mew=0, alpha=0.45)
    q = "mass_weighted_age_gyr"
    ax.errorbar(d.z, d[q], yerr=[d[q] - d[f"{q}_p16"], d[f"{q}_p84"] - d[q]], fmt="o", ms=4, color=BLUE, mew=0,
                elinewidth=0.9, zorder=4)
    ax.set(xlabel="$z$", ylabel=AGE, xlim=(0.03, last), ylim=(0, 14))
    ax.set_title("DESI and SDSS", loc="left")
    fig.legend(handles=[dots(BLUE, f"DESI, {len(d)} galaxies"), dots(GOLD, f"SDSS, {len(s)} galaxies"), planck],
               loc="outside upper right", ncol=3, frameon=False)
    save(fig, "desi_ages", HERE, 400)
    print("desi", len(d), d.z.min(), d.z.max(), d[q].min(), d[q].max(), "sdss", len(s), age, s[age].median())


def sfh_prior():
    d = pd.read_csv(HERE / "prior_width.csv")
    d = d[d.width.between(0.19, 0.51)]
    fig, ax = plt.subplots(figsize=(7.6, 3.15), layout="constrained")
    ax.axhline(1, ls="--", color=UNIVERSE, lw=1)
    ax.text(0.634, 1.012, "same as Planck 2018", color=UNIVERSE, va="bottom", ha="right", fontsize=8)
    for name, sample, color, up in (("SDSS", "all", GOLD, 7), ("LEGA-C", "515", BLUE, 7), ("DESI", "all", DESI, 7)):
        g = d[(d.survey == name) & (d["sample"] == sample)].sort_values("width")
        ax.plot(g.width, g.clock, "o-", ms=5, color=color, lw=1.6, mew=0)
        for w in (0.2, 0.3, 0.4, 0.5):
            v = g.clock[np.isclose(g.width, w)].item()
            ax.annotate(f"{v:.2f}", (w, v), xytext=(0, up), textcoords="offset points", ha="center", color=color, fontsize=8.5)
        error = g.error[np.isclose(g.width, 0.3)].item()
        ax.text(0.515, g.clock.iloc[-1], f"{name}, {g.n.iloc[0]} galaxies (±{error:.2f})", color=color, va="center", fontsize=9)
        print(name, g.n.iloc[0], g.clock.tolist(), error, "fewest effective samples", g.ess_min.min())
    ax.set(xlabel="How much the star formation rate may change between age bins (prior width) [dex]", ylabel="Clock value",
           xlim=(0.18, 0.64), ylim=(0.3, 1.65), xticks=[0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5])
    save(fig, "sfh_prior", HERE, 400)


with mpl.rc_context(STYLE):
    legac_clock()
    desi_ages()
    sfh_prior()
