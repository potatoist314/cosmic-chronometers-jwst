"""Draw the three figures and write trends.html.   ceridwen/.venv/bin/python results/population-trends-2027-01-01/page.py"""
import io
import re
import tempfile
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from ceridwen.observation.absorption_features import feature_windows
from fontTools.ttLib import TTCollection
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, NullLocator, ScalarFormatter

HERE = Path(__file__).resolve().parent
bins = pd.read_csv(HERE / "fig1_desi_bins.csv")
desi = pd.read_csv(HERE / "fig1_desi_galaxies.csv", dtype={"target": str})
jwst = pd.read_csv(HERE / "fig2_jwst.csv")
resid = pd.read_csv(HERE / "residuals.csv")

YLIM = (-0.15, 0.6)  # figure 1, all four panels
ELEMENTS = {"zh": r"$[\mathrm{Z/H}]$", "afe": r"$[\alpha/\mathrm{Fe}]$", "cfe": r"$[\mathrm{C/Fe}]$", "nfe": r"$[\mathrm{N/Fe}]$"}
outside = int(((desi[list(ELEMENTS)] < YLIM[0]) | (desi[list(ELEMENTS)] > YLIM[1])).any(axis=1).sum())

# ---------------------------------------------------------------- words and numbers
S = "<i>σ</i>"
TITLE = "Three results hold up in the fits we already have"
LEAD = "The first one is the strongest. Each survey is fitted and compared on its own."

