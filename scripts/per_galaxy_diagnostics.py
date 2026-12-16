"""Per-galaxy chi-squared and star-formation-timescale diagnostics for Ceridwen fits.

Method notes
------------
- Source: one target folder with ``ceridwen_result.h5`` (posterior dead points,
  observations, priors) and ``ceridwen_derived_outputs.h5`` (posterior-median
  predictions, stored pulls, SFH mass-fraction draws).
- Two chi-squared definitions are shown side by side on every figure:

  * *stored*: the fitting notebook's value, ``pull = (y - q50) / sigma_eff`` with
    ``q50`` the pointwise posterior-median prediction over 200 draws and
    with the median per-pixel noise floor added in quadrature to the
    observation errors. The model floor uses the uncalibrated prediction
    in each draw. Older files used the median calibration fraction times
    the absolute calibrated median prediction.
  * *at theta_ML*: the model is rebuilt from the stored file and Ceridwen's own
    ``DiagonalGaussianLikelihood`` is evaluated at the dead point with the highest
    stored log-likelihood. ``LikelihoodOutput.chi`` is the per-datum normalised
    residual with exactly the sigma the sampler used (``sigma_obs`` plus the
    sampled ``f_calib * |mu(theta)|`` term). The recomputed log-likelihood is
    compared with the stored one; agreement proves masks, sigma and physics
    switches match the fit.

- Reduced chi-squared is reported as chi^2 / N over the fitted data of one data
  set (the 13 free parameters are shared, so no per-data-set ndof exists) and as
  chi^2 / (N_phot + N_spec - n_free) for the joint fit.
- Formation lookback times ``t_X`` follow the request wording: the lookback time
  by which X percent of the final stellar mass had formed, i.e. the mass older
  than ``t_X`` is X percent. This is the mirror of the project summary's
  ``formation_times`` (mass *younger* than t): ``t_X(here) = t_{100-X}(summary)``.
  Within a bin the SFR is constant, so mass accumulates linearly.
- The model parameter block is generated from the ``SedModel``, ``CSPBasis_afe``,
  ``SSPDataAfe``, observation and likelihood objects, never typed by hand. The
  CSP physics switches and the spectrum smoothing convention are not persisted
  in ``ceridwen_result.h5``; ``rebuild_model`` takes them from the constants
  below, which mirror ``notebooks/ceridwen_integrated_photometry_spectra.ipynb``.
  When a result carries a stored block (written by the notebook from the live
  model) the rebuilt block is compared with it.

Usage
-----
``ceridwen/.venv/bin/python scripts/per_galaxy_diagnostics.py run
  [--run-dir DIR] [--out-csv PATH] [--summary-dir DIR] [--target NAME ...]``
writes ``diagnostics/`` figures beside each target's executed notebook, one CSV
row per galaxy, and the cross-galaxy summary figures.

``... check TARGET_DIR`` prints the log-likelihood check for one target.
``... block TARGET_DIR`` prints the generated model parameter block.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
import time
from copy import copy
from dataclasses import dataclass, field
from pathlib import Path

os.environ.setdefault("JAX_PLATFORMS", "cpu")
os.environ["JAX_ENABLE_X64"] = "1"

import matplotlib

if __name__ == "__main__":
    matplotlib.use("Agg")   # CLI only; a notebook keeps its inline backend

import h5py
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import rcParams

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN_DIR = PROJECT_ROOT / "results/dr2-quiescent-new-defaults"
DEFAULT_OUT_CSV = PROJECT_ROOT / "results/per-galaxy-diagnostics.csv"
DEFAULT_SUMMARY_DIR = PROJECT_ROOT / "wiki/analyses/per-galaxy-diagnostics"
FIGURE_SUBDIR = "diagnostics"

sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
from build_dr2_quiescent_summary import FEH_OFFSET  # noqa: E402
from spectral_figures import (FIT_FIGURE_RCPARAMS, mark_absorption_features,  # noqa: E402
                              mark_rest_wavelength_axis, set_plain_log_ticks,
                              spectral_tight_layout)

# Fitting-notebook configuration that ``write_result_h5`` does not persist.
GRID_NAME = "amist_c3k_hr_krou_afe"
FIXED_DUST_INDEX = -0.7
RES_CONVENTION = "fwhm"
# Fits before the logzsol API sampled "Z" = log10 Z; logzsol = Z - log10(Z_sun),
# Z_sun = 0.0185 (grid attr fsps_kwargs_json zsun_reference).
STORED_LOG10_ZSUN = float(np.log10(0.0185))
REST_EMISSION_LINES = (3726.0, 3728.8, 4861.3, 4958.9, 5006.8)
EMISSION_MASK_DV_KMS = 1500.0
TELLURIC_AIR = (7590.0, 7660.0)
SPEED_OF_LIGHT_KMS = 299792.458

TX_LEVELS = (0.10, 0.20, 0.50, 0.80, 0.90)
OUTLIER_PULL = 4.0
PHOT_REDCHI2_FLAG = 3.0
SPEC_REDCHI2_FLAG = 1.5
CALIB_SATURATION_FRACTION = 0.98
BIN_WIDTH_AA = 25.0

# FSPS ``imf_type`` codes (python-fsps documentation).
IMF_NAMES = {
    0: "Salpeter (1955)",
    1: "Chabrier (2003)",
    2: "Kroupa (2001)",
    3: "van Dokkum (2008)",
    4: "Dave (2008)",
    5: "tabulated",
}

BLUE, ORANGE, RED, GREY, GREEN = "#0072B2", "#E69F00", "#D55E00", "#999999", "#009E73"

rcParams.update(FIT_FIGURE_RCPARAMS)


# ----------------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------------
def _text(value) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


@dataclass
class GalaxyResult:
    """Everything the diagnostics need from one target folder."""

    folder: Path
    target: str
    spect_id: str
    object_id: int
    z: float
    sigma_star_kms: float
    catalogue_sn: float
    seed: int
    settings: dict
    prior_text: dict
    theta_init: dict
    transform_names: list
    phot: dict
    spec: dict
    samples: dict
    log_weights: np.ndarray
    log_likelihoods: np.ndarray
    log_evidence: float
    log_evidence_err: float
    derived_phot: dict
    derived_spec: dict
    sfh_edges_gyr: np.ndarray
    mass_fraction_draws: np.ndarray
    mass_weighted_age_draws: np.ndarray
    diagnostics: dict
    stored_block: str | None = None
    wall_time_s: float = float("nan")
    n_likelihood_calls: int = 0
    extra: dict = field(default_factory=dict)

    @property
    def n_free(self) -> int:
        return int(sum(np.size(v) for v in self.theta_init.values()))

    @property
    def universe_age_gyr(self) -> float:
        return float(self.sfh_edges_gyr[-1])


def load_galaxy(folder: Path) -> GalaxyResult:
    folder = Path(folder)
    with h5py.File(folder / "ceridwen_result.h5", "r") as f:
        model = f["model"]
        z = float(model.attrs["zred"])
        prior_text = {k: _text(v) for k, v in model["priors"].attrs.items()}
        theta_init = {k: np.asarray(model["theta_init"][k], dtype=float) for k in model["theta_init"]}
        transform_names = json.loads(_text(model.attrs["transforms"])) if "transforms" in model.attrs else []
        stored_block = _text(model.attrs["parameter_block"]) if "parameter_block" in model.attrs else None
        extra = {k: (_text(model.attrs[k]) if isinstance(model.attrs[k], (bytes, str)) else model.attrs[k])
                 for k in ("calibration_order", "calibration_prior_sigma", "calibration_fit_constant", "photometry_source",
                           "spectrum_pixels", "sfh_basis_fastpath")
                 if k in model.attrs}
        pg, sg = f["obs/photometry"], f["obs/spectrum"]
        phot = {
            "filters": json.loads(_text(pg.attrs["filternames"])),
            "flux": np.asarray(pg["flux"], dtype=float),
            "uncertainty": np.asarray(pg["uncertainty"], dtype=float),
            "mask": np.asarray(pg["mask"], dtype=bool),
            "wavelength": np.asarray(pg["wavelength"], dtype=float),
        }
        spec = {
            "wavelength": np.asarray(sg["wavelength"], dtype=float),
            "flux": np.asarray(sg["flux"], dtype=float),
            "uncertainty": np.asarray(sg["uncertainty"], dtype=float),
            "mask": np.asarray(sg["mask"], dtype=bool),
        }
        if "instrument_kind" in sg.attrs:  # Instrument(kind, value)
            value = np.asarray(sg["instrument_value"], dtype=float)  # per-pixel widths carry instrument_wave
            spec["instrument"] = (_text(sg.attrs["instrument_kind"]), float(value) if value.ndim == 0 else value,
                                  np.asarray(sg["instrument_wave"], dtype=float) if value.ndim else None)
        else:  # earlier fits: resolution with smoothtype "R" and RES_CONVENTION
            spec["instrument"] = (f"R_{RES_CONVENTION}", float(sg.attrs["resolution"]), None)
        sm = f["samples"]
        samples = {k: np.asarray(sm[k], dtype=float) for k in theta_init}
        settings = {k: sm.attrs[k] for k in ("num_live", "num_inner_steps", "num_delete", "logZ_tol") if k in sm.attrs}
        settings["sampler_name"] = _text(sm.attrs.get("sampler_name", "blackjax.nss"))
        log_weights = np.asarray(sm["log_weights"], dtype=float)
        log_likelihoods = np.asarray(sm["log_likelihoods"], dtype=float)
        log_evidence = float(sm.attrs["log_evidence"])
        log_evidence_err = float(sm.attrs["log_evidence_err"])
        wall = float(sm.attrs.get("wall_time_s", float("nan")))
        calls = int(sm.attrs.get("n_likelihood_calls", 0))
        seed = int(model.attrs["random_seed"])
        object_id = int(model.attrs["object_id"])
    with h5py.File(folder / "ceridwen_derived_outputs.h5", "r") as d:
        spect_id = _text(d.attrs["target_id"])
        sigma_star = float(d.attrs["sigma_star_kms"])
        sn = float(d.attrs["catalogue_sn"])
        dp, ds, sfh = d["photometry"], d["spectrum"], d["sfh"]
        derived_phot = {k: np.asarray(dp[k]) for k in ("observed", "uncertainty", "mask", "posterior_q16", "posterior_q50", "posterior_q84", "pull", "wavelength")}
        derived_spec = {k: np.asarray(ds[k]) for k in ("observed", "uncertainty", "effective_uncertainty", "mask", "posterior_q16", "posterior_q50", "posterior_q84", "pull")}
        if "noise_floor_q50" in ds:
            derived_spec["noise_floor_q50"] = np.asarray(ds["noise_floor_q50"], dtype=float)
        edges = np.asarray(sfh["lookback_time_gyr"], dtype=float)
        fracs = np.asarray(sfh["mass_fraction_draws"], dtype=float)
        mwage = np.asarray(sfh["mass_weighted_age_gyr"], dtype=float)
        diagnostics = {k: (float(v) if not isinstance(v, (bytes, str, np.bool_)) else v) for k, v in d["diagnostics"].attrs.items()}
        diagnostics["passed"] = bool(d["diagnostics"].attrs["passed"])
    return GalaxyResult(
        folder=folder, target=folder.name, spect_id=spect_id, object_id=object_id, z=z,
        sigma_star_kms=sigma_star, catalogue_sn=sn, seed=seed, settings=settings,
        prior_text=prior_text, theta_init=theta_init, transform_names=transform_names,
        phot=phot, spec=spec, samples=samples, log_weights=log_weights,
        log_likelihoods=log_likelihoods, log_evidence=log_evidence,
        log_evidence_err=log_evidence_err, derived_phot=derived_phot,
        derived_spec=derived_spec, sfh_edges_gyr=edges, mass_fraction_draws=fracs,
        mass_weighted_age_draws=mwage, diagnostics=diagnostics, stored_block=stored_block,
        wall_time_s=wall, n_likelihood_calls=calls, extra=extra,
    )


# ----------------------------------------------------------------------------
# Priors and model rebuild
# ----------------------------------------------------------------------------
_REPR_PRIOR = re.compile(r"^(\w+)\((.*)\)$")


def parse_prior(text: str):
    """Rebuild a Ceridwen prior from the string ``write_result_h5`` stored.

    ``Uniform`` is stored as JSON (``serialize``); other priors as ``repr``.
    """
    from ceridwen.sampler import priors as prior_module

    text = text.strip()
    if text.startswith("{"):
        payload = json.loads(text)
        cls = getattr(prior_module, payload.pop("type"))
        payload.pop("name", None)
        return cls(**payload)
    match = _REPR_PRIOR.match(text)
    if match is None:
        raise ValueError(f"unrecognised prior text: {text!r}")
    cls = getattr(prior_module, match.group(1))
    kwargs = {}
    for part in filter(None, (p.strip() for p in match.group(2).split(","))):
        key, _, value = part.partition("=")
        kwargs[key.strip()] = float(value)
    return cls(**kwargs)


def describe_prior(prior) -> str:
    """One-line human description of a prior object (from its own ``params``)."""
    name = type(prior).__name__
    params = getattr(prior, "params", {})
    if name in ("Uniform", "TopHat"):
        return f"Uniform({float(params['low']):.4g}, {float(params['high']):.4g})"
    inner = ", ".join(f"{k}={float(v):.4g}" for k, v in params.items())
    return f"{name}({inner})"


def load_ssp():
    from ceridwen.ssps import SSPDataAfe, fetch_grid

    return SSPDataAfe.load(fetch_grid(GRID_NAME))


def merged_theta(theta: dict) -> dict:
    """``theta`` with a stored ``Z`` (log10 Z) as ``logzsol``."""
    if "Z" not in theta:
        return theta
    return {("logzsol" if k == "Z" else k): (v - STORED_LOG10_ZSUN if k == "Z" else v) for k, v in theta.items()}


def rebuild_model(galaxy: GalaxyResult, ssp, extra_observations=()):
    """Rebuild the fitting notebook's ``SedModel`` and joint likelihood.

    Returns ``(model, likelihood, csp)``. Priors, initial values, redshift,
    observations and the calibration polynomial (order and prior width) come
    from the stored files; the CSP switches and smoothing convention come from
    the module constants (not persisted). The dust index is fixed at
    ``FIXED_DUST_INDEX`` unless the fit sampled it.
    ``extra_observations`` are appended to the model (predicted, not fitted),
    e.g. a ``StellarIndices`` set measured on the same broadened spectrum.
    """
    import jax.numpy as jnp
    from ceridwen import Cosmology
    from ceridwen.broadening import Instrument, Kinematics
    from ceridwen.csp import CSPBasis_afe
    from ceridwen.likelihood import (
        DiagonalGaussianLikelihood,
        DiagonalNoiseModel,
        MultiObservationLikelihood,
        PolynomialCalibration,
    )
    from ceridwen.model import SedModel, logsfr_ratios_to_sfh
    from ceridwen.observation import Photometry, Spectrum

    calibration_order = int(galaxy.extra.get("calibration_order", 0) or 0)
    priors = {k: parse_prior(v) for k, v in galaxy.prior_text.items()}
    if "Z" in priors:
        z_prior = priors.pop("Z")
        priors["logzsol"] = type(z_prior)(  # capped at +0.25: upstream refuses logzsol > +0.25 with afe > +0.4 (decision 4)
            low=float(z_prior.params["low"]) - STORED_LOG10_ZSUN, high=min(float(z_prior.params["high"]) - STORED_LOG10_ZSUN, 0.25)
        )
    phot_obs = Photometry(
        filters=galaxy.phot["filters"], flux=galaxy.phot["flux"],
        uncertainty=galaxy.phot["uncertainty"], mask=galaxy.phot["mask"], name="photometry",
    )
    spec_obs = Spectrum(
        wavelength=galaxy.spec["wavelength"], flux=galaxy.spec["flux"],
        uncertainty=galaxy.spec["uncertainty"], mask=galaxy.spec["mask"],
        instrument=getattr(Instrument, galaxy.spec["instrument"][0])(galaxy.spec["instrument"][1],
                                                                     wave=galaxy.spec["instrument"][2]),
        projector="chain", name="spectrum",
    )
    lookback = galaxy.sfh_edges_gyr
    csp = CSPBasis_afe(
        ssp,
        theta={
            "lookback_time": jnp.asarray(lookback),
            "sfh": jnp.ones(len(lookback) - 1),
            "logzsol": jnp.array([-1.85 - STORED_LOG10_ZSUN]),
            "afe": jnp.array([0.2]),
            "diffuse_tau_kc": jnp.array([0.1]),
            "diffuse_dust_index": jnp.array([FIXED_DUST_INDEX]),
        },
        zh_const=True, sfh_interp="step", add_dust=False, add_diffuse_dust=True,
        add_dust_emission=False, add_igm=False,
        track_zred_age=False, verbose=False, cosmo=Cosmology.planck18(),
    )

    def sfh_from_ratios(free_theta):
        # Stored fits: one ratio per node pair; each bin SFR is the mean of its two node SFRs.
        nodes = logsfr_ratios_to_sfh(free_theta["logsfr_ratios"], sfh_times_yr=np.asarray(csp.sfh_times))
        return 0.5 * (nodes[:-1] + nodes[1:])

    transforms = {"sfh": sfh_from_ratios}
    if "diffuse_dust_index" not in galaxy.theta_init:
        transforms["diffuse_dust_index"] = lambda free_theta: jnp.array([FIXED_DUST_INDEX])
    init = {k: jnp.asarray(v) for k, v in merged_theta(galaxy.theta_init).items()}
    model = SedModel(csp, observations=[phot_obs, spec_obs, *extra_observations], priors=priors,
                     transforms=transforms, free_param_init=init, zred=galaxy.z,
                     kinematics=Kinematics(sigma_gal=galaxy.sigma_star_kms), broaden_photometry=False)
    calibration = None
    if calibration_order > 0:
        calibration = PolynomialCalibration.from_spectrum(
            spec_obs, order=calibration_order,
            fit_constant=bool(galaxy.extra.get("calibration_fit_constant", False)),
            prior_sigma=galaxy.extra["calibration_prior_sigma"], marginalize=True,
        )
    likelihood = MultiObservationLikelihood(
        keys=("photometry", "spectrum"),
        likelihoods=(
            DiagonalGaussianLikelihood(),
            DiagonalGaussianLikelihood(noise_model=DiagonalNoiseModel(use_fractional=True),
                                       calibration=calibration),
        ),
    )
    return model, likelihood, csp


def theta_at(galaxy: GalaxyResult, index: int) -> dict:
    import jax.numpy as jnp

    return merged_theta({k: jnp.atleast_1d(jnp.asarray(galaxy.samples[k][index])) for k in galaxy.theta_init})


def max_likelihood_index(galaxy: GalaxyResult) -> int:
    return int(np.argmax(galaxy.log_likelihoods))


def likelihood_terms(model, likelihood, theta) -> dict:
    """Evaluate the fit's own likelihood at one theta and expose per-datum chi.

    Mirrors ``ceridwen.sampler.runner.run_sampler.loglike_fn``: the observation
    arrays are the model's, the prediction is ``model.predict(theta)`` and each
    ``DiagonalGaussianLikelihood`` receives the full theta as nuisance params.
    """
    predictions = model.predict(theta)
    total = 0.0
    out = {}
    for key, lhood in zip(likelihood.keys, likelihood.likelihoods):
        obs = model.obs_dict[key]
        lnl, aux = lhood(obs.flux, predictions[key], obs.uncertainty, obs.mask, params=theta)
        total = total + lnl
        out[key] = {
            "chi": np.asarray(aux.chi, dtype=float),
            "mu": np.asarray(predictions[key], dtype=float),
            "ndof": int(aux.ndof),
            "chi2": float(np.sum(np.asarray(aux.chi, dtype=float) ** 2)),
        }
    out["lnl"] = float(total)
    if "log_f_calib" in theta:
        out["f_calib"] = float(np.exp(np.asarray(theta["log_f_calib"]))[0])
    return out


# ----------------------------------------------------------------------------
# Chi-squared bookkeeping
# ----------------------------------------------------------------------------
def chi2_contributions(pull: np.ndarray, mask: np.ndarray) -> dict:
    """Per-datum chi^2, total, count and the cumulative fraction along the array."""
    pull = np.asarray(pull, dtype=float)
    mask = np.asarray(mask, dtype=bool)
    contrib = np.where(mask, pull**2, 0.0)
    total = float(contrib.sum())
    cumulative = np.cumsum(contrib)
    return {
        "contribution": contrib,
        "total": total,
        "n": int(mask.sum()),
        "cumulative": cumulative,
        "cumulative_fraction": cumulative / total if total > 0 else cumulative,
    }


def binned_mean_pull2(wave, pull, mask, width=BIN_WIDTH_AA):
    """Mean pull^2 of fitted pixels in fixed-width wavelength bins."""
    wave = np.asarray(wave, dtype=float)
    fitted = np.asarray(mask, dtype=bool)
    lo = np.floor(wave[fitted].min() / width) * width
    hi = (np.floor(wave[fitted].max() / width) + 1) * width   # strictly above the last pixel
    edges = np.arange(lo, hi + 0.5 * width, width)
    index = np.digitize(wave[fitted], edges) - 1              # 0 .. len(edges) - 2
    sums = np.bincount(index, weights=np.asarray(pull, dtype=float)[fitted] ** 2, minlength=len(edges) - 1)
    counts = np.bincount(index, minlength=len(edges) - 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(counts > 0, sums / counts, np.nan)
    return edges, mean, counts


def spectrum_mask_categories(galaxy: GalaxyResult) -> dict:
    """Why each native pixel is outside the likelihood.

    The notebook stores masked pixels with ``uncertainty == 1.0`` and
    ``flux == 0`` when they fail the quality/finite/positive-error test
    (``native_valid``); emission-line windows (+-1500 km/s around the rest
    lines) and the telluric band are masked afterwards on valid pixels.
    """
    from specutils.utils.wcs_utils import air_to_vac
    import astropy.units as u

    wave = galaxy.spec["wavelength"]
    fitted = galaxy.spec["mask"]
    bad = galaxy.spec["uncertainty"] == 1.0
    valid = ~bad
    emission = np.zeros_like(fitted)
    for line in REST_EMISSION_LINES:
        centre = line * (1.0 + galaxy.z)
        half = centre * EMISSION_MASK_DV_KMS / SPEED_OF_LIGHT_KMS
        emission |= np.abs(wave - centre) <= half
    tel_lo, tel_hi = air_to_vac(np.array(TELLURIC_AIR) * u.AA).to_value(u.AA)
    telluric = (wave >= tel_lo) & (wave <= tel_hi)
    other = valid & ~fitted & ~emission & ~telluric
    return {
        "fitted": fitted,
        "bad_pixel": bad,
        "emission_line": valid & emission & ~fitted,
        "telluric": valid & telluric & ~emission & ~fitted,
        "other_masked": other,
    }


# ----------------------------------------------------------------------------
# Formation times
# ----------------------------------------------------------------------------
def lookback_at_younger_fraction(edges, fracs, level):
    """Lookback time at which the mass *younger* than it is ``level`` of the total.

    Same construction as ``scripts/build_dr2_quiescent_summary.formation_times``:
    bins run young to old, the SFR is constant within a bin, so mass accumulates
    linearly in lookback time across the bin. Vectorised over draws.
    """
    edges = np.asarray(edges, dtype=float)
    fracs = np.atleast_2d(np.asarray(fracs, dtype=float))
    widths = np.diff(edges)
    younger = np.concatenate([np.zeros((len(fracs), 1)), np.cumsum(fracs, axis=1)], axis=1)
    rows = np.arange(len(fracs))
    inside = (younger[:, :-1] <= level) & (level <= younger[:, 1:])
    first = np.argmax(inside, axis=1)
    width = widths[first]
    base = younger[rows, first]
    span = np.maximum(younger[rows, first + 1] - base, 1e-300)
    with np.errstate(divide="ignore", invalid="ignore"):
        step = np.where(width > 0, (level - base) / span * width, 0.0)
    return edges[:-1][first] + np.clip(step, 0.0, width)


def formation_lookback_times(edges, fracs, levels=TX_LEVELS) -> dict:
    """``t_X``: lookback time by which X of the final mass had formed (mass older).

    ``t_X = lookback_at_younger_fraction(edges, fracs, 1 - X)`` per draw, so
    ``t_0.1 >= t_0.5 >= t_0.9``. Returns ``{X: draws}``.
    """
    return {level: lookback_at_younger_fraction(edges, fracs, 1.0 - level) for level in levels}


def cumulative_mass_older_than(edges, fracs, grid):
    """Fraction of the final mass formed earlier than each lookback time on ``grid``."""
    edges = np.asarray(edges, dtype=float)
    fracs = np.atleast_2d(np.asarray(fracs, dtype=float))
    younger_edges = np.concatenate([np.zeros((len(fracs), 1)), np.cumsum(fracs, axis=1)], axis=1)
    out = np.empty((len(fracs), len(grid)))
    for i in range(len(fracs)):
        out[i] = 1.0 - np.interp(grid, edges, younger_edges[i])
    return out


def quantiles(draws, q=(0.16, 0.5, 0.84)):
    return tuple(float(v) for v in np.quantile(np.asarray(draws, dtype=float), q))


def posterior_weights(galaxy: GalaxyResult) -> np.ndarray:
    """Normalised importance weights of the nested-sampling dead points."""
    w = np.exp(galaxy.log_weights - np.max(galaxy.log_weights))
    return w / w.sum()


def weighted_quantile(values, weights, q):
    """Quantile of a weighted sample (linear interpolation on the weighted CDF)."""
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    order = np.argsort(values)
    cdf = np.cumsum(weights[order])
    cdf = cdf / cdf[-1]
    return float(np.interp(q, cdf, values[order]))


@functools.cache
def _sfh_rates_fn():
    import jax
    from ceridwen.model import logsfr_ratios_to_sfh

    return jax.jit(jax.vmap(lambda r, t: logsfr_ratios_to_sfh(r, sfh_times_yr=t), in_axes=(0, None)))


def sfh_bin_rates(logsfr_ratios, times_yr) -> np.ndarray:
    """Unit-mass rates within bins, for both step and earlier node-based fits."""
    rates = np.asarray(_sfh_rates_fn()(np.asarray(logsfr_ratios, dtype=float), times_yr))
    if rates.shape[1] == len(times_yr):
        rates = 0.5 * (rates[:, :-1] + rates[:, 1:])
    return rates


@functools.cache
def _iron_bins_fn():
    """Reconstruct the iron coordinates used by the production chemical history."""
    import jax
    import jax.numpy as jnp
    from ceridwen.model import mass_mapped_beta, mass_mapped_zh

    def one(rate, times, feh, unit):
        initial = jnp.minimum(feh, -1.7328283 - np.log10(50.0) - STORED_LOG10_ZSUN)
        beta = mass_mapped_beta(unit, feh, initial, 0.5)
        return mass_mapped_zh(rate, times, feh, beta, initial, sfh_per_bin=True)

    return jax.jit(jax.vmap(one, in_axes=(0, None, 0, 0)))


def mist_age_support(galaxy: GalaxyResult) -> dict:
    """Check the missing MIST corner in fixed-grid alpha-MC fits with free [alpha/Fe].

    Dotter et al. (2026), section 2.1, and Ceridwen grid_metadata._A3_CORNER.
    Reconstruct the original nested samples so that restrictions act on
    individual histories. No samples or fit files are changed.
    """
    s = galaxy.samples
    w = posterior_weights(galaxy).ravel()
    t = galaxy.sfh_edges_gyr * 1e9
    feh = s["logzsol"].ravel()
    alpha = s["afe"].ravel()
    affected = np.zeros_like(w)
    ages = np.empty_like(w)
    # Fixed batch size keeps the compiled shape independent of the number of dead points.
    for start in range(0, len(w), 2048):
        rows = slice(start, start + 2048)
        n = len(w[rows])
        ix = np.minimum(start + np.arange(2048), len(w) - 1)
        if "logsfr_ratios" in s:
            rates = sfh_bin_rates(s["logsfr_ratios"][ix], t)
        else:
            from scipy.special import gammainc

            elapsed = np.maximum(0, s["onset_gyr"][ix].reshape(-1, 1) - galaxy.sfh_edges_gyr)
            cdf = gammainc(2.0, elapsed / s["tau_gyr"][ix].reshape(-1, 1))
            rates = -np.diff(cdf) / (cdf[:, :1] * np.diff(t))
            if "log_recent_fraction" in s:
                fraction = 10.0 ** s["log_recent_fraction"][ix].reshape(-1, 1)
                recent = np.diff(np.clip(t, 6.3e6, 2e9)) / ((2e9 - 6.3e6) * np.diff(t))
                rates = (1 - fraction) * rates + fraction * recent
        ages[rows] = (rates[:n] * np.diff(t)) @ (0.5e-9 * (t[1:] + t[:-1]))
        if "zh_beta_unit" in s:
            bins = _iron_bins_fn()(rates, t, feh[ix], s["zh_beta_unit"].ravel()[ix])
            mass = rates[:n] * np.diff(t)
            affected[rows] = np.sum(np.where(np.asarray(bins)[:n] > 0.25, mass, 0.), axis=1)
        else:
            affected[rows] = feh[rows] > 0.25
    affected[alpha <= 0.4] = 0
    positive = w > 0
    keep = positive & (affected == 0)
    wk = w[keep]
    return {
        "excluded_probability": float(w[affected > 0].sum()),
        "mean_unsupported_mass_fraction": float(w @ affected),
        "retained_ess": float(wk.sum() ** 2 / (wk @ wk)) if wk.size else 0.0,
        "age_gyr": weighted_quantile(ages[positive], w[positive], 0.5),
        "supported_age_gyr": weighted_quantile(ages[keep], wk, 0.5) if wk.size else np.nan,
    }


def single_population_predictor(ssp, observation, cn_response, grid_cosmology,
                                redshift, dispersion_kms, max_age_gyr, *, recent=False):
    """Return the stellar spectrum and its derivatives.

    Parameters are age (Gyr), Fe/H, alpha/Fe, C/Fe, N/Fe (dex) and
    dispersion (km/s). Interpolate in linear age between adjacent SSPs.
    The fixed grid must extend through the cell above max_age_gyr.
    With recent=True the seventh parameter is the fraction of formed
    mass in a constant rate between 6.3 Myr and 2 Gyr.
    """
    import jax
    import jax.numpy as jnp
    from ceridwen.broadening import Kinematics
    from ceridwen.csp import CSPBasis_afe
    from ceridwen.model import SedModel

    nodes = 10.**np.asarray(ssp.ssp_lg_age_gyr, dtype=float)
    mid = 0.5 * (nodes[1:] + nodes[:-1])
    # Each bin after the empty initial interval covers exactly one SSP cell.
    first = np.searchsorted(nodes, 0.1, side="right")
    last = np.searchsorted(nodes, max_age_gyr)
    edges = np.r_[0., mid[first - 1:last + 1]]
    if recent:
        edges = np.unique(np.r_[edges, .0063, 2.])
        recent_mass = jnp.asarray(np.diff(np.clip(edges, .0063, 2.)) / 1.9937)
    # If the 2 Gyr edge splits an SSP cell, both pieces have that SSP.
    bins = jnp.asarray(np.searchsorted(edges, nodes[first:last + 1]) - 1)
    age = jnp.asarray(nodes[first:last + 1])
    duration = jnp.asarray(1.e9 * np.diff(edges))
    theta = dict(logzsol=jnp.array([-.15]), afe=jnp.array([.2]), sfh=jnp.ones_like(duration))
    basis = CSPBasis_afe(
        ssp, theta=dict(lookback_time=jnp.asarray(edges), **theta), zh_const=True,
        sfh_interp="step", add_dust=False, add_diffuse_dust=False, abundance_response=copy(cn_response),
        add_dust_emission=False, add_igm=False, track_zred_age=False, cosmo=grid_cosmology, verbose=False,
    )
    # SedModel installs its projector on the observation. A later mock model
    # can otherwise replace the free dispersion before the first JAX trace.
    init = dict(theta, cfe=jnp.array([0.]), nfe=jnp.array([0.]),
                sigma_smooth=jnp.array([dispersion_kms]), logmass=jnp.array([11.]))
    model = SedModel(
        basis, observations=[copy(observation)], free_param_init=init, zred=float(redshift),
        lumdist_mpc=1000., broaden_photometry=False,
        kinematics=Kinematics(sigma_gal="sigma_smooth", sigma_max=600.),
    )

    def predict(x):
        hi = jnp.clip(jnp.searchsorted(age, x[0], method="compare_all"), 1, len(age) - 1)
        frac = (x[0] - age[hi - 1]) / (age[hi] - age[hi - 1])
        mass = jnp.zeros_like(duration).at[bins[hi - 1]].set(1. - frac).at[bins[hi]].set(frac)
        if recent:
            mass = (1. - x[6]) * mass + x[6] * recent_mass
        pars = dict(sfh=mass / duration, logzsol=x[1:2], afe=x[2:3], cfe=x[3:4],
                    nfe=x[4:5], sigma_smooth=x[5:6], logmass=init["logmass"])
        flux = model.predict(pars)["spectrum"]
        return flux, flux

    gradient = jax.jit(jax.jacfwd(predict, has_aux=True))

    def prediction(parameters):
        derivatives, flux = gradient(jnp.asarray(parameters, dtype=float))
        return np.asarray(flux, dtype=float), np.asarray(derivatives, dtype=float)

    return prediction


def burst_spectral_responses(ssp, observation, cn_response, grid_cosmology, redshift,
                             dispersion_kms, rest_wave, references, *, recent_fractions=None,
                             derivative_count=None, on_ssp_grid=False):
    """Ceridwen spectra and local derivatives on the observed pixels.

    Each reference is (age Gyr, width Gyr, Fe/H, alpha/Fe, C/Fe, N/Fe).
    Rectangular bursts have constant composition. A free continuum in
    project_spectral_response absorbs the common flux normalization.
    Columns are burst age, the four abundances, dispersion and velocity.
    Optional recent_fractions gives one formed mass fraction per reference
    (or a common scalar) between 6.3 Myr and 2 Gyr at constant rate. This
    appends the derivative with respect to that fraction at fixed burst age.
    Set derivative_count to the number of leading references that need
    derivatives. Subsequent trials return (spectrum, None) on the same grid.
    For many trials, on_ssp_grid integrates each burst directly on the SSP
    age cells. Its spectra are evaluated in batches of sixteen.
    """
    import jax
    import jax.numpy as jnp
    from astropy.constants import c
    from ceridwen.broadening import Kinematics
    from ceridwen.csp import CSPBasis_afe
    from ceridwen.model import SedModel

    variants, widths, fractions = [], [], []
    count = 13 if recent_fractions is None else 15
    if derivative_count is None:
        derivative_count = len(references)
    if recent_fractions is not None:
        recent_fractions = np.broadcast_to(recent_fractions, (len(references),))
    for i, (age, width, feh, afe, cfe, nfe) in enumerate(references):
        step = 0.2 if age <= 1 else 0.5 if age <= 3 else 1.0
        center = np.array([age, feh, afe, cfe, nfe, float(dispersion_kms)])
        if i >= derivative_count:
            variants.append(center)
            widths.append(width)
            if recent_fractions is not None:
                fractions.append(recent_fractions[i])
            continue
        delta = np.diag([step, 0.1, 0.1, 0.1, 0.1, 20.0])
        variants.extend(np.vstack([center, center + delta, center - delta]))
        widths.extend([width] * count)
        if recent_fractions is not None:
            f = recent_fractions[i]
            variants.extend([center, center])
            fractions.extend([f] * 13 + [min(1., f + .001), max(0., f - .001)])
    pars = np.asarray(variants)
    width = np.asarray(widths)
    lo, hi = pars[:, 0] - width / 2, pars[:, 0] + width / 2
    # A common step grid represents every burst edge, including those
    # in the central difference. CSPBasis_afe uses Gyr for edges and yr for rates.
    if on_ssp_grid:
        # The fitted step basis assigns masses to the nearest SSP age.
        # Integrate every trial on the same SSP cells before broadening.
        nodes = 10. ** np.asarray(ssp.ssp_lg_age_gyr, dtype=float)
        mid = (nodes[:-1] + nodes[1:]) / 2.
        end = max(hi) + .2
        edges = np.r_[0., mid[mid < end], end]
    else:
        edges = np.unique(np.round(np.r_[0., lo, hi, max(hi) + 0.2], 9))
        if recent_fractions is not None:
            edges = np.unique(np.r_[edges, .0063, 2.])
    duration = np.diff(np.clip(edges, lo[:, None], hi[:, None]), axis=1)
    masses = duration / width[:, None]
    if recent_fractions is not None:
        young = np.diff(np.clip(edges, .0063, 2.)) / 1.9937
        f = np.asarray(fractions)[:, None]
        masses = (1. - f) * masses + f * young
    rates = masses / np.diff(edges) / 1e9
    names = ("logzsol", "afe", "cfe", "nfe", "sigma_smooth")
    batch = {key: jnp.asarray(pars[:, i:i+1]) for i, key in enumerate(names, 1)}
    batch.update(sfh=jnp.asarray(rates), logmass=jnp.full((len(pars), 1), 11.0))
    init = {k: v[0] for k, v in batch.items()}
    theta = {name: init[name] for name in ("sfh", "logzsol", "afe")}
    basis = CSPBasis_afe(
        ssp, theta=dict(lookback_time=jnp.asarray(edges), **theta), zh_const=True,
        sfh_interp="step", add_dust=False, add_diffuse_dust=False, abundance_response=copy(cn_response),
        add_dust_emission=False, add_igm=False, track_zred_age=False, cosmo=grid_cosmology, verbose=False,
    )
    model = SedModel(
        basis, observations=[copy(observation)], free_param_init=init, zred=float(redshift),
        lumdist_mpc=1000., broaden_photometry=False,
        kinematics=Kinematics(sigma_gal="sigma_smooth", sigma_max=float(dispersion_kms) + 25),
    )
    def predict(row):
        return model.predict(row)["spectrum"]

    if on_ssp_grid:
        flux = np.asarray(jax.jit(lambda b: jax.lax.map(predict, b, batch_size=16))(batch))
    else:
        flux = np.asarray(jax.jit(jax.vmap(predict))(batch))
    responses = []
    split = derivative_count * count
    references_flux = flux[:split].reshape(-1, count, len(rest_wave))
    for i, (param, prediction) in enumerate(zip(pars[:split].reshape(-1, count, 6), references_flux)):
        spacing = (param[1:7] - param[7:13]).diagonal()
        grad = (prediction[1:7] - prediction[7:13]) / spacing[:, None]
        reference = prediction[0]
        velocity = -np.gradient(reference, rest_wave) * rest_wave / c.to_value("km/s")
        columns = [grad.T, velocity]
        if recent_fractions is not None:
            upper, lower = fractions[i * count + 13:i * count + 15]
            columns.append((prediction[13] - prediction[14]) / (upper - lower))
        responses.append((reference, np.column_stack(columns)))
    responses.extend((spectrum, None) for spectrum in flux[split:])
    return responses


def _gradient_spectrum(galaxy, response):
    """Observed instrument, nuisance lines and fixed-age grid for a differential fit."""
    import jax.numpy as jnp
    from ceridwen import Cosmology
    from ceridwen.broadening import Instrument
    from ceridwen.cosmology import age_gyr
    from ceridwen.likelihood import EmissionLineColumns
    from ceridwen.observation import Spectrum
    from scipy.optimize import brentq

    data = galaxy.spec
    kind, value, wave = data["instrument"]
    spectrum = Spectrum(
        wavelength=data["wavelength"], flux=data["flux"], uncertainty=data["uncertainty"],
        mask=data["mask"], instrument=getattr(Instrument, kind)(value, wave=wave),
        projector="chain", name="spectrum",
    )
    z, sigma = galaxy.z, galaxy.sigma_star_kms
    lines = EmissionLineColumns.from_spectrum(
        spectrum, z, sigma_gas_kms=sigma, sigma_key="sigma_smooth",
        sps_home=str(PROJECT_ROOT / "external/fsps"),
    )
    gas = np.asarray(lines.columns(dict(sigma_smooth=jnp.array([sigma]), zred=jnp.array([z]))))
    cn = copy(response)
    cn.sigma_catalog = sigma
    rest = data["wavelength"] / (1. + z)
    # Ceridwen checks the last template edge even for a central difference.
    # Use the same fixed time support as the saved fit. The predictor fixes the distance.
    om = Cosmology.planck18().Om0
    h0 = brentq(lambda h: float(age_gyr(z, Cosmology.flat(h, om))) - galaxy.sfh_edges_gyr[-1], 10., 200.)
    return spectrum, cn, Cosmology.flat(round(h0, 4), om), rest, gas


def legac_gradient_cells(galaxy, masks, edges, ssp, response, references, shifts, histories):
    """Evaluate each one-Gyr burst once for both LEGA-C wavelength groupings."""
    from src.chronometer import project_spectral_response

    spectrum, cn, grid, rest, gas = _gradient_spectrum(galaxy, response)
    data = galaxy.spec
    bursts = [(age, 1., *chem) for age, *chem in references]
    trials = [(age + dt, width, *chem) for age, width, *chem in bursts for dt in np.r_[shifts, histories]]
    n = len(bursts)
    models = burst_spectral_responses(
        ssp, spectrum, cn, grid, galaxy.z, galaxy.sigma_star_kms, rest, bursts + trials,
        derivative_count=n, on_ssp_grid=True,
    )
    predicted = np.stack([v[0] for v in models[n:]]).reshape(n, len(shifts) + len(histories), -1)
    # The last columns test a flat and a coeval population at each other reference.
    zero = np.argmin(abs(shifts))
    comparisons = []
    for i in range(n):
        alternate = np.roll(np.arange(n), -i)[1:]
        cross = predicted[alternate][:, [zero, len(shifts)]].reshape(-1, len(rest))
        comparisons.append(np.vstack([predicted[i], cross]))
    return np.stack([
        np.stack([
            project_spectral_response(
                rest, data["flux"], data["uncertainty"], mask, star, responses, gas, edges, trials=predictions,
            ).astype(np.float32)
            for (star, responses), predictions in zip(models[:n], comparisons, strict=True)
        ]) for mask in masks
    ])


def sdss_gradient_cells(galaxy, mask, edges, ssp, response, reference, recent_fractions, residual, *, shifts=None):
    """Project SDSS spectra on matched cells at a common, independently measured population.

    The last two response columns are the recent mass fraction and the
    amplitude of a rest-frame fractional residual. Keep the total mean age
    fixed when moving the reference mass between the burst and recent stars.
    The reference may be one vector or one vector per fraction.
    If supplied, shifts gives a list of changes in burst age in Gyr.
    The projected trial spectra follow the derivative columns.
    """
    from src.chronometer import project_spectral_response, spectral_divisor

    spectrum, cn, grid, rest, gas = _gradient_spectrum(galaxy, response)
    data = galaxy.spec
    z, sigma = galaxy.z, galaxy.sigma_star_kms
    references = np.broadcast_to(reference, (len(recent_fractions), 5))
    bursts = [
        ((age - f * 1.00315) / (1. - f), .5, *abundances)
        for (age, *abundances), f in zip(references, recent_fractions, strict=True)
    ]
    n = len(bursts)
    fractions = list(recent_fractions)
    if shifts is not None:
        for age0, width, *chem in bursts[:n]:
            bursts.extend((age0 + shift, width, *chem) for shift in shifts)
        fractions.extend(np.repeat(recent_fractions, len(shifts)))
    models = burst_spectral_responses(
        ssp, spectrum, cn, grid, z, sigma, rest, bursts,
        recent_fractions=fractions, derivative_count=n, on_ssp_grid=shifts is not None,
    )
    template = spectral_divisor(rest, *residual) - 1.
    trials = [None] * n
    if shifts is not None:
        trials = np.stack([p[0] for p in models[n:]]).reshape(n, len(shifts), -1)
    return np.stack([
        project_spectral_response(
            rest, data["flux"], data["uncertainty"], mask, star,
            np.column_stack((derivatives, star * template)), gas, edges, trials=trial,
            arm_join=data.get("arm_join"),
        ).astype(np.float32)
        for (star, derivatives), trial in zip(models[:n], trials, strict=True)
    ])


def _light_moments(basis, luminosity):
    """Luminosity and age times luminosity per unit formed mass in each SFH bin."""
    times = np.asarray(basis.sfh_times)
    dt = np.diff(times)
    duration = np.asarray(basis._make_sfh_bin_to_age_operator())
    # The SSP is constant within its age cell. Its age contribution uses the
    # midpoint of the intersection with the SFH bin, even at a partial edge.
    left = np.maximum(times[:-1, None], np.asarray(basis._ssp_voronoi_lo))
    right = np.minimum(times[1:, None], np.asarray(basis._ssp_voronoi_hi))
    midpoint_gyr = (left + right) * 0.5e-9
    fraction = duration.T / dt
    return np.stack([luminosity @ fraction, luminosity @ (fraction * midpoint_gyr.T)], axis=-1)


@functools.lru_cache(maxsize=4)
def _optical_grid(edges_gyr):
    """Integrate the parent stellar grid over the original LEGA-C rest window."""
    from ceridwen.cosmology import Cosmology
    from ceridwen.csp import CSPBasis_afe
    from scipy.interpolate import RegularGridInterpolator

    ssp = load_ssp()
    wave = np.asarray(ssp.ssp_wave)
    use = (wave >= 4074.5) & (wave <= 4666.1)
    # Relative light in a frequency interval. The common factor c cancels.
    luminosity = np.trapezoid(np.asarray(ssp.ssp_flux)[..., use], x=-1. / wave[use], axis=-1)
    n = len(edges_gyr) - 1
    # The bin operator needs a clock longer than the 15 Gyr grid. No distance,
    # redshift or cosmic age is used to calculate either moment.
    basis = CSPBasis_afe(
        ssp, theta=dict(lookback_time=np.asarray(edges_gyr), sfh=np.ones(n),
                        logzsol_bins=np.zeros(n), afe=np.array([0.])),
        zh_const=False, sfh_interp="step", add_dust=False, add_diffuse_dust=False,
        add_dust_emission=False, add_igm=False, track_zred_age=False,
        cosmo=Cosmology.flat(35., 0.30966), verbose=False,
    )
    axes = (np.asarray(ssp.ssp_afe), np.asarray(basis.zmet), np.arange(n))
    return RegularGridInterpolator(axes, _light_moments(basis, luminosity))


def optical_light_draws(galaxy: GalaxyResult) -> tuple[np.ndarray, np.ndarray]:
    """Intrinsic 4074.5–4666.1 Å age (Gyr) and [Fe/H] for the stored production SFH draws.

    Use the stellar library alone, without attenuation, gas or differential C/N
    corrections. Average linear Fe/H before taking its logarithm.
    """
    from scipy.special import softmax

    mass = galaxy.mass_fraction_draws
    edges = galaxy.sfh_edges_gyr
    weights = softmax(galaxy.log_weights.ravel())
    # Reproduce cells 12 and 20 so each history has its own abundance draws.
    rows = np.random.default_rng(galaxy.seed + 1).choice(len(weights), size=2000, p=weights)
    indices = rows[np.linspace(0, len(rows) - 1, len(mass), dtype=int)]
    samples = galaxy.samples
    alpha = samples["afe"].ravel()[indices, None]
    feh = samples["logzsol"].ravel()[indices]
    if "zh_beta_unit" in samples:
        t = edges * 1.e9
        unit = samples["zh_beta_unit"].ravel()[indices]
        bins = np.asarray(_iron_bins_fn()(mass / np.diff(t), t, feh, unit))
    else:
        bins = feh[:, None]
    light = _optical_grid(tuple(edges))((alpha, bins, np.arange(mass.shape[1])))
    total, first = (mass[..., None] * light).sum(axis=1).T
    iron = np.sum(mass * light[..., 0] * 10.**bins, axis=1) / total
    return first / total, np.log10(iron)


def prior_unit_values(values, prior) -> np.ndarray:
    """u = F_prior(theta): the prior CDF of each sample, so the prior becomes Uniform(0, 1)."""
    return np.clip(np.asarray(prior.inverse_unit_transform(np.asarray(values, dtype=float)), dtype=float), 0.0, 1.0)


def marginal_kl_bits(unit_values, weights, bins=40) -> float:
    """D_KL(posterior || prior) of one parameter in bits, from weighted samples.

    ``unit_values`` are the samples mapped through the prior CDF (``prior_unit_values``).
    KL is unchanged by that map, and the prior density becomes 1 on [0, 1], so
    D_KL = sum_i P_i log2(P_i / du_i) over a histogram of u: ``bins`` equal bins across
    the weighted 0.05-99.95% range plus one outer bin each side.
    """
    u = np.asarray(unit_values, dtype=float)
    w = np.asarray(weights, dtype=float)
    lo, hi = (weighted_quantile(u, w, q) for q in (0.0005, 0.9995))
    edges = np.unique(np.concatenate([[0.0], np.linspace(lo, hi, bins + 1), [1.0]]))
    mass, _ = np.histogram(u, bins=edges, weights=w)
    mass = mass / mass.sum()
    keep = mass > 0
    return float(np.sum(mass[keep] * np.log2(mass[keep] / np.diff(edges)[keep])))


def posterior_median_f_calib(galaxy: GalaxyResult) -> float:
    """Posterior median of the calibration floor, matching the notebook's equal-weight median."""
    return float(np.exp(weighted_quantile(galaxy.samples["log_f_calib"], posterior_weights(galaxy), 0.5)))


