import json
from pathlib import Path

import h5py
import numpy as np
import pytest

from src.chronometer import (
    GYR_INV_TO_KM_S_MPC,
    age_at_reference_iron_gyr,
    age_change_by_likelihood_term_gyr,
    age_gradient_gyr,
    binned_difference_hubble,
    conditional_age_gradients,
    differential_spectral_gradient,
    fit_age_plane,
    fit_common_age_slope,
    fractional_residuals,
    gradient_bounds,
    hubble_from_age_difference,
    hubble_from_age_slope,
    hubble_uncertainty_from_age_errors,
    effective_redshift,
    inverse_variance_combine,
    mixture_age_gradient,
    mass_interval_age_limit_gyr,
    matter_age_bound_gyr,
    minimum_central_duration_gyr,
    model_gradient_gyr,
    model_time_coordinate,
    nonlinear_spectral_gradient,
    project_spectral_response,
    residual_template,
    spectral_divisor,
    window_age_iron_response,
    within_group_gradient,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_PATH = (
    PROJECT_ROOT
    / "archive/results/dr2-quiescent-no-polynomial"
    / "ceridwen_cosmic_chronometer.ipynb"
)
SUMMARY_PATH = NOTEBOOK_PATH.with_name("ceridwen_cosmic_chronometer_summary.h5")


def test_matter_age_bound_equals_flat_matter_only_age_at_fixed_physical_density():
    from astropy.cosmology import FlatLambdaCDM, Flatw0waCDM, Planck18

    z = np.array([0., .05, .3, .8, 2., 4.62])
    omega_cb = Planck18.Om0 * Planck18.h**2
    bound = matter_age_bound_gyr(z, omega_cb)
    pure = FlatLambdaCDM(H0=100 * np.sqrt(omega_cb), Om0=1., Tcmb0=0.)
    np.testing.assert_allclose(bound, pure.age(z).value, atol=1.e-10, rtol=0.)
    assert bound[0] == pytest.approx(17.31334, abs=.00001)
    for w0, wa in [(-.9, .3), (-1.1, -.3)]:
        other = Flatw0waCDM(H0=Planck18.H0, Om0=Planck18.Om0, w0=w0, wa=wa)
        assert np.all(bound > other.age(z).value)
    np.testing.assert_allclose(matter_age_bound_gyr(z, omega_cb / 4), 2 * bound)


def test_spectral_adjustment_has_one_vote_per_galaxy_and_preserves_signal_to_noise():
    edges = np.array([4000., 4004., 4008., 4012.])
    spectra = [
        (np.array([4000., 4002., 4004., 4006., 4008.]), [1, 1, 1, 0, 1],
         np.array([8., 10., 11., 100., 20.]), np.full(5, 10.)),
        (np.array([4001., 4005., 4012.]), [1, 1, 1],
         np.array([1., 1.3, 9.]), np.ones(3)),
    ]
    residual = fractional_residuals(spectra, edges)
    np.testing.assert_allclose(residual, [[-.1, .1, 1.], [0., .3, np.nan]])
    template, count = residual_template(residual, min_count=2)
    np.testing.assert_array_equal(count, [2, 2, 1])
    np.testing.assert_allclose(template, [-.05, .2, 0.])
    wave = np.array([3999., 4000., 4004., 4006., 4008., 4012.])
    factor = spectral_divisor(wave, edges, template)
    np.testing.assert_allclose(factor, [1., .95, 1.2, 1.2, 1., 1.])
    np.testing.assert_allclose(spectral_divisor(wave, edges, template, .5), (1. + factor) / 2)
    np.testing.assert_allclose((2. / factor) / (.4 / factor), 5.)


def test_matched_wavelength_masks_intersect_flags_and_missing_pixels():
    from src.chronometer import redshift_pairs, shared_spectral_masks

    z = [0.9, 0.4, 0.6, 0.7, 0.2]
    groups = redshift_pairs(z)
    np.testing.assert_array_equal(groups, [0, 1, 1, 1, 0])
    np.testing.assert_array_equal(redshift_pairs([3, 1, 4, 2]), [1, 0, 0, 1])
    spectra = [
        (np.array([4001., 4003., 4005., 4009., 4013.]), [1, 1, 1, 1, 1]),
        (np.array([4001., 4006., 4008., 4010.]), [1, 1, 0, 1]),
        (np.array([3999., 4003., 4007., 4009.]), [1, 1, 1, 1]),
        (np.array([4002., 4006., 4010.]), [1, 1, 1]),
        (np.array([4001., 4002., 4009., 4012.]), [1, 1, 1, 1]),
    ]
    masks, have = shared_spectral_masks(spectra, groups, (4000., 4014.))
    assert have.shape == (5, 3)
    for i, ((w, m), mask) in enumerate(zip(spectra, masks)):
        assert not np.any(mask & ~np.asarray(m, dtype=bool))
        shared = np.unique(np.floor((w[mask] - 4000.) / 4.))
        np.testing.assert_array_equal(shared, [0, 2] if groups[i] == 0 else [0, 1])
    assert masks[0].sum() == 3
    assert masks[2].sum() == 2


def test_feature_matching_maximises_number_before_distance():
    from src.chronometer import match_feature_coverage

    # Choosing the closest neighbour for row 0 first would strand row 1.
    z = [.800, .809, .801, .791, .820, .820, .820, .820]
    sigma = [200., 200., 200., 200., 200., 280., 200., 200.]
    sn = [20., 20., 20., 20., 20., 20., 30., 20.]
    covered = [False, False, True, True, False, True, True, True]
    low, high = match_feature_coverage(z, sigma, sn, covered)
    np.testing.assert_array_equal(low, [0, 1, 4])
    np.testing.assert_array_equal(high, [3, 2, 7])
    low, high = match_feature_coverage(z[:-1], sigma[:-1], sn[:-1], covered[:-1])
    np.testing.assert_array_equal(low, [0, 1])
    np.testing.assert_array_equal(high, [3, 2])


def test_paired_gradient_fits_intercepts_and_preserves_resampled_differences():
    from src.chronometer import redshift_pairs

    x = -np.log1p([.33, .35, .14, .22, .47, .28, .13])
    group = redshift_pairs(-x)
    offset = np.array([3., 8., 5.])[group]
    y = offset + 9.5 * x + np.array([.2, -.1, 0., .1, .1, 0., -.3])
    fit = within_group_gradient(x, np.column_stack([y, y + x, offset]), group, draws=500)
    design = np.column_stack([x, np.eye(3)[group]])
    assert fit.shape == (501, 3)
    assert fit[0, 0] == pytest.approx(np.linalg.lstsq(design, y, rcond=None)[0][0])
    assert np.ptp(fit[:, 0]) > 0.
    np.testing.assert_allclose(fit[:, 1] - fit[:, 0], 1., atol=1.e-12)
    np.testing.assert_allclose(fit[:, 2], 0., atol=1.e-12)


def test_single_population_profile_eliminates_gas_and_continuum():
    from src.chronometer import single_population_profile

    wave = np.linspace(3800., 5700., 761)
    u = (wave - wave.mean()) / (np.ptp(wave) / 2)
    centers = np.arange(4000., 5550., 270.)
    features = np.exp(-.5 * ((wave[:, None] - centers) / 14.)**2)
    lines = np.exp(-.5 * ((wave[:, None] - [3900., 4210., 5040.]) / 4.)**2)
    gradient = features / np.array([-70., -4., -3., -4., -7., -1800.])

    def predictor(x):
        return 1. + gradient @ x, gradient

    truth = np.array([6.3, -.15, .23, .18, .32, 233.])
    continuum = 3. + .7 * u - .2 * u**2
    y = predictor(truth)[0] * continuum + lines @ [.14, 0., .22]
    keep = np.abs(wave - 4530.) > 4.
    y[~keep] = np.nan
    errors = .02 * (1. + .2 * u)
    for factor in (1., 3.4):
        profiles = single_population_profile(
            wave, y, factor * errors, keep, lines, predictor, 15., 250., order=2,
        )
        for row in profiles:
            assert row["chi2_per_pixel"] < 1.e-12
            assert row["status"] > 0 and row["min_continuum"] > 0.
            np.testing.assert_allclose(row["parameters"], truth, rtol=1.e-6)

    # Fix the input iron alone or the full composition, independent of start.
    for fixed in [dict(feh=-.15), dict(afe=.23, nfe=.32, feh=-.15, cfe=.18)]:
        result = single_population_profile(
            wave, y, errors, keep, lines, predictor, 15., 250., order=2, fixed_abundances=fixed,
        )
        for row in result:
            np.testing.assert_allclose(row["parameters"], truth, rtol=1.e-6)
            assert row["parameters"][1] == -.15
            assert row["chi2_per_pixel"] < 1.e-12

    # A negative line cannot be fitted away by the non-negative gas model.
    biased = single_population_profile(
        wave, y - lines[:, 1] * .5, errors, keep, lines, predictor, 15., 250., order=2,
    )
    assert biased[0]["chi2_per_pixel"] > 1.

    # A new normalization on the red side of the break and a fixed C/N pair.
    truth[3:5] = 0.
    continuum[wave >= 4800.] *= 1.7
    y = predictor(truth)[0] * continuum + lines @ [.14, 0., .22]
    segmented = single_population_profile(
        wave, y, errors, keep, lines, predictor, 15., 250., order=2,
        fixed_cn=True, continuum_breaks=(4800.,),
    )
    np.testing.assert_allclose(segmented[0]["parameters"], truth, rtol=1.e-6)
    assert segmented[0]["chi2_per_pixel"] < 1.e-12

    def with_recent_mass(x):
        young = 1. - .25 * np.exp(-.5 * ((wave - 5640.) / 25.)**2)
        old, jac = predictor(x[:6])
        return old + x[6] * (young - old), np.column_stack([(1. - x[6]) * jac, young - old])

    mixture = np.r_[truth, .005]
    blended = with_recent_mass(mixture)[0] * continuum + lines @ [.14, 0., .22]
    row = single_population_profile(
        wave, blended, errors, keep, lines, with_recent_mass, 15., 250., order=2,
        fixed_cn=True, continuum_breaks=(4800.,), recent=True,
    )[0]
    np.testing.assert_allclose(row["parameters"], mixture, rtol=1.e-6)
    assert row["age_gyr"] == pytest.approx(.995 * truth[0] + .005 * 1.00315)


def test_paired_window_response_reverses_a_known_iron_shift():
    age = np.array([2., 4., 7., 5.])
    feh = np.array([-.2, -.5, -.1, .05])
    change = np.array([.2, .1, -.3, 0.])
    shifted = age * 10.**(-.7 * change)
    response = window_age_iron_response(age, shifted, feh, feh + change)
    assert response == pytest.approx(-.7)
    assert window_age_iron_response(shifted, age, feh + change, feh) == pytest.approx(response)
    assert age_at_reference_iron_gyr(shifted, feh + change, feh, response) == pytest.approx(age)
    np.testing.assert_array_equal(age_at_reference_iron_gyr(age, feh, feh, response), age)


def test_window_response_uses_no_intercept_and_pairs_on_last_axis():
    a = np.ones((2, 3))
    b = np.array([[2., 3., 4.], [5., 6., 7.]])
    fe = np.array([[.1, -.2, 0.], [0., 0., 0.]])
    k = window_age_iron_response(a, b, 0., fe)
    assert k[0] == pytest.approx((.1 * np.log10(2.) - .2 * np.log10(3.)) / .05)
    assert np.isnan(k[1])
    np.testing.assert_allclose(window_age_iron_response(a * 1.e9, b * 1.e9, 0., fe), k)


def test_window_response_pairs_catalogue_columns_by_position():
    import pandas as pd

    ages = pd.Series([2., 3.], index=[3, 4])
    new = pd.Series([4., 6.], index=[9, 5])
    fe = pd.Series([.2, .2], index=[3, 4])
    response = window_age_iron_response(ages, new, fe, fe - .1)
    assert response == pytest.approx(-10 * np.log10(2.))
    predicted = age_at_reference_iron_gyr(ages, fe, .1, response)
    np.testing.assert_allclose(predicted, new)


def test_response_projection_removes_gas_and_error_scale():
    wave = np.arange(3800.5, 3900.5)
    star = 1.0 - 0.1 * np.exp(-0.5 * ((wave - 3880) / 3)**2)
    line = np.exp(-0.5 * ((wave - 3810) / 2)**2)
    out_of_range = np.exp(-0.5 * ((wave - 3899) / 0.5)**2)
    gas = np.column_stack([line, out_of_range])
    continuum = 1.03 + 0.03 * (wave - 3850) / 50
    model = continuum * star + 0.2 * line
    # Stellar responses pass through the polynomial. Emission is additive.
    grad = np.column_stack([star, line / continuum, np.sin(wave)])
    mask = wave < 3894
    error = np.linspace(0.1, 0.2, len(wave))
    args = mask, star, grad, gas, np.arange(3800, 3901, 5)
    result = project_spectral_response(wave, model, error, *args, order=1)
    assert result.shape == (20, 5)
    np.testing.assert_allclose(result[:, 1:4], 0, atol=1e-12)
    np.testing.assert_array_equal(result[-1], 0)
    assert np.std(result[:, 4]) > 0.05
    scaled = project_spectral_response(wave, 3 * model, 5 * error, *args, order=1)
    np.testing.assert_allclose(result, scaled, atol=1e-12)


def test_mixture_slope_includes_changes_in_both_the_main_age_and_recent_fraction():
    f, burst, young = .005, 9., (.0063 + 2.) / 2
    rates = np.zeros((3, 9))
    rates[:, 0] = [15., 10., 0.]
    rates[:, 7] = [0., -.02, .01]
    rates[:, 8] = 300.  # nuisance residual amplitude

    def mean(x):
        fraction = f + rates[:, 7] * x
        return (1 - fraction) * (burst + rates[:, 0] * x) + fraction * young

    expected = (mean(.01) - mean(-.01)) / .02
    np.testing.assert_allclose(mixture_age_gradient(rates, mean(0), f), expected)
    np.testing.assert_array_equal(mixture_age_gradient(rates[:, :7], burst, 0.), rates[:, 0])


def test_spectrograph_join_removes_level_and_tilt_in_data_and_trials():
    wave = np.arange(5300., 6100.)
    star = 1. - .25 * np.exp(-.5 * ((wave - 5650.) / 4.) ** 2)
    line = np.exp(-.5 * ((wave - 5730.) / 3.) ** 2)
    arms = 1. + .08 * (wave >= 5700) - .0003 * np.maximum(wave - 5700, 0.)
    counts = star * arms + .2 * line
    args = (wave, counts, np.ones_like(star), wave != 5577., star, (star * arms)[:, None],
            line[:, None], np.arange(5300., 6101., 4.))
    fit = project_spectral_response(*args, trials=[counts], arm_join=5700.)
    np.testing.assert_allclose(fit[:, [1, 3]], 0., atol=1.e-11)
    assert abs(project_spectral_response(*args)[:, 1]).max() > .03
    np.testing.assert_array_equal(project_spectral_response(*args, arm_join=6500.), project_spectral_response(*args))


def test_forward_spectra_project_on_observed_scale_after_binning():
    wave = np.arange(3800.5, 3901.)
    mask = (wave < 3840.) | (wave > 3849.)
    error = np.linspace(.1, .25, len(wave))
    star = 1. - .17 * np.exp(-.5 * ((wave - 3880.) / 3.)**2)
    gas = np.exp(-.5 * ((wave - 3810.) / 2.)**2)[:, None]
    edges = np.arange(3805., 3900., 5.)
    args = error, mask, star, np.sin(wave)[:, None], gas, edges
    observed = (1. + .2 * np.cos(wave)) * star * 2.
    variant = star + .1 * np.sin(wave)
    trials = [star, variant, variant * 4. + gas[:, 0]]
    result = project_spectral_response(wave, observed, *args, order=2, trials=trials)
    np.testing.assert_allclose(result[:, :3], project_spectral_response(wave, observed, *args, order=2))
    np.testing.assert_allclose(result[:, 3], 0., atol=1.e-12)
    direct = project_spectral_response(wave, variant, *args, order=2)
    for col in (4, 5):
        np.testing.assert_allclose(result[:, col] * direct[:, 0], direct[:, 1] * result[:, 0], atol=1.e-12)
    np.testing.assert_array_equal(result[7], 0.)


def test_many_matched_spectra_give_same_gradients_with_a_constant_predictor():
    rng = np.random.default_rng(428)
    n = 155
    x = rng.normal(size=n)
    groups = rng.permutation(np.arange(n) // 3)
    spectra = rng.normal(size=(n, 17, 6))
    spectra[rng.random((n, 17)) < .25] = 0.
    spectra[:, 3, :] = 0.
    kwargs = dict(groups=groups, draws=99, seed=713)
    # A constant dispersion adds no information to the separate group intercepts.
    actual = differential_spectral_gradient(x, spectra, **kwargs)
    expected = differential_spectral_gradient(x, spectra, dispersion=np.full(n, 280.), **kwargs)
    np.testing.assert_allclose(actual, expected, atol=1.e-11, rtol=1.e-11)


def test_nonlinear_clock_profiles_composition_and_brackets_the_best_slope():
    rng = np.random.default_rng(115)
    groups = np.repeat(np.arange(30), 2)
    x = -np.log1p(np.linspace(.05, .35, len(groups)))[rng.permutation(len(groups))]
    dx = (x - x.mean())[:, None]
    sigma = rng.uniform(250., 320., len(x))
    signal = rng.uniform(.7, 1.3, (len(x), 20))
    baseline = signal * (rng.normal(size=(30, 20))[groups]
                         + np.log10(sigma[:, None]) * rng.normal(size=20))
    linear, cubic, chemistry = rng.normal(size=(3, *signal.shape))
    grid = np.array([-4., 0., 7., 12., 16.])
    curves = [linear * (b * dx) + cubic * (b * dx)**3 for b in grid]
    obs = baseline + .8 * curves[2] + .2 * curves[3] - .3 * chemistry * dx
    # The local derivative alone cannot describe a finite change in age.
    data = np.stack([signal, obs, linear, chemistry, *curves], axis=-1)
    data[groups < 10, :3] = 0.
    data[:, 6] = 0.
    options = dict(dispersion=sigma, groups=groups, draws=75, seed=20261213)
    result = nonlinear_spectral_gradient(x, data, grid, **options)
    np.testing.assert_allclose(result, np.tile([8., -.3], (76, 1)), atol=1.e-9)
    data[:, :, 2] *= 100.
    np.testing.assert_allclose(nonlinear_spectral_gradient(x, data, grid, **options), result)


def test_repeat_observations_keep_distinct_intercepts_under_plate_resampling():
    # Pairs 0 and 1 share a plate. They must always enter a resample together.
    x = np.tile([-1., 1.], 4)
    group = np.repeat(np.arange(4), 2)
    blocks = np.array([0, 0, 1, 2])[group]
    signal = np.ones((8, 3))
    slopes = np.array([1., 3., -1., 0.])
    data = np.stack([signal, signal * (100. * group + slopes[group] * x)[:, None], signal], axis=-1)
    options = dict(groups=group, clusters=blocks, draws=30, seed=32)
    indices = np.random.default_rng(32).integers(3, size=(30, 3))
    expected = np.array([4., -1., 0.])[indices].sum(axis=1) / (3 + (indices == 0).sum(axis=1))
    expected = np.r_[slopes.mean(), expected]
    np.testing.assert_allclose(differential_spectral_gradient(x, data, **options)[:, 0], expected, atol=1e-12)
    # An extra nuisance has a different shape across cells.
    grid = np.arange(-2., 4.)
    curves = signal[..., None] * x[:, None, None] * grid
    finite = np.concatenate([data, (signal * np.arange(3))[..., None], curves], axis=-1)
    np.testing.assert_allclose(nonlinear_spectral_gradient(x, finite, grid, **options)[:, 0], expected, atol=1e-12)


def test_overlapping_samples_resample_the_same_connected_components():
    # The catalogues share components 3, 4 and 5, and have different private ones.
    draws = np.random.default_rng(8).integers(8, size=(20, 8))
    for ids in [np.arange(6), np.arange(3, 8)]:
        slopes = np.linspace(-1., 1., 8)
        x = np.tile([-1., 1.], len(ids))
        cluster = np.repeat(ids, 2)
        col = np.ones((len(x), 4))
        data = np.stack([col, col * (x * slopes[cluster])[:, None], col, col * np.arange(4),
                         col * (-2 * x[:, None]), col * (2 * x[:, None])], axis=-1)
        answer = nonlinear_spectral_gradient(x, data, [-2., 2.], groups=cluster, clusters=cluster,
                                             cluster_count=8, draws=20, seed=8)
        expected = [slopes[ids].mean()] + [slopes[row[np.isin(row, ids)]].mean() for row in draws]
        np.testing.assert_allclose(answer[:, 0], expected, atol=1e-12)


def test_curved_time_has_unit_slope_on_the_actual_groups():
    from astropy.cosmology import Flatw0waCDM, Planck18

    z = np.array([1.5, 1.7, 2.4, 2.9, 3.0, 3.2, 4.6])
    groups = np.array([0, 1, 2, 2, 2, 1, 0])
    x = -np.log1p(z)
    for cosmo in [Planck18, Flatw0waCDM(H0=68., Om0=.31, w0=-.9, wa=.3)]:
        curve, predicted = model_time_coordinate(z, cosmo, groups)
        age = cosmo.age(z).value
        np.testing.assert_allclose(curve.mean(), 0., atol=1.e-14)
        np.testing.assert_allclose(curve * predicted, age - age.mean(), atol=1.e-8)
        trial = np.column_stack([age, 2.25 + 2.1 * curve])
        np.testing.assert_allclose(within_group_gradient(x, trial, groups)[0], [predicted, 2.1])


def test_abundance_slopes_enforce_both_ends_of_asymmetric_interval():
    x = np.array([4., 5., 9.])
    ref = [0., .3, 250.]
    lower, upper = [-.3, -.2, 50.], [1., .6, 600.]
    lo, hi = gradient_bounds(x, ref, lower, upper)
    np.testing.assert_allclose(lo, [-.1, -.15, -200./3.])
    np.testing.assert_allclose(hi, [.15, .1, 100.])
    for slope in (lo, hi):
        values = ref + (x - x.mean())[:, None] * slope
        assert np.all(values >= np.asarray(lower) - 1.e-12)
        assert np.all(values <= np.asarray(upper) + 1.e-12)


def test_composition_limit_changes_best_age_segment_in_each_group_draw():
    groups = np.repeat(np.arange(5), 2)
    x = np.tile([-1., 1.], 5)
    signal = np.ones((len(x), 3))
    obs = x[:, None] * [3.5, .25, -4.]
    age = signal * [1., 1., 0.]
    nitrogen = signal * [1., 0., 0.]
    velocity = signal * [0., 0., 1.]
    grid = np.arange(4.)
    trials = [b * x[:, None] * age for b in grid]
    data = np.stack([signal, obs, age, nitrogen, velocity, *trials], axis=-1)
    np.testing.assert_allclose(nonlinear_spectral_gradient(x, data, grid)[0], [.25, 3.25, -4.])
    # With the first nuisance slope at +0.5, the two age estimates are 3 and .25.
    bounds = ([-.5, -np.inf], [.5, np.inf])
    result = nonlinear_spectral_gradient(x, data, grid, nuisance_bounds=bounds, groups=groups, draws=40)
    np.testing.assert_allclose(result, np.tile([1.625, .5, -4.], (41, 1)))
    free = ([-np.inf] * 2, [np.inf] * 2)
    np.testing.assert_allclose(nonlinear_spectral_gradient(x, data, grid, nuisance_bounds=free)[0],
                               [.25, 3.25, -4.])


def test_nonlinear_clock_respects_grid_endpoints_without_other_gradients():
    x = np.linspace(-1., 1., 40)
    grid = np.array([-2., 0., 2.])
    signal = np.ones((len(x), 2))
    trials = [signal * (x * b)[:, None] for b in grid]
    for truth in (-3., -.4, 0., 1.3, 4.):
        data = np.stack([signal, signal * x[:, None] * truth, signal, *trials], axis=-1)
        fitted = nonlinear_spectral_gradient(x, data, grid, draws=10)
        np.testing.assert_allclose(fitted, np.clip(truth, grid.min(), grid.max()), atol=1.e-11)


def test_spectral_clock_separates_age_chemistry_and_selection():
    rng = np.random.default_rng(13)
    x = -np.log1p(np.linspace(0.1, 0.4, 35))
    sigma = 200 + 100 * (x - x.mean()) + rng.normal(0, 15, len(x))
    signal = rng.uniform(0.8, 1.2, (len(x), 15))
    response = rng.normal(size=(*signal.shape, 2))
    # A wavelength-dependent residual and a dispersion trend are common to the sample.
    residual = signal * (rng.normal(size=15) + np.log10(sigma[:, None]) * rng.normal(size=15))
    truth = np.array([11.5, -0.32])
    residual += (x - x.mean())[:, None] * (response @ truth)
    spectra = np.concatenate([signal[:, :, None], residual[:, :, None], response], axis=2)
    spectra[:10, :4] = 0
    spectra[-10:, -4:] = 0
    spectra[:, 7] = 0
    estimate = differential_spectral_gradient(x, spectra, dispersion=sigma, draws=8)
    np.testing.assert_allclose(estimate, np.tile(truth, (9, 1)), atol=1e-10)
    again = differential_spectral_gradient(x + 5, spectra, dispersion=sigma)
    np.testing.assert_allclose(again[0], truth, atol=1e-10)


def test_grouped_spectra_project_offsets_and_resample_intact_groups():
    rng = np.random.default_rng(1207)
    group = np.repeat(np.arange(17), [2] * 16 + [3])
    x = rng.normal(size=len(group))
    signal = rng.uniform(.5, 1.5, (len(x), 13))
    response = rng.normal(size=(*signal.shape, 2))
    sigma = rng.uniform(175., 320., len(x))
    residual = signal * (rng.normal(size=(17, 13))[group]
                         + np.log10(sigma[:, None]) * rng.normal(size=13))
    truth = np.array([7.4, .23])
    residual += (x - x.mean())[:, None] * (response @ truth)
    spectra = np.concatenate([signal[:, :, None], residual[:, :, None], response], axis=2)
    spectra[group < 3, :2] = 0.
    spectra[:, 7] = 0.
    estimate = differential_spectral_gradient(x, spectra, dispersion=sigma, groups=group, draws=12)
    np.testing.assert_allclose(estimate, np.tile(truth, (13, 1)), atol=1.e-10)

    # For identical response and signal columns this is the paired age slope.
    age = 6. + 2. * x + rng.normal(size=len(x))
    data = np.stack([np.ones_like(age), age, np.ones_like(age)], axis=-1)[:, None, :]
    expected = within_group_gradient(x, age[:, None], group, draws=30)
    actual = differential_spectral_gradient(x, data, groups=group, draws=30)
    np.testing.assert_allclose(actual, expected, atol=1.e-12)


def test_spectral_clock_matches_direct_joint_projection_of_dispersion_and_aperture():
    rng = np.random.default_rng(207)
    groups = np.repeat(np.arange(21), 2)
    x = rng.normal(size=len(groups))
    sigma = rng.uniform(240., 340., len(x))
    fraction = .3 + .04 * x + .3 * np.log10(sigma / 300.) + rng.normal(0., .02, len(x))
    original = fraction.copy()
    signal = rng.uniform(.4, 1.6, (len(x), 17))
    signal[groups < 3, :4] = 0.
    signal[:, 7] = 0.
    response = rng.normal(size=(*signal.shape, 2)) * signal[:, :, None]
    residual = signal * (rng.normal(size=(21, 17))[groups] + np.log10(sigma[:, None]) * rng.normal(size=17)
                         + fraction[:, None] * rng.normal(size=17) + rng.normal(size=signal.shape))
    data = np.concatenate([signal[:, :, None], residual[:, :, None], response], axis=2)
    design = np.column_stack([np.eye(21)[groups], np.log10(sigma), fraction])
    scores = []
    for j, col in enumerate(signal.T):
        nuisance = design * col[:, None]
        direction = x * col
        direction -= nuisance @ np.linalg.lstsq(nuisance, direction, rcond=None)[0]
        if np.linalg.norm(direction) == 0.:
            continue
        direction /= np.linalg.norm(direction)
        scores.append(direction @ np.column_stack([residual[:, j], response[:, j] * (x - x.mean())[:, None]]))
    scores = np.array(scores)
    expected = np.linalg.lstsq(scores[:, 1:], scores[:, 0], rcond=None)[0]
    options = dict(groups=groups, dispersion=sigma, draws=20)
    actual = differential_spectral_gradient(x, data, aperture=fraction, **options)
    np.testing.assert_allclose(actual[0], expected, atol=1.e-10)
    np.testing.assert_array_equal(fraction, original)
    redundant = differential_spectral_gradient(x, data, aperture=np.log10(sigma), **options)
    np.testing.assert_allclose(redundant, differential_spectral_gradient(x, data, **options), atol=1.e-10)


def test_spectral_clock_recovers_zero_with_fixed_template_residual():
    wave = np.linspace(0, 1, 10)
    x = np.linspace(-0.5, 0.6, 12)
    signal = np.ones((len(x), len(wave)))
    spectra = np.stack([signal, signal * np.sin(wave), signal * wave], axis=2)
    spectra[5:, :3] = 0
    value = differential_spectral_gradient(x, spectra, draws=10)
    np.testing.assert_allclose(value, 0, atol=1e-12)


def test_age_shift_from_two_exact_discrete_posteriors():
    # Ages 2, 8 Gyr. Equal odds become 3:1 in favour of the older age.
    ages_a = np.array([2, 8])
    ages_b = np.array([2, 8, 8, 8])
    # Likelihood terms have opposite signs. The second is twice the first in magnitude.
    a = np.log(3) * np.array([[0, 0], [-1, 2]])
    b = a[[0, 1, 1, 1]]
    parts = age_change_by_likelihood_term_gyr(ages_a, ages_b, a, b)
    np.testing.assert_allclose(parts, [-1.5, 3.0])
    assert parts.sum() == pytest.approx(ages_b.mean() - ages_a.mean())
    reverse = age_change_by_likelihood_term_gyr(ages_b, ages_a, -b, -a)
    np.testing.assert_allclose(reverse, -parts)
    offset = np.array([10.0, -50.0])
    np.testing.assert_allclose(
        age_change_by_likelihood_term_gyr(ages_a, ages_b, a + offset, b + offset), parts
    )


def test_cancelling_likelihood_terms_at_equal_odds():
    ages = np.array([1.0, 5.0])
    terms = np.array([[0, 0], [1, -1]])
    parts = age_change_by_likelihood_term_gyr(ages, ages, terms, terms)
    np.testing.assert_allclose(parts, [1, -1])
    exact = age_change_by_likelihood_term_gyr([1.0], [5.0], [[0]], [[1e4]])
    np.testing.assert_allclose(exact, [4.0])


def test_minimum_central_duration_at_a_median_and_at_a_bin_edge():
    e = np.array([0., 1., 3., 6.])
    assert minimum_central_duration_gyr(e, .49) is None
    assert minimum_central_duration_gyr(e, 4.51) is None
    assert minimum_central_duration_gyr(e, .5) == pytest.approx(.6)
    assert minimum_central_duration_gyr(e, 4.5) == pytest.approx(1.8)
    assert minimum_central_duration_gyr(e, 2., fraction=.8) == pytest.approx(1.6)
    # Half of the mass in each bin touching the median. Use 60% of each bin.
    assert minimum_central_duration_gyr(e, 3.) == pytest.approx(3.)
    assert minimum_central_duration_gyr(e * 2., 6.) == pytest.approx(6.)


def test_minimum_central_duration_for_deepdive_106():
    edges = np.r_[0., .03000544, np.geomspace(.1, 4.25, 12), 5.]
    median = .385859
    minimum = minimum_central_duration_gyr(edges, median)
    assert minimum == pytest.approx(.161919, abs=2.e-6)
    # Independently invert the cumulative mass of the extremal history.
    j = np.searchsorted(edges, median) - 1
    centre_mass = .5 * (edges[j + 1] - edges[j]) / (median - edges[j])
    t20, t50, t80 = np.interp([.2, .5, .8], [0., centre_mass, 1.], edges[j:j + 3])
    assert t50 == pytest.approx(median)
    assert t80 - t20 == pytest.approx(minimum)
    fine = np.r_[0., .03000544, np.linspace(.1, 5., 50)]
    assert minimum_central_duration_gyr(fine, median) < .130 < minimum


def test_mass_interval_age_limit_and_units():
    # A window that covers 80% of the oldest bin permits all the mass there.
    edges = np.array([0., 1., 6.])
    assert mass_interval_age_limit_gyr(edges, 4.) == pytest.approx(3.5)
    assert mass_interval_age_limit_gyr(edges, .7) is None
    # At one Gyr, the maximum uses 80% in the first bin and 20% in the last.
    bound = .8 * .5 + .2 * 3.5
    assert mass_interval_age_limit_gyr(edges, 1.) == pytest.approx(bound)
    assert mass_interval_age_limit_gyr(edges * 2., 2.) == pytest.approx(2. * bound)
    assert mass_interval_age_limit_gyr(edges, 1., .2) == pytest.approx(3.5)


def test_short_burst_age_limit_on_the_fixed_grid():
    edges = np.r_[0., 10.**(7.4772 - 9), np.geomspace(.1, 12.75, 12), 15.]
    assert len(edges) == 15
    limit = mass_interval_age_limit_gyr(edges, .4)
    assert limit == pytest.approx(.8 * np.mean(edges[6:8]) + .2 * 13.875)
    assert limit == pytest.approx(3.37052, abs=1.e-5)

def test_gradient_accepts_paired_samples_and_a_flat_clock():
    z = np.array([0.06, 0.10, 0.12, 0.21, 0.29])
    ages = np.stack([np.full_like(z, 4.5), 11 - 12 * np.log1p(z)])
    np.testing.assert_allclose(age_gradient_gyr(z, ages), [0.0, 12.0], atol=1e-12)
    indices = np.array([[4, 2, 4, 3], [0, 1, 3, 1]])
    np.testing.assert_allclose(age_gradient_gyr(z[indices], (ages[1] - ages[0])[indices]), 12.0)
    assert np.isnan(age_gradient_gyr([0.2] * 3, [3.0, 3.5, 4.0]))


def test_model_gradient_for_constant_expansion_and_w0wa():
    from astropy import units as u
    from astropy.cosmology import FlatLambdaCDM, Flatw0waCDM
    from scipy.integrate import quad

    z = np.array([1.51, 3.4, 2.25, 2.41, 4.62])
    constant = FlatLambdaCDM(H0=70, Om0=0.0)
    assert model_gradient_gyr(z, constant) == pytest.approx(GYR_INV_TO_KM_S_MPC / 70)
    trial = Flatw0waCDM(H0=71, Om0=0.28, w0=-0.9, wa=0.3)

    def integrand(x):
        return (1 / trial.H(x)).to_value(u.Gyr) / (1 + x)

    elapsed = [quad(integrand, zi, z.max())[0] for zi in z]
    expected = np.polyfit(-np.log1p(z), elapsed, 1)[0]
    assert model_gradient_gyr(z, trial) == pytest.approx(expected, rel=1e-10)


def test_gyr_inverse_conversion_matches_astronomy_value():
    assert GYR_INV_TO_KM_S_MPC == pytest.approx(977.79222168)


def test_borghi_lower_sigma_bins_one_and_three():
    z_eff, hubble = hubble_from_age_difference(
        z_low=0.666,
        z_high=0.780,
        age_low_z_gyr=3.0,
        age_high_z_gyr=2.486,
    )

    assert z_eff == pytest.approx(0.723)
    # The paper's unrounded medians give 126.3; its rounded deltas give 125.9.
    assert hubble == pytest.approx(126.3, abs=0.5)


def test_constant_age_offset_does_not_change_hubble():
    _, baseline = hubble_from_age_difference(0.65, 0.80, 4.0, 3.0)
    _, shifted = hubble_from_age_difference(0.65, 0.80, 6.5, 5.5)

    assert shifted == pytest.approx(baseline)


def test_flat_age_relation_is_undefined():
    with pytest.raises(ValueError, match="age difference"):
        hubble_from_age_difference(0.65, 0.80, 4.0, 4.0)


def test_increasing_age_with_redshift_gives_negative_hubble():
    _, hubble = hubble_from_age_difference(0.65, 0.80, 3.0, 4.0)

    assert hubble < 0


def test_age_error_propagation_and_inverse_variance_combination():
    sigma = hubble_uncertainty_from_age_errors(100.0, -1.0, 0.3, 0.4)
    combined, combined_error = inverse_variance_combine(
        np.array([90.0, 110.0]), np.array([10.0, 10.0])
    )

    assert sigma == pytest.approx(50.0)
    assert combined == pytest.approx(100.0)
    assert combined_error == pytest.approx(10.0 / np.sqrt(2.0))


def test_common_age_slope_ignores_group_intercept_offsets():
    redshift = np.array([0.60, 0.70, 0.80, 0.90] * 2)
    groups = np.array(["low"] * 4 + ["high"] * 4)
    age = -4.0 * redshift + np.where(groups == "low", 6.0, 9.0)

    slope, slope_error = fit_common_age_slope(redshift, age, groups)

    assert slope == pytest.approx(-4.0)
    assert slope_error == pytest.approx(0.0, abs=1e-12)


def test_common_age_slope_handles_negative_zero_and_mixed_intercepts():
    redshift = np.array([0.60, 0.75, 0.90] * 3)
    groups = np.repeat(["negative", "zero", "positive"], 3)
    intercept = {"negative": -2.0, "zero": 0.0, "positive": 4.0}
    age = np.array([-2.5 * z + intercept[group] for z, group in zip(redshift, groups)])

    slope, _ = fit_common_age_slope(redshift, age, groups)

    assert slope == pytest.approx(-2.5)


def test_hubble_from_age_slope_units_and_sign():
    hubble = hubble_from_age_slope(0.75, -5.0)

    assert hubble == pytest.approx(GYR_INV_TO_KM_S_MPC / (1.75 * 5.0))
    assert hubble > 0


def test_zero_age_slope_is_undefined():
    with pytest.raises(ValueError, match="age slope"):
        hubble_from_age_slope(0.75, 0.0)


def test_notebook_preserves_full_uncertainty_and_no_separate_pngs():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])

    assert "N_BOOTSTRAP = 10_000" in source
    assert "size=len(galaxies)" in source
    assert "np.median(posterior_ages[sampled])" in source
    assert "np.mean(bootstrap_joint_h > 0)" in source
    assert "analysis_choice_spread_km_s_Mpc" in source
    assert 'combine_as_total_uncertainty\"] = False' in source
    assert "fit_common_age_slope" in source
    assert "formation_time_planck18_gyr" in source
    assert "leave_one_out" in source
    assert 'cosmology_independent\"] = False' in source
    assert ".savefig(" not in source
    assert "plt.show()" in source


