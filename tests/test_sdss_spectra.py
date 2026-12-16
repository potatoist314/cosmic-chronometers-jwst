import csv
import sys
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from astropy.table import Table

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sdss_spectra as sdss  # noqa: E402

TARGET = "0309-51994-0145"


def test_control_repeats_retain_multiple_visits_and_missing_ages(monkeypatch):
    import download_sdss_dr17 as download

    def query(sql):
        assert "LEFT JOIN sdssEbossFirefly" in sql and "v.sciencePrimary=0" in sql
        if "s.z >= 0.05" in sql:
            return [dict(bestObjID=key, specObjID=specid) for key, specid in [("a", "10"), ("a", "8"), ("b", "1")]]
        return []

    monkeypatch.setattr(download, "cas", query)
    visits = download.control_repeat_rows([dict(bestObjID="a")])
    assert [r["specObjID"] for r in visits] == ["8", "10"]


def test_control_catalogue_joins_plate_date_and_fibre(monkeypatch, tmp_path):
    import download_sdss_dr17 as download

    download.write_csv([dict(plate="311", mjd="51501", fiberID="11", z="0.101")], tmp_path / "control.csv")
    monkeypatch.setattr(download, "RAW", tmp_path)

    def query(sql):
        assert all(f"f.{k}=s.{k}" in sql.lower() for k in ("plate", "mjd", "fiberid"))
        return [dict(PLATE="311", MJD=mjd, FIBERID="11", Z_NOQSO="0.101", CLASS_NOQSO="GALAXY",
                     Chabrier_MILES_age_massW=age, Chabrier_MILES_metallicity_massW="1",
                     Chabrier_ELODIE_age_massW="-1", Chabrier_ELODIE_metallicity_massW="1")
                for mjd, age in [("51501", "7e9"), ("51502", "9e9")]]

    monkeypatch.setattr(download, "cas", query)
    download.control_firefly()
    with (tmp_path / "control_firefly.csv").open() as f:
        r, = csv.DictReader(f)
    assert r["target"] == "0311-51501-0011"
    assert (r["MILES_age_gyr"], r["MILES_log_z_solar"], r["ELODIE_age_gyr"]) == ("7.0", "0.0", "")


def test_control_sample_excludes_shared_objects_before_ranking():
    from download_sdss_dr17 import control_selection

    rows = [
        dict(specObjID=i, bestObjID=key, z=z, snMedian_r=sn)
        for i, (key, z, sn) in enumerate([
            ("seen", "0.29", 30), ("a", "0.29", 15), ("a", "0.29", 25),
            ("b", "0.299", 15), ("c", "0.28", 18), ("d", "0.289", 18),
            ("e", "0.2899", 18), ("f", "0.05", 12),
        ])
    ]
    selected = control_selection(rows[::-1], {"seen"}, per_bin=2)
    assert [r["specObjID"] for r in selected] == [7, 4, 5, 2, 3]
    random = control_selection(rows, {"seen"}, per_bin=2, randomized=True)
    assert random == control_selection(rows[::-1], {"seen"}, per_bin=2, randomized=True)
    assert len({v["bestObjID"] for v in random}) == 5
    assert [r["specObjID"] for r in random if r["bestObjID"] == "a"] == [2]


def test_random_control_keeps_the_quota_when_signal_to_noise_is_reversed():
    from download_sdss_dr17 import control_selection
    rows = [dict(specObjID=str(i), bestObjID=str(i), z="0.120" if i < 25 else "0.245",
                 snMedian_r=str(i + 1)) for i in range(50)]
    def draw(catalogue):
        return [r["specObjID"] for r in control_selection(catalogue, set(), per_bin=8, randomized=True)]
    first = draw(rows)
    assert first == draw([dict(r, snMedian_r=str(51 - int(r["snMedian_r"]))) for r in rows])
    assert sum(int(k) < 25 for k in first) == 8 and len(first) == 16


@pytest.fixture(scope="module")
def row():
    with (sdss.RAW / "targets_sigma250.csv").open() as table:
        return next(r for r in csv.DictReader(table)
                    if f"{int(r['plate']):04d}-{r['mjd']}-{int(r['fiberID']):04d}" == TARGET)


def processed(row, photometry, directory, monkeypatch):
    monkeypatch.setitem(sdss.PROCESSED, photometry, directory)
    record = sdss.process(row, photometry)
    path = directory / f"{TARGET}.fits"
    return record, fits.getheader(path), Table.read(path, "SPECTRUM"), Table.read(path, "PHOTOMETRY")


def test_repeat_flux_and_error_use_the_observed_frequency_density(row):
    path = sdss.RAW / "spectra" / f"spec-{TARGET}.fits"
    ebv = float(row["extinction_r"]) / sdss.SF11_R
    wave, flux, err, valid, width = sdss.read_coadd(path, ebv)
    wave2, fnu, noise, ok, lsf = sdss.read_repeat_fnu(path, ebv, 1.9)
    np.testing.assert_array_equal(wave, wave2)
    np.testing.assert_array_equal(valid, ok)
    np.testing.assert_array_equal(width, lsf)
    scale = 1.9e-17 * wave**2 / (sdss.C_KMS * 1e13)
    np.testing.assert_allclose(fnu, flux * scale, rtol=1e-12, atol=0.)
    np.testing.assert_allclose(noise, err * scale, rtol=1e-12, atol=0.)
    np.testing.assert_allclose(fnu[valid] / noise[valid], flux[valid] / err[valid])