# ----------------------------------------------------------------------------
# Model parameter block (generated from the objects)
# ----------------------------------------------------------------------------
def _fmt_array(values, digits=4) -> str:
    return "[" + ", ".join(f"{float(v):.{digits}g}" for v in np.atleast_1d(values)) + "]"


def model_parameter_block(model, ssp, likelihood, settings: dict, seed: int) -> str:
    """Plain-text statement of the model, read from the live objects only."""
    import jax.numpy as jnp

    csp = model.csp
    lines = ["MODEL PARAMETERS (generated from the SedModel object)"]
    # --- stellar population grid
    imf = getattr(ssp, "imf_type", None)
    lines += [
        "Stellar population grid",
        f"  library: {getattr(ssp, 'spec_library', None)}; isochrones: {getattr(ssp, 'isoc_type', None)}; "
        f"IMF: imf_type={imf} ({IMF_NAMES.get(imf, 'unknown')}); schema {getattr(ssp, 'schema_version', None)}",
        f"  grid axes: [alpha/Fe] {_fmt_array(np.asarray(ssp.ssp_afe), 3)}; [Fe/H] {len(np.asarray(ssp.ssp_lgmet))} nodes "
        f"[{float(np.min(ssp.ssp_lgmet)) + FEH_OFFSET:.3f}, {float(np.max(ssp.ssp_lgmet)) + FEH_OFFSET:.3f}] (grid Z + {FEH_OFFSET}); "
        f"log10(age/Gyr) {len(np.asarray(ssp.ssp_lg_age_gyr))} nodes; wavelength {len(np.asarray(ssp.ssp_wave))} pts "
        f"[{float(np.min(ssp.ssp_wave)):.0f}, {float(np.max(ssp.ssp_wave)):.0f}] A",
    ]
    # --- SFH
    nodes_gyr = np.asarray(csp.sfh_times, dtype=float) / 1e9
    sfh_transform = model.transforms.get("sfh")
    sfh_params = ("onset_gyr, tau_gyr (delayed exponential)" if "onset_gyr" in model.param_names else
                  f"logsfr_ratios[{len(model.theta_init['logsfr_ratios'])}] = log10(SFR_i / SFR_i+1)")
    if "log_recent_fraction" in model.param_names:
        sfh_params += ", log_recent_fraction (log10 formed mass fraction at constant SFR from 6.3 to 2000 Myr)"
    lines += [
        "Star-formation history",
        f"  form: piecewise-constant SFR ('{csp.sfh_interp}' interpolation) on {len(nodes_gyr) - 1} lookback bins; "
        f"metallicity history: {'constant Z' if csp.zh_const else 'time-varying zh'}",
        f"  bin edges (lookback, Gyr): {_fmt_array(nodes_gyr, 4)}",
        f"  free parameters: {sfh_params}, transform "
        f"'{getattr(sfh_transform, '__name__', repr(sfh_transform))}' -> unit-mass SFH (integral 1 Msun); "
        f"logmass scales the total formed mass",
    ]
    # --- free parameters and priors
    lines.append("Free parameters and priors")
    for name in sorted(model.param_names):   # sorted: a stored block must equal a rebuilt one
        init = model.theta_init[name]
        prior = model.priors.get(name)
        lines.append(
            f"  {name}: shape {tuple(np.shape(init))}; prior {describe_prior(prior) if prior is not None else 'none (improper flat)'}; "
            f"init {_fmt_array(init, 4)}"
        )
    # --- fixed and derived
    lines.append("Fixed and derived quantities")
    redshift_state = ("sampled as zred" if "zred" in model.param_names
                      else f"fixed at z = {model.zred:.6f} (SedModel.zred)")
    lines.append(f"  redshift: {redshift_state}; SFH age grid tracks z: {bool(csp.track_zred_age)}")
    for derived, fn in model.transforms.items():
        if derived == "sfh":
            continue
        try:
            value = np.asarray(fn(model.theta_init), dtype=float)
            lines.append(f"  {derived}: fixed by transform '{getattr(fn, '__name__', 'lambda')}' = {_fmt_array(value, 4)}")
        except Exception as error:  # noqa: BLE001 - report, do not hide
            lines.append(f"  {derived}: transform '{getattr(fn, '__name__', 'lambda')}' (value not evaluable: {error})")
    # --- dust, nebular, IGM
    diff = getattr(csp, "diff_dust", None)
    law = diff.law_names_resolved[0] if diff is not None else "none"
    dust_params = list(getattr(diff, "dust_param_names", [])) if diff is not None else []
    lines += [
        "Dust, nebular emission, IGM",
        f"  diffuse attenuation: law '{law}', parameters {dust_params}; birth-cloud (age-dependent) dust: "
        f"{bool(getattr(csp, '_has_age_dependent_dust', False))}; dust emission: {bool(getattr(csp, '_has_dust_emission', False))}",
        f"  nebular emission: {'none' if 'noneb' in csp.get_spectrum.__name__ else 'included'} (spectrum model '{csp.get_spectrum.__name__}')",
        f"  IGM absorption: {'none' if getattr(csp, 'igm', None) is None else type(csp.igm).__name__}",
        f"  cosmology: {csp.cosmo!r}",
    ]
    # --- observations and calibration
    lines.append("Observations and calibration")
    for obs in model.observations:
        kind = type(obs).__name__
        mask = np.asarray(obs.mask, dtype=bool)
        if kind == "Photometry":
            lines.append(f"  {obs.name}: {kind}, {len(obs.filternames)} bands, {int(mask.sum())} fitted; filters {obs.filternames}")
        else:
            wave = np.asarray(obs.wavelength, dtype=float)
            width = np.asarray(obs.instrument.value)
            width_text = f"{float(width):.0f}" if width.ndim == 0 else f"{width.min():.2f}-{width.max():.2f} per pixel"
            lines.append(
                f"  {obs.name}: {kind}, {int(mask.sum())} of {len(mask)} native pixels fitted, "
                f"{wave[mask].min():.0f}-{wave[mask].max():.0f} A observed; instrument {obs.instrument.kind} = "
                f"{width_text}; projector '{obs.projector}'; stellar sigma_gal {_sigma_gal(model)}; "
                f"photometry broadened: {model.broaden_photometry}"
            )
    for key, lhood in zip(likelihood.keys, likelihood.likelihoods):
        nm = lhood.noise_model
        terms = []
        if getattr(nm, "use_fractional", False):
            prior = model.priors.get("log_f_calib")
            bounds = ""
            if prior is not None and "low" in prior.params:
                bounds = f" in [{100 * np.exp(float(prior.params['low'])):.3g}%, {100 * np.exp(float(prior.params['high'])):.3g}%]"
            terms.append(f"model-scaled fractional floor f_calib*|mu| (log_f_calib free{bounds})")
        if getattr(nm, "use_data_fractional", False):
            terms.append("data-scaled fractional floor")
        if getattr(nm, "use_jitter", False):
            terms.append("additive jitter")
        lines.append(f"  likelihood[{key}]: {type(lhood).__name__} with {type(nm).__name__}: "
                     f"var = sigma_obs^2" + (" + " + " + ".join(terms) if terms else " (no extra terms)"))
        calibration = getattr(lhood, "calibration", None)
        if calibration is not None:
            lines.append(f"  likelihood[{key}] calibration polynomial: {calibration!r}")
        elif key == "spectrum":
            lines.append(f"  likelihood[{key}] calibration polynomial: none")
    if "spectrum_scaling" in model.priors:
        lines.append(f"  spectrum normalisation: free multiplicative spectrum_scaling, prior {describe_prior(model.priors['spectrum_scaling'])}")
    # --- sampler
    lines += [
        "Sampler",
        f"  {settings.get('sampler_name', 'blackjax.nss')}: num_live {settings.get('num_live')}, num_inner_steps {settings.get('num_inner_steps')}, "
        f"num_delete {settings.get('num_delete')}, logZ_tol {settings.get('logZ_tol')}; random seed {seed}",
    ]
    return "\n".join(lines)


