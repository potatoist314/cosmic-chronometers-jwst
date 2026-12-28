"""The data-only masks of scripts/bad_data.py and the notebook setting that applies them."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from scripts.bad_data import bad_bands, bad_pixels

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/ceridwen_integrated_photometry_spectra.ipynb"
RESPONSE = "data/raw/alf/cda32111c721efe586945d7dfcb9f605a9f6a105"


def spectrum():
    return np.full(400, 10.0), np.full(400, 0.1), np.ones(400, dtype=bool)


def test_single_spike_goes_with_one_pixel_each_side():
    flux, error, good = spectrum()
    flux[200] = -5.0
    assert np.flatnonzero(bad_pixels(flux, error, good)).tolist() == [199, 200, 201]


def test_wide_defect_is_removed_by_repeating():
    flux, error, good = spectrum()
    flux[200:220] = np.linspace(14.0, 40.0, 20)
    assert np.flatnonzero(bad_pixels(flux, error, good)).tolist() == list(range(199, 221))


def test_deep_lines_and_noisy_spikes_stay():
    pixel = np.arange(400)
    flux, error, good = spectrum()
    for centre, depth in ((100, -0.25), (300, 0.25)):  # deeper than any line in the stored LEGA-C models
        flux *= 1.0 + depth * np.exp(-0.5 * ((pixel - centre) / 4.0) ** 2)
    assert not bad_pixels(flux, error, good).any()
    flux, error, good = spectrum()
    flux[200], error[200] = 20.0, 2.0  # 5 sigma
    assert not bad_pixels(flux, error, good).any()


def test_flagged_pixels_do_not_enter_the_median():
    flux, error, good = spectrum()
    flux[190:200], good[190:200] = 1e4, False
    assert not bad_pixels(flux, error, good)[good].any()


def test_bands_outlier_break_and_missing_error():
    wavelength = np.arange(1.0, 9.0)
    flux = np.array([1.0, 1.1, 1.2, 8.0, 8.5, 9.0, 9.2, 9.5])  # a strong break
    error = 0.05 * flux
    assert not bad_bands(wavelength, flux, error).any()
    flux[6], error[2] = 20.0, np.nan
    assert np.flatnonzero(bad_bands(wavelength, flux, error)).tolist() == [2, 6]
    shuffle = np.random.default_rng(1).permutation(8)
    assert sorted(shuffle[bad_bands(wavelength[shuffle], flux[shuffle], error[shuffle])]) == [2, 6]


def notebook_masks(target, tmp_path, monkeypatch, **settings):
    """Cells 2, 4 and 6 of the notebook with the settings of the stored LEGA-C DR3 fits."""
    for name, value in {"MPLBACKEND": "Agg", "JAX_PLATFORMS": "cpu", "CERIDWEN_TARGET_ID": target,
                        "CERIDWEN_RESULT_DIR": str(tmp_path)}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "path", sys.path[:])
    cells = ["".join(cell["source"]) for cell in json.loads(NOTEBOOK.read_text())["cells"]]
    namespace = {"display": lambda *args, **kwargs: None}
    exec(cells[2], namespace)
    assert namespace["SETTINGS"]["mask_bad_data"] is False
    namespace["SETTINGS"].update({"data_source": "legac_dr3", "sigma_err_fraction": 0.0388, "sfh_grid_age": 15.0,
                                  "rest_range": [4074.5, 4666.1], "abundance_response": RESPONSE, **settings})
    exec(cells[4], namespace)
    exec(cells[6], namespace)
    return namespace


@pytest.mark.skipif(not (ROOT / "data/raw/legac_dr3/sp").exists(), reason="needs the LEGA-C DR3 spectra")
def test_notebook_masks_the_bad_pixel_and_the_bands_without_error(tmp_path, monkeypatch):
    off = notebook_masks("M11_245325", tmp_path, monkeypatch)
    on = notebook_masks("M11_245325", tmp_path, monkeypatch, mask_bad_data=True)
    assert off["phot_fit_mask"].all()  # as in the stored fit
    removed = off["spectrum_mask"] & ~on["spectrum_mask"]
    rest = on["spectrum_wave"][removed] / (1.0 + on["z_catalog"])
    np.testing.assert_allclose(rest, [4181.7, 4182.0, 4182.4, 4182.7, 4349.6, 4350.0, 4350.3], atol=0.1)
    assert (~on["phot_fit_mask"]).sum() == 2
    assert np.isnan(on["phot_uncertainty"][~on["phot_fit_mask"]]).all()
    np.testing.assert_array_equal(np.asarray(on["phot_obs"].mask), on["phot_fit_mask"])


@pytest.mark.parametrize("bad_value, passed", [(1.0, True), (np.nan, False), (np.inf, False)])
def test_pass_check_needs_finite_predictions(bad_value, passed):
    cell = "".join(json.loads(NOTEBOOK.read_text())["cells"][20]["source"])
    expression = cell.split('"passed": ')[1].split(',\n            "photometry_chi2"')[0]
    for name in ("phot_predictions", "spectrum_predictions"):
        values = {"phot_predictions": np.ones((4, 3)), "spectrum_predictions": np.ones((4, 5))}
        values[name][2, 1] = bad_value
        assert eval(f"({expression})", {"np": np, "joint_diagnostics_passed": True, **values}) is passed
