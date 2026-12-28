"""Four figures and index.html for the order 6 test, from comparison.csv, clock.csv, summary.csv, residuals.csv and look.csv.

    MPLBACKEND=Agg nice -n 5 ceridwen/.venv/bin/python results/legac-order6-2026-12-28/figures.py

Each figure is drawn twice, for a 720 px column and for a phone, and embedded in the page.
"""
import base64
import html
import io
import re
from pathlib import Path

import h5py
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from matplotlib.patheffects import withStroke
from matplotlib.ticker import MultipleLocator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STYLE = Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle"
C10, C6, INK, GREY = "#A36F00", "#2271B5", "#222222", "#5A5F66"
COLOUR = {"10": C10, "6": C6}
NUMBER = r"[+−]?\d[\d.,]*(?: ± [\d.]*\d)?(?: (?:Å|Gyr|%))|[+−]?\d[\d.]* ± [\d.]*\d|order \d+"  # kept on one line in the text
GALAXIES = {"M7_124875": "Nearest", "M13_243871": "Near the median", "M10_217653": "Farthest"}

d = pd.read_csv(HERE / "comparison.csv")
clocks = pd.read_csv(HERE / "clock.csv", index_col=["fit", "sample"])
summary = pd.read_csv(HERE / "summary.csv", index_col="quantity")
res = pd.read_csv(HERE / "residuals.csv")
look = pd.read_csv(HERE / "look.csv")
Z = d.groupby("third").z.median()
MAIN = clocks.loc[("weighted", "all")]


def signed(v, n):
    v = round(v, n)
    return f"{v:+.{n}f}".replace("-", "−") if v else f"{0:.{n}f}"


def clock(phone):
    """All galaxies at order 6 above; below, a close-up of the binned means and the weighted lines of both orders."""
    fig, (full, close) = plt.subplots(2, 1, figsize=(3.58, 6.3) if phone else (7.2, 7.2), sharex=True, height_ratios=(1, 1.35))
    x = np.array([d.universe.min(), d.universe.max()])
    full.scatter(d.universe, d.age_6, s=9 if phone else 14, color=C6, alpha=.32, lw=0)
    bins, ends = d.groupby(pd.cut(d.z, [.6, .65, .7, .75, .8, .85, .9, 1.0]), observed=True), {}
    for n, side in (("10", -1), ("6", 1)):
        y = MAIN["age_there_" + n] + MAIN["order_" + n] * (x - MAIN.universe_mean)
        for ax in (full, close) if n == "6" else (close,):
            ax.plot(x, y, color=COLOUR[n], lw=1.6)
        close.errorbar(bins.universe.mean() + side * (.022 if phone else .014), bins["age_" + n].mean(), bins["age_" + n].sem(), fmt="o", ms=5 if phone else 6,
                       color=COLOUR[n], elinewidth=1.4, capsize=3, capthick=1.4)
        ends[n] = y[1]
    limits = (6.4, 9.8)
    full.axhspan(*limits, color="#E4E7EA", lw=0, zorder=0)
    full.set(ylim=(2.5, 14), xlim=(5.8, 7.94))
    close.set(ylim=limits, xlabel="Age of the Universe (Gyr)")
    full.yaxis.set_major_locator(MultipleLocator(2))
    close.yaxis.set_major_locator(MultipleLocator(1))
    close.xaxis.set_major_locator(MultipleLocator(.5))
    for ax, name in ((full, "468 galaxies, order 6"), (close, "Close-up, binned means")):
        ax.text(.02, .96, name, transform=ax.transAxes, va="top", fontsize=10 if phone else 11, color=INK)
    end_labels(close, ends, .2, 9 if phone else 10)
    top = full.secondary_xaxis("top")
    z = [.6, .7, .8, .9] if phone else [.6, .65, .7, .75, .8, .85, .9, .95]
    top.set_xticks(Planck18.age(z).value, [f"{v:g}" for v in z])
    top.set_xlabel("Redshift")
    fig.supylabel("Mass weighted age (Gyr)", fontsize=10)
    return fig


