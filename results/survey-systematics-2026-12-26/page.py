"""Write index.html, the page on the statistical and systematic error of the SDSS, GAMA, DESI and JWST clocks, from the csv files here.

    nice -n 5 ceridwen/.venv/bin/python results/survey-systematics-2026-12-26/page.py

LEGA-C is read from results/legac-systematics-2026-12-26, whose page this one follows.
"""
import base64
import io
from pathlib import Path
from types import SimpleNamespace

import matplotlib

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from astropy.cosmology import Planck18  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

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
    "xtick.labelsize": 10.5, "ytick.labelsize": 10.5, "xtick.major.size": 3, "ytick.major.size": 3, "svg.hashsalt": "clock",
    "hatch.linewidth": .7})


def read(folder):
    clock = pd.read_csv(folder / "clock.csv").set_index(["quantity", "fit"])
    galaxies = pd.read_csv(folder / "galaxies.csv")
    budget = pd.read_csv(folder / "budget.csv").set_index("name")
    budget.loc[(budget.role == "error") & (budget["size"] == 0), "role"] = "no change found"  # adds nothing to the total
    return SimpleNamespace(
        C=clock.loc[("C", "weighted")], B=clock.loc[("B", "weighted")], budget=budget,
        bins=pd.read_csv(folder / "bins.csv"), galaxies=galaxies[galaxies.clock] if "clock" in galaxies else galaxies,
        covariance={k: np.loadtxt(folder / f"covariance_{k}.csv", delimiter=",") for k in ("statistical", "total")})


NEW = {name: read(HERE / name.lower()) for name in ("SDSS", "GAMA", "DESI", "JWST")}
ALL = NEW | {"LEGA-C": read(HERE.parent / "legac-systematics-2026-12-26")}
SDSS, GAMA, DESI, JWST, LEGAC = ALL.values()
NAMES = "SDSS, GAMA, DESI and JWST"


def f(x, digits=2):
    return f"{round(x, digits) + 0.:.{digits}f}".replace("-", "−")


def signed(x):
    return ("+" if round(x, 2) > 0 else "") + f(x)


def change(survey, name):
    r = survey.budget.loc[name]
    return f"{signed(r.change)}\u00a0±\u00a0{f(r.error)}"


def listed(words):
    words = list(words)
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def correlation(matrix):
    sigma = np.sqrt(np.diag(matrix))
    return matrix / np.outer(sigma, sigma)


# Figures. Each is drawn for a laptop (760 px) and for a phone (350 px).

def canvas(width, height):
    return plt.figure(figsize=(width * PX, height * PX))


def panel(fig, x, y, width, height, xlim):
    """Axes at a place in CSS pixels from the top left, with y in pixels downwards."""
    w, h = fig.get_size_inches() / PX
    ax = fig.add_axes([x / w, 1 - (y + height) / h, width / w, height / h], xlim=xlim, ylim=(height, 0), yticks=[])
    ax.spines["left"].set_visible(False)
    ax.patch.set_visible(False)
    return ax


def write(fig, x, y, text, **style):
    w, h = fig.get_size_inches() / PX
    fig.text(x / w, 1 - y / h, text, **{"va": "center"} | style)


