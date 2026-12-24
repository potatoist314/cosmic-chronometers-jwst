"""Figures of the deck of 24 December 2026, drawn from data/ (made by data.py). Sizes are in slide pixels, saved at 2x.

Usage, in the project root: MPLBACKEND=Agg ceridwen/.venv/bin/python results/sandro-deck-2026-12-24-pleasant/figures.py < /dev/null
"""
import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
from spectral_figures import MARKED_FEATURES, feature_windows  # noqa: E402

for f in (HERE / "fonts").glob("*.ttf"):
    mpl.font_manager.fontManager.addfont(f)

NIGHT, STAR, HAZE, AMBER = "#0E1826", "#EEF2F6", "#A9B7C6", "#FFB37A"
PLATE, INK, SLATE, PALE, OLD, DESI = "#F4F6F8", "#16202E", "#5B6878", "#B4BFCA", "#BF430F", "#2A5F94"
PX = 0.72  # points per slide pixel, at 100 slide pixels per inch
SMALL, TEXT = 24 * PX, 30 * PX
PLANCK = dict(ls=(0, (5, 3.2)), lw=3 * PX, zorder=3)
mpl.rcdefaults()
mpl.rcParams.update({"font.family": "Commissioner 400", "font.size": TEXT, "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK,
                     "ytick.color": INK, "axes.edgecolor": SLATE, "axes.linewidth": 1.5 * PX, "axes.spines.top": False, "axes.spines.right": False,
                     "xtick.major.size": 8 * PX, "ytick.major.size": 8 * PX, "xtick.major.width": 1.5 * PX, "ytick.major.width": 1.5 * PX,
                     "xtick.major.pad": 8 * PX, "ytick.major.pad": 8 * PX, "axes.facecolor": "none", "lines.markeredgewidth": 0})


def canvas(w, h, left, top, right, bottom):
    """A figure of w x h slide pixels with one plot; the last four numbers are the margins."""
    fig = plt.figure(figsize=(w / 100, h / 100))
    return fig, fig.add_axes([left / w, bottom / h, (w - left - right) / w, (h - top - bottom) / h])


def save(fig, name):
    for label in fig.axes[0].get_yticklabels():
        label.set_va("center")
    fig.savefig(HERE / f"{name}.png", dpi=200, transparent=True)
    plt.close(fig)


def note(ax, x, y, text, dx=0, dy=0, **k):
    return ax.annotate(text, (x, y), (dx * PX, dy * PX), textcoords="offset points", **{"va": "center", "annotation_clip": False, **k})


def along(ax, x, line, text, dy, **k):
    """Text parallel to a straight line."""
    a, b = ax.transData.transform([(x, line(x)), (x + 1, line(x + 1))])
    note(ax, x, line(x), text, 0, dy, rotation=np.degrees(np.arctan2(*(b - a)[::-1])), rotation_mode="anchor", **k)


def galaxy(target, size=804):
    """White light on a transparent sky; the edge of the square fades out."""
    light = np.asarray(Image.open(DATA / f"{target}.png")).astype(float) / 255
    y, x = np.mgrid[:size, :size] / (size / 2) - 1
    fade = np.clip((1 - np.hypot(x, y)) / 0.45, 0, 1)
    rgba = np.empty((size, size, 4))
    rgba[..., :3] = mpl.colors.to_rgb(STAR)
    rgba[..., 3] = light * fade ** 1.5
    return rgba


def clock():
    s, d = pd.read_csv(DATA / "legac_steps.csv"), pd.read_csv(DATA / "legac.csv").query("kept")
    steady = lambda t: d.age_gyr.mean() + t - d.universe_gyr.mean()  # noqa: E731
    fig = plt.figure(figsize=(19.2, 10.8))
    ax = fig.add_axes([0, 0, 1, 1])
    x0, y0, sx, sy = 6 - 232 / 900, 6.35 - (1080 - 850) / 219, 900, 219  # slide pixels per Gyr
    ax.set(xlim=(x0, x0 + 1920 / sx), ylim=(y0, y0 + 1080 / sy))
    ax.axis("off")
    t = np.array([5.98, 6 + (1786 - 232) / sx])
    ax.plot(t, steady(t), color=HAZE, **PLANCK)
    along(ax, 7.12, steady, "slope of 1, for comparison", -78, color=HAZE, ha="left")
    half = 160
    for r in s.itertuples():
        ax.imshow(galaxy(r.pictured), extent=(r.universe_gyr - half / sx, r.universe_gyr + half / sx, r.age_gyr - half / sy, r.age_gyr + half / sy),
                  aspect="auto", zorder=4, interpolation="antialiased")
        edge = [pe.withStroke(linewidth=8 * PX, foreground=NIGHT)]
        for sign in (-1, 1):
            y = r.age_gyr + sign * np.array([10 / sy, r.age_error])
            ax.plot([r.universe_gyr] * 2, y, color=AMBER, lw=4 * PX, zorder=5, path_effects=edge, solid_capstyle="butt")
            ax.plot(r.universe_gyr + np.array([-9, 9]) / sx, [y[1]] * 2, color=AMBER, lw=4 * PX, zorder=5, path_effects=edge)
    first = s.iloc[0]
    for x, dx, top, lines in ((first.universe_gyr, 112, 18, (("Picture: one galaxy of the group", STAR), ("Its centre: median age of the group", AMBER), ("Bar: error of that median", AMBER))),
                         (7, 0, 58, (("These ages are too high:", HAZE), ("above the age of the Universe.", HAZE),
                                     ("The slope is safe only if the excess is the same", HAZE), ("at every redshift. We have not shown that.", HAZE)))):
        for row, (text, color) in enumerate(lines):
            note(ax, x, first.age_gyr, text, dx, top - 40 * row, color=color)
    base, left, right = 6.35, x0 + 200 / sx, x0 + 1792 / sx
    ax.plot([left, left, right], [9.1, base, base], color=HAZE, lw=1.5 * PX)
    for t in (6, 6.5, 7, 7.5):
        ax.plot([t] * 2, [base, base - 10 / sy], color=HAZE, lw=1.5 * PX)
        note(ax, t, base, f"{t:g}", 0, -34, color=STAR, ha="center")
    for a in (7, 8, 9):
        ax.plot([left, left - 10 / sx], [a] * 2, color=HAZE, lw=1.5 * PX)
        note(ax, left, a, f"{a}", -18, 0, color=STAR, ha="right")
    note(ax, (left + right) / 2, base, "Age of the Universe [Gyr]", 0, -79, color=STAR, ha="center")
    note(ax, left, 8, "Median stellar age [Gyr]", -61, 0, color=STAR, ha="center", rotation=90)
    fig.savefig(HERE / "clock.png", dpi=200, transparent=True)
    plt.close(fig)