SLICES = d.assign(change=d.age_6 - d.age_10).groupby(np.floor(d.z / .01).astype(int)).change.agg(["size", "mean", "sem"]).query("size > 7")


def shift(phone):
    """Change of age against redshift; each step is the mean of one slice of 0.01."""
    fig, ax = plt.subplots(figsize=(3.58, 4.3) if phone else (7.2, 4.9))
    ax.axhspan(-.17, .17, color="#E4E7EA", lw=0, zorder=0)
    ax.axhline(0, color="#A0A4A8", lw=.8, zorder=1)
    ax.scatter(d.z, d.age_6 - d.age_10, s=8 if phone else 14, color="#8A9097", alpha=.55, lw=0, zorder=2)
    at = (SLICES.index + .5) / 100
    ax.errorbar(at, SLICES["mean"], SLICES["sem"], fmt="none", ecolor=INK, elinewidth=1.3, zorder=4)
    ax.hlines(SLICES["mean"], at - .005, at + .005, color=INK, lw=3, zorder=4)
    for i, side in ((66, -1), (67, 1)):
        m, e = SLICES.loc[i, ["mean", "sem"]]
        ax.annotate(signed(m, 2), ((i + .5) / 100, m + side * e), (0, side * 4), textcoords="offset points", ha="center", va="bottom" if side > 0 else "top",
                    fontsize=10 if phone else 11, color=INK, zorder=5, path_effects=[withStroke(linewidth=3, foreground="white")])
    ax.annotate("repeat\nnoise", (1, 0), (6, 0), xycoords=("axes fraction", "data"), textcoords="offset points", va="center", color=GREY, fontsize=9, annotation_clip=False)
    ax.set(xlim=(.595, 1.005), ylim=(-1.75, 2.5), xlabel="Redshift", ylabel="Change of age, order 6 − order 10 (Gyr)")
    ax.xaxis.set_major_locator(MultipleLocator(.1 if phone else .05))
    ax.yaxis.set_major_locator(MultipleLocator(1))
    return fig


def curve(t, n):
    """Observed wavelength and the 16, 50, 84 % curves over their own mean; NaN in masked stretches over 40 pixels."""
    with h5py.File(ROOT / t["folder" + n] / "ceridwen_derived_outputs.h5") as h:
        w, m = h["spectrum/wavelength"][:], h["spectrum/mask"][:] > 0
        q = np.array([h[f"calibration/polynomial_{k}"][:] for k in ("q16", "q50", "q84")])
    q /= q[1, m].mean()
    i = np.flatnonzero(m)
    q[:, :i[0]] = q[:, i[-1] + 1:] = np.nan
    for a, b in zip(i[:-1], i[1:]):
        if b - a > 40:
            q[:, a + 1:b] = np.nan
    return w[i[0]:i[-1] + 1], q[:, i[0]:i[-1] + 1]


def draw_curves(ax, t):
    """Both curves, labelled at their right-hand ends."""
    ends = {}
    for n in ("10", "6"):
        w, q = curve(t, n)
        ax.fill_between(w, q[0], q[2], color=COLOUR[n], alpha=.17, lw=0)
        ax.plot(w, q[1], color=COLOUR[n], lw=1.9)
        ends[n] = q[1, -1]
    ax.set_xlim(w[0], w[-1])
    return ends


def rest_axis(ax, z, label=True, step=100):
    top = ax.secondary_xaxis("top", functions=(lambda x: x / (1 + z), lambda x: x * (1 + z)))
    top.xaxis.set_major_locator(MultipleLocator(step))
    if label:
        top.set_xlabel("Rest-frame wavelength (Å)")
    return top


def end_labels(ax, ends, gap, fontsize=10):
    """Name the lines beside the right edge, at least `gap` apart in data units."""
    (a, ya), (b, yb) = sorted(ends.items(), key=lambda kv: kv[1])
    push = max(0, gap - (yb - ya)) / 2
    for n, y in ((a, ya - push), (b, yb + push)):
        ax.annotate(f"order {n}", (1, y), (6, 0), xycoords=("axes fraction", "data"), textcoords="offset points",
                    color=COLOUR[n], va="center", fontsize=fontsize, annotation_clip=False)


