"""Look at the added range (3604-7079 A rest) of the 60 DESI spectra before any fit.

    ceridwen/.venv/bin/python results/desi-long-range-2026-12-29/check_range.py

Each spectrum is compared with the best of the stored SDSS full-range models (../sdss-500-2026-11-26, every fifth fit) times a
polynomial of order 35, with a 1 % floor. Fit masks: O2 A band, Ca, Na D. Galaxy emission lines are left out of the comparison.
Writes range_residuals.npz: residual in per cent and in sigma, per galaxy, on the observed pixels.
"""
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from astropy.io import fits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOW, HIGH, ORDER = 3604.0, 7079.3, 35
CUT = [(3915.08, 3954.46), (3946.75, 3993.18), (4206.77, 4249.07), (5878.50, 5911.01)]
LINES = [3728.6, 3869.9, 4102.9, 4341.7, 4862.7, 4960.3, 5008.2, 5201.7, 6302.0, 6549.9, 6564.6, 6585.3, 6718.3, 6732.7]
GRID = np.exp(np.arange(np.log(3550), np.log(7150), 1e-4))

library = []
for path in sorted((ROOT / "results/sdss-500-2026-11-26/run/fits").glob("*/*/ceridwen_derived_outputs.h5"))[::5]:
    with h5py.File(path) as f:
        rest = f["spectrum/wavelength"][:] / (1 + f.attrs["redshift"])
        if rest.min() < 3604 and rest.max() > 7079:
            library.append(np.interp(GRID, rest, f["spectrum/posterior_q50"][:] / f["spectrum/wavelength"][:] ** 2))
print("templates", len(library))

targets, out = pd.read_csv(HERE / "targets.csv"), {}
for g in targets.itertuples():
    d = fits.getdata(ROOT / f"data/processed/desi_dr1/{g.targetid}.fits", "SPECTRUM")
    wave, flux, error = (np.asarray(d[c], float) for c in ("WAVE", "FLUX", "ERROR"))
    rest = wave / (1 + g.z)
    used = np.asarray(d["VALID"], bool) & (error > 0) & (rest >= LOW) & (rest <= HIGH) & ~((wave > 7592.09) & (wave < 7662.11))
    for low, high in CUT:
        used &= ~((rest > low) & (rest < high))
    free = used.copy()
    for line in LINES:
        free &= np.abs(rest / line - 1) > 600 / 299792.458
    x = 2 * (rest - LOW) / (HIGH - LOW) - 1
    inside = (rest >= LOW) & (rest <= HIGH)
    basis = np.zeros((len(wave), ORDER + 1))
    basis[inside] = np.polynomial.chebyshev.chebvander(x[inside], ORDER)
    clip = free.copy()
    for step in range(2):
        best = (np.inf,)
        for number, t in enumerate(library):
            model = np.interp(rest, GRID, t)
            total = np.hypot(error, .01 * np.abs(flux))
            a, y = (basis * model[:, None])[clip] / total[clip, None], flux[clip] / total[clip]
            c = np.linalg.lstsq(a, y, rcond=None)[0]
            chi2 = np.mean((y - a @ c) ** 2)
            if chi2 < best[0]:
                best = (chi2, number, model * (basis @ c))
        fitted = best[2]
        total = np.hypot(error, .01 * np.abs(fitted))
        clip = free & (np.abs(flux - fitted) < 5 * total)
    out[f"{g.targetid}_percent"] = np.where(used, 100 * (flux / np.where(fitted == 0, np.nan, fitted) - 1), np.nan)
    out[f"{g.targetid}_sigma"] = np.where(used, (flux - fitted) / total, np.nan)
    out[f"{g.targetid}_error"] = np.where(used, 100 * error / np.where(fitted == 0, np.nan, fitted), np.nan)
    print(g.group, g.targetid, round(g.z, 4), "chi2 %.2f" % best[0], "pixels", int(used.sum()), "over 5 sigma", int((np.abs(out[f"{g.targetid}_sigma"][free]) > 5).sum()), flush=True)
np.savez_compressed(HERE / "range_residuals.npz", wave=wave, **out)
