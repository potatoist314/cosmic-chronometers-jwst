"""bad_data_check.png: right and wrong cases of the bad-data rule on DESI. Run bad_data_check.py first."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from bad_data_check import HERE, HIGH, LOW, compare, load, masks, templates
from spectral_figures import mark_rest_wavelength_axis

GALAXIES = pd.read_csv(HERE / "bad_data_galaxies.csv").set_index("targetid")
CASES = [(2843520167575553, 5518.4, "Right: a spike of 3 pixels is masked"),
         (39633362129781579, 5484.0, "Missed: bad pixels beside a gap stay"),
         (39627950869449795, 4536.8, "Wrong: a real edge at rest 4317 Å is masked")]
# Masked runs that are real absorption or a real edge, judged by eye on 2026-12-28.
REAL = [39627950869449795, 2842919279001607, 2842592643383296, 39628527020016288, 2842472501739523,
        2842678647586818, 2842662612762626, 2842599639482372, 2842472598208514, 2842557218291715]

plt.rcParams.update({"font.size": 11, "axes.titlesize": 12, "axes.titleweight": "bold"})
fig, axes = plt.subplots(2, 2, figsize=(12, 8.6))
library = templates()
for ax, (targetid, centre, title) in zip(axes.flat, CASES):
    z = GALAXIES.z[targetid]
    wave, flux, error, good, *_ = load(targetid)
    used, bad = masks(wave, flux, error, good, z)
    k = (wave / (1 + z) >= LOW) & (wave / (1 + z) <= HIGH)
    (_, *_, model), _ = compare(wave[k] / (1 + z), flux[k], error[k], used[k], library)
    show = np.abs(wave[k] - centre) < 60
    w, f, e = wave[k][show], flux[k][show], error[k][show]
    f = np.where(good[k][show] & (e < 1e3), f, np.nan)
    ax.fill_between(w, f - e, f + e, step="mid", color="0.85", lw=0, label=r"$\pm1\sigma$")
    ax.step(w, f, where="mid", color="0.25", lw=1.1, label="DESI spectrum")
    ax.plot(w, model[show], color="tab:blue", lw=1.6, label="old-galaxy template")
    hit = (used & bad)[k][show]
    ax.plot(w[hit], f[hit], "o", color="tab:red", ms=6, label="masked by the rule")
    if not hit.any():
        left = used[k][show] & (f - model[show] > 5 * e)
        ax.plot(w[left], f[left], "o", mfc="none", mec="tab:red", mew=1.6, ms=8, label=r"over 5$\sigma$, not masked")
    ax.set_xlim(w[0], w[-1])
    ax.set_xlabel(r"observed vacuum wavelength [$\mathrm{\AA}$]")
    ax.set_ylabel(r"$F_\lambda$ [$10^{-17}$ erg s$^{-1}$ cm$^{-2}$ $\mathrm{\AA}^{-1}$]")
    mark_rest_wavelength_axis(ax, z)
    ax.set_ylim(ax.get_ylim()[0] - 0.06 * np.ptp(ax.get_ylim()), None)
    ax.set_title(title, pad=10)
    ax.text(0.02, 0.03, f"{targetid}, $z={z:.3f}$", transform=ax.transAxes, fontsize=9, color="0.35")
axes[0, 0].legend(frameon=False, loc="upper left", fontsize=10)
axes[0, 1].legend(*[x[-1:] for x in axes[0, 1].get_legend_handles_labels()], frameon=False, loc="upper left", fontsize=10)

ax = axes[1, 1]
edges = np.array([0.05, 0.15, 0.25, 0.35, 0.45, 0.55, 0.76])
bins = pd.cut(GALAXIES.z, edges, include_lowest=True)
for lost, colour, marker, label in ((GALAXIES.masked_bands == "W1", "tab:red", "o", "W1 band masked"),
                                    (pd.Series(GALAXIES.index.isin(REAL), GALAXIES.index), "tab:blue", "s", "real absorption or edge masked")):
    share, count = lost.groupby(bins, observed=True).mean(), lost.groupby(bins, observed=True).size()
    ax.errorbar(GALAXIES.z.groupby(bins, observed=True).median(), 100 * share, 100 * np.sqrt(share * (1 - share) / count),
                color=colour, marker=marker, ms=7, lw=1.6, capsize=3, label=label)
ax.set(xlabel="redshift", ylabel="galaxies [%]", ylim=(-4, 104), xlim=(0.05, 0.76))
ax.set_title("Wrong: the real W1 band is lost with redshift", pad=10)
ax.legend(frameon=False, loc="center right", fontsize=10)
fig.tight_layout(h_pad=2.2, w_pad=2.5)
fig.savefig(HERE / "bad_data_check.png", dpi=130)
