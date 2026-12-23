"""Page of the 74 bad-data refits: clock, age changes, and old and new fit of the five largest changes.

    ceridwen/.venv/bin/python results/legac-bad-data-prep-2026-12-22/build_refit_page.py [--data FOLDER] [--output FILE]

Reads clock.csv, ages_546.csv, ages.csv (clock_refit.py) and the new fits from --data, and writes refit.html.
The page style is that of bad-data.html. Age draws are rebuilt from logsfr_ratios, so that they align with
the weighted samples.
"""
import argparse
import base64
import csv
import html
import io
import re
import sys
import warnings
from multiprocessing import Pool
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import corner
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "external/sedpy_jax")]
import spectral_figures as sf  # noqa: E402
from per_galaxy_diagnostics import load_galaxy, posterior_weights  # noqa: E402

warnings.filterwarnings("ignore")
OLD_RUNS = [ROOT / "results/legac-dr3-cn-free-age15-2026-11-29", ROOT / "results/legac-199-2026-12-21"]
OLD, NEW, BAD, INK, GREY = "#D07A00", "#1560A6", "#D62728", "#1C2024", "#9AA0A5"
SPECTRUM, PHOTOMETRY = 1e29, 3.631e9  # cgs F_nu and maggies to µJy
WIDE, NARROW = 11.16, 3.64  # figure widths; 100 CSS pixels per inch
DRAWS, SEED = 6000, 1
SAMPLES = [("347", "Current 347"), ("546", "All 546"), ("young_cut", "Under 10 % of mass formed in the last 1 Gyr")]
STYLE = {**sf.FIT_FIGURE_RCPARAMS, "font.size": 9.5, "legend.fontsize": 9, "text.color": INK, "axes.labelcolor": INK,
         "axes.edgecolor": INK, "xtick.color": INK, "ytick.color": INK, "legend.frameon": False}