def polynomials_rows(phone=False):
    fig, axes = plt.subplots(3, 1, figsize=(3.58, 6.6) if phone else (7.2, 7.0), sharey=True)
    for ax, (name, where) in zip(axes, GALAXIES.items()):
        t = d[d.target == name].iloc[0]
        ends = draw_curves(ax, t)
        rest_axis(ax, t.z, ax is axes[0], 200 if phone else 100)
        ax.xaxis.set_major_locator(MultipleLocator(400 if phone else 200))
        ax.set_ylim(.84, 1.08)
        ax.yaxis.set_major_locator(MultipleLocator(.05))
        end_labels(ax, ends, .03 if phone else .022, 9 if phone else 10)
        ax.text(.97, .04, f"{where}, $z$ = {t.z:.3f}", transform=ax.transAxes, ha="right", va="bottom", fontsize=10 if phone else 11, color=INK)
    axes[-1].set_xlabel("Observed vacuum wavelength (Å)")
    axes[1].set_ylabel("Flux correction ÷ its mean")
    return fig


def residuals(phone):
    """The nearest and the farthest third over the full range and, beside it (below it on a phone), a close-up of the red edge."""
    if phone:
        fig, axes = plt.subplots(4, 1, figsize=(3.58, 8.6), sharey=True)
    else:
        fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.8), sharey=True, width_ratios=(1.9, 1))
    for (full, close), end, title in zip(axes.reshape(2, 2), ("near", "far"), ("Nearest third", "Farthest third")):
        for ax, name, limits in ((full, title, (4075, 4667)), (close, f"{title}, close-up" if phone else "Close-up", (4600, 4667))):
            ax.axvspan(4639, 4651, color="#E4E7EA", lw=0, zorder=0)
            ax.axhline(0, color=INK, lw=.8, zorder=1)
            for n in ("10", "6"):
                y, e = res[f"{end}_{n}"], res[f"{end}_{n}_se"]
                ax.fill_between(res.rest, y - e, y + e, color=COLOUR[n], alpha=.17, lw=0)
                ax.plot(res.rest, y, color=COLOUR[n], lw=1.2 if ax is full else 1.9)
            top = ax.secondary_xaxis("top", functions=(lambda x, z=Z[end]: x * (1 + z), lambda x, z=Z[end]: x / (1 + z)))
            top.xaxis.set_major_locator(MultipleLocator((400 if phone else 200) if ax is full else 50))
            if ax is full:
                top.set_xlabel(f"Observed wavelength at $z$ = {Z[end]:.2f} (Å)")
            ax.xaxis.set_major_locator(MultipleLocator((200 if phone else 100) if ax is full else 20))
            ax.set(xlim=limits, ylim=(-6, 7))
            ax.yaxis.set_major_locator(MultipleLocator(4))
            ax.text(.03, .96, name, transform=ax.transAxes, va="top", fontsize=10 if phone else 11)
        close.text(4645, -5.7, "4645 Å", ha="center", va="bottom", fontsize=9, color=INK)
        end_labels(close, {n: res[f"{end}_{n}"].iloc[-1] for n in ("10", "6")}, 1.6 if phone else 1.1, 9 if phone else 10)
    fig.supxlabel("Rest-frame wavelength (Å)", fontsize=10)
    fig.supylabel("Data − model (% of model flux)", fontsize=10)
    return fig


def png(fig):
    out = io.BytesIO()
    fig.savefig(out, format="png")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def picture(draw, alt):
    return (f'<picture><source media="(max-width: 760px)" srcset="{png(draw(True))}">'
            f'<img src="{png(draw(False))}" alt="{html.escape(alt)}"></picture>')