def test_executed_audit_summary_has_expected_cohorts_and_finite_draws():
    with h5py.File(SUMMARY_PATH, "r") as summary:
        assert summary.attrs["schema_version"] == 2
        assert summary.attrs["random_seed"] == 20260901
        cohort_group = summary["cohorts/summary"]
        cohort_names = [value.decode() for value in cohort_group["cohort"][:]]
        cohort_counts = dict(zip(cohort_names, cohort_group["n"][:]))
        assert cohort_counts == {
            "Borghi full": 140,
            "Borghi overlap": 68,
            "Ceridwen overlap": 68,
            "Ceridwen full": 164,
        }
        borghi_index = cohort_names.index("Borghi full")
        assert cohort_group["H_km_s_Mpc"][borghi_index] == pytest.approx(98.0, abs=1.0)
        assert cohort_group["sigma_H_km_s_Mpc"][borghi_index] == pytest.approx(31.4, abs=0.5)
        for cohort_name in [
            "borghi_full",
            "borghi_overlap",
            "ceridwen_overlap",
            "ceridwen_full",
        ]:
            assert np.all(np.isfinite(summary[f"regression/{cohort_name}/H_km_s_Mpc"][:]))
        assert len(summary["influence/top_five/object_id"]) == 5
        assert len(summary["diagnostics/by_bin/z_bin"]) == 8


