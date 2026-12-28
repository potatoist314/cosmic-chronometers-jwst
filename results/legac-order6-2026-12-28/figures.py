"""Three figures and index.html for the order 6 test, from comparison.csv, summary.csv, residuals.csv and flags.csv.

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
from matplotlib.ticker import MultipleLocator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
STYLE = Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle"
C10, C6, INK, GREY = "#A36F00", "#2271B5", "#222222", "#5A5F66"
COLOUR = {"10": C10, "6": C6}
NUMBER = r"[+−]?\d[\d.,]*(?: ± [\d.]*\d)?(?: (?:Å|Gyr|%))|[+−]?\d[\d.]* ± [\d.]*\d|order \d+"  # kept on one line in the text
GALAXIES = {"M7_124875": "Nearest", "M20_77982": "Middle", "M10_217653": "Farthest"}

d = pd.read_csv(HERE / "comparison.csv")
summary = pd.read_csv(HERE / "summary.csv", index_col="quantity")
res = pd.read_csv(HERE / "residuals.csv")
flagged = pd.read_csv(HERE / "flags.csv", keep_default_na=False)
Z = d.groupby("end").z.median()


def signed(v, n):
    return f"{v:+.{n}f}".replace("-", "−")


def swarm(y, dy, dx):
    """Sideways offsets that keep points at least one marker apart."""
    x = np.zeros(len(y))
    done = []
    for i in np.argsort(y):
        for k in range(40):
            x[i] = dx * ((k + 1) // 2) * (-1) ** k
            if all(((x[i] - x[j]) / dx) ** 2 + ((y[i] - y[j]) / dy) ** 2 >= .98 for j in done):
                break
        done.append(i)
    return x


def ages(phone):
    fig, ax = plt.subplots(figsize=(3.58, 4.1) if phone else (7.2, 4.5))
    ax.axhspan(-.17, .17, color="#E4E7EA", lw=0, zorder=0)
    ax.axhline(0, color=INK, lw=.8, zorder=1)
    for x, end in enumerate(("near", "far")):
        y = (d.age_6 - d.age_10)[d.end == end].to_numpy()
        ax.scatter(x - (.2 if phone else .13) + swarm(y, .13 if phone else .11, .06 if phone else .036), y, s=22 if phone else 30, color="#8A9097", lw=0, zorder=3)
        m, e = summary.loc["age", [end, end + "_se"]]
        at = x + (.24 if phone else .17)
        ax.errorbar(at, m, e, fmt="o", ms=9, color=INK, elinewidth=1.8, capsize=5, capthick=1.8, zorder=4)
        ax.annotate(f"{signed(m, 2)} ± {e:.2f}", (at, m + e), (0, 7), textcoords="offset points", ha="center", va="bottom", fontsize=10 if phone else 12, color=INK)
    ax.text(1.49, -.2, "repeat noise", ha="right", va="top", color=GREY, fontsize=9)
    ax.set(xlim=(-.5, 1.5), ylim=(-1.75, 2.5), ylabel="Change of age, order 6 − order 10 (Gyr)")
    ax.set_xticks([0, 1], [f"{n}\n$z$ = {lo:.3f} to {hi:.3f}" for n, (lo, hi) in
                           zip(("30 nearest", "30 farthest"), d.groupby("end").z.agg(["min", "max"]).loc[["near", "far"]].to_numpy())])
    ax.tick_params(axis="x", length=0, labelsize=10 if phone else 11, labelcolor=INK)
    ax.yaxis.set_major_locator(MultipleLocator(1))
    return fig


def curve(t, n, level=False):
    """Observed wavelength and the 16, 50, 84 % curves over their own mean; NaN in masked stretches over 40 pixels."""
    with h5py.File(ROOT / t["folder" + n] / "ceridwen_derived_outputs.h5") as h:
        w, m = h["spectrum/wavelength"][:], h["spectrum/mask"][:] > 0
        q = np.array([h[f"calibration/polynomial_{k}"][:] for k in ("q16", "q50", "q84")])
    q = q if level else q / q[1, m].mean()
    i = np.flatnonzero(m)
    q[:, :i[0]] = q[:, i[-1] + 1:] = np.nan
    for a, b in zip(i[:-1], i[1:]):
        if b - a > 40:
            q[:, a + 1:b] = np.nan
    return w[i[0]:i[-1] + 1], q[:, i[0]:i[-1] + 1]


def draw_curves(ax, t, level=False):
    """Both curves, labelled at their right-hand ends."""
    ends = {}
    for n in ("10", "6"):
        w, q = curve(t, n, level)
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


def polynomials_rows(phone=False, level=False):
    fig, axes = plt.subplots(3, 1, figsize=(3.58, 6.6) if phone else (7.2, 7.0), sharey=not level)
    for ax, (name, where) in zip(axes, GALAXIES.items()):
        t = d[d.target == name].iloc[0]
        ends = draw_curves(ax, t, level)
        rest_axis(ax, t.z, ax is axes[0], 200 if phone else 100)
        ax.xaxis.set_major_locator(MultipleLocator(400 if phone else 200))
        if not level:
            ax.set_ylim(.86, 1.08)
            ax.yaxis.set_major_locator(MultipleLocator(.05))
        end_labels(ax, ends, (.028 if phone else .02) if not level else .09 * np.ptp(ax.get_ylim()), 9 if phone else 10)
        ax.text(.02, .03, f"{where}, $z$ = {t.z:.3f}", transform=ax.transAxes, va="bottom", fontsize=10 if phone else 11, color=INK)
    axes[-1].set_xlabel("Observed vacuum wavelength (Å)")
    axes[1].set_ylabel("Flux correction" if level else "Flux correction ÷ its mean")
    return fig


def polynomials_columns():
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9), sharey=True)
    for ax, (name, where) in zip(axes, GALAXIES.items()):
        t = d[d.target == name].iloc[0]
        ends = draw_curves(ax, t)
        rest_axis(ax, t.z, step=200)
        ax.xaxis.set_major_locator(MultipleLocator(300))
        ax.set(ylim=(.86, 1.08), xlabel="Observed vacuum wavelength (Å)")
        ax.text(.03, .04, f"{where}, $z$ = {t.z:.3f}", transform=ax.transAxes, fontsize=11)
    end_labels(axes[-1], ends, .012)
    axes[0].set_ylabel("Flux correction ÷ its mean")
    return fig


def residuals(phone):
    """Each end over the full range and, beside it (below it on a phone), a close-up of the red edge."""
    if phone:
        fig, axes = plt.subplots(4, 1, figsize=(3.58, 8.6), sharey=True)
    else:
        fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.8), sharey=True, width_ratios=(1.9, 1))
    for (full, close), end, title in zip(axes.reshape(2, 2), ("near", "far"), ("30 nearest", "30 farthest")):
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
            ax.set(xlim=limits, ylim=(-8, 12))
            ax.yaxis.set_major_locator(MultipleLocator(4))
            ax.text(.03, .04, name, transform=ax.transAxes, fontsize=10 if phone else 11)
        close.text(4645, -6.1, "4645 Å", ha="center", va="bottom", fontsize=9, color=INK)
        end_labels(close, {n: res[f"{end}_{n}"].iloc[-1] for n in ("10", "6")}, 2 if phone else 1.4, 9 if phone else 10)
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
        ("floor", "Noise floor (percentage points of flux)", 2), ("sigma", "Velocity dispersion (km/s)", 1),
        ("spec_chi2", "χ² of the spectrum", 1), ("phot_chi2", "χ² of the photometry", 1), ("lnz", "ln evidence", 1)]


def changes():
    cell = '<td><span class="v">{}</span> ± <span class="e">{:.{}f}</span></td>'
    body = "".join(f'<tr><th scope="row">{name}</th>' + "".join(cell.format(signed(summary.loc[k, a], n), summary.loc[k, b], n) for a, b in
                   (("near", "near_se"), ("far", "far_se"), ("far_minus_near", "error"))) + "</tr>" for k, name, n in ROWS)
    return ('<table class="numbers"><caption>Order 6 minus order 10, mean and its error</caption><thead><tr><td></td><th scope="col">Near</th>'
            f'<th scope="col">Far</th><th scope="col">Far minus near</th></tr></thead><tbody>{body}</tbody></table>')


def readable(flag):
    for a, b in (("cfht_megacam_us_9301", "CFHT u*"), ("spitzer_irac_ch2", "IRAC2"), ("subaru_suprimecam_ia", "Subaru IA"), ("alpha", "α")):
        flag = flag.replace(a, b)
    flag = re.sub(r" band ([+-])([\d.]+) sigma", lambda m: f" band {'−' if m[1] == '-' else '+'}{m[2]}σ", flag)
    return "<br>".join(html.escape(f[0].upper() + f[1:]) for f in flag.split("; ")) if flag else ""


def flags():
    rows = flagged[(flagged.flags_10 != "") | (flagged.flags_6 != "")]
    body = "".join(f'<tr><th scope="row">{t.target}</th><td>{t.z:.4f}</td><td>{readable(t.flags_10)}</td><td>{readable(t.flags_6)}</td></tr>' for t in rows.itertuples())
    return ('<table class="flags"><thead><tr><th scope="col">Galaxy</th><th scope="col"><i>z</i></th><th scope="col">Order 10</th>'
            f'<th scope="col">Order 6</th></tr></thead><tbody>{body}</tbody></table>')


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
.e{display:inline-block;min-width:2.55em;text-align:left}
.flags th,.flags td:nth-child(2){white-space:nowrap}
.flags td{min-width:80px}.flags td:nth-child(n+3){min-width:260px}
details{margin-top:28px;max-width:860px}
summary{cursor:pointer;font-size:20px;width:fit-content}
details p{margin:12px 0 18px;max-width:720px}
@media (max-width:1000px){.result{display:block}.result picture{display:block;max-width:720px}.words{margin-top:16px;max-width:720px}}
@media (max-width:760px){
 body{font-size:17px}main{padding:28px 16px 64px}.answer{font-size:26px;margin-top:24px}.result,.rest{margin-top:52px}
 .numbers{min-width:0}.numbers tbody th{white-space:normal;min-width:88px;max-width:88px;padding-right:0}.numbers td,.numbers thead th{padding-left:10px}
 .flags td,.flags th{padding-right:16px}.flags td:nth-child(n+3){min-width:190px}}
@media print{.result{break-inside:avoid}}
"""