def _sigma_gal(model) -> str:
    sigma = model.kinematics.sigma_gal
    return f"sampled as {sigma}" if isinstance(sigma, str) else f"{float(sigma):.1f} km/s fixed"


def model_stamp(model, ssp, likelihood, settings: dict, seed: int) -> str:
    """Compact one-paragraph version of the block for figure footers."""
    csp = model.csp
    nodes = np.asarray(csp.sfh_times, dtype=float) / 1e9
    diff = getattr(csp, "diff_dust", None)
    law = diff.law_names_resolved[0] if diff is not None else "none"
    priors = "; ".join(f"{k} {describe_prior(model.priors[k])}" for k in sorted(model.priors))
    fixed = []
    for derived, fn in model.transforms.items():
        if derived != "sfh":
            fixed.append(f"{derived}={float(np.asarray(fn(model.theta_init))[0]):g}")
    spec = next((o for o in model.observations if type(o).__name__ == "Spectrum"), None)
    spec_txt = (f"{spec.instrument.kind}={float(spec.instrument.value):.0f}, sigma*={_sigma_gal(model)}"
                if spec is not None else "no spectrum")
    imf = getattr(ssp, "imf_type", None)
    return (
        f"SFH: {len(nodes) - 1} step bins, edges {_fmt_array(nodes, 3)} Gyr lookback | priors: {priors} | fixed: {', '.join(fixed)}, "
        f"z={model.zred:.4f} | dust: diffuse '{law}', no birth-cloud, no emission | nebular: "
        f"{'none' if 'noneb' in csp.get_spectrum.__name__ else 'yes'} | IGM: {'none' if getattr(csp, 'igm', None) is None else 'yes'} | "
        f"IMF: {IMF_NAMES.get(imf, imf)} ({getattr(ssp, 'spec_library', '?')}, {getattr(ssp, 'isoc_type', '?')}) | spectrum: {spec_txt}, "
        f"var = sigma^2 + (f_calib |mu|)^2 | sampler: {settings.get('sampler_name', 'nss')} live {settings.get('num_live')}, "
        f"steps {settings.get('num_inner_steps')}, delete {settings.get('num_delete')}, logZ_tol {settings.get('logZ_tol')}, seed {seed}"
    )


