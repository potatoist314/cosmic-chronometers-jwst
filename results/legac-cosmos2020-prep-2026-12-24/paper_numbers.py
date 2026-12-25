"""Numbers of the COSMOS2020 clock for the paper, and its figure, from ages.csv and the stored fits.

    MPLBACKEND=Agg ceridwen/.venv/bin/python results/legac-cosmos2020-prep-2026-12-24/paper_numbers.py < /dev/null

Writes paper/figures/legac_clock.pdf, paper_numbers.csv (clock of each selection; bootstrap over galaxies and over whole
slit masks, 10,000 resamples, seed 20261213) and prior_width.csv (clock at other prior widths, reweighted, no refit).
"""
import contextlib
import io
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "results/sandro-deck-2026-12-23")]
import prior_width as prior  # noqa: E402


def slope(g):
    x, y, n = g.universe.to_numpy(), g.age.to_numpy(), len(g)
    fit = lambda i: np.polyfit(x[i], y[i], 1)[0]  # noqa: E731
    rng = np.random.default_rng(20261213)
    pick = rng.integers(0, n, (10000, n))
    tb = x[pick] - x[pick].mean(1, keepdims=True)
    single = ((tb * y[pick]).sum(1) / (tb ** 2).sum(1)).std()
    rows = [np.flatnonzero(g["mask"] == m) for m in g["mask"].unique()]
    whole = np.std([fit(np.concatenate([rows[j] for j in rng.integers(0, len(rows), len(rows))])) for _ in range(10000)])
    return dict(n=n, masks=len(rows), clock=fit(np.arange(n)), error=single, error_masks=whole,
                older_than_universe=int((y > x).sum()), z_min=g.z.min(), z_max=g.z.max(), median_age=np.median(y))


if __name__ == "__main__":
    import plot_deck4 as deck

    d = pd.read_csv(HERE / "ages.csv")
    d["mask"] = d.target.str.split("_").str[0]
    have = d[d.on2020 & (~d.refit | ((d.finite20 == True) & (d.passed20 == True)))]  # noqa: E712
    clock = have[have.young < .1]
    inside = clock.refit.astype(bool)

    out = {"COSMOS2020, all": have, "COSMOS2020, original selection": have[have.new_in_347.astype(bool)], "young cut": clock,
           "young cut, original selection": clock[clock.new_in_347.astype(bool)], "young cut, in COSMOS2025": clock[inside],
           "young cut, not in COSMOS2025": clock[~inside]}
    t = pd.DataFrame({k: slope(v) for k, v in out.items()}).T
    t.round(4).to_csv(HERE / "paper_numbers.csv", index_label="sample")
    print(t.round(3).to_string())

    s, b = np.polyfit(clock.universe, clock.age, 1)
    left = have[have.young >= .1]
    z = np.linspace(have.z.min(), have.z.max(), 100)
    plt.rcParams.update(deck.STYLE)
    fig, ax = plt.subplots(figsize=(7.6, 3.15), layout="constrained")
    ax.plot(z, deck.universe(z), "--", color=deck.UNIVERSE, lw=1)
    ax.plot(clock.z, clock.age, "o", ms=2.6, color=deck.BLUE, mew=0, alpha=.7)
    ax.plot(left.z, left.age, "o", ms=2.9, mfc="white", mec=deck.GOLD, mew=.8)
    ax.plot(z, b + s * deck.universe(z), color=deck.INK, lw=1.5, zorder=4)
    ax.set(xlabel="$z$", ylabel=deck.AGE, xlim=(.595, 1.005), ylim=(0, 14))
    fig.legend(handles=[deck.dots(deck.BLUE, f"{len(clock)} galaxies"),
                        Line2D([], [], color=deck.INK, lw=1.5, label=f"clock value {s:.2f} ± {t.error['young cut']:.2f}"),
                        Line2D([], [], marker="o", ls="none", ms=3.5, mfc="white", mec=deck.GOLD, mew=.8,
                               label=f"{len(left)} left out: 10% or more young stars"), deck.planck],
               loc="outside upper right", ncol=2, frameon=False)
    fig.savefig(ROOT / "paper/figures/legac_clock.pdf")

    f = {}  # later runs replace earlier ones; the COSMOS2020 refits come last
    for run in ("legac-dr3-cn-free-age15-2026-11-29", "legac-199-2026-12-21", "legac-bad-data-prep-2026-12-22", HERE.name):
        f |= {k.split("-", 1)[1]: p for k, p in prior.fits(f"{run}/**").items()}
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        print("survey,sample,n,width,clock,error,median_age,ess_min,ess_p5")
        prior.clock("LEGA-C", clock.z, [f[t] for t in clock.target], {"468": np.ones(len(clock), bool)})
    (HERE / "prior_width.csv").write_text(text.getvalue())
    print(text.getvalue())