@pytest.mark.parametrize("H0, Om0", [(60.0, 0.25), (67.66, 0.30966), (75.0, 0.40), (70.0, 0.30)])
def test_line_slope_at_effective_redshift_returns_hubble(H0, Om0):
    from astropy.cosmology import Planck18

    redshift = np.random.default_rng(20261116).uniform(0.6, 1.0, 194)
    z_eff = effective_redshift(redshift)["z_eff"]
    cosmo = Planck18.clone(H0=H0, Om0=Om0)
    slope = np.polyfit(redshift, cosmo.age(redshift).to("Gyr").value, 1)[0]

    assert hubble_from_age_slope(z_eff, slope) == pytest.approx(cosmo.H(z_eff).value, rel=0.005)


def test_conditional_clock_matches_direct_plate_bootstrap_and_preserves_units():
    rng = np.random.default_rng(88)
    plates = np.repeat(np.arange(21), 1 + np.arange(21) % 4)
    x, a, b, noise = rng.normal(size=(4, len(plates)))
    ages = 5. + 2. * x - 3. * a + b + noise
    outcomes = np.column_stack([ages, 3. + 8. * x + 5. * a])
    got = conditional_age_gradients(x, outcomes, [a, b], plates, draws=16, seed=9)
    counts = np.random.default_rng(9).multinomial(21, np.full(21, 1/21), size=16)
    design = np.column_stack([np.ones_like(x), x, a, b])
    for k, weights in enumerate(np.vstack([np.ones(21, int), counts])):
        sample = np.repeat(np.arange(len(plates)), weights[plates])
        want = np.linalg.lstsq(design[sample], outcomes[sample], rcond=None)[0][1]
        np.testing.assert_allclose(got[k], want, rtol=1.e-11)
    np.testing.assert_allclose(got[:, 1], 8.)
    simple = conditional_age_gradients(x, ages, [], plates)
    assert simple[0, 0] == pytest.approx(np.polyfit(x, ages, 1)[0])


