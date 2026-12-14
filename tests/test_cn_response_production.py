"""Test stellar and emission-line models with the production notebook."""

import json
from pathlib import Path
import warnings

from astropy.units import UnitsWarning
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RESPONSE = "data/raw/alf/cda32111c721efe586945d7dfcb9f605a9f6a105"


def build_model(monkeypatch, directory, enabled, target="M1_210210", **settings):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("CERIDWEN_RESULT_DIR", str(directory))
    monkeypatch.setenv("CERIDWEN_TARGET_ID", target)
    monkeypatch.setenv("CERIDWEN_PLOTS", "0")
    notebook = json.loads((ROOT / "notebooks/ceridwen_integrated_photometry_spectra.ipynb").read_text())
    namespace = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnitsWarning)
        for index, cell in enumerate(notebook["cells"][:9]):
            if cell["cell_type"] != "code":
                continue
            source = "".join(cell["source"])
            if "SETTINGS = {" in source:
                source += f'\nSETTINGS["abundance_response"] = {RESPONSE if enabled else None!r}\n'
                source += f"SETTINGS.update({settings!r})\n"
            exec(compile(source, f"production-cell-{index}", "exec"), namespace)
    return namespace


def test_real_spectrum_and_photometry_zero_response_are_bitwise(monkeypatch, tmp_path):
    plain = build_model(monkeypatch, tmp_path / "plain", False)
    enabled = build_model(monkeypatch, tmp_path / "enabled", True)
    assert enabled["joint_csp"].sfh_basis_fastpath
    assert min(enabled["cn_response"].minimum_total_sigma.values()) > 100.
    a, b = plain["joint_model"], enabled["joint_model"]
    for afe, feh, scale in [(-.1, -.8, -1.), (.1, -.3, 0.), (.3, .1, 1.)]:
        x, y = dict(a.theta_init), dict(b.theta_init)
        for theta in (x, y):
            theta.update(afe=np.array([afe]), logzsol=np.array([feh]),
                         logsfr_ratios=scale * np.linspace(-.2, .2, plain["N_RATIOS"]))
        for predict in (lambda m, t: m.predict(t), lambda m, t: m.predict_jit(t)):
            expected, actual = predict(a, x), predict(b, y)
            for key in ("photometry", "spectrum"):
                np.testing.assert_array_equal(actual[key], expected[key])
    y.update(cfe=np.array([.2]), nfe=np.array([.3]))
    modified = b.predict(y)
    for key in ("photometry", "spectrum"):
        assert np.isfinite(modified[key]).all()
        assert np.min(modified[key]) > 0.
        assert not np.array_equal(modified[key], actual[key])


def test_abundance_normals_preserve_grid_and_prediction(monkeypatch, tmp_path):
    from scipy.stats import truncnorm

    base = build_model(monkeypatch, tmp_path / "uniform", True)
    settings = dict(logzsol=[-.05, .06], afe=[.28, .06], cfe=[.23, .05], nfe=[.28, .10])
    test = build_model(monkeypatch, tmp_path / "normal", True, abundance_normals=settings)
    for name, (mu, width) in settings.items():
        lo, hi = base["joint_bounds"][name]
        assert test["joint_bounds"][name] == (lo, hi)
        p = test["joint_priors"][name]
        q = np.array([.05, .5, .95])
        expected = truncnorm.ppf(q, (lo - mu) / width, (hi - mu) / width,
                                 loc=mu, scale=width)
        np.testing.assert_allclose(p.tfp_dist().quantile(q), expected, atol=1.e-6)
    theta = dict(base["joint_model"].theta_init)
    theta.update({k: np.array([pair[0]]) for k, pair in settings.items()})
    reference = base["joint_model"].predict(theta)
    prediction = test["joint_model"].predict(theta)
    for key in ("photometry", "spectrum"):
        np.testing.assert_array_equal(reference[key], prediction[key])
    assert test["joint_bounds"]["zh_beta_unit"] == base["joint_bounds"]["zh_beta_unit"]