def read(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


def folders(run):
    return {p.parent.name.split("-", 1)[1]: p.parent for p in run.glob("**/ceridwen_derived_outputs.h5")}


def png(fig):
    """(base64 PNG with a clear background and 160 colours, width, height in CSS pixels)."""
    raw, small = io.BytesIO(), io.BytesIO()
    fig.savefig(raw, dpi=200, transparent=True)
    plt.close(fig)
    image = Image.open(raw).convert("RGBA").quantize(160, method=Image.Quantize.FASTOCTREE)
    image.save(small, "PNG", optimize=True)
    return base64.b64encode(small.getvalue()).decode(), image.width // 2, image.height // 2


def clock_panel(job):
    """Mass weighted age against redshift for one sample, with the old and the new clock."""
    from clock_report import clock
    key, rows = job
    mpl.rcParams.update(STYLE)
    z, universe, old, new = (np.array([float(r[k]) for r in rows]) for k in ("z", "planck18_age_gyr", "old_age_gyr", "new_age_gyr"))
    refitted = np.array([r["refitted"] == "True" for r in rows])
    inside = {v: np.array([r[f"{v}_in_{key}"] == "True" for r in rows]) for v in ("old", "new")}
    fig, ax = plt.subplots(figsize=(NARROW, 3.3))
    rest = inside["new"] & ~refitted
    ax.scatter(z[rest], new[rest], s=6, color=GREY, alpha=.55, linewidths=0)
    both = inside["old"] & inside["new"] & refitted
    ax.vlines(z[both], old[both], new[both], color=NEW, lw=.7)
    pick = inside["old"] & refitted
    ax.scatter(z[pick], old[pick], s=15, facecolors="none", edgecolors=OLD, linewidths=1)
    pick = inside["new"] & refitted
    ax.scatter(z[pick], new[pick], s=8, color=NEW, linewidths=0)
    for v, age, color, width in (("old", old, OLD, 4), ("new", new, NEW, 1.5)):
        curve = clock(z[inside[v]], age[inside[v]], universe[inside[v]])["curve"]
        ax.plot([p["z"] for p in curve], [p["fit"] for p in curve], color=color, lw=width, zorder=4)
    ax.plot([p["z"] for p in curve], [p["universe"] for p in curve], color=INK, lw=1.3, ls=(0, (5, 3)), zorder=4)
    ages = np.concatenate([old, new])
    ax.set(xlabel="redshift", ylabel="mass weighted age [Gyr]", xlim=(z.min() - .02, z.max() + .02),
           ylim=(np.floor(ages.min()), np.ceil(ages.max())))
    fig.tight_layout(pad=.4)
    return png(fig)


def fit(folder):
    """One stored fit in µJy, with equally weighted posterior draws."""
    g = load_galaxy(folder)
    s, p = g.derived_spec, g.derived_phot
    w = posterior_weights(g)
    i = np.random.default_rng(SEED).choice(len(w), DRAWS, p=w)
    edges = g.sfh_edges_gyr
    ratios = g.samples["logsfr_ratios"].reshape(len(w), -1)[i]
    mass = 10 ** -np.concatenate([np.zeros((DRAWS, 1)), np.cumsum(ratios, 1)], 1) * np.diff(edges)
    mass /= mass.sum(1, keepdims=True)
    x = {k: v.reshape(len(w), -1)[i, 0] for k, v in g.samples.items()}
    columns = [
        (r"$\log_{10}(M_\star/M_\odot)$", x["logmass"]), (r"$[\mathrm{Fe}/\mathrm{H}]$", x["logzsol"]),
        (r"$[\alpha/\mathrm{Fe}]$", x["afe"]), (r"$[\mathrm{C}/\mathrm{Fe}]$", x["cfe"]),
        (r"$[\mathrm{N}/\mathrm{Fe}]$", x["nfe"]), (r"$\tau_{\mathrm{diffuse}}$", x["diffuse_tau_noll"]),
        (r"$f_{\mathrm{calib}}\ [\%]$", 100 * np.exp(x["log_f_calib"])),
        (r"$\sigma_\star\ [\mathrm{km\,s^{-1}}]$", x["sigma_smooth"]),
        (r"$t_{\mathrm{MW}}\ [\mathrm{Gyr}]$", (mass * (edges[1:] + edges[:-1]) / 2).sum(1))]
    return {
        "z": g.z, "wave": g.spec["wavelength"], "mask": s["mask"].astype(bool),
        "flux": s["observed"] * SPECTRUM, "error": s["uncertainty"] * SPECTRUM,
        "model": [s[f"posterior_{q}"] * SPECTRUM for q in ("q16", "q50", "q84")],
        "filters": g.phot["filters"], "band_wave": p["wavelength"] * 1e-4, "bands": p["observed"] * PHOTOMETRY,
        "band_error": p["uncertainty"] * PHOTOMETRY, "band_pull": p["pull"],
        "band_model": [p[f"posterior_{q}"] * PHOTOMETRY for q in ("q16", "q50", "q84")],
        "edges": edges, "sfr": np.quantile(mass / np.diff(edges), (.16, .5, .84), axis=0), "columns": columns}


def outside(ax, x, y, low, high, **style):
    """Points inside (low, high) as dots, and points beyond as triangles on the edge."""
    pad = .035 * (high - low)
    for pick, marker, at in (((y >= low) & (y <= high), "o", y), (y > high, "^", np.full(len(y), high - pad)),
                             (y < low, "v", np.full(len(y), low + pad))):
        if pick.any():
            ax.scatter(x[pick], at[pick], marker=marker, s=16 if marker == "o" else 34, linewidths=0, **style)


def draw_spectrum(ax, old, new, low, high):
    wave, used = new["wave"], new["mask"]
    removed = old["mask"] & ~used
    cut = lambda values, mask: np.where(mask, values, np.nan)  # noqa: E731
    ax.fill_between(wave, cut(new["flux"] - new["error"], used), cut(new["flux"] + new["error"], used), color=INK, alpha=.13, lw=0)
    ax.plot(wave, cut(new["flux"], used), color=INK, lw=.6, label=r"LEGA-C, $1\sigma$")
    for f, color, name, width in ((old, OLD, "old fit", 2.6), (new, NEW, "new fit", 1.2)):
        if np.isfinite(f["model"][1][f["mask"]]).any():
            ax.fill_between(wave, cut(f["model"][0], f["mask"]), cut(f["model"][2], f["mask"]), color=color, alpha=.25, lw=0)
            ax.plot(wave, cut(f["model"][1], f["mask"]), color=color, lw=width, label=name)
    ax.set_ylim(low, high)
    if removed.any():
        outside(ax, wave[removed], new["flux"][removed], low, high, color=BAD, zorder=5)
        ax.scatter([], [], s=16, color=BAD, linewidths=0, label="removed pixel")


def spectrum_figures(old, new):
    wave, used = new["wave"], new["mask"]
    shown = [new["flux"][used], *(f["model"][1][f["mask"]] for f in (old, new))]
    shown = np.concatenate([v[np.isfinite(v)] for v in shown])
    low, high = np.percentile(shown, (.1, 99.9))
    low, high = low - .14 * (high - low), high + .14 * (high - low)
    first, last = wave[used].min() - 8, wave[used].max() + 8
    flux, observed, rest = r"$F_\nu$ [$\mu$Jy]", r"observed vacuum wavelength [$\mathrm{\AA}$]", r"rest-frame vacuum wavelength [$\mathrm{\AA}$]"

    fig, ax = plt.subplots(figsize=(WIDE - 1.6, 4.1))
    draw_spectrum(ax, old, new, low, high)
    ax.set(xlim=(first, last), ylabel=flux)
    sf.mark_absorption_features(ax, new["z"], xlabel=observed)
    sf.mark_rest_wavelength_axis(ax, new["z"], label=rest)
    fig.legend(*ax.get_legend_handles_labels(), loc="lower center", ncol=4)
    sf.spectral_tight_layout(fig, rect=(0, .07, 1, 1))
    wide = png(fig)

    fig, axes = plt.subplots(3, 1, figsize=(NARROW, 7.6))
    cuts = np.linspace(first, last, 4)
    for ax, a, b in zip(axes, cuts, cuts[1:]):
        draw_spectrum(ax, old, new, low, high)
        ax.set(xlim=(a, b), ylabel=flux)
        ax.xaxis.set_major_locator(mpl.ticker.MaxNLocator(4))
        sf.mark_absorption_features(ax, new["z"], show_labels=False, xlabel=observed if ax is axes[-1] else None)
        sf.mark_rest_wavelength_axis(ax, new["z"], label=rest if ax is axes[0] else "")
    lines = [mpl.lines.Line2D([], [], color=sf.FEATURE_COLORS[k], lw=2, label=name) for k, name in sf.MARKED_FEATURES
             if any((p.get_gid() or "").endswith(":" + k) for ax in axes for p in ax.patches)]
    handles = axes[0].get_legend_handles_labels()[0]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .035), ncol=2, columnspacing=1.4)
    fig.legend(handles=lines, loc="lower center", ncol=4, columnspacing=1.2, handlelength=1.2)
    fig.tight_layout(rect=(0, .105, 1, 1), pad=.4, h_pad=.8)
    return wide, png(fig)