def spectrum():
    Image.fromarray((255 * galaxy("M10_226316")).round().astype(np.uint8)).save(HERE / "galaxy.png")
    d = pd.read_csv(DATA / "spectrum.csv")
    zoom = (d.observed_vacuum_A / d.rest_vacuum_A).mean()
    fig, ax = canvas(1080, 792, 60, 100, 8, 104)
    x = d.observed_vacuum_A
    ax.plot(x, d.flux_uJy, color=PALE, lw=1.6 * PX)
    ax.plot(x, d.flux_uJy.where(d.fitted), color=INK, lw=1.8 * PX)
    ax.plot(x, d.model_uJy.where(d.fitted), color=OLD, lw=4 * PX)
    names = [n for n, _ in MARKED_FEATURES][:-1]
    middle = feature_windows(names, zred=zoom - 1).mean(1)
    # Each name sits under its dip; Ca K and Ca H reach the axis, so their names stand beside them.
    spots = (("Ca K", 0.8, -18, "right"), ("Ca H", 4.5, 20, "left"), ("Hδ", 11.6, 0, "center"), ("G", 12.6, 4, "center"), ("Hγ", 17.8, 2, "center"),
             ("Fe4383", 20, 8, "left"), ("Hβ", 27.8, 0, "center"), ("Mg b", 21.8, 0, "center"))
    for m, (text, y, dx, ha) in zip(middle, spots):
        ax.annotate(text, (m, y), (dx * PX, 0), textcoords="offset points", fontsize=SMALL, ha=ha, va="bottom", color=SLATE)
    gap = x[d.rest_vacuum_A.between(4200, 4255) & ~d.fitted].mean()
    ax.text(gap, 27, "Ca I 4227\nmasked", fontsize=SMALL, ha="center", va="bottom", color=SLATE, linespacing=1.1)
    for x0, y0, text, color in ((7120, 45.5, "Fitted", INK), (7120, 41, "Model", OLD), (7810, 50.5, "Not fitted", SLATE)):
        ax.text(x0, y0, text, color=color, family="Commissioner 500", ha="center")
    ax.set(xlim=(x.min(), x.max()), ylim=(0, 56), xticks=range(6500, 8500, 500), yticks=(0, 20, 40))
    ax.set_xlabel("Observed wavelength, vacuum [Å]", labelpad=8 * PX)
    ax.text(0.02, 0.93, "Flux [µJy]", transform=ax.transAxes)
    top = ax.secondary_xaxis("top", functions=(lambda w: w / zoom, lambda w: w * zoom))
    top.set_xticks(range(3800, 5201, 400))
    top.set_xlabel("Rest frame [Å]", labelpad=8 * PX)
    top.spines["top"].set_visible(True)
    save(fig, "spectrum")