def test_zero_emission_control_keeps_redshift_pixels_and_stellar_model(monkeypatch, tmp_path):
    baseline = build_model(monkeypatch, tmp_path / "lines", True)
    control = build_model(monkeypatch, tmp_path / "zero", True,
                          emission_line_marginalisation=False, zred_half_width=0.0)
    assert baseline["emission_line_columns"] is not None
    assert control["emission_line_columns"] is None
    np.testing.assert_array_equal(control["spectrum_mask"], baseline["spectrum_mask"])
    a, b = baseline["joint_model"], control["joint_model"]
    assert set(a.param_names) == set(b.param_names)
    assert "zred" not in b.param_names and {"cfe", "nfe"} <= set(b.param_names)
    expected, actual = a.predict_jit(a.theta_init), b.predict_jit(b.theta_init)
    for key in ("photometry", "spectrum"):
        np.testing.assert_array_equal(actual[key], expected[key])


def test_subset_preserves_the_selected_columns_in_both_data_sets(monkeypatch, tmp_path):
    options = dict(target="2163-53823-0503", data_source="sdss_dr17_model", sfh_grid_age=15.0,
                   rest_range=(3604.0, 7079.3), masked_absorption_features=["NaD"])
    subset = ["[O II] 3726", "[O II] 3729", "Ba-delta 4101.76A", "Ba-gamma 4341",
              "Ba-beta 4861", "[O III] 4959", "[O III] 5007", "[N I] 5200", "[N II] 6548",
              "Ba-alpha 6563", "[N II] 6584", "[S II] 6716", "[S II] 6731"]
    full = build_model(monkeypatch, tmp_path / "full", True, **options)
    short = build_model(monkeypatch, tmp_path / "short", True, emission_line_subset=subset, **options)
    a, b = full["emission_line_columns"], short["emission_line_columns"]
    np.testing.assert_array_equal(full["spectrum_mask"], short["spectrum_mask"])
    assert set(b.names) == set(subset)
    assert b.n_line == 11 < a.n_line
    indices = [a.free_names.index(n) for n in b.free_names]
    params = short["joint_model"].theta_init
    np.testing.assert_allclose(a.columns(params)[:, indices], b.columns(params), rtol=1e-12)
    np.testing.assert_allclose(a.band_matrix[:, indices], b.band_matrix, rtol=1e-12)


def test_nirspec_resolving_power_scales_instrumental_width_only(monkeypatch, tmp_path):
    options = dict(target="Archive-36", data_source="jwst_ito2026", sfh_grid_age=5.0,
                   rest_range=(3604.0, 7079.3), masked_absorption_features=["NaD"])
    nominal = build_model(monkeypatch, tmp_path / "nominal", True, **options)
    scaled = build_model(monkeypatch, tmp_path / "scaled", True,
                         jwst_resolving_power_scale=1.3, **options)
    for key in ("spectrum_mask", "spectrum_wave", "spectrum_flux", "spectrum_uncertainty",
                "sigma_star", "sigma_star_err", "phot_flux", "phot_uncertainty"):
        np.testing.assert_array_equal(nominal[key], scaled[key])
    width = np.asarray(nominal["processed_spectrum"]["LSF_SIGMA"])
    np.testing.assert_array_equal(nominal["spectrum_instrument"].value, width)
    np.testing.assert_allclose(scaled["spectrum_instrument"].value, width / 1.3)
    np.testing.assert_allclose(scaled["emission_line_columns"].sigma_inst_kms,
                               nominal["emission_line_columns"].sigma_inst_kms / 1.3)


