"""Write index.html, the page on the statistical and systematic error of the LEGA-C clock, from the csv files here.

    nice -n 5 ceridwen/.venv/bin/python results/legac-systematics-2026-12-26/page.py
"""
import base64
import io
from pathlib import Path

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from astropy.cosmology import Planck18  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.transforms import blended_transform_factory  # noqa: E402

HERE = Path(__file__).resolve().parent
STAT, SYST, INK, MUTED, RULE, FAINT = "#1C63B7", "#C22F3D", "#222222", "#5C6166", "#DADDE0", "#B4BAC0"
PURPLE_GREEN = LinearSegmentedColormap.from_list("pg", ["#7B4FA3", "#FFFFFF", "#2E8B62"])
PX = 1 / 96  # figure sizes are in CSS pixels, so type in a figure has the size it says
for name in ("STIXTwoText.ttf", "STIXTwoText-Italic.ttf"):
    font_manager.fontManager.addfont(f"/System/Library/Fonts/Supplemental/{name}")
plt.rcParams.update({
    "font.family": "STIX Two Text", "font.size": 11.25, "mathtext.fontset": "stix", "text.color": INK,
    "axes.labelcolor": INK, "axes.edgecolor": "#8D9399", "axes.linewidth": .7, "axes.labelsize": 11.25,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True, "xtick.color": MUTED, "ytick.color": MUTED,
    "xtick.labelsize": 10.5, "ytick.labelsize": 10.5, "xtick.major.size": 3, "ytick.major.size": 3, "svg.hashsalt": "clock"})

clock = pd.read_csv(HERE / "clock.csv").set_index(["quantity", "fit"])
budget = pd.read_csv(HERE / "budget.csv").set_index("name")
bins = pd.read_csv(HERE / "bins.csv")
galaxies = pd.read_csv(HERE / "galaxies.csv").query("clock")
pairs = pd.read_csv(HERE / "pairs.csv")
covariance = {k: np.loadtxt(HERE / f"covariance_{k}.csv", delimiter=",") for k in ("statistical", "total")}
groups = pd.read_json(HERE / "scatter.json", typ="series").groups
C, B, FLAT = clock.loc[("C", "weighted")], clock.loc[("B", "weighted")], clock.loc[("C", "unweighted")]
size, switched = budget["size"], budget.total_if_switched


def f(x, digits=2):
    return f"{x:.{digits}f}".replace("-", "−")


def signed(x):
    return ("+" if x > 0 else "") + f(x)


def change(name):
    return f"{signed(budget.change[name])} ± {f(budget.error[name])}"


# Figures. Each is drawn for a laptop (760 px) and for a phone (350 px).

def rows_axis(ax, xlabel):
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel(xlabel)


def error_sizes(wide):
    rows = [("Statistical", C.stat, STAT), ("Star formation history prior", size.prior_width, SYST),
            ("Carbon bands", size.carbon_bands_masked, SYST), ("Line shift", size.velocity_offset, SYST),
            ("All systematic", C.syst, SYST), ("Total", C.total, INK)]
    y = [0, 1.3, 2.3, 3.3, 4.6, 5.9]
    fig, ax = plt.subplots(figsize=(760 * PX, 270 * PX) if wide else (350 * PX, 290 * PX))
    fig.subplots_adjust(left=.27 if wide else .39, right=.97, top=.98, bottom=.2)
    for (label, x, colour), at in zip(rows, y):
        ax.plot(x, at, "o", ms=7, color=colour, clip_on=False)
        ax.annotate(f(x), (x, at), (9, 0), textcoords="offset points", va="center", color=colour)
        text = label if wide else label.replace("history prior", "\nhistory prior")
        ax.annotate(text, (0, at), (-10, 0), textcoords="offset points", ha="right", va="center", linespacing=1.05)
    ax.set(xlim=(0, .4), ylim=(6.5, -.6), xticks=[0, .1, .2, .3, .4])
    rows_axis(ax, "1σ error in $C$")
    return fig


HEADINGS = [("error", "Counted as errors", SYST), ("no change found", "No change found, so not counted", MUTED),
            ("selection", "Differences between galaxies, not counted", INK)]
LABELS = {"prior_width": "Star formation history prior, 0.2 to 0.5 dex", "carbon_bands_masked": "Carbon bands left out",
          "velocity_offset": "Line shift taken out", "photometry_catalogue": "COSMOS2025 to 2020 photometry",
          "carbon_nitrogen": "Carbon and nitrogen fixed to free", "polynomial_order": "Continuum polynomial, order 10 to 6",
          "inside_cosmos2025": "Inside minus outside COSMOS2025"}