def clocks(wide):
    width, pitch, first, gap, height = (760, 64, 58, 22, 400) if wide else (350, 92, 16, 12, 534)
    fig = canvas(width, height)
    low, high = (max(s.C.value + sign * s.C.total for s in ALL.values()) if sign > 0 else min(s.C.value - s.C.total for s in ALL.values())
                 for sign in (-1, 1))
    ax = panel(fig, 212 if wide else 4, 0, 318 if wide else 342, height - 46, (min(low, 0) - .08, high + (.28 if wide else .24)))
    columns = (width - 164, width - 82, width)
    if wide:
        for x, text, colour in zip(columns, ("value", "statistical", "systematic"), (INK, STAT, SYST)):
            write(fig, x, 16, text, ha="right", color=colour, fontsize=10.5)
        ax.plot([1, 1], [24, height - 46], color=INK, lw=.9, zorder=1)
    for i, (name, s) in enumerate(ALL.items()):
        last = name == "LEGA-C"
        y = first + i * pitch + gap * last
        if last:
            write_rule(fig, y - (pitch + gap) / 2 if wide else y - 25)
        z, meta = s.galaxies.z, y + 10 if wide else y + 21
        write(fig, 0, y - 10 if wide else y, name, fontsize=13.5)
        write(fig, 0, meta, f"{len(s.galaxies)} galaxies, $z$ = {f(z.min())} to {f(z.max())}", color=MUTED, fontsize=10.5)
        if last:
            write(fig, 0 if wide else width, meta + 17 if wide else meta, "from its own page", ha="left" if wide else "right", color=MUTED, fontsize=10.5)
        for x, text, colour in zip(columns if wide else (width - 140, width - 70, width), (f(s.C.value), f"± {f(s.C.stat)}", f"± {f(s.C.syst)}"), (INK, STAT, SYST)):
            write(fig, x, y, text, ha="right", color=colour, fontsize=15 if wide else 13.5)
        middle = y if wide else y + 48
        if not wide:
            ax.plot([1, 1], [middle - 14, middle + 14], color=INK, lw=.9, zorder=1)
        for shift, error, colour, label in ((-7, s.C.stat, STAT, "statistical"), (7, s.C.total, INK, "total")):
            ax.errorbar(s.C.value, middle + shift, xerr=error, fmt="o", ms=5, color=colour, elinewidth=1.7, capsize=3)
            if i == 0:
                ax.annotate(label, (s.C.value + error, middle + shift), (7, 0), textcoords="offset points", va="center", color=colour, fontsize=10.5)
    ax.set_xticks([0, .5, 1, 1.5])
    ax.set_xlabel("Clock value $C$ (a perfect clock gives 1)")
    return fig


def write_rule(fig, y):
    fig.add_artist(plt.Line2D([0, 1], [1 - y * PX / fig.get_size_inches()[1]] * 2, color=RULE, lw=.8))


PARTS = {"prior_width": "Star formation history prior", "carbon_bands_masked": "Carbon bands", "photometry_catalogue": "Photometry catalogue",
         "noise_trend": "Signal-to-noise trend", "velocity_offset": "Line shift", "polynomial_order": "Polynomial order"}


def parts(wide):
    width, label, gap, pitch, top, height = (760, 192, 14, 31, 28, 379) if wide else (350, 0, 8, 52, 28, 562)
    fig = canvas(width, height)
    cell = (width - label - (len(ALL) - 1) * gap) / len(ALL)
    limit = 1.17 * max(s.C.total for s in ALL.values())
    start = -(.045 if wide else .12) * limit
    rows = [("stat", "Statistical", STAT)] + [(k, v, SYST) for k, v in PARTS.items()] + [("syst", "All systematic", SYST), ("total", "Total", INK)]
    y = [16 + i * pitch + 12 * ((i > 0) + (i > len(PARTS))) for i in range(len(rows))]
    if not wide:
        y = [v + 14 for v in y]
    for (_, text, colour), at in zip(rows, y):
        write(fig, 0, top + at - (0 if wide else 23), text, color=INK, fontsize=11.25 if wide else 10.5)
    for i, (name, s) in enumerate(ALL.items()):
        x = label + i * (cell + gap)
        ax = panel(fig, x, top, cell, height - top - 44, (start, limit))
        write(fig, x, 12, name, fontsize=12.5)
        for (key, _, colour), at in zip(rows, y):
            measured = key in s.C or key in s.budget.index
            size = s.C[key] if key in s.C else s.budget["size"][key] if measured else np.nan
            counted = key in s.C or measured and s.budget.role[key] == "error"
            small, space = (10.5, " ") if wide else (9, "\n")
            if not measured:
                ax.add_patch(Rectangle((start, at - (11 if wide else 14)), limit - start, 22 if wide else 28, fc="none", ec=FAINT, hatch="/////", lw=0))
                ax.text((limit + start) / 2, at, f"not{space}measured", ha="center", va="center", fontsize=small, linespacing=.85, bbox=dict(fc="white", ec="none", pad=1.2))
            elif counted:
                left = (size - start) / (limit - start) * cell + 36 > cell + (0 if wide else gap / 2)
                ax.plot(size, at, "o", ms=6.5, color=colour)
                ax.annotate(f(size), (size, at), (-7 if left else 7, 0), textcoords="offset points", ha="right" if left else "left", va="center", color=colour,
                            fontsize=11.25 if wide else 10)
            else:
                ax.plot(0, at, "o", ms=6, mfc="white", mec=MUTED, mew=1.2, clip_on=False)
                ax.annotate(f"none{space}found", (0, at), (7, 0), textcoords="offset points", va="center", color=MUTED, fontsize=small, linespacing=.85)
        ax.set_xticks(*(([0, .3, .6],) if wide else ([0, .6], ["0", "0.6"])))
        if wide:
            ax.set_xlabel("1σ error in $C$")
    if not wide:
        write(fig, width / 2, height - 8, "1σ error in $C$", ha="center", fontsize=11.25)
    return fig


