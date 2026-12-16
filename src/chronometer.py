"""Differential-age cosmic-chronometer calculations."""

from __future__ import annotations

import numpy as np
from astropy import units as u


GYR_INV_TO_KM_S_MPC = (1 / u.Gyr).to_value(u.km / u.s / u.Mpc)


def hubble_from_age_difference(
    z_low: float,
    z_high: float,
    age_low_z_gyr: float,
    age_high_z_gyr: float,
) -> tuple[float, float]:
    """Return effective redshift and H(z) from two population ages.

    For a positive expansion rate, the lower-redshift population is older.
    """
    z_eff = 0.5 * (z_low + z_high)
    delta_z = z_high - z_low
    delta_age_gyr = age_high_z_gyr - age_low_z_gyr
    if delta_z <= 0:
        raise ValueError("z_high must exceed z_low")
    if delta_age_gyr == 0:
        raise ValueError("the age difference must be non-zero")
    hubble = -GYR_INV_TO_KM_S_MPC * delta_z / (
        (1.0 + z_eff) * delta_age_gyr
    )
    return z_eff, float(hubble)


def hubble_uncertainty_from_age_errors(
    hubble: float,
    age_difference_gyr: float,
    age_error_low_gyr: float,
    age_error_high_gyr: float,
) -> float:
    """Propagate independent age errors while treating redshift as exact."""
    if age_difference_gyr == 0:
        raise ValueError("the age difference must be non-zero")
    age_difference_error = np.hypot(age_error_low_gyr, age_error_high_gyr)
    return float(abs(hubble) * age_difference_error / abs(age_difference_gyr))


def inverse_variance_combine(
    values: np.ndarray,
    errors: np.ndarray,
) -> tuple[float, float]:
    """Combine independent Gaussian estimates with inverse-variance weights."""
    values = np.asarray(values, dtype=float)
    errors = np.asarray(errors, dtype=float)
    if values.shape != errors.shape or values.ndim != 1:
        raise ValueError("values and errors must be matching one-dimensional arrays")
    if np.any(~np.isfinite(values)) or np.any(~np.isfinite(errors)):
        raise ValueError("values and errors must be finite")
    if np.any(errors <= 0):
        raise ValueError("errors must be positive")
    weights = errors**-2
    return float(np.sum(weights * values) / np.sum(weights)), float(
        np.sqrt(1.0 / np.sum(weights))
    )


def fit_common_age_slope(
    redshift: np.ndarray,
    age_gyr: np.ndarray,
    groups: np.ndarray,
) -> tuple[float, float]:
    """Fit one age-redshift slope with a separate intercept per group.

    The returned uncertainty is the ordinary least-squares standard error.
    """
    redshift = np.asarray(redshift, dtype=float)
    age_gyr = np.asarray(age_gyr, dtype=float)
    groups = np.asarray(groups)
    if redshift.ndim != 1 or age_gyr.shape != redshift.shape:
        raise ValueError("redshift and age_gyr must be matching one-dimensional arrays")
    if groups.shape != redshift.shape:
        raise ValueError("groups must match redshift")
    if np.any(~np.isfinite(redshift)) or np.any(~np.isfinite(age_gyr)):
        raise ValueError("redshift and age_gyr must be finite")

    _, group_codes = np.unique(groups, return_inverse=True)
    intercepts = np.eye(group_codes.max() + 1)[group_codes]
    design = np.column_stack((redshift, intercepts))
    if len(redshift) <= design.shape[1]:
        raise ValueError("the fit needs more rows than fitted coefficients")
    if np.linalg.matrix_rank(design) < design.shape[1]:
        raise ValueError("the slope and group intercepts are not identifiable")

    coefficients, _, _, _ = np.linalg.lstsq(design, age_gyr, rcond=None)
    residual = age_gyr - design @ coefficients
    residual_variance = np.sum(residual**2) / (len(redshift) - design.shape[1])
    covariance = residual_variance * np.linalg.inv(design.T @ design)
    return float(coefficients[0]), float(np.sqrt(covariance[0, 0]))


def hubble_from_age_slope(
    z_eff: float,
    age_slope_gyr_per_redshift: float,
) -> float:
    """Return H(z) for a fitted differential-age slope dt/dz."""
    if not np.isfinite(z_eff) or z_eff <= -1:
        raise ValueError("z_eff must be finite and exceed -1")
    if not np.isfinite(age_slope_gyr_per_redshift):
        raise ValueError("the age slope must be finite")
    if age_slope_gyr_per_redshift == 0:
        raise ValueError("the age slope must be non-zero")
    return float(
        -GYR_INV_TO_KM_S_MPC
        / ((1.0 + z_eff) * age_slope_gyr_per_redshift)
    )


def effective_redshift(
    redshift: np.ndarray,
    reference=None,
    H0: tuple[float, ...] = (60.0, 67.5, 75.0),
    Om0: tuple[float, ...] = (0.25, 0.325, 0.40),
) -> dict[str, float]:
    """Return the redshift at which a straight-line age slope equals dt/dz.

    z_eff is the z where the reference dt/dz = -1 / ((1 + z) H(z)) equals the
    least-squares slope of reference ages at ``redshift``. Then
    ``hubble_from_age_slope(z_eff, slope)`` is H(z_eff). The spread is the range
    of z_eff over flat clones of the reference on the H0 x Om0 grid.
    """
    from astropy.cosmology import Planck18
    from scipy.optimize import brentq

    reference = Planck18 if reference is None else reference
    redshift = np.asarray(redshift, dtype=float)

    def solve(cosmo):
        slope = np.polyfit(redshift, cosmo.age(redshift).to_value(u.Gyr), 1)[0]
        dt_dz = lambda z: -(1 / ((1 + z) * cosmo.H(z))).to_value(u.Gyr)
        return brentq(lambda z: dt_dz(z) - slope, redshift.min(), redshift.max(), xtol=1e-10)

    spread = [solve(reference.clone(H0=h, Om0=m)) for h in H0 for m in Om0]
    return dict(z_eff=float(solve(reference)), z_eff_min=float(min(spread)), z_eff_max=float(max(spread)))


