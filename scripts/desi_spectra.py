#!/usr/bin/env python3
"""Write single DESI DR1 spectra with SDSS model-flux griz and WISE W1, W2 photometry in the
processed-spectrum format of data/processed/sdss_dr17_model/.

Input: data/raw/desi_dr1/ from scripts/download_desi_dr1.py (spectra, resolution) and its
photometry/sdss.csv; --targets, a CSV with targetid, survey, program, healpix, z and sigma.
Output: <TARGETID>.fits (SPECTRUM and PHOTOMETRY tables, fit metadata in the primary header)
and summary.csv, in data/processed/desi_dr1/.

Spectrum (healpix coadd of one object, B, R and Z cameras combined, from SPARCL)
- Wavelength: vacuum, barycentric, 0.8 A pixels (https://data.desi.lbl.gov/doc/releases/dr1/).
  FLUX in 1E-17 erg/s/cm^2/A, error IVAR^-1/2 (https://desidatamodel.readthedocs.io, coadd files).
- VALID: IVAR > 0 and MASK = 0 (desidatamodel, bitmasks: any non-zero bit is a bad pixel).
- LSF: SPARCL wave_sigma, the 1-sigma line width in A. It equals the second moment of the rows of
  the DESI resolution matrix to 0.001 A (39633112652579594, 15 wavelengths, all three cameras).
  Pixels with wave_sigma = 0 (2 at 9822 A in 39627881067842925) take the interpolated value: the
  fit needs a positive width at every pixel.
- Galactic extinction: the DESI flux calibration applies it to the standard-star models (Guy et al.
  2023, arXiv:2209.14482, Sect. IV.8), so the spectra keep it. Corrected here as in
  scripts/sdss_spectra.py: A = 3.1 E(B-V) k(lambda), E(B-V) = SDSS EXTINCTION_R / 2.285.
- Aperture: flux and error are multiplied by one scalar, the SDSS model r flux over the synthetic
  r flux of the dereddened spectrum. The fibre holds part of the galaxy light.
- The DR1 variances are too small above a S/N of about 20-30 per pixel
  (https://data.desi.lbl.gov/doc/releases/dr1/known-issues/). They are not changed here; the fit has
  a free fractional noise term.

Velocity dispersion: STARLIGHT, vd_sl of desi_dr1.stellar_mass_emline, which has no error. Its error is
set to SIGMA_ERR_FRACTION, the rms fractional difference from the SDSS DR17 velDisp of the 15 of the 30
galaxies of 2026-12-22 with an SDSS error below 10 % (median ratio 1.006). FastSpecFit v4.0 VDISP is
1.15 times vd_sl (median of the 30) and 1.13 times the SDSS value, with errors of 2-4 %; it is kept in
summary.csv for comparison.

Photometry: griz and W1, W2 as in scripts/sdss_spectra.py (model); u is left out.

Checks in summary.csv: aperture_scale, synthetic g and i of the scaled spectrum over the model flux,
S/N per pixel, median LSF sigma in km/s, resolution at 4000 and 9000 A.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.table import Table
from sdss_spectra import C_KMS, SF11_R, cardelli, load_filters, photometry_table, read_csv, synthetic_maggies

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW = PROJECT_ROOT / "data/raw/desi_dr1"
PROCESSED = PROJECT_ROOT / "data/processed/desi_dr1"
SIGMA_ERR_FRACTION = 0.11
BANDS = ["g", "r", "i", "z", "W1", "W2"]


def read_spectrum(targetid: str, ebv: float):
    """Deredden the coadded DESI spectrum and its error before aperture scaling."""
    data = np.load(RAW / f"spectra/{targetid}.npz")
    width = np.load(RAW / f"resolution/{targetid}.npz")
    wave = data["wavelength"].astype(float)
    np.testing.assert_allclose(width["wavelength"], wave)
    ivar = data["ivar"].astype(float)
    valid = (ivar > 0) & (data["mask"] == 0)
    error = np.zeros_like(ivar)
    error[ivar > 0] = ivar[ivar > 0] ** -0.5
    extinction = 10.0 ** (0.4 * 3.1 * ebv * np.asarray(cardelli(wave, tau_card=1.0, R_v_card=3.1)))
    sigma = width["wave_sigma"].astype(float)
    lsf_sigma = np.interp(wave, wave[sigma > 0], sigma[sigma > 0])
    return wave, data["flux"].astype(float) * extinction, error * extinction, valid, lsf_sigma


def process(target: dict, photometry: dict, fastspecfit: dict) -> dict:
    name = target["targetid"]
    ebv = float(photometry["extinction_r"]) / SF11_R
    wave, flux, error, valid, lsf_sigma = read_spectrum(name, ebv)
    phot = photometry_table(photometry, "model")
    phot = phot[np.isin(phot["BAND"], BANDS)]
    maggies = dict(zip(phot["BAND"], phot["FLUX_MAGGIES"]))
    synthetic = synthetic_maggies(wave, flux * 1e-17, valid, load_filters(["sdss_g0", "sdss_r0", "sdss_i0"]))
    aperture_scale = float(maggies["r"] / synthetic[1])
    flux, error = flux * aperture_scale, error * aperture_scale
    sigma = float(target["sigma"])
    record = {
        "target": name, "targetid": int(name), "survey": target["survey"], "program": target["program"],
        "healpix": int(target["healpix"]), "photometry": "sdss_model_wise", "z": float(target["z"]),
        "sigma": sigma, "sigma_err": SIGMA_ERR_FRACTION * sigma,
        "sigma_fastspecfit": float(fastspecfit["vdisp"]),
        "sigma_fastspecfit_err": float(np.float64(fastspecfit["vdisp_ivar"]) ** -0.5),  # inf where FastSpecFit has none
        "ebvgal": ebv, "aperture_scale": aperture_scale, "valid_fraction": float(valid.mean()),
        **{f"synthetic_over_model_{b}": float(aperture_scale * synthetic[k] / maggies[b]) for k, b in ((0, "g"), (2, "i"))},
        "median_pixel_sn": float(np.median(flux[valid] / error[valid])),
        "median_lsf_sigma_kms": float(np.median(C_KMS * lsf_sigma / wave)),
        **{f"resolution_{int(lam)}": float(np.interp(lam, wave, wave / (2.355 * lsf_sigma))) for lam in (4000.0, 9000.0)},
    }

    PROCESSED.mkdir(parents=True, exist_ok=True)
    spectrum = Table({"WAVE": wave, "FLUX": flux, "ERROR": error, "VALID": valid, "LSF_SIGMA": lsf_sigma})
    spectrum.meta.update({"EXTNAME": "SPECTRUM", "BUNIT": "1E-17 erg/s/cm^2/Angstrom",
                          "WAVEUNIT": "Angstrom vacuum barycentric", "LSFUNIT": "Angstrom sigma, wave_sigma"})
    primary = fits.PrimaryHDU()
    for keyword, key in (("TARGET", "target"), ("TARGETID", "targetid"), ("Z", "z"), ("SIGMA", "sigma"),
                         ("SIGMAERR", "sigma_err"), ("EBVGAL", "ebvgal"), ("APERSCL", "aperture_scale"),
                         ("PHOTSRC", "photometry"), ("SURVEY", "survey"), ("PROGRAM", "program"),
                         ("HEALPIX", "healpix")):
        primary.header[keyword] = record[key]
    fits.HDUList([primary, fits.table_to_hdu(spectrum), fits.table_to_hdu(phot)]).writeto(
        PROCESSED / f"{name}.fits", overwrite=True)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--targets", type=Path, required=True)
    args = parser.parse_args()
    photometry = read_csv(RAW / "photometry/sdss.csv", "targetid")
    fastspecfit = read_csv(RAW / "fastspecfit-v4.0.csv", "targetid")
    records = [process(row, photometry[name], fastspecfit[name])
               for name, row in read_csv(args.targets, "targetid").items()]
    with (PROCESSED / "summary.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    main()