def snr():
    d, cloud, bins = (pd.read_csv(DATA / f"{n}.csv") for n in ("snr", "snr_desi_points", "snr_desi_bins"))
    fig, ax = canvas(1664, 690, 72, 52, 12, 104)
    ax.set(xscale="log", yscale="log", xlim=(0.036, 5.2), ylim=(0.85, 200))
    ax.plot(cloud.z, cloud.snr, "o", ms=4 * PX, color="#CFD7DE", zorder=1, rasterized=True)
    ax.plot(bins.z, bins["median"], "o-", ms=12 * PX, lw=3 * PX, color=SLATE, zorder=4)
    for name, color, size, alpha in (("SDSS", "#8794A2", 8, 0.75), ("JWST", INK, 10, 0.85), ("LEGA-C", OLD, 10, 0.75)):
        g = d[d.survey == name]
        ax.plot(g.z, g.snr, "o", ms=size * PX, color=color, alpha=alpha, zorder=3)
    g = d[d.survey == "GAMA"]
    ax.plot(g.z, g.snr, "x", ms=10 * PX, color=INK, mew=2.2 * PX, zorder=3)
    v = d[d.survey == "VANDELS"]
    ax.plot(v.z[v.window == "fit"], v.snr[v.window == "fit"], "o", ms=9 * PX, color=SLATE, alpha=0.85, zorder=2)
    key = 1.78, 3.05  # the open circle in front of its label
    for x, y in ((v.z[v.window == "blue"], v.snr[v.window == "blue"]), key):
        ax.plot(x, y, "o", ms=8 * PX, mfc="none", mec=SLATE, mew=1.8 * PX, zorder=2)
    median = d.groupby("survey").snr.median()
    m = lambda n: f"{median[n]:.0f}"  # noqa: E731
    fit = v.snr[v.window == "fit"].median()
    ax.text(0.57, 95, f"LEGA-C, median {m('LEGA-C')}", color=OLD, ha="right", family="Commissioner 500")
    clear = [pe.withStroke(linewidth=8 * PX, foreground=PLATE)]
    note(ax, 0.165, 36, f"SDSS {m('SDSS')}", color=SLATE)
    note(ax, 0.111, 12.3, f"GAMA {m('GAMA')}, crosses", ha="right", path_effects=clear)
    note(ax, 0.1, bins["median"].iloc[0], "DESI 3 to 6, median", -20, 0, color=SLATE, ha="right", path_effects=clear)
    note(ax, 0.1, bins["median"].iloc[0], "per redshift step", -20, -38, color=SLATE, ha="right", path_effects=clear)
    for dy, text in ((0, "VANDELS above z 1.1,"), (-38, "rest 3375 to 3967 Å")):
        note(ax, *key, text, 18, dy, color=SLATE)
    ax.text(1.03, 28, f"VANDELS {fit:.0f}", color=SLATE)
    ax.text(2.3, 21, f"JWST NIRSpec {m('JWST')}")
    ax.set_xticks([0.05, 0.1, 0.2, 0.5, 1, 2, 5], ["0.05", "0.1", "0.2", "0.5", "1", "2", "5"])
    ax.set_yticks([1, 3, 10, 30, 100], ["1", "3", "10", "30", "100"])
    ax.minorticks_off()
    ax.set_xlabel("Redshift", labelpad=8 * PX)
    ax.text(0, 1.03, "S/N per Å", transform=ax.transAxes)
    save(fig, "snr")
    print("medians", median.round(1).to_dict(), "VANDELS", fit, v.snr[v.window == "blue"].median(), "DESI", bins["median"].min(), bins["median"].max())


def plane(xlim, xticks):
    """Age of the galaxies against age of the Universe, the same box and the same ages up on slides 4 and 5."""
    fig, ax = canvas(1100, 690, 60, 60, 126, 104)
    ax.set(xlim=xlim, ylim=(0, 14), xticks=xticks, yticks=range(0, 15, 2))
    ax.set_xlabel("Age of the Universe, Planck [Gyr]", labelpad=8 * PX)
    ax.text(0, 1.035, "Age of the galaxies [Gyr]", transform=ax.transAxes)
    t = np.array([xlim[0], min(xlim[1], 13.6)])
    ax.plot(t, t, color=SLATE, **PLANCK)
    return fig, ax


def legac_clock():
    d = pd.read_csv(DATA / "legac.csv")
    k, out = d[d.kept], d[~d.kept]
    slope, zero = np.polyfit(k.universe_gyr, k.age_gyr, 1)
    fig, ax = plane((5.8, 7.95), (6, 6.5, 7, 7.5))
    ax.set_xticklabels(("6", "6.5", "7", "7.5"))
    ax.plot(k.universe_gyr, k.age_gyr, "o", ms=9 * PX, color=OLD, alpha=0.38, zorder=2)
    ax.plot(out.universe_gyr, out.age_gyr, "o", ms=9 * PX, mfc="none", mec="#8794A2", mew=1.8 * PX, zorder=2)
    t = np.array([k.universe_gyr.min(), k.universe_gyr.max()])
    ax.plot(t, zero + slope * t, color=OLD, lw=6 * PX, zorder=4)
    note(ax, 7.95, 7.95, "Planck", 12, -4, color=SLATE)
    note(ax, 7.95, zero + slope * 7.95, "LEGA-C", 12, 4, color=OLD, family="Commissioner 500")
    note(ax, 7.2143, 1.63, "31 left out", 16, 0, color=SLATE)
    save(fig, "legac_clock")
    print("LEGA-C", len(k), len(out), slope, zero)