def test_stellar_redshift_sets_lines_rest_window_and_distance(monkeypatch, tmp_path):
    from ceridwen.cosmology import Cosmology, luminosity_distance_mpc

    target, z = "Archive-1125", 1.7587425162707846
    settings = dict(target=target, data_source="jwst_ito2026", sfh_grid_age=5.0,
                    rest_range=(3604., 7079.3), masked_absorption_features=["NaD"])
    cat = build_model(monkeypatch, tmp_path / "catalogue", True, **settings)
    stars = build_model(monkeypatch, tmp_path / "stellar", True, stellar_redshifts={target: z}, **settings)
    assert cat["z_catalog"] == 1.7674
    assert stars["z_catalog"] == stars["emission_line_columns"].zred == z
    for key in ("spectrum_wave", "spectrum_flux", "spectrum_uncertainty",
                "phot_flux", "phot_uncertainty", "lookback_template"):
        np.testing.assert_array_equal(cat[key], stars[key])
    assert not np.array_equal(cat["spectrum_mask"], stars["spectrum_mask"])
    wave = stars["spectrum_wave"][stars["spectrum_mask"]] / (1 + z)
    assert 3604. <= wave.min() < wave.max() <= 7079.3
    np.testing.assert_allclose(stars["joint_model"].lumdist_mpc,
                               luminosity_distance_mpc(z, Cosmology.planck18()))


def test_stellar_velocity_recovers_injected_log_shift():
    import pytest
    pytest.importorskip("ppxf")
    from ppxf.ppxf_util import varsmooth
    from scripts.jwst_ito2026_spectra import C_KMS, measure_kinematics, stellar_templates

    templates = stellar_templates()
    wave, flux, library = templates
    sigma = np.sqrt(210.**2 + 110.**2 - library**2)
    y = varsmooth(wave, flux[:, 21], wave * sigma / C_KMS)
    z = 2.0
    observed = np.arange(11000., 21700., 6.)
    spectrum = np.empty(observed.size, dtype=[("WAVE", float), ("FLUX", float),
                         ("ERROR", float), ("LSF_SIGMA", float), ("VALID", bool)])
    spectrum["WAVE"], spectrum["ERROR"], spectrum["VALID"] = observed, 0.02, True
    spectrum["VALID"][320:420] = False
    spectrum["LSF_SIGMA"] = observed * 110. * 1.3 / C_KMS
    for velocity in (-1300., 0., 800.):
        rest = observed / ((1 + z) * np.exp(velocity / C_KMS))
        spectrum["FLUX"] = np.interp(rest, wave, y)
        spectrum["FLUX"][~spectrum["VALID"]] = np.nan
        actual, _ = measure_kinematics(spectrum, z, templates)
        np.testing.assert_allclose(actual, velocity, atol=10.)

    # Hold the stars at +800 km/s and put two strong doublets at -350 km/s.
    from ceridwen.likelihood.emission_lines import TIED_RATIOS, read_fsps_line_list
    wave_rest, names = read_fsps_line_list(str(ROOT / "external/fsps"))
    line_wave = dict(zip(names, wave_rest))
    sigma_obs = np.hypot(320., 110.)
    for pair in (("[N II] 6548", "[N II] 6584"), ("[O III] 4959", "[O III] 5007")):
        for name, amplitude in zip(pair, (1. / TIED_RATIOS[pair], 1.)):
            v = C_KMS * np.log(observed / ((1 + z) * line_wave[name]))
            spectrum["FLUX"] += amplitude * np.exp(-0.5 * ((v + 350.) / sigma_obs)**2)
    vstar, (vgas, width, strengths) = measure_kinematics(spectrum, z, templates, fit_gas=True)
    np.testing.assert_allclose([vstar, vgas, width], [800., -350., 320.], atol=20.)
    assert min(strengths["[NII]6583_d"], strengths["[OIII]5007_d"]) > 10

    # As for Archive-711, the H-alpha and [N II] lines can be outside the grating.
    _, (_, _, strengths) = measure_kinematics(spectrum[observed < 19200.], z, templates, fit_gas=True)
    assert "Halpha" not in strengths and "[NII]6583_d" not in strengths


