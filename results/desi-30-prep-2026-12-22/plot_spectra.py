"""One page per galaxy: the spectrum as the fit reads it, with the masks: python plot_spectra.py WORKTREE.

Writes spectra.pdf and pixel_checks.csv (pixels far from a running median, S/N of the strong lines).
"""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from astropy.io import fits
from matplotlib.backends.backend_pdf import PdfPages
from scipy.ndimage import median_filter

HERE, ROOT = Path(__file__).resolve().parent, Path(sys.argv[1]).resolve()
sys.path[:0] = [str(ROOT / "ceridwen"), str(ROOT / "scripts")]
from spectral_figures import mark_absorption_features, mark_rest_wavelength_axis, spectral_tight_layout  # noqa: E402

# vacuum rest wavelengths of the free lines, from the FSPS line list
LINES = [3722.75, 3727.12, 3730.12, 3799.03, 3836.53, 3869.92, 3889.79, 3890.21, 4069.81, 4077.56, 4102.95, 4341.75,
         4364.29, 4472.81, 4687.02, 4712.65, 4721.39, 4741.52, 4862.76, 4932.68, 4960.37, 5008.31, 5193.35, 5201.79]
CHECKED = {"O2": (3722, 3735), "Hbeta": (4856, 4870), "O3": (5001, 5016)}

targets = list(csv.DictReader((HERE / "targets.csv").open()))
targets.sort(key=lambda r: float(r["z"]))
checks = []
with PdfPages(HERE / "spectra.pdf") as pdf:
    for row in targets:
        name, z = row["targetid"], float(row["z"])
        spec = fits.getdata(ROOT / f"data/processed/desi_dr1/{name}.fits", "SPECTRUM")
        fit = np.load(HERE / f"model-check/{name}.npz")
        wave = spec["WAVE"].astype(float)
        used = np.interp(wave, fit["wave"], fit["mask"].astype(float), left=0, right=0) > 0.5
        to_ujy = wave ** 2 / 2.99792458e18 * 1e-17 * 1e29
        flux, error, rest = spec["FLUX"] * to_ujy, spec["ERROR"] * to_ujy, wave / (1 + z)
        inside = (rest > 3520) & (rest < 5345)
        smooth = median_filter(np.where(used, flux, np.interp(wave, wave[used], flux[used])), 31)
        pull = (flux - smooth) / np.where(error > 0, error, np.inf)
        record = {"targetid": name, "z": z, "bad_pixels": int((inside & ~spec["VALID"].astype(bool)).sum()),
                  "scatter_over_error": 1.4826 * np.median(np.abs(pull[used] - np.median(pull[used]))),
                  "over_6_sigma": int((np.abs(pull[used]) > 6).sum()),
                  "worst_rest_A": round(rest[used][np.argmax(np.abs(pull[used]))], 1), "worst_sigma": pull[used][np.argmax(np.abs(pull[used]))]}
        for line, (low, high) in CHECKED.items():
            k = used & (rest > low) & (rest < high)
            side = used & (((rest > low - 14) & (rest < low - 2)) | ((rest > high + 2) & (rest < high + 14)))
            record[line + "_sn"] = (flux[k] - flux[side].mean()).sum() / np.sqrt((error[k] ** 2).sum()) if k.sum() > 5 else np.nan
        checks.append(record)

        figure, axes = plt.subplots(2, 1, figsize=(12, 7.2))
        for i, (ax, (low, high)) in enumerate(zip(axes, [(3480, 4450), (4415, 5385)])):
            near = (rest > low) & (rest < high) & (error > 0)
            ax.plot(wave, np.where(used, flux, np.nan), color="black", lw=0.7, label="fitted")
            ax.plot(wave, np.where(~used & near, flux, np.nan), color="0.6", lw=0.7, label="not fitted")
            edges = np.flatnonzero(np.diff(np.r_[0, ~used, 0]))
            for a, b in zip(edges[::2], edges[1::2]):
                if b - a > 1:
                    ax.axvspan(wave[a], wave[b - 1], color="0.88", lw=0, zorder=0)
            bottom, top = np.percentile(flux[near], [0.3, 99.7])
            room = top - bottom
            ax.set(xlim=(low * (1 + z), high * (1 + z)), ylim=(bottom - 0.22 * room, top + 0.14 * room),
                   ylabel=r"$F_\nu$ [$\mu$Jy]")
            shown = [v * (1 + z) for v in LINES if low < v < high]
            ax.vlines(shown, 0.02, 0.07, color="tab:red", lw=1.1, transform=ax.get_xaxis_transform(), label="free emission line")
            mark_absorption_features(ax, z, show_labels=i == 1,
                                     xlabel=r"observed vacuum wavelength [$\mathrm{\AA}$]" if i else None)
            mark_rest_wavelength_axis(ax, z, label=r"rest-frame vacuum wavelength [$\mathrm{\AA}$]" if i == 0 else "",
                                      title=f"DESI {name}, z = {z:.3f}, S/N = {float(row['snr_wide']):.0f} per rest-frame Å" if i == 0 else None)
        axes[1].legend(loc="lower right", bbox_to_anchor=(1, 0.08), ncols=3, fontsize=8, frameon=False)
        spectral_tight_layout(figure)
        pdf.savefig(figure)
        plt.close(figure)
with (HERE / "pixel_checks.csv").open("w", newline="") as out:
    writer = csv.DictWriter(out, fieldnames=list(checks[0]))
    writer.writeheader()
    writer.writerows([{k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()} for r in checks])