def section(figure, heading, caption, text=""):
    return (f'<section class="result"><h2>{heading}</h2>{figure}<div class="words"><p class="caption">{caption}</p>'
            + (f"<p>{text}</p>" if text else "") + "</div></section>")


def page():
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>LEGA-C ages with a smaller calibration polynomial</title><style>{CSS}</style></head><body><main>
<h1>LEGA-C ages with a smaller calibration polynomial</h1>
<p class="lead">Our fits multiply the model spectrum by a smooth curve, to absorb errors in the flux calibration. The LEGA-C clock used a polynomial of <span class="ten">order 10</span>. Sandro's rule, one order for every 100 Å fitted, gives 6. We refitted the 30 nearest and the 30 farthest galaxies of the clock at <span class="six">order 6</span> and changed nothing else.</p>
<p class="answer">Galaxies come out 0.36 ± 0.08 Gyr older at order 6. Whether the near ones shift more than the far ones is not settled by 60 galaxies.</p>
{section(picture(ages, "Change of age for each of 60 galaxies. The mean is +0.44 Gyr for the near group and +0.28 Gyr for the far group."),
"The ages move; the clock might",
"Change in mass weighted age, order 6 minus order 10, for each galaxy. Large points: mean and its error, near +0.44 ± 0.10 Gyr, far +0.28 ± 0.12 Gyr. Two runs of one fit with different random numbers differ by about 0.17 Gyr (grey band, from an earlier test of 12 galaxies), so most of the spread is real.",
"The near galaxies shift by 0.16 ± 0.15 Gyr more than the far ones. In these 60 galaxies the clock slope goes from 1.22 to 1.33, a change of +0.12 ± 0.09. For scale, the full clock of 468 galaxies is 1.09 ± 0.16 (every galaxy with equal weight, as here; 1.06 ± 0.17 weighted; statistical errors). Refitting all 468 would bring the error on the change down to about 0.06.")}
{section(picture(polynomials_rows, "Calibration curves of three galaxies. The order 10 curve has more bends than the order 6 curve."),
"What the two curves look like",
"Fitted calibration curves for the nearest galaxy, the one in the middle of the 60, and the farthest. Band: 16 to 84 % of the posterior.")}
{section(picture(residuals, "Mean residual against rest-frame wavelength for near and far galaxies. Both dip near 4645 Å, more at order 6."),
"The larger order hides part of a dip near 4645 Å",
"Mean difference between data and model. Near 4645 Å the data fall 2 to 4 % below the model at both ends. Shaded: error of the mean.",
"The dip follows the galaxies, not the observed wavelength. We split the 60 into five redshift groups, where it falls anywhere from 7,445 to 9,287 Å observed. In each group the lowest point stays between 4641 and 4649 Å rest and the depth between 2.7 and 3.6 % at order 6, the same within the errors. A calibration error at a fixed observed wavelength would not do that, so this points to the stellar model. It does not prove it: the dip is also close to the red end of the fitted window in every galaxy. At order 10 the curve bends enough to cover about a third of the dip.</p><p>The price is a slightly worse fit in every galaxy: χ² rises by 27 on average, for four fewer coefficients. The evidence is split: 21 galaxies favour order 6 and 14 favour order 10 by more than 5 in ln Z, and 25 are undecided.")}
<section class="rest"><h2>Everything that changed</h2>
<div class="scroll" tabindex="0" role="region" aria-label="Everything that changed">{changes()}</div>
<details><summary>Galaxies with a flag</summary>
<p>All 60 fits were looked at beside their order 10 fit: photometry, spectrum and posteriors. 22 carry a flag at order 6 and 22 at order 10. All stay in the comparison. Without the flagged ones the shifts are +0.39 (25 near) and +0.29 Gyr (13 far).</p>
<div class="scroll" tabindex="0" role="region" aria-label="Galaxies with a flag">{flags()}</div></details>
<details><summary>Settings</summary>
<p>LEGA-C DR3 spectra, 4074.5 to 4666.1 Å rest frame; COSMOS2020 photometry; bad pixels and bands masked; 14 age bins up to 15 Gyr, independent of cosmology; [Fe/H], [α/Fe], [C/Fe], [N/Fe], dust and dispersion free; noise floor free between 1 and 10 %; prior width 0.1 on each polynomial coefficient; 500 live points, 65 inner steps, seed 20260832. Near: <i>z</i> 0.603 to 0.622. Far: <i>z</i> 0.895 to 0.999.</p>
<p>Ages are posterior medians; errors on means come from resampling galaxies. χ² uses the measured errors and the order 10 noise floor for both fits.</p>
<p>Repeat noise: 0.17 Gyr is the rms difference between two runs (seeds 20260832 and 20260833) of 12 LEGA-C galaxies, 5 of them among these 60. Order, wavelength window and age bins are the same as here. Those runs differ from these in three ways: [C/Fe] and [N/Fe] were fixed, the sampler took 33 inner steps, and 6 of the 12 used COSMOS2025 photometry. With [C/Fe] and [N/Fe] free and 65 steps, 35 of 36 galaxies fitted twice differ by 0.25 Gyr. The lower limit of the noise floor also changed between those runs, so part of that may not be noise; the galaxy left out, M20_84014, changed by 1.0 Gyr because its floor sat at the old limit.</p></details>
</section></main></body></html>
"""


if __name__ == "__main__":
    with plt.style.context([STYLE, {"font.family": ["Helvetica Neue", "DejaVu Sans"], "mathtext.fontset": "custom", "mathtext.it": "Charter:italic", "figure.constrained_layout.h_pad": .08}], after_reset=True):
        (HERE / "previews").mkdir(exist_ok=True)
        for letter, fig in (("a", polynomials_rows()), ("b", polynomials_columns()), ("c", polynomials_rows(level=True))):
            fig.savefig(HERE / f"previews/polynomials-{letter}.png")
            plt.close(fig)
        (HERE / "index.html").write_text(re.sub(r"<p[ >].*?</p>", lambda m: re.sub(NUMBER, r'<span class="n">\g<0></span>', m[0]), page()))