FIG1 = dict(
    title="Galaxies with faster-moving stars have more metals, more alpha, more carbon and more nitrogen",
    alt="Four panels. Metals, alpha, carbon and nitrogen all rise with velocity dispersion in three redshift slices of DESI galaxies.",
    caption=f"Figure 1. DESI, {len(desi)} galaxies. Large points are medians of 25 to 40 galaxies with their standard errors. Small points are single "
            f"galaxies; {outside} have a value outside the plotted range.",
    meaning=f"Velocity dispersion {S} measures how strong a galaxy’s gravity is. The usual reading is that stronger gravity keeps more of the "
            "metal-rich gas that supernovae and stellar winds would blow out."
            '<sup><a href="#n1" id="r1" aria-label="Note 1">1</a></sup>'
            " All four trends stay when we compare galaxies of the same stellar mass.",
    sure=f"For a tenfold rise in {S}, [Z/H] rises by 0.61 ± 0.05 dex, [α/Fe] by 0.40 ± 0.04, [C/Fe] by 0.49 ± 0.03 and [N/Fe] by 0.74 ± 0.09. "
         "Refitting 60 of the galaxies over a wider wavelength range lowers these by 0.10 to 0.23. "
         "Thomas et al. (2010) found similar slopes in SDSS, 0.65 ± 0.02 for [Z/H] and 0.33 ± 0.01 for [α/Fe]."
         '<sup><a href="#n2" id="r2" aria-label="Note 2">2</a></sup></p>\n<p>'
         "<b>The open problem.</b> Our own SDSS fits agree for [Z/H] and [C/Fe], but their [α/Fe] is flat (0.04 ± 0.06), although Mg <i>b</i> "
         f"against iron does get stronger with {S} in the same spectra. One shared value for all alpha elements can hide a rise in magnesium when the "
         "fit covers a long wavelength range."
         '<sup><a href="#n3" id="r3" aria-label="Note 3">3</a></sup>'
         " Only a refit around Mg <i>b</i> could test that.",
)
FIG2 = dict(
    title="At redshift 1.5 to 4.6, heavier galaxies already have more iron",
    alt="Iron abundance against stellar mass for 57 JWST galaxies, with a rising straight line of slope 0.50.",
    caption=f"Figure 2. JWST, {len(jwst)} galaxies, with the error of each fit. The line is the fit at the average redshift and signal-to-noise.",
    meaning="The link between mass and iron was in place about 4 billion years after the Big Bang, or earlier. [α/Fe] shows no trend with mass (−0.05 ± 0.07).",
    sure="[Fe/H] rises by 0.50 ± 0.08 dex for a tenfold rise in mass. Other sets of fits and controls give 0.41 to 0.55. The 18 galaxies above redshift 2.5 alone give 0.82 ± 0.24.",
)
FIG3 = dict(
    title="The model misses the same lines in four surveys",
    alt="Mean difference between data and model against rest wavelength for DESI, SDSS, GAMA and LEGA-C. All dip in the C2 4668 band, and the three that reach Mg b dip there too.",
    caption="Figure 3. Mean over the galaxies of each survey, with standard errors. Below zero, the data are fainter than the model. "
            "The LEGA-C fits stop at 4666 Å, partway through C<sub>2</sub> 4668. The GAMA galaxies have SDSS spectra, so those two rows are not independent.",
    meaning="Real galaxies absorb more light in C<sub>2</sub> 4668 and Mg <i>b</i> than the fitted model, even with carbon and alpha free. "
            "The same pattern from different telescopes points to the stellar model, not to one instrument.",
    sure="The DESI pattern correlates at 0.84 with SDSS and 0.76 with LEGA-C. C<sub>2</sub> 4668 is about 2 Å stronger than the model, "
         "Mg <i>b</i> 0.4 to 0.65 Å.",
)
FAILED = [
    f"<b>LEGA-C abundances.</b> [α/Fe] falls with {S} over the narrow range (−0.24 ± 0.07) but rises in the 112 galaxies that reach Mg <i>b</i> (+0.20 ± 0.14).",
    f"<b>How long star formation lasted.</b> It gets longer with {S} in DESI, shorter in LEGA-C and stays flat in SDSS and GAMA, because it follows the prior.",
    "<b>Abundance change with redshift.</b> In DESI the fibre covers more of each galaxy at high redshift, so we cannot tell a real change from that.",
    f"<b>Iron against alpha, and carbon against alpha, at fixed {S}.</b> The errors within one fit make the same pattern.",
]
NEXT = "Write up figure 1 with DESI, with the SDSS disagreement stated. It needs no new fits."
DETAILS = [
    "Galaxies: DESI 543 (redshift 0.05 to 0.76), SDSS 501, LEGA-C 468, GAMA 190, JWST 57 (redshift 1.5 to 4.6).",
    f"{S} is the catalogue velocity dispersion. SDSS and GAMA only have galaxies with {S} above 250 km/s.",
    "[Z/H] = [Fe/H] + 0.94 [α/Fe]. One [α/Fe] covers all alpha elements. The calcium H, K and 4227 Å lines are masked.",
    "Carbon and nitrogen are free in every fit. Their effect on the spectrum comes from the theoretical response functions of the alf code (Conroy et al. 2018), not from the new grid.",
    "Slopes hold redshift and signal-to-noise fixed. Their errors come from resampling the galaxies and are statistical only.",
    "The wider DESI range is 3604 to 7079 Å. The narrow LEGA-C range is 4075 to 4666 Å.",
    f"Mass-weighted age (age bins that do not assume a cosmology) also rises with {S} in DESI, SDSS and LEGA-C, but the size depends on the wavelength range. "
    "LEGA-C goes from 7.1 ± 0.9 to 2.4 ± 1.2 Gyr for a tenfold rise over the wide range.",
]
NOTE = ('Beverage et al. (2023), <i>ApJ</i> 948, 140, <a href="https://arxiv.org/abs/2303.03412">arXiv:2303.03412</a>, and the papers cited there. '
        '<a href="#r1" aria-label="Back to note 1 in the text">Back</a>')
NOTE2 = ('Thomas et al. (2010), <i>MNRAS</i> 404, 1775, <a href="https://arxiv.org/abs/0912.0259">arXiv:0912.0259</a>, equation 1. '
         '<a href="#r2" aria-label="Back to note 2 in the text">Back</a>')
NOTE3 = ('Pernet et al. (2024), <a href="https://arxiv.org/abs/2406.04394">arXiv:2406.04394</a>, who saw a false fall of [α/Fe] in SDSS stacks. '
         '<a href="#r3" aria-label="Back to note 3 in the text">Back</a>')