GROUPS = [("Counted as errors", SYST), ("No change found, so not counted", MUTED), ("Other tests, not counted", INK)]
LABELS = {
    "prior_width": "Prior width, 0.2 to 0.5 dex", "carbon_bands_masked": "Carbon bands left out", "noise_trend": "Same signal-to-noise",
    "velocity_offset": "Line shift taken out", "prior_flat_age": "Prior flat in age", "half_information": "Data at half weight",
    "sodium_masked": "Na D left out", "same_wavelengths": "Same rest wavelengths", "spectrum_correction": "Shared residual removed",
    "log_dispersion": "Same velocity dispersion", "log_mass": "Same stellar mass", "no_visible_misfit": "No visible misfit",
    "single_burst": "Short burst history", "firefly_elodie": "Firefly ages, ELODIE", "firefly_miles": "Firefly ages, MILES",
    "nuv_left_out": "NUV flux left out", "nuv_catalogue": "Other NUV catalogue", "magphys": "MAGPHYS ages",
    "prior_1dex": "Prior width, 0.3 to 1 dex", "line_redshifts": "Absorption line redshifts", "line_redshifts_gas_tied": "Same, gas tied to stars",
    "resolution": "Resolution up 1.3 times", "dust_limit": "Higher dust limit",
    "polynomial_order": "Polynomial order 10 to 18", "long_range": "Range to 7079 Å, not 5345 Å", "log_sn": "S/N as second predictor", "log_fibre": "Same share of light in fibre",
    "not_young": "No recent star formation", "nearest": "$z$ below 0.15 against above",
    ("SDSS", "photometry_catalogue"): "Model magnitudes", ("GAMA", "photometry_catalogue"): "SDSS and WISE fluxes",
    ("SDSS", "sfh_bins"): "Oldest age bins split", ("JWST", "sfh_bins"): "Youngest age bins moved"}


def groups(survey):
    b = survey.budget[survey.budget.kind != "fraction"]
    counted, none = b.role == "error", b.role == "no change found"
    return [b[counted], b[none], b[~counted & ~none]]


def changes(wide):
    pitch, head, small = (33, 34, 10.5) if wide else (36, 37, 10.5)
    tests = {name: groups(s) for name, s in NEW.items()}
    ends = [e for t in tests.values() for g in t for e in (*(g.change - g.error), *(g.change + g.error))]
    xlim = min(ends) - .06, max(ends) + .06
    if wide:  # two by two, with the groups of the two surveys in a row on the same lines
        width, gap, places, height = 760, 40, [], 0
        cell, pairs = (width - gap) / 2, [list(tests.values())[k:k + 2] for k in (0, 2)]
        longest = [[max(len(t[i]) for t in pair) for i in range(3)] for pair in pairs for _ in pair]
        for rows in longest[::2]:
            body = sum(rows) * pitch + 3 * head
            places += [(x, height + 26, body) for x in (0, cell + gap)]
            height += 26 + body + 74
        height -= 30
    else:
        width, cell, places, height = 350, 350, [], 0
        longest = [[len(g) for g in t] for t in tests.values()]
        for t in tests.values():
            body = sum(map(len, t)) * pitch + head * sum(len(g) > 0 for g in t)
            places.append((0, height + 26, body))
            height += 26 + body + 74
        height -= 28
    fig = canvas(width, height)
    for i, ((name, t), (x, top, body)) in enumerate(zip(tests.items(), places)):
        ax = panel(fig, x, top, cell, body, xlim)
        write(fig, x, top - 15, name, fontsize=13.5)
        y = 0
        for (heading, colour), g, rows in zip(GROUPS, t, longest[i]):
            if i % 2 == 0 or not wide:
                write(fig, x, top + y + 17, heading, color=colour, fontsize=12.5)
            for j, (key, r) in enumerate(g.iterrows()):
                at = top + y + head + j * pitch + 5
                write(fig, x, at, LABELS.get((name, key)) or LABELS.get(key, r.title), fontsize=small)
                write(fig, x + cell, at, change(NEW[name], key), ha="right", color=MUTED, fontsize=small)
                ax.plot([0, 0], [at - top + 9, at - top + 21], color=INK, lw=.9, zorder=1)
                ax.errorbar(r.change, at - top + 15, xerr=r.error, fmt="o", ms=4.5, color=colour, elinewidth=1.3, capsize=2.5)
            y += head + rows * pitch
        ax.set_xticks([-1, -.5, 0, .5])
        ax.set_xlabel("Change of $C$")
    return fig


