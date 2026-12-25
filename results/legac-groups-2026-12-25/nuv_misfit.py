"""Photometric misfit against rest wavelength for the LEGA-C galaxies inside and outside the COSMOS2025 patch.

Run from the project root: MPLBACKEND=Agg ceridwen/.venv/bin/python results/legac-groups-2026-12-25/nuv_misfit.py
"""
import base64
import io
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.transforms import ScaledTranslation

HERE = Path(__file__).parent
STYLE = Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle"
NEAR_UV_EDGE = 0.32  # micrometres, rest frame
INK, UV_WASH, UV_INK = "#202124", "#F1EDF8", "#6B4A94"
GROUPS = {
    "inside": dict(color="#2271B5", mfc="#2271B5", side=-1, name="Inside the COSMOS2025 patch"),
    "outside": dict(color="#CA572A", mfc="white", side=1, name="Outside it"),
}
# Bands at almost the same wavelength, moved sideways by a multiple of the pair spacing so none overlap.
NUDGE = {
    "subaru_suprimecam_ia427": -1.0, "subaru_suprimecam_ia484": 1.2, "subaru_suprimecam_V": -1.2,
    "hsc_r": -1.8, "subaru_suprimecam_ia624": 2.2,
    "subaru_suprimecam_ia679": -1.0, "subaru_suprimecam_ip": -2.6,
    "subaru_suprimecam_ia767": 2.4, "subaru_suprimecam_ia827": 3.6,
    "hsc_y": -0.8, "vista_vircam_Y": 0.8,
}
NAMED = {"galex_NUV": "GALEX", "cfht_megacam_u_9302": "u", "cfht_megacam_us_9301": "u*",
         "subaru_suprimecam_B": "B"}


def draw(data, size, spacing, marker, font, title):
    """Return one layout as SVG text. `spacing` is half the gap inside a pair, in points."""
    fig, ax = plt.subplots(figsize=size)
    ax.set_xscale("log")
    ax.set_xlim(0.118, 3.0)
    ax.set_ylim(-2, 2)
    ax.axvspan(0.118, NEAR_UV_EDGE, color=UV_WASH, lw=0, zorder=0)
    ax.axhline(0, color=INK, lw=0.9, zorder=1)

    def moved(band, side):
        shift = (side + NUDGE.get(band, 0)) * spacing / 72
        return ax.transData + ScaledTranslation(shift, 0, fig.dpi_scale_trans)

    # A grey link ties the two groups' values of one band together.
    for band, rows in data.groupby("band"):
        rows = rows.set_index("group")
        ends = [(rows.rest_um[g], rows.median_sigma[g]) for g in GROUPS]
        ax.annotate("", ends[0], ends[1], xycoords=moved(band, -1), textcoords=moved(band, 1), zorder=2,
                    arrowprops=dict(arrowstyle="-", color="#8A8F94", lw=1, shrinkA=0, shrinkB=0))

    for group, look in GROUPS.items():
        for row in data[data.group == group].itertuples():
            ax.errorbar(row.rest_um, row.median_sigma, yerr=row.error, fmt="o", ms=marker,
                        color=look["color"], mfc=look["mfc"], mew=1.2, elinewidth=1.1, capsize=0, zorder=3,
                        transform=moved(row.band, look["side"]))

    for band, name in NAMED.items():
        rows = data[data.band == band]
        above = rows.median_sigma.mean() > 0
        edge = (rows.median_sigma + rows.error).max() if above else (rows.median_sigma - rows.error).min()
        at_left = band == "galex_NUV"
        ax.annotate(name, (rows.rest_um.iloc[0], edge), textcoords="offset points",
                    xytext=(-2 * spacing if at_left else 0, 6 if above else -6),
                    ha="left" if at_left else "center", va="bottom" if above else "top",
                    fontsize=font, color=INK)

    ax.text(0.015, 0.975, "Near-UV", transform=ax.transAxes, va="top", fontsize=font, color=UV_INK)
    handles = [ax.errorbar([], [], yerr=[], fmt="o", ms=marker, color=g["color"], mfc=g["mfc"], mew=1.2,
                           elinewidth=1.1, label=g["name"]) for g in GROUPS.values()]
    ax.legend(handles=handles, loc="upper right", fontsize=font, labelcolor="linecolor",
              handletextpad=0.3, borderaxespad=0.2)

    ax.set_xticks([0.15, 0.2, 0.3, 0.5, 1, 2], ["0.15", "0.2", "0.3", "0.5", "1", "2"])
    ax.minorticks_off()
    ax.set_yticks([-2, -1, 0, 1, 2], ["−2", "−1", "0", "+1", "+2"])
    ax.tick_params(labelsize=font)
    ax.set_xlabel("Rest wavelength (µm)", fontsize=font)
    ax.set_ylabel("Median (measured − model) / flux error", fontsize=font)
    ax.set_title(title, loc="left", fontsize=font * 1.4, fontweight="normal", pad=12)
    out = io.StringIO()
    fig.savefig(out, format="svg")
    plt.close(fig)
    return base64.b64encode(out.getvalue().encode()).decode()


data = pd.read_csv(HERE / "band_residuals.csv")
with plt.style.context(STYLE, after_reset=True):
    plt.rcParams.update({"font.family": "Helvetica Neue", "svg.hashsalt": "nuv-misfit"})
    wide = draw(data, (10, 5.8), 3.6, 5.5, 12, "Both groups miss the near-UV in the same way")
    phone = draw(data, (3.9, 5.6), 1.7, 3.2, 9.5, "Both groups miss the near-UV\nin the same way")

ALT = ("Median flux residual in each band against rest wavelength. The galaxies inside and outside the COSMOS2025 "
       "patch show the same pattern: u* low by about 0.8 sigma and B high by about 1 sigma in both.")
(HERE / "nuv-misfit.html").write_text(f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Near-UV misfit</title>
<style>
  :root {{ color-scheme: light; background: #fff; }}
  body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; }}
  img {{ display: block; width: min(100vw, 1100px); max-height: 100vh; object-fit: contain; }}
</style>
<picture>
  <source media="(max-width: 640px)" srcset="data:image/svg+xml;base64,{phone}">
  <img src="data:image/svg+xml;base64,{wide}" alt="{ALT}">
</picture>
</html>
""")