def _footer(fig, stamp: str):
    import textwrap

    text = "\n".join(textwrap.wrap("Model: " + stamp, width=175))
    fig.text(0.01, 0.005, text, ha="left", va="bottom", fontsize=5.6, color="#333333", family="monospace")


# ----------------------------------------------------------------------------
# Figures
# ----------------------------------------------------------------------------
def _band_labels(filters):
    short = {
        "cfht_megacam_us_9301": "u*", "subaru_suprimecam_B": "B", "subaru_suprimecam_V": "V",
        "subaru_suprimecam_rp": "r+", "subaru_suprimecam_ip": "i+", "subaru_suprimecam_zp": "z+",
        "vista_vircam_Y": "Y", "vista_vircam_J": "J", "vista_vircam_H": "H", "vista_vircam_Ks": "Ks",
        "spitzer_irac_ch1": "3.6um", "spitzer_irac_ch2": "4.5um",
    }
    return [short.get(f, f) for f in filters]


def plot_photometric_chi2(galaxy: GalaxyResult, model=None, like_ml: dict | None = None,
                          stamp: str = "", out: Path | None = None):
    """Per-band pull and chi^2 contribution against wavelength."""
    dp = galaxy.derived_phot
    mask = dp["mask"].astype(bool)
    wave = dp["wavelength"] / 1e4
    labels = _band_labels(galaxy.phot["filters"])
    pull_stored = dp["pull"]
    stored = chi2_contributions(pull_stored, mask)
    n = stored["n"]
    if model is not None:
        phot_obs = model.obs_dict["photometry"]
        blue = np.array([float(f.blue_edge) for f in phot_obs.filterset.filters]) / 1e4
        red = np.array([float(f.red_edge) for f in phot_obs.filterset.filters]) / 1e4
        xerr = np.vstack([wave - blue, red - wave])
    else:
        xerr = None
    fitted_wave = galaxy.spec["wavelength"][galaxy.spec["mask"]] / 1e4

    fig, axes = plt.subplots(2, 1, figsize=(9.0, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.3, 1.0]})
    ax = axes[0]
    ax.axhspan(-2, 2, color="0.92", linewidth=0)
    ax.axhspan(-1, 1, color="0.84", linewidth=0)
    ax.axhline(0, color="k", lw=0.8)
    ax.axvspan(fitted_wave.min(), fitted_wave.max(), color="tab:purple", alpha=0.08, linewidth=0)
    ax.errorbar(wave[mask], pull_stored[mask], xerr=None if xerr is None else xerr[:, mask], fmt="o", color=BLUE,
                ms=5, capsize=0, lw=0.8, label=r"stored: $(y - q_{50})/\sigma$")
    if like_ml is not None:
        chi_ml = like_ml["photometry"]["chi"]
        ax.plot(wave[mask], chi_ml[mask], "s", mfc="none", mec=RED, ms=6, mew=1.0,
                label=r"at $\theta_{\rm ML}$: fit's own $\sigma$")
    for w, label, p in zip(wave, labels, pull_stored):
        ax.annotate(label, (w, p), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=7, color="0.2")
    ax.set_ylabel(r"pull $(F_{\rm obs} - F_{\rm model})/\sigma$")
    ax.set_xscale("log")
    set_plain_log_ticks(ax.xaxis, PHOT_MICRON_TICKS)
    span = max(2.5, float(np.max(np.abs(pull_stored[mask]))) * 1.35)
    ax.set_ylim(-span, span)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.set_title(f"{galaxy.spect_id} (object {galaxy.object_id}), z = {galaxy.z:.4f}, catalogue S/N {galaxy.catalogue_sn:.1f}: photometric residuals", fontsize=10)

    ax = axes[1]
    contrib = stored["contribution"]
    order = np.arange(len(wave))
    ax.bar(wave[mask], contrib[mask], width=0.12 * wave[mask], color=BLUE, alpha=0.75, label=r"stored $\chi^2_i$")
    if like_ml is not None:
        ax.plot(wave[mask], like_ml["photometry"]["chi"][mask] ** 2, "s", mfc="none", mec=RED, ms=6, mew=1.0,
                label=r"$\chi^2_i$ at $\theta_{\rm ML}$")
    ax.axhline(1.0, color="k", lw=0.8, ls="--")
    ax.set_xscale("log")
    set_plain_log_ticks(ax.xaxis, PHOT_MICRON_TICKS)
    ax.set_xlabel(r"observed effective wavelength [$\mu$m]")
    ax.set_ylabel(r"$\chi^2$ contribution per band")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    text = (f"stored: $\\chi^2_{{\\rm phot}}$ = {stored['total']:.1f}, N = {n}, $\\chi^2/N$ = {stored['total'] / n:.2f}\n"
            f"(5% flux floor in $\\sigma$; posterior-median prediction)")
    if like_ml is not None:
        c = like_ml["photometry"]["chi2"]
        text += f"\nat $\\theta_{{\\rm ML}}$: $\\chi^2_{{\\rm phot}}$ = {c:.1f}, $\\chi^2/N$ = {c / n:.2f}"
    text += f"\nworst band: {labels[int(np.argmax(np.where(mask, np.abs(pull_stored), -1)))]}, pull {pull_stored[int(np.argmax(np.where(mask, np.abs(pull_stored), -1)))]:+.2f}"
    ax.text(0.99, 0.97, text, transform=ax.transAxes, ha="right", va="top", fontsize=8,
            bbox=dict(boxstyle="round", fc="white", ec="0.7", alpha=0.95))
    del order
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    _footer(fig, stamp)
    if out is not None:
        fig.savefig(out)
        plt.close(fig)
        return None
    return fig