# ---------------------------------------------------------------- figures
# Placeholder colours; the page swaps each for a CSS variable so the figures follow the light or dark scheme.
INK, QUIET, LINE, GROUND = "#010101", "#020202", "#030303", "#040404"
Z1, Z2, Z3 = "#050505", "#060606", "#070707"  # near to far
C2, MGB = "#090909", "#0a0a0a"
VARS = {INK: "ink", QUIET: "quiet", LINE: "line", GROUND: "ground", Z1: "z1", Z2: "z2", Z3: "z3", C2: "c2", MGB: "mgb"}
MARK = [(Z1, "o", 1.0), (Z2, "s", .92), (Z3, "D", .86)]

font = tempfile.NamedTemporaryFile(suffix=".ttf")
next(f for f in TTCollection("/System/Library/Fonts/Supplemental/Charter.ttc") if f["name"].getDebugName(4) in ("Charter Roman", "Charter")).save(font.name)
mpl.font_manager.fontManager.addfont(font.name)
mpl.rcParams.update({
    "font.family": mpl.font_manager.FontProperties(fname=font.name).get_name(), "mathtext.fontset": "stix", "font.size": 11,
    "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": LINE, "xtick.color": LINE, "ytick.color": LINE,
    "xtick.labelcolor": QUIET, "ytick.labelcolor": QUIET, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": .8, "axes.facecolor": "none", "figure.facecolor": "none", "legend.frameon": False, "svg.hashsalt": "trends",
})


def svg(fig, name, alt):
    buf = io.StringIO()
    fig.savefig(buf, format="svg", transparent=True, metadata={"Date": None})
    plt.close(fig)
    s = buf.getvalue()
    s = s[s.index("<svg"):]
    s = re.sub(r"<metadata>.*?</metadata>", "", s, flags=re.S)
    s = re.sub(r'(id="|url\(#|href="#)', lambda m: m[1] + name + "-", s)  # ids are unique on the page
    for hexed, var in VARS.items():
        s = s.replace(hexed, f"var(--{var})")
    s = re.sub(r'<svg [^>]*?viewBox="([^"]+)"[^>]*>', rf'<svg class="{name.split("-")[1]}" viewBox="\1" role="img" aria-label="{alt}">', s, count=1, flags=re.S)
    return s


def redshift_key(labels, **kw):
    return [Line2D([], [], color=c, marker=m, ms=6.5 * k, ls="", label=f"${a} < z < {b}$") for (c, m, k), (a, b) in zip(MARK, labels)]


def figure1(phone):
    fig, axes = plt.subplots(*((2, 2) if phone else (1, 4)), figsize=(4.0, 6.6) if phone else (10, 5.4), sharex=True, sharey=True)
    for ax, (k, label) in zip(axes.flat, ELEMENTS.items()):
        ax.scatter(desi.sigma, desi[k], s=4, color=QUIET, alpha=.28, lw=0)
        for (c, m, size), (_, g) in zip(MARK, bins.groupby("slice", sort=True)):
            ax.errorbar(g.sigma, g[k], g[k + "_err"], color=c, marker=m, ms=(5 if phone else 6) * size, lw=1.5, elinewidth=1.1, mec=GROUND, mew=.6)
        ax.set_title(label, fontsize=14, color=INK, pad=6)
        ax.axhline(0, color=LINE, lw=.8, zorder=0)
    ax.set(xscale="log", xlim=(118, 365), ylim=YLIM)
    ax.xaxis.set(major_locator=FixedLocator([150, 200, 300]), major_formatter=ScalarFormatter(), minor_locator=NullLocator())
    fig.legend(handles=redshift_key([("0.05", "0.15"), ("0.15", "0.35"), ("0.35", "0.76")]), loc="upper center", ncols=3, fontsize=9.5 if phone else 12,
               handletextpad=.1, columnspacing=.9 if phone else 2.2, borderaxespad=0)
    fig.supxlabel(r"velocity dispersion $\sigma$ [km/s]", fontsize=12)
    fig.supylabel("abundance [dex]", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, .95), w_pad=1.2)
    return fig