def ages(wide):
    fig, axes = plt.subplots(*((2, 2) if wide else (4, 1)), figsize=(760 * PX, 760 * PX) if wide else (350 * PX, 1430 * PX))
    fig.subplots_adjust(left=.062 if wide else .12, right=.995 if wide else .97, top=.923 if wide else .958, bottom=.069 if wide else .034, wspace=.14, hspace=.29 if wide else .27)
    width, height = fig.get_size_inches() / PX
    for x, text, colour in zip((0, 150), ("Left bar: statistical", "Right bar: total"), (STAT, INK)):
        write(fig, x, 10, text, color=colour)
    for ax, (name, s) in zip(axes.flat, NEW.items()):
        z, age, t = s.galaxies.z, s.galaxies.age, Planck18.age(s.galaxies.z.to_numpy()).value
        grid = np.linspace(z.min(), z.max(), 100)
        pad = .04 * np.ptp(z)
        ax.set(xlim=(z.min() - pad, z.max() + pad), ylim=(np.floor(age.min()), np.ceil(age.max())), xlabel="Redshift")
        ax.plot(z, age, "o", ms=2.6 if len(z) > 100 else 3.4, mec="none", color=FAINT, zorder=1)
        ax.plot(grid, age.mean() + s.C.value * (Planck18.age(grid).value - t.mean()), color="#8D9399", lw=1.3, zorder=2)
        pixel = np.ptp(ax.get_xlim()) / (ax.get_position().width * width)
        for shift, column, colour in ((-4, "stat", STAT), (4, "total", INK)):
            ax.errorbar(s.bins.z + shift * pixel, s.bins.age, yerr=s.bins[column], fmt="none", ecolor=colour, elinewidth=1.8, capsize=2, zorder=3)
        ax.plot(s.bins.z, s.bins.age, "o", ms=5, color=INK, mec="white", mew=.8, zorder=4)
        ax.set_title(name, fontsize=13.5, loc="left")
        ax.yaxis.set_major_locator(plt.MaxNLocator(6, integer=True))
        ax.xaxis.set_major_locator(plt.MaxNLocator(4, steps=[1, 2, 5, 10]))
        if ax.get_subplotspec().is_first_col():
            ax.set_ylabel("Mass-weighted age (Gyr)")
    return fig


def together(wide):
    fig, axes = plt.subplots(*((2, 2) if wide else (4, 1)), figsize=(760 * PX, 800 * PX) if wide else (350 * PX, 1500 * PX))
    fig.subplots_adjust(left=.075 if wide else .14, right=.998, top=.965 if wide else .981, bottom=.065 if wide else .034, wspace=.2, hspace=.25 if wide else .3)
    for ax, (name, s) in zip(axes.flat, NEW.items()):
        n, r = len(s.bins), correlation(s.covariance["total"])
        ax.imshow(np.where(np.eye(n), np.nan, r), cmap=PURPLE_GREEN, vmin=-1, vmax=1)
        for i in range(n):
            for j in range(n):
                ax.text(j, i, "1" if i == j else f(r[i, j]), ha="center", va="center", fontsize=11.25 if wide or n < 6 else 9.75,
                        color=MUTED if i == j else "white" if r[i, j] < -.8 else INK)
        ax.set_xticks(range(n), [f(v) for v in s.bins.z])
        ax.set_yticks(range(n), [f(v) for v in s.bins.z])
        ax.tick_params(length=0)
        ax.spines[:].set_visible(False)
        ax.set_title(name, fontsize=13.5, loc="left")
        ax.set_xlabel("Mean redshift of the bin")
        if ax.get_subplotspec().is_first_col():
            ax.set_ylabel("Mean redshift of the bin")
    return fig