def test_model_photometry_and_spectrum_scale(row, tmp_path, monkeypatch):
    record, header, spectrum, photometry = processed(row, "model", tmp_path / "model", monkeypatch)
    _, _, cmodel_spectrum, cmodel_photometry = processed(row, "cmodel", tmp_path / "cmodel", monkeypatch)
    assert record["photometry"] == header["PHOTSRC"] == "sdss_model_wise"

    # ugriz: dereddened AB maggies of modelFlux (nanomaggies), so the colours are the model colours.
    maggies = dict(zip(photometry["BAND"], photometry["FLUX_MAGGIES"]))
    errors = dict(zip(photometry["BAND"], photometry["ERROR_MAGGIES"]))
    for band in "ugriz":
        scale = 10.0 ** (0.4 * (float(row[f"extinction_{band}"]) - sdss.AB_OFFSET[band])) * 1e-9
        assert maggies[band] == pytest.approx(float(row[f"modelFlux_{band}"]) * scale)
        assert errors[band] == pytest.approx(float(row[f"modelFluxIvar_{band}"]) ** -0.5 * scale)
    # r is the model r flux with no scale to the cModel r flux.
    assert maggies["r"] == pytest.approx(float(row["modelFlux_r"]) * 10.0 ** (0.4 * float(row["extinction_r"])) * 1e-9)
    # WISE does not change.
    wise = np.array([band not in "ugriz" for band in photometry["BAND"]])
    assert wise.sum() == 2
    assert np.array_equal(photometry["FLUX_MAGGIES"][wise], cmodel_photometry["FLUX_MAGGIES"][wise])

    # The spectrum scale follows the r flux: synthetic r of the scaled spectrum = model r.
    # FITS columns are big-endian; the filter code needs native floats.
    wave, flux = (np.asarray(spectrum[name], dtype=float) for name in ("WAVE", "FLUX"))
    synthetic_r = sdss.synthetic_maggies(wave, flux * 1e-17, np.asarray(spectrum["VALID"], dtype=bool),
                                         sdss.load_filters(["sdss_r0"]))[0]
    assert synthetic_r == pytest.approx(maggies["r"])
    ratio = float(row["modelFlux_r"]) / float(row["cModelFlux_r"])
    assert header["APERSCL"] == pytest.approx(ratio * fits.getheader(tmp_path / "cmodel" / f"{TARGET}.fits")["APERSCL"])
    good = np.asarray(spectrum["VALID"])
    assert np.asarray(spectrum["FLUX"])[good] == pytest.approx(ratio * np.asarray(cmodel_spectrum["FLUX"])[good])


def test_cmodel_reproduces_the_stored_file(row, tmp_path, monkeypatch):
    record, header, spectrum, photometry = processed(row, "cmodel", tmp_path, monkeypatch)
    stored = sdss.PROJECT_ROOT / "data/processed/sdss_dr17" / f"{TARGET}.fits"
    assert record["photometry"] == header["PHOTSRC"] == "sdss_cmodel_wise"
    for name in ("FLUX_MAGGIES", "ERROR_MAGGIES"):
        assert np.array_equal(photometry[name], Table.read(stored, "PHOTOMETRY")[name])
    for name in ("WAVE", "FLUX", "ERROR", "VALID", "LSF_SIGMA"):
        assert np.array_equal(spectrum[name], Table.read(stored, "SPECTRUM")[name])
    assert header["APERSCL"] == fits.getheader(stored)["APERSCL"]


def test_hunt_control_changes_only_photometry_and_its_metadata(row, tmp_path, monkeypatch):
    original = tmp_path / "gama_dr4"
    _, header, spectrum, _ = processed(row, "cmodel", original, monkeypatch)
    name = "hunt-1.fits"
    (original / f"{TARGET}.fits").rename(original / name)
    output = tmp_path / "sdss_dr17_model"
    monkeypatch.setitem(sdss.PROCESSED, "model", output)
    sdss.process_hunt(dict(row, CATAID="1"))
    with fits.open(output / name) as paired:
        for column in spectrum.colnames:
            np.testing.assert_array_equal(paired["SPECTRUM"].data[column], spectrum[column])
        for key in ("APERSCL", "Z", "SIGMA", "SIGMAERR", "EBVGAL"):
            assert paired[0].header[key] == header[key]
        assert paired[0].header["PHOTSRC"] == "sdss_model_wise"
        model = sdss.photometry_table(row, "model")
        np.testing.assert_array_equal(paired["PHOTOMETRY"].data["FLUX_MAGGIES"], model["FLUX_MAGGIES"])
    assert fits.getheader(original / name)["PHOTSRC"] == "sdss_cmodel_wise"
