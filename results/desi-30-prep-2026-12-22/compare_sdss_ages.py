"""DESI ages beside the SDSS 501 ages at the same redshift: python compare_sdss_ages.py OUT.png.

Offset = DESI age minus the median age of the SDSS galaxies within 0.02 in z (at least 20 of them; SDSS ends at z = 0.30).
Reads parameters.csv; writes age_offset_sdss.csv and prints the median offset per redshift group and its slope with z.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sdss = pd.read_csv(HERE.parent / "sdss-500-2026-11-26/validation.csv")
desi = pd.read_csv(HERE / "parameters.csv", dtype={"targetid": str}).sort_values("z")
age = "mass_weighted_age_gyr"


def near(z):
    ages = sdss.age_q50[(sdss.z - z).abs() < 0.02]
    return [len(ages), *(np.percentile(ages, [50, 16, 84]) if len(ages) >= 20 else [np.nan] * 3)]


match = np.array([near(z) for z in desi.z])
table = desi[["targetid", "z", "redshift_group", f"{age}_p16", age, f"{age}_p84"]].assign(
    sdss_galaxies=match[:, 0].astype(int), sdss_median_age_gyr=match[:, 1].round(2), offset_gyr=(desi[age] - match[:, 1]).round(2))
table.to_csv(HERE / "age_offset_sdss.csv", index=False)
both = table.dropna(subset=["offset_gyr"])
for group, rows in table.groupby("redshift_group"):
    print(group, f"z {rows.z.min():.2f}-{rows.z.max():.2f}, DESI {rows[age].median():.1f}, SDSS {rows.sdss_median_age_gyr.median():.1f},",
          f"offset {rows.offset_gyr.median():.1f} ({rows.offset_gyr.min():.1f} to {rows.offset_gyr.max():.1f}), {rows.offset_gyr.count()} matched")
rng = np.random.default_rng(20261222)
slope = lambda rows: np.polyfit(rows.z, rows.offset_gyr, 1)[0]
draws = [slope(both.iloc[rng.integers(0, len(both), len(both))]) for _ in range(2000)]
print(f"offset slope {slope(both):.1f} Gyr per unit z, 16-84% {np.percentile(draws, 16):.1f} to {np.percentile(draws, 84):.1f}, {len(both)} galaxies")

fig, (top, low) = plt.subplots(2, 1, figsize=(9, 7), sharex=True, height_ratios=[3, 2])
grid = np.arange(0.06, 0.295, 0.005)
line = np.array([near(z)[1:] for z in grid])
top.fill_between(grid, line[:, 1], line[:, 2], color="0.8", lw=0, label="SDSS 501, middle 68% of galaxies")
top.plot(grid, line[:, 0], color="0.3", lw=2, label="SDSS 501, median")
top.errorbar(desi.z, desi[age], yerr=[desi[age] - desi[f"{age}_p16"], desi[f"{age}_p84"] - desi[age]], fmt="o", color="#0072B2", ms=6, capsize=3, lw=1.2, label="DESI")
top.set_ylabel("mass weighted age [Gyr]")
top.set_ylim(0, 15)
top.legend(frameon=False, fontsize=11, ncols=3, loc="lower left", bbox_to_anchor=(0, 1))
low.axhline(0, color="k", lw=0.8)
low.errorbar(both.z, both.offset_gyr, yerr=[both[age] - both[f"{age}_p16"], both[f"{age}_p84"] - both[age]], fmt="o", color="#0072B2", ms=6, capsize=3, lw=1.2)
low.set_ylabel("DESI \u2212 SDSS age [Gyr]")
low.set_xlabel("redshift")
for ax in (top, low):
    ax.tick_params(direction="in", top=True, right=True, labelsize=11)
    ax.yaxis.label.set_size(12), ax.xaxis.label.set_size(12)
fig.tight_layout()
fig.savefig(sys.argv[1], dpi=130)