def band_name(name):
    return name if name.startswith("hsc_") else {"us_9301": "us"}.get("_".join(name.split("_")[-2:]), name.split("_")[-1])


def photometry_figures(old, new, removed):
    wave, flux, error = new["band_wave"], new["bands"], new["band_error"]
    names = [band_name(f) for f in new["filters"]]
    bad = np.array([f in removed for f in new["filters"]])
    span = [new["wave"][new["mask"]].min() * 1e-4, new["wave"][new["mask"]].max() * 1e-4]
    models = [(f, color, name, side) for f, color, name, side in ((old, OLD, "old fit", -1), (new, NEW, "new fit", 1))
              if np.isfinite(f["band_model"][1]).any()]
    positive = np.concatenate([flux[flux > 0], *(f["band_model"][1] for f, *_ in models)])
    low, high = positive[positive > 0].min() / 1.6, positive.max() * 1.5
    pulls = np.concatenate([np.abs(f["band_pull"][np.isfinite(f["band_pull"]) & (~bad | (f is old))]) for f, *_ in models])
    images = []
    for wide in (True, False):
        fig = plt.figure(figsize=(WIDE, 5) if wide else (NARROW, 4.7))
        grid = fig.add_gridspec(3, 1, height_ratios=(3, .85, 1.15) if wide else (3, .12, 1.15), hspace=0)
        ax, rail, below = (fig.add_subplot(grid[0]), fig.add_subplot(grid[1]), fig.add_subplot(grid[2]))
        limits = wave.min() * (.93 if wide else .88), wave.max() * (1.08 if wide else 1.14)
        shift = 1 + (.0052 if wide else .013)
        for panel in (ax, rail, below):
            panel.set(xscale="log", xlim=limits)
        for panel in (ax, below):
            panel.axvspan(*span, color=GREY, alpha=.18, lw=0, label="spectrum" if panel is ax else None)
        for pick, color, name in ((~bad, INK, r"COSMOS, $1\sigma$"), (bad, BAD, "removed band")):
            if pick.any():
                ax.errorbar(wave[pick], flux[pick], error[pick], fmt="o", ms=3.4 if wide else 2.8, color=color, elinewidth=1, label=name, zorder=3)
                faint = pick & (flux <= 0)
                ax.scatter(wave[faint], np.full(faint.sum(), low * 1.12), marker="v", s=26, color=color, linewidths=0)
        for f, color, name, side in models:
            at, (q16, q50, q84) = wave * shift ** side, f["band_model"]
            ax.errorbar(at, q50, [q50 - q16, q84 - q50], fmt="_", ms=5 if wide else 3.5, mew=1.8, color=color, elinewidth=.9, label=name, zorder=2)
            drawn = ~bad | (f is old)
            below.scatter(at[drawn], f["band_pull"][drawn], s=13 if wide else 8, color=color, linewidths=0, zorder=2)
        ax.set(yscale="log", ylim=(low, high), ylabel=r"$F_\nu$ [$\mu$Jy]")
        sf.set_plain_log_ticks(ax.yaxis, [t for t in (.01, .03, .1, .3, 1, 3, 10, 30, 100, 300, 1000) if low < t < high])
        ax.tick_params(labelbottom=False)
        ax.legend(loc="lower right", handletextpad=.5)
        reach = max(3.5, 1.12 * pulls.max())
        below.axhline(0, color=GREY, lw=.8, zorder=1)
        below.set(ylim=(-reach, reach), ylabel="pull", xlabel=r"observed vacuum wavelength [$\mu$m]")
        ticks = (.4, .5, .6, .8, 1, 1.5, 2, 3, 4) if wide else (.4, .6, 1, 2, 4)
        sf.set_plain_log_ticks(ax.xaxis, ticks)
        sf.set_plain_log_ticks(below.xaxis, ticks)
        top = sf.mark_rest_wavelength_axis(ax, new["z"], label=r"rest-frame vacuum wavelength [$\mu$m]")
        sf.set_plain_log_ticks(top.xaxis, [t for t in ((.2, .25, .3, .4, .5, .6, .8, 1, 1.5, 2, 2.5) if wide else (.25, .4, .6, 1, 2))
                                           if limits[0] < t * (1 + new["z"]) < limits[1]])
        rail.set_ylim(0, 1)
        rail.axis("off")
        fig.tight_layout(pad=.4, h_pad=0)
        if wide:
            order = np.argsort(wave)
            sf._draw_label_rail(rail, wave[order], [names[i] for i in order])
            for text, i in zip(rail.texts, order):
                text.set_color(BAD if bad[i] else INK)
        else:
            for k, i in enumerate(np.flatnonzero(bad)):
                side = 1 if flux[i] > new["band_model"][1][i] else -1  # the label goes away from the model
                edge = wave[i] > limits[1] / 2.5  # right-aligned here, clear of the axis and of the next label
                ax.annotate(names[i], (wave[i], max(flux[i], low * 1.12)), (4 * edge, side * (5 + 11 * (k % 2) * (not edge))), textcoords="offset points",
                            color=BAD, ha="right" if edge else "center", va="bottom" if side > 0 else "top")
        images.append(png(fig))
    return images