def desi_ages():
    d, s = pd.read_csv(DATA / "desi.csv"), pd.read_csv(DATA / "sdss.csv")
    fig, ax = plane((7.4, 13.6), range(8, 14))
    ax.plot(s.universe_gyr, s.age_gyr, "o", ms=7 * PX, color=PALE, alpha=0.8, zorder=1)
    ax.errorbar(d.universe_gyr, d.age_gyr, [d.age_gyr - d.age_p16, d.age_p84 - d.age_gyr], fmt="none", ecolor=DESI, elinewidth=2.2 * PX, alpha=0.6, zorder=4)
    near, far = d[d.nearest_five], d[~d.nearest_five]
    ax.plot(far.universe_gyr, far.age_gyr, "o", ms=14 * PX, color=DESI, zorder=5)
    ax.plot(near.universe_gyr, near.age_gyr, "D", ms=15 * PX, color=DESI, zorder=5)
    dots = dict(lw=4 * PX, ls=(0, (0.1, 2)), dash_capstyle="round")
    for g, style in ((d, dict(lw=6 * PX)), (far, dots)):
        slope, zero = np.polyfit(g.universe_gyr, g.age_gyr, 1)
        t = np.array([g.universe_gyr.min(), g.universe_gyr.max()])
        ax.plot(t, zero + slope * t, color=DESI, zorder=6, **style)
        print("DESI", len(g), slope, zero)
    note(ax, 13.6, 13.6, "Planck", 12, -4, color=SLATE)
    note(ax, 13.2, 10.9, "SDSS, for", color=SLATE)
    note(ax, 13.2, 10.9, "comparison", 0, -38, color=SLATE)
    note(ax, d.universe_gyr.max(), 6.32, "DESI", 14, 0, color=DESI, family="Commissioner 500")
    note(ax, near.universe_gyr.min(), near.age_gyr.min(), "five nearest,", 18, 0, color=DESI)
    note(ax, near.universe_gyr.min(), near.age_gyr.min(), "z 0.05 to 0.10", 18, -38, color=DESI)
    ax.plot([9.1, 9.5], [1.35] * 2, color=DESI, **dots)
    note(ax, 9.5, 1.35, "fit without the five nearest", 14, 0, color=DESI)
    save(fig, "desi_ages")


def sfh_prior():
    d = pd.read_csv(HERE.parent / "sandro-deck-2026-12-23/prior_width.csv")
    d = d[d.width.between(0.19, 0.51)]
    # 1e-9 rounds the stored 0.365 up, as 1.25 - 0.88 gives.
    change = {r.survey: f"{r.change + 1e-9:+.2f} ± {r.error:.2f}" for r in pd.read_csv(DATA / "prior_change.csv").itertuples()}
    fig, ax = canvas(1664, 690, 0, 52, 340, 104)
    ax.set(xlim=(0.18, 0.5), ylim=(0.25, 1.6), xticks=(0.2, 0.3, 0.4, 0.5), yticks=())
    ax.set_xticks((0.25, 0.35, 0.45), minor=True)
    ax.tick_params(which="minor", length=8 * PX, width=1.5 * PX, color=INK)
    ax.spines["left"].set_visible(False)
    ax.plot([0.2, 0.5], [1, 1], color=SLATE, **PLANCK)
    ax.axvline(0.3, color=PALE, lw=1.5 * PX, zorder=0)
    for name, sample, color, move in (("SDSS", "all", "#8794A2", -0.0022), ("LEGA-C", "515", OLD, 0.0022), ("DESI", "all", DESI, 0)):
        g = d[(d.survey == name) & (d["sample"] == sample)].sort_values("width")
        fitted = np.isclose(g.width, 0.3)
        ax.plot(g.width, g.clock, color=color, lw=4 * PX, zorder=4)
        ax.plot(g.width[~fitted], g.clock[~fitted], "o", ms=18 * PX, color=color, mec=PLATE, mew=3 * PX, zorder=5, clip_on=False)
        f = g[fitted].iloc[0]
        ax.errorbar(f.width + move, f.clock, f.error, fmt="o", ms=22 * PX, color=color, elinewidth=3 * PX, capsize=7 * PX, capthick=3 * PX, zorder=6)
        a, b = g.clock.iloc[0], g.clock.iloc[-1]
        text = SLATE if name == "SDSS" else color
        note(ax, 0.2, a, f"{a:.2f}", -18, 0, ha="right", color=text)
        note(ax, 0.3, f.clock, f"{f.clock:.2f}", 32, 30, color=text, family="Commissioner 500")
        note(ax, 0.5, b, f"{b:.2f}  {name}", 20, 0, color=text, family="Commissioner 500")
        note(ax, 0.5, b, f"{change[name]} from 0.2 to 0.5", 20, -32, color=text, fontsize=SMALL)
    ax.set_xlabel("Prior width: change in log star formation rate between age bins [dex]", labelpad=8 * PX)
    ax.text(0, 1.03, "Clock value: slope of galaxy age against cosmic time", transform=ax.transAxes)
    note(ax, 0.5, 1, "1  Planck", 20, 0, color=SLATE)
    note(ax, 0.2, 1, "1", -18, 0, ha="right", color=SLATE)
    note(ax, 0.3, 1.56, "used in our fits", 12, -20, color=SLATE)
    save(fig, "sfh_prior")


GREY = "#8794A2"
MEDIUM = dict(family="Commissioner 500")
pm = lambda x, e: f"{x:.2f} ± {e + 1e-9:.2f}".replace("-", "−")  # noqa: E731  1e-9 rounds the stored 0.125 and 0.245 up, as their next digit asks


def rows(w, h, left, right, xlim, top=64, bottom=52):
    """One slope axis with the Planck line; y counts slide pixels down from the top of the plot."""
    fig, ax = canvas(w, h, left, top, right, bottom)
    ax.set(xlim=xlim, ylim=(h - top - bottom, 0), yticks=())
    ax.spines["left"].set_visible(False)
    ax.plot([1, 1], [0, h - top - bottom], color=SLATE, **PLANCK)
    note(ax, xlim[0], 0, "Slope: Gyr of galaxy age per Gyr of time", 0, 40)
    note(ax, 1, 0, "Planck", 10, -6, color=SLATE, fontsize=SMALL)
    return fig, ax