def picture(draw, alt):
    def uri(wide):
        out, fig = io.BytesIO(), draw(wide)
        fig.savefig(out, format="svg", metadata={"Date": None})
        plt.close(fig)
        return "data:image/svg+xml;base64," + base64.b64encode(out.getvalue()).decode()
    return f'<picture><source media="(max-width: 700px)" srcset="{uri(False)}"><img src="{uri(True)}" alt="{alt}"></picture>'


# Numbers and lists that the text needs and no csv file holds as such.

def missing(name, surveys):
    return [k for k, s in surveys.items() if name not in s.budget.index or s.budget.role[name] == "not measured"]


def total_with_prior(s):
    size = s.budget["size"].prior_width
    return np.sqrt(s.C.total ** 2 - size ** 2 + (size / 3 ** .5) ** 2)


def other_way(survey, name):
    return f"{f(survey.budget.total_if_switched[name])} (now {f(survey.C.total)})"


off = {k: abs(s.C.value - 1) / s.C.total for k, s in NEW.items()}
far = [k for k in NEW if off[k] > 2]
gradients = listed(f'{f(s.B.value, 1)} <span class="stat">±&nbsp;{f(s.B.stat, 1)}</span> <span class="syst">±&nbsp;{f(s.B.syst, 1)}</span> Gyr in {k}'
                   for k, s in NEW.items())


def nearest_farthest(survey, column):
    """Median of a column in the nearest and in the farthest redshift bin."""
    g = survey.galaxies
    return g[column].groupby(pd.cut(g.z, [survey.bins.z_low[0], *survey.bins.z_high], right=False), observed=True).median().iloc[[0, -1]]


noise = {k: nearest_farthest(NEW[k], "sn") for k in ("SDSS", "DESI")}
fibre = 100 / 10 ** nearest_farthest(DESI, "log_fibre")  # log_fibre is the light of the galaxy over the light in the fibre
near = DESI.budget.loc["nearest"]
percent = {k: f"{100 * SDSS.budget['size'][k] / SDSS.C.value:.1f}".removesuffix(".0") for k in ("model_low", "model_high")}
corners = listed(f"{f(correlation(s.covariance['total'])[0, -1])} in {k}" for k, s in NEW.items())
largest = max(np.abs(correlation(s.covariance["statistical"]) - np.eye(len(s.bins))).max() for s in NEW.values())
untested = pd.concat({k: s.budget[s.budget.role == "no change found"] for k, s in NEW.items()})
weakest = untested.largest_change_95.idxmax()
swap, carbon = GAMA.budget.loc["photometry_catalogue"], SDSS.budget.loc["carbon_bands_masked"]
moved = pd.read_csv(HERE / "gama/pairs.csv").query("effect == 'photometry_catalogue'")
both = pd.read_csv(HERE.parent / "desi-long-range-2026-12-29/both.csv")
younger = both.age_long - both.age_sdss
swap_clock = [np.polyfit(Planck18.age(moved.z.to_numpy()).value, moved[k], 1)[0] for k in ("before", "after")]