def figure2(phone):
    fig, ax = plt.subplots(figsize=(4.0, 4.3) if phone else (10, 5.0))
    a = np.column_stack([np.ones(len(jwst)), jwst.log_mass, jwst.z, np.log10(jwst.sn)])
    b = np.linalg.lstsq(a, jwst.feh, rcond=None)[0]
    x = np.array([jwst.log_mass.min(), jwst.log_mass.max()])
    ax.plot(x, b[0] + b[1] * x + b[2:] @ a[:, 2:].mean(0), color=INK, lw=2, zorder=4)
    slices = [(1.5, 2), (2, 3), (3, 4.7)]
    for (c, m, size), (lo, hi) in zip(MARK, slices):
        g = jwst[jwst.z.between(lo, hi, inclusive="left")]
        ax.errorbar(g.log_mass, g.feh, g.feh_err, color=c, marker=m, ms=(5 if phone else 7) * size, ls="", elinewidth=.9, mec=GROUND, mew=.6, zorder=3)
    ax.axhline(0, color=LINE, lw=.8, zorder=0)
    ax.xaxis.set_major_locator(FixedLocator([10, 10.5, 11, 11.5]))
    ax.set_xlabel(r"stellar mass $\log_{10}(M_\star / M_\odot)$", fontsize=12)
    ax.set_ylabel(r"$[\mathrm{Fe/H}]$ [dex]", fontsize=12)
    fig.legend(handles=redshift_key([("1.5", "2"), ("2", "3"), ("3", "4.7")]), loc="upper center", ncols=3, fontsize=9.5 if phone else 12,
               handletextpad=.1, columnspacing=.9 if phone else 2.2, borderaxespad=0)
    fig.tight_layout(rect=(0, 0, 1, .94))
    print(f"figure 2 slope {b[1]:.3f}")
    return fig


def figure3(phone):
    fig, axes = plt.subplots(4, 1, figsize=(4.0, 5.6) if phone else (10, 5.6), sharex=True, sharey=True)
    bands = feature_windows(["C4668", "Mgb"], zred=0.0, window_kms=1000.0)  # Lick bands, vacuum
    names = [r"$\mathrm{C_2}$ 4668", r"Mg $b$"]
    r = resid[resid.rest.between(4000, 5350)]
    for ax, (k, name) in zip(axes, {"desi": "DESI", "sdss": "SDSS", "gama": "GAMA", "legac": "LEGA-C"}.items()):
        for (lo, hi), c in zip(bands, (C2, MGB)):
            ax.axvspan(lo, hi, color=c, alpha=.2, lw=0)
        ax.axhline(0, color=LINE, lw=.8, zorder=1)
        ax.fill_between(r.rest, r[k] - r[k + "_err"], r[k] + r[k + "_err"], color=INK, alpha=.22, lw=0)
        ax.plot(r.rest, r[k], color=INK, lw=1.2)
        ax.text(1, .97, name, transform=ax.transAxes, ha="right", va="top", fontsize=11.5)
        ax.spines["bottom"].set_visible(ax is axes[-1])
        ax.tick_params(axis="x", length=3 if ax is axes[-1] else 0)
    ax.set(xlim=(4000, 5350), ylim=(-5.9, 5.9), yticks=[-4, 0, 4])
    ax.xaxis.set_major_locator(FixedLocator([4000, 4400, 4800, 5200] if phone else range(4000, 5400, 200)))
    ax.set_xlabel(r"rest-frame vacuum wavelength [$\mathrm{\AA}$]", fontsize=12)
    fig.supylabel("(data − model) / model [%]", fontsize=12)
    key = [plt.Rectangle((0, 0), 1, 1, color=c, alpha=.45, lw=0, label=n) for c, n in zip((C2, MGB), names)]
    where = dict(loc="upper center", ncols=3, columnspacing=1.2) if phone else dict(loc="center right", labelspacing=.8)
    fig.legend(handles=key, fontsize=11, handlelength=1.1, handletextpad=.5, borderaxespad=0, **where)
    fig.tight_layout(rect=(0, 0, 1, .95) if phone else (0, 0, .895, 1), h_pad=.2)
    return fig