def changes(wide):
    fig, ax = plt.subplots(figsize=(760 * PX, 568 * PX) if wide else (350 * PX, 905 * PX))
    page = blended_transform_factory(fig.transFigure, ax.transData)
    above, indent, small = (0, .018, 11.25) if wide else (.62, 0, 10.5)  # on a phone the label stands above its mark
    at = 0
    for role, heading, colour in HEADINGS:
        ax.text(0, at, heading, transform=page, va="center", color=colour, fontsize=12.5)
        at += .95 if wide else 1.55
        for name, r in budget[budget.role == role].iterrows():
            ax.errorbar(r.change, at, xerr=r.error, fmt="o", ms=5, color=colour, elinewidth=1.3, capsize=3)
            ax.text(indent, at - above, LABELS.get(name, r.title), transform=page, va="center", fontsize=small)
            ax.text(.995, at - above, change(name), transform=page, va="center", ha="right", color=MUTED, fontsize=small)
            if not wide:
                ax.plot([0, 0], [at - .3, at + .3], color=INK, lw=.9, zorder=1)
            at += 1 if wide else 1.4
        at += .55 if wide else .15
    ax.set(xlim=(-.6, 1.4), ylim=(at - (.9 if wide else 1), -.7), xticks=[-.5, 0, .5, 1])
    fig.subplots_adjust(left=.44 if wide else .02, right=.84 if wide else .98, top=.995, bottom=.1 if wide else .065)
    rows_axis(ax, "Change of $C$")
    if wide:
        ax.grid(axis="x", color=RULE, lw=.6)
        ax.axvline(0, color=INK, lw=.9, zorder=1)
    return fig


def ages(wide):
    fig, (left, right) = plt.subplots(*((1, 2) if wide else (2, 1)), figsize=(760 * PX, 400 * PX) if wide else (350 * PX, 720 * PX))
    fig.subplots_adjust(left=.07 if wide else .13, right=.985 if wide else .96, top=.92 if wide else .96, bottom=.14 if wide else .07, wspace=.17, hspace=.28)
    z = np.linspace(.6, 1, 100)
    line = galaxies.age.mean() + C.value * (Planck18.age(z).value - Planck18.age(galaxies.z.to_numpy()).value.mean())
    for ax in (left, right):
        ax.plot(z, line, color="#8D9399", lw=1.3, zorder=2)
        ax.set(xlim=(.595, 1.005), xticks=[.6, .7, .8, .9, 1], xlabel="Redshift")
    left.plot(galaxies.z, galaxies.age, "o", ms=2.6, mec="none", color=FAINT, zorder=1)
    left.plot(bins.z, bins.age, "o", ms=5.5, color=INK, mec="white", mew=.8, zorder=3)
    left.set(ylim=(3, 14), yticks=range(4, 15, 2), ylabel="Age (Gyr)")
    left.set_title(f"{len(galaxies)} galaxies", fontsize=11.25, loc="left")
    right.set(ylim=(6.2, 9.6), yticks=range(7, 10))
    if not wide:
        right.set_ylabel("Age (Gyr)")
    right.set_title(f"Mean age in {len(bins)} redshift bins, enlarged", fontsize=11.25, loc="left")
    right.plot(bins.z, bins.age, "o", ms=5, color=INK, mec="white", mew=.8, zorder=4)
    for shift, column, colour in ((-.0062, "stat", STAT), (.0062, "total", INK)):
        right.errorbar(bins.z + shift, bins.age, yerr=bins[column], fmt="none", ecolor=colour, elinewidth=1.7, capsize=2, zorder=3)
    for y, colour, label in ((.94, STAT, "Left bar: statistical"), (.87, INK, "Right bar: total")):
        right.text(.98, y, label, transform=right.transAxes, ha="right", va="center", color=colour)
    return fig