def plot_spectral_chi2(galaxy: GalaxyResult, like_ml: dict | None = None, stamp: str = "", out: Path | None = None):
    """Per-pixel pull, binned mean pull^2 and cumulative chi^2 against wavelength."""
    wave = galaxy.spec["wavelength"]
    ds = galaxy.derived_spec
    mask = ds["mask"].astype(bool)
    pull = ds["pull"]
    stored = chi2_contributions(np.nan_to_num(pull), mask)
    cats = spectrum_mask_categories(galaxy)
    outliers = mask & (np.abs(np.nan_to_num(pull)) > OUTLIER_PULL)
    f_med = posterior_median_f_calib(galaxy)
    f_hi = float(np.exp(parse_prior(galaxy.prior_text["log_f_calib"]).params["high"]))
    saturated = f_med >= CALIB_SATURATION_FRACTION * f_hi

    fig, axes = plt.subplots(3, 1, figsize=(12.0, 8.6), sharex=True, gridspec_kw={"height_ratios": [1.6, 1.0, 1.0]})
    ax = axes[0]
    ax.axhspan(-1, 1, color="0.88", linewidth=0)
    ax.axhline(0, color="k", lw=0.8)
    shown = {}
    for key, color, label in (("emission_line", ORANGE, "emission-line window (masked)"),
                              ("telluric", "#8c564b", "telluric band (masked)"),
                              ("bad_pixel", "0.75", "bad pixel (masked)")):
        idx = np.flatnonzero(cats[key])
        if idx.size == 0:
            continue
        breaks = np.flatnonzero(np.diff(idx) > 1)
        starts = np.concatenate([[idx[0]], idx[breaks + 1]])
        stops = np.concatenate([idx[breaks], [idx[-1]]])
        for s, e in zip(starts, stops):
            for a in axes:
                a.axvspan(wave[s], wave[e], color=color, alpha=0.35 if key != "bad_pixel" else 0.5, linewidth=0,
                          label=label if (key not in shown and a is ax) else None)
            shown[key] = True
    ax.plot(wave, np.where(mask, pull, np.nan), color="0.25", lw=0.45, rasterized=True, label="stored pull (fitted pixels)")
    if like_ml is not None:
        chi_ml = like_ml["spectrum"]["chi"]
        ax.plot(wave, np.where(mask, chi_ml, np.nan), color=RED, lw=0.35, alpha=0.6, rasterized=True,
                label=r"pull at $\theta_{\rm ML}$ (fit's own $\sigma$)")
    if outliers.any():
        ax.plot(wave[outliers], pull[outliers], "o", color=RED, ms=3.5, label=f"|pull| > {OUTLIER_PULL:g} ({int(outliers.sum())} px)")
    ax.set_ylabel("pull")
    ax.legend(frameon=False, fontsize=7.5, ncol=3, loc="upper left")

    ax = axes[1]
    edges, mean, counts = binned_mean_pull2(wave, np.nan_to_num(pull), mask)
    ax.stairs(mean, edges, color=BLUE, lw=1.0, label=f"stored, {BIN_WIDTH_AA:g} $\\mathrm{{\\AA}}$ bins")
    if like_ml is not None:
        _, mean_ml, _ = binned_mean_pull2(wave, like_ml["spectrum"]["chi"], mask)
        ax.stairs(mean_ml, edges, color=RED, lw=0.8, alpha=0.7, label=r"at $\theta_{\rm ML}$")
    ax.axhline(1.0, color="k", lw=0.8, ls="--")
    ax.set_ylabel(r"mean pull$^2$ per bin")
    ax.legend(frameon=False, fontsize=8, loc="upper left")

    ax = axes[2]
    ax.plot(wave, stored["cumulative_fraction"], color=BLUE, lw=1.2, label=r"cumulative $\chi^2$ fraction (stored)")
    if like_ml is not None:
        ml = chi2_contributions(like_ml["spectrum"]["chi"], mask)
        ax.plot(wave, ml["cumulative_fraction"], color=RED, lw=0.9, alpha=0.7, label=r"at $\theta_{\rm ML}$")
    ax.plot(wave, np.cumsum(mask) / mask.sum(), color="0.5", lw=0.9, ls="--", label="uniform per fitted pixel")
    ax.set_ylim(0, 1.02)
    ax.set_ylabel(r"cumulative $\chi^2$ fraction")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    n = stored["n"]
    text = (f"stored: $\\chi^2_{{\\rm spec}}$ = {stored['total']:.1f}, N = {n}, $\\chi^2/N$ = {stored['total'] / n:.3f}\n"
            f"Stored effective errors, median $f_{{\\rm calib}}$ = {100 * f_med:.2f}% "
            f"(prior $\\leq$ {100 * f_hi:.0f}%){'  SATURATED' if saturated else ''}")
    if like_ml is not None:
        c = like_ml["spectrum"]["chi2"]
        text += (f"\nat $\\theta_{{\\rm ML}}$: $\\chi^2_{{\\rm spec}}$ = {c:.1f}, $\\chi^2/N$ = {c / n:.3f}, "
                 f"$f_{{\\rm calib}}$ = {100 * like_ml['f_calib']:.2f}%; ln L recomputed $-$ stored = {like_ml['lnl'] - galaxy.log_likelihoods[max_likelihood_index(galaxy)]:+.2f}")
    text += (f"\nmasked: {int(cats['bad_pixel'].sum())} bad px, {int(cats['emission_line'].sum())} emission-line px, "
             f"{int(cats['telluric'].sum())} telluric px; outliers |pull| > {OUTLIER_PULL:g}: {int(outliers.sum())}")
    ax.text(0.99, 0.05, text, transform=ax.transAxes, ha="right", va="bottom", fontsize=8,
            bbox=dict(boxstyle="round", fc="white", ec="0.7", alpha=0.95))
    mark_absorption_features(axes[0], galaxy.z, show_labels=False)
    mark_absorption_features(axes[1], galaxy.z, show_labels=False)
    mark_absorption_features(axes[2], galaxy.z,
                             xlabel=r"observed vacuum wavelength [$\mathrm{\AA}$]")
    mark_rest_wavelength_axis(axes[0], galaxy.z, title=f"{galaxy.spect_id} (object {galaxy.object_id}), "
                              f"z = {galaxy.z:.4f}, catalogue S/N {galaxy.catalogue_sn:.1f}: spectral residuals")
    spectral_tight_layout(fig, rect=(0, 0.06, 1, 1))
    _footer(fig, stamp)
    if out is not None:
        fig.savefig(out)
        plt.close(fig)
        return None
    return fig


