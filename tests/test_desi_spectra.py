"""Units, wavelength frame, resolution and mask of the DESI DR1 loader."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import desi_spectra as desi  # noqa: E402


def write_raw(directory, name="1"):
    """A flat 3600-9824 A spectrum, one bad pixel of each kind and two zero line widths."""
    wave = 3600.0 + 0.8 * np.arange(7781)
    ivar, mask, sigma = np.full(wave.size, 4.0), np.zeros(wave.size, int), np.linspace(0.77, 0.75, wave.size)
    ivar[100], mask[200], sigma[7777:7779] = 0.0, 8, 0.0
    for part in ("spectra", "resolution"):
        (directory / part).mkdir()
    np.savez(directory / f"spectra/{name}.npz", wavelength=wave, flux=np.full(wave.size, 10.0), ivar=ivar, mask=mask)
    np.savez(directory / f"resolution/{name}.npz", wavelength=wave, wave_sigma=sigma)
    return wave


def test_read_spectrum_keeps_vacuum_pixels_and_applies_mask_error_and_width(tmp_path, monkeypatch):
    monkeypatch.setattr(desi, "RAW", tmp_path)
    raw = write_raw(tmp_path)
    wave, flux, error, valid, lsf = desi.read_spectrum("1", 0.0)
    np.testing.assert_array_equal(wave, raw)
    np.testing.assert_allclose(flux, 10.0)
    np.testing.assert_allclose(np.delete(error, 100), 0.5)
    np.testing.assert_array_equal(np.flatnonzero(~valid), [100, 200])
    assert (lsf > 0).all()
    np.testing.assert_allclose(lsf[:7777], np.linspace(0.77, 0.75, wave.size)[:7777])
    np.testing.assert_allclose(lsf[7777:7779], lsf[7776], rtol=1e-3)


def test_galactic_extinction_is_removed_with_the_error(tmp_path, monkeypatch):
    monkeypatch.setattr(desi, "RAW", tmp_path)
    write_raw(tmp_path)
    wave, flux, error, valid, _ = desi.read_spectrum("1", 0.1)
    np.testing.assert_allclose(flux[valid] / error[valid], 20.0)
    # A(5494.5 A) = 3.1 E(B-V) for the Cardelli law at 1/lambda = 1.82 per micron
    assert 2.5 * np.log10(np.interp(1e4 / 1.82, wave, flux) / 10.0) == pytest.approx(0.31, rel=5e-3)
    assert (np.diff(flux) < 0).mean() > 0.9


@pytest.mark.parametrize("name", ["39633332190839632", "39628496032500132", "39627658631319363"])
def test_processed_spectrum_is_on_the_sdss_model_flux_scale(name):
    from astropy.io import fits

    path = desi.PROCESSED / f"{name}.fits"
    header, spec, phot = fits.getheader(path), fits.getdata(path, "SPECTRUM"), fits.getdata(path, "PHOTOMETRY")
    assert header["TARGETID"] == int(name)
    assert header["SIGMAERR"] == pytest.approx(0.11 * header["SIGMA"])
    assert list(phot["BAND"]) == desi.BANDS  # no u band
    synthetic = desi.synthetic_maggies(spec["WAVE"].astype(float), spec["FLUX"].astype(float) * 1e-17,
                                       spec["VALID"].astype(bool), desi.load_filters(["sdss_r0"]))
    assert synthetic[0] == pytest.approx(phot["FLUX_MAGGIES"][phot["BAND"] == "r"].item(), rel=1e-5)
    resolution = spec["WAVE"] / (2.355 * spec["LSF_SIGMA"])
    # documented range: 2000 at 3600 A to 5500 at 9800 A
    assert 1800 < np.interp(3600, spec["WAVE"], resolution) < np.interp(9800, spec["WAVE"], resolution) < 6000
