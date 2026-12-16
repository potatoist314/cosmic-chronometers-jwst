import sys
from pathlib import Path

import numpy as np
import pytest
from astropy import units as u
from specutils.utils.wcs_utils import air_to_vac

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gama_spectra as gama  # noqa: E402
import download_gama_dr4 as download  # noqa: E402


def test_aaomega_control_preserves_pilot_and_uses_all_matching_rows(tmp_path, monkeypatch):
    pilot = tmp_path / "targets.csv"
    pilot.write_text("pilot\n")
    monkeypatch.setattr(download, "RAW", tmp_path)
    queries, files = [], []

    def query(sql):
        queries.append(sql)
        return [dict(SPECID="G09_test", URL="http://example.org/spectrum.fit")]

    monkeypatch.setattr(download, "gama_sql", query)
    monkeypatch.setattr(download, "fetch", lambda url, path: files.append((url, path)))
    download.aaomega_control()
    download.aaomega_control()
    assert pilot.read_text() == "pilot\n"
    assert len(queries) == 1
    assert download.FROM_WHERE in queries[0] and "LIMIT" not in queries[0]
    assert "s.Z >= 0.05 AND s.Z < 0.30 AND v.SIG_STARCORR BETWEEN 250 AND 420" in queries[0]
    assert files == [("https://example.org/spectrum.fit", tmp_path / "spectra/G09_test.fit")] * 2


def test_lsf_matches_dogruel_table_3():
    # FWHM 4.8 A at 4800 A and 4.5 A at 7250 A: R = 1000 and 1611.
    fwhm = gama.lsf_sigma(np.array([4800.0, 7250.0])) / gama.FWHM_TO_SIGMA
    assert fwhm == pytest.approx([4.8, 4.5])
    assert np.array([4800.0, 7250.0]) / fwhm == pytest.approx([1000.0, 1611.11], rel=1e-5)
    assert gama.lsf_sigma(np.array([3700.0, 9000.0])) == pytest.approx(np.array([4.8, 4.5]) * gama.FWHM_TO_SIGMA)


def test_air_to_vacuum_shift_at_h_beta():
    # NIST ASD, H I 2s-4p observed: 4861.283363 A in air, 4862.64130267 A in vacuum.
    assert air_to_vac(4861.283363 * u.AA).to_value(u.AA) == pytest.approx(4862.64130267, abs=0.005)


def test_gkv_jansky_to_maggies_and_missing_bands():
    row = {f"flux_{band}t": "0.003631" for band in gama.GKV_FILTERS}
    row.update({f"flux_err_{band}t": "0.0003631" for band in gama.GKV_FILTERS})
    row.update(flux_FUVt="1e20", flux_err_FUVt="0", flux_ut="-999", flux_err_ut="-999")
    bands, filters, maggies, errors = gama.gkv_maggies(row)
    assert "FUV" not in bands and "u" not in bands
    assert filters[bands.index("K")] == "vista_vircam_Ks"
    assert maggies == pytest.approx([1e-6] * len(bands))
    assert errors == pytest.approx([1e-7] * len(bands))


def test_hunt_sdss_spectrum_and_gkv_photometry(tmp_path, monkeypatch):
    from astropy.io import fits

    raw = gama.RAW.parent / "gama_hunt2026"
    row = gama.read_csv(raw / "targets.csv", "CATAID")["7484"]
    monkeypatch.setattr(gama, "PROCESSED", tmp_path)
    result = gama.process(row, hunt=True)
    path = tmp_path / "hunt-7484.fits"
    header = fits.getheader(path)
    assert header["CATAID"] == 7484
    for key, col in [("Z", "sdss_z"), ("SIGMA", "sdss_velDisp"), ("SIGMAERR", "sdss_velDispErr")]:
        assert header[key] == pytest.approx(float(row[col]))
    coadd = fits.getdata(raw / "spectra/spec-3842-55565-0853.fits", "COADD")
    spec = fits.getdata(path, "SPECTRUM")
    wave = 10.0 ** coadd["loglam"].astype(float)
    np.testing.assert_allclose(spec["WAVE"], wave)
    valid = (coadd["ivar"] > 0) & ((coadd["and_mask"] & (1 << 23)) == 0)
    np.testing.assert_array_equal(spec["VALID"], valid)
    np.testing.assert_allclose(spec["LSF_SIGMA"][valid], wave[valid] * np.log(10) * 1e-4 * coadd["wdisp"][valid])
    np.testing.assert_allclose(spec["FLUX"][valid] / spec["ERROR"][valid],
                               coadd["flux"][valid] * np.sqrt(coadd["ivar"][valid]), rtol=2e-7)
    phot = fits.getdata(path, "PHOTOMETRY")
    r = phot["FLUX_MAGGIES"][phot["BAND"] == "r"].item()
    assert r == pytest.approx(float(row["flux_rt"]) / 3631, rel=1e-10)
    filters = gama.load_filters(["omegacam_r"], directory=str(gama.FILTER_DIR))
    synthetic = gama.synthetic_maggies(wave, spec["FLUX"].astype(float) * 1e-17, valid, filters)
    assert synthetic[0] == pytest.approx(r, rel=1e-6)
    assert header["APERSCL"] == result["aperture_scale"]


def test_hunt_nuv_and_preferred_match_controls():
    from astropy.io import fits

    rows = gama.read_csv(gama.RAW.parent / "gama_hunt2026/matched_photometry.csv", "CATAID")
    row = rows["23905"]
    assert row["uberID"] == "184011074802759"
    path = gama.PROCESSED / "hunt-23905.fits"
    p = fits.getdata(path, "PHOTOMETRY")
    s = fits.getdata(path, "SPECTRUM")
    galex = gama.hunt_control(row, photometry="galex")
    preferred = gama.hunt_control(row, photometry="preferred")
    keep = p["BAND"] != "NUV"
    for name, col in [("photometry_flux", "FLUX_MAGGIES"), ("photometry_uncertainty", "ERROR_MAGGIES")]:
        np.testing.assert_array_equal(galex[name][keep], p[col][keep])
    np.testing.assert_allclose(galex["photometry_flux"][~keep] * 3631e6,
                               float(row["BEST_FLUX_NUV"]) * 10 ** (0.4 * float(row["A_NUV"])))
    np.testing.assert_allclose(galex["photometry_uncertainty"][~keep] / galex["photometry_flux"][~keep],
                               float(row["BEST_FLUXERR_NUV"]) / float(row["BEST_FLUX_NUV"]))
    np.testing.assert_allclose(preferred["photometry_flux"][~keep] * 3631, float(row["flux_NUVt"]))
    np.testing.assert_array_equal(galex["native_valid"], s["VALID"])
    for key in ("spectrum_flux", "spectrum_uncertainty"):
        np.testing.assert_array_equal(galex[key], preferred[key])
    np.testing.assert_allclose(galex["spectrum_flux"],
                               s["FLUX"] * 1e-17 * s["WAVE"]**2 / gama.C_LIGHT.to_value(u.AA / u.s))