def history_figures(old, new):
    images = []
    for size in ((5.2, 3.9), (NARROW, 3.1)):
        fig, ax = plt.subplots(figsize=size)
        ax.stairs(new["sfr"][2], new["edges"], baseline=new["sfr"][0], fill=True, color=NEW, alpha=.17, lw=0)
        for bound in old["sfr"][[0, 2]]:
            ax.stairs(bound, old["edges"], baseline=None, color=OLD, lw=.9, ls=(0, (3, 1.5)))
        for f, color, name in ((old, OLD, "old fit"), (new, NEW, "new fit")):
            ax.stairs(f["sfr"][1], f["edges"], baseline=None, color=color, lw=2, label=f"{name}, 16–84 %")
        middle, top = np.concatenate([old["sfr"][1], new["sfr"][1]]), max(old["sfr"][2].max(), new["sfr"][2].max())
        ax.set(yscale="log", xlim=(0, new["edges"][-1]), ylim=(max(1e-5, middle[middle > 0].min() * .4), top * 1.6),
               xlabel="lookback time [Gyr]", ylabel=r"SFR / formed mass [Gyr$^{-1}$]")
        ax.xaxis.set_major_locator(mpl.ticker.MultipleLocator(3))
        ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=2, borderpad=0, borderaxespad=.5)
        fig.tight_layout(pad=.4)
        images.append(png(fig))
    return images