ROWS = [("age", "Age (Gyr)", 2), ("feh", "[Fe/H]", 3), ("afe", "[α/Fe]", 3), ("cfe", "[C/Fe]", 3), ("nfe", "[N/Fe]", 3),
        ("floor", "Noise floor (percentage points of flux)", 3), ("sigma", "Velocity dispersion (km/s)", 1),
        ("spec_chi2", "χ² of the spectrum", 1), ("phot_chi2", "χ² of the photometry", 1), ("lnz", "ln evidence", 1)]
SAMPLES = [("all", "All 468"), ("without the wrong flux scales", "Without 4 faint spectra"), ("young cut also at order 6", "Without 2 young galaxies")]


def numbers(caption, head, body):
    head = "".join(f'<th scope="col">{h}</th>' for h in head)
    return f'<div class="scroll" tabindex="0" role="region" aria-label="{caption}"><table class="numbers"><caption>{caption}</caption><thead><tr><td></td>{head}</tr></thead>{body}</table></div>'


def cell(v, e, n, sign=True):
    return f'<td><span class="v">{signed(v, n) if sign else f"{v:.{n}f}"}</span> ± <span class="e">{e:.{n}f}</span></td>'


def slopes():
    body = ""
    for fit, name in (("weighted", "Weighted"), ("unweighted", "Every galaxy with equal weight")):
        body += f'<tbody><tr><th scope="rowgroup" colspan="4" class="group">{name}</th></tr>'
        for sample, label in SAMPLES:
            c = clocks.loc[(fit, sample)]
            body += f'<tr><th scope="row">{label}</th>{cell(c.order_10, c.error_10, 2, False)}{cell(c.order_6, c.error_6, 2, False)}{cell(c.change, c.change_error, 2)}</tr>'
        body += "</tbody>"
    return numbers("Slope of the clock (Gyr of age per Gyr of cosmic time)", ("Order 10", "Order 6", "Change"), body)


def changes():
    body = "".join(f'<tr><th scope="row">{name}</th>{cell(s["mean"], s.mean_se, n)}{cell(s.per_gyr, s.per_gyr_se, n)}</tr>' for k, name, n in ROWS for s in [summary.loc[k]])
    return numbers("Order 6 minus order 10. Trend: change per Gyr of cosmic time", ("Mean change", "Trend per Gyr"), f"<tbody>{body}</tbody>")


# The spectrum misfits of look.csv, its notes in full words
NOTES = {
    "M3_106103": "Run of bad pixels below 4210 Å. Clearly worse at order 6: [N/Fe] goes from −0.26 to 0.93, [α/Fe] from 0.31 to 0.01.",
    "M9_214899": "Run of bad pixels at 4145 to 4180 Å, the same at order 10. [C/Fe] goes from 0.11 to 0.24.",
    "M8_117992": "The core of the G band, near 4310 Å, is deeper than the model. The age falls by 0.6 Gyr.",
    "M5_131942": "A trough at 4395 Å that the model does not have.",
    "M11_245864": "Bad pixels in the G band at 4305 Å, at both orders. [N/Fe] goes from 0.42 to 0.04; [α/Fe] from 0.34 to 0.48, now against its upper limit.",
    "M18_96327": "A broad bump at 4495 to 4510 Å that the model does not have, at both orders. [N/Fe] is against its upper limit at both.",
    "M8_119022": "Redward of 4420 Å the spectrum is much noisier than its errors, at both orders. [C/Fe] goes from 0.10 to −0.03.",
    "M30_65982": "Run of bad pixels with a bump at 4487 Å, the same at order 10.",
    "M12_96221": "Run of bad pixels with a bump at 4275 to 4297 Å, the same at order 10. [α/Fe] goes from 0.24 to −0.12, now against its lower limit.",
    "M16_31873": "Run of bad pixels with bumps at 4412 and 4447 Å, the same at order 10. The age goes from 10.1 to 11.5 Gyr.",
}


def misfits():
    body = "".join(f'<tr><th scope="row">{t.target}</th><td>{t.z:.3f}</td><td>{NOTES[t.target].replace(" Å", "&nbsp;Å")}</td></tr>' for t in look[look.spectrum == "no"].itertuples())
    return ('<table class="notes"><caption>The 10 galaxies that miss in the spectrum</caption><thead><tr><th scope="col">Galaxy</th><th scope="col"><i>z</i></th>'
            f'<th scope="col">What is off</th></tr></thead><tbody>{body}</tbody></table>')