def surveys():
    d, bands = pd.read_csv(DATA / "surveys.csv").set_index("survey"), pd.read_csv(DATA / "survey_bands.csv")
    w, h, left, right, top, bottom = 1664, 706, 432, 800, 64, 52
    fig, ax = rows(w, h, left, right, (0, 1.5), top, bottom)
    ax.set_xticks((0, 0.5, 1, 1.5), ("0", "0.5", "1", "1.5"))
    first, x0, wide = 1126, 1190, 404  # left edge of the text, start and width of the bars
    wave = fig.add_axes([x0 / w, bottom / h, wide / w, (h - top - bottom) / h], sharey=ax)
    wave.set_xlim(3520, 7080)
    wave.axis("off")
    text = {"GAMA": (INK, "12 bands, NUV to WISE", "done, too shallow"), "SDSS": (GREY, "SDSS + WISE", "done, too steep"),
            "DESI": (DESI, "griz + WISE", "test only"), "LEGA-C": (OLD, "COSMOS", "main result"), "VANDELS": (SLATE, "", ""),
            "JWST": (INK, "NIRCam + HST", "done, unexplained")}
    for y, (name, (color, photometry, state)) in zip((46, 140, 234, 336, 438, 532), text.items()):
        main, dark = name == "LEGA-C", SLATE if name == "SDSS" else color
        up, down = dict(dy=17), dict(dy=-23 if main else -19, fontsize=SMALL, color=SLATE)
        strong = dict(color=dark, fontsize=(38 if main else 30) * PX, **up, **MEDIUM)
        put = lambda x, t, **k: note(ax, 0, y, t, x - left, **k)  # noqa: E731  x in slide pixels
        put(0, name, **strong)
        if name == "VANDELS":
            put(160, "217 available", color=SLATE, **up)
            put(160, "redshift 1.0 to 1.5", **down)
            put(886, "no slope yet", color=SLATE, **up)
            put(first, "10 fitted in a pilot, poor fits", **{**down, "dy": 17})
            put(first, "released errors about 2.3 times too small", **down)
            continue
        r = d.loc[name]
        digits = 2 if r.z_min < 0.5 else 1
        put(160, f"{r.n:.0f} galaxies", **up)
        put(160, f"redshift {r.z_min:.{digits}f} to {r.z_max:.{digits}f}", **down)
        size, line = (32, 5) if main else (20, 3)
        ax.errorbar(r.slope, y, xerr=r.error, fmt="none", ecolor=color, elinewidth=line * PX, capsize=(6 + line) * PX, capthick=line * PX, zorder=4)
        ax.plot(r.slope, y, "o", ms=size * PX, mfc=PLATE if name == "DESI" else color, mec=color, mew=(4 if name == "DESI" else 0) * PX, zorder=5)
        put(886, pm(r.slope, r.error), **strong)
        put(886, state, **{**down, "color": OLD if main else SLATE})
        ends = dict(fontsize=SMALL, color=OLD if main else SLATE)
        for b in bands[bands.survey == name].itertuples():
            wave.barh(y - 17, b.rest_last - b.rest_first, 14, b.rest_first, color=color, alpha=1 if main else 0.45, lw=0)
        note(wave, r.rest_first, y - 17, f"{r.rest_first:.0f}", -8, 0, ha="right", **ends)
        note(wave, r.rest_last, y - 17, f"{r.rest_last:.0f}", 8, 0, **ends)
        put(first, photometry, **down)
    note(wave, 3520, 0, "Rest wavelengths [Å] and photometry", first - x0, 40)
    for x, line in ((4090, "Ca"), (5896, "Na D")):  # above the gaps of the first bar
        note(wave, x, 0, line, 0, -4, ha="center", fontsize=SMALL, color=SLATE)
    save(fig, "surveys")