CGS_FNU_PER_MAGGIE = 3631e-23
UJY_PER_CGS = 1e29                # 1 microJy = 1e-29 erg/s/cm^2/Hz
PHOT_MICRON_TICKS = (0.4, 0.6, 1, 2, 4)
INVALID_PIXEL_UNCERTAINTY = 1.0   # the fitting notebook's placeholder for unusable pixels


def _mark_filter_ranges(ax, galaxy: GalaxyResult, show_labels: bool = True):
    """Shade the photometric passbands that overlap the axis, as the fitting notebook does."""
    from ceridwen.observation import Photometry

    phot = Photometry(filters=galaxy.phot["filters"], flux=galaxy.phot["flux"],
                      uncertainty=galaxy.phot["uncertainty"], mask=galaxy.phot["mask"], name="photometry")
    curves = phot.filterset.filters
    colors = plt.cm.tab20(np.linspace(0, 1, len(curves)))
    limits = ax.get_xlim()
    for index, (label, curve, effective, color) in enumerate(
            zip(_band_labels(galaxy.phot["filters"]), curves, np.asarray(phot.wave_eff), colors)):
        blue, red = max(float(curve.blue_edge), limits[0]), min(float(curve.red_edge), limits[1])
        if blue >= red:
            continue
        ax.axvspan(blue, red, facecolor=color, edgecolor=color, alpha=0.18, linewidth=1.0, zorder=0)
        if show_labels:
            ax.text(effective if blue <= effective <= red else 0.5 * (blue + red), 0.98 - 0.07 * (index % 2),
                    label, color="0.15", fontsize=8, fontweight="semibold", ha="center", va="top",
                    transform=ax.get_xaxis_transform(), clip_on=True)
    ax.set_xlim(limits)


def _finish_spectrum_figure(fig, axes, galaxy: GalaxyResult, out: Path | None, rect=(0, 0, 1, 1), title=None):
    _mark_filter_ranges(axes[0], galaxy)
    _mark_filter_ranges(axes[1], galaxy, show_labels=False)
    mark_absorption_features(axes[0], galaxy.z, show_labels=False)
    mark_absorption_features(axes[1], galaxy.z, xlabel="observed vacuum wavelength [angstrom]")
    mark_rest_wavelength_axis(axes[0], galaxy.z, label="rest-frame vacuum wavelength [angstrom]", title=title)
    spectral_tight_layout(fig, rect=rect)
    if out is not None:
        fig.savefig(out)
        plt.close(fig)
        return None
    return fig


def plot_fit_spectrum(galaxy: GalaxyResult, out: Path | None = None):
    """The fitting notebook's native-spectrum fit and pull figure, from the stored arrays."""
    wave = galaxy.spec["wavelength"]
    ds = galaxy.derived_spec
    fitted = ds["mask"].astype(bool)
    valid = ds["uncertainty"] != INVALID_PIXEL_UNCERTAINTY
    excluded = valid & ~fitted
    scale = UJY_PER_CGS
    flux = np.where(fitted, ds["observed"], np.nan) * scale
    sigma = np.where(fitted, ds["uncertainty"], np.nan) * scale
    q16, q50, q84 = (np.where(valid, ds[f"posterior_q{q}"], np.nan) * scale for q in (16, 50, 84))

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), gridspec_kw={"height_ratios": [3, 1]}, sharex=True)
    ax = axes[0]
    ax.scatter(wave[excluded], ds["observed"][excluded] * scale, s=4, color="0.75", linewidths=0,
               label="LEGA-C excluded", rasterized=True)
    ax.fill_between(wave, flux - sigma, flux + sigma, color="0.5", alpha=0.18, linewidth=0)
    ax.plot(wave, flux, color="0.15", lw=0.5, label="LEGA-C fitted pixels", rasterized=True)
    ax.plot(wave, q50, color="tab:red", lw=1.2, label="Ceridwen joint posterior median")
    ax.fill_between(wave, q16, q84, color="tab:red", alpha=0.25, label="16-84% posterior")
    ax.plot([], [], color="0.3", lw=0.6, linestyle=":", label="absorption-feature windows")
    ax.set_ylabel(r"$F_\nu$ [$\mu$Jy]")
    # Below the panels: inside the axes the legend covers the band names.
    fig.legend(*ax.get_legend_handles_labels(), loc="lower center", frameon=False, ncol=5, fontsize=8)
    axes[1].axhspan(-1, 1, color="0.85", alpha=0.55, linewidth=0)
    axes[1].axhline(0, color="k", lw=0.8)
    axes[1].plot(wave, np.where(fitted, ds["pull"], np.nan), color="0.35", lw=0.45, rasterized=True)
    axes[1].set_ylabel("pull")
    return _finish_spectrum_figure(fig, axes, galaxy, out, rect=(0, 0.04, 1, 1),
                                   title=f"{galaxy.spect_id}: native LEGA-C versus joint C3K_HR Ceridwen fit")


def plot_predictive_spectrum(galaxy: GalaxyResult, out: Path | None = None):
    """The fitting notebook's posterior-predictive spectrum figure, from the stored arrays."""
    wave = galaxy.spec["wavelength"]
    ds = galaxy.derived_spec
    fitted = ds["mask"].astype(bool)
    shown = {key: np.where(fitted, ds[key], np.nan) for key in
             ("observed", "effective_uncertainty", "posterior_q16", "posterior_q50", "posterior_q84", "pull")}
    for key in ("observed", "effective_uncertainty", "posterior_q16", "posterior_q50", "posterior_q84"):
        shown[key] = shown[key] * UJY_PER_CGS

    fig, axes = plt.subplots(2, 1, figsize=(10, 6), gridspec_kw={"height_ratios": [3, 1]}, sharex=True)
    axes[0].errorbar(wave, shown["observed"], yerr=shown["effective_uncertainty"], fmt="-", lw=0.5,
                     color="0.35", label="measured LEGA-C")
    axes[0].plot(wave, shown["posterior_q50"], color="tab:red", lw=1.2, label="joint Ceridwen median")
    axes[0].fill_between(wave, shown["posterior_q16"], shown["posterior_q84"], color="tab:red", alpha=0.25)
    axes[0].set(ylabel=r"$F_\nu$ [$\mu$Jy]")
    axes[0].legend(frameon=False)
    axes[1].axhline(0, color="0.5", lw=0.8)
    axes[1].plot(wave, shown["pull"], lw=0.45, color="0.35")
    axes[1].set_ylabel("pull")
    return _finish_spectrum_figure(fig, axes, galaxy, out)


def plot_sf_timescales(galaxy: GalaxyResult, stamp: str = "", out: Path | None = None):
    """Cumulative mass formed by lookback time with t10..t90 and their posteriors."""
    edges = galaxy.sfh_edges_gyr
    fracs = galaxy.mass_fraction_draws
    tx = formation_lookback_times(edges, fracs)
    grid = np.linspace(0.0, edges[-1], 600)
    older = cumulative_mass_older_than(edges, fracs, grid)
    q16, q50, q84 = np.percentile(older, [16, 50, 84], axis=0)
    age_q = quantiles(galaxy.mass_weighted_age_draws)

    fig, ax = plt.subplots(figsize=(9.0, 5.6))
    for e in edges:
        ax.axvline(e, color="0.85", lw=0.7, zorder=0)
    ax.fill_between(grid, q16, q84, color=GREEN, alpha=0.25, linewidth=0, label="16-84% of posterior draws")
    ax.plot(grid, q50, color=GREEN, lw=1.5, label="posterior median")
    rows = []
    for k, (level, draws) in enumerate(tx.items()):
        lo, med, hi = quantiles(draws)
        lo2, hi2 = quantiles(draws, (0.025, 0.975))
        ax.plot([0, med], [level, level], color="0.4", lw=0.7, ls=":")
        ax.errorbar([med], [level], xerr=[[med - lo2], [hi2 - med]], fmt="none", ecolor=BLUE, elinewidth=0.8, capsize=0, alpha=0.6)
        ax.errorbar([med], [level], xerr=[[med - lo], [hi - med]], fmt="o", color=BLUE, ms=5, elinewidth=2.0, capsize=3)
        ax.annotate(f"$t_{{{int(round(100 * level))}}}$", (med, level), textcoords="offset points", xytext=(6, 6), fontsize=8, color=BLUE)
        rows.append(f"$t_{{{int(round(100 * level))}}}$ = {med:.2f} $^{{+{hi - med:.2f}}}_{{-{med - lo:.2f}}}$ Gyr")
    ax.set_xlim(0, edges[-1] * 1.02)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("lookback time from z_obs [Gyr]")
    ax.set_ylabel("fraction of final stellar mass formed earlier than this lookback time")
    top = ax.secondary_xaxis("top", functions=(lambda lb: edges[-1] - lb, lambda age: edges[-1] - age))
    top.set_xlabel("age of the Universe at formation [Gyr]")
    ax.set_title(f"{galaxy.spect_id} (object {galaxy.object_id}), z = {galaxy.z:.4f}: star-formation timescales", fontsize=10)
    ax.legend(frameon=False, fontsize=8, loc="center right")
    text = "\n".join(rows) + (f"\nmass-weighted age $t_{{\\rm MW}}$ = {age_q[1]:.2f} $^{{+{age_q[2] - age_q[1]:.2f}}}_{{-{age_q[1] - age_q[0]:.2f}}}$ Gyr"
                              f"\nuniverse age at z: {edges[-1]:.2f} Gyr; {len(edges) - 1} SFH bins (grey lines);"
                              f"\n{len(fracs)} posterior draws; errors 16-84% (thick), 2.5-97.5% (thin)")
    ax.text(0.02, 0.03, text, transform=ax.transAxes, ha="left", va="bottom", fontsize=8,
            bbox=dict(boxstyle="round", fc="white", ec="0.7", alpha=0.95))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    _footer(fig, stamp)
    if out is not None:
        fig.savefig(out)
        plt.close(fig)
        return None
    return fig