# ---------------------------------------------------------------- page
CSS = """
:root { color-scheme: light dark; --ground: #F7F9F8; --ink: #1A2B28; --quiet: #566561; --line: #A9B7B2; --z1: #2C86C7; --z2: #7D429C; --z3: #D23B26; --c2: #3B49B8; --mgb: #A9A515; }
@media (prefers-color-scheme: dark) { :root { --ground: #1B2423; --ink: #E0E7E4; --quiet: #A3B1AC; --line: #566662; --z1: #62B4EE; --z2: #C08BE0; --z3: #FF7A62; --c2: #8C9BFF; --mgb: #D3CF3F; } }
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-text-size-adjust: 100%; text-size-adjust: 100%; }
body { background: var(--ground); color: var(--ink); font: 1.125rem/1.55 Charter, "Bitstream Charter", Cambria, Georgia, serif; }
main { max-width: 60rem; margin: 0 auto; padding: 2.25rem 1.25rem 4rem; }
h1, h2, p, ul, details, .note { max-width: 38rem; text-wrap: pretty; }
h1 { font-size: 1.875rem; line-height: 1.18; letter-spacing: -.01em; text-wrap: balance; }
h2 { font-size: 1.375rem; line-height: 1.28; text-wrap: balance; }
h1 + p { margin-top: .8rem; }
section { margin-top: 3.25rem; }
section > * + * { margin-top: .9rem; }
figure { margin-top: 1.25rem; }
figure svg { display: block; width: 100%; height: auto; }
figure .wide { display: none; }
figcaption, summary, .details, .note { font: .9375rem/1.5 "Avenir Next", Avenir, "Segoe UI", system-ui, sans-serif; }
figcaption, .note { color: var(--quiet); }
figcaption { max-width: 41rem; margin-top: .6rem; text-wrap: pretty; }
i { font-family: "STIX Two Text", "Times New Roman", serif; line-height: 0; } .note i { font-family: inherit; } .n { white-space: nowrap; }
ul { list-style: none; } li + li { margin-top: .7rem; }
sup { font-size: .7em; line-height: 0; } sub { font-size: .75em; line-height: 0; } sup a { padding: .5em .2em; }
a { color: inherit; text-decoration-color: var(--line); text-underline-offset: .18em; }
:focus-visible { outline: 2px solid var(--ink); outline-offset: 3px; }
details { margin-top: 3.25rem; } summary { font-weight: 600; cursor: pointer; } .details { margin-top: .8rem; } .details li + li { margin-top: .4rem; }
.note { margin-top: 1.5rem; }
@media (min-width: 44rem) {
  body { font-size: 1.1875rem; line-height: 1.6; }
  main { padding: 4.5rem 2rem 6rem; }
  h1 { font-size: 2.375rem; } h2 { font-size: 1.625rem; }
  section { margin-top: 4.5rem; }
  figure .wide { display: block; } figure .phone { display: none; }
}
"""


def block(i, text, draw):
    return (f'<section><h2>{text["title"]}</h2>\n<figure>{svg(draw(False), f"f{i}-wide", text["alt"])}{svg(draw(True), f"f{i}-phone", text["alt"])}'
            f'<figcaption>{text["caption"]}</figcaption></figure>\n<p>{typeset(text["meaning"])}</p>\n<p><b>How sure.</b> {typeset(text["sure"])}</p></section>')


def typeset(t):
    """Keep each number with its error and unit; italic Greek in running text."""
    t = re.sub(r"\(?[+−]?[\d.]+ ± [\d.]+\)?|[\d.]+ Å|Mg <i>b</i>", r'<span class="n">\g<0></span>', t)
    return t.replace("[α/Fe]", "[<i>α</i>/Fe]")


def items(rows, css=""):
    return f"<ul{css}>" + "".join(f"<li>{typeset(r)}</li>" for r in rows) + "</ul>"


(HERE / "trends.html").write_text(f"""<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TITLE}</title><style>{CSS}</style></head><body><main>
<h1>{TITLE}</h1>
<p>{LEAD}</p>
{block(1, FIG1, figure1)}
{block(2, FIG2, figure2)}
{block(3, FIG3, figure3)}
<section><h2>What did not hold up</h2>{items(FAILED)}</section>
<section><h2>Where to pick up</h2><p>{NEXT}</p></section>
<details><summary>Sample and settings</summary>{items(DETAILS, ' class="details"')}</details>
<p class="note" id="n1">1. {NOTE}</p>
<p class="note" id="n2">2. {NOTE2}</p>
<p class="note" id="n3">3. {NOTE3}</p>
</main></body></html>
""")
print(f"outside figure 1: {outside}")