def together(wide):
    fig, axes = plt.subplots(*((1, 2) if wide else (2, 1)), figsize=(760 * PX, 400 * PX) if wide else (350 * PX, 730 * PX))
    fig.subplots_adjust(left=.075 if wide else .14, right=.995, top=.93 if wide else .965, bottom=.13 if wide else .065, wspace=.16, hspace=.24)
    n = len(bins)
    for ax, (name, matrix) in zip(axes, covariance.items()):
        sigma = np.sqrt(np.diag(matrix))
        r = matrix / np.outer(sigma, sigma)
        ax.imshow(np.where(np.eye(n), np.nan, r), cmap=PURPLE_GREEN, vmin=-.5, vmax=.5)
        for i in range(n):
            for j in range(n):
                ax.text(j, i, "1" if i == j else f(r[i, j]), ha="center", va="center", color=MUTED if i == j else INK, fontsize=9.75)
        ax.set_xticks(range(n), [f(v) for v in bins.z])
        ax.set_yticks(range(n), [f(v) for v in bins.z])
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
        ax.set_title({"statistical": "Statistical only", "total": "Total"}[name], fontsize=11.25, loc="left")
        ax.set_xlabel("Mean redshift of the bin")
    for ax in axes[:1] if wide else axes:
        ax.set_ylabel("Mean redshift of the bin")
    return fig


def picture(draw, alt):
    def uri(wide):
        out, fig = io.BytesIO(), draw(wide)
        fig.savefig(out, format="svg", metadata={"Date": None})
        plt.close(fig)
        return "data:image/svg+xml;base64," + base64.b64encode(out.getvalue()).decode()
    return f'<picture><source media="(max-width: 700px)" srcset="{uri(False)}"><img src="{uri(True)}" alt="{alt}"></picture>'


# Numbers that the text needs and no csv file holds as such.

def slope(name, column):
    d = pairs[pairs.effect == name]
    return np.polyfit(Planck18.age(d.z.to_numpy()).value, d[column], 1)[0]


def total_with_prior(new):
    return np.sqrt(C.total ** 2 - size.prior_width ** 2 + new ** 2)


same = budget[budget.role == "same as prior width"].change.abs()
untested = budget[budget.role == "no change found"]
model = [np.hypot(np.hypot(C.stat, C.syst), size[k]) for k in ("model_low", "model_high")]  # unrounded; the csv total is cut at 4 digits
percent = [f"{100 * size[k] / C.value:.1f}".removesuffix(".0") for k in ("model_low", "model_high")]

QUESTIONS = [
    ("How wide is the prior term?",
     "I would keep 0.2 to 0.5 dex as ±1 sigma. The total is lower if every width in that range is equally likely, and higher if the "
     "prior flat in age sets the size.",
     f"{f(total_with_prior(size.prior_width / 3 ** .5))} or {f(total_with_prior(size.prior_flat_age))}"),
    ("Count the carbon bands?", "I would, until they are tested in the main setup.", f(switched.carbon_bands_masked)),
    ("Count the line shift?",
     "I would, because the redshift is fixed in every fit. But the shift is also tied to the "
     f"fitted [α/Fe] (rank correlation {f(galaxies.velocity_offset.corr(galaxies.alpha_fe, method='spearman'))}), so part of it may be the "
     "stellar models.", f(switched.velocity_offset)),
    ("Count the wavelength range?",
     f"I would not. Using all wavelengths moves the clock by {f(budget.change.all_wavelengths)}, because the nearest galaxies then include "
     "Hβ and Mg&nbsp;b and most of the farthest do not. Every galaxy here uses 4075 to 4666&nbsp;Å.", f(switched.all_wavelengths)),
    ("Count differences between galaxies?",
     f"I would report them beside the clock. The half of the galaxies inside COSMOS2025 gives a clock {f(budget.change.inside_cosmos2025)} "
     f"± {f(budget.error.inside_cosmos2025)} above the other half, with no known cause. Comparing galaxies at the same velocity dispersion "
     f"raises the clock by {f(budget.change.log_dispersion)} ± {f(budget.error.log_dispersion)}.",
     f"{f(switched.inside_cosmos2025)} (half of that gap) or {f(switched.log_dispersion)} (velocity dispersion)"),
]
FITS = [("Isochrones and stellar library together, both α-enhanced (sMILES against α-MC; its grid must be added first)", "60, and 60 for the reference"),
        ("Initial mass function (Chabrier against Kroupa)", "60"), ("Carbon bands in the main setup", "60"),
        ("Redshift taken from the absorption lines", "60"), ("Metallicity history, dust law", "60 each"),
        ("Simulated galaxies with a known clock, main setup", "72")]