CSS = """
:root{color-scheme:light;--paper:#fff;--ink:#222;--ink-2:#5a5f66;--rule:#d9dce0;--ten:#a36f00;--six:#2271b5;
 --text:Charter,"Bitstream Charter",Cambria,Georgia,serif;--label:"Helvetica Neue",Helvetica,Arial,sans-serif}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:18px/1.5 var(--text);-webkit-text-size-adjust:100%}
main{max-width:1168px;margin:0 auto;padding:48px 32px 88px}
h1{font-size:24px;line-height:1.25;margin:0 0 12px;text-wrap:balance}
h2{font-size:22px;line-height:1.25;margin:0 0 12px;text-wrap:balance}
p{margin:0 0 14px}
.lead{max-width:720px}
.ten,.six{text-decoration:underline 3px;text-underline-offset:4px;white-space:nowrap}
.ten{text-decoration-color:var(--ten)}.six{text-decoration-color:var(--six)}
.answer{font-size:34px;line-height:1.24;max-width:980px;margin:32px 0 0;text-wrap:balance}
.result{display:grid;grid-template-columns:minmax(0,720px) minmax(0,1fr);grid-template-rows:auto 1fr;column-gap:44px;margin-top:72px;align-items:start}
.result picture{grid-column:1;grid-row:1/3}.result h2{grid-column:2;grid-row:1}.words{grid-column:2;grid-row:2}
.result img{display:block;width:100%;height:auto}
.caption{font-size:16px;line-height:1.45;color:var(--ink-2)}
.rest{margin-top:72px}
.n{white-space:nowrap}
.scroll{overflow-x:auto}
.scroll:focus-visible,summary:focus-visible{outline:2px solid var(--six);outline-offset:3px}
table{border-collapse:collapse;font:15px/1.4 var(--label);font-variant-numeric:tabular-nums}
caption{text-align:left;color:var(--ink-2);padding-bottom:10px}
th{font-weight:400;text-align:left}
thead th{font-weight:500;vertical-align:bottom}
td,th{padding:7px 28px 7px 0;border-bottom:1px solid var(--rule);vertical-align:top}
.numbers{min-width:720px}
.numbers td,.numbers thead th{text-align:right;white-space:nowrap;padding:7px 0 7px 28px}
.numbers tbody th{white-space:nowrap}
.numbers .group{font-weight:500;padding-top:18px}
.numbers tbody:first-of-type .group{padding-top:7px}
.scroll+.scroll{margin-top:44px}
.e{display:inline-block;min-width:2.55em;text-align:left}
.notes th,.notes td:nth-child(2){white-space:nowrap}
.notes td:last-child{padding-right:0}
details{margin-top:28px;max-width:860px}
summary{cursor:pointer;font-size:20px;width:fit-content}
details p{margin:12px 0 18px;max-width:720px}
@media (max-width:1000px){.result{display:block}.result picture{display:block;max-width:720px}.words{margin-top:16px;max-width:720px}}
@media (max-width:760px){
 body{font-size:17px}main{padding:28px 16px 64px}.answer{font-size:26px;margin-top:24px}.result,.rest{margin-top:52px}
 .numbers{min-width:0;width:100%;font-size:14px}.numbers tbody th{white-space:normal;padding-right:0}.numbers tbody th:not(.group){min-width:80px;max-width:96px}
 .numbers td,.numbers thead th{padding-left:8px}.numbers thead th{white-space:normal}
 .notes{font-size:14px}.notes td,.notes th{padding-right:12px}}
@media print{.result{break-inside:avoid}}
"""


def section(figure, heading, caption, text=""):
    return (f'<section class="result"><h2>{heading}</h2>{figure}<div class="words"><p class="caption">{caption}</p>'
            + (f"<p>{text}</p>" if text else "") + "</div></section>")