def inner_ticks(low, high):
    """Round tick values at least 15 % of the axis away from its ends, so that neighbouring panels' labels stay apart."""
    for bins in range(3, 12):
        ticks = mpl.ticker.MaxNLocator(bins).tick_values(low, high)
        ticks = ticks[(ticks > low + .15 * (high - low)) & (ticks < high - .15 * (high - low))]
        if len(ticks) > 1:
            break
    return ticks


def corner_figure(old, new):
    size = len(new["columns"])
    values = {id(f): np.column_stack([v for _, v in f["columns"]]) for f in (old, new)}
    both = np.concatenate(list(values.values()))
    low, high = np.percentile(both, (.1, 99.9), axis=0)
    limits = list(zip(low - .02 * (high - low), high + .02 * (high - low)))
    fig = plt.figure(figsize=(WIDE, WIDE))
    for f, color in ((old, OLD), (new, NEW)):
        corner.corner(values[id(f)], fig=fig, range=limits, bins=36, color=color, smooth=1.6, smooth1d=1.2, levels=(.68, .95),
                      plot_datapoints=False, plot_density=False, no_fill_contours=True, max_n_ticks=3, labelpad=.08,
                      labels=[label for label, _ in f["columns"]], label_kwargs={"fontsize": 11},
                      hist_kwargs={"linewidth": 1.5}, contour_kwargs={"linewidths": 1.2})
    axes = np.array(fig.axes).reshape(size, size)
    for k in range(size):
        ax = axes[k, k]
        ax.set_ylim(0, 1.08 * max(line.get_ydata().max() for line in ax.lines))
        ax.text(0, 1.43, new["columns"][k][0], transform=ax.transAxes, fontsize=10)
        for f, color, y in ((old, OLD, 1.25), (new, NEW, 1.07)):
            q16, q50, q84 = np.quantile(f["columns"][k][1], (.16, .5, .84))
            width = q84 - q16
            digits = 0 if width > 5 else 1 if width > 1 else 2 if width > .03 else 3
            ax.text(0, y, rf"${q50:.{digits}f}^{{+{q84 - q50:.{digits}f}}}_{{-{q50 - q16:.{digits}f}}}$", transform=ax.transAxes, color=color, fontsize=9.5)
    for row in range(size):
        for column in range(row + 1):
            ax = axes[row, column]
            ax.tick_params(labelsize=8.5)
            ax.set_xticks(inner_ticks(*limits[column]))
            if row > column:
                ax.set_yticks(inner_ticks(*limits[row]))
    fig.subplots_adjust(left=.065, bottom=.07, right=.995, top=.948, wspace=.05, hspace=.05)
    return png(fig)


def galaxy(job):
    row, bands, old_folder, new_folder = job
    mpl.rcParams.update(STYLE)
    old, new = fit(old_folder), fit(new_folder)
    away = max(abs(np.median(f["columns"][-1][1]) - float(row[f"{v}_age_gyr_q50"])) for v, f in (("old", old), ("new", new)))
    print(f"{row['target']}: {(old['mask'] & ~new['mask']).sum()} pixels removed (list {row['pixels_removed']}), "
          f"median age within {away:.2f} Gyr of ages.csv", flush=True)
    return {"spectrum": spectrum_figures(old, new), "photometry": photometry_figures(old, new, bands),
            "history": history_figures(old, new), "corner": corner_figure(old, new),
            "no_old_model": not np.isfinite(old["model"][1]).any()}


def number(value, digits, sign=False):
    value = round(float(value), digits)
    return f"{value:{'+' if sign and value else ''}z.{digits}f}".replace("-", "−")


def image(picture, alt, narrow=None):
    data, width, height = picture
    source = f'<source media="(max-width:680px)" srcset="data:image/png;base64,{narrow[0]}" width="{narrow[1]}" height="{narrow[2]}">' if narrow else ""
    return f'<picture>{source}<img src="data:image/png;base64,{data}" width="{width}" height="{height}" alt="{html.escape(alt)}"></picture>'


