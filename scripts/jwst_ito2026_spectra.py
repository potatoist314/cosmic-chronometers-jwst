#!/usr/bin/env python3
"""Write JWST NIRSpec medium-grating spectra and DJA photometry of the Ito et al. (2026,
arXiv:2506.22642) quiescent sample in the processed-spectrum format of data/processed/sdss_dr17/.

Input: data/raw/jwst_ito2026/ from scripts/download_jwst_ito2026.py.
Output: data/processed/jwst_ito2026/<Archive|DeepDive>-<id>.fits (SPECTRUM and PHOTOMETRY tables,
fit metadata in the primary header) for the selected targets, and
data/processed/jwst_ito2026/summary.csv for all 136 galaxies.

Spectrum (extension 1 of each galaxy file)
- msaexp reductions of the medium gratings on one grid (Ito et al. 2026, Sect. 2.3):
  wavelength in um, flambda and flambda_err in erg/s/cm^2/A, valid_mask.
- Wavelengths are vacuum: msaexp fits the redshifts with the vacuum line list of
  grizli.utils.get_line_wavelengths (https://dawn-cph.github.io/dja/blog/2025/05/01/nirspec-merged-table-v4/).
- VALID: valid_mask = 1 and flambda_err > 0.
- LSF: column R is lambda / FWHM (msaexp spectrum.py: spec_R_fwhm = spec["R"]), so
  sigma = lambda / (2.355 R). It is the pre-launch curve for a uniformly illuminated shutter
  (msaexp.utils.get_default_resolution_curve).
- Aperture: the spectra are anchored to the total photometry with a polynomial of order 0-2
  (Ito et al. 2026, Sect. 2.4), so no scale is applied (APERSCL = 1).
- Galactic extinction: A = 3.1 E(B-V) k(lambda), k from ceridwen's CCM89 law with the
  O'Donnell (1994) update, as in scripts/sdss_spectra.py; E(B-V) is the SFD98 value of
  irsa_sfd_ebv.csv. The law is zero beyond 3.33 um.

Kinematics: z of the Ito et al. catalogue (<sample>_QG.fits). No stellar velocity dispersion
is published for this sample (Ito et al. 2026, Sect. 5.2: a DeepDive objective). SIGMA = 250 km/s,
the dispersion Ito et al. (Sect. 5.1) adopt for the NIRSpec medium-grating spectra; SIGMAERR =
80 km/s, so the production sigma_smooth prior (sigma_clip = 3) spans 10-490 km/s.

Photometry (extension 2): DJA SEP total fluxes in uJy (Ito et al. 2026, Sect. 2.2; Valentino
et al. 2023, ApJ 947, 20), maggies = uJy / 3631e6.
- JWST/NIRCam and HST bands only. The ground-based and IRAC bands of the DeepDive file come
  from other catalogues (Ito et al. 2026, Sect. 2.4) and are left out.
- Rows with flux -99 or error <= 0 are left out.
- Not corrected for Galactic extinction (Valentino et al. 2023, Sect. 2.3: the correction is
  applied to the eazy-py templates); dereddened here at the filter effective wavelength.
- The production model has no IGM attenuation (notebook: add_igm=False). Bands whose
  half-maximum blue edge lies below the observed Ly-alpha are left out; Ly-alpha vacuum
  1215.67 A (NIST ASD).

Selection: all three Ito et al. quiescence flags (Dn4000QG, UVJQG_ez, sSFRQG_bg) set, no X-ray
detection, valid pixels on >= 90% of the rest range of the SDSS pilot configuration
(results/sdss-pilot-2026-11-20/experiment.json), then the highest median S/N per pixel there.
--targets <target> ... writes the listed targets instead.

--stellar-redshifts reads the processed files and prints a mapping for the
fit notebook's stellar_redshifts setting. It does not rewrite any FITS file.
Run with uv run --project ceridwen --no-sync --with ppxf==9.6.2 python
scripts/jwst_ito2026_spectra.py --stellar-redshifts. See Cappellari (2023)
and Ito et al. (arXiv:2612.02587, Sect. 3.1) for the kinematic fit.
--gas-kinematics fits a separate Gaussian to emission and prints a
gas_kinematics map for the strong-line comparison. Both options are read-only.

Checks in summary.csv: valid fraction and median S/N in the rest range; synthetic flux of the
dereddened spectrum over the photometry for each band inside the valid spectrum (median);
median LSF sigma in km/s; number of photometric bands kept.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.constants import c as C_LIGHT
from astropy.io import fits
from astropy.table import Table

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "external/sedpy_jax"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
from ceridwen.dust.attenuation_laws import cardelli  # noqa: E402
from manga_aperture_spectra import synthetic_maggies  # noqa: E402
from sedpy_jax.observate import load_filters  # noqa: E402

RAW = PROJECT_ROOT / "data/raw/jwst_ito2026"
PROCESSED = PROJECT_ROOT / "data/processed/jwst_ito2026"
C_KMS = C_LIGHT.to_value(u.km / u.s)
FILE_PREFIX = {"Archive": "DJAgrating", "DeepDive": "DeepDive"}
LYMAN_ALPHA = 1215.67
SIGMA, SIGMA_ERR = 250.0, 80.0
REST_RANGE = (4074.5, 4666.1)
N_TARGETS = 10
HST = {"f435w": "acs_wfc_f435w", "f606w": "acs_wfc_f606w", "f775w": "acs_wfc_f775w", "f814w": "acs_wfc_f814w",
       **{band: f"wfc3_ir_{band}" for band in ("f105w", "f110w", "f125w", "f140w", "f160w")}}
NIRCAM = {band: f"jwst_{band}" for band in ("f090w", "f115w", "f150w", "f200w", "f277w", "f356w", "f410m", "f444w")}
FILTERS = {**HST, **NIRCAM}


def deredden(wave, ebv):
    return 10.0 ** (0.4 * 3.1 * ebv * np.asarray(cardelli(wave, tau_card=1.0, R_v_card=3.1)))


def process(sample: str, galaxy, ebv: float) -> tuple[dict, fits.HDUList]:
    target = f"{sample}-{galaxy['id']}"
    path = RAW / f"{sample}_SEPphot" / "data" / f"{FILE_PREFIX[sample]}-{galaxy['id']}.fits"
    data, phot = fits.getdata(path, 1), fits.getdata(path, 2)
    z = float(galaxy["z"])
    wave = data["wavelength"].astype(float) * 1e4
    error = data["flambda_err"].astype(float) / 1e-17
    valid = (data["valid_mask"] == 1) & (error > 0)
    extinction = deredden(wave, ebv)
    flux, error = data["flambda"].astype(float) / 1e-17 * extinction, error * extinction
    lsf_sigma = wave / (2.355 * data["R"].astype(float))

    keep = np.array([str(name).strip() in FILTERS for name in phot["filter"]]) & (phot["fnu"] != -99) & (phot["fnu_err"] > 0)
    bands = [str(name).strip() for name in phot["filter"][keep]]
    filters = load_filters([FILTERS[band] for band in bands])
    lyman = np.array([float(f.blue_edge) > (1.0 + z) * LYMAN_ALPHA for f in filters])
    bands, filters = [b for b, k in zip(bands, lyman) if k], [f for f, k in zip(filters, lyman) if k]
    wave_eff = np.array([float(f.wave_effective) for f in filters])
    scale = 1e-6 / 3631.0 * deredden(wave_eff, ebv)
    maggies = phot["fnu"][keep][lyman].astype(float) * scale
    maggie_errors = phot["fnu_err"][keep][lyman].astype(float) * scale

    inside = [k for k, f in enumerate(filters)
              if wave[valid].min() < float(f.blue_edge) and float(f.red_edge) < wave[valid].max()]
    synthetic = synthetic_maggies(wave, flux * 1e-17, valid, [filters[k] for k in inside]) if inside else []
    rest = (wave / (1.0 + z) >= REST_RANGE[0]) & (wave / (1.0 + z) <= REST_RANGE[1])
    record = {
        "target": target, "sample": sample, "itoid": int(galaxy["id"]), "z": z,
        "ra": float(galaxy["ra"]), "dec": float(galaxy["dec"]), "ebvgal": ebv,
        "quiescent_all": bool(galaxy["Dn4000QG"] == 1 and galaxy["UVJQG_ez"] == 1 and galaxy["sSFRQG_bg"] == 1),
        "xray_detection": int(galaxy["Xray_detection"]), "sn50_opt": float(galaxy["sn50_opt"]),
        "rest_valid_fraction": float(valid[rest].mean()) if rest.any() else 0.0,
        "rest_median_sn": float(np.median(flux[rest & valid] / error[rest & valid])) if (rest & valid).any() else 0.0,
        "n_bands": len(bands), "bands": " ".join(bands),
        "synthetic_over_phot_median": float(np.median(np.asarray(synthetic) / maggies[inside])) if inside else np.nan,
        "synthetic_bands": " ".join(bands[k] for k in inside),
        "median_lsf_sigma_kms": float(np.median(C_KMS * lsf_sigma / wave)),
    }

    spectrum = Table({"WAVE": wave, "FLUX": flux, "ERROR": error, "VALID": valid, "LSF_SIGMA": lsf_sigma})
    spectrum.meta.update({"EXTNAME": "SPECTRUM", "BUNIT": "1E-17 erg/s/cm^2/Angstrom",
                          "WAVEUNIT": "Angstrom vacuum", "LSFUNIT": "Angstrom sigma, lambda / (2.355 R)"})
    photometry = Table({"BAND": bands, "FILTER": [FILTERS[b] for b in bands],
                        "FLUX_MAGGIES": maggies, "ERROR_MAGGIES": maggie_errors})
    photometry.meta["EXTNAME"] = "PHOTOMETRY"
    primary = fits.PrimaryHDU()
    for keyword, value in (("TARGET", target), ("ITOID", record["itoid"]), ("Z", z), ("SIGMA", SIGMA),
                           ("SIGMAERR", SIGMA_ERR), ("EBVGAL", ebv), ("APERSCL", 1.0)):
        primary.header[keyword] = value
    return record, fits.HDUList([primary, fits.table_to_hdu(spectrum), fits.table_to_hdu(photometry)])


def stellar_templates():
    """Optical alpha-MC templates for kinematics, independent of the SFH fit."""
    import h5py
    from ceridwen.ssps import fetch_grid

    with h5py.File(fetch_grid("amist_c3k_hr_krou_afe")) as grid:
        wave = grid["ssp_wave"][:]
        first, last = wave.searchsorted([3500., 7500.])
        wave = wave[first:last]
        ages = grid["ssp_lg_age_gyr"][:]
        indices = [np.abs(ages - np.log10(t)).argmin() for t in (0.15, 0.3, 0.6, 1., 1.5, 2., 3., 5.)]
        # [alpha/Fe] = 0, 0.4 and [Fe/H] = -0.75, -0.25, 0, 0.25. Convert F_nu to relative F_lambda.
        templates = np.column_stack([
            grid["ssp_flux"][alpha, fe, age, first:last]
            for alpha in (1, 3) for fe in (7, 9, 10, 11) for age in indices
        ]) / wave[:, None]**2
        return wave, templates / np.median(templates, axis=0), grid["ssp_resolution"][first:last]


def measure_kinematics(spectrum, z, templates, *, resolving_power_scale=1.3, span=(3700., 7200.),
                       degree=10, fit_gas=False):
    """Return c ln[(1 + z_star)/(1 + z)] in km/s and optional gas measurements."""
    from ppxf import ppxf_util
    from ppxf.ppxf import ppxf

    wave = spectrum["WAVE"] / (1 + z)
    use = (wave >= span[0]) & (wave <= span[1])
    wave, data = wave[use], spectrum[use]
    valid = data["VALID"].astype(bool) & (data["ERROR"] > 0)
    scale = np.median(data["FLUX"][valid])
    # The rebinned errors are relative weights. Adjacent rebinned pixels are correlated.
    vectors = np.column_stack([np.where(valid, data[name] / scale, 0.) for name in ("FLUX", "ERROR")]
                              + [valid.astype(float)])
    obs, log_wave, dv = ppxf_util.log_rebin(wave, vectors, velscale=90.)
    ok = (obs[:, 2] > 0.9999) & (obs[:, 1] > 0)
    noise = np.where(ok, obs[:, 1], 1.)

    twave, flux, library = templates
    inst = C_KMS * data["LSF_SIGMA"] / data["WAVE"] / resolving_power_scale
    sigma = np.interp(twave, wave[valid], inst[valid])
    extra = np.sqrt(np.maximum(sigma**2 - library**2, 0.)) * twave / C_KMS
    smoothed = ppxf_util.varsmooth(twave, flux, extra)
    models, log_template, _ = ppxf_util.log_rebin(twave, smoothed, velscale=dv)

    def fit(start, mask_velocity):
        rest = np.exp(log_wave - mask_velocity / C_KMS)
        # pPXF's gas list is in air. Both flux grids use vacuum wavelengths.
        no_gas = ppxf_util.determine_mask(np.log(ppxf_util.vac_to_air(rest)), [3500., 7500.], width=800.)
        pixels = np.flatnonzero(ok & no_gas & ((rest < 5870.) | (rest > 5920.)))
        return ppxf(models, obs[:, 0], noise, dv, [start, SIGMA], goodpixels=pixels,
                    lam=np.exp(log_wave), lam_temp=np.exp(log_template), degree=degree,
                    moments=2, bounds=[[-1800., 1800.], [10., 600.]], quiet=True)

    # Compare all starts on exactly the same pixels, then recenter the gas mask once.
    first = min((fit(v, 0.) for v in (0., -800., 800.)), key=lambda p: p.chi2)
    stars = fit(first.sol[0], first.sol[0]).sol
    if not fit_gas:
        return float(stars[0]), None

    # Fit the gas and stellar velocities independently (Conroy et al. 2018,
    # table 1). Use the stellar-only velocity for the masks and the age fit.
    rest = np.exp(log_wave - stars[0] / C_KMS)
    keep = ok & ((rest < 5870.) | (rest > 5920.))
    keep &= ((rest < 3900.) | (rest > 4000.)) & ((rest < 4200.) | (rest > 4250.))

    def fwhm(lam):
        return 2.355 * lam * np.interp(lam, wave[valid], inst[valid]) / C_KMS

    with contextlib.redirect_stdout(io.StringIO()):
        gas, names, lines = ppxf_util.emission_lines(log_template, np.asarray(span), fwhm,
                                                     pixel=False, vacuum=True)
    # The nominal window can extend beyond a grating or across a detector gap.
    # A template with no covered centre can otherwise have a spurious amplitude.
    centre = lines * np.exp(stars[0] / C_KMS)
    covered = np.array([np.sum(np.abs(log_wave[keep] - np.log(line)) * C_KMS < 500.) >= 3
                        for line in centre])
    names = names[covered]
    basis = np.column_stack([models, gas[:, covered]])
    component = np.r_[np.zeros(models.shape[1], int), np.ones(len(names), int)]

    def joint(start):
        return ppxf(basis, obs[:, 0], noise, dv, [stars, [start, 210.]], goodpixels=np.flatnonzero(keep),
                    lam=np.exp(log_wave), lam_temp=np.exp(log_template), degree=degree,
                    moments=[2, 2], component=component, gas_component=component > 0, gas_names=names,
                    bounds=[[[-2000., 2000.], [10., 600.]], [[-2000., 2000.], [10., 900.]]], quiet=True)

    result = min((joint(v) for v in (0., -800., 800.)), key=lambda p: p.chi2)
    velocity, width = result.sol[1]
    # A line-strength diagnostic on native pixels, conditional on the fitted
    # continuum and other lines. It is not a detection probability.
    strength = {}
    for name, profile in zip(names, result.gas_bestfit_templates.T):
        model = np.interp(wave[valid], np.exp(log_wave), profile, left=0., right=0.)
        strength[name] = float(np.linalg.norm(scale * model / data["ERROR"][valid]))
    return float(stars[0]), (float(velocity), float(width), strength)


def kinematic_settings(targets=None, *, fit_gas=False):
    if targets is None:
        with (PROCESSED / "summary.csv").open() as stream:
            targets = [row["target"] for row in csv.DictReader(stream) if row["selected"] == "True"]
    templates = stellar_templates()
    settings = {}
    for target in targets:
        with fits.open(PROCESSED / f"{target}.fits") as hdus:
            z = hdus[0].header["Z"]
            velocity, gas = measure_kinematics(hdus["SPECTRUM"].data, z, templates, fit_gas=fit_gas)
            if not fit_gas:
                settings[target] = (1 + z) * np.exp(velocity / C_KMS) - 1
                continue
            v, width, strength = gas
            oxygen = strength.get("[OIII]5007_d", 0.)
            nitrogen = strength.get("[NII]6583_d", 0.)
            if max(oxygen, nitrogen) > 10 and sum(s > 6 for s in (oxygen, nitrogen, strength.get("Halpha", 0.))) >= 2:
                settings[target] = {"z": (1 + z) * np.exp(v / C_KMS) - 1, "sigma_kms": width}
    return settings


def main(targets: list[str] | None = None) -> None:
    with (RAW / "irsa_sfd_ebv.csv").open() as stream:
        ebv = {f"{row['sample']}-{row['id']}": float(row["ebv_sfd"]) for row in csv.DictReader(stream)}
    records, files = [], {}
    for sample in FILE_PREFIX:
        for galaxy in Table.read(RAW / f"{sample}_SEPphot" / f"{sample}_QG.fits"):
            record, hdus = process(sample, galaxy, ebv[f"{sample}-{galaxy['id']}"])
            records.append(record)
            files[record["target"]] = hdus
    eligible = [r for r in records
                if r["quiescent_all"] and r["xray_detection"] != 1 and r["rest_valid_fraction"] >= 0.9]
    selected = set(targets) if targets else {
        r["target"] for r in sorted(eligible, key=lambda r: -r["rest_median_sn"])[:N_TARGETS]}
    PROCESSED.mkdir(parents=True, exist_ok=True)
    for record in records:
        record["selected"] = record["target"] in selected
        if record["selected"]:
            files[record["target"]].writeto(PROCESSED / f"{record['target']}.fits", overwrite=True)
            print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in record.items()}, flush=True)
    with (PROCESSED / "summary.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(f"eligible {len(eligible)} of {len(records)}; selected {len(selected)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--targets", nargs="+")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--stellar-redshifts", action="store_true")
    modes.add_argument("--gas-kinematics", action="store_true")
    args = parser.parse_args()
    if args.stellar_redshifts or args.gas_kinematics:
        print(json.dumps(kinematic_settings(args.targets, fit_gas=args.gas_kinematics), indent=2))
    else:
        main(args.targets)