def test_age_plane_recovers_coefficients_and_batches():
    rng = np.random.default_rng(20261117)
    redshift = rng.uniform(0.6, 1.0, 194)
    covariate = 2.3 + 0.4 * (redshift - 0.8) + rng.normal(0.0, 0.1, 194)
    age = 7.0 - 5.2 * redshift + 2.5 * covariate

    slope, coefficient = fit_age_plane(redshift, age, covariate)
    assert slope == pytest.approx(-5.2)
    assert coefficient == pytest.approx(2.5)
    # The plain line absorbs c * d(covariate)/dz.
    assert np.polyfit(redshift, age, 1)[0] > slope + 0.5

    indices = rng.integers(0, 194, size=(5, 194))
    noisy = age + rng.normal(0.0, 0.5, 194)
    batch_slope, batch_coefficient = fit_age_plane(redshift[indices], noisy[indices], covariate[indices])
    for row, draw in enumerate(indices):
        design = np.column_stack((np.ones(194), redshift[draw], covariate[draw]))
        expected = np.linalg.lstsq(design, noisy[draw], rcond=None)[0]
        assert batch_slope[row] == pytest.approx(expected[1])
        assert batch_coefficient[row] == pytest.approx(expected[2])

    keep = redshift > 0.7
    weighted = fit_age_plane(redshift, noisy, covariate, keep.astype(float))
    assert weighted == pytest.approx(fit_age_plane(redshift[keep], noisy[keep], covariate[keep]))