CSS = f"""
:root {{ color-scheme: light; --stat: {STAT}; --syst: {SYST}; --ink: {INK}; --muted: {MUTED}; --rule: {RULE}; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #fff; color: var(--ink); font: 18px/1.5 "STIX Two Text", STIXGeneral, Georgia, serif;
  font-variant-numeric: lining-nums tabular-nums; }}
main {{ width: min(760px, 100% - 40px); margin: 40px auto 72px; }}
h1, h2 {{ font-weight: 600; line-height: 1.2; text-wrap: balance; }}
h1 {{ font-size: 24px; margin: 0; }}
h2 {{ font-size: 24px; margin: 64px 0 12px; }}
p {{ margin: 0 0 12px; max-width: 68ch; }}
a {{ color: inherit; text-underline-offset: 3px; }}
a:focus-visible {{ outline: 2px solid var(--stat); outline-offset: 3px; }}
.result {{ display: flex; gap: .24em; align-items: baseline; margin: 22px 0 20px; max-width: none; line-height: 1;
  font-size: clamp(33px, 9.6vw, 76px); letter-spacing: -.015em; white-space: nowrap; }}
.term {{ display: inline-flex; flex-direction: column; align-items: center; }}
.term small {{ font-size: clamp(14px, .25em, 18px); letter-spacing: 0; margin-top: .5em; }}
.stat {{ color: var(--stat); }} .syst {{ color: var(--syst); }}
img {{ display: block; width: 100%; height: auto; margin: 8px 0 14px; }}
ul {{ list-style: none; margin: 0; padding: 0; }}
ul li {{ margin: 0 0 14px; max-width: 68ch; }}
b {{ font-weight: 600; }}
table {{ border-collapse: collapse; width: 100%; margin: 20px 0 16px; line-height: 1.35; }}
th, td {{ text-align: left; vertical-align: top; padding: 7px 24px 7px 0; border-bottom: 1px solid var(--rule); }}
th {{ font-weight: 400; color: var(--muted); }}
th:last-child, td:last-child {{ padding-right: 0; }}
.fits td {{ border: 0; padding-block: 5px; }}
.calls td {{ padding-block: 14px; }}
.calls td:first-child, .calls th:first-child {{ width: 1.6em; padding-right: 0; }}
.calls td:last-child, .calls th:last-child {{ width: 10.5em; }}
.calls b {{ display: block; }}
footer {{ margin-top: 56px; color: var(--muted); font-size: 16px; }}
@media (max-width: 700px) {{
  main {{ margin-top: 24px; }}
  h2 {{ margin-top: 48px; }}
  .calls thead {{ display: none; }}
  .calls tr {{ display: grid; grid-template-columns: 1.6em 1fr; border-bottom: 1px solid var(--rule); padding: 12px 0; }}
  .calls td {{ border: 0; padding: 0; }}
  .calls td:last-child {{ grid-column: 2; width: auto; margin-top: 4px; }}
  .calls td:last-child::before {{ content: "Total error the other way: "; color: var(--muted); }}
}}
"""

calls = "".join(f"<tr><td>{i}</td><td><b>{q}</b> {a}</td><td>{t}</td></tr>" for i, (q, a, t) in enumerate(QUESTIONS, 1))
fits = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in FITS)

HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LEGA-C clock with systematic errors</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>LEGA-C clock with systematic errors</h1>
<p class="result"><span class="term"><span>{f(C.value)}</span> <small>clock value</small></span> <span class="term stat"><span>± {f(C.stat)}</span> <small>statistical</small></span>
<span class="term syst"><span>± {f(C.syst)}</span> <small>systematic</small></span></p>
<p>{len(galaxies)} galaxies, mass weighted, cosmology independent. Total error {f(C.total)}.</p>
<p>The clock value <i>C</i> is how many Gyr the galaxies age while the Universe ages by 1&nbsp;Gyr. A perfect clock gives 1. The same gradient without
assuming a cosmology is <i>B</i>&nbsp;=&nbsp;{f(B.value, 1)} <span class="stat">±&nbsp;{f(B.stat, 1)}</span> <span class="syst">±&nbsp;{f(B.syst, 1)}</span> Gyr.</p>
<p>An unweighted fit gives <i>C</i> = {f(FLAT.value)} with a statistical error of {f(FLAT.stat)} (resampling gives
{f(FLAT.stat_resampling_galaxies)} over galaxies and {f(FLAT.stat_resampling_groups)} over the {groups:.0f} slit masks) and a total of {f(FLAT.total)}.</p>

<h2>How large is each part of the error?</h2>
{picture(error_sizes, "One sigma error in C: statistical, the three systematic parts, all systematic, and total.")}