def clock_section(rows, panels):
    body = ""
    for (_, name), r in zip(SAMPLES, rows):
        n = r["n_new"] if r["n_old"] == r["n_new"] else f"{r['n_old']} old, {r['n_new']} new"
        cells = (("Galaxies", n), *((k.capitalize(), f"{number(r[k], 3, k == 'change')} ± {number(r[k + '_error'], 3)}") for k in ("old", "new", "change")))
        body += f'<tr><th scope="row">{name}</th>' + "".join(f'<td data-name="{a}">{b}</td>' for a, b in cells) + "</tr>"
    mark = lambda inner: f'<svg width="22" height="12" viewBox="0 0 22 12" aria-hidden="true">{inner}</svg>'  # noqa: E731
    key = [(mark('<circle cx="11" cy="6" r="3.6" fill="none" stroke="var(--old)" stroke-width="1.6"/>'), "refitted, old"),
           (mark('<circle cx="11" cy="6" r="3" fill="var(--new)"/>'), "refitted, new"),
           (mark('<circle cx="11" cy="6" r="2.6" fill="var(--grey)"/>'), "not refitted"),
           (mark('<path d="M0 6h22" stroke="var(--old)" stroke-width="4"/>'), "old clock"),
           (mark('<path d="M0 6h22" stroke="var(--new)" stroke-width="2"/>'), "new clock"),
           (mark('<path d="M0 6h22" stroke="var(--ink)" stroke-width="1.6" stroke-dasharray="6 3"/>'), "Planck18 age of the Universe")]
    return f"""<h2>Clock</h2>
<table class="clock"><caption>Slope of mass weighted age against the Planck18 age of the Universe</caption>
<thead><tr><th scope="col">Sample</th><th scope="col">Galaxies</th><th scope="col">Old</th><th scope="col">New</th><th scope="col">Change</th></tr></thead>
<tbody>{body}</tbody></table>
<ul class="key">{"".join(f"<li>{a}{b}</li>" for a, b in key)}</ul>
<div class="panels">{"".join(f"<section><h3>{name}</h3>{image(p, f'Mass weighted age against redshift, {name}')}</section>" for (_, name), p in zip(SAMPLES, panels))}</div>"""


def changes_section(rows, linked):
    ends = [float(r[f"{v}_age_gyr_{q}"]) for r in rows for v in ("old", "new") for q in ("q16", "q84")]
    low, high = np.floor(min(ends)), np.ceil(max(ends))
    at = lambda v: f"{100 * (float(v) - low) / (high - low):.2f}%"  # noqa: E731
    ticks = [t for t in range(int(low), int(high) + 1) if t % 2 == 0]
    axis = "".join(f'<i style="left:{at(t)}">{t}</i>' for t in ticks if t < high - .04 * (high - low))
    grid = "".join(f'<i style="left:{at(t)}"></i>' for t in ticks)
    items = []
    for r in rows:
        marks, words = "", []
        for v in ("old", "new"):
            q16, q50, q84 = (r[f"{v}_age_gyr_{q}"] for q in ("q16", "q50", "q84"))
            width = f"{100 * (float(q84) - float(q16)) / (high - low):.2f}%"
            hollow = " open" if v == "new" and r["new_fit_passes"] != "True" else ""
            marks += f'<b class="{v}" style="left:{at(q16)};width:{width}"></b><s class="{v}{hollow}" style="left:{at(q50)}"></s>'
            words.append(f"{v} {float(q50):.2f} ({float(q16):.2f} to {float(q84):.2f}) Gyr")
        name = f'<a href="#{r["target"]}">{r["target"]}</a>' if r["target"] in linked else r["target"]
        items.append(f'<li><span>{name}</span><div class="track" role="img" aria-label="{", ".join(words)}">{grid}{marks}</div>'
                     f'<span>{number(r["age_change_gyr"], 2, True)}</span></li>')
    half = (len(items) + 1) // 2
    head = f'<div class="axis"><span></span><div>{axis}</div><span>change</span></div>'
    failed = '<li><s class="new open"></s>new fit fails its checks</li>' if any(r["new_fit_passes"] != "True" for r in rows) else ""
    return f"""<h2>Age changes</h2>
<div class="over"><p>Mass weighted age [Gyr], median and 16–84 %</p>
<ul class="key"><li><s class="old"></s>old</li><li><s class="new"></s>new</li>{failed}</ul></div>
<div class="ages">{"".join(f'<div>{head}<ol start="{first + 1}">{"".join(items[first:first + half])}</ol></div>' for first in (0, half))}</div>"""