def plot_sf_timescale_summary(table: pd.DataFrame, out: Path | None = None, stamp: str = ""):
    """Cross-galaxy view of t10..t90: ladder sorted by t50, t50 against z, distributions."""
    d = table.sort_values("t50_q50").reset_index(drop=True)
    x = np.arange(len(d))
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.6), gridspec_kw={"width_ratios": [1.6, 1.1, 1.0]})
    ax = axes[0]
    ax.fill_between(x, d["t90_q50"], d["t10_q50"], color=BLUE, alpha=0.18, linewidth=0, label=r"$t_{90}$ to $t_{10}$")
    ax.fill_between(x, d["t80_q50"], d["t20_q50"], color=BLUE, alpha=0.35, linewidth=0, label=r"$t_{80}$ to $t_{20}$")
    ax.errorbar(x, d["t50_q50"], yerr=[d["t50_q50"] - d["t50_q16"], d["t50_q84"] - d["t50_q50"]], fmt="o", color=ORANGE,
                ms=2.2, elinewidth=0.5, capsize=0, label=r"$t_{50}$ with 16-84%")
    ax.set_xlabel(r"galaxies sorted by $t_{50}$")
    ax.set_ylabel("lookback time [Gyr]")
    ax.set_title(f"Formation timescales, N = {len(d)}", fontsize=10)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax = axes[1]
    ax.errorbar(d["z"], d["t50_q50"], yerr=[d["t50_q50"] - d["t50_q16"], d["t50_q84"] - d["t50_q50"]], fmt="o", color=ORANGE,
                ms=3, elinewidth=0.5, capsize=0, label=r"$t_{50}$")
    ax.plot(d["z"], d["t10_q50"], "v", color=BLUE, ms=3, alpha=0.6, label=r"$t_{10}$")
    ax.plot(d["z"], d["t90_q50"], "^", color=GREEN, ms=3, alpha=0.6, label=r"$t_{90}$")
    zz = np.linspace(d["z"].min(), d["z"].max(), 50)
    from ceridwen.cosmology import age_gyr

    ax.plot(zz, [float(age_gyr(v)) for v in zz], color="k", lw=0.8, ls="--", label="universe age at z")
    ax.set_xlabel("redshift")
    ax.set_ylabel("lookback time [Gyr]")
    ax.legend(frameon=False, fontsize=7.5, ncol=2)
    ax.set_title(r"$t_X$ against redshift", fontsize=10)
    ax = axes[2]
    bins = np.linspace(0, max(float(d["t10_q50"].max()), 1.0) * 1.05, 26)
    for col, color, label in (("t10_q50", BLUE, r"$t_{10}$"), ("t50_q50", ORANGE, r"$t_{50}$"), ("t90_q50", GREEN, r"$t_{90}$")):
        ax.hist(d[col], bins=bins, histtype="step", color=color, lw=1.3, label=f"{label} median {d[col].median():.2f} Gyr")
    ax.set_xlabel("lookback time [Gyr]")
    ax.set_ylabel("galaxies")
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    ax.set_title("Distributions of posterior medians", fontsize=10)
    fig.tight_layout(rect=(0, 0.1 if stamp else 0, 1, 1))
    if stamp:
        _footer(fig, stamp)
    if out is not None:
        fig.savefig(out)
        plt.close(fig)
        return None
    return fig