def test_independent_gas_does_not_change_stellar_kinematics(monkeypatch, tmp_path):
    target = "Archive-700"
    settings = dict(target=target, data_source="jwst_ito2026", sfh_grid_age=5.0,
                    stellar_redshifts={target: 2.29376015}, rest_range=(3604., 7079.3),
                    masked_absorption_features=["NaD"])
    tied = build_model(monkeypatch, tmp_path / "tied", True, **settings)
    gas = {target: {"z": 2.29432, "sigma_kms": 569.}}
    free = build_model(monkeypatch, tmp_path / "gas", True, gas_kinematics=gas, **settings)
    for key in ("spectrum_mask", "z_catalog", "sigma_star", "sigma_star_err", "lookback_template"):
        np.testing.assert_array_equal(tied[key], free[key])
    line = free["emission_line_columns"]
    assert line.zred == gas[target]["z"] and line.sigma_gas_kms == gas[target]["sigma_kms"]
    assert line.sigma_key is None and tied["emission_line_columns"].sigma_key == "sigma_smooth"
    assert "sigma_smooth" in free["joint_model"].priors
    lo, hi = (line.columns({"sigma_smooth": np.array([s])}) for s in (120., 470.))
    np.testing.assert_array_equal(lo, hi)
    assert np.isfinite(line.band_matrix).all() and np.any(line.band_matrix > 0.)
    assert line.with_photometry(free["phot_obs"], "photometry").zred == line.zred


def test_pulls_use_the_likelihood_floor_before_calibration():
    from types import SimpleNamespace
    import jax

    cells = ["".join(c["source"]) for c in
             json.loads((ROOT / "notebooks/ceridwen_integrated_photometry_spectra.ipynb").read_text())["cells"]]
    model = np.array([[10., 20.], [20., 10.], [40., 30.]])
    observed = np.array([1.0, 2.0])
    errors = np.array([0.1, 0.1])
    fraction = np.array([0.01, 0.02, 0.03])
    batch = {"log_f_calib": np.log(fraction)}
    ns = dict(np=np, jax=jax, SEED=7, spectrum_mask=np.ones(2, dtype=bool),
              spectrum_flux=observed, spectrum_uncertainty=errors, emission_line_columns=None,
              joint_model=SimpleNamespace(predict_vmap=lambda b: {"photometry": None, "spectrum": model}),
              joint_posterior=batch)
    for data in (False, True):
        expected = fraction[:, None] * (observed if data else model)

        def calibrate(y, mu, sigma, mask, key):
            np.testing.assert_allclose(sigma, np.hypot(errors, expected))
            return np.zeros((3, 1)), np.full_like(model, 0.05)

        ns.update(FLOOR_ON_DATA=data, calibration_polynomial=SimpleNamespace(posterior_draws=calibrate))
        exec(cells[10][cells[10].index("def predictive_draws("):cells[10].index("def predictive_draws_after_kernel")], ns)
        _, calibrated, _, _, floor = ns["predictive_draws"](batch)
        ns.update(noise_floor_draws=floor, spec_q50=np.median(calibrated, axis=0))
        exec(cells[14][cells[14].index("calibration_fraction ="):cells[14].index("# Spectrum in microJy")], ns)
        sigma = np.hypot(errors, np.median(expected, axis=0))
        np.testing.assert_allclose(ns["effective_spec_uncertainty"], sigma)
        np.testing.assert_allclose(ns["spectrum_plot_pull"], (observed - ns["spec_q50"]) / sigma)