def galaxy_section(row, bands, figures):
    name = row["target"]
    age = lambda v: (f'<span class="{v}"><s class="{v}"></s>{v} {float(row[v + "_age_gyr_q50"]):.2f}'  # noqa: E731
                     f'<span class="pm"><sup>+{float(row[v + "_age_gyr_q84"]) - float(row[v + "_age_gyr_q50"]):.2f}</sup>'
                     f'<sub>−{float(row[v + "_age_gyr_q50"]) - float(row[v + "_age_gyr_q16"]):.2f}</sub></span> Gyr</span>')
    removed = [f"{row['pixels_removed']} pixels"] * (row["pixels_removed"] != "0") + [band_name(b) for b in bands]
    facts = [f"z = {float(row['z']):.4f}", f"S/N {row['sn']}", ", ".join(removed) + " removed"] + ["old fit has no model fluxes"] * figures["no_old_model"]
    wide = lambda key, what: image(figures[key][0], f"{name} {what}, old and new fit", figures[key][1])  # noqa: E731
    return f"""<section class="gal" id="{name}"><h3>{name}</h3>
<p class="age">{age("old")}{age("new")}</p><p>{"".join(f"<span>{f}</span>" for f in facts)}</p>
{wide("spectrum", "spectrum")}
{wide("photometry", "photometry")}
<div class="post"><div class="sfh">{wide("history", "star formation history")}</div>
<div class="corner" tabindex="0" role="region" aria-label="{name} corner plot">{image(figures["corner"], f"{name} corner plot, old and new fit")}</div></div></section>"""