def fit_age_plane(
    redshift: np.ndarray,
    age_gyr: np.ndarray,
    covariate: np.ndarray,
    weights: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Fit age = a + b * redshift + c * covariate by least squares.

    Return b (Gyr per unit redshift) and c (Gyr per unit covariate). The last
    axis holds the galaxies; leading axes hold independent fits. Weights
    multiply the squared residuals; a weight of zero removes a galaxy.
    """
    redshift, age_gyr, covariate, weights = np.broadcast_arrays(
        np.asarray(redshift, dtype=float),
        np.asarray(age_gyr, dtype=float),
        np.asarray(covariate, dtype=float),
        1.0 if weights is None else np.asarray(weights, dtype=float),
    )
    design = np.stack((np.ones_like(redshift), redshift, covariate), axis=-1)
    transposed = np.swapaxes(design * weights[..., None], -1, -2)
    coefficients = np.linalg.solve(transposed @ design, transposed @ age_gyr[..., None])
    return coefficients[..., 1, 0], coefficients[..., 2, 0]


def conditional_age_gradients(coordinate, ages, controls, plates, *, draws=0, seed=20261213):
    """Regress columns of ages on a common coordinate, intercept and selected controls.

    Row zero uses all objects. Each subsequent row samples whole spectroscopic
    plates with replacement. Every galaxy has unit weight within a plate.
    Use the same controls for the measured and predicted clocks.
    """
    x = np.asarray(coordinate, dtype=float)
    design = np.column_stack([np.ones_like(x), x, *controls])
    design[:, 1:] -= design[:, 1:].mean(axis=0)
    y = np.asarray(ages, dtype=float).reshape(len(x), -1)
    values = np.linalg.lstsq(design, y, rcond=None)[0][1]
    if not draws:
        return values[None, :]

    # Sum cross products by plate once, then resample all outcomes together.
    labels, index = np.unique(plates, return_inverse=True)
    n, m = len(labels), design.shape[1]
    cross = np.zeros((n, m, m + y.shape[1]))
    np.add.at(cross, index, design[:, :, None] * np.column_stack([design, y])[:, None, :])
    counts = np.random.default_rng(seed).multinomial(n, np.full(n, 1. / n), size=draws)
    out = (counts @ cross.reshape(n, -1)).reshape(draws, m, -1)
    estimates = np.linalg.solve(out[:, :, :m], out[:, :, m:])[:, 1, :]
    return np.vstack([values, estimates])


def binned_difference_hubble(
    redshift: np.ndarray,
    age_gyr: np.ndarray,
    groups: np.ndarray,
    redshift_edges: np.ndarray,
) -> dict[str, np.ndarray | float]:
    """Return H(z) from median ages in redshift bins, one relation per group.

    Each redshift bin of a group gives one point: the median redshift, the
    median age and the error MAD / sqrt(N). Each group compares its i-th and
    (i + N_z / 2)-th points. The H(z) values are averaged with
    inverse-variance weights (Borghi et al. 2022b, ApJL 928, L4, Sect. 3;
    Jiao et al. 2023, arXiv:2205.05701, Sect. 5.1 and 5.2).
    """
    redshift = np.asarray(redshift, dtype=float)
    age_gyr = np.asarray(age_gyr, dtype=float)
    groups = np.asarray(groups)
    redshift_edges = np.asarray(redshift_edges, dtype=float)
    n_bins = len(redshift_edges) - 1
    step = n_bins // 2
    bin_index = np.clip(np.searchsorted(redshift_edges, redshift, side="right") - 1, 0, n_bins - 1)

    counts, pair_z, pair_hubble, pair_error = [], [], [], []
    for group in np.unique(groups):
        z_point, age_point, age_error = [], [], []
        for index in range(n_bins):
            cell = (groups == group) & (bin_index == index)
            counts.append(int(cell.sum()))
            median_age = np.median(age_gyr[cell])
            z_point.append(np.median(redshift[cell]))
            age_point.append(median_age)
            age_error.append(np.median(np.abs(age_gyr[cell] - median_age)) / np.sqrt(cell.sum()))
        for low in range(n_bins - step):
            high = low + step
            z_eff, hubble = hubble_from_age_difference(
                z_point[low], z_point[high], age_point[low], age_point[high]
            )
            pair_z.append(z_eff)
            pair_hubble.append(hubble)
            pair_error.append(
                hubble_uncertainty_from_age_errors(
                    hubble, age_point[high] - age_point[low], age_error[low], age_error[high]
                )
            )

    pair_z, pair_hubble, pair_error = (np.array(v) for v in (pair_z, pair_hubble, pair_error))
    hubble, error = inverse_variance_combine(pair_hubble, pair_error)
    weights = pair_error**-2
    return {
        "z_eff": float(np.sum(weights * pair_z) / np.sum(weights)),
        "hubble": hubble,
        "error": error,
        "pair_z_eff": pair_z,
        "pair_hubble": pair_hubble,
        "pair_error": pair_error,
        "counts": np.array(counts),
    }


def age_gradient_gyr(redshift: np.ndarray, age_gyr: np.ndarray) -> np.ndarray:
    """Fit age = intercept + B log(a), with a = 1/(1+z), in one sample.

    B is a finite-interval measurement in Gyr. The last axis indexes galaxies.
    Leading axes can contain paired fits or bootstrap samples. A resample
    with no redshift baseline has an undefined gradient.
    """
    x, age = np.broadcast_arrays(-np.log1p(np.asarray(redshift, dtype=float)),
                                 np.asarray(age_gyr, dtype=float))
    x = x - x[..., :1]  # identical redshifts give an exact zero baseline
    x = x - x.mean(axis=-1, keepdims=True)
    y = age - age.mean(axis=-1, keepdims=True)
    with np.errstate(invalid="ignore"):
        return np.sum(x * y, axis=-1) / np.sum(x * x, axis=-1)


def matter_age_bound_gyr(redshift, omega_cb):
    """Maximum age in Gyr at fixed physical baryon and cold dark matter density.

    In a flat expanding model with other densities nonnegative, keeping only
    conserved matter gives H(z) >= H100 sqrt(omega_cb) (1+z)^(3/2).
    Integrate dz / [(1+z) H(z)] from the observed redshift to infinity.
    """
    return 2 * GYR_INV_TO_KM_S_MPC / (300 * np.sqrt(omega_cb) * (1 + np.asarray(redshift))**1.5)


def model_gradient_gyr(redshift: np.ndarray, cosmology) -> np.ndarray:
    """Predict B on exactly the observed redshifts for an Astropy cosmology.

    Subtracting lookback times cancels the common integral below min(z).
    The prediction assumes a constant mean formation time.
    """
    lookback = cosmology.lookback_time(redshift).to_value(u.Gyr)
    return age_gradient_gyr(redshift, -lookback)


def model_time_coordinate(redshift, cosmology, groups):
    """Return a centred time curve and the predicted within-group slope in Gyr.

    The curve has unit within-group gradient against -ln(1+z). A free
    amplitude multiplying it is therefore in the same units for every
    expansion history. The mean age of the stars remains independent.
    """
    x = -np.log1p(np.asarray(redshift, dtype=float))
    t = -cosmology.lookback_time(redshift).to_value(u.Gyr)
    prediction = within_group_gradient(x, t[:, None], groups)[0, 0]
    return (t - t.mean()) / prediction, prediction


def gradient_bounds(coordinate, reference, lower, upper):
    """Bound linear trends about a reference value at the sample mean.

    For each parameter require lower <= reference + slope * dx <= upper
    over the entire sample. The two extrema of dx suffice.
    """
    x = np.asarray(coordinate, dtype=float)
    left, right = x.min() - x.mean(), x.max() - x.mean()
    lo = np.asarray(lower) - reference
    hi = np.asarray(upper) - reference
    return np.maximum(lo / right, hi / left), np.minimum(hi / right, lo / left)


def window_age_iron_response(
    age_a_gyr: np.ndarray,
    age_b_gyr: np.ndarray,
    feh_a: np.ndarray,
    feh_b: np.ndarray,
) -> np.ndarray:
    """Regress paired changes in log10(age) on changes in [Fe/H] in dex.

    The last axis pairs two windows on each spectrum. There is no intercept,
    redshift or reference clock in the regression. Leading axes can contain
    bootstrap samples. A sample with no change in iron gives NaN.
    """
    delta = np.asarray(feh_b, dtype=float) - np.asarray(feh_a, dtype=float)
    log_ratio = np.log10(np.asarray(age_b_gyr, dtype=float) / np.asarray(age_a_gyr, dtype=float))
    power = np.sum(delta**2, axis=-1)
    return np.sum(delta * log_ratio, axis=-1) / np.where(power > 0, power, np.nan)


def age_at_reference_iron_gyr(
    age_gyr: np.ndarray,
    feh: np.ndarray,
    reference_feh: np.ndarray,
    response: np.ndarray,
) -> np.ndarray:
    """Project ages along a measured window response to a reference [Fe/H].

    Both iron abundances are in dex. The result is a scalar age diagnostic.
    The fitted spectrum, star formation history and abundances are unchanged.
    """
    shift = np.asarray(reference_feh, dtype=float) - np.asarray(feh, dtype=float)
    return np.asarray(age_gyr, dtype=float) * 10.0 ** (np.asarray(response) * shift)


def fractional_residuals(spectra, edges):
    """Mean (data − prediction)/prediction for each spectrum and rest-frame cell.

    Each spectrum contains rest wavelengths, its fitted-pixel mask, data and
    posterior median prediction in the same flux units. Cells are left closed.
    """
    edges = np.asarray(edges, dtype=float)
    residual = np.full((len(spectra), len(edges) - 1), np.nan)
    for row, (wave, mask, data, prediction) in zip(residual, spectra, strict=True):
        use = np.asarray(mask, dtype=bool) & (wave >= edges[0]) & (wave < edges[-1])
        index = np.searchsorted(edges, wave[use], side="right") - 1
        count = np.bincount(index, minlength=row.size)
        ratio = (data[use] - prediction[use]) / prediction[use]
        np.divide(np.bincount(index, weights=ratio, minlength=row.size), count, out=row, where=count > 0)
    return residual


def residual_template(residuals, min_count=50):
    """One vote per training spectrum. No adjustment in unsupported cells."""
    count = np.isfinite(residuals).sum(axis=0)
    keep = count >= min_count
    template = np.zeros(len(count))
    template[keep] = np.nanmedian(residuals[:, keep], axis=0)
    return template, count


def spectral_divisor(rest_wavelength, edges, template, scale=1.0):
    """Divide flux and statistical error by the same factor on their native grid."""
    index = np.searchsorted(edges, rest_wavelength, side="right") - 1
    used = (index >= 0) & (index < len(template))
    factor = np.ones(len(index))
    factor[used] += scale * template[index[used]]
    return factor


def redshift_pairs(redshift) -> np.ndarray:
    """Pair opposite ranks in redshift, keeping a central triple for odd N."""
    order = np.argsort(np.asarray(redshift), kind="stable")
    left = np.arange(len(order))
    group = np.minimum(left, left[::-1])
    group = np.minimum(group, len(order) // 2 - 1)
    return group[np.argsort(order)]


def match_feature_coverage(redshift, sigma_kms, signal_to_noise, covered, limits=(.01, .1, .1)):
    """Return disjoint pairs of row indices, less coverage first.

    Match across a binary coverage threshold using only redshift, catalogue
    dispersion and S/N in a common interval. The last two limits are in dex.
    Maximise the number of admissible pairs, then minimise their sum of
    squared distances in units of the limits.
    """
    from scipy.optimize import linear_sum_assignment

    predictors = np.column_stack([redshift, np.log10(sigma_kms), np.log10(signal_to_noise)])
    left, right = np.flatnonzero(~np.asarray(covered, dtype=bool)), np.flatnonzero(covered)
    delta = (predictors[left, None] - predictors[right]) / limits
    admissible = (np.abs(delta) <= 1).all(axis=2)
    # One failed match costs more than every allowed distance combined.
    penalty = 1 + predictors.shape[1] * min(len(left), len(right))
    cost = np.where(admissible, (delta**2).sum(axis=2), penalty)
    i, j = linear_sum_assignment(cost)
    valid = admissible[i, j]
    return left[i[valid]], right[j[valid]]


def shared_spectral_masks(spectra, groups, limits, cell_width=4.0):
    """Use exactly the same rest wavelength cells within each group.

    spectra contains (rest wavelengths in Angstroms, mask) on the native
    pixel grids. Only full cells inside limits enter. A contributor must
    have at least one pixel centre in a cell and no masked centres there.
    Keep the instrument sampling and never fill a gap by interpolation.
    """
    lo, hi = limits
    ncell = int(np.floor((hi - lo) / cell_width))
    coverage, indices = [], []
    for wavelength, mask in spectra:
        idx = np.floor((np.asarray(wavelength) - lo) / cell_width).astype(int)
        inside = (idx >= 0) & (idx < ncell)
        flagged = inside & ~np.asarray(mask, dtype=bool)
        total = np.bincount(idx[inside], minlength=ncell)
        bad = np.bincount(idx[flagged], minlength=ncell)
        coverage.append((total > 0) & (bad == 0))
        indices.append((inside, idx))
    coverage = np.stack(coverage)
    labels, inverse = np.unique(groups, return_inverse=True)
    shared = np.ones((len(labels), ncell), dtype=bool)
    np.logical_and.at(shared, inverse, coverage)
    masks = []
    for label, (inside, idx) in zip(inverse, indices, strict=True):
        valid = inside.copy()
        valid[inside] = shared[label, idx[inside]]
        masks.append(valid)
    return masks, coverage


def within_group_gradient(coordinate, ages, groups, *, draws=0, seed=20261213):
    """Fit one intercept per group and bootstrap whole groups together.

    The first result is the measured slope. Subsequent entries use the
    same group resamples for every age column. Rows correspond to galaxies.
    """
    labels, index, n = np.unique(groups, return_inverse=True, return_counts=True)
    x = np.asarray(coordinate, dtype=float)
    y = np.asarray(ages, dtype=float)
    dx = x - (np.bincount(index, weights=x) / n)[index]
    denominator = np.bincount(index, weights=dx**2)
    numerator = np.zeros((len(labels), y.shape[1]))
    total_age = np.zeros_like(numerator)
    np.add.at(total_age, index, y)
    dy = y - (total_age / n[:, None])[index]
    np.add.at(numerator, index, dx[:, None] * dy)
    selected = np.random.default_rng(seed).integers(len(labels), size=(draws, len(labels)))
    rows = np.vstack([np.arange(len(labels)), selected])
    return numerator[rows].sum(axis=1) / denominator[rows].sum(axis=1)[:, None]


def single_population_profile(
    wavelength, flux, error, mask, emission, predictor, max_age_gyr, dispersion_kms,
    *, order=10, starts=None, continuum_breaks=(), fixed_cn=False, recent=False, max_nfev=60,
    fixed_abundances=None,
):
    """Profile the continuum and non-negative emission at fixed stellar parameters.

    Return the solutions from each start ordered by chi-squared per pixel.
    The six parameters are age (Gyr), Fe/H, alpha/Fe, C/Fe, N/Fe (dex) and
    dispersion (km/s). Gas widths and wavelengths stay fixed. The fitted
    age is single-population equivalent, independent of the overall error scale.
    Each wavelength break starts a separate polynomial. fixed_cn imposes
    solar C/Fe and N/Fe. fixed_abundances sets individual feh, afe, cfe or
    nfe values in dex and removes those coordinates from the optimiser.
    With recent=True, parameter 0 is the age of the main component,
    parameter 6 is the recent mass fraction and age_gyr includes both.
    """
    from functools import lru_cache

    from scipy.linalg import lstsq
    from scipy.optimize import least_squares, nnls

    mask = np.asarray(mask, dtype=bool)
    wave = np.asarray(wavelength)[mask]
    sigma = np.asarray(error)[mask]
    y = np.asarray(flux)[mask] / sigma
    segments = np.searchsorted(continuum_breaks, wave, side="right")
    blocks = []
    for segment in np.unique(segments):
        use = segments == segment
        u = 2 * (wave[use] - wave[use].min()) / np.ptp(wave[use]) - 1
        part = np.zeros((len(wave), order + 1))
        part[use] = np.polynomial.chebyshev.chebvander(u, order)
        blocks.append(part)
    poly = np.column_stack(blocks)
    keep = emission[mask].max(axis=0) > 1.e-4 * emission.max(axis=0)
    gas = emission[mask][:, keep] / sigma[:, None]
    gas /= np.linalg.norm(gas, axis=0)

    n_params = 7 if recent else 6
    composition = dict(cfe=0., nfe=0.) if fixed_cn else {}
    composition.update(fixed_abundances or {})
    columns = {"feh": 1, "afe": 2, "cfe": 3, "nfe": 4}
    fixed = [columns[name] for name in composition]
    fixed_values = np.zeros(n_params)
    fixed_values[fixed] = list(composition.values())
    free = np.delete(np.arange(n_params), fixed)

    def expand(params):
        values = fixed_values.copy()
        values[free] = params
        return values

    @lru_cache(maxsize=1)
    def projected(params):
        star, response = predictor(expand(params))
        design = poly * (star[mask] / sigma)[:, None]
        norm = np.linalg.norm(design, axis=0)
        design /= norm

        # Remove continuum directions before imposing positivity on the gas.
        fit = lstsq(design, np.column_stack([y, gas]), cond=1.e-10, lapack_driver="gelsy")[0]
        residual = y - design @ fit[:, 0]
        lines = gas - design @ fit[:, 1:]
        weights = nnls(lines, residual)[0] if gas.shape[1] else np.empty(0)
        coef = fit[:, 0] - fit[:, 1:] @ weights
        continuum = poly @ (coef / norm)
        delta = design @ coef + gas @ weights - y

        # The omitted part of the residual derivative lies in the active
        # column space. Its product with delta is zero at the linear optimum.
        active = np.column_stack([design, gas[:, weights > 0]])
        jac = response[mask] * (continuum / sigma)[:, None]
        if fixed:
            jac = jac[:, free]
        jac -= active @ lstsq(active, jac, cond=1.e-9, lapack_driver="gelsy")[0]
        return delta, jac, continuum

    # Fe/H <= 0.25 keeps all alpha planes clear of the missing grid point.
    bounds = ([.2, -2.5, -.2, -.3, -.3, 50.], [max_age_gyr, .25, .6, .5, 1., 600.])
    scale = [.3 * max_age_gyr, .25, .15, .15, .3, 70.]
    if recent:
        bounds[0].append(0.)
        bounds[1].append(.1)
        scale.append(.005)
    if starts is None:
        starts = [[.25 * max_age_gyr, -.21, .26, .07, .12, dispersion_kms],
                  [.69 * max_age_gyr, .07, .26, .15, .25, dispersion_kms]]
        if recent:
            starts = [row + [fraction] for row, fraction in zip(starts, [.001, .01])]
    solutions = []
    for start in starts:
        fit = least_squares(
            lambda p: projected(tuple(p))[0], np.asarray(start)[free],
            jac=lambda p: projected(tuple(p))[1], bounds=np.asarray(bounds)[:, free],
            x_scale=np.asarray(scale)[free], ftol=1.e-7, xtol=1.e-6, max_nfev=max_nfev,
        )
        continuum = projected(tuple(fit.x))[2]
        parameters = expand(fit.x)
        f = parameters[6] if recent else 0.
        age = (1. - f) * parameters[0] + f * (.0063 + 2.) / 2
        solutions.append(dict(chi2_per_pixel=2 * fit.cost / len(y), parameters=parameters, age_gyr=age,
                              nfev=fit.nfev, status=fit.status, min_continuum=continuum.min()))
    return sorted(solutions, key=lambda x: x["chi2_per_pixel"])


def project_spectral_response(
    wavelength, flux, error, mask, model, derivatives, emission, edges, order=10, *, trials=None, arm_join=None
) -> np.ndarray:
    """Project one native-pixel spectrum and its stellar responses onto rest bins.

    Wavelength and edges are rest-frame vacuum Angstroms. Flux and error
    have the same units. The model and each column of derivatives share
    a normalization. Column 0 of the result is the fitted stellar spectrum,
    column 1 the residual and the rest the projected derivatives. Empty
    bins contain zeros. The normalization cancels a common error rescaling.
    At a known spectrograph arm_join (rest vacuum Angstroms), allow
    independent changes of continuum level and slope across the join.
    Optional trials are complete predicted spectra (trial, pixel), including
    the age change at this galaxy's redshift. Each produces one more column:
    its fractional residual against the reference on the observed flux scale.
    """
    from scipy.linalg import lstsq

    valid = np.asarray(mask, dtype=bool)
    wave = np.asarray(wavelength)[valid]
    y = np.asarray(flux)[valid]
    sigma = np.asarray(error)[valid]
    star = np.asarray(model)[valid]
    lines = np.asarray(emission)
    weight = np.median(sigma) / sigma
    u = 2 * (wave - wave.min()) / np.ptp(wave) - 1
    basis = np.polynomial.chebyshev.chebvander(u, order)
    if arm_join is not None and wave.min() < arm_join < wave.max():
        red = wave >= arm_join
        basis = np.column_stack([basis, red, np.maximum(wave - arm_join, 0.)])
    ncontinuum = basis.shape[1]
    # Exclude columns whose peak on the fitted pixels is only a line tail.
    keep = lines[valid].max(axis=0) > 1e-4 * lines.max(axis=0)
    nuisance = np.column_stack([star[:, None] * basis, lines[valid][:, keep]])
    nuisance *= weight[:, None]
    scales = np.linalg.norm(nuisance, axis=0)
    nuisance /= scales

    # Emission amplitudes are unrestricted here. Project out both signs
    # of a change in each line, without interpreting the fitted line flux.
    coef = lstsq(nuisance, weight * y, cond=1e-9)[0]
    continuum = basis @ (coef / scales)[:ncontinuum]
    signal = weight * star * continuum
    residual = weight * y - nuisance @ coef
    response = np.asarray(derivatives)[valid] * (weight * continuum)[:, None]
    response -= nuisance @ lstsq(nuisance, response, cond=1e-9)[0]
    values = np.column_stack([signal, residual, response]) / np.sqrt(np.mean(signal**2))

    index = np.searchsorted(edges, wave, side="right") - 1
    use = (index >= 0) & (index < len(edges) - 1)
    bins = index[use]
    counts = np.bincount(bins, minlength=len(edges) - 1)
    projected = np.column_stack([
        np.bincount(bins, value, minlength=len(counts)) / np.maximum(counts, 1)
        for value in values[use].T
    ])
    if trials is None:
        return projected

    from scipy.sparse import csr_matrix

    # Fit the continuum and gas separately for each trial. Take the ratio
    # after binning, as for the observed residual and stellar signal above.
    prediction = weight[:, None] * np.asarray(trials)[:, valid].T
    trial_coef = lstsq(nuisance, prediction, cond=1e-9)[0]
    stellar = nuisance[:, :ncontinuum] @ trial_coef[:ncontinuum]
    residuals = prediction - nuisance @ trial_coef
    aggregate = csr_matrix(
        (np.ones(len(bins)), (bins, np.flatnonzero(use))), shape=(len(counts), len(wave))
    )
    total = aggregate @ stellar
    contrast = np.divide(aggregate @ residuals, total, out=np.zeros_like(total), where=counts[:, None] > 0)
    return np.column_stack([projected, projected[:, :1] * contrast])


def differential_spectral_gradient(
    coordinate, spectra, *, dispersion=None, aperture=None, groups=None, draws=0, seed=20261213, clusters=None
) -> np.ndarray:
    """Regress spectral changes against a common coordinate, e.g. -ln(1+z).

    Stack project_spectral_response results as (galaxy, rest bin, column).
    At each wavelength subtract a constant fractional residual and,
    optionally, linear terms in log dispersion and fibre light fraction.
    Regress the residual trend on all derivatives. If the first response
    is per Gyr, the first coefficient is in Gyr per unit coordinate.
    With groups, fit a separate fractional offset per group and wavelength.
    Row zero is the estimate. Remaining rows resample whole groups when
    supplied and whole galaxies otherwise. A cluster label per observation
    can link multiple groups in each resample without merging their intercepts.
    """
    from scipy.linalg import lstsq

    data = np.asarray(spectra, dtype=float)
    trends = _spectral_trends(coordinate, data, data.shape[2] - 2, dispersion, groups, draws, seed, aperture, clusters)
    return np.stack([lstsq(v[:, 1:], v[:, 0], cond=1e-9)[0] for block in trends for v in block])


def nonlinear_spectral_gradient(
    coordinate, spectra, trial_slopes, *, dispersion=None, aperture=None, groups=None,
    nuisance_bounds=None, draws=0, seed=20261213, clusters=None, cluster_count=None
) -> np.ndarray:
    """Fit the burst-age gradient from spectra at trial slopes, profiling nuisance trends.

    Supply the output of project_spectral_response for each galaxy. The
    last columns must correspond to the increasing trial_slopes. For trial
    b, predict the burst at age A + b * (coordinate - mean(coordinate)).
    Column two contains the unused linear age derivative. The remaining
    derivatives describe composition, velocities and any other nuisance terms.
    Optional nuisance_bounds gives lower and upper limits on these slopes,
    in derivative order, excluding age. The trial grid bounds the age slope.
    Clusters and slope order are as in differential_spectral_gradient.
    To resample two overlapping catalogues together, number their joint
    clusters from zero and pass the same cluster_count and seed to both.
    """
    from scipy.linalg import lstsq
    from scipy.optimize import lsq_linear

    data = np.asarray(spectra, dtype=float)
    grid = np.asarray(trial_slopes, dtype=float)
    n_deriv = data.shape[2] - 2 - len(grid)
    trends = _spectral_trends(coordinate, data, n_deriv, dispersion, groups, draws, seed, aperture, clusters,
                              cluster_count)
    out = []
    for block in trends:
        for v in block:
            nuisance = v[:, 2:1 + n_deriv]
            differences = v[:, :1] - v[:, 1 + n_deriv:]
            coeff = lstsq(nuisance, differences, cond=1e-9)[0]
            residual = differences - nuisance @ coeff
            # Profiling is a linear projection. The closest point on each
            # segment therefore also interpolates the fitted nuisance slopes.
            start = residual[:, :-1]
            step = np.diff(residual, axis=1)
            norm = np.sum(step**2, axis=0)
            frac = np.divide(-np.sum(step * start, axis=0), norm, out=np.zeros_like(norm), where=norm > 0)
            frac = np.clip(frac, 0., 1.)
            loss = np.sum((start + step * frac)**2, axis=0)
            best = np.argmin(loss)
            params = np.vstack([grid, coeff])
            fitted = params[:, :-1] + np.diff(params, axis=1) * frac
            if nuisance_bounds is None:
                out.append(fitted[:, best])
                continue

            lo, hi = map(np.atleast_1d, nuisance_bounds)
            valid = np.all((fitted[1:] >= lo[:, None]) & (fitted[1:] <= hi[:, None]), axis=0)
            # The free loss is a lower bound on each constrained segment.
            # A bound can change which pair of age trials brackets the minimum.
            best_loss = np.inf
            for j in np.argsort(loss):
                if loss[j] >= best_loss:
                    break
                if valid[j]:
                    solution = fitted[:, j]
                    break
                matrix = np.column_stack([nuisance, differences[:, j] - differences[:, j + 1]])
                fit = lsq_linear(matrix, differences[:, j], bounds=(np.r_[lo, 0.], np.r_[hi, 1.]),
                                 method="bvls", tol=1.e-11)
                if not fit.success:
                    raise RuntimeError(fit.message)
                if 2. * fit.cost < best_loss:
                    best_loss = 2. * fit.cost
                    age_slope = grid[j] + fit.x[-1] * (grid[j + 1] - grid[j])
                    solution = np.r_[age_slope, fit.x[:-1]]
            out.append(solution)
    return np.stack(out)


def _spectral_trends(coordinate, data, n_deriv, dispersion, groups, draws, seed, aperture=None, clusters=None,
                     cluster_count=None):
    """Yield projected changes in wavelength cells, one block of resamples at a time."""
    x = np.asarray(coordinate, dtype=float)
    x = (x - x.mean())[:, None]
    n = len(x)
    s = np.zeros_like(x)
    if dispersion is not None:
        s = np.log10(np.asarray(dispersion, dtype=float))[:, None]
        s -= s.mean()
    if aperture is not None:
        q = np.asarray(aperture, dtype=float)[:, None]
        q = q - q.mean()
    a = data[:, :, 0]
    # Compress to cross products before resampling. At each wavelength
    # the design columns are a, a*s, a*x and optionally a*q.
    w = a**2
    # The stellar derivatives refer to the common sample pivot. Only the
    # columns used for projection are centred within each coverage group.
    pivot_offset = x
    if groups is not None:
        labels, group = np.unique(groups, return_inverse=True)
        total = np.zeros((len(labels), w.shape[1]))
        np.add.at(total, group, w)

        def within(values):
            sums = np.zeros_like(total)
            np.add.at(sums, group, w * values)
            np.divide(sums, total, where=total > 0, out=sums)
            return values - sums[group]

        x = within(x)
        if dispersion is not None:
            s = within(s)
        if aperture is not None:
            q = within(q)
    # Accumulate by group in small batches. Each trial adds one column per
    # wavelength, so a full copy of every cross product costs several GB.
    only_groups = groups is not None and dispersion is None and aperture is None
    n_moments, n_outcomes = (10, 4) if aperture is not None else (6, 3)
    if only_groups:
        # x is already orthogonal to the intercept of every group.
        n_moments, n_outcomes = 1, 1
    if clusters is not None:
        labels, group = np.unique(clusters, return_inverse=True)
    aggregate = groups is not None or clusters is not None
    n = len(labels) if aggregate else len(x)
    shape = (a.shape[1], n_moments + n_outcomes * (data.shape[2] - 1))
    products = np.zeros((n, *shape))
    for i in range(0, len(x), 64):
        part = slice(i, i + 64)
        wt, dx, ds = w[part], x[part], s[part]
        rhs = data[part, :, 1:].copy()
        # Trial spectra already include the shift from the common reference age.
        rhs[:, :, 1:1 + n_deriv] *= pivot_offset[part, :, None]
        rhs *= a[part, :, None]
        if only_groups:
            moments = [wt * dx**2]
            outcomes = [rhs * dx[:, :, None]]
        else:
            moments = [wt, wt * ds, wt * ds**2, wt * dx, wt * dx * ds, wt * dx**2]
            outcomes = [rhs, rhs * ds[:, :, None], rhs * dx[:, :, None]]
            if aperture is not None:
                dq = q[part]
                moments.extend([wt * dq, wt * ds * dq, wt * dq**2, wt * dx * dq])
                outcomes.append(rhs * dq[:, :, None])
        cross = np.concatenate([np.stack(moments, axis=2), *outcomes], axis=2)
        if not aggregate:
            products[part] = cross
        else:
            np.add.at(products, group[part], cross)
    products = products.reshape(n, -1)
    counts = np.ones((1 + draws, n))
    if draws:
        size = n if cluster_count is None else cluster_count
        indices = np.random.default_rng(seed).integers(size, size=(draws, size))
        for i, sample in enumerate(indices, start=1):
            multiplicity = np.bincount(sample, minlength=size)
            counts[i] = multiplicity if cluster_count is None else multiplicity[labels]

    for start in range(0, len(counts), 64):
        block = (counts[start:start + 64] @ products).reshape(-1, *shape)
        if only_groups:
            power = block[:, :, 0]
            trend = block[:, :, 1:]
        else:
            w0, ws, wss, wx, wxs, wxx = np.moveaxis(block[:, :, :6], 2, 0)
            det = w0 * wss - ws**2

            def regress(y, ys):
                slope = np.divide(w0 * ys - ws * y, det, out=np.zeros_like(w0), where=det > 1e-12)
                intercept = np.divide(y - ws * slope, w0, out=np.zeros_like(w0), where=w0 > 0)
                return intercept, slope

            intercept, slope = regress(wx, wxs)
            power = wxx - intercept * wx - slope * wxs
            b, bs, bx, *extra = np.split(block[:, :, n_moments:], n_outcomes, axis=2)
            trend = bx - bs * slope[:, :, None] - b * intercept[:, :, None]
            if aperture is not None:
                # Remove the part of q orthogonal to the intercept and log dispersion.
                wq, wqs, wqq, wxq = np.moveaxis(block[:, :, 6:10], 2, 0)
                offset, tilt = regress(wq, wqs)
                norm = wqq - offset * wq - tilt * wqs
                overlap = wxq - intercept * wq - slope * wqs
                coeff = np.divide(overlap, norm, out=np.zeros_like(norm), where=norm > 1e-12)
                power -= coeff * overlap
                trend -= coeff[:, :, None] * (extra[0] - bs * tilt[:, :, None] - b * offset[:, :, None])
        trend /= np.sqrt(np.maximum(power, 1e-10))[:, :, None]
        trend[power <= 1e-10] = 0
        yield trend


def mixture_age_gradient(gradients, mean_age_gyr, recent_fraction):
    """Gradient of formed-mass age for a burst plus constant recent star formation.

    Column zero is the burst-age slope. For a free recent fraction, column
    seven is its slope in the order used by burst_spectral_responses.
    The younger component covers 0.0063 to 2 Gyr before each observation.
    """
    grad = np.asarray(gradients, dtype=float)
    if recent_fraction == 0.:
        return grad[..., 0]
    young = (.0063 + 2.) / 2
    burst = (mean_age_gyr - recent_fraction * young) / (1. - recent_fraction)
    return (1. - recent_fraction) * grad[..., 0] + (young - burst) * grad[..., 7]


def age_change_by_likelihood_term_gyr(
    age_a_gyr: np.ndarray,
    age_b_gyr: np.ndarray,
    terms_a: np.ndarray,
    terms_b: np.ndarray,
) -> np.ndarray:
    """Attribute the change of posterior mean age to additive log likelihood terms.

    The two fits have a common prior. Each row is an equally weighted draw
    from the indicated posterior. In BOTH arrays the row sum is log L_b
    minus log L_a at that draw. The columns can be integrated derivatives
    along a specified change in the pixel uncertainties. Include any
    residual as a separate column. The split depends on this path.

    For draws x from A and y from B, d is the log odds of (x,y) versus
    (y,x). Antisymmetry of the age difference lets us multiply it by
    tanh(d/2) without changing its expectation. Split this factor in
    proportion to the terms in d, with the continuous limit at zero.
    The sum estimates the mean shift, up to finite sampling error.
    """
    a, b = np.asarray(terms_a, dtype=float), np.asarray(terms_b, dtype=float)
    d = b.sum(axis=1)[:, None] - a.sum(axis=1)[None, :]
    scale = np.divide(np.tanh(d / 2), d, out=np.full_like(d, 0.5), where=d != 0)
    delta = np.asarray(age_b_gyr)[:, None] - np.asarray(age_a_gyr)[None, :]
    # Sum over the opposite draw before multiplying by each pixel column.
    weight = delta * scale / d.size
    return weight.sum(axis=1) @ b - weight.sum(axis=0) @ a


def minimum_central_duration_gyr(
    edges_gyr: np.ndarray, half_mass_age_gyr: float, fraction: float = 0.6
) -> float | None:
    """Shortest central mass interval at a fixed median stellar age.

    Rates are constant and nonnegative in each lookback bin. Each side
    of the median has half the mass. The longer side of its bin limits
    the density there. Put each side's remaining mass in the adjacent
    bin. Increasing the central density then moves both quantiles inward.
    Return None if no distribution on the grid has the given median.
    """
    edges = np.asarray(edges_gyr, dtype=float)
    t = half_mass_age_gyr
    if t < (edges[0] + edges[1]) / 2 or t > (edges[-2] + edges[-1]) / 2:
        return None
    j = np.searchsorted(edges, t, side="right") - 1
    left, right = t - edges[j], edges[j + 1] - t
    rate = .5 / max(left, right)
    half = fraction / 2

    def distance(length, neighbor):
        if half / rate <= length:
            return half / rate
        mass = rate * length
        width = edges[neighbor + 1] - edges[neighbor]
        return length + width * (half - mass) / (.5 - mass)

    return distance(left, j - 1) + distance(right, j + 1)


def mass_interval_age_limit_gyr(
    edges_gyr: np.ndarray, width_gyr: float, fraction: float = 0.8
) -> float | None:
    """Largest mean age with at least fraction of formed mass in any window.

    Rates are constant and non-negative within each lookback bin. For fixed
    bin masses, the captured mass is piecewise linear in the window position.
    Its maximum occurs with either end on a bin edge. At each such position
    the constraint and the mean age are linear in the unknown masses.

    This is an upper bound for a central mass interval of the same width.
    Return None if the bins cannot concentrate that fraction anywhere.
    """
    from scipy.optimize import linprog

    edges = np.asarray(edges_gyr, dtype=float)
    spans = np.diff(edges)
    centers = (edges[1:] + edges[:-1]) / 2
    total = np.ones((1, len(spans)))
    limits = []
    for start in np.unique(np.r_[edges, edges - width_gyr]):
        left = np.maximum(edges[:-1], start)
        right = np.minimum(edges[1:], start + width_gyr)
        covered = np.maximum(right - left, 0) / spans
        fit = linprog(-centers, A_ub=-covered[None, :], b_ub=[-fraction],
                      A_eq=total, b_eq=[1.], method="highs")
        if fit.status == 2:  # No feasible mass allocation at this position.
            continue
        if not fit.success:
            raise RuntimeError(fit.message)
        limits.append(float(-fit.fun))
    return max(limits, default=None)