def test_single_population_predictor_interpolates_mass_and_preserves_fit(monkeypatch, tmp_path):
    from ceridwen.broadening import Kinematics
    from scripts.per_galaxy_diagnostics import single_population_predictor

    ns = build_model(monkeypatch, tmp_path, True, sfh_grid_age=18.0)
    mask = ns["spectrum_mask"]
    model = ns["joint_model"]
    theta = dict(model.theta_init, cfe=np.array([.08]), nfe=np.array([.22]))
    before = np.asarray(model.predict(theta)["spectrum"])
    predict = single_population_predictor(ns["ssp"], ns["spectrum_obs"], ns["cn_response"],
                                          ns["sfh_grid_cosmo"], ns["z_catalog"], ns["sigma_star"], 15.)
    np.testing.assert_array_equal(model.predict(theta)["spectrum"], before)
    # With C=N=0 and no dust, the projector is linear in the two SSP masses.
    ages = 10.**np.asarray(ns["ssp"].ssp_lg_age_gyr, dtype=float)
    idx = np.searchsorted(ages, 5.7)
    a, b = ages[idx-1:idx+1]
    x = np.array([.25*a + .75*b, -.17, .27, 0., 0., 238.])
    f1 = predict(np.r_[a, x[1:]])[0]
    f2 = predict(np.r_[b, x[1:]])[0]
    np.testing.assert_allclose(predict(x)[0][mask], (.25*f1 + .75*f2)[mask], rtol=1.e-5, atol=0.)
    blend = single_population_predictor(ns["ssp"], ns["spectrum_obs"], ns["cn_response"],
                                        ns["sfh_grid_cosmo"], ns["z_catalog"], ns["sigma_star"],
                                        15., recent=True)
    # The mock generator installs a fixed width before JAX traces the profile.
    ns["spectrum_obs"].setup_for_model(
        model.wave, zred=ns["z_catalog"], kinematics=Kinematics(sigma_gal=200.),
        lib_resolution=model.csp.lib_resolution,
    )
    old = blend(np.r_[x, 0.])[0]
    young = blend(np.r_[x, 1.])[0]
    combined, gradients = blend(np.r_[x, .005])
    assert np.std(gradients[mask, 5] / combined[mask]) > 0.
    np.testing.assert_allclose(old[mask], predict(x)[0][mask], rtol=1.e-5, atol=0.)
    np.testing.assert_allclose(combined[mask], (.995*old + .005*young)[mask], rtol=1.e-5, atol=0.)
    np.testing.assert_allclose(gradients[mask, 6], (young - old)[mask], rtol=1.e-4, atol=0.)
    x[3:5] = [.08, .22]
    flux, jac = predict(x)
    assert np.all(np.isfinite(jac[mask]))
    assert (np.std(jac[mask] / flux[mask, None], axis=0) > 0).all()
    for j, step in enumerate([.02, .01, .01, .01, .02, 1.]):
        dx = np.eye(len(x))[j] * step
        diff = (predict(x+dx)[0] - predict(x-dx)[0]) / (2*step)
        assert np.linalg.norm((diff - jac[:, j])[mask]) < .02 * np.linalg.norm(diff[mask])


def test_spectral_responses_use_the_same_pixels_and_age_step(monkeypatch, tmp_path):
    from scripts.per_galaxy_diagnostics import burst_spectral_responses

    ns = build_model(monkeypatch, tmp_path, True, sfh_grid_age=15.0)
    wave = np.asarray(ns["spectrum_wave"], dtype=float) / (1 + ns["z_catalog"])
    args = (ns["ssp"], ns["spectrum_obs"], ns["cn_response"], ns["sfh_grid_cosmo"],
            ns["z_catalog"], ns["sigma_star"], wave)
    refs = [(age, 1., -0.2, 0.2, 0., 0.) for age in [4.5, 3.5, 5.5]]
    (center, grad), (early, _), (late, _) = burst_spectral_responses(*args, refs)
    mask = ns["spectrum_mask"]
    assert grad.shape == (len(wave), 7)
    assert np.isfinite(grad[mask]).all()
    assert (np.std(grad[mask] / center[mask, None], axis=0) > 0).all()
    np.testing.assert_allclose(grad[mask, 0], (late[mask] - early[mask]) / 2, rtol=1e-8, atol=1e-35)

    old, blend, young = burst_spectral_responses(
        *args, [refs[0]] * 3, recent_fractions=[0., .005, 1.])
    assert blend[1].shape == (len(wave), 8)
    np.testing.assert_allclose(old[0][mask], center[mask], rtol=1.e-6, atol=0.)
    np.testing.assert_allclose(blend[0][mask], (.995*center + .005*young[0])[mask], rtol=1.e-6, atol=0.)
    np.testing.assert_allclose(blend[1][mask, 0], .995 * grad[mask, 0], rtol=1.e-5, atol=1.e-36)
    expected = (young[0] - old[0])[mask]
    # The SSP fluxes are float32 and the one-sided difference divides by .001.
    fraction_rtol = np.finfo(np.float32).eps / .001
    for _, response in (old, blend, young):
        np.testing.assert_allclose(response[mask, 7], expected, rtol=fraction_rtol, atol=1.e-36)