CSS = """
:root{color-scheme:light dark;--paper:#fafaf8;--ink:#1c2024;--ink-2:#4b535b;--rule:#d9dcd6;--link:#3f5570;--fig:none;
  --old:#d07a00;--new:#1560a6;--grey:#9aa0a5;--sans:system-ui,-apple-system,sans-serif}
@media (prefers-color-scheme:dark){:root{--paper:#1b1f23;--ink:#e4e2dc;--ink-2:#aeb2b6;--rule:#3a4147;--link:#8fa9c6;
  --old:#f0a63c;--new:#74b4f2;--grey:#7f868c;--fig:invert(1) hue-rotate(180deg)}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0 auto;max-width:1180px;padding:44px 32px 96px;background:var(--paper);color:var(--ink);
  font:18px/1.5 Newsreader,Georgia,serif;font-variant-numeric:lining-nums tabular-nums}
h1,h2,h3{font-weight:500;line-height:1.15;margin:0;text-wrap:balance}
h1{font-size:2.3rem;letter-spacing:-.015em}
h2{font-size:1.55rem;letter-spacing:-.01em;margin-top:64px}
h1+h2{margin-top:40px}
h3{font-size:1.1rem}
p{margin:0}
a{color:var(--link);text-underline-offset:.18em;text-decoration-thickness:1px}
:focus-visible{outline:2px solid var(--link);outline-offset:3px}
img{display:block;max-width:100%;height:auto;filter:var(--fig)}
.old{--c:var(--old)}.new{--c:var(--new)}
s{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--c);text-decoration:none}
s.open{background:var(--paper);border:2px solid var(--c)}

.clock{border-collapse:collapse;width:100%;max-width:860px;margin-top:8px;font-size:1rem}
.clock caption{text-align:left;color:var(--ink-2);padding-bottom:10px}
.clock th{font-weight:400;text-align:left}
.clock th,.clock td{padding:7px 20px 7px 0;white-space:nowrap}
.clock thead th{color:var(--ink-2);border-bottom:1px solid var(--rule)}
.key{display:flex;flex-wrap:wrap;gap:4px 20px;margin:0;padding:0;list-style:none;color:var(--ink-2);font:14px/1.4 var(--sans)}
.key li{display:flex;align-items:center;gap:7px;white-space:nowrap}
.clock+.key{margin-top:30px}
.panels{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px 26px;margin-top:20px}
.panels{align-items:end}
.panels h3{margin-bottom:8px}

.over{display:flex;flex-wrap:wrap;gap:4px 28px;align-items:baseline;margin-top:8px;color:var(--ink-2)}
.ages{display:grid;grid-template-columns:1fr 1fr;gap:0 56px;margin-top:10px;font:14px/1 var(--sans);font-variant-numeric:tabular-nums}
.ages ol{list-style:none;margin:0;padding:0}
.ages li,.axis{display:grid;grid-template-columns:6.6em minmax(0,1fr) 3.4em;column-gap:12px;align-items:center;height:26px}
.ages li>:last-child,.axis>:last-child{text-align:right}
.axis{position:sticky;top:0;z-index:2;height:32px;background:var(--paper);color:var(--ink-2);border-bottom:1px solid var(--rule)}
.axis div{position:relative;height:1em}
.axis i{position:absolute;transform:translateX(-50%);font-style:normal}
.track{position:relative;align-self:stretch}
.track i{position:absolute;inset:0 auto;width:1px;background:var(--rule)}
.track b{position:absolute;height:2px;background:var(--c)}
.track s{position:absolute;margin-left:-4px}
.track b.old{top:8px}.track s.old{top:5px}
.track b.new{top:17px}.track s.new{top:14px}

.gal{border-top:1px solid var(--ink-2);padding-top:12px;margin-top:22px;scroll-margin-top:12px}
.gal+.gal{margin-top:72px}
.gal h3{font-size:1.35rem}
.gal p{font:14px/1.6 var(--sans);color:var(--ink-2)}
.gal p>span{display:inline-block;margin-right:1.1em}
.gal .age{font-size:16px;color:var(--ink);margin-top:4px}
.age s{margin-right:7px}
.pm{display:inline-flex;flex-direction:column;vertical-align:middle;font-size:11px;line-height:1.15;margin-left:3px}
.pm sup,.pm sub{font-size:inherit;vertical-align:baseline;position:static}
.gal>picture{display:block;margin-top:22px}
.post{position:relative;margin-top:26px}
.sfh{position:absolute;right:0;top:0;width:46.6%;z-index:1}

@media (max-width:980px){.panels{grid-template-columns:repeat(2,minmax(0,1fr))}.ages{gap:0 32px}}
@media (max-width:680px){
  body{padding:28px 18px 64px}
  h1{font-size:1.85rem}
  .panels,.ages{grid-template-columns:minmax(0,1fr)}
  .ages>div+div .axis{margin-top:0}
  .clock thead{display:none}
  .clock,.clock tbody,.clock tr,.clock th,.clock caption{display:block}
  .clock tr{display:grid;grid-template-columns:repeat(3,1fr);gap:4px 10px;padding:12px 0;border-top:1px solid var(--rule)}
  .clock th{grid-column:1/-1;padding:0;white-space:normal;font-weight:500}
  .clock td{padding:0}
  .clock td:nth-child(2){grid-column:1/-1;color:var(--ink-2)}
  .clock td:nth-child(2)::after{content:" galaxies"}
  .clock td:nth-child(n+3)::before{content:attr(data-name);display:block;color:var(--ink-2);font:13px/1.3 var(--sans)}
  .sfh{position:static;width:auto}
  .corner{overflow-x:auto;margin:22px -18px 0;padding:0 18px}
  .corner img{max-width:none;width:900px}
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=HERE, help="folder with the three CSV files and the new fits")
    parser.add_argument("--output", type=Path, default=HERE / "refit.html")
    args = parser.parse_args()
    ages, members = read(args.data / "ages.csv"), read(args.data / "ages_546.csv")
    stored, fitted = {n: f for run in OLD_RUNS for n, f in folders(run).items()}, folders(args.data)
    largest = ages[:5]
    bands = [[b for b in r["bands_removed"].split("; ") if b] for r in largest]
    with Pool(5) as pool:
        galaxies = pool.map_async(galaxy, [(r, b, stored[r["target"]], fitted[r["target"]]) for r, b in zip(largest, bands)], chunksize=1)
        panels = pool.map(clock_panel, [(key, members) for key, _ in SAMPLES], chunksize=1)
        galaxies = galaxies.get()
    font = re.search(r"@font-face\{.*?\}", (HERE / "bad-data.html").read_text(), re.S).group(0)
    args.output.write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>LEGA-C refits without bad data</title>
<style>
{font}{CSS}</style>
</head>
<body>
<h1>LEGA-C refits without bad data</h1>
{clock_section(read(args.data / "clock.csv"), panels)}
{changes_section(ages, {r["target"] for r in largest})}
<h2>Five largest changes</h2>
{"".join(galaxy_section(*g) for g in zip(largest, bands, galaxies))}
</body>
</html>
""")
    print(f"{args.output}: {len(ages)} refits, {args.output.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
