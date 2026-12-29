"""Age against redshift for the same 60 DESI galaxies fitted over a short and a long wavelength range.

    ceridwen/.venv/bin/python results/desi-long-range-2026-12-29/figure.py

Reads pairs.csv, slopes.csv and changes.csv. Writes short-long.png and .svg, and the variants in previews/.
Lines: least squares of age on the Planck18 age of the Universe, drawn against redshift.
Pairs that would overlap are moved sideways, by at most the shift that is printed; the lines use the measured redshifts.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18

HERE = Path(__file__).resolve().parent
STYLE = Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle"
INK, GREY, BLUE, JOIN = "#202124", "#7A7F85", "#2271B5", "#C3C8CD"
COLOUR = {"short": GREY, "long": BLUE}
RANGE = {"short": r"3520–5345 $\mathrm{\AA}$", "long": r"3604–7079 $\mathrm{\AA}$"}
# The redshift axis is cut where there are no galaxies.
SPANS = [(0.0494, 0.0716), (0.0958, 0.0986), (0.298, 0.379)]
TICKS = [[0.05, 0.06, 0.07], [0.097], [0.30, 0.32, 0.34, 0.36]]
WIDTHS = [3.2, 0.42, 2.7]
TITLE = "Longer spectra give older ages but the same trend with redshift"

d = pd.read_csv(HERE / "pairs.csv")
changes = pd.read_csv(HERE / "changes.csv").query("quantity == 'age'").set_index("group")
slopes = pd.read_csv(HERE / "slopes.csv").set_index("range")
FIT = {s: np.polyfit(d.universe, d[f"age_{s}"], 1) for s in COLOUR}
for s in COLOUR:
    assert abs(FIT[s][0] - slopes.slope[s]) < 1e-3


def line(ax, s, low, high, **style):
    z = np.linspace(low, high, 80)
    ax.plot(z, np.polyval(FIT[s], Planck18.age(z).value), color=COLOUR[s], lw=2, zorder=1.5, solid_capstyle="butt", **style)


def dots(ax, s, z, y):
    ax.plot(z, y, "o", ms=7, mew=0, color="white", zorder=2.5)
    ax.plot(z, y, "o", ms=4.6, mew=1.1, mec=COLOUR[s], mfc="white" if s == "short" else COLOUR[s], zorder=3)


def cut_axes(axes):
    """Break marks between neighbouring segments."""
    mark = dict(marker=[(-0.5, -1), (0.5, 1)], ms=7, ls="none", color=GREY, mew=0.9, clip_on=False, zorder=9)
    for k, ax in enumerate(axes):
        ax.set(xlim=SPANS[k])
        ax.set_xticks(TICKS[k], [f"{t:.{3 if k == 1 else 2}f}" for t in TICKS[k]])
        if k:
            ax.spines["left"].set_visible(False)
            ax.tick_params(axis="y", length=0, labelleft=False)
            ax.plot(0, 0, transform=ax.transAxes, **mark)
        if k < len(axes) - 1:
            ax.plot(1, 0, transform=ax.transAxes, **mark)


def spread(g, k, gap=3.6):
    """Redshifts with at least `gap` points between neighbours whose marks would touch."""
    step = gap / 72 / WIDTHS[k] * np.ptp(SPANS[k])
    z = g.z.to_numpy().copy()
    low, high = g[["age_short", "age_long"]].min(axis=1).to_numpy() - 0.15, g[["age_short", "age_long"]].max(axis=1).to_numpy() + 0.15
    for _ in range(500):
        for i in range(len(z)):
            for j in range(i + 1, len(z)):
                short = step - (z[j] - z[i])
                if short > 1e-9 and low[i] < high[j] and low[j] < high[i]:
                    z[i], z[j] = z[i] - short / 2, z[j] + short / 2
    print(f"z {SPANS[k]}: largest sideways shift {np.abs(z - g.z).max():.4f}")
    return z


def pairs(axes):
    for k, ax in enumerate(axes):
        g = d[d.z.between(*SPANS[k])].sort_values("z")
        g = g.assign(z=spread(g, k))
        ax.vlines(g.z, g.age_short, g.age_long, color=JOIN, lw=1.5, zorder=2)
        for s in COLOUR:
            dots(ax, s, g.z, g[f"age_{s}"])
            line(ax, s, *SPANS[k])


def joined_pairs():
    fig, axes = plt.subplots(1, 3, sharey=True, figsize=(7.2, 4.8), width_ratios=WIDTHS)
    fig.get_layout_engine().set(wspace=0.02, w_pad=0.04)
    pairs(axes)
    cut_axes(axes)
    axes[0].set(ylim=(1.5, 10.6), yticks=range(2, 11, 2), ylabel="Mass-weighted age (Gyr)")
    for ax in axes:
        ax.grid(False)
    for ax, group, name in ((axes[0], "near", "Nearby"), (axes[2], "far", "Distant")):
        c = changes.loc[group]
        ax.set_title(f"{name}: ${c.mean_change:.2f} \\pm {c.error:.2f}$ Gyr older", loc="left", fontsize=10, fontweight="normal")
    end = Planck18.age(SPANS[2][1]).value
    for s, name, shift, va in (("long", "Long", 4, "bottom"), ("short", "Short", -4, "top")):
        axes[2].annotate(f"{name}\n{RANGE[s]}", (SPANS[2][1], np.polyval(FIT[s], end)), xytext=(5, shift), textcoords="offset points",
                         color=COLOUR[s], va=va, fontsize=9, annotation_clip=False)
    # Mean 16 to 84 % half width of the 60 ages, one mark for each range.
    for s, z in (("short", 0.341), ("long", 0.344)):
        half = ((d[f"age_q84_{s}"] - d[f"age_q16_{s}"]) / 2).mean()
        axes[2].errorbar(z, 9.1, yerr=half, color=COLOUR[s], lw=1.1, capsize=2.5, fmt="none")
        dots(axes[2], s, z, 9.1)
    axes[2].text(0.3475, 9.1, "typical\n68% interval", va="center", fontsize=9, color="#51565B")
    fig.supxlabel("Redshift $z$", fontsize=10, color=INK)
    fig.suptitle(TITLE, x=0.01, ha="left")
    return fig


def variant_change():
    fig, grid = plt.subplots(2, 3, sharey="row", sharex="col", figsize=(7.2, 6.0), width_ratios=WIDTHS, height_ratios=[1.6, 1])
    fig.get_layout_engine().set(wspace=0.02, w_pad=0.02)
    pairs(grid[0])
    cut_axes(grid[0])
    for k, ax in enumerate(grid[1]):
        g = d[d.z.between(*SPANS[k])]
        ax.axhline(0, color=INK, lw=0.8)
        ax.plot(g.z, g.age_long - g.age_short, "o", ms=4.6, color=BLUE)
        group = d[d.group == ("far" if k == 2 else "near")]
        ax.axhline((group.age_long - group.age_short).mean(), color=BLUE, lw=2)
    cut_axes(grid[1])
    grid[0, 0].set(ylim=(1.5, 11), ylabel="Mass-weighted age (Gyr)")
    grid[1, 0].set(ylabel="Change in age (Gyr)")
    fig.supxlabel("Redshift $z$", fontsize=10)
    fig.suptitle(TITLE, x=0.01, ha="left")
    return fig


def variant_side():
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(7.2, 4.2))
    for ax, s in zip(axes, COLOUR):
        dots(ax, s, d.z, d[f"age_{s}"])
        for t in COLOUR:
            line(ax, t, 0.045, 0.38, alpha=1 if t == s else 0.35)
        ax.set_title(RANGE[s], color=COLOUR[s], loc="left")
        ax.set(xlabel="Redshift $z$", ylim=(1.5, 11))
    axes[0].set_ylabel("Mass-weighted age (Gyr)")
    fig.suptitle(TITLE, x=0.01, ha="left")
    return fig


with plt.style.context(STYLE, after_reset=True):
    for name, make in (("1-joined-pairs", joined_pairs), ("2-ages-and-change", variant_change), ("3-side-by-side", variant_side)):
        fig = make()
        fig.savefig(HERE / f"previews/{name}.png")
        if make is joined_pairs:
            for kind in ("png", "svg"):
                fig.savefig(HERE / f"short-long.{kind}")
        plt.close(fig)