<h2>What did each change of the analysis do to the clock?</h2>
{picture(changes, "Change of C with its error for each test, in three groups.")}
<p>Error bars are 1&nbsp;sigma. For the star formation history prior the figure shows the full change from 0.2 to 0.5 dex. Half of it is counted.</p>

<h2>Galaxy ages and the fitted clock</h2>
{picture(ages, "Age against redshift for the galaxies, their mean in seven redshift bins with statistical and total error, and the fitted line.")}
<p>The line is the weighted fit. The age rises by {f(C.value)}&nbsp;Gyr for each Gyr that the Universe ages. Error bars are 1&nbsp;sigma.</p>

<h2>Which bins move together?</h2>
{picture(together, "Correlation between the mean ages of the seven redshift bins, for the statistical error only and for the total error.")}
<p>Each number is the correlation of two bins: green pairs move the same way, purple pairs the opposite way. The systematic errors tilt the age trend, so the nearest and the
farthest bins move in opposite directions. A shift of all ages by the same amount changes nothing.</p>

<h2>How each part was sized</h2>
<ul>
<li><b>Star formation history prior.</b> I reweighted the stored fits from a prior width of 0.2 dex to 0.5 dex. The clock goes from
{f(slope("prior_width", "before"))} to {f(slope("prior_width", "after"))}, and I count half of that as 1&nbsp;sigma. Three other tests (width chosen by the
sample, a prior flat in age, half the weight on the data) move it by {f(same.min())} to {f(same.max())}. They are the same effect, so they are not added again.</li>
<li><b>Carbon bands.</b> {budget.n.carbon_bands_masked} galaxies were fitted with and without the carbon absorption bands. The clock changes by
{f(budget.change.carbon_bands_masked)} ± {f(budget.error.carbon_bands_masked)}, and I count what is left after removing the noise of that change. These fits
used the older age bins that follow the Planck cosmology.</li>
<li><b>Line shift.</b> Galaxies whose lines sit redward of the catalogue redshift come out older. Taking this out changes the clock by
{f(budget.change.velocity_offset)} ± {f(budget.error.velocity_offset)}.</li>
<li><b>Polynomial order.</b> All {budget.n.polynomial_order} galaxies were fitted again with a continuum polynomial of order 6 in place of 10. The clock changes by
{change("polynomial_order").replace(" ", "&nbsp;")}, so I found no change. The clock and every other systematic error on this page were measured at order 10.</li>
</ul>

<h2>What is copied from Moresco et al. (2020) and what is not</h2>
<p><b>Copied.</b> The statistical and systematic matrices are added, and each model effect moves all redshifts together
(<a href="https://doi.org/10.3847/1538-4357/ab9eb0">ApJ 898, 82</a>).</p>
<p><b>Not copied.</b> Their percentages are for the 4000&nbsp;Å break and not for ages from full spectra. Their separate metallicity term is left out
because each fit here has its own free metallicity, whose error is already in the scatter of the ages.</p>

<h2>Your call</h2>
<table class="calls">
<thead><tr><th></th><th>What I would do</th><th>Total error the other way (now {f(C.total)})</th></tr></thead>
<tbody>{calls}</tbody>
</table>

<h2>Not measured yet</h2>
<p>The stored fits all use the α-MC models of Park et al. (2025): α-enhanced aMIST isochrones, C3K spectra and a Kroupa initial mass
function. MILES and BPASS grids in Ceridwen have no α axis, so they are not a like-for-like test. For the
4000&nbsp;Å break, Moresco et al. (2020, table 3, z = 0.725) find changes of H(z) that add in quadrature to {percent[1]} per cent, or
{percent[0]} per cent without the most discrepant evolution model. The same percentage of the clock value would raise the total to
{f(model[1])} or {f(model[0])}.</p>
<table class="fits">
<thead><tr><th>Smallest set of fits</th><th>Fits</th></tr></thead>
<tbody>{fits}</tbody>
</table>
<p>60 galaxies means the 30 nearest and the 30 farthest. That measures a change of the clock to about 0.08 to 0.15, for ages that differ by
0.5 to 1 Gyr from fit to fit. Past fits cost $0.02 (Vast) to $0.11 (Modal) each. None of these has been run.</p>

<footer><p>The tests with no change found used {untested.n.min()} to {untested.n.max()} galaxies. The weakest, on the blue limit, could still hide a
change of {f(untested.largest_change_95.max(), 1)}.</p></footer>
</main>
</body>
</html>
"""
(HERE / "index.html").write_text(HTML)