def test_delayed_exponential_normalization_age_and_abundances(monkeypatch, tmp_path):
    from scipy.integrate import quad
    from scipy.special import gammainc

    ns = build_model(monkeypatch, tmp_path, True, target="Archive-36",
                     data_source="jwst_ito2026", rest_range=(3604.0, 7079.3),
                     sfh_grid_age=5.0, sfh_old_bins=[12, 49], sfh_delayed_tau_max_gyr=2.0)
    model = ns["joint_model"]
    assert "logsfr_ratios" not in model.param_names
    assert {"onset_gyr", "tau_gyr", "cfe", "nfe", "zh_beta_unit"} <= set(model.param_names)
    edges = ns["lookback_template"]
    for age, tau in [(0.001, 2.0), (1.4, 0.2), (2.73, 0.5), (4.95, 0.001)]:
        params = dict(model.theta_init, onset_gyr=np.array([age]), tau_gyr=np.array([tau]))
        sfh = np.asarray(model.transforms["sfh"](params))
        mass = sfh * np.diff(edges) * 1e9
        np.testing.assert_allclose(mass.sum(), 1.0, atol=1e-12)
        assert (mass >= 0).all() and (mass[edges[:-1] >= age] == 0).all()
        if tau > 0.01:
            def rate(t):
                return (age - t) * np.exp(-(age - t) / tau)

            expected = [quad(rate, min(a, age), min(b, age))[0] for a, b in zip(edges, edges[1:])]
            np.testing.assert_allclose(mass, expected / np.sum(expected), atol=1e-11)
        mean_age = age - 2 * tau * gammainc(3, age / tau) / gammainc(2, age / tau)
        np.testing.assert_allclose(mass @ (edges[1:] + edges[:-1]) / 2, mean_age, atol=0.05)
        metals = np.asarray(model.transforms["logzsol_bins"](params))
        np.testing.assert_allclose(mass @ 10**metals, 10**params["logzsol"][0], rtol=1e-7)
        assert np.isfinite(model.predict_jit(params)["spectrum"]).all()


def test_delayed_with_a_small_constant_recent_component(monkeypatch, tmp_path):
    from scipy.special import gammainc

    ns = build_model(monkeypatch, tmp_path, True, target="Archive-36",
                     data_source="jwst_ito2026", rest_range=(3604.0, 7079.3),
                     sfh_grid_age=5.0, sfh_old_bins=[12, 49], sfh_delayed_tau_max_gyr=2.0,
                     sfh_recent_log10_fraction=[-6.0, -1.0])
    model = ns["joint_model"]
    assert "log_recent_fraction" in model.param_names
    edges = ns["lookback_template"]
    assert 0.0063 in edges and 2.0 in edges and np.all(np.diff(edges) > 0)
    recent = (edges[:-1] >= 0.0063) & (edges[1:] <= 2.0)
    onset, tau = 4.5, 0.04
    delayed = -np.diff(gammainc(2.0, np.maximum(onset - edges, 0) / tau))
    for f in (1e-6, 0.005, 0.1):
        params = dict(model.theta_init, onset_gyr=np.array([onset]), tau_gyr=np.array([tau]),
                      log_recent_fraction=np.array([np.log10(f)]))
        mass = np.asarray(model.transforms["sfh"](params)) * np.diff(edges) * 1e9
        np.testing.assert_allclose(mass.sum(), 1.0, atol=1e-12)
        np.testing.assert_allclose(mass[recent], f * np.diff(edges)[recent] / 1.9937, atol=1e-13)
        np.testing.assert_allclose(mass[~recent], (1 - f) * delayed[~recent], atol=1e-12)
        expected_age = (1 - f) * (onset - 2 * tau) + f * 1.00315
        np.testing.assert_allclose(mass @ (edges[1:] + edges[:-1]) / 2, expected_age, atol=0.05)
        metals = np.asarray(model.transforms["logzsol_bins"](params))
        np.testing.assert_allclose(mass @ 10**metals, 10**params["logzsol"][0], rtol=1e-7)
        assert np.isfinite(model.predict_jit(params)["photometry"]).all()
