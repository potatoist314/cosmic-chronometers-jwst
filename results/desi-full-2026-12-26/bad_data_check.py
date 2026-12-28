"""Try the rule of scripts/bad_data.py (notebook setting mask_bad_data) on all 559 DESI galaxies. No fit.

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/bad_data_check.py

The rule sees F_nu over the whole spectrum, as in the notebook; only pixels that the fit would use are counted
(3520-5345 A rest, fit masks). The pilot template times a polynomial (check_inputs.py) is the independent
comparison: it says how far each pixel is from a galaxy spectrum. Writes bad_data_galaxies.csv (one row per
galaxy) and bad_data_pixels.csv (each run of pixels that the rule masks, or that is over 5 sigma from the template).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from astropy.io import fits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "scripts")]
from bad_data import bad_bands, bad_pixels  # noqa: E402
from check_inputs import LINES, MASKED, HIGH, LOW, compare, templates  # noqa: E402
from desi_spectra import BANDS, RAW, SF11_R, photometry_table, read_csv, read_spectrum  # noqa: E402

BAND_WAVE = np.array([4669.46, 6155.56, 7471.49, 8917.27, 33460.96, 45952.04])  # wave_eff in the notebook
PHOTOMETRY_FLOOR = 0.05  # notebook photometry_floor
PHOTOMETRY = read_csv(RAW / "photometry/sdss.csv", "targetid")


def load(targetid):
    """Spectrum (F_lambda, 1e-17 erg/s/cm2/A) and photometry (maggies). Seven galaxies have no processed file:
    they have no dispersion. They are read from the raw file, without the aperture scale, which the rule ignores."""
    path = ROOT / f"data/processed/desi_dr1/{targetid}.fits"
    if path.exists():
        d, p = fits.getdata(path, "SPECTRUM"), fits.getdata(path, "PHOTOMETRY")
        wave, flux, error, valid = (np.asarray(d[c], float) for c in ("WAVE", "FLUX", "ERROR", "VALID"))
    else:
        row = PHOTOMETRY[str(targetid)]
        wave, flux, error, valid, _ = read_spectrum(str(targetid), float(row["extinction_r"]) / SF11_R)
        p = photometry_table(row, "model")
        p = p[np.isin(p["BAND"], BANDS)]
    return wave, flux, error, valid.astype(bool) & (error > 0), np.asarray(p["FLUX_MAGGIES"], float), np.asarray(p["ERROR_MAGGIES"], float)


def masks(wave, flux, error, good, z):
    """Pixels that the fit uses with the setting off, and the pixels that the rule finds in the whole spectrum."""
    rest = wave / (1 + z)
    good = good & (rest < 9998.0)
    used = good & (rest >= LOW) & (rest <= HIGH) & ~((wave > 7592.09) & (wave < 7662.11))
    for low, high in MASKED:
        used &= ~((rest > low) & (rest < high))
    return used, bad_pixels(flux * wave ** 2, error * wave ** 2, good)


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(edges[::2], edges[1::2]))


def main():
    rows = pd.read_csv(HERE / "candidates.csv").sort_values("z")
    outliers = pd.read_csv(HERE / "inputs.csv").set_index("targetid").over_8_sigma
    library, galaxies, found = templates(), [], []
    for row in rows.itertuples():
        wave, flux, error, good, maggies, maggie_error = load(row.targetid)
        used, bad = masks(wave, flux, error, good, row.z)
        lost = used & bad
        uncertainty = np.hypot(maggie_error, PHOTOMETRY_FLOOR * np.abs(maggies))
        bands = [b for b, x in zip(BANDS, bad_bands(BAND_WAVE, maggies, uncertainty)) if x]
        rest = wave / (1 + row.z)
        k = (rest >= LOW) & (rest <= HIGH)
        (chi2, *_, fitted), total = compare(rest[k], flux[k], error[k], used[k], library)
        model, sigma = np.full(len(wave), np.nan), np.full(len(wave), np.nan)
        model[k], sigma[k] = fitted, total
        pull = (flux - model) / sigma
        far = used & (np.abs(np.nan_to_num(pull)) > 5)
        group = ("no dispersion" if row.targetid not in outliers.index else
                 "over 8 sigma" if outliers[row.targetid] else "pilot" if row.pilot else "parts")
        galaxies.append(dict(targetid=row.targetid, group=group, z=row.z, sn=row.snr_wide, sn_window=np.median((flux / error)[used]),
                             fit_pixels=used.sum(), masked_pixels=lost.sum(), masked_runs=len(runs(lost)), over_5_sigma=far.sum(),
                             over_5_sigma_left=(far & ~bad).sum(), over_8_sigma=(used & (np.abs(np.nan_to_num(pull)) > 8)).sum(),
                             over_8_sigma_left=(used & ~bad & (np.abs(np.nan_to_num(pull)) > 8)).sum(),
                             masked_whole_spectrum=(bad & good).sum(), masked_bands=" ".join(bands)))
        for start, stop in runs(lost | far):
            worst = start + np.argmax(np.abs(pull[start:stop]))
            line = [name for name, (low, high) in LINES.items() if low < rest[worst] < high]
            found.append(dict(targetid=row.targetid, group=group, z=row.z, observed=wave[worst], rest=rest[worst], pixels=stop - start,
                              masked=lost[start:stop].sum(), sigma=pull[worst], raw_sigma=(flux - model)[worst] / error[worst],
                              fraction=(flux / model - 1)[worst], line=" ".join(line)))
    pd.DataFrame(galaxies).round(3).to_csv(HERE / "bad_data_galaxies.csv", index=False)
    pd.DataFrame(found).round(3).to_csv(HERE / "bad_data_pixels.csv", index=False)


if __name__ == "__main__":
    main()