def choices():
    d, whole = pd.read_csv(DATA / "choices.csv"), pd.read_csv(DATA / "surveys.csv").set_index("survey")
    w, h, left, right = 1664, 706, 432, 0
    fig, ax = rows(w, h, left, right, (-0.9, 1.9))
    ax.set_xticks((-0.5, 0, 0.5, 1, 1.5), ("−0.5", "0", "0.5", "1", "1.5"))
    ax.spines["bottom"].set_bounds(-0.9, 1.6)

    def label(y, title, *lines):
        note(ax, -0.9, y, title, -left, 17, **MEDIUM)
        for i, line in enumerate(lines):
            note(ax, -0.9, y, line, -left, -19 - 30 * i, fontsize=SMALL, color=SLATE)

    wavelength, photometry, *prior = d.itertuples()
    window = "{rest_first:.0f} to {rest_last:.0f} Å".format(**whole.loc["LEGA-C"])
    reason = "3604 Å to a red end that falls from 5295 to 4735 Å with redshift.", "This alone can make a false slope."
    for y, r, color, title, used, tried in ((84, wavelength, OLD, "Wavelength range", window, reason),
                                            (288, photometry, INK, "Photometry", "own 12 bands", ("SDSS + WISE",))):
        label(y, title, f"{r.survey}, same {r.n} galaxies")
        ax.plot([r.before, r.after], [y, y], color=color, alpha=0.25, lw=14 * PX, solid_capstyle="butt", zorder=2)
        for x, e, words, face in ((r.before, r.before_error, (used,), color), (r.after, r.after_error, tried, PLATE)):
            ax.errorbar(x, y, xerr=e, fmt="o", ms=26 * PX, color=color, mfc=face, mec=color, mew=4 * PX, elinewidth=2.5 * PX, capsize=7 * PX, capthick=2.5 * PX, zorder=5)
            side = dict(ha="left", dx=36) if abs(x - 1) < 0.1 else dict(ha="center")
            note(ax, x, y, pm(x, e), dy=40, color=color, **side, **MEDIUM)
            if words is reason:
                x, side = x - e, dict(ha="left")
            for i, line in enumerate(words):
                note(ax, x, y, line, dy=-38 - 30 * i, color=SLATE, fontsize=SMALL, **side)
    legac, gama = whole.loc["LEGA-C"], whole.loc["GAMA"]
    note(ax, wavelength.before, 84, f"main result, {legac.n:.0f} galaxies:", 36, -70, color=OLD, fontsize=SMALL, **MEDIUM)
    note(ax, wavelength.before, 84, pm(legac.slope, legac.error), 36, -108, color=OLD, fontsize=40 * PX, **MEDIUM)
    note(ax, 1, 288, f"main fit, {gama.n:.0f} galaxies: {pm(gama.slope, gama.error)}", -16, -70, ha="right", fontsize=SMALL, **MEDIUM)
    label(422, "SFH prior, 0.2 to 0.5 dex", "our main fits use 0.3 dex", "see the SFH prior slide")
    for y, r in zip((400, 436, 472), prior):
        color = {"LEGA-C": OLD, "SDSS": GREY, "DESI": DESI}[r.survey]
        ax.plot([r.before, r.after], [y, y], "o-", color=color, lw=3 * PX, ms=11 * PX, zorder=4)
        note(ax, r.after, y, f"{r.before:.2f} to {r.after:.2f}  {r.survey}", 18, 0, fontsize=SMALL, color=SLATE if r.survey == "SDSS" else color)
    label(542, "Selection", "not tested")
    note(ax, -0.9, 542, "SDSS and GAMA: velocity dispersion 250 km/s and up", 0, 17, fontsize=SMALL, color=SLATE)
    note(ax, -0.9, 542, "JWST: velocity dispersion not measured", 0, -19, fontsize=SMALL, color=SLATE)
    ax.plot(1.17, -40, "o", ms=20 * PX, color=SLATE, clip_on=False)
    note(ax, 1.17, -40, "used in our main fits", 20, 0, color=SLATE)
    save(fig, "choices")


def beside(ax, before, text, dx, dy=0, **k):
    """Text that starts dx slide pixels right of an earlier text, on the same line."""
    return ax.annotate(text, (1, 0.5), (dx * PX, dy * PX), xycoords=before, textcoords="offset points", **{"va": "center", "annotation_clip": False, **k})