def plot_photometry_summary(band_table: pd.DataFrame, table: pd.DataFrame, out: Path | None = None):
    """Per-band mean pull and chi^2 across the sample, and the photometric chi^2/N histogram."""
    wl = band_table["wavelength"] / 1e4
    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.2), gridspec_kw={"width_ratios": [1.3, 1.3, 1.0]})
    ax = axes[0]
    ax.axhline(0, color="k", lw=0.8)
    ax.axhspan(-1, 1, color="0.9", linewidth=0)
    ax.errorbar(wl, band_table["pull_median"],
                yerr=[band_table["pull_median"] - band_table["pull_q16"], band_table["pull_q84"] - band_table["pull_median"]],
                fmt="o", color=BLUE, ms=5, capsize=2, label="median pull, 16-84% over galaxies")
    for w, lab, p in zip(wl, band_table["band"], band_table["pull_median"]):
        ax.annotate(lab, (w, p), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=7)
    ax.set_xscale("log")
    set_plain_log_ticks(ax.xaxis, PHOT_MICRON_TICKS)
    ax.set_xlabel(r"effective wavelength [$\mu$m]")
    ax.set_ylabel("pull (stored)")
    ax.set_title("Photometric pull by band, all galaxies", fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    ax = axes[1]
    ax.bar(wl, band_table["chi2_mean"], width=0.12 * wl, color=BLUE, alpha=0.75)
    ax.axhline(1.0, color="k", lw=0.8, ls="--")
    ax.set_xscale("log")
    set_plain_log_ticks(ax.xaxis, PHOT_MICRON_TICKS)
    ax.set_xlabel(r"effective wavelength [$\mu$m]")
    ax.set_ylabel(r"mean $\chi^2$ contribution per band")
    ax.set_title(r"Where the photometric $\chi^2$ comes from", fontsize=10)
    ax = axes[2]
    vals = table["phot_redchi2_stored"]
    ax.hist(vals, bins=30, color=BLUE, alpha=0.75)
    ax.axvline(1.0, color="k", lw=0.8, ls="--")
    ax.axvline(PHOT_REDCHI2_FLAG, color=RED, lw=0.8, ls=":", label=f"flag threshold {PHOT_REDCHI2_FLAG:g}")
    ax.set_xlabel(r"photometric $\chi^2/N$ (N = 12)")
    ax.set_ylabel("galaxies")
    ax.set_title(f"median {vals.median():.2f}; {int((vals > PHOT_REDCHI2_FLAG).sum())} of {len(vals)} above {PHOT_REDCHI2_FLAG:g}", fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    if out is not None:
        fig.savefig(out)
        plt.close(fig)
        return None
    return fig


# ----------------------------------------------------------------------------
# Per-galaxy pipeline
# ----------------------------------------------------------------------------
def analyse_galaxy(galaxy: GalaxyResult, ssp, figure_dir: Path | None, with_likelihood: bool = True) -> dict:
    """Checks, numbers and figures for one galaxy; returns one summary row."""
    row = {
        "target": galaxy.target, "object_id": galaxy.object_id, "spect_id": galaxy.spect_id, "z": galaxy.z,
        "catalogue_sn": galaxy.catalogue_sn, "seed": galaxy.seed, "n_free": galaxy.n_free,
    }
    dp, ds = galaxy.derived_phot, galaxy.derived_spec
    pmask, smask = dp["mask"].astype(bool), ds["mask"].astype(bool)
    # --- consistency of the stored numbers with their definitions and with the fit inputs
    row["mask_match"] = bool(np.array_equal(smask, galaxy.spec["mask"]) and np.array_equal(pmask, galaxy.phot["mask"]))
    row["sigma_match"] = bool(np.array_equal(ds["uncertainty"], galaxy.spec["uncertainty"])
                              and np.array_equal(dp["uncertainty"], galaxy.phot["uncertainty"]))
    f_med = posterior_median_f_calib(galaxy)
    floor = ds.get("noise_floor_q50", f_med * np.abs(ds["posterior_q50"]))
    eff = np.hypot(ds["uncertainty"], floor)
    row["eff_sigma_max_rel_diff"] = float(np.max(np.abs(eff[smask] - ds["effective_uncertainty"][smask]) / ds["effective_uncertainty"][smask]))
    pull_recomputed = (ds["observed"] - ds["posterior_q50"]) / ds["effective_uncertainty"]
    row["pull_recompute_max_abs_diff"] = float(np.nanmax(np.abs(pull_recomputed[smask] - ds["pull"][smask])))
    spec_stored = chi2_contributions(np.nan_to_num(ds["pull"]), smask)
    phot_stored = chi2_contributions(dp["pull"], pmask)
    row["n_phot"], row["n_spec"] = phot_stored["n"], spec_stored["n"]
    row["phot_chi2_stored"] = phot_stored["total"]
    row["spec_chi2_stored"] = spec_stored["total"]
    row["joint_chi2_stored"] = phot_stored["total"] + spec_stored["total"]
    row["phot_chi2_h5"] = float(galaxy.diagnostics["photometry_chi2"])
    row["spec_chi2_h5"] = float(galaxy.diagnostics["spectrum_chi2"])
    row["chi2_h5_recompute_max_abs_diff"] = float(max(abs(row["phot_chi2_stored"] - row["phot_chi2_h5"]),
                                                      abs(row["spec_chi2_stored"] - row["spec_chi2_h5"])))
    row["ndof_h5_match"] = bool(int(galaxy.diagnostics["photometry_ndof"]) == phot_stored["n"]
                                and int(galaxy.diagnostics["spectrum_ndof"]) == spec_stored["n"])
    row["phot_redchi2_stored"] = phot_stored["total"] / phot_stored["n"]
    row["spec_redchi2_stored"] = spec_stored["total"] / spec_stored["n"]
    row["joint_redchi2_stored"] = row["joint_chi2_stored"] / (phot_stored["n"] + spec_stored["n"] - galaxy.n_free)
    row["f_calib_median_pct"] = 100 * f_med
    row["f_calib_upper_pct"] = 100 * float(np.exp(parse_prior(galaxy.prior_text["log_f_calib"]).params["high"]))
    row["calib_saturated"] = bool(f_med >= CALIB_SATURATION_FRACTION * row["f_calib_upper_pct"] / 100)
    row["n_outlier_pixels"] = int(np.sum(smask & (np.abs(np.nan_to_num(ds["pull"])) > OUTLIER_PULL)))
    labels = _band_labels(galaxy.phot["filters"])
    worst = int(np.argmax(np.where(pmask, np.abs(dp["pull"]), -1)))
    row["worst_band"], row["worst_band_pull"] = labels[worst], float(dp["pull"][worst])
    for lab, p in zip(labels, dp["pull"]):
        row[f"pull_{lab}"] = float(p)
    cats = spectrum_mask_categories(galaxy)
    row["n_bad_pixels"], row["n_emission_masked"], row["n_telluric_masked"] = (int(cats[k].sum()) for k in ("bad_pixel", "emission_line", "telluric"))
    row["ess"] = float(galaxy.diagnostics["posterior_weight_ess"])
    row["lnZ"], row["lnZ_err"] = galaxy.log_evidence, galaxy.log_evidence_err
    # --- formation times (formed-by convention)
    tx = formation_lookback_times(galaxy.sfh_edges_gyr, galaxy.mass_fraction_draws)
    for level, draws in tx.items():
        lo, med, hi = quantiles(draws)
        key = f"t{int(round(100 * level))}"
        row[f"{key}_q16"], row[f"{key}_q50"], row[f"{key}_q84"] = lo, med, hi
    age_lo, age_med, age_hi = quantiles(galaxy.mass_weighted_age_draws)
    row["age_q16"], row["age_q50"], row["age_q84"] = age_lo, age_med, age_hi
    row["universe_age_gyr"] = galaxy.universe_age_gyr
    # --- likelihood-consistent chi at theta_ML
    like_ml = None
    model = None
    stamp = ""
    block = None
    if with_likelihood:
        model, likelihood, _ = rebuild_model(galaxy, ssp)
        i_ml = max_likelihood_index(galaxy)
        like_ml = likelihood_terms(model, likelihood, theta_at(galaxy, i_ml))
        row["lnl_ml_stored"] = float(galaxy.log_likelihoods[i_ml])
        row["lnl_ml_recomputed"] = like_ml["lnl"]
        row["lnl_ml_diff"] = like_ml["lnl"] - row["lnl_ml_stored"]
        row["phot_chi2_ml"] = like_ml["photometry"]["chi2"]
        row["spec_chi2_ml"] = like_ml["spectrum"]["chi2"]
        row["f_calib_ml_pct"] = 100 * like_ml["f_calib"]
        row["ml_ndof_match"] = bool(like_ml["photometry"]["ndof"] == phot_stored["n"] and like_ml["spectrum"]["ndof"] == spec_stored["n"])
        block = model_parameter_block(model, ssp, likelihood, galaxy.settings, galaxy.seed)
        stamp = model_stamp(model, ssp, likelihood, galaxy.settings, galaxy.seed)
        # Order-insensitive: an older notebook wrote the parameter lines in model order.
        row["block_matches_stored"] = (
            sorted(galaxy.stored_block.strip().splitlines()) == sorted(block.strip().splitlines())
            if galaxy.stored_block else None
        )
    # --- flags
    flags = []
    if row["phot_redchi2_stored"] > PHOT_REDCHI2_FLAG:
        flags.append(f"photometry chi2/N {row['phot_redchi2_stored']:.1f} > {PHOT_REDCHI2_FLAG:g}")
    if row["spec_redchi2_stored"] > SPEC_REDCHI2_FLAG:
        flags.append(f"spectrum chi2/N {row['spec_redchi2_stored']:.2f} > {SPEC_REDCHI2_FLAG:g}")
    if row["calib_saturated"]:
        flags.append(f"calibration floor at prior bound ({row['f_calib_median_pct']:.1f}% of {row['f_calib_upper_pct']:.0f}%)")
    if row["n_outlier_pixels"] > 0:
        flags.append(f"{row['n_outlier_pixels']} pixels with |pull| > {OUTLIER_PULL:g}")
    if not (row["mask_match"] and row["sigma_match"] and row["ndof_h5_match"]):
        flags.append("stored mask/sigma/ndof do not match the fit inputs")
    row["flags"] = "; ".join(flags)
    # --- figures
    if figure_dir is not None:
        figure_dir.mkdir(parents=True, exist_ok=True)
        plot_photometric_chi2(galaxy, model, like_ml, stamp, figure_dir / "photometric_chi2.png")
        plot_spectral_chi2(galaxy, like_ml, stamp, figure_dir / "spectral_chi2.png")
        plot_sf_timescales(galaxy, stamp, figure_dir / "sf_timescales.png")
        if block is not None:
            (figure_dir / "model_parameters.txt").write_text(block + "\n", encoding="utf-8")
    row["_block"] = block
    row["_stamp"] = stamp
    return row


def band_summary(table: pd.DataFrame, filters) -> pd.DataFrame:
    labels = _band_labels(filters)
    rows = []
    for lab, w in zip(labels, table.attrs.get("band_wavelengths", [np.nan] * len(labels))):
        pulls = table[f"pull_{lab}"].to_numpy(dtype=float)
        rows.append({
            "band": lab, "wavelength": w, "pull_median": float(np.median(pulls)),
            "pull_q16": float(np.quantile(pulls, 0.16)), "pull_q84": float(np.quantile(pulls, 0.84)),
            "chi2_mean": float(np.mean(pulls**2)), "frac_abs_pull_gt2": float(np.mean(np.abs(pulls) > 2)),
        })
    return pd.DataFrame(rows)


def run(run_dir: Path, out_csv: Path, summary_dir: Path, targets: list[str] | None = None,
        with_likelihood: bool = True, log=print) -> pd.DataFrame:
    run_dir = Path(run_dir)
    folders = sorted(p for p in run_dir.iterdir() if p.is_dir() and (p / "ceridwen_result.h5").exists())
    if targets:
        folders = [p for p in folders if p.name in set(targets) or p.name.split("-", 1)[-1] in set(targets)]
    ssp = load_ssp() if with_likelihood else None
    rows = []
    started = time.monotonic()
    band_wavelengths = None
    filters = None
    for k, folder in enumerate(folders, 1):
        t0 = time.monotonic()
        galaxy = load_galaxy(folder)
        row = analyse_galaxy(galaxy, ssp, folder / FIGURE_SUBDIR, with_likelihood)
        rows.append({key: value for key, value in row.items() if not key.startswith("_")})
        band_wavelengths = galaxy.derived_phot["wavelength"]
        filters = galaxy.phot["filters"]
        log(f"[{k}/{len(folders)}] {galaxy.target}: phot chi2/N {row['phot_redchi2_stored']:.2f}, spec chi2/N {row['spec_redchi2_stored']:.3f}, "
            f"f_calib {row['f_calib_median_pct']:.2f}%"
            + (f", lnL diff {row['lnl_ml_diff']:+.2f}" if with_likelihood else "")
            + f" ({time.monotonic() - t0:.1f} s)")
    table = pd.DataFrame(rows)
    table.attrs["band_wavelengths"] = list(map(float, band_wavelengths)) if band_wavelengths is not None else []
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out_csv, index=False)
    summary_dir.mkdir(parents=True, exist_ok=True)
    if len(table):
        plot_sf_timescale_summary(table, summary_dir / "sf-timescale-summary.png")
        bands = band_summary(table, filters)
        bands.to_csv(summary_dir / "photometry-band-summary.csv", index=False)
        plot_photometry_summary(bands, table, summary_dir / "photometry-summary.png")
    log(f"wrote {out_csv} ({len(table)} galaxies) and summary figures to {summary_dir} in {time.monotonic() - started:.0f} s")
    return table


def _prior_phrase(raw: str) -> str:
    """The prior string stored in ``ceridwen_result.h5`` as a short phrase."""
    raw = raw.strip()
    if not raw.startswith("{"):
        return re.sub(r"\.0\b", "", raw)
    payload = json.loads(raw)
    kind = payload.pop("type")
    payload.pop("name", None)
    if kind in ("Uniform", "TopHat"):
        return f"Uniform({float(payload['low']):.4g}, {float(payload['high']):.4g})"
    return kind + "(" + ", ".join(f"{k}={float(v):.4g}" for k, v in payload.items()) + ")"


def _grid_facts(target_dir: Path) -> dict:
    """Library, IMF, dust and emission switches out of the stored parameter block."""
    text = (target_dir / FIGURE_SUBDIR / "model_parameters.txt").read_text(encoding="utf-8")
    patterns = {
        "library": r"library: ([^;]+);",
        "isochrones": r"isochrones: ([^;]+);",
        "imf": r"IMF: imf_type=\d+ \((.+?)\); schema",
        "afe_nodes": r"\[alpha/Fe\] \[([^\]]+)\]",
        "met_nodes": r"(?:log10 Z|\[Fe/H\]) (\d+) nodes",
        "age_nodes": r"log10\(age/Gyr\) (\d+) nodes",
        "dust_law": r"diffuse attenuation: law '([^']+)'",
        "birth_cloud": r"birth-cloud \(age-dependent\) dust: (\w+)",
        "dust_emission": r"dust emission: (\w+)",
        "nebular": r"nebular emission: (\w+)",
        "igm": r"IGM absorption: (\w+)",
    }
    facts = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        if match is None:
            raise ValueError(f"{key} missing from {target_dir / FIGURE_SUBDIR / 'model_parameters.txt'}")
        facts[key] = match.group(1)
    return facts


def model_settings_block(target_dir: Path, redshift_line: str) -> list[str]:
    """The ``Model settings`` definition list, read from one fit's result files."""
    target_dir = Path(target_dir)
    facts = _grid_facts(target_dir)
    with h5py.File(target_dir / "ceridwen_result.h5", "r") as f:
        model = f["model"]
        priors = {k: _prior_phrase(_text(v)) for k, v in model["priors"].attrs.items()}
        sizes = {k: int(np.size(model["theta_init"][k])) for k in model["theta_init"]}
        order = int(model.attrs.get("calibration_order", 0))
        prior_sigma = np.atleast_1d(model.attrs.get("calibration_prior_sigma", float("nan")))
        fit_constant = bool(model.attrs.get("calibration_fit_constant", False))
        anchor = _text(model.attrs["photometry_source"]) if "photometry_source" in model.attrs \
            else "cosmos_ap3"
        n_band = len(json.loads(_text(f["obs/photometry"].attrs["filternames"])))
    with h5py.File(target_dir / "ceridwen_derived_outputs.h5", "r") as d:
        edges = np.asarray(d["sfh/lookback_time_gyr"], dtype=float)
    free = ". ".join(
        f"{name} {priors[name]}" + (f", {sizes[name]} values" if sizes[name] > 1 else "")
        for name in sorted(priors))
    prior_widths = ", ".join(f"{value:.2g}" for value in prior_sigma)
    calibration = (f"Chebyshev order {order}, one polynomial multiplying the model spectrum, "
                   f"independent coefficient priors Normal(0, sigma), widths [{prior_widths}], integrated out at every "
                   f"likelihood call; constant term {'included' if fit_constant else 'excluded'}") if order else "No polynomial, order 0"
    anchor_text = {
        "cosmos_ap3": f"cosmos_ap3, the {n_band} COSMOS2015 3 arcsecond aperture fluxes with total "
                      "IRAC and no offsets",
        "cosmos_total": f"cosmos_total, the {n_band} COSMOS2015 bands with the Laigle et al. (2016) "
                        "aperture-to-total offset, Galactic extinction and the Table 3 zero points",
    }.get(anchor, anchor)
    return [
        "## Model settings",
        "",
        "Stellar grid",
        f": {facts['library']}, {facts['isochrones']} isochrones, {facts['imf']} IMF. "
        f"Axes [alpha/Fe] {facts['afe_nodes']}, [Fe/H] {facts['met_nodes']} nodes, "
        f"log10(age/Gyr) {facts['age_nodes']} nodes.",
        "",
        "Star-formation history",
        f": Constant star-formation rate in each of {len(edges) - 1} lookback bins. Edges "
        f"{', '.join(f'{e:.4g}' for e in edges[:-1])} Gyr, then the universe age at the galaxy "
        "redshift. Metallicity constant in time.",
        "",
        "Free parameters and priors",
        f": {sum(sizes.values())} free values. {free}.",
        "",
        "Fixed",
        f": {redshift_line} Dust index of the attenuation curve at -0.7. Stellar velocity "
        "dispersion at the catalogue value.",
        "",
        "Dust, nebular emission and IGM",
        f": {facts['dust_law']} attenuation on the diffuse component. Birth-cloud dust "
        f"{facts['birth_cloud'].lower()}. Dust emission {facts['dust_emission'].lower()}. Nebular "
        f"emission {facts['nebular']}. IGM absorption {facts['igm']}.",
        "",
        "Spectrum calibration",
        f": {calibration}. A free fractional noise floor f_calib between 1 and 10 percent of the "
        "model flux. " + ("A free multiplicative scale spectrum_scaling."
                          if "spectrum_scaling" in priors else
                          "No separate spectrum scale is sampled."),
        "",
        "Photometry anchor",
        f": {anchor_text}. The model photometry never carries the spectrum scale or a calibration "
        "polynomial.",
        "",
    ]


def write_gallery_note(table: pd.DataFrame, out_path: Path, run_dir: Path, job: str, date: str) -> None:
    """One wiki note: the shared model settings, then the three figures of every galaxy."""
    run_rel = run_dir.resolve().relative_to(PROJECT_ROOT).as_posix()
    table = table.sort_values("target")
    lines = [
        "---",
        "title: Per-galaxy fit diagnostics, gallery",
        f"date: {date}",
        "section: Analyses",
        "tags: [dr2-quiescent-sample, ceridwen, diagnostics]",
        f"job: {job}",
        "---",
        "",
        f"{len(table)} galaxies. Method and checks: "
        "[Per-galaxy fit diagnostics](../per-galaxy-fit-diagnostics/).",
        "",
    ]
    first = run_dir / str(table.iloc[0]["target"])
    lines += model_settings_block(
        first,
        f"Redshift at each galaxy's catalogue value, {table['z'].min():.3f} to {table['z'].max():.3f} "
        "across the sample.")
    lines += ["## Galaxies", ""]
    for row in table.itertuples(index=False):
        base = f"/wiki/f/{run_rel}/{row.target}/{FIGURE_SUBDIR}"
        sentences = {
            "photometric_chi2": (
                f"Pull of only the {int(row.n_phot)} fitted bands of galaxy {row.spect_id} against the "
                f"model, {row.phot_redchi2_stored:.2f} per band at a 5 percent flux error floor."),
            "spectral_chi2": (
                f"Pull of only {int(row.n_spec)} fitted spectrum pixels of galaxy {row.spect_id} "
                f"against the model, {row.spec_redchi2_stored:.3f} per pixel at a "
                f"{row.f_calib_median_pct:.2f} percent error floor."),
            "sf_timescales": (
                f"Mass formed in galaxy {row.spect_id} against lookback time: t10 {row.t10_q50:.2f}, "
                f"t20 {row.t20_q50:.2f}, t50 {row.t50_q50:.2f} Gyr, only a 16-84 percent range."),
        }
        alts = {
            "photometric_chi2": "photometric pull and chi-squared contribution per band",
            "spectral_chi2": "spectral pull, binned mean pull squared, cumulative chi-squared",
            "sf_timescales": "cumulative mass formed against lookback time with t10 to t90",
        }
        lines += [row.target, f": z {row.z:.4f} · S/N {row.catalogue_sn:.1f}", ""]
        for name in ("photometric_chi2", "spectral_chi2", "sf_timescales"):
            lines += [
                "<figure>",
                f'<img loading="lazy" src="{base}/{name}.png" alt="{row.spect_id}: {alts[name]}">',
                f"<figcaption>{sentences[name]}</figcaption>",
                "</figure>",
                "",
            ]
    lines += [
        "<details>",
        "<summary>Details</summary>",
        "",
        f"Per-galaxy numbers, {len(table.columns)} columns, one row per galaxy: "
        "`results/per-galaxy-diagnostics.csv`.",
        "",
        f"Each galaxy's own settings, redshift and seed: `{run_rel}/<target>/{FIGURE_SUBDIR}/"
        "model_parameters.txt`.",
        "",
        "```",
        "ceridwen/.venv/bin/python scripts/per_galaxy_diagnostics.py run",
        "ceridwen/.venv/bin/python scripts/per_galaxy_diagnostics.py gallery",
        "```",
        "",
        "</details>",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("gallery")
    g.add_argument("--csv", type=Path, default=DEFAULT_OUT_CSV)
    g.add_argument("--run-dir", type=Path, default=DEFAULT_RUN_DIR)
    g.add_argument("--out", type=Path, default=PROJECT_ROOT / "wiki/notes/per-galaxy-diagnostics-gallery.md")
    g.add_argument("--job", default="t_8a78968d")
    g.add_argument("--date", default=time.strftime("%Y-%m-%d"))
    r = sub.add_parser("run")
    r.add_argument("--run-dir", type=Path, default=DEFAULT_RUN_DIR)
    r.add_argument("--out-csv", type=Path, default=DEFAULT_OUT_CSV)
    r.add_argument("--summary-dir", type=Path, default=DEFAULT_SUMMARY_DIR)
    r.add_argument("--target", action="append", help="target folder name or SPECT_ID (repeatable)")
    r.add_argument("--no-likelihood", action="store_true", help="skip the model rebuild and theta_ML check")
    c = sub.add_parser("check")
    c.add_argument("target_dir", type=Path)
    b = sub.add_parser("block")
    b.add_argument("target_dir", type=Path)
    args = parser.parse_args(argv)
    if args.command == "gallery":
        write_gallery_note(pd.read_csv(args.csv), args.out, args.run_dir, args.job, args.date)
        print(f"wrote {args.out}")
        return 0
    if args.command == "run":
        run(args.run_dir, args.out_csv, args.summary_dir, args.target, not args.no_likelihood)
        return 0
    galaxy = load_galaxy(args.target_dir)
    ssp = load_ssp()
    model, likelihood, _ = rebuild_model(galaxy, ssp)
    if args.command == "block":
        print(model_parameter_block(model, ssp, likelihood, galaxy.settings, galaxy.seed))
        return 0
    i_ml = max_likelihood_index(galaxy)
    terms = likelihood_terms(model, likelihood, theta_at(galaxy, i_ml))
    print(f"{galaxy.target}: stored lnL(theta_ML) = {galaxy.log_likelihoods[i_ml]:.4f}; recomputed = {terms['lnl']:.4f}; "
          f"diff = {terms['lnl'] - galaxy.log_likelihoods[i_ml]:+.4f}")
    print(f"  spectrum chi2 at theta_ML = {terms['spectrum']['chi2']:.2f} over {terms['spectrum']['ndof']}; stored = {galaxy.diagnostics['spectrum_chi2']:.2f}")
    print(f"  photometry chi2 at theta_ML = {terms['photometry']['chi2']:.2f} over {terms['photometry']['ndof']}; stored = {galaxy.diagnostics['photometry_chi2']:.2f}")
    print(f"  f_calib at theta_ML = {100 * terms['f_calib']:.2f}%; jax backend = {__import__('jax').default_backend()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