def page():
    z, seen, w = d.lnz_6 - d.lnz_10, {k: (look[k] == "no").sum() for k in ("photometry", "spectrum", "posterior")}, MAIN
    age, change = summary.loc["age"], f"{signed(w.change, 2)} ± {w.change_error:.2f}"
    title = "The LEGA-C clock with a smaller calibration polynomial"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title><style>{CSS}</style></head><body><main>
<h1>{title}</h1>
<p class="lead">Our fits multiply the model spectrum by a smooth curve, to absorb errors in the flux calibration. The LEGA-C clock used a polynomial of <span class="ten">order 10</span>. Sandro's rule, one order for every 100 Å fitted, gives 6. We refitted all {len(d)} galaxies of the clock at <span class="six">order 6</span> and changed nothing else.</p>
<p class="answer">The clock stays where it was: {w.order_6:.2f} ± {w.error_6:.2f} at order 6, {w.order_10:.2f} ± {w.error_10:.2f} at order 10. The galaxies themselves come out {age["mean"]:.2f} ± {age.mean_se:.2f} Gyr older.</p>
{section(picture(clock, "Mass weighted age against the age of the Universe. The weighted lines of order 6 and order 10 are nearly parallel, with order 6 about 0.2 Gyr higher."),
"Same slope, older galaxies",
"Top: mass weighted age of each galaxy at order 6. Bottom: the grey range enlarged, with the mean and its error in redshift bins for both orders, drawn side by side. Lines: weighted fits.",
f"The slope is the number of Gyr that the galaxies age for each Gyr of cosmic time. It changes by {change}. The errors above are statistical. The systematic error of ± 0.29 was measured at order 10 and has not been measured again.")}
{section(picture(shift, "Change of age against redshift for 468 galaxies. The mean of a redshift slice jumps from 0.00 Gyr at 0.66 to +0.58 Gyr at 0.67."),
"The shift jumps between neighbouring redshifts",
"Change in mass weighted age, order 6 minus order 10, for each galaxy. Black steps: mean and its error in redshift slices of 0.01 with more than 7 galaxies. Two runs of one fit with different random numbers differ by about 0.17 Gyr (grey band, from an earlier test of 12 galaxies).",
f"The mean shift is {SLICES.loc[66, 'mean']:.2f} Gyr".replace("-", "") + f" in the slice that starts at <i>z</i> = 0.66 and {SLICES.loc[67, 'mean']:.2f} Gyr in the next one. Galaxies at one redshift share the same sky and the same masked wavelengths, so their shifts need not be independent. We therefore resampled whole redshift slices for the error on the change of slope, which raises it from {w.change_error_masks:.2f} to {w.change_error_slices:.2f}. We do not know yet what causes the jumps.</p><p>The 60 nearest and farthest galaxies, tested first, gave a change of slope of +0.12 ± 0.09. That change is gone in the full sample.")}
{section(picture(polynomials_rows, "Calibration curves of three galaxies. The order 10 curve has more bends than the order 6 curve."),
"What the two curves look like",
"Fitted calibration curves for the nearest galaxy, one near the median redshift, and the farthest. Band: 16 to 84 % of the posterior.")}
{section(picture(residuals, "Mean residual against rest-frame wavelength for the nearest and the farthest third. Both dip near 4645 Å, more at order 6."),
"The larger order hides part of a dip near 4645 Å",
"Mean difference between data and model, for the nearest and the farthest third of the galaxies. Near 4645 Å the data fall 2 to 4 % below the model in both. Shaded: error of the mean.",
f"The dip follows the galaxies, not the observed wavelength. In six redshift groups it falls anywhere from 7,445 to 9,287 Å observed, but the lowest point stays at 4645 or 4649 Å rest and the depth between 3.1 and 3.3 % at order 6. A calibration error at a fixed observed wavelength would not do that, so this points to the stellar model. It does not prove it: the dip is also close to the red end of the fitted window in every galaxy. At order 10 the curve bends enough to cover about a third of the dip.</p><p>The price is a slightly worse fit: χ² rises by {summary.loc['spec_chi2', 'mean']:.0f} on average, for four fewer coefficients. The evidence is split: {(z > 5).sum()} galaxies favour order 6 and {(z < -5).sum()} favour order 10 by more than 5 in ln Z, and {(z.abs() <= 5).sum()} are undecided.")}
<section class="rest"><h2>Everything that changed</h2>
{slopes()}
{changes()}
<details><summary>How the fits look</summary>
<p>Every fit was looked at beside its order 10 fit: photometry, spectrum and posteriors. Of the {len(look)} new ones, {seen["photometry"]} miss in the photometry, {seen["spectrum"]} miss in the spectrum and {seen["posterior"]} have a posterior against a limit, with two peaks, or far from the order 10 one. Order 6 did not make the photometry worse: the same rule applied to the numbers finds 34 misfits at order 10 and 31 at order 6.</p>
<p>The largest systematic change is nitrogen: [N/Fe] rises by {summary.loc["nfe", "mean"]:.2f}, and the number of galaxies against its upper limit goes from 13 to 28. One fit is clearly worse than before: M3_106103, where a run of bad pixels below 4210 Å now pulls [N/Fe] from one end of its range to the other. All galaxies stay in the clock.</p>
{misfits()}</details>
<details><summary>Four spectra that are too faint</summary>
<p>M20_84014, M19_36470 and M31_256863 have spectra about 12 times too faint for their photometry, and M3_122001 about 2.5 times. The noise floor is a share of the uncalibrated model, so its 1 % limit is 11 to 13 % of the flux for the first three. They stay in the main number. No other galaxy has this problem at order 6.</p></details>
<details><summary>Settings</summary>
<p>LEGA-C DR3 spectra, 4074.5 to 4666.1 Å rest frame; redshift 0.603 to 0.999; COSMOS2020 photometry; bad pixels and bands masked; 14 age bins up to 15 Gyr, independent of cosmology; [Fe/H], [α/Fe], [C/Fe], [N/Fe], dust and dispersion free; noise floor free between 1 and 10 %; prior width 0.1 on each polynomial coefficient; 500 live points, 65 inner steps, seed 20260832.</p>
<p>The sample was chosen at order 10. Another 27 galaxies failed the young-star cut there and were not refitted. Two of the 468 fail it at order 6; the table gives the clock without them.</p>
<p>Weighted fit: galaxies on one slit mask share part of their scatter, estimated by restricted maximum likelihood. The error on a change is the largest of three: resampling galaxies, slit masks or redshift slices of 0.01.</p>
<p>Ages are posterior medians. χ² uses the measured errors and the order 10 noise floor for both fits.</p>
<p>Repeat noise: 0.17 Gyr is the rms difference between two runs (seeds 20260832 and 20260833) of 12 LEGA-C galaxies at order 10, 10 of them among these 468. Wavelength window and age bins are the same as here. Those runs differ from these in three ways: [C/Fe] and [N/Fe] were fixed, the sampler took 33 inner steps, and 6 of the 12 used COSMOS2025 photometry. With [C/Fe] and [N/Fe] free and 65 steps, 35 of 36 galaxies fitted twice differ by 0.25 Gyr. The lower limit of the noise floor also changed between those runs, so part of that may not be noise; the galaxy left out, M20_84014, changed by 1.0 Gyr because its floor sat at the old limit.</p></details>
</section></main></body></html>
"""


if __name__ == "__main__":
    with plt.style.context([STYLE, {"font.family": ["Helvetica Neue", "DejaVu Sans"], "mathtext.fontset": "custom", "mathtext.it": "Charter:italic", "figure.constrained_layout.h_pad": .08}], after_reset=True):
        (HERE / "previews").mkdir(exist_ok=True)
        fig = polynomials_rows()
        fig.savefig(HERE / "previews/polynomials-a.png")
        plt.close(fig)
        (HERE / "index.html").write_text(re.sub(r"<p[ >].*?</p>", lambda m: re.sub(NUMBER, r'<span class="n">\g<0></span>', m[0]), page()))