def metals():
    d = pd.read_csv(DATA / "metals.csv").set_index("survey")
    borghi = dict(zh=0.08, error=0.18)  # Borghi et al. 2022, ApJ 927, 164: median of 140 LEGA-C galaxies
    removed = 31  # LEGA-C galaxies cut for 10 % or more of their stars formed in the last 1 Gyr
    w, h, top, bottom, low, dex = 1664, 706, 64, 52, 26 * PX, 500  # dex: slide pixels per dex, the same in both plots
    flat = lambda r, k: (r[f"{k}_50"], [[r[f"{k}_50"] - r[f"{k}_16"]], [r[f"{k}_84"] - r[f"{k}_50"]]])  # noqa: E731
    sign = lambda x: f"{x:+.2f}".replace("-", "−")  # noqa: E731
    fig, axes = plt.figure(figsize=(w / 100, h / 100)), {}
    for k, x0, (a, b), ticks, title in (("zh", 170, (-0.55, 0.35), (-0.4, -0.2, 0, 0.2), "Total metallicity [Z/H], dex"),
                                        ("afe", 891, (-0.03, 0.43), (0, 0.2, 0.4), "[α/Fe], dex")):
        ax = axes[k] = fig.add_axes([x0 / w, bottom / h, (b - a) * dex / w, (h - top - bottom) / h])
        ax.set(xlim=(a, b), ylim=(h - top - bottom, 0), yticks=())
        ax.set_xticks(ticks, [f"{x:+g}".replace("-", "−") if x else "0" for x in ticks])
        ax.spines["left"].set_visible(False)
        ax.plot([0, 0], [0, h - top - bottom], color=SLATE, lw=3 * PX, zorder=1)
        note(ax, 0, 0, "solar", -10, -6, ha="right", color=SLATE, fontsize=low)
        note(ax, a, 0, title, 0, 40)
    zh, afe = axes.values()
    put = lambda x, y, t, **k: note(zh, -0.55, y, t, x - 170, **k)  # noqa: E731  x in slide pixels
    x0, wide = 1261, 230
    put(x0, 0, "Galaxies with young stars", dy=40)
    put(x0, 0, "10 % or more formed in last 1 Gyr", dy=7, color=SLATE, fontsize=low)
    track = fig.add_axes([x0 / w, bottom / h, wide / w, (h - top - bottom) / h], sharey=zh)
    track.set_xlim(0, 1)
    track.axis("off")
    colors = {"GAMA": INK, "SDSS": GREY, "DESI": DESI, "LEGA-C": OLD, "VANDELS": SLATE, "JWST": INK}
    for y, (name, color) in zip((46, 140, 234, 336, 438, 532), colors.items()):
        main, dark = name == "LEGA-C", SLATE if name == "SDSS" else color
        strong = dict(color=dark, dy=17, fontsize=(38 if main else 30) * PX, **MEDIUM)
        flagged, quiet = dict(dy=-21, color=dark, fontsize=low, **MEDIUM), dict(dy=-21, color=SLATE, fontsize=low)
        put(0, y, name, **strong)
        if name == "VANDELS":
            put(170, y, "no usable fits yet", dy=17, color=SLATE)
            continue
        r, size, line = d.loc[name], *((32, 5) if main else (20, 3))
        for k, ax, x in (("zh", zh, 636), ("afe", afe, 1132)):
            value, bar = flat(r, k)
            ax.errorbar(value, y - 17, xerr=bar, fmt="none", ecolor=color, elinewidth=line * PX, capsize=(6 + line) * PX, capthick=line * PX, zorder=4)
            ax.plot(value, y - 17, "o", ms=size * PX, mfc=PLATE if name == "DESI" else color, mec=color, mew=(4 if name == "DESI" else 0) * PX, zorder=5)
            put(x, y, sign(value), **strong)
        track.barh(y - 17, 1, 14, color=PALE, alpha=0.45, lw=0)
        track.barh(y - 17, r.young / r.n, 14, color=color, lw=0)
        put(x0 + wide + 16, y, f"{r.young:.0f} of {r.n:.0f}", **{**strong, "fontsize": TEXT})
        if name == "JWST":
            put(x0, y, "stopped recently", **flagged)
            put(x0, y, f"Universe {r.universe_min:.1f} to {r.universe_max:.1f} Gyr old", **{**quiet, "dy": -53})
        else:
            state = put(x0, y, "mostly passive" if r.young else "passive", **quiet)
        if name == "DESI":
            put(170, y, "falls with redshift", **flagged)
            zh.annotate("", (r.zh_far, y + 21), (r.zh_near, y + 21), arrowprops=dict(arrowstyle="-|>,head_width=0.22,head_length=0.4", color=color, lw=3 * PX, shrinkA=0, shrinkB=0))
            note(zh, r.zh_near, y, f"{sign(r.zh_near)} near, {sign(r.zh_far)} far", 14, **quiet)
        if main:
            beside(zh, state, f"{removed} younger ones removed", 14, **{**flagged, "dy": 0})
            put(170, y, "too metal-poor?", **flagged)
            zh.errorbar(borghi["zh"], y + 21, xerr=borghi["error"], fmt="o", ms=16 * PX, color=SLATE, mfc=PLATE, mec=SLATE, mew=3 * PX, elinewidth=2.5 * PX, capsize=7 * PX, capthick=2.5 * PX, zorder=4)
            note(zh, borghi["zh"] + borghi["error"], y, f"Borghi et al. 2022: {sign(borghi['zh'])}", 14, **quiet)
    save(fig, "metals")


def gama_bands():
    young = dict(mass=0.13, light=75, catalogues=2.2)  # stars 30 to 100 Myr old: % of the mass and of the NUV light, median of the 12-band fits; NUV flux ratio
    d = pd.read_csv(DATA / "gama_bands.csv").set_index("photometry")
    w, h, left, top, bottom, low = 1664, 706, 380, 64, 52, 26 * PX
    fig, ax = canvas(w, h, left, top, w - left - 600, bottom)
    ax.set(xlim=(0.35, 1.55), ylim=(h - top - bottom, 0), yticks=())
    ax.set_xticks((0.5, 1, 1.5), ("0.5", "1", "1.5"))
    ax.spines["left"].set_visible(False)
    ax.plot([1, 1], [0, h - top - bottom], color=SLATE, **PLANCK)
    note(ax, 1, 0, "Planck", 10, -6, color=SLATE, fontsize=low)
    put = lambda x, y, t, **k: note(ax, 0.35, y, t, x - left, **k)  # noqa: E731  x in slide pixels
    put(0, 0, f"Same {d.n.iloc[0]} GAMA galaxies", dy=40)
    put(left, 0, "Slope: Gyr of galaxy age per Gyr of time", dy=40)
    whisker = dict(fmt="o", elinewidth=3 * PX, capsize=9 * PX, capthick=3 * PX, zorder=5)
    *path, other = d.itertuples()
    ys = 40, 238, 378, 510
    for y, r in zip(ys, path):
        ax.errorbar(r.slope, y, xerr=r.error, ms=22 * PX, color=INK, **whisker)
        put(0, y, r.Index, **MEDIUM)
        put(1002, y, pm(r.slope, r.error), **MEDIUM)
    ax.errorbar(other.slope, 92, xerr=other.error, ms=18 * PX, color=SLATE, mfc=PLATE, mec=SLATE, mew=4 * PX, **whisker)
    put(0, 92, "NUV flux from the other GAMA catalogue", color=SLATE, fontsize=low)
    put(1002, 92, pm(other.slope, other.error), color=SLATE)
    for i, (a, b) in enumerate(zip(path, path[1:])):
        y = ys[i + 1] - 68
        ax.plot([a.slope, a.slope, b.slope, b.slope], [ys[i], y, y, ys[i + 1]], color=PALE, lw=3 * PX, zorder=2)
        ax.plot([a.slope, b.slope], [y, y], color=PALE if i else INK, lw=14 * PX, solid_capstyle="butt", zorder=4)
    note(ax, path[0].slope, ys[1] - 68, f"{path[1].change:+.2f}", -18, 3, ha="right", fontsize=44 * PX, **MEDIUM)
    x0, wide = 1200, 464
    put(x0, 0, "Stars 30 to 100 Myr old", dy=40)
    put(x0, 0, "median of the 12-band fits", dy=4, color=SLATE, fontsize=low)
    track = fig.add_axes([x0 / w, bottom / h, wide / w, (h - top - bottom) / h], sharey=ax)
    track.set_xlim(0, 100)
    track.axis("off")
    for y, value, words in ((92, f"{young['mass']:.1f} %", "of the mass"), (192, f"{young['light']} %", "of the NUV light")):
        beside(ax, put(x0, y, value, fontsize=44 * PX, **MEDIUM), words, 12, -5)
        track.barh(y + 38, 100, 14, color=PALE, alpha=0.45, lw=0)
        track.barh(y + 38, young["mass" if "mass" in words else "light"], 14, color=INK, lw=0)
    put(x0, 330, "The two GAMA catalogues differ", fontsize=low)
    put(x0, 364, f"by a factor {young['catalogues']} in NUV flux.", fontsize=low)
    put(x0, 440, "We do not know which slope is right.", fontsize=low, **MEDIUM)
    save(fig, "gama_bands")