QUESTIONS = [
    ("Count the full photometry change in GAMA?", "I would, because neither catalogue is shown to be right.", other_way(GAMA, "photometry_catalogue")),
    ("Count the signal-to-noise trend in SDSS and DESI?", "I would. The clock should not depend on how good the spectra are.",
     "".join(f"<span>{k} {other_way(NEW[k], 'noise_trend')}</span>" for k in ("SDSS", "DESI"))),
    ("Count the carbon bands in SDSS?", "I would, the same call as in LEGA-C.", other_way(SDSS, "carbon_bands_masked")),
    ("How wide is the prior term?",
     "I would keep 0.2 to 0.5 dex as ±1 sigma, the same call as in LEGA-C. The total is lower if every width in that range is equally likely.",
     "".join(f"<span>{k} {f(total_with_prior(s))} (now {f(s.C.total)})</span>" for k, s in NEW.items())),
    ("Count differences between galaxies?",
     "I would report them beside the clock, not count them."
     f"<span>Same velocity dispersion in SDSS: {change(SDSS, 'log_dispersion')}.</span>"
     f"<span>Same share of light in the fibre in DESI: {change(DESI, 'log_fibre')}. A nearby galaxy shows only its centre in the fibre "
     f"({fibre.iloc[0]:.0f} per cent of its light), a distant one most of itself ({fibre.iloc[-1]:.0f} per cent). This follows redshift, so I cannot fully separate it from ageing.</span>"
     f"<span>Near against far in DESI: below <i>z</i>&nbsp;=&nbsp;{f(DESI.bins.z_high[0])} the clock is much steeper than above, by {change(DESI, 'nearest')} ({f(near.change / near.error, 1)} sigma).</span>",
     f"<span>SDSS {other_way(SDSS, 'log_dispersion')}</span><span>DESI fibre {other_way(DESI, 'log_fibre')}</span>"
     f"<span>DESI near/far {other_way(DESI, 'nearest')}</span>"),
]
GAPS = [("Carbon bands left out", "carbon_bands_masked"), ("Second photometry catalogue", "photometry_catalogue"),
        ("Carbon and nitrogen fixed against free", "carbon_nitrogen"),
        ("Order of the continuum polynomial", "polynomial_order"),
        ("Stellar library, isochrones and initial mass function", "model_high")]