def test_binned_difference_hubble_on_parallel_linear_relations():
    rng = np.random.default_rng(20261117)
    redshift = rng.uniform(0.6, 1.0, 400)
    groups = rng.integers(0, 2, 400)
    slope = -5.0
    scatter = rng.normal(0.0, 0.01, 400)
    age = 7.0 + slope * redshift + 0.5 * groups + scatter
    edges = np.linspace(0.6, 1.0, 5)

    result = binned_difference_hubble(redshift, age, groups, edges)

    assert result["counts"].shape == (8,)
    assert result["counts"].sum() == 400
    assert result["pair_hubble"].shape == (4,)
    expected = [hubble_from_age_slope(z, slope) for z in result["pair_z_eff"]]
    assert result["pair_hubble"] == pytest.approx(expected, rel=0.02)
    assert result["hubble"] == pytest.approx(hubble_from_age_slope(result["z_eff"], slope), rel=0.02)
    assert np.all(result["pair_error"] > 0)
    assert result["error"] < result["pair_error"].min()
    # Without the group split, the 0.5 Gyr offset stays in the bin scatter, not in H.
    merged = binned_difference_hubble(redshift, age, np.zeros(400), edges)
    assert merged["pair_hubble"].shape == (2,)
    assert merged["error"] > result["error"]