def noise():
    g = pd.read_csv(DATA / "noise.csv").set_index("target").loc["1237667967496683658-2793-54271-0396"]
    d = pd.read_csv(DATA / "noise_spectrum.csv").set_index("pixel")
    d = d.reindex(range(d.index[0], d.index[-1] + 1))  # masked pixels are gaps
    x, zoom = d.observed_vacuum_A, 1 + g.z
    w, h, left, right, top, bottom, low, gap = 1664, 690, 92, 12, 96, 100, 200, 54
    fig, ax = canvas(w, h, left, top, right, bottom + low + gap)
    ax.plot(x, d.flux_uJy, color=PALE, lw=1.6 * PX)
    ax.plot(x, d.model_uJy, color=INK, lw=4.5 * PX)
    ax.plot(x, d.model_raised_uJy, color=OLD, lw=3 * PX, ls=(0, (3, 2)))
    span = x.min() - 20, x.max() + 20
    ax.set(xlim=span, ylim=(0, 4900), yticks=(0, 2000, 4000), xticks=range(4000, 7600, 500))
    ax.tick_params(labelbottom=False)
    ax.text(0.012, 0.86, "Flux [µJy]", transform=ax.transAxes)
    pm = lambda a, e: f"{a:.1f} ± {e:.1f} Gyr"  # noqa: E731
    for y, text, color, weight in ((1500, "SDSS spectrum, redshift 0.09", SLATE, "400"), (850, f"Fit with its real errors: {pm(g.age, g.age_error)}", INK, "500"),
                                   (200, f"Fit with the errors of a distant galaxy: {pm(g.age_raised, g.age_raised_error)}", OLD, "500")):
        ax.text(x.max(), y, text, color=color, family=f"Commissioner {weight}", ha="right")
    up = ax.secondary_xaxis("top", functions=(lambda v: v / zoom, lambda v: v * zoom))
    up.set_xticks(range(4000, 7001, 500))
    up.set_xlabel("Rest frame [Å]", labelpad=8 * PX)
    up.spines["top"].set_visible(True)
    under = fig.add_axes([left / w, bottom / h, (w - left - right) / w, low / h])
    under.set(xlim=span, ylim=(-8, 8), yticks=(-5, 0, 5), xticks=range(4000, 7600, 500))
    under.set_yticks((-5, 0, 5), ("−5", "0", "5"))
    under.axhspan(-g.noise_raised_percent, g.noise_raised_percent, color="#E3E8ED", lw=0)
    under.axhspan(-g.noise_percent, g.noise_percent, color="#C6CFD8", lw=0)
    under.plot(x, d.difference_percent, color=OLD, lw=2.5 * PX)
    under.set_xlabel("Observed wavelength, vacuum [Å]", labelpad=6 * PX)
    under.text(0, 1.05, "Difference between the two fits [%]", transform=under.transAxes, color=OLD)
    for y, text in ((-(g.noise_raised_percent + g.noise_percent) / 2, f"Noise per pixel, distant galaxy: {g.noise_raised_percent:.0f} %"),
                    (-g.noise_percent * 0.52, f"Noise per pixel, this galaxy: {g.noise_percent:.0f} %")):
        under.text(x.max(), y, text, fontsize=SMALL, ha="right", va="center_baseline")
    save(fig, "noise")


if __name__ == "__main__":
    clock(), spectrum(), snr(), legac_clock(), desi_ages(), sfh_prior(), surveys(), metals(), choices(), gama_bands(), noise()