CSS = f"""
:root {{ color-scheme: light; --stat: {STAT}; --syst: {SYST}; --ink: {INK}; --muted: {MUTED}; --rule: {RULE}; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #fff; color: var(--ink); font: 18px/1.5 "STIX Two Text", STIXGeneral, Georgia, serif;
  font-variant-numeric: lining-nums tabular-nums; }}
main {{ width: min(760px, 100% - 40px); margin: 40px auto 72px; }}
h1, h2 {{ font-weight: 600; font-size: 24px; line-height: 1.2; text-wrap: balance; }}
h1 {{ margin: 0 0 24px; }}
h2 {{ margin: 64px 0 12px; }}
p {{ margin: 0 0 12px; max-width: 68ch; }}
a {{ color: inherit; text-underline-offset: 3px; }}
a:focus-visible {{ outline: 2px solid var(--stat); outline-offset: 3px; }}
.stat {{ color: var(--stat); }} .syst {{ color: var(--syst); }}
.stat, .syst {{ white-space: nowrap; }}
img {{ display: block; width: 100%; height: auto; margin: 8px 0 18px; }}
ul {{ list-style: none; margin: 0; padding: 0; }}
ul li {{ margin: 0 0 14px; max-width: 68ch; }}
b {{ font-weight: 600; }}
table {{ border-collapse: collapse; width: 100%; margin: 20px 0 16px; line-height: 1.35; }}
th, td {{ text-align: left; vertical-align: top; padding: 7px 24px 7px 0; border-bottom: 1px solid var(--rule); }}
th {{ font-weight: 400; color: var(--muted); }}
th:last-child, td:last-child {{ padding-right: 0; }}
.gaps td {{ border: 0; padding-block: 5px; }}
.calls td {{ padding-block: 14px; }}
.calls td:first-child, .calls th:first-child {{ width: 1.6em; padding-right: 0; }}
.calls td:last-child, .calls th:last-child {{ width: 12.8em; }}
.calls td:nth-child(2) span {{ margin-top: 8px; }}
.calls b, .calls span {{ display: block; }}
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
gaps = "".join(f"<tr><td>{title}</td><td>{', '.join(missing(name, ALL))}</td></tr>" for title, name in GAPS)
gaps += "<tr><td>Emission at 6565&nbsp;Å observed left in the fit (Hα at redshift 0)</td><td>DESI</td></tr>"  # notes/learned.md, 2026-12-29
gone = [title.lower() for name, title in PARTS.items() if far and len(missing(name, {k: NEW[k] for k in far})) == len(far)]
one = len(far) == 1
distance = (f"{'Only ' * one}{listed(far)} {'is' if one else 'are'} more than twice {'its' if one else 'their'} total error away from 1 "
            f"({listed(f(off[k], 1) for k in far)} times)" + (f", but {'its' if one else 'their'} {listed(gone)} {'is' if len(gone) == 1 else 'are'} not tested" if gone else "")
            + "." if far else "No survey is more than twice its total error away from 1.")

HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{NAMES} clocks with systematic errors</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>{NAMES} clocks with systematic errors</h1>
{picture(clocks, "Clock value of SDSS, GAMA, DESI, JWST and LEGA-C with statistical and total error, and a line at 1: " + "; ".join(
    f"{k} {f(s.C.value)} ± {f(s.C.stat)} statistical ± {f(s.C.syst)} systematic" for k, s in ALL.items()) + ".")}
<p>The clock value <i>C</i> is how many Gyr the galaxies age while the Universe ages by 1&nbsp;Gyr, measured inside each survey on its own (mass weighted,
cosmology independent). {distance}</p>
<p>The same gradient without assuming a cosmology is <i>B</i>&nbsp;=&nbsp;{gradients}. For a perfect clock <i>B</i> is 1/<i>H</i>(<i>z</i>), so it gets smaller at
high redshift.</p>

<h2>Which parts make up each error?</h2>
{picture(parts, "One sigma error in C of each part in each survey. " + " ".join(
    f"{k}: " + ", ".join(f"{t.lower()} " + ("not measured" if n in missing(n, {n: s}) or n not in s.budget.index else f(s.budget['size'][n]) if s.budget.role[n] == "error" else "none found")
                         for n, t in PARTS.items()) + "." for k, s in ALL.items()))}
<p>A filled dot is counted. An open circle was tested and shows no change above its noise. A hatched cell was never tested, so that survey may have a larger error than shown.</p>

<h2>What did each change of the analysis do to the clock?</h2>
{picture(changes, f"Change of C with its error for each test in {NAMES}, in three groups.")}
<p>Error bars are 1&nbsp;sigma. For the prior I count half of the change. For the others I take out the noise of the change, so the counted size is a little smaller.</p>
<p>The other tests repeat a counted one, compare different galaxies or wavelengths, use a short burst (which fits worse), or take ages from other codes.</p>

<h2>Galaxy ages and the fitted clock</h2>
{picture(ages, f"Age against redshift for {NAMES}: single galaxies, mean ages in redshift bins with statistical and total error, and the fitted line.")}
<p>Grey points are single galaxies and black points are means in redshift bins. The line is the weighted fit. It is straight in cosmic time, so it curves a little in redshift. Error bars are 1&nbsp;sigma.</p>
<p>Do not compare the ages of DESI and SDSS directly. Five galaxies have a spectrum in both, and over the same wavelengths DESI makes them
{f(-younger.mean(), 1)} ± {f(younger.sem(), 1)}&nbsp;Gyr younger. The two sets of fits had different settings. This is not explained and not counted.</p>

<h2>Which bins move together?</h2>
{picture(together, f"Correlation between the mean ages of the redshift bins from the total error, for {NAMES}.")}
<p>Green pairs move the same way, purple pairs the opposite way. The systematic errors tilt the age trend, so the nearest and the farthest bin pull apart:
their correlation is {corners}. With the statistical error alone no pair is above {f(largest)}.</p>

<h2>How each part was sized</h2>
<ul>
<li><b>Signal-to-noise trend.</b> Near galaxies have better spectra than far ones (median {noise["SDSS"].iloc[0]:.0f} in the nearest bin and {noise["SDSS"].iloc[-1]:.0f} in the
farthest in SDSS, {noise["DESI"].iloc[0]:.0f} and {noise["DESI"].iloc[-1]:.0f} in DESI). I lowered the weight of each better spectrum to one common signal-to-noise ratio
(the noisiest tenth keep their own), and compared with the same weights shuffled between the galaxies.
The SDSS clock changes by {change(SDSS, "noise_trend")} and the DESI clock by {change(DESI, "noise_trend")}, the opposite sign. With less weight on the data
the ages move towards the average age of the prior, 6.4&nbsp;Gyr. Most SDSS galaxies are older than that and most DESI galaxies are younger. A lower weight does not give a better age. It only tests how much the clock leans on the noise.</li>
<li><b>Photometry catalogue in GAMA.</b> {swap.n} galaxies were fitted again with SDSS and WISE photometry in place of GAMA's. Their clock goes from
{f(swap_clock[0])} to {f(swap_clock[1])}, a change of {change(GAMA, "photometry_catalogue")}. This is the largest term of the four surveys.</li>
<li><b>Carbon bands in SDSS.</b> {carbon.n} galaxies were fitted with and without the carbon absorption bands. The clock changes by
{change(SDSS, "carbon_bands_masked")}. In LEGA-C the same test gives {change(LEGAC, "carbon_bands_masked")}, the opposite sign.</li>
<li><b>Polynomial order in DESI and LEGA-C.</b> In DESI {DESI.budget.n.polynomial_order} galaxies were fitted with a continuum polynomial of order 10 and of order 18. The clock changes by
{change(DESI, "polynomial_order")}. In LEGA-C all {LEGAC.budget.n.polynomial_order} galaxies were fitted again at order 6 in place of 10, and the clock changes by
{change(LEGAC, "polynomial_order")}. I found no change in either. The LEGA-C clock and its other systematic errors were measured at order 10.</li>
<li><b>Wavelength range in DESI.</b> {DESI.budget.n.long_range} galaxies at the two ends (30 at <i>z</i>&nbsp;=&nbsp;0.05 to 0.10 and 30 at 0.30 to 0.38) were fitted again over 3604 to 7079&nbsp;Å
in place of 3520 to 5345&nbsp;Å, with Na&nbsp;D left out and polynomial order 35 in place of 18. The clock changes by {change(DESI, "long_range")}, so I found no change.</li>
<li><b>Star formation history prior.</b> Half of the change from a prior width of 0.2 dex to 0.5 dex, as in LEGA-C.</li>
</ul>

<h2>Your call</h2>
<table class="calls">
<thead><tr><th></th><th>What I would do</th><th>Total error the other way</th></tr></thead>
<tbody>{calls}</tbody>
</table>

<h2>Not measured yet</h2>
<table class="gaps">
<thead><tr><th>Test</th><th>Missing in</th></tr></thead>
<tbody>{gaps}</tbody>
</table>
<p>Every fit uses the α-MC models of <a href="https://doi.org/10.3847/1538-4357/ae0cba">Park et al. (2025)</a>: α-enhanced aMIST isochrones, C3K spectra and a Kroupa initial mass function. A like-for-like
test of the isochrones and the library needs other models that also vary α. sMILES (<a href="https://doi.org/10.1093/mnras/stad1647">Knowles et al. 2023</a>, BaSTI
isochrones) does, but its grid is not in Ceridwen yet. It covers 3540 to 7410&nbsp;Å only, so photometry outside that range would have to be left out.</p>
<p>For the size of a change of stellar models, <a href="https://doi.org/10.3847/1538-4357/ab9eb0">Moresco et al. (2020)</a>, table 3, <i>z</i>&nbsp;=&nbsp;0.175, find changes of <i>H</i>(<i>z</i>) from the 4000&nbsp;Å break that add in quadrature to
{percent["model_high"]} per cent, or {percent["model_low"]} per cent without the most discrepant evolution model. The same percentage of the clock would raise the SDSS total from {f(SDSS.C.total)} to
{f(SDSS.budget.total_if_switched.model_high)} or {f(SDSS.budget.total_if_switched.model_low)}, and the DESI total from {f(DESI.C.total, 3)} to {f(DESI.budget.total_if_switched.model_high, 3)} or {f(DESI.budget.total_if_switched.model_low, 3)}. Their table stops at <i>z</i>&nbsp;=&nbsp;1.475, so it says nothing for JWST.</p>

<footer><p>The tests with no change found used {untested.n.min()} to {untested.n.max()} galaxies. The weakest ({weakest[0]}, {LABELS.get(weakest, LABELS.get(weakest[1], untested.title[weakest])).lower()})
could still hide a change of {f(untested.largest_change_95.max(), 1)}.</p></footer>
</main>
</body>
</html>
"""
(HERE / "index.html").write_text(HTML)
