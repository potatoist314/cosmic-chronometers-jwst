"""Build the offline Ceridwen viewer and T(z) plots from retrieved fit files.

    ceridwen/.venv/bin/python scripts/clock_report.py results/.../run
    ceridwen/.venv/bin/python scripts/clock_report.py RUN1 RUN2 --output results/comparison
    ceridwen/.venv/bin/python scripts/clock_report.py --paper
    ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-gradient
    ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-control
    ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-control --sdss-visits
    ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-control --sdss-random
    ceridwen/.venv/bin/python scripts/clock_report.py --paper --aaomega
    ceridwen/.venv/bin/python scripts/clock_report.py --paper --legac-gradient
    ceridwen/.venv/bin/python scripts/clock_report.py --paper results/sdss-noise-clock/paired_cells

Give manifest files, run directories or directories of split runs. Repeat --arm
to select specific arms. The optional --sample JSON records the selection of a
new sample, with string fields "cuts", "quiescence", "aperture" and "source".
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from urllib.parse import quote

import h5py
import numpy as np
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM, Flatw0waCDM, Planck18
from scipy.special import gammainc, gammaincinv, softmax

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ceridwen.ssps.grid_metadata import logzsol_total

from scripts.clock_plot import render_svg
from scripts.per_galaxy_diagnostics import (
    STORED_LOG10_ZSUN,
    formation_lookback_times,
    merged_theta,
    parse_prior,
    sfh_bin_rates,
    weighted_quantile,
)
from src.chronometer import (
    age_gradient_gyr, conditional_age_gradients, differential_spectral_gradient, fractional_residuals, mixture_age_gradient,
    matter_age_bound_gyr, minimum_central_duration_gyr, model_gradient_gyr, redshift_pairs, residual_template,
    gradient_bounds, nonlinear_spectral_gradient, shared_spectral_masks, within_group_gradient,
)

SEED = 20261213
DRAWS = 10_000
CELL_WIDTH = 4.0
OMEGA_CB = Planck18.Om0 * Planck18.h**2
DERIVED = "ceridwen_derived_outputs.h5"
POSTERIOR = "ceridwen_result.h5"
SURVEYS = {
    "legac_dr2": "LEGA-C DR2",
    "legac_dr3": "LEGA-C DR3",
    "sdss_dr17": "SDSS DR17",
    "sdss_dr17_model": "SDSS DR17",
    "gama_dr4": "GAMA DR4",
    "jwst_ito2026": "JWST/NIRSpec",
}
NARROW = "legac-dr3-cn-free-age15-2026-11-29"
LEGAC_PLANCK = (
    "legac-dr3-2026-11-11/window-194",
    "dr3-more-galaxies-2026-11-16/first-10",
    "dr3-more-galaxies-2026-11-16/rest-a",
    "dr3-more-galaxies-2026-11-16/rest-b",
)
SDSS_ORIGINAL = {
    "sdss-50-2026-11-24": ("sdss", "Original 50 · narrow · Planck bins"),
    "sdss-wide-range-2026-11-24": ("planck18", "Original 50 · wide · Planck bins"),
    "sdss-wide-fixed-age-2026-11-24": ("age15", "Original 50 · wide · fixed 15 Gyr"),
    "sdss-mask-nad-2026-11-24": ("age15_nad", "Original 50 · fixed 15 Gyr · Na D mask"),
}
# Same hosts at constant age and common formation time, on the wide fixed grids.
# Each entry names the mock root, arm, batch directories and number of hosts.
RECOVERY = {
    ("legac-wide-clock", "Wide test · fixed 15 Gyr"):
        ("legac-wide-clock", "wide15", ("sim-{}1", "sim-{}2", "sim-{}3"), 36),
    ("sdss-500-2026-11-26", "age15_nad"): ("sdss-noise-clock", "age15_nad", ("{}",), 20),
    ("gama-hunt-clock", "hunt15"): ("gama-hunt-clock", "hunt15", ("sim-{}1", "sim-{}2"), 22),
    ("jwst-fixed-clock", "fixed5"): ("jwst-fixed-clock", "fixed5", ("{}",), 10),
}
POWERS = (1., .5, .25)
PAPER = [
    (NARROW, "dr3_cn_free_age15", 347),
    ("legac-wide-clock", "wide15", 347),
    ("sdss-500-2026-11-26", "age15_nad", 501),
    ("gama-hunt-clock", "hunt15", 190),
    ("jwst-fixed-clock", "fixed5", 57),
    *((root, arm, 50) for root, (arm, _) in SDSS_ORIGINAL.items()),
]


def row(label, value):
    return {"label": label, "value": str(value)}


def finite(value):
    return float(value) if value is not None and np.isfinite(value) else None


def span(values, digits=1):
    lo, hi = (f"{op(values):.{digits}f}" for op in (min, max))
    return lo if lo == hi else f"{lo}–{hi}"


def quantiles(values, digits=2):
    lo, mid, hi = np.percentile(values, [16, 50, 84])
    return f"{mid:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def counts(strings, n):
    return ", ".join(f"{label} ({k}/{n})" if k != n else label for label, k in Counter(strings).most_common())


def slope(x, y):
    y = np.asarray(y, dtype=float)
    y = y - y[..., :1]
    centred = x - x[..., :1]
    centred = centred - centred.mean(axis=-1, keepdims=True)
    with np.errstate(invalid="ignore"):
        return (centred * y).sum(axis=-1) / (centred**2).sum(axis=-1)


def split_age_slope(time, old, other_age, centre):
    """Split the mean-age slope into the two terms of each pairwise age difference.

    For t = m*a + (1-m)*u at fixed oldest-bin centre a, each difference
    is (a-u_pair)*Δm + (1-m_pair)*Δu. Summing over pairs reduces to
    centred products along the galaxy axis, including in bootstrap draws.
    """
    dm = old - old.mean(axis=-1, keepdims=True)
    du = other_age - other_age.mean(axis=-1, keepdims=True)
    mass_term = dm * (centre - other_age + 0.5 * du)
    age_term = du * (1 - old + 0.5 * dm)
    return np.stack([slope(time, mass_term), slope(time, age_term)], axis=-1)


def oldest_bin_rows(records):
    """Pooled clock on fixed, binned histories, using mean formed masses."""
    edges = records[0].meta["edges"]
    if not all(r.meta["rate_ratios"] and np.array_equal(r.meta["edges"], edges) for r in records):
        return []
    centres = (edges[1:] + edges[:-1]) / 2
    mass = np.stack([r.meta["mean_mass"] for r in records])
    other = mass[:, :-1]
    other_age = (other @ centres[:-1]) / other.sum(axis=1)
    old = mass[:, -1]
    time = np.array([r.point["universe"] for r in records])
    n = len(time)
    estimate = split_age_slope(time, old, other_age, centres[-1])
    errors = ["", "", ""]
    if n > 2:
        rng = np.random.default_rng(SEED)
        samples = []
        for first in range(0, DRAWS, 256):
            ix = rng.integers(n, size=(min(256, DRAWS - first), n))
            samples.append(split_age_slope(time[ix], old[ix], other_age[ix], centres[-1]))
        draws = np.concatenate(samples)
        draws = draws[np.isfinite(draws).all(axis=1)]
        errors = [f" ± {s:.3f}" for s in np.column_stack([draws.sum(axis=1), draws]).std(axis=0)]
    return [
        row("Oldest bin", f"{edges[-2]:g}–{edges[-1]:g} Gyr · median mass fraction {np.median(old):.1%}"),
        row("Entire bin above Planck18 age", f"{np.count_nonzero(time < edges[-2])} / {n} galaxies"),
        row("C from posterior mean ages", f"{estimate.sum():+.3f}{errors[0]} · pooled galaxies"),
        row("From mass in oldest bin", f"{estimate[0]:+.3f}{errors[1]}"),
        row("From age of remaining mass", f"{estimate[1]:+.3f}{errors[2]}"),
    ]


def clock(z, age, universe, *, include_curve=True):
    """Unweighted galaxy bootstrap with the two coordinates paired in every draw."""
    z, age, universe = map(np.asarray, (z, age, universe))
    if np.ptp(z) == 0:
        return {"slope": None, "se": None, "b": None, "bse": None, "expected": None, "curve": []}
    c, b = slope(universe, age), age_gradient_gyr(z, age)
    rng = np.random.default_rng(SEED)
    samples = []
    for first in range(0, DRAWS, 256):
        ix = rng.integers(len(z), size=(min(256, DRAWS - first), len(z)))
        x, y = universe[ix], age[ix]
        cs = slope(x, y)
        samples.append(np.column_stack([cs, y.mean(1) - cs * x.mean(1), age_gradient_gyr(z[ix], y)]))
    boot = np.concatenate(samples)
    cs, intercepts, bs = boot[np.isfinite(boot).all(axis=1)].T
    # With two redshifts the bootstrap can reproduce only the one measured slope.
    stats = {
        "slope": c,
        "se": cs.std() if len(z) > 2 else None,
        "b": b,
        "bse": bs.std() if len(z) > 2 else None,
        "expected": age_gradient_gyr(z, universe),
    }
    if not include_curve:
        return stats
    grid = np.linspace(z.min(), z.max(), 121)
    t = Planck18.age(grid).to_value(u.Gyr)
    low, high = np.percentile(cs[:, None] * t + intercepts[:, None], [16, 84], axis=0)
    fit = age.mean() + c * (t - universe.mean())
    aligned = t + (age - universe).mean()
    curve = [
        {"z": a, "planck": p, "fit": f, "low": l, "high": h, "universe": u0}
        for a, p, f, l, h, u0 in zip(grid, aligned, fit, low, high, t, strict=True)
    ]
    return {**stats, "curve": curve}


def mist_metallicity(feh, alpha):
    """MIST log(Z/X) relative to solar, doi:10.5281/zenodo.15232687."""
    return np.asarray(logzsol_total(feh, alpha))


def band_data(group):
    # The notebook stores flux densities in maggies and effective wavelengths in Å.
    obs, model, err = (group[k][:] * 3.631e9 for k in ("observed", "posterior_q50", "uncertainty"))
    names = group["filters"].asstr()[:]
    return [
        {
            "name": label,
            "used": bool(used),
            "wave": finite(wave),
            "obs": finite(y),
            "model": finite(mu),
            "error": finite(e),
            "pull": finite((y - mu) / e) if e > 0 else None,
        }
        for label, used, wave, y, mu, e in zip(
            names, group["mask"][:], group["wavelength"][:], obs, model, err, strict=True
        )
    ]


def flags(point, passed, delta, tol):
    entries = []

    def add(kind, text):
        entries.append({"type": kind, "text": text})

    for band in point["bands"]:
        if band["used"] and band["pull"] is not None and abs(band["pull"]) >= 3:
            add("Photometry", f"{band['name']} {band['pull']:+.2f}σ")
    if point["zh"] is not None and point["zh"] < 0:
        add("Metallicity", f"[Z/H] {point['zh']:+.3g} dex < solar")
    if point["age"] > point["universe"]:
        add("Age", f"T exceeds Planck18 by {point['age'] - point['universe']:.2f} Gyr")
    if point["over"] > 0.10:
        add("Old mass", f"{point['over']:.1%} of formed mass above the Planck18 age (>10%)")
    if point["whole_above_bound"] > 0.10:
        add("Age bound", f"{point['whole_above_bound']:.1%} in bins entirely older than "
            f"{point['age_bound']:.2f} Gyr (>10%, flat model at ωcb = {OMEGA_CB:.5f})")
    if not passed:
        add("Diagnostics", "Fit diagnostics failed")
    if delta is not None and tol is not None and delta > tol:
        add("Sampling", f"Last Δln Z {delta:.3f} > tolerance {tol:g}")
    return entries


@lru_cache(None)
def mask_windows(lines, features, observed):
    from ceridwen.observation.absorption_features import feature_windows
    from specutils.utils.wcs_utils import air_to_vac

    # Same dv and c as the fitting notebook and Spectrum.mask_lines.
    names = {3934.77: "Ca II K", 3966.6: "Ca II H", 3973.3: "3973.3 Å", 4227.92: "Ca I 4227"}
    widths = 1500 / 2.998e5
    candidates = [(names.get(a, f"{a:g} Å"), a * (1 - widths), a * (1 + widths), False) for a in lines]
    if features:
        for feature, (a, b) in zip(features, feature_windows(features, zred=0.0), strict=True):
            candidates.append(("Na D" if feature == "NaD" else feature, a, b, False))
    for label, a, b in observed:
        lo, hi = air_to_vac([a, b] * u.AA).to_value(u.AA)
        candidates.append((f"{label} {a:g}–{b:g} Å observed air", lo, hi, True))
    return candidates


@lru_cache(None)
def diagnostic_bands():
    """Central rest bands in vacuum Å, as in the paper's coverage table."""
    from ceridwen.observation.absorption_features import feature_windows
    from ceridwen.observation.filters import air2vac
    from ceridwen.observation.stellar_indices import LEGAC_DR2_STELLAR_INDEX_DEFINITIONS

    index = next(idx for idx in LEGAC_DR2_STELLAR_INDEX_DEFINITIONS if idx.name == "Dn4000")
    sides = np.asarray(air2vac(np.r_[index.blue, index.red])).reshape(2, 2)
    names = ["Dₙ4000 blue", "Dₙ4000 red", "Hδ A", "Hγ A", "Fe4383", "Hβ", "Mg b"]
    bands = feature_windows(["HdA", "HgA", "Fe4383", "Hbeta", "Mgb"])
    return dict(zip(names, np.vstack([sides, bands]), strict=True))


def gradient_band_tests(edges, keep):
    """Omit the cells that overlap each set of central bands after fitting the continuum."""
    bands = diagnostic_bands()
    for names in (("Hδ A", "Hγ A"), ("Hβ",), ("Hδ A", "Hγ A", "Hβ"), ("Fe4383", "Mg b")):
        used = []
        omit = np.zeros_like(keep)
        for name in names:
            lo, hi = bands[name]
            intersects = keep & (edges[:-1] < hi) & (edges[1:] > lo)
            if intersects.any():
                used.append(name)
                omit |= intersects
        if used:
            label = f"Omit {', '.join(used)} · {omit.sum()} cells"
            yield label, keep & ~omit


def fitted_fractions(rest, mask):
    """Measure pixel overlap before masking so a rejected pixel keeps its own width."""
    from specutils.spectra import SpectralAxis

    edges = SpectralAxis(rest * u.AA).bin_edges.to_value(u.AA)
    result = {}
    for name, (left, right) in diagnostic_bands().items():
        overlap = np.maximum(0, np.minimum(edges[1:], right) - np.maximum(edges[:-1], left))
        result[name] = overlap[mask].sum() / (right - left)
    return result


def spectral_use(wave, mask, z, settings):
    """Count only pixels with nonzero weight and exclusions inside those endpoints."""
    rest = np.asarray(wave, dtype=float) / (1 + z)
    good = rest[mask]
    lo, hi = good.min(), good.max()
    observed = [("Sky", *bounds) for bounds in settings.get("sky_lines_air", [])]
    if settings.get("telluric_air"):
        observed.insert(0, ("Telluric", *settings["telluric_air"]))
    masks = []
    windows = mask_windows(
        tuple(settings.get("emission_lines", [])),
        tuple(settings.get("masked_absorption_features", [])),
        tuple(observed),
    )
    # A rest band wholly behind a sky or telluric cut removes no further pixels.
    foreground = np.zeros_like(mask, dtype=bool)
    for _, a, b, obs in windows:
        if obs:
            foreground |= (wave >= a) & (wave <= b)
    for label, a, b, obs in windows:
        grid = wave if obs else rest
        inside = (grid >= a) & (grid <= b) & (rest > lo) & (rest < hi)
        if not obs:
            inside &= ~foreground
        if inside.any() and not mask[inside].any():
            masks.append(label)
    # Cell origin follows the input used by shared_spectral_masks for paired runs.
    origin = (settings.get("rest_range") or [0])[0]
    cells = np.unique(np.floor((good - origin) / CELL_WIDTH).astype(int))
    pixel = np.diff(rest)
    return {"wmin": float(lo), "wmax": float(hi), "pixels": int(mask.sum())}, {
        "masks": masks,
        "fractions": fitted_fractions(rest, mask),
        "cells": cells,
        "origin": origin,
        "step": max(pixel[0], pixel[-1]),
        "dropped": int(((rest >= lo) & (rest <= hi) & ~mask).sum()),
    }


def matched_groups(records):
    """Only report a matched group when the saved likelihood masks agree."""
    parts = defaultdict(list)
    for r in records:
        parts[r.meta.get("pair")].append(r)
    same = all(
        len(group) > 1
        and all(
            r.meta["origin"] == group[0].meta["origin"] and np.array_equal(r.meta["cells"], group[0].meta["cells"])
            for r in group
        )
        for group in parts.values()
    )
    return parts if same else {}


def coverage(records):
    lower = [r.point["wmin"] for r in records]
    upper = [r.point["wmax"] for r in records]
    if len(records) == 1:
        return f"{lower[0]:.1f}–{upper[0]:.1f} Å", "One spectrum"
    bounds = f"{span(lower)} Å blue edge · {span(upper)} Å red edge"
    step = max(r.meta["step"] for r in records)
    matching = max(np.ptp(lower), np.ptp(upper)) <= step
    parts = matched_groups(records)
    if parts and None not in parts:
        return bounds, f"Matched 4 Å cells in {len(parts)} redshift groups"
    if parts:
        return bounds, "Matched 4 Å cells across spectra"
    return bounds, "Common endpoints to one pixel" if matching else "Individual endpoints"


def mass_above_ages(edges, fractions, limits):
    """Median formed fraction older than each age, with and without partial bins."""
    limits = np.atleast_1d(limits)
    parts = np.clip((edges[1:, None] - limits) / np.diff(edges)[:, None], 0., 1.)
    whole = edges[:-1, None] >= limits
    return np.median(fractions @ parts, axis=0), np.median(fractions @ whole, axis=0)


def bound_summary(points):
    over = sum(p["above_bound"] > .10 for p in points)
    whole = sum(p["whole_above_bound"] > .10 for p in points)
    return row("Over 10% beyond the age bound",
               f"{over}/{len(points)} at the fitted rates · {whole}/{len(points)} counting only whole bins")


def expansion_models():
    for w0, wa in [(-0.9, 0.3), (-1.1, -0.3)]:
        yield w0, wa, Flatw0waCDM(
            H0=Planck18.H0, Om0=Planck18.Om0, Tcmb0=Planck18.Tcmb0,
            Neff=Planck18.Neff, m_nu=Planck18.m_nu, w0=w0, wa=wa,
        )


def expansion_rows(z, groups=None, *, within_only=False):
    """Predict the fixed-bin gradient for the two flat expansion histories in the paper."""
    rows = []
    for w0, wa, model in expansion_models():
        predicted = "" if within_only else f"{model_gradient_gyr(z, model):.3f} Gyr"
        if groups is not None:
            elapsed = -model.lookback_time(z).to_value(u.Gyr)
            grouped = within_group_gradient(-np.log1p(z), elapsed[:, None], groups)
            if predicted:
                predicted += " · within groups "
            predicted += f"{grouped[0, 0]:.3f} Gyr"
        rows.append(row(f"Predicted B · (w₀, wₐ) = ({w0:+.1f}, {wa:+.1f})", predicted))
    rows.append(row("Expansion models", "Flat · Planck18 H₀, Ωₘ and radiation · w(a) = w₀ + wₐ(1 − a)"))
    return rows


def grouped_clock(points, difference=None):
    """One intercept per matched wavelength group, resampling whole groups."""
    z = np.array([p["z"] for p in points])
    t = np.array([p["universe"] for p in points])
    groups = np.array([p["wavelength_group"] for p in points])
    labels = np.unique(groups)
    if any(np.ptp(z[groups == k]) == 0 for k in labels):
        return []
    ages = [p["age"] for p in points] if difference is None else difference
    values = np.column_stack([ages, t])
    rows = []
    for coord, label in [(t, "C"), (-np.log1p(z), "B (Gyr)")]:
        draws = within_group_gradient(coord, values, groups, draws=DRAWS, seed=SEED)
        se = f" ± {draws[1:, 0].std():.3f}" if len(labels) > 1 else ""
        prefix = "Within groups · " if difference is None else "Within groups · Δ"
        rows.append(row(prefix + label, f"{draws[0, 0]:+.3f}{se}"))
    if difference is None:
        rows.append(row("Within groups · Planck18 B", f"{draws[0, 1]:.3f} Gyr"))
    method = f"Separate intercepts for {len(labels)} wavelength groups"
    if len(labels) > 1:
        method += f" · {DRAWS:,} group bootstraps, seed {SEED}"
    rows.append(row("Group estimator", method))
    return rows


LABELS = {
    "logzsol": "[Fe/H]",
    "afe": "[α/Fe]",
    "cfe": "[C/Fe]",
    "nfe": "[N/Fe]",
    "logmass": "log₁₀ formed mass (M☉)",
    "sigma_smooth": "σ★ (km/s)",
    "diffuse_tau_noll": "Diffuse τ",
    "diffuse_delta": "Dust slope δ",
    "diffuse_Ebump": "UV bump",
    "dust_ratio": "Birth-cloud ratio",
    "log_f_calib": "ln spectral floor",
    "logsfr_ratios": "log₁₀ SFR ratios",
    "zh_beta_unit": "Enrichment parameter",
    "tau_gyr": "SFH τ (Gyr)",
    "onset_gyr": "SFH onset (Gyr)",
    "log_recent_fraction": "log₁₀ constant component fraction",
}

RECENT_MASS = {
    "last_two_gyr": "All mass formed in the last 2 Gyr",
    "constant_component": "Mass in the constant component (6.3 Myr–2 Gyr)",
}


def prior_text(prior):
    parts = [
        f"{key}={v:g}" if isinstance(v, (int, float)) else f"{key}={v}"
        for key, v in prior.items()
        if key not in {"type", "name"}
    ]
    return f"{prior['type']}({', '.join(parts)})"


def prior_data(text):
    if text.startswith("{"):
        return json.loads(text)
    # Early LEGA-C results stored StudentT and ClippedNormal as constructor strings.
    prior = parse_prior(text)
    return {"type": type(prior).__name__, **{k: float(v) for k, v in prior.params.items()}}


@dataclass
class Fit:
    point: dict
    meta: dict
    settings: dict
    manifest: Path


HISTORY = {
    "t50": "Half-mass lookback age (Gyr)",
    "d60": "Time from 20% to 80% formed (Gyr)",
    "d80": "Time from 10% to 90% formed (Gyr)",
}


def continuity_masses(ratios, edges):
    """Normalised mass per bin. A fixed batch size avoids a compilation per chain length."""
    import jax

    times = edges * 1e9
    mass = np.empty((len(ratios), len(edges) - 1))
    with jax.enable_x64():
        for start in range(0, len(ratios), 4096):
            ix = np.minimum(start + np.arange(4096), len(ratios) - 1)
            block = mass[start:start + 4096]
            block[:] = sfh_bin_rates(ratios[ix], times)[:len(block)] * np.diff(times)
    return mass


def history_quantiles(edges, fractions, samples=None, weights=None):
    """Difference the two formation times in each draw before taking quantiles."""
    levels = (.1, .2, .5, .8, .9)
    if samples is not None and "logsfr_ratios" in samples:
        fractions = continuity_masses(samples["logsfr_ratios"][:], edges)
        times = formation_lookback_times(edges, fractions, levels)
        basis = "Nested weights · binned rates"
    elif samples is not None and "tau_gyr" in samples and "log_recent_fraction" not in samples:
        onset = samples["onset_gyr"][:].ravel()
        tau = samples["tau_gyr"][:].ravel()
        end = gammainc(2., onset / tau)
        times = {p: onset - tau * gammaincinv(2., p * end) for p in levels}
        basis = "Nested weights · analytic delayed history"
    else:
        times = formation_lookback_times(edges, fractions, levels)
        weights = None
        basis = f"{len(fractions)} saved draws · binned rates"

    def interval(values):
        if weights is None:
            return np.percentile(values, [16, 50, 84])
        return np.array([weighted_quantile(values, weights, q) for q in (.16, .5, .84)])

    result = {
        "t50": interval(times[.5]),
        "d60": interval(times[.2] - times[.8]),
        "d80": interval(times[.1] - times[.9]),
    }
    if samples is not None and "logsfr_ratios" in samples:
        result["nested_age"] = interval(fractions @ ((edges[:-1] + edges[1:]) / 2.))
    return basis, result


def posterior(path, mask, config, edges, fractions):
    with h5py.File(path) as file:
        model, samples = file["model"], file["samples"]
        pars = model["param_names"].asstr()[:]
        priors = {k: prior_data(v) for k, v in model["priors"].attrs.items() if k in pars}
        weights = softmax(samples["log_weights"][:].ravel())
        draws = {k: samples[k][:].ravel() for k in pars if k in samples and samples[k].size == weights.size}
        iron = model.attrs.get("metallicity_axis_meaning") == "feh" or "[Fe/H] 13 nodes" in model.attrs.get(
            "parameter_block", ""
        )
        if iron and "Z" in draws:
            draws = merged_theta(draws)
            z_prior = priors.pop("Z")
            for field in ("low", "high", "mean"):
                if field in z_prior:
                    z_prior[field] -= STORED_LOG10_ZSUN
            priors["logzsol"] = z_prior
        med = {k: weighted_quantile(values, weights, 0.5) for k, values in draws.items()}
        alpha = draws.get("afe", config.get("fix_afe"))
        if iron and alpha is not None and "logzsol" in draws:
            med["zh"] = weighted_quantile(mist_metallicity(draws["logzsol"], alpha), weights, 0.5)
        if alpha is not None and "afe" not in med:
            med["afe"] = float(alpha)
        spec = file["obs/spectrum"]
        resolution = None
        if "instrument_value" in spec:
            values = np.atleast_1d(spec["instrument_value"][()]) * spec.attrs.get("instrument_scale", 1.0)
            if values.size == mask.size:
                values = values[mask]
            unit = {"sigma_aa": "σ (Å)", "R_fwhm": "R (FWHM)"}.get(
                spec.attrs["instrument_kind"], spec.attrs["instrument_kind"]
            )
            resolution = f"{unit} {span(values, 2)}"
        m = model.attrs
        line_names = list(m.get("emission_line_names", []))
        library = next(
            (
                s.strip()[9:]
                for s in str(m.get("parameter_block", "")).splitlines()
                if s.strip().startswith("library: ")
            ),
            "",
        )
        data = {
            "priors": priors,
            "rate_ratios": samples["logsfr_ratios"].shape[-1] if "logsfr_ratios" in samples else None,
            "library": library.split("; schema")[0].replace(";", ","),
            "grid": m.get("grid_chash", ""),
            "resolution": resolution,
            "iron": iron,
            "emission": bool(m.get("emission_line_marginalisation")),
            "lines": line_names,
            "distance": finite(m.get("lumdist_mpc")),
            "h0": finite(m.get("cosmo_H0")),
            "free_z": bool(m.get("zred_free", "zred" in pars)),
            "calib": bool(m.get("calibration_marginalized")),
            "evolving": not json.loads(m.get("csp_config", "{}")).get("zh_const", "zh_beta_unit" not in pars),
        }
        # Use all weights for the JWST comparisons to published formation times.
        source = samples if config.get("data_source") == "jwst_ito2026" else None
        data["history_basis"], data["history"] = history_quantiles(edges, fractions, source, weights)
        data["nested_age"] = data["history"].pop("nested_age", None)
    return med, data


def read_fit(manifest, cell, revision, output):
    target, settings = cell["target"], cell["settings"]
    if "data_source" not in settings and cell["target_metadata"].get("filename") == f"legac_{target}_v2.0.fits":
        settings = {**settings, "data_source": "legac_dr2"}
    folder = manifest.parent / "fits" / cell["arm"] / f"{cell['target_metadata']['object_id']}-{target}"
    log = folder / "ns_progress.jsonl"
    stop = json.loads(log.read_text().strip().splitlines()[-1]) if log.exists() else {}
    with h5py.File(folder / DERIVED) as f:
        attrs = f.attrs
        if str(attrs["target_id"]) != target:
            raise ValueError(f"Wrong target in {folder}")
        z = float(attrs["redshift"])
        age_ref = Planck18.age(z).to_value(u.Gyr)
        draws = f["sfh/mass_weighted_age_gyr"][:]
        low, age, high = np.percentile(draws, [16, 50, 84])
        edges = f["sfh/lookback_time_gyr"][:]
        fractions = f["sfh/mass_fraction_draws"][:]
        bound = matter_age_bound_gyr(z, OMEGA_CB)
        (over, above_bound), (_, whole_above_bound) = mass_above_ages(edges, fractions, [age_ref, bound])
        # The main component can also form stars during the recent interval.
        recent = fractions @ (np.diff(np.clip(edges, 0, 2.0)) / np.diff(edges))
        meta_recent = {"last_two_gyr": float(np.median(recent))}
        spec = f["spectrum"]
        mask = spec["mask"][:].astype(bool)
        wave = spec["wavelength"][:]
        measured, meta = spectral_use(wave, mask, z, settings)
        flux, error = spec["observed"][:][mask], spec["uncertainty"][:][mask]
        meta["fitted_spectrum"] = (wave[mask], flux, error)
        sn = np.median(flux / error)
        diagnostics = f["diagnostics"].attrs
        values, model = posterior(folder / POSTERIOR, mask, settings, edges, fractions)
        # The paper uses the stored equal-weight summaries for these quantities.
        # C, N and joint conversions use the full nested weights.
        if "summary/parameter" in f:
            saved = dict(zip(f["summary/parameter"].asstr()[:], f["summary/q50"][:], strict=True))
            if model["iron"]:
                saved = merged_theta(saved)
            values.update({k: float(saved[k]) for k in values.keys() & saved.keys()})
        if "log_recent_fraction" in values:
            meta_recent["constant_component"] = 10.0 ** values["log_recent_fraction"]
        meta.update(
            model,
            **meta_recent,
            folder=folder,
            object_id=str(cell["target_metadata"]["object_id"]),
            catalogue_sigma=finite(attrs.get("sigma_star_kms")),
            arm=cell["arm"],
            revision=revision,
            edges=edges,
            mean_mass=fractions.mean(axis=0),
            pars=values,
            photo=str(attrs["photometry_source"]),
            seed=int(attrs["random_seed"]),
            live=int(attrs["num_live"]),
            inner=int(attrs["num_inner_steps"]),
            deleted=int(attrs["num_delete"]),
            tol=float(attrs["logZ_tol"]),
            order=attrs.get("calibration_order"),
            widths=np.atleast_1d(attrs.get("calibration_prior_sigma", [])),
            steps=stop.get("iteration"),
            delta=stop.get("delta_logZ"),
            calls=int(attrs["n_likelihood_calls"]),
            ess=finite(diagnostics["posterior_weight_ess"]),
        )
        point = dict(
            id=target,
            galaxy=galaxy_id(cell),
            z=z,
            age=age,
            **{key: float(q[1]) for key, q in meta["history"].items()},
            lo=low,
            hi=high,
            universe=age_ref,
            over=over,
            age_bound=bound,
            above_bound=above_bound,
            whole_above_bound=whole_above_bound,
            feh=values.get("logzsol") if model["iron"] else None,
            alpha=values.get("afe"),
            zh=values.get("zh"),
            cfe=values.get("cfe"),
            nfe=values.get("nfe"),
            sigma=values.get("sigma_smooth", finite(attrs.get("sigma_star_kms"))),
            mass=values.get("logmass"),
            sn=finite(sn),
            bands=band_data(f["photometry"]),
            **measured,
        )
        point["flags"] = flags(point, diagnostics["passed"], meta["delta"], meta["tol"])
        if meta.get("nested_age") is not None:
            point["nested_age"] = meta["nested_age"][1]
        extras = [
            row("Arm", cell["arm"]),
            row("Fitted bands", ", ".join(b["name"] for b in point["bands"] if b["used"])),
            row("Mask", ", ".join(meta["masks"]) or "Input pixel mask"),
            row("Band coverage", " · ".join(f"{k} {v:.1%}" for k, v in meta["fractions"].items())),
            row("Fitted pixels", f"{point['pixels']:,}"),
            row("Masked within span", meta["dropped"]),
            row("S/N per fitted pixel", f"{sn:.2f}"),
            row("Resolution", meta["resolution"]),
            row("SFH edges (Gyr)", ", ".join(f"{x:.5g}" for x in edges)),
            row("Formation times", meta["history_basis"]),
            *([row("Mass-weighted age · all nested weights (Gyr)", "{1:.3f} [{0:.3f}, {2:.3f}]".format(
                *meta["nested_age"]))] if "nested_age" in point else []),
            *(row(HISTORY[key], f"{mid:.3f} [{lo:.3f}, {hi:.3f}]")
              for key, (lo, mid, hi) in meta["history"].items()),
            row("Mass above Planck18 age", f"{over:.1%}"),
            row("Flat model age bound", f"{bound:.2f} Gyr at ωcb = {OMEGA_CB:.5f}"),
            row("Mass beyond bound", f"{above_bound:.1%} at the fitted rates · {whole_above_bound:.1%} in whole bins"),
            *(row(RECENT_MASS[k], f"{val:.3%}") for k, val in meta_recent.items()),
            row("Iterations", meta["steps"]),
            row("Seed", meta["seed"]),
            row("Likelihood calls", f"{meta['calls']:,}"),
            row("Posterior ESS", f"{meta['ess']:.0f}"),
            row("Source", revision),
        ]
        if model["rate_ratios"]:
            extras.append(row("Mean mass in oldest bin", f"{meta['mean_mass'][-1]:.1%}"))
        for name in ("spectrum", "photometry"):
            dof = diagnostics.get(f"{name}_ndof")
            if dof and dof > 0:
                chi = diagnostics[f"{name}_chi2"]
                extras.append(row(f"{name.title()} χ² / dof", f"{chi:.1f} / {dof}"))
        # sdssphot swaps the seven bands while retaining the GAMA sample and spectral aperture.
        source = settings["data_source"]
        if source == "sdss_dr17_model" and cell["arm"] == "sdssphot" and target in members("gama_dr4"):
            source = "gama_dr4"
        meta["selection_source"] = source
        sample = survey_properties(source).get(target)
        if sample:
            if sample.get("aperture_scale"):
                meta["scale"] = float(sample["aperture_scale"])
                extras.append(row("Spectral aperture scale", f"{meta['scale']:.4f}"))
            if sample.get("ebvgal"):
                extras.append(row("Galactic E(B−V)", sample["ebvgal"]))
        if meta["delta"] is not None:
            extras.append(row("Final ln(Zlive/Z)", f"{meta['delta']:.4f}"))
        if meta["lines"]:
            extras.append(row("Marginalised lines", ", ".join(meta["lines"])))
        if meta["distance"]:
            extras.append(row("Luminosity distance", f"{meta['distance']:.2f} Mpc"))
        if meta["h0"]:
            extras.append(row("SFH grid H₀", f"{meta['h0']:.4f} km/s/Mpc"))
        for key, prior in meta["priors"].items():
            label = LABELS.get(key, key) if key != "logzsol" or model["iron"] else "logzsol"
            if key in values:
                value = values[key]
                extras.append(row(label, f"{value:.4g}"))
                if key in {
                    "logzsol", "cfe", "nfe", "afe", "diffuse_tau_noll", "sigma_smooth", "log_f_calib",
                    "onset_gyr", "tau_gyr", "log_recent_fraction",
                }:
                    a, b = prior["low"], prior["high"]
                    if min(value - a, b - value) <= 0.02 * (b - a):
                        point["flags"].append(
                            {
                                "type": "Prior edge",
                                "text": f"{label} {value:.3g} within 2% of a bound [{a:g}, {b:g}]",
                            }
                        )
            if key in {"sigma_smooth", "zred"}:
                extras.append(row(f"{label} prior", prior_text(prior)))
    files = [
        ("Posterior", folder / POSTERIOR),
        ("Derived data", folder / DERIVED),
        ("Manifest", manifest),
        ("Sampler", log),
        ("Fit log", folder / "execution.log"),
    ]
    files += [("Notebook", f) for f in folder.glob("*_executed.ipynb")]
    meta["input"] = settings["data_source"]
    if settings.get("mock_data"):
        source = ROOT / settings["mock_data"]
        meta["input"] = source.parent.name
        # The named interventions in paper §§7.18–19 change observed spectra.
        location = (
            source.parent.relative_to(ROOT / "results").as_posix()
            if source.is_relative_to(ROOT / "results")
            else ""
        )
        if location in {
            "sdss-noise-clock/correct10",
            "sdss-noise-clock/correct50",
            "legac-wide-clock/signed36",
            "sdss-noise-clock/localpair",
        }:
            scale = "0.483569 × " if location == "legac-wide-clock/signed36" else ""
            local = " at 3900–3912 and 4296–4308 Å" if location == "sdss-noise-clock/localpair" else ""
            meta["adjustment"] = (
                f"Flux and error ÷ (1 + {scale}r){local}. Median residual r from 441 SDSS spectra in 4 Å cells."
            )
            if location == "sdss-noise-clock/correct50":
                meta["subset"] = "Independent test · 10 per Δz=0.05 bin from 0.05 to 0.30"
            elif location == "sdss-noise-clock/correct10":
                meta["subset"] = "Pilot · 2 per Δz=0.05 bin from 0.05 to 0.30"
        if location in {
            "gama-hunt-clock/galex", "gama-hunt-clock/replication", "gama-hunt-clock/badg",
            "gama-hunt-clock/recent-galex",
        }:
            meta["photo"] = "GAMA GKV total with GalexMainv02 NUV flux and uncertainty"
        elif location == "gama-hunt-clock/preferred":
            meta["photo"] = "GAMA GKV total · preferred gkvGamaIIMatchesv01 tile"
        elif location == "legac-wide-clock/aperture":
            meta["adjustment"] = "Flux and error scaled to the adopted HSC i flux"
        elif re.fullmatch(r"legac-wide-clock/defects[1-5]", location):
            meta["adjustment"] = "Exclude flux below −5σ or an absolute second difference above 8σ"
        elif re.fullmatch(r"legac-wide-clock/(tfloor[1-3]|remaining_floor)", location):
            meta["adjustment"] = "SDSS residual × model flux added in quadrature to the statistical error"
        elif re.fullmatch(r"sdss-noise-clock/(weights[1-6]|remaining_weights)", location):
            meta["adjustment"] = "Statistical errors rescaled to median S/N 14 at fixed flux"
        elif re.fullmatch(r"sdss-noise-clock/match[1-6]", location):
            meta["adjustment"] = "Statistical errors rescaled to median S/N 14 with added Gaussian noise"
        if source.exists():
            files.append(("Fit inputs", source))
            with np.load(source, allow_pickle=False) as data:
                if "residual_template" in data:
                    meta["adjustment"] = (
                        "Simulated signal × (1 + r) before adding the original noise. "
                        f"Median residual r from {len(data['training_targets'])} SDSS spectra in "
                        f"{np.diff(data['residual_edges'])[0]:g} Å cells."
                    )
                if "pair" in data:
                    meta["pair"] = int(data["pair"])
                    extras.append(row("Wavelength group", meta["pair"]))
                if "true_age_gyr" in data:
                    meta["input"] = "Simulation · " + source.parent.parent.name
                    meta["truth"] = float(data["true_age_gyr"])
                    extras.append(row("Input age", f"{meta['truth']:.4g} Gyr"))
                    extras.append(row("Age error", f"{age - meta['truth']:+.3f} Gyr"))
            extras.append(row("Input file", str(settings["mock_data"])))
        if "adjustment" in meta:
            extras.append(row("Spectral correction", meta["adjustment"]))
    if point["galaxy"] != target:
        extras.append(row("Original exposure", point["galaxy"]))
    extras.insert(1, row("Photometry", meta["photo"]))
    point["parameters"] = [p for p in extras if p["value"] not in ("None", "")]
    point["files"] = [
        {"label": label, "href": quote(os.path.relpath(path, output))} for label, path in files if path.exists()
    ]
    return Fit(point, meta, settings, manifest)


def table(path, delimiter=","):
    with path.open() as f:
        return list(csv.DictReader((line for line in f if not line.startswith("#")), delimiter=delimiter))


@lru_cache(None)
def survey_properties(source):
    path = ROOT / "data/processed" / source / ("hunt_summary.csv" if source == "gama_dr4" else "summary.csv")
    if source in {"gama_dr4", "sdss_dr17", "sdss_dr17_model", "jwst_ito2026"} and path.exists():
        return {r["target"]: r for r in table(path)}
    return {}


@lru_cache(None)
def members(source):
    """Look up the actual selection lists. A survey name alone does not define cuts."""
    if source == "legac_dr3":
        path = ROOT / "results" / NARROW / "targets.json"
        if path.exists():
            data = json.loads(path.read_text())
            return set(data["pilot"] + data["rest"])
    if source in ("sdss_dr17_model", "sdss_dr17"):
        path = ROOT / "results/sdss-500-prep-2026-11-26/sample.csv"
        if path.exists():
            return {
                r["target"] for r in table(path)
                if source == "sdss_dr17_model" or r["in_existing_50"] == "1"
            }
    if source in ("jwst_ito2026", "gama_dr4"):
        return {k for k, r in survey_properties(source).items() if r.get("selected", "True") == "True"}
    return set()


def galaxy_id(cell):
    """Use the original DR3 spectrum ID for the same OBJECT on another mask."""
    if cell["settings"].get("data_source") == "legac_dr3":
        obj = str(cell["target_metadata"]["object_id"])
        for target in members("legac_dr3"):
            if target.rsplit("_", 1)[-1] == obj:
                return target
    return cell["target"]


# Selection definitions and primary citations in paper/sections/data.tex.
SELECTION = {
    "legac_dr3": {
        "source": "LEGA-C DR3 × COSMOS2015, 1″ match",
        "cuts": "Primary, clean spectral and morphology flags, 0.6 ≤ z < 1, measured σ★, S/N > 0, "
        "valid colours and photometry, 4074.5–4666.1 Å coverage, highest S/N per ID, total width ≥100 km/s",
        "quiescence": "NUV−r > 3(r−J)+1 and >3.1, EW([O II]) <5 Å or absent, |EW| <3σ for [O II] and [O III] 5007",
    },
    "sdss_dr17": {
        "source": "SDSS DR17 × MPA-JHU × WISE, original 50",
        "cuts": "Galaxy, ZWARNING=0, reliable MPA-JHU, clean photometry, W1 and W2 S/N >5. "
        "σ★ ≥250 km/s, 10 highest r S/N per Δz=0.05 bin from 0.05 to 0.30",
        "quiescence": "EW([O II]) >−5 Å, no [O II], [O III] 5007 or Hα emission at 3σ",
    },
    "sdss_dr17_model": {
        "source": "SDSS DR17 × MPA-JHU × WISE, 501-object selection",
        "cuts": "Galaxy, ZWARNING=0, reliable MPA-JHU, clean photometry, W1 and W2 S/N >5. "
        "σ★ ≥250 km/s, upper cut 420 km/s on additions to the original 50. Ranked by r S/N in Δz=0.01 bins",
        "quiescence": "EW([O II]) >−5 Å, no [O II], [O III] 5007 or Hα emission at 3σ",
    },
    "gama_dr4": {
        "source": "GAMA DR4 × SDSS spectra, reconstructed Hunt et al. selection",
        "cuts": "log₁₀(M★/M☉) >10.75, σ★ >250 km/s, NUV and matched spectrum",
        "quiescence": "NUV−r > 3(r−J)+1 and >3.1, HδA <4 Å, EW([O II]) <5 Å, Hα S/N <3, Ca II H/K <1",
    },
    "jwst_ito2026": {
        "source": "Ito et al. (2026), 57 of 136 NIRSpec galaxies",
        "cuts": "No X-ray detection, ≥90% valid over 4074.5–4666.1 Å, top 57 by median S/N per pixel (≥6.90)",
        "quiescence": "All three Ito flags. Dₙ4000 >1.2 with <20% uncertainty, UVJ, sSFR >1 dex below main sequence",
    },
}
APERTURE = {
    "legac_dr3": "LEGA-C slit spectrum and COSMOS total photometry",
    "sdss_dr17_model": "3″ fibre, dereddened spectrum and error scaled to SDSS model r, WISE forced fluxes",
    "sdss_dr17": "3″ fibre, dereddened spectrum and error scaled to SDSS cModel r, WISE forced fluxes",
    "gama_dr4": "SDSS fibre, dereddened spectrum and error scaled to GAMA GKV total r",
    "jwst_ito2026": "NIRSpec anchored to DJA SEP total photometry with polynomial order 0–2, NIRCam and HST",
}
PHOTOMETRY = {
    "cosmos2025": "COSMOS2025 total",
    "cosmos2020": "COSMOS2020 total",
    "cosmos2020_classic": "COSMOS2020 Classic total",
    "sdss_model_wise": "SDSS model + WISE",
    "sdss_cmodel_wise": "SDSS cModel + WISE",
    "gkv_total": "GAMA GKV total",
    "dja_sep_total": "DJA SEP total",
}


@lru_cache(None)
def dr3_abundance_sample():
    """Spectra with published measurements of both features used by Bevacqua et al."""
    from astropy.io import fits

    path = ROOT / "data/raw/legac_dr3/legac_DR3.fits"
    if not path.is_file():
        return set()
    with fits.open(path) as hdus:
        data = hdus[1].data
        both = np.isfinite(data["LICK_MGB"]) & np.isfinite(data["LICK_FE4383"])
        return set(data["SPECT_ID"][both].astype(str))


# Each entry gives the published ID, z, formation time in Gyr and duration in Myr.
# Each measurement is (median, lower error, upper error). EXCELS source IDs
# follow the 3543 spectra in Archive_QG_master.csv, file1 through file8.
# DD-80 and EXCELS 50789 are both ZF-UDS-6496.
DEEPDIVE_HISTORY = {
    "DeepDive-80": (80, 3.9879, (1.08, .04, .04), (200, 61, 88)),
    "DeepDive-96": (96, 3.8676, (1.00, .07, .04), (168, 55, 121)),
    "DeepDive-106": (106, 3.8307, (1.21, .03, .01), (130, 22, 8)),
    "DeepDive-134": (134, 3.7130, (1.29, .02, .03), (118, 52, 17)),
    "DeepDive-170": (170, 3.4894, (1.17, .11, .07), (467, 150, 186)),
    "DeepDive-179": (179, 3.4472, (1.36, .08, .04), (170, 30, 79)),
    "DeepDive-196": (196, 3.4332, (1.40, .03, .02), (140, 34, 7)),
}
EXCELS_HISTORY = {
    "Archive-36": (109760, 4.6220, (.48, .04, .05), (522, 253, 121)),
    "Archive-53": (65915, 4.3599, (.71, .10, .06), (125, 104, 446)),
    "Archive-245": (52467, 3.2395, (1.50, .04, .05), (211, 21, 24)),
    "Archive-269": (55410, 3.1954, (.28, .14, .17), (262, 200, 287)),
    "Archive-270": (57000, 3.1946, (1.67, .04, .03), (143, 74, 34)),
    "DeepDive-80": (50789, 3.9889, (1.01, .03, .03), (34, 23, 59)),
}
PUBLISHED_TIME = FlatLambdaCDM(H0=70., Om0=.3, Tcmb0=0.)


def published_history(target, catalogue):
    """Convert formation time to lookback age at the publication's own redshift."""
    source_id, redshift, (time, lo, hi), (duration, short, long) = catalogue[target]
    age = PUBLISHED_TIME.age(redshift).to_value(u.Gyr) - time
    return source_id, age + np.array([-hi, 0, lo]), (duration + np.array([-short, 0, long])) / 1000.


def history_comparison(records, catalogue, survey, duration):
    """Compare like mass intervals. The two programmes overlap in one galaxy."""
    pairs = defaultdict(list)
    interval = "20–80%" if duration == "d60" else "10–90%"
    for r in records:
        p = r.point
        if p["id"] not in catalogue:
            continue
        number, age, width = published_history(p["id"], catalogue)
        for key, published, label in [("t50", age, "Half-mass age"), (duration, width, interval)]:
            fit = r.meta["history"][key]
            overlap = fit[0] <= published[2] and published[0] <= fit[2]
            pairs[label].append((fit[1], published[1], overlap))
            p["parameters"].append(row(
                f"{survey} {number} · {label} (Gyr)",
                f"{published[1]:.3f} [{published[0]:.3f}, {published[2]:.3f}] · "
                + ("intervals overlap" if overlap else "intervals disjoint"),
            ))
        if r.meta["rate_ratios"] == len(r.meta["edges"]) - 2:
            lower = minimum_central_duration_gyr(r.meta["edges"], age[1], .6 if duration == "d60" else .8)
            if lower is not None and lower > width[1]:
                p["flags"].append(dict(type="Time bins", text=(
                    f"{survey} {number} · at half-mass age {age[1]:.3f} Gyr, minimum {interval} duration "
                    f"{1000 * lower:.0f} Myr > published median {1000 * width[1]:.0f} Myr"
                )))
    rows = []
    for label, values in pairs.items():
        fit, published, overlap = np.array(values).T
        rows.append(row(
            f"{label} · fit / {survey} (Gyr)",
            f"{np.median(fit):.3f} / {np.median(published):.3f} · median |Δ| {np.median(abs(fit - published)):.3f}"
            f" · 68% intervals overlap for {int(overlap.sum())}/{len(values)}",
        ))
    return rows


def literature(records, source):
    """Match published measurements by spectrum ID or published catalogue key."""
    refs, rows = [], []
    points = {r.point["id"]: r.point for r in records}

    def cite(label, url):
        refs.append({"label": label, "url": url if url.startswith("https:") else "https://doi.org/" + url})

    def paired(label, triples):
        pairs = []
        for key, mine, theirs in triples:
            if mine is None or theirs is None or not np.isfinite(theirs):
                continue
            pairs.append((mine, theirs))
            points[key]["parameters"].append(row(label, f"{mine:+.3f} / {theirs:+.3f}"))
        if pairs:
            a, b = np.median(pairs, axis=0)
            rows.append(row(label, f"{a:+.3f} / {b:+.3f} · {len(pairs)} matched"))

    if source == "legac_dr3":
        measured = dr3_abundance_sample()
        alpha = [
            p["alpha"] for p in points.values()
            if p["id"] in measured and 0.60 <= p["z"] <= 0.75 and p["alpha"] is not None
        ]
        if alpha:
            rows.append(row(
                "Mean [α/Fe] at 0.60 ≤ z ≤ 0.75",
                f"{np.mean(alpha):+.3f} ({len(alpha)} with DR3 Mg b and Fe4383) / Bevacqua +0.24 ± 0.01 (183)",
            ))
            cite("Bevacqua et al. (2023)", "10.1093/mnras/stad2403")
        path = ROOT / "results/chronometer-results/Cheng2025-matches.csv"
        if path.exists():
            matches = [
                (p, r)
                for r in table(path)
                if (p := points.get(r["target"])) is not None and abs(float(r["z"]) - p["z"]) < 1e-6
            ]
            paired("[Fe/H] · fit / Cheng", [(p["id"], p["feh"], float(r["feh"])) for p, r in matches])
            paired(
                "[α/Fe] / Cheng [Mg/Fe]", [(p["id"], p["alpha"], float(r["mgfe"])) for p, r in matches if r["mgfe"]]
            )
            cite("Cheng et al. (2025)", "10.1093/mnras/staf806")
        path = next((ROOT / "data/processed/borghi2022_legac_dr2").glob("*copy.tsv"), None)
        if path:
            catalogue = {int(r["mms2013_id"]): r for r in table(path, "\t")}
            matches = [
                (p, r) for p in points.values() if (r := catalogue.get(int(p["id"].split("_")[-1]))) is not None
            ]
            paired(
                "[α/Fe] · fit / Borghi",
                [(p["id"], p["alpha"], float(r["borghi_alpha_over_fe_dex"])) for p, r in matches],
            )
            paired(
                "[Z/H] · Thomas / Borghi",
                [
                    (p["id"], p["feh"] + 0.94 * p["alpha"], float(r["borghi_z_over_h_dex"]))
                    for p, r in matches
                    if p["feh"] is not None and p["alpha"] is not None
                ],
            )
            cite("Borghi et al. (2022)", "10.3847/1538-4357/ac3240")
            cite("Thomas et al. (2003)", "10.1046/j.1365-8711.2003.06248.x")
        cite("van der Wel et al. (2021)", "10.3847/1538-4365/ac1356")
    elif source == "jwst_ito2026":
        # Table 4. Use the published element ratios directly.
        ref = {
            196: (0.04, 0.11),
            179: (0.05, 0.11),
            170: (-0.49, 0.44),
            134: (-0.20, 0.50),
            115: (0.10, 0.04),
            106: (-0.07, 0.32),
            96: (-0.09, 0.01),
            80: (-0.10, 0.42),
        }
        for k, (name, quantity) in enumerate([("[Fe/H]", "feh"), ("[α/Fe]", "alpha")]):
            paired(
                name + " · fit / Hamadouche",
                [
                    (p["id"], p[quantity], ab[k])
                    for num, ab in ref.items()
                    if (p := points.get("DeepDive-" + str(num))) is not None
                ],
            )
        fe = [p["feh"] for p in points.values() if 1 < p["z"] < 3 and p["feh"] is not None]
        if fe:
            rows.append(row("[Fe/H] at 1 < z < 3", f"{np.median(fe):+.2f} ({len(fe)}) / Beverage −0.22 (15)"))
        rows.extend(history_comparison(records, DEEPDIVE_HISTORY, "DeepDive", "d60"))
        excels = history_comparison(records, EXCELS_HISTORY, "EXCELS", "d80")
        rows.extend(excels)
        if excels:
            cite("Leung et al. (2026), table 2", "10.1093/mnras/stag827")
        if set(points) & (DEEPDIVE_HISTORY.keys() | EXCELS_HISTORY.keys()):
            rows.append(row("Published half-mass ages", "Lookback at published z · flat ΛCDM · H₀ = 70 · Ωₘ = 0.30"))
        cite("Hamadouche et al. (2026), tables 2–4", "https://arxiv.org/abs/2602.02485")
        cite("Beverage et al. (2025)", "10.3847/1538-4357/ad96b6")
        cite("Ito et al. (2026)", "10.1051/0004-6361/202556137")
    elif source.startswith("sdss") or source == "gama_dr4":
        alpha = [p["alpha"] for p in points.values() if p["alpha"] is not None]
        if alpha:
            rows.append(
                row("Massive local galaxies", f"Median [α/Fe] {np.median(alpha):+.2f} / Conroy [Mg/Fe] ≈+0.22")
            )
        cite("Conroy et al. (2014)", "10.1088/0004-637X/780/1/33")
        # Álvarez et al. (2025), §5.1 and table 1. Relations for stacks, evaluated
        # at the catalogue dispersions. The high-σ points were omitted from the Z fit.
        catalogue = survey_properties(source)
        local = []
        for r in records:
            p = r.point
            entry = catalogue.get(p["id"])
            if not entry or p["alpha"] is None or "truth" in r.meta or not 0.05 < p["z"] < 0.10:
                continue
            sigma = float(entry["sigma"])
            if 100 < sigma < 400:
                x = np.log10(sigma)
                local.append((p["alpha"], -0.44 + 0.32 * x, -0.31 + 0.24 * x, sigma))
        if local:
            measured, tmj, knowles, sigma = np.median(local, axis=0)
            rows.append(row(
                "[α/Fe] at 0.05 < z < 0.10",
                f"Fit {measured:+.3f} · Álvarez stack relations at catalogue σ★ "
                f"(N = {len(local)}, median {sigma:.1f} km/s) · TMJ {tmj:+.3f} · Knowles {knowles:+.3f}",
            ))
            cite("Álvarez et al. (2025), table 1", "10.1051/0004-6361/202555727")
        spec = ROOT / "results/chronometer-results/SDSS-literature.csv"
        if spec.exists():
            matched = [(points[r["target"]], r) for r in table(spec) if r["target"] in points]
            for library, label in [("MILES", "FIREFLY MILES"), ("ELODIE", "FIREFLY ELODIE"), ("dr4", "Gallazzi")]:
                key = f"{library}_log_z_solar"
                paired(f"[Z/H] · fit / {label}", [(p["id"], p["zh"], float(r[key])) for p, r in matched if r[key]])
            if matched:
                cite("FIREFLY DR16", "https://www.sdss4.org/dr17/spectro/eboss-firefly-value-added-catalog/")
                cite("Comparat et al. (2017)", "https://arxiv.org/abs/1711.06575")
                cite(
                    "Gallazzi et al. (2005), DR4",
                    "https://wwwmpa.mpa-garching.mpg.de/SDSS/DR4/Data/stellarmet.html",
                )
        path = ROOT / "data/raw/gama_hunt2026/targets.csv"
        if source == "gama_dr4" and path.exists():
            matched = []
            for r in table(path):
                p = points.get("hunt-" + r["CATAID"])
                if p and r["agem_percentile50"]:
                    matched.append((p["id"], p["age"], 10 ** (float(r["agem_percentile50"]) - 9)))
            paired("T (Gyr) · fit / MAGPHYS", matched)
            cite("Hunt et al. (2026)", "10.1093/mnras/stag1736")
    cite("MIST composition", "10.5281/zenodo.15232687")
    cite("Planck 2018", "10.1051/0004-6361/201833910")
    return rows, refs


def aperture_rows(records, source):
    """Attach independent imaging to the fits. The clock regressions keep the saved ages."""
    path = ROOT / "results/chronometer-results/SDSS-apertures.csv"
    if not path.exists():
        return []
    imaging = {r["target"]: r for r in table(path)}
    fractions, radii = [], []
    for record in records:
        p = record.point
        if p["id"] not in imaging:
            continue
        image = imaging[p["id"]]
        ratio = float(image["fiberFlux_r"]) / float(image["modelFlux_r"])
        radius = float(image["petroR50_r"])
        p["fibre_ratio"] = ratio
        p["parameters"].extend([row("SDSS imaging ID", image["objID"]),
                                row("SDSS r · fibre / model", f"{ratio:.4f}"),
                                row("SDSS r · Petrosian half-light radius", f"{radius:.3f}″")])
        if ratio > 1:
            p["flags"].append({"type": "Aperture", "text": f"SDSS r fibre / model = {ratio:.2f} (>1)"})
        fractions.append(ratio)
        radii.append(radius)
    if not fractions:
        return []
    rows = [
        row("SDSS DR17 imaging", f"{len(fractions)} matches · median [16%, 84%]"),
        row("r · 3″ fibre / model", quantiles(fractions, 3)),
        row("r · angular radius", quantiles(radii, 3) + " arcsec · 50% of Petrosian flux"),
    ]
    ids = {r.point["id"] for r in records}
    if source == "gama_dr4":
        swap = ROOT / "data/raw/gama_hunt2026/sdss_photometry.csv"
        if not swap.is_file():
            return rows
        targets = {"hunt-" + r["CATAID"] for r in table(swap)}
        targets = {t for t in targets if t in imaging and imaging[t]["shared"] == "0"}
        label = "GAMA with both sets of photometry · shared SDSS galaxies excluded"
    else:
        targets = {k for k in imaging if not k.startswith("hunt-")}
        label = "Full SDSS sample"
    if not targets or not targets <= ids:
        return rows
    sample = sorted((r for r in records if r.point["id"] in targets), key=lambda r: r.point["id"])
    measured = [imaging[r.point["id"]] for r in sample]
    plates = [int(r["plate"]) for r in measured]
    rows.append(row("Age regression", f"{label} · {len(sample)} galaxies on {len(set(plates))} plates"))
    rows.extend(aperture_clock(sample, measured, plates))
    return rows


def aperture_clock(records, imaging, plates, draws=DRAWS):
    """Change the covariates of the age regression, holding the same objects and fits."""
    age, t, z = (np.array([r.point[k] for r in records]) for k in ("age", "universe", "z"))
    x = -np.log1p(z)
    sigma = np.log10([r.meta["catalogue_sigma"] for r in records])
    fibre = np.array([float(r["fiberFlux_r"]) / float(r["modelFlux_r"]) for r in imaging])
    angular = np.log10([float(r["petroR50_r"]) for r in imaging])
    physical = angular + np.log10(Planck18.kpc_proper_per_arcmin(z).value / 60.)
    rows = []
    clocks = {}
    for label, controls in [
        ("Unadjusted", []), ("Fibre ratio", [fibre]), ("σ", [sigma]),
        ("σ and fibre ratio", [sigma, fibre]), ("σ and angular radius", [sigma, angular]),
        ("σ and physical radius", [sigma, physical]),
    ]:
        c = conditional_age_gradients(t, age, controls, plates, draws=draws, seed=SEED)[:, 0]
        b, ref = conditional_age_gradients(x, np.column_stack([age, t]), controls, plates, draws=draws, seed=SEED).T
        clocks[label] = c
        rows.append(row(label, f"C = {c[0]:.3f} ± {c[1:].std():.3f} · B = {b[0]:.2f} ± {b[1:].std():.2f} Gyr"
                        f" · Planck18 {ref[0]:.2f} Gyr"))
    for label, left, right in [
        ("Add fibre ratio at fixed σ", "σ and fibre ratio", "σ"),
        ("Physical minus angular radius", "σ and physical radius", "σ and angular radius"),
    ]:
        delta = clocks[left] - clocks[right]
        rows.append(row(label, f"ΔC = {delta[0]:+.3f} ± {delta[1:].std():.3f}"))
    rows.append(row("Controls", "Catalogue log₁₀ σ★ · r fibre / model · log₁₀ radius in arcsec or Planck18 kpc"))
    rows.append(row("Uncertainties", f"{draws:,} paired plate resamples · seed {SEED}"))
    return rows


def joint_aperture_rows(sdss, gama, imaging, draws=DRAWS, *, gama_catalogue=None):
    """Fit one age slope with separate offsets and covariates in the two selections."""
    seen = {imaging[r.point["id"]]["objID"] for r in sdss}
    other = [r for r in gama if imaging[r.point["id"]]["objID"] not in seen]
    records = sorted([*sdss, *other], key=lambda r: r.point["id"])
    ids = {r.point["id"] for r in other}
    k = np.array([r.point["id"] in ids for r in records])
    plate = np.array([int(imaging[r.point["id"]]["plate"]) for r in records])
    z, t, age, fibre, old = (np.array([r.point[key] for r in records])
                             for key in ("z", "universe", "age", "fibre_ratio", "over"))
    sigma = np.log10([r.meta["catalogue_sigma"] / 250. for r in records])
    controls = [k, (~k) * sigma, (~k) * fibre, k * sigma, k * fibre]

    def fit(x, y, terms, keep=slice(None)):
        return conditional_age_gradients(x[keep], y[keep], [v[keep] for v in terms], plate[keep],
                                         draws=draws, seed=SEED)

    def estimate(values):
        return f"{values[0]:.3f} ± {values[1:].std():.3f}"

    # Keep the galaxies, plate draws and aperture terms fixed when changing photometry.
    ages = age[:, None]
    if gama_catalogue is not None:
        original = {r.point["id"]: r.point["age"] for r in gama_catalogue}
        mixed = [original[r.point["id"]] if is_gama else r.point["age"]
                 for r, is_gama in zip(records, k)]
        ages = np.column_stack([age, mixed])
    together = fit(t, ages, controls)
    c = together[:, 0]
    interaction = k * (t - t.mean())
    sdss_slope = fit(t, age, [*controls, interaction])[:, 0]
    delta = fit(interaction, ages, [*controls, t])
    gama_slope = sdss_slope[:, None] + delta
    comparison = []
    if gama_catalogue is not None:
        comparison = [
            row("GAMA with original photometry", f"C = {estimate(gama_slope[:, 1])} · same {len(other)} galaxies"),
            row("Joint with original GAMA photometry", f"C = {estimate(together[:, 1])} · GAMA − SDSS = {estimate(delta[:, 1])}"),
            row("Switch GAMA to SDSS and WISE",
                f"Paired ΔC · GAMA {estimate(delta[:, 0] - delta[:, 1])} · joint {estimate(c - together[:, 1])}"),
        ]
    common = (z >= .05) & (z < .30)
    matched = fit(t, age, controls, common)[:, 0]
    x = -np.log1p(z)
    alternatives = [-model.lookback_time(z).to_value(u.Gyr) for _, _, model in expansion_models()]
    b, ref, plus, minus = fit(x, np.column_stack([age, t, *alternatives]), controls).T
    return [
        row("Distinct galaxies", f"{len(sdss)} SDSS + {len(other)} GAMA · {len(gama) - len(other)} shared IDs counted in SDSS"),
        row("Observations", f"z = {span(z, 4)} · SDSS spectra · SDSS model ugriz and forced WISE W1, W2"),
        row("SDSS fitted edges", coverage(sdss)[0]),
        row("GAMA fitted edges", coverage(other)[0]),
        row("Regression", "Separate intercept, log₁₀ σ★ and r fibre / model coefficients for each selection"),
        row("Joint slope", f"C = {estimate(c)} · 95% interval {span(np.percentile(c[1:], [2.5, 97.5]), 3)}"),
        row("Separate slopes", f"SDSS {estimate(sdss_slope)} · GAMA {estimate(gama_slope[:, 0])}"),
        row("GAMA − SDSS", f"ΔC = {estimate(delta[:, 0])}"),
        row("0.05 ≤ z < 0.30", f"{common.sum()} galaxies · C = {estimate(matched)}"),
        row("Against −ln(1+z)", f"B = {b[0]:.2f} ± {b[1:].std():.2f} Gyr · Planck18 {ref[0]:.2f} Gyr"),
        row("Predicted B · (w₀, wₐ)", f"(−0.9, +0.3) {plus[0]:.2f} Gyr · (−1.1, −0.3) {minus[0]:.2f} Gyr"),
        row("Mass older than Planck18", f"Median {np.median(old):.1%} · {(old > .10).sum()} above 10%"),
        bound_summary([r.point for r in records]),
        *comparison,
        row("Uncertainties", f"{draws:,} resamples of {len(set(plate))} plates · shared plates drawn together · seed {SEED}"),
    ]


def published_sdss_ages(points):
    """Use the same redshifts on both sides of each independent catalogue comparison."""
    path = ROOT / "results/chronometer-results/SDSS-literature.csv"
    if not path.is_file():
        return []
    ages = {r["target"]: r for r in table(path)}
    rows = []
    for field, label in [
        ("MILES_age_gyr", "FIREFLY MILES · mass"),
        ("ELODIE_age_gyr", "FIREFLY ELODIE · mass"),
        ("dr4_r_age_gyr", "Gallazzi · r band"),
    ]:
        subset = [p for p in points if p["id"] in ages and ages[p["id"]][field]]
        if not subset:
            continue
        ref_age = [float(ages[p["id"]][field]) for p in subset]
        for p, a in zip(subset, ref_age, strict=True):
            p["parameters"].append(row(label, f"{a:.2f} Gyr"))
        observed = [p["age"] for p in subset]
        rows.append(row(label, f"{np.median(observed):.2f} / {np.median(ref_age):.2f} Gyr · {len(subset)} matched"))
        z = [p["z"] for p in subset]
        if len(subset) > 2 and np.ptp(z) > 0:
            t = [p["universe"] for p in subset]
            pairs = [clock(z, a, t) for a in (observed, ref_age)]
            slopes = " / ".join(f"{c['slope']:.3f} ± {c['se']:.3f}" for c in pairs)
            rows.append(row(f"C · {label.split(' · ')[0]}", slopes))
    return rows


def describe(records, stats, sample):
    settings = records[0].settings
    source = records[0].meta["selection_source"]
    points = [r.point for r in records]
    n = len(records)
    z = np.array([p["z"] for p in points])
    metadata = [r.meta for r in records]
    known = {p["galaxy"] for p in points} <= members(source)
    selection = sample or (SELECTION[source] if known else {})
    aperture = selection.get("aperture", APERTURE.get(source))
    if source == "gama_dr4" and not all(p["id"].startswith("hunt-") for p in points):
        aperture = selection.get("aperture")
    groups = []

    def group(title, *rows):
        used = [r for r in rows if r and r["value"]]
        if used:
            groups.append({"title": title, "rows": used})

    def values(key):
        return [r[key] for r in metadata if r.get(key) is not None]

    def unique(key):
        return ", ".join(dict.fromkeys(map(str, values(key))))

    def summary(key, digits=0):
        vals = values(key)
        if not vals:
            return ""
        if min(vals) == max(vals):
            return f"{vals[0]:g}"
        return f"{span(vals, digits)} · median {np.median(vals):.{digits}f}"

    def estimate(key, se):
        error = stats[se]
        return f"{stats[key]:+.3f}" + ("" if error is None else f" ± {error:.3f}")

    edges = values("edges")
    end = [e[-1] for e in edges]
    priors = metadata[0]["priors"]
    if "tau_gyr" in priors:
        sfh = "Delayed exponential"
        if "log_recent_fraction" in priors:
            sfh += " + constant rate from 6.3 Myr to 2 Gyr"
    else:
        bins = len(edges[0]) - 1
        sfh = f"{bins} bins" + (" · continuity" if "logsfr_ratios" in priors else "")
        ratios = set(values("rate_ratios"))
        if ratios == {bins}:
            sfh += f" · {bins} rate ratios, mean of adjacent edge rates"
        elif ratios == {bins - 1}:
            sfh += f" · {bins - 1} rate ratios, one rate per bin"
    sfh += f" · {span(end, 2)} Gyr limit"
    photo = counts([PHOTOMETRY.get(m["photo"], m["photo"]) for m in metadata], n)
    bounds, control = coverage(records)
    masks = counts([label for m in metadata for label in m["masks"]], n)
    fractions = values("fractions")
    covered = {"Dₙ4000": sum(min(f["Dₙ4000 blue"], f["Dₙ4000 red"]) >= 0.5 for f in fractions)}
    for name in ("Hδ A", "Hγ A", "Fe4383", "Hβ", "Mg b"):
        covered[name] = sum(f[name] >= 0.5 for f in fractions)
    group(
        "Fit settings",
        row("Rest wavelength", bounds),
        row("Wavelength control", control),
        row("At least 50% fitted", " · ".join(f"{k} {v}/{n}" for k, v in covered.items())),
        row("Mask", masks or "Input pixel mask"),
        row("Spectral correction", unique("adjustment")),
        row("Age", "Formed-mass weighted · median [16%, 84%]"),
        row("Formation times", unique("history_basis")),
        row("Star formation", sfh),
        row("SFH edges (Gyr)", ", ".join(f"{t:.5g}" for t in edges[0]))
        if values("rate_ratios") and all(np.array_equal(e, edges[0]) for e in edges) else None,
        row("Photometry", photo),
    )
    group(
        "Selection",
        row("Sample", selection.get("source", source)),
        row("Subset", unique("subset")),
        row("Exposure", "Second DR3 spectrum of the selected object") if points[0]["galaxy"] != points[0]["id"] else None,
        row("Galaxies", f"{n} · z = {span(z, 4)}"),
        row("Input", unique("input")),
        row("Cuts", selection.get("cuts", "")),
        row("Quiescence", selection.get("quiescence", "")),
        row("Apertures", aperture or ""),
        row("Aperture scale", summary("scale", 3)),
        row("S/N per fitted pixel", quantiles([p["sn"] for p in points])),
        row("Fitted pixels", span([p["pixels"] for p in points], 0)),
    )
    if stats["slope"] is not None:
        parts = matched_groups(records)
        matched = parts and None not in parts
        if matched:
            for r in records:
                r.point["wavelength_group"] = r.meta["pair"]
        within = grouped_clock(points) if matched else []
        labels = [p["wavelength_group"] for p in points] if within else None
        if all("nested_age" in p for p in points):
            alternate = clock(z, [p["nested_age"] for p in points], [p["universe"] for p in points], include_curve=False)
            if alternate["se"] is not None:
                within.append(row("Full nested weights",
                                  f"C = {alternate['slope']:.3f} ± {alternate['se']:.3f} · "
                                  f"B = {alternate['b']:.3f} ± {alternate['bse']:.3f} Gyr"))
        group(
            "Clock",
            row("C = dT/dtᵁ", estimate("slope", "se")),
            row("B = dT/d ln a", estimate("b", "bse") + " Gyr"),
            row("Planck18 B", f"{stats['expected']:.3f} Gyr at these redshifts"),
            row("Estimator", "Unweighted least squares with an intercept, one posterior median per galaxy"),
            row("Planck18 line", "Unit slope, aligned at the mean stellar age"),
            row("Uncertainty", f"{DRAWS:,} galaxy bootstraps, seed {SEED}, SD of slopes, 16–84% pointwise band"),
            *within,
            *(expansion_rows(z, labels) if settings.get("sfh_grid_age") else []),
        )
        group("Contributions to the age slope", *oldest_bin_rows(records))
    zref = np.unique([z.min(), np.median(z), z.max()])
    times = Planck18.age(zref).to_value(u.Gyr)
    distance = values("distance")
    if len(distance) == n and np.allclose(Planck18.luminosity_distance(z).to_value(u.Mpc), distance, rtol=2e-5):
        distance_text = "Planck18"
    else:
        distance_text = f"{span(distance)} Mpc" if distance else ""
    group(
        "Cosmology",
        row("Oldest bin", f"{span([e[-2] for e in edges], 2)} to {span(end, 2)} Gyr"),
        row(
            "Grid",
            "Fixed ages"
            if settings.get("sfh_grid_age")
            else f"H₀ = {summary('h0', 2)} km/s/Mpc"
            if values("h0")
            else "",
        ),
        row("Planck18 age", " · ".join(f"{t:.2f} Gyr at z={a:.4f}" for a, t in zip(zref, times, strict=True))),
        row("Luminosity distance", distance_text),
        row("Mass above Planck18 age", f"Median {np.median([p['over'] for p in points]):.1%}"),
        row("Flat model age bound", f"{span([p['age_bound'] for p in points], 2)} Gyr · "
            f"ωcb = Ωcb h² = {OMEGA_CB:.5f} · other densities nonnegative"),
        bound_summary(points),
    )
    if any(m["iron"] for m in metadata):
        conversion = "MIST · [Fe/H] + log₁₀(1 − x + x × 10^[α/Fe]), x = 0.68749037712"
    else:
        conversion = ""
    group(
        "Spectral model",
        row("Library and IMF", unique("library")),
        row("Chemical history", "Evolving" if metadata[0]["evolving"] else "Constant"),
        row("Total [Z/H]", conversion),
        row(
            "Dust",
            "Noll + birth clouds" if "dust_ratio" in priors else "Noll" if "diffuse_tau_noll" in priors else "",
        ),
        row("Carbon and nitrogen", "Free" if {"cfe", "nfe"} <= priors.keys() else "Fixed"),
        row(
            "Abundance response",
            Path(settings["abundance_response"]).name[:12] if settings.get("abundance_response") else "",
        ),
        row(
            "Spectral masks",
            "±1500 km/s around line centres"
            if settings.get("emission_lines") and any(k in masks for k in ("Ca I", "3973.3"))
            else "",
        ),
        row("Bandpass masks", "Na D · 5878.50–5911.01 Å vacuum" if "Na D" in masks else ""),
    )
    calibration = metadata[0]
    widths = [f"{v:g}" for v in dict.fromkeys(calibration["widths"])]
    line_counts = [len(m["lines"]) for m in metadata]
    independent = sum(r.point["id"] in (r.settings.get("gas_kinematics") or {}) for r in records)
    gas = f"{independent} separate, {n - independent} tied to stars" if independent else "Tied to stars"
    group(
        "Calibration and kinematics",
        row(
            "Redshift",
            "Free"
            if calibration["free_z"]
            else "Fixed stellar"
            if settings.get("stellar_redshifts")
            else "Fixed catalogue",
        ),
        row("Gas kinematics", gas if max(line_counts) else ""),
        row(
            "Emission",
            f"{span(line_counts, 0)} marginalised line amplitudes per object" if calibration["emission"] else "Off",
        ),
        # An automatic order can differ between the galaxies of one sample.
        row("Continuum", f"Chebyshev degree {span(values('order'), 0)}, marginalised" if calibration["calib"] else ""),
        row("Coefficient σ", "constant {}, other terms {}".format(*widths) if len(widths) == 2 else ", ".join(widths)),
        row(
            "Spectral floor",
            f"Fraction of {settings['spectrum_floor_anchor']}" if "spectrum_floor_anchor" in settings else "",
        ),
        row("Photometric floor", f"{settings['photometry_floor']:.1%}" if "photometry_floor" in settings else ""),
        row(
            "Resolution",
            unique("resolution") if len(set(values("resolution"))) <= 2 else "Wavelength-dependent σ per galaxy",
        ),
    )
    bands = [b["name"] for p in points for b in p["bands"] if b["used"]]
    group(
        "Fitted photometry",
        row("Bands per object", span([sum(b["used"] for b in p["bands"]) for p in points], 0)),
        row("Filters", counts(bands, n)),
        row("Residual", "(Observed − posterior median) / fitted uncertainty"),
    )
    prior_rows = []
    for key in sorted(set().union(*(p.keys() for p in values("priors")))):
        vals = {prior_text(p[key]) for p in values("priors") if key in p}
        if len(vals) > 1 and key == "sigma_smooth":
            vals = {
                f"Clipped normal per galaxy, catalogue σ★ and error, ±{settings['sigma_clip']:g}σ"
                if "sigma_clip" in settings
                else "Per-galaxy dispersion prior"
            }
        prior_rows.append(row(LABELS.get(key, key), " · ".join(sorted(vals))))
    group("Priors", *prior_rows)
    group(
        "Sampler",
        row("Algorithm", "Nested slice sampling"),
        row("Live points", unique("live")),
        row("Deletions", unique("deleted")),
        row("Inner steps", unique("inner")),
        row("Stop", f"ln(Zlive / Z) < {unique('tol')}"),
        row("Seed", unique("seed")),
    )
    group(
        "Convergence",
        row("Iterations", summary("steps")),
        row("Final ln(Zlive / Z)", summary("delta", 3)),
        row("Likelihood calls", summary("calls")),
        row("Effective posterior samples", summary("ess")),
    )
    summary_rows = []
    for key, label in RECENT_MASS.items():
        if vals := values(key):
            summary_rows.append(row(f"{label} (%)", quantiles(100 * np.asarray(vals), 3)))
    for k, label in [
        ("age", "Age (Gyr)"),
        *HISTORY.items(),
        ("feh", "[Fe/H]"),
        ("alpha", "[α/Fe]"),
        ("zh", "MIST [Z/H]"),
        ("cfe", "[C/Fe]"),
        ("nfe", "[N/Fe]"),
        ("sigma", "σ★ (km/s)"),
        ("mass", "log₁₀ formed mass (M☉)"),
    ]:
        vals = [p[k] for p in points if p[k] is not None]
        if vals:
            summary_rows.append(row(label, quantiles(vals, 3)))
    for k in ("diffuse_tau_noll", "diffuse_delta", "log_f_calib", "onset_gyr", "tau_gyr", "log_recent_fraction"):
        vals = [m["pars"][k] for m in metadata if k in m["pars"]]
        if vals:
            summary_rows.append(row(LABELS[k], quantiles(vals, 3)))
    group("Galaxy medians · 16–84% across sample", *summary_rows)
    truth = values("truth")
    lit, refs = literature(records, "" if truth else source)
    group("Literature", *lit)
    if len(truth) == n:
        times = np.array([p["universe"] for p in points])
        error = np.array([p["age"] for p in points]) - truth
        covered = sum(p["lo"] <= t <= p["hi"] for p, t in zip(points, truth, strict=True))
        group(
            "Mock recovery",
            row("Input C", f"{slope(times, truth):+.3f}" if np.ptp(times) else ""),
            row("Mean age error", f"{error.mean():+.3f} Gyr"),
            row("Mean absolute error", f"{np.mean(abs(error)):.3f} Gyr"),
            row("68% interval contains input", f"{covered} / {n}"),
        )
    elif not truth and (source.startswith("sdss") or source == "gama_dr4"):
        group("Age · fit / catalogue", *published_sdss_ages(points))
        imaging = aperture_rows(records, source)
        if imaging:
            group("Aperture sensitivity", *imaging)
            refs.append({"label": "SDSS fluxes and apertures", "url": "https://www.sdss4.org/dr17/algorithms/magnitudes/"})
    group(
        "Provenance",
        row("Arms", counts(values("arm"), n)),
        row("Manifests", len({r.manifest for r in records})),
        row("Source revisions", ", ".join(dict.fromkeys(v[:12] for v in values("revision")))),
        row("Grid hashes", ", ".join(dict.fromkeys(v.removeprefix("chash-v1:")[:16] for v in values("grid")))),
    )
    return groups, refs


def manifest_cells(path):
    # Some timing-only archives keep a driver summary in place of the fitted data.
    if not (path.parent / "fits").is_dir():
        return
    data = json.loads(path.read_text())
    source = data["source"]
    done = set(data.get("completed_cells", ()))
    # One DR3 retrieval (M8_111975) was validated locally after the driver's last save.
    if NARROW in path.parts:
        ledger = ROOT / "results" / NARROW / "ages.csv"
        if ledger.exists():
            with ledger.open() as handle:
                done.update(
                    "dr3_cn_free_age15/" + entry["target"]
                    for entry in csv.DictReader(handle)
                    if entry["part"] == path.parent.parent.name and entry["valid"] == "True"
                )
    for cell in source["experiment"]:
        if cell["name"] in done:
            yield cell, source["commit"]


def setting_key(cell):
    """Only combine parts of the same arm with a common setup."""
    cfg = dict(cell["settings"])
    cfg.pop("sampler_quick", None)
    if cfg.get("data_source") != "jwst_ito2026":
        cfg.pop("jwst_resolving_power_scale", None)
    if cfg.get("mock_data"):
        cfg["mock_data"] = str(Path(cfg["mock_data"]).parent)
    return json.dumps(
        [cell["arm"], cell["priors"], cell["seed"], {k: v for k, v in cfg.items() if v is not None}], sort_keys=True
    )


def age_at_powers(folder, edges):
    """Mass-weighted age quantiles with the joint likelihood raised to each power."""
    with h5py.File(folder / POSTERIOR) as f:
        samples = f["samples"]
        ll = samples["log_likelihoods"][:].ravel().astype(float)
        lw = samples["log_weights"][:].ravel().astype(float)
        keep = np.isfinite(ll) & np.isfinite(lw)
        ll, lw = ll[keep], lw[keep]
        ratios = samples["logsfr_ratios"][:][keep]
    weights = softmax(lw + (np.asarray(POWERS)[:, None] - 1.) * (ll - ll.max()), axis=1)
    age = continuity_masses(ratios, edges) @ ((edges[1:] + edges[:-1]) / 2)
    order = np.argsort(age)
    cdf = weights[:, order].cumsum(axis=1)
    ages = age[order]
    q = [np.interp([.16, .5, .84], c / c[-1], ages) for c in cdf]
    return np.array(q), 1. / (weights**2).sum(axis=1)


def clock_recovery_rows(records, observed, trials, truth, hosts, plates, draws=DRAWS):
    """Compare real ages with the change between paired simulated histories."""
    time = np.array([r.point["universe"] for r in records])
    x = -np.log1p([r.point["z"] for r in records])
    t = time[hosts]
    # Trial axes are history, host, power and quantile. The same host and noise
    # draw occur twice. Subtract the ages before resampling to retain covariance.
    low, ages, high = trials.transpose(3, 0, 1, 2)
    delta = ages[1] - ages[0]
    covered = ((low <= truth[:, :, None]) & (truth[:, :, None] <= high)).sum(axis=(0, 1))
    inputs = slope(t, truth)
    rows = [
        row("Observed ages", f"{len(records)} galaxies · full nested weights · posterior medians"),
        row("Simulated ages", f"{len(t)} hosts · same noise in both histories · input C = {inputs[0]:.3f} and {inputs[1]:.3f}"),
    ]
    groups = np.array(plates) if plates is not None else np.arange(len(time))
    settings = [("All galaxies", [])]
    if all("fibre_ratio" in r.point for r in records) and records[0].meta["selection_source"] == "sdss_dr17_model":
        settings.append(("Fixed σ and fibre ratio", [
            np.log10([r.meta["catalogue_sigma"] for r in records]),
            np.array([r.point["fibre_ratio"] for r in records]),
        ]))

    def value(v):
        return f"{v[0]:.3f} ± {v[1:].std():.3f}"

    for label, controls in settings:
        c = conditional_age_gradients(time, observed, controls, groups, draws=draws, seed=SEED)
        b = conditional_age_gradients(x, np.column_stack([observed, time]), controls, groups, draws=draws, seed=SEED)
        if controls:
            response = conditional_age_gradients(
                t, delta, [a[hosts] for a in controls], groups[hosts], draws=draws, seed=SEED,
            )
            unit = f"{len(np.unique(groups[hosts]))} host plates"
        else:
            ix = np.random.default_rng(SEED).integers(len(t), size=(draws, len(t)))
            ix = np.vstack([np.arange(len(t)), ix])
            response = slope(t[ix][:, None, :], delta[ix].transpose(0, 2, 1))
            unit = "hosts"
        for i, power in enumerate(POWERS):
            rows.append(row(f"{label} · weight {power:g}",
                            f"Observed C = {value(c[:, i])} · B = {value(b[:, i])} Gyr · recovered change = {value(response[:, i])}"))
        rows.append(row(f"{label} · comparison",
                        f"Planck18 B = {b[0, -1]:.2f} Gyr · simulations resample {unit}"))
    rows.append(row("68% intervals covering input", " · ".join(
        f"Weight {power:g} → {n}/{truth.size}" for power, n in zip(POWERS, covered, strict=True)
    )))
    unit = f"{len(np.unique(groups))} plates" if plates is not None else "galaxies"
    rows.append(row("Sampling", f"Observations resample {unit} · {draws:,} paired draws · seed {SEED}"))
    return rows


def paper_recovery(records, case, output):
    """Read the simulation fits paired to a paper sample, when available locally."""
    root, arm, parts, count = case
    runs = []
    for history in ("flat", "coeval"):
        batch = {}
        for part in parts:
            path = ROOT / "results" / root / part.format(history) / "run" / "manifest.json"
            for cell, _ in manifest_cells(path):
                if cell["arm"] != arm:
                    continue
                target = cell["target"]
                folder = path.parent / "fits" / arm / f"{cell['target_metadata']['object_id']}-{target}"
                batch[target] = folder, ROOT / cell["settings"]["mock_data"], path
        if len(batch) != count:
            return []
        runs.append(batch)
    records = sorted(records, key=lambda r: r.point["id"])
    ids = [r.point["id"] for r in records]
    if runs[0].keys() != runs[1].keys() or not runs[0].keys() <= set(ids):
        raise ValueError(f"Unmatched simulation hosts in {root}")
    hosts = np.array([i for i, target in enumerate(ids) if target in runs[0]])
    trials = np.empty((2, count, len(POWERS), 3))
    truth = np.empty((2, count))
    ess = []
    for j, batch in enumerate(runs):
        label = ("Constant age", "Common formation time")[j]
        for k, i in enumerate(hosts):
            r = records[i]
            p = r.point
            folder, source, path = batch[p["id"]]
            with np.load(source, allow_pickle=False) as data, h5py.File(folder / DERIVED) as f:
                if str(data["target_id"]) != p["id"] or str(f.attrs["target_id"]) != p["id"]:
                    raise ValueError(f"Mismatched input and fit in {folder}")
                if not np.isclose(f.attrs["redshift"], p["z"], rtol=0, atol=1e-6):
                    raise ValueError(f"Host redshift differs in {folder}")
                truth[j, k] = float(data["true_age_gyr"])
                edges = f["sfh/lookback_time_gyr"][:]
            trials[j, k], size = age_at_powers(folder, edges)
            ess.append(size)
            p["parameters"].append(row(f"Simulation · {label}", f"Input {truth[j, k]:.3f} Gyr · fitted {trials[j, k, 0, 1]:.3f} Gyr"))
            for name, file in [("inputs", source), ("posterior", folder / POSTERIOR), ("manifest", path)]:
                p["files"].append(dict(label=f"{label} · {name}", href=quote(os.path.relpath(file, output))))
    observed = []
    for r in records:
        q, size = age_at_powers(r.meta["folder"], r.meta["edges"])
        observed.append(q[:, 1])
        ess.append(size)
        r.point["parameters"].append(row("Age by likelihood weight", " · ".join(
            f"{power:g} → {age:.3f} Gyr" for power, age in zip(POWERS, q[:, 1], strict=True)
        )))
    plates = None
    if root == "sdss-noise-clock":
        plates = [int(t.split("-")[0]) for t in ids]
    if root == "gama-hunt-clock":
        lookup = {"hunt-" + q["CATAID"]: int(q["sdss_plate"]) for q in table(ROOT / "data/raw/gama_hunt2026/targets.csv")}
        plates = [lookup[t] for t in ids]
    rows = clock_recovery_rows(records, np.array(observed), trials, truth, hosts, plates)
    rows.append(row("Minimum effective samples", f"{np.min(ess):,.0f} across fits and weights"))
    return rows


def revised_jwst(folder, targets):
    """Table kinclock. Keep the measured gas velocity and width for the 18 line emitters."""
    stellar, gas = {}, {}
    for part in ("stellar1", "stellar2", "stellar3", "stellar4", "gas18"):
        path = folder / part / "run" / "manifest.json"
        for cell, revision in manifest_cells(path):
            group = gas if part == "gas18" else stellar
            group[cell["target"]] = (path, cell, revision)
    if stellar.keys() != targets or len(gas) != 18 or not gas.keys() <= targets:
        raise ValueError("Incomplete JWST stellar and gas velocity comparison")
    return list((stellar | gas).values())


def original_legac(targets):
    """Select the original Planck-bin posterior for each fixed-bin galaxy."""
    cells = []
    for part in LEGAC_PLANCK:
        path = ROOT / "results" / part / "run" / "manifest.json"
        for cell, revision in manifest_cells(path):
            if cell["arm"] != "dr3_cn_free_w":
                continue
            # Two first-10 cells were recovered in rest-a and rest-b only.
            folder = path.parent / "fits" / cell["arm"] / f"{cell['target_metadata']['object_id']}-{cell['target']}"
            if (folder / DERIVED).is_file():
                cells.append((path, cell, revision))
    if len(cells) != len(targets) or {c["target"] for _, c, _ in cells} != targets:
        raise ValueError("LEGA-C Planck and fixed bins must contain the same targets once each")
    return cells


def complete_galex_comparison(groups):
    """Fill the 22-object comparison with the six identical inputs previously fitted in the larger run."""
    arms = {group[0][1]["arm"]: group for group in groups.values()}
    if not {"galex", "continuity_galex", "recent_galex"} <= arms.keys():
        return
    combined = arms["continuity_galex"]
    wanted = {c["target"] for _, c, _ in arms["recent_galex"]}
    present = {c["target"] for _, c, _ in combined}
    template = combined[0][1]
    for entry in arms["galex"]:
        cell = entry[1]
        if cell["target"] not in wanted - present:
            continue
        old = ROOT / cell["settings"]["mock_data"]
        new = ROOT / Path(template["settings"]["mock_data"]).parent / old.name
        with np.load(old) as a, np.load(new) as b:
            if set(a) != set(b) or any(not np.array_equal(a[k], b[k], equal_nan=True) for k in a):
                raise ValueError(f"Different GALEX comparison inputs for {cell['target']}")
        matched = dict(cell, arm=template["arm"], settings=dict(cell["settings"], mock_data=str(new.relative_to(ROOT))))
        if setting_key(matched) != setting_key(template):
            raise ValueError(f"Different continuity fit for {cell['target']}")
        combined.append(entry)
    if len(combined) != len(wanted) or {c["target"] for _, c, _ in combined} != wanted:
        raise ValueError("Incomplete four-way GALEX comparison")


def strong_jwst_cells(groups):
    """Check each target against the kinematics of its original fit before combining runs."""
    folder = ROOT / "results/jwst-fixed-clock"
    original = {c["target"] for _, c, _ in groups["base_1500_a"]}
    baseline = revised_jwst(folder, original)
    kinematics = {c["target"]: c["settings"] for _, c, _ in baseline}
    for arm, group in groups.items():
        setups = set()
        for _, cell, _ in group:
            target = cell["target"]
            settings = dict(cell["settings"])
            for key in ("stellar_redshifts", "gas_kinematics"):
                value = (settings.pop(key, None) or {}).get(target)
                if value != (kinematics[target].get(key) or {}).get(target):
                    raise ValueError(f"Different {key} for {target}")
            setups.add(setting_key(dict(cell, settings=settings)))
        if len(setups) != 1 or len(group) != len({c["target"] for _, c, _ in group}):
            raise ValueError(f"Mixed settings or repeated IDs in {arm}")
        yield arm, folder.name, group


def grouped_runs(inputs, arms, paper):
    if paper:
        repeats = []
        for root, arm, n in PAPER:
            folder = ROOT / "results" / root
            cells = []
            for path in sorted(folder.glob("*/run*/manifest.json")) + list(folder.glob("*/manifest.json")):
                part = path.relative_to(folder).parts[0]
                if root == "legac-wide-clock" and (part == "remaining_repeat" or re.fullmatch(r"repeat[1-5]", part)):
                    repeats.extend((path, c, rev) for c, rev in manifest_cells(path) if c["arm"] == arm)
                    continue
                if part not in {"pilot", "run", "g-band-check"} and not part.startswith("part"):
                    continue
                for cell, revision in manifest_cells(path):
                    if root == "gama-hunt-clock" and cell["target"] == "hunt-143600":
                        if cell["arm"] != "omit_g":
                            continue
                    elif cell["arm"] != arm:
                        continue
                    cells.append((path, cell, revision))
            if len(cells) != n or len({c["target"] for _, c, _ in cells}) != n:
                raise ValueError(f"Expected {n} distinct fitted targets for {arm}, found {len(cells)}")
            if root == NARROW:
                yield "Original · Planck bins", "dr3_cn_free_w", original_legac({c["target"] for _, c, _ in cells})
                arm = "Original · fixed 15 Gyr"
            elif root == "legac-wide-clock":
                arm = "Wide test · fixed 15 Gyr"
            elif root in SDSS_ORIGINAL:
                if {c["target"] for _, c, _ in cells} != members("sdss_dr17"):
                    raise ValueError(f"{root} does not contain the original SDSS 50")
                arm = SDSS_ORIGINAL[root][1]
            yield arm, root, cells
            if root == "jwst-fixed-clock":
                yield "Stellar redshifts + gas velocities", root, revised_jwst(
                    folder, {c["target"] for _, c, _ in cells}
                )
        if len(repeats) == len({galaxy_id(c) for _, c, _ in repeats}) == 60:
            yield "wide15 · repeat", "legac-wide-clock", repeats
    sampler = defaultdict(list)
    jwst_parts = {ROOT / "results/jwst-fixed-clock" / part for part in ("edge-check-a", "edge-check-16", "sampler-check-57")}
    combine = paper and jwst_parts <= {p.resolve() for p in inputs} and (not arms or "base_1500_a" in arms)
    for root in inputs:
        groups = defaultdict(list)
        manifests = [root] if root.is_file() else sorted(root.rglob("manifest.json"))
        for path in manifests:
            for cell, revision in manifest_cells(path):
                if not arms or cell["arm"] in arms:
                    if combine and root.resolve() in jwst_parts and cell["arm"] in {"base_1500_a", "recent_1500_a"}:
                        sampler[cell["arm"]].append((path, cell, revision))
                        continue
                    repeat = galaxy_id(cell) != cell["target"]
                    groups[setting_key(cell), repeat].append((path, cell, revision))
        if paper and root.resolve() == ROOT / "results/gama-hunt-clock":
            complete_galex_comparison(groups)
        for group in sorted(groups.values(), key=len, reverse=True):
            arm = group[0][1]["arm"]
            if galaxy_id(group[0][1]) != group[0][1]["target"]:
                arm += " · repeat"
            if len({galaxy_id(c) for _, c, _ in group}) != len(group):
                raise ValueError(f"Duplicate targets in {root}, arm {arm}. Supply each run as a separate argument.")
            run = Path(os.path.commonpath([path.parent.resolve() for path, _, _ in group]))
            source = run.parent if run.name in {"run", "run-t4"} else run
            # The matched experiments in three surveys all use paired_cells/paired.
            origin = source.parent.name if source.name == "paired_cells" else source.name
            yield arm, origin, group
    if sampler:
        yield from strong_jwst_cells(sampler)


def compare(a, b, spectra=None):
    x = {p["galaxy"]: p for p in a["points"]}
    y = {p["galaxy"]: p for p in b["points"]}
    ids = sorted(x.keys() & y.keys(), key=lambda k: (x[k]["z"], k))
    repeats = any(x[k]["id"] != y[k]["id"] for k in ids)
    rows = [row("Matched galaxies · DR3 OBJECT" if repeats else "Matched IDs", len(ids))]
    result = {"a": a["id"], "b": b["id"], "rows": rows}
    if 1 < len(ids) < max(len(x), len(y)):
        # Use the same ID order for both bootstraps, including revised redshifts.
        result["matched"] = [
            dict(n=len(ids), **clock(
                *([points[k][field] for k in ids] for field in ("z", "age", "universe")), include_curve=False
            ))
            for points in (x, y)
        ]

    def delta(key):
        return [y[k][key] - x[k][key] for k in ids if None not in (x[k][key], y[k][key])]

    if ids:
        for key, label in [("age", "T (Gyr)"), ("feh", "[Fe/H]"), ("alpha", "[α/Fe]"), ("zh", "[Z/H]")]:
            diffs = delta(key)
            if diffs:
                rows.append(row(f"Median Δ{label}", f"{np.median(diffs):+.3f}"))
                name, unit = ("T", " (Gyr)") if key == "age" else (label, "")
                for statistic, vector in [(f"Δ{name}", np.asarray(diffs)), (f"|Δ{name}|", np.abs(diffs))]:
                    value = f"{np.mean(vector):.3f}"
                    if len(vector) > 1:
                        # Exact standard deviation of a mean over all N-out-of-N bootstrap samples.
                        value += f" ± {np.std(vector) / np.sqrt(len(vector)):.3f}"
                    rows.append(row(f"Mean {statistic}{unit}", value))
        for key, label in HISTORY.items():
            if key in x[ids[0]] and key in y[ids[0]]:
                rows.append(row(f"Median Δ · {label}", f"{np.median(delta(key)):+.3f}"))
        if len(ids) > 1 and not any(delta("z")):
            stats = clock(
                [x[k]["z"] for k in ids], delta("age"), [x[k]["universe"] for k in ids], include_curve=False
            )
            for name, err, label in [("slope", "se", "Paired ΔC"), ("b", "bse", "Paired ΔB (Gyr)")]:
                if stats[name] is not None:
                    suffix = f" ± {stats[err]:.3f}" if stats[err] is not None else ""
                    rows.append(row(label, f"{stats[name]:+.3f}" + suffix))
            if all("nested_age" in d[k] for d in (x, y) for k in ids):
                dt = delta("nested_age")
                weighted = clock([x[k]["z"] for k in ids], dt, [x[k]["universe"] for k in ids], include_curve=False)
                rows.append(row("Mean |ΔT| · all nested weights", f"{np.mean(np.abs(dt)):.3f} Gyr"))
                if weighted["se"] is not None:
                    rows.append(row("Paired ΔC · all nested weights", f"{weighted['slope']:+.3f} ± {weighted['se']:.3f}"))
            # Use all members of a verified grouping, never an incomplete intersection.
            grouped = [d for d in (x, y) if "wavelength_group" in next(iter(d.values()))]
            layouts = {tuple(d[k]["wavelength_group"] for k in ids) for d in grouped}
            if len(layouts) == 1 and all(len(d) == len(ids) for d in grouped):
                rows.extend(grouped_clock([grouped[0][k] for k in ids], delta("age")))
        if spectra is not None:
            left, right = spectra[a["id"]], spectra[b["id"]]
            if repeats:
                rows.append(row("Median |Δz|", f"{np.median(np.abs(delta('z'))):.5f}"))
                cells = sum(
                    left[k]["origin"] == right[k]["origin"] and np.array_equal(left[k]["cells"], right[k]["cells"])
                    for k in ids
                )
                rows.append(row("Same 4 Å rest cells", f"{cells}/{len(ids)}"))
            same = [k for k in ids if np.array_equal(left[k]["fitted_spectrum"][0], right[k]["fitted_spectrum"][0])]
            rows.append(row("Identical fitted wavelengths · observed", f"{len(same)}/{len(ids)}"))
            if same:
                # The GAMA NUV substitution round-trips spectral units to 3.2e-16 relative.
                for i, label in [(1, "flux"), (2, "statistical errors")]:
                    equal = sum(
                        np.allclose(left[k]["fitted_spectrum"][i], right[k]["fitted_spectrum"][i], rtol=1e-12, atol=0)
                        for k in same
                    )
                    rows.append(row(f"Same {label} on those grids", f"{equal}/{len(same)}"))

        def fitted(p):
            return {b["name"]: (b["obs"], b["error"]) for b in p["bands"] if b["used"]}

        changes = Counter()
        for k in ids:
            first, second = fitted(x[k]), fitted(y[k])
            for band in sorted(first.keys() | second.keys()):
                if band not in first:
                    changes[f"+{band}"] += 1
                elif band not in second:
                    changes[f"−{band}"] += 1
                elif not np.allclose(first[band], second[band], rtol=1e-9, atol=0):
                    changes[f"Δ{band}"] += 1
        if changes:
            rows.append(row("Bands · + added, − removed, Δ flux or error", counts(changes.elements(), len(ids))))
    groups = {"Fit settings", "Selection", "Calibration and kinematics", "Priors", "Sampler", "Spectral model"}

    def settings(arm):
        return {v["label"]: v["value"] for g in arm["settings"] if g["title"] in groups for v in g["rows"]}

    left, right = settings(a), settings(b)
    for key in dict.fromkeys([*left, *right]):
        if left.get(key) != right.get(key):
            rows.append(row(key, f"{left.get(key, '—')} → {right.get(key, '—')}"))
    return result


def sdss_reference(sdss, gama):
    """Keep GAMA objects disjoint from SDSS even when a plate or fibre differs."""
    shared = {fit.meta["object_id"] for fit in sdss}
    catalogue = table(ROOT / "data/raw/gama_hunt2026/targets.csv")
    independent = {"hunt-" + r["CATAID"] for r in catalogue if r["sdss_bestObjID"] not in shared}
    return [fit for fit in gama if fit.point["id"] in independent]


def spectral_gradient_rows(points, dispersion, groups, cells, fractions, reference_age, draws=1000):
    """Measure matched spectral gradients separately from the individual age regression."""
    z = np.array([p["z"] for p in points])
    time = np.array([p["universe"] for p in points])
    x = -np.log1p(z)
    rows = []
    changes = []
    joint_controls = []
    ratios = [p["fibre_ratio"] for p in points if "fibre_ratio" in p]

    def value(samples):
        return f"{samples[0]:.3f} ± {samples[1:].std():.3f}"

    for fraction, data in zip(fractions, cells, strict=True):
        # Columns 0–8 are signal, residual and seven stellar responses.
        # A single burst omits the fraction derivative but keeps the residual template.
        mask = np.count_nonzero(data[:, :, 0], axis=0) >= max(5, int(np.ceil(.2 * len(z))))
        spectra = data[:, mask]
        if not fraction:
            spectra = np.delete(spectra, 9, axis=2)

        def fit(coordinate, sigma=None, aperture=None):
            estimates = differential_spectral_gradient(
                coordinate, spectra, dispersion=sigma, aperture=aperture, groups=groups, draws=draws, seed=SEED,
            )
            return mixture_age_gradient(estimates, reference_age, fraction)

        # Resample the same groups in both regressions. The covariance matters for ΔC.
        c, fixed = fit(time), fit(time, dispersion)
        rows.append(row(f"{100 * fraction:g}% recent mass",
                        f"C = {value(c)} · B = {value(fit(x))} Gyr · C at fixed σ = {value(fixed)}"))
        changes.append(row(f"Fixed σ · {100 * fraction:g}% recent mass",
                           f"ΔC = {value(fixed - c)} · B at fixed σ = {value(fit(x, dispersion))} Gyr"))
        if len(ratios) == len(points):
            both = fit(time, dispersion, ratios)
            joint_controls.append(row(
                f"Fixed σ and fibre ratio · {100 * fraction:g}% recent mass",
                f"C = {value(both)} · B = {value(fit(x, dispersion, ratios))} Gyr · ΔC from fixed σ = {value(both - fixed)}",
            ))
    prediction = within_group_gradient(x, time[:, None], groups)[0, 0]
    rows.append(row("Predicted B · Planck18", f"{prediction:.3f} Gyr"))
    rows.extend(expansion_rows(z, groups, within_only=True))
    rows.extend(changes)
    rows.extend(joint_controls)
    rows.append(row("Sampling", f"{draws:,} resamples of {len(np.unique(groups))} groups · fixed reference · seed {SEED}"))
    return rows


def sdss_width_limit(galaxy, ssp):
    """Compare library and instrumental widths only at retained native pixel centres."""
    from astropy.constants import c

    kind, width, grid = galaxy.spec["instrument"]
    if kind != "sigma_aa":
        raise ValueError(f"SDSS gradient requires a tabulated Gaussian σ in Å, found {kind}")
    wave = galaxy.spec["wavelength"]
    rest = wave / (1. + galaxy.z)
    library = np.interp(rest, ssp.ssp_wave, ssp.ssp_resolution) * wave / c.to_value("km/s")
    return galaxy.spec["mask"] & (library >= np.interp(wave, grid, width))


def sdss_resolution_flag(galaxy, ssp, matched):
    affected = sdss_width_limit(galaxy, ssp)
    rest = galaxy.spec["wavelength"] / (1. + galaxy.z)
    if affected.any():
        return dict(type="Resolution", text=(
            f"Library σ ≥ instrument σ at {affected.sum()} fitted pixels within "
            f"{span(rest[affected])} Å rest · {(matched & affected).sum()} in the differential clock"
        ))


def gradient_pixels(record, prediction=False):
    with h5py.File(record.meta["folder"] / DERIVED) as f:
        s = f["spectrum"]
        rest = s["wavelength"][:] / (1. + record.point["z"])
        data = (rest, s["mask"][:].astype(bool))
        return data + (s["observed"][:], s["posterior_q50"][:]) if prediction else data


def gradient_reference(training):
    reference = np.array([
        np.median([r.point[k] for r in training]) for k in ("age", "feh", "alpha", "cfe", "nfe")
    ])
    edges = np.arange(3604., 6001., CELL_WIDTH)
    residuals = fractional_residuals([gradient_pixels(r, True) for r in training], edges)
    template, contributors = residual_template(residuals, min_count=50)
    return reference, (edges, template), contributors


def gradient_grid(first):
    return stellar_grid_for_gradient(first.manifest, first.settings["abundance_response"])


@lru_cache(1)
def stellar_grid_for_gradient(manifest, response):
    import hashlib
    from ceridwen.ssps import SSPDataAfe
    from ceridwen.ssps.abundance_response import AlfCNResponse

    source = json.loads(manifest.read_text())["source"]
    with Path(source["grid"]).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != source["grid_sha256"]:
            raise ValueError("The local SDSS stellar grid differs from the fit manifest")
    ssp = SSPDataAfe.load(source["grid"], zsun=.0185, axis_meaning="feh")
    cn = AlfCNResponse.load(ROOT / response, sigma_catalog=250.)
    return ssp, cn


def sdss_spectral_gradient(sdss, gama):
    """Reproduce the paper's SDSS age gradient from spectral changes using the GAMA reference."""
    import gc
    import jax
    from scripts.per_galaxy_diagnostics import load_galaxy, sdss_gradient_cells

    jax.config.update("jax_enable_x64", True)
    records = sorted(sdss, key=lambda r: r.point["id"])
    training = sdss_reference(records, gama)
    reference, residual, contributors = gradient_reference(training)
    groups = redshift_pairs([r.point["z"] for r in records])
    spectra = [gradient_pixels(r) for r in records]
    edges = np.arange(4030., 6869., CELL_WIDTH)
    masks, _ = shared_spectral_masks(spectra, groups, (edges[0], edges[-1]), CELL_WIDTH)
    ssp, cn = gradient_grid(records[0])
    fractions = (0., .005, .015)
    dispersion, projected = [], []
    for i, (r, mask) in enumerate(zip(records, masks, strict=True), 1):
        galaxy = load_galaxy(r.meta["folder"])
        if flag := sdss_resolution_flag(galaxy, ssp, mask):
            r.point["flags"].append(flag)
        dispersion.append(galaxy.sigma_star_kms)
        projected.append(sdss_gradient_cells(
            galaxy, mask, edges, ssp, cn, reference, fractions, residual,
        ))
        if i % 4 == 0:
            jax.clear_caches()
            gc.collect()
        if i % 25 == 0 or i == len(records):
            print(f"Projected {i}/{len(records)} SDSS spectra", flush=True)
    cells = np.stack(projected, axis=1)
    counts = np.count_nonzero(cells[0, :, :, 0], axis=1)
    rows = spectral_gradient_rows([r.point for r in records], dispersion, groups, cells, fractions, reference[0])
    rows += [
        row("Method", "Spectra alone · common 4 Å cells within opposite redshift ranks · order 10 continuum · free gas fluxes"),
        row("Cells per spectrum", f"{counts.min()}–{counts.max()} within {edges[0]:g}–{edges[-1]:g} Å rest"),
        row("Reference", f"{len(training)} separate GAMA galaxies · median mass-weighted age {reference[0]:.3f} Gyr"),
        row("[Fe/H], [α/Fe], [C/Fe], [N/Fe]", ", ".join(f"{v:+.3f}" for v in reference[1:]) + " dex"),
        row("Formation history", "0.5 Gyr burst · recent component at constant rate from 6.3 Myr to 2 Gyr"),
        row("Residual amplitude", f"Free gradient · {np.sum(contributors >= 50)} cells with at least 50 GAMA spectra"),
    ]
    return {"title": "Differential spectra", "rows": rows}


def stratified_groups(z, sigma, fibre, selection, quartiles=4):
    """Match opposite redshift ranks within selection, dispersion and aperture."""
    import pandas as pd

    groups = np.empty(len(z), dtype=int)
    start = 0
    for sample in np.unique(selection):
        i = np.flatnonzero(selection == sample)
        k = pd.qcut(sigma[i], quartiles, labels=False)
        for dispersion in range(quartiles):
            j = i[k == dispersion]
            q = pd.qcut(fibre[j], quartiles, labels=False)
            for size in range(quartiles):
                members = j[q == size]
                labels = redshift_pairs(z[members])
                groups[members] = start + labels
                start += labels.max() + 1
    return groups


def joint_gradient_bounds(x, sigma, reference, fraction):
    """Constrain abundance, dispersion and recent mass over the observed range."""
    init = [*reference[1:], 0., 0., fraction, 0.]
    lower = [-2.5, -.2, -.3, -.3, -np.inf, -np.inf, 0., -np.inf]
    upper = [.25, .6, .5, 1., np.inf, np.inf, .1, np.inf]
    lo, hi = gradient_bounds(x, init, lower, upper)
    # The velocity dispersion response refers to each individual catalogue value.
    dx = x - x.mean()
    use = np.abs(dx) > 1.e-10
    first, last = (50. - sigma[use]) / dx[use], (600. - sigma[use]) / dx[use]
    lo[4], hi[4] = np.minimum(first, last).max(), np.maximum(first, last).min()
    if not fraction:
        return np.delete(lo, 6), np.delete(hi, 6)
    return lo, hi


def repeat_primaries(sdss):
    from astropy.io import fits
    from scripts.download_sdss_dr17 import RAW

    # These primary spectra are precisely the 62 with independent visits in the DR17 cross-match.
    train, test = [], []
    for record in sorted(sdss, key=lambda r: r.point["id"]):
        path = RAW / "spectra" / f"spec-{record.point['id']}.fits"
        with fits.open(path) as h:
            visits = int(h["SPECOBJ"].data["NSPECOBS"][0])
        (train if visits > 1 else test).append(record)
    return train, test


def joint_spectral_inputs(sdss, gama):
    train, test = repeat_primaries(sdss)
    others = sorted(sdss_reference(sdss, gama), key=lambda r: r.point["id"])
    if (len(train), len(test), len(others)) != (62, 439, 165):
        raise ValueError("The joint gradient requires 62 calibrators and 439 SDSS and 165 separate GAMA galaxies")
    selection = np.array(["SDSS"] * len(test) + ["GAMA"] * len(others))
    records = test + others
    z = np.array([r.point["z"] for r in records])
    sigma = np.array([r.meta["catalogue_sigma"] for r in records])
    fibre = np.array([r.point["fibre_ratio"] for r in records])
    groups = stratified_groups(z, sigma, fibre, selection)
    return train, records, z, sigma, fibre, selection, groups


# Selection counts from 10,000 resamples of the 44 SDSS plate groups.
# Each calibration maximises log p(fibre u | griz) on the 62 repeat primaries.
# Paper, "Choosing a common recent fraction before measuring the slope".
FIBRE_SELECTIONS = np.array([468, 1067, 2939, 3197, 1895, 424, 10])
FIBRE_FRACTIONS = np.arange(len(FIBRE_SELECTIONS)) * .00125
FIBRE_PREFERRED = .00375
REPEAT_PREFERRED = .0175
JOINT_SLOPES = np.arange(-14., 28.01, 2.)


def calibration_mixture(gradients, counts):
    """Combine independent training and test resamples without drawing a second random index."""
    samples = np.asarray(gradients)
    probabilities = np.asarray(counts) / np.sum(counts)
    means = samples[:, 1:].mean(axis=1)
    within = probabilities @ np.var(samples[:, 1:], axis=1)
    between = probabilities @ (means - probabilities @ means) ** 2
    return probabilities @ samples[:, 0], np.sqrt(within + between), np.sqrt(between)


def joint_gradient_estimates(x, sigma, fibre, groups, projected, reference, fraction, draws, *, controls=False,
                             extra=None, clusters=None, cluster_count=None):
    limits = joint_gradient_bounds(x, sigma, reference, fraction)
    if fraction == 0.:
        # At zero recent mass no linear trend is nonnegative on both sides of the pivot.
        projected = np.delete(projected, 9, axis=2)
    slopes = nonlinear_spectral_gradient(
        x, projected, JOINT_SLOPES, groups=groups, draws=draws, seed=SEED,
        dispersion=sigma if controls else None, aperture=fibre if controls else extra,
        nuisance_bounds=limits, clusters=clusters, cluster_count=cluster_count,
    )
    return mixture_age_gradient(slopes, reference[0], fraction), slopes[0]


def joint_gradient_rows(z, sigma, fibre, groups, selection, cells, reference, draws=1000, *, alternative=None,
                        aperture_name="fibre ratio", sensitivity=(), flagged=None, edges=None):
    """Measure a finite age change on each matched set without using a predicted age slope."""
    x = -np.log1p(z)
    coverage = cells[0, :, :, 0] != 0
    support = np.minimum.reduce([coverage[selection == name].mean(axis=0) for name in np.unique(selection)])
    keep = support >= .2
    predicted = within_group_gradient(x, Planck18.age(z).value[:, None], groups)[0, 0]
    estimates = []
    fractions = np.r_[FIBRE_FRACTIONS, REPEAT_PREFERRED]
    for i, f in enumerate(fractions):
        data = cells[i]
        args = x, sigma, fibre, groups, data[:, keep], reference, f, draws
        result, params = joint_gradient_estimates(*args)
        if f == FIBRE_PREFERRED:
            primary = result
            nuisance = params
            controls, _ = joint_gradient_estimates(*args, controls=True)
        estimates.append(result)
        del args, data
    repeats = estimates.pop()
    across, error, calibration = calibration_mixture(estimates, FIBRE_SELECTIONS)

    def summary(estimate, se):
        return f"B = {estimate:.2f} ± {se:.2f} Gyr · B / prediction = {estimate / predicted:.3f} ± {se / predicted:.3f}"

    def fixed(values):
        return summary(values[0], values[1:].std())

    # Hold the continuum projection fixed and tighten the wavelength requirement in the slope only.
    windows = []
    preferred = cells[np.flatnonzero(FIBRE_FRACTIONS == FIBRE_PREFERRED)[0]]
    for name, values in sensitivity:
        adjusted, _ = joint_gradient_estimates(
            x, sigma, fibre, groups, preferred[:, keep], reference, FIBRE_PREFERRED, draws, extra=values,
        )
        change = adjusted - primary
        windows.append(row(name, f"{fixed(adjusted)} · ΔB = {change[0]:+.2f} ± {change[1:].std():.2f} Gyr"))
    if flagged is not None and np.any(flagged):
        # Zero the complete groups, retaining the same pivot and bootstrap multiplicities.
        reject = np.isin(groups, groups[flagged])
        subset = preferred[:, keep]
        subset[reject] = 0.
        for control, baseline in ((False, primary), (True, controls)):
            reduced, _ = joint_gradient_estimates(
                x, sigma, fibre, groups, subset, reference, FIBRE_PREFERRED, draws, controls=control,
            )
            delta = reduced - baseline
            label = "With log σ★ and fibre ratio" if control else "Matched groups"
            windows.append(row(
                f"{label} · omit {reject.sum()} members of flagged imaging groups",
                f"B = {reduced[0]:.2f} ± {reduced[1:].std():.2f} Gyr · ΔB = {delta[0]:+.2f} ± {delta[1:].std():.2f} Gyr",
            ))
        del subset
    subsets = [(f"At least {t:.0%} of each selection", support >= t) for t in (.5, .8)]
    if edges is not None:
        subsets.extend(gradient_band_tests(edges, keep))
    for name, subset in subsets:
        narrow, _ = joint_gradient_estimates(
            x, sigma, fibre, groups, preferred[:, subset], reference, FIBRE_PREFERRED, draws,
        )
        change = narrow - primary
        windows.append(row(
            name,
            f"{subset.sum()} cells · {fixed(narrow)} · ΔB = {change[0]:+.2f} ± {change[1:].std():.2f} Gyr",
        ))
    if alternative is not None:
        alt, _ = joint_gradient_estimates(
            x, sigma, fibre, groups, cells[-1][:, keep], alternative, FIBRE_PREFERRED, draws,
        )
        change = alt - primary
        windows.append(row(
            f"Reference age {alternative[0]:.3f} Gyr", f"{fixed(alt)} · ΔB = {change[0]:+.2f} ± {change[1:].std():.2f} Gyr",
        ))
    dx = x - x.mean()
    values = nuisance[1:5] * dx[:, None] + reference[1:]
    recent_age = 1.00315
    burst = (reference[0] - FIBRE_PREFERRED * recent_age) / (1. - FIBRE_PREFERRED) + nuisance[0] * dx
    amount = FIBRE_PREFERRED + nuisance[7] * dx
    age = (1. - amount) * burst + amount * recent_age
    rows = [
        row("B · fixed recent mass fraction", fixed(primary)),
        row("B · including uncertainty in recent mass", summary(across, error)),
        row("Contribution from the fraction", f"{calibration:.2f} Gyr · {FIBRE_SELECTIONS.sum():,} calibration draws"),
        row(f"Add log σ★ and {aperture_name}", fixed(controls)),
        row("Use fraction from repeat spectra", fixed(repeats)),
        row("Wavelength cells", f"{keep.sum()} at ≥20% coverage per selection · {np.sum(support == 1)} common to all galaxies"),
        *windows,
        row("Predicted B · Planck18", f"{predicted:.3f} Gyr"),
        *expansion_rows(z, groups, within_only=True),
        row("Mean trends at fixed calibration",
            " · ".join(f"{key} {span(a, 3)}" for key, a in zip(("[Fe/H]", "[α/Fe]", "[C/Fe]", "[N/Fe]"), values.T))),
        row("Mean [Z/H] · MIST", span(mist_metallicity(values[:, 0], values[:, 1]), 3) + " dex"),
        row("Mean stellar ages", f"{span(age, 2)} Gyr · {span(100 * amount, 3)}% recent mass"),
        row("Age comparison", f"{np.sum(burst + .25 > Planck18.age(z).value):,} older burst edges above the Planck18 age"),
        row("Sampling", f"{draws:,} draws of {len(np.unique(groups))} whole groups · seed {SEED}"),
    ]
    return rows, keep


def joint_spectral_gradient(sdss, gama):
    """Calibrate on repeat primaries, then project independent galaxies from both selections."""
    import gc
    import jax
    from scripts.per_galaxy_diagnostics import load_galaxy, sdss_gradient_cells

    jax.config.update("jax_enable_x64", True)
    train, records, z, sigma, fibre, selection, groups = joint_spectral_inputs(sdss, gama)
    reference, residual, contributors = gradient_reference(train)
    ssp, cn = gradient_grid(records[0])
    for r in train:
        r.point["parameters"].append(row("Joint spectral clock", "SDSS calibration · repeat primary"))
    edges = np.arange(4030., 6739., CELL_WIDTH)
    spectra = [gradient_pixels(r) for r in records]
    masks, _ = shared_spectral_masks(spectra, groups, (edges[0], edges[-1]), CELL_WIDTH)
    x = -np.log1p(z)
    fractions = np.r_[FIBRE_FRACTIONS, REPEAT_PREFERRED]
    cells = np.empty((len(fractions), len(records), len(edges) - 1, 11 + len(JOINT_SLOPES)), dtype=np.float32)
    affected = []
    for i, (record, mask) in enumerate(zip(records, masks, strict=True)):
        galaxy = load_galaxy(record.meta["folder"])
        affected.append(sdss_width_limit(galaxy, ssp)[mask])
        cells[:, i] = sdss_gradient_cells(
            galaxy, mask, edges, ssp, cn, reference, fractions, residual, shifts=JOINT_SLOPES * (x[i] - x.mean()),
        )
        if (i + 1) % 4 == 0:
            jax.clear_caches()
            gc.collect()
        if (i + 1) % 25 == 0 or i == len(records) - 1:
            print(f"Projected {i + 1}/{len(records)} matched SDSS and GAMA spectra", flush=True)

    rows, keep = joint_gradient_rows(z, sigma, fibre, groups, selection, cells, reference, edges=edges)
    counts, pixels, limits = [], [], []
    for i, (record, mask, (rest, _)) in enumerate(zip(records, masks, spectra, strict=True)):
        wave = rest[mask]
        index = np.searchsorted(edges, wave, side="right") - 1
        hit = affected[i][keep[index]]
        wave = wave[keep[index]]
        if hit.any():
            record.point["flags"].append(dict(type="Resolution", text=(
                f"Library σ ≥ instrument σ at {hit.sum()} pixels within {span(wave[hit])} Å rest in the joint clock"
            )))
        counts.append(int(np.count_nonzero(cells[0, i, keep, 0])))
        pixels.append(len(wave))
        limits.extend((wave.min(), wave.max()))
        record.point["parameters"].append(row(
            "Joint spectral clock",
            f"Group {groups[i] + 1} · {counts[-1]} cells · {len(wave)} pixels · {span(wave)} Å rest",
        ))
    meta = [
        row("Independent spectra", "439 SDSS + 165 GAMA · SDSS fibres · 5 shared imaging IDs counted once"),
        row("Groups", "Dispersion quartiles, then r fibre / model quartiles in each selection · opposite redshift ranks"),
        row("Retained wavelengths",
            f"{span(limits)} Å rest · {sum(pixels):,} pixels · {span(counts, 0)} of {keep.sum()} matched 4 Å cells per galaxy"),
        row("Fitted model", "0.5 Gyr burst · order 10 continuum · free gas amplitudes · abundance and velocity trends"),
        row("Time coordinate", "−ln(1+z) · trial burst gradients from −14 to +28 Gyr in 2 Gyr steps"),
        row("Calibration", f"62 separate SDSS galaxies · median age {reference[0]:.3f} Gyr · {np.sum(contributors >= 50)} residual cells"),
        row("Reference [Fe/H], [α/Fe], [C/Fe], [N/Fe]", ", ".join(f"{v:+.3f}" for v in reference[1:]) + " dex"),
        row("Recent mass", "6.3 Myr–2 Gyr · 0.375% from fibre u prediction or 1.75% from repeat spectra"),
        row("Fibre calibration", "44 groups of plates · reference age, abundances and residual spectrum held fixed"),
    ]
    return {"title": "SDSS and GAMA · matched spectra", "rows": rows + meta}


# Second calibration in Table "Finite changes fitted to the SDSS spectra".
# Medians from the two-component fits of the same 62 repeat primaries.
CONTROL_ALTERNATIVE = np.array([6.26539606, -.06687268, .31185503, .21515221, .27558188])
CONTROL_FRACTIONS = np.r_[FIBRE_FRACTIONS, REPEAT_PREFERRED, FIBRE_PREFERRED]


@dataclass
class ControlSpectrum:
    z: float
    sigma_star_kms: float
    spec: dict
    sfh_edges_gyr = (0., 15.)


def control_target(item):
    return f"{int(item['plate']):04d}-{item['mjd']}-{int(item['fiberID']):04d}"


def control_spectrum(item, path):
    """Use the 501-object SDSS masks on native DR17 pixels before matching within groups."""
    from scripts.sdss_spectra import SF11_R, read_repeat_fnu

    z = float(item["z"])
    # A common normalization of flux and error cancels in project_spectral_response.
    wave, flux, error, valid, lsf = read_repeat_fnu(path, float(item["extinction_r"]) / SF11_R, 1.)
    valid &= np.isfinite(flux) & np.isfinite(error) & (error > 0)
    rest = wave / (1. + z)
    valid &= (rest >= 3604.) & (rest <= 7079.3)
    windows = mask_windows((3934.77, 3966.6, 3973.3, 4227.92), ("NaD",), (("Telluric", 7590., 7660.),))
    for _, lower, upper, observed in windows:
        coordinate = wave if observed else rest
        valid &= (coordinate < lower) | (coordinate > upper)
    return ControlSpectrum(z, float(item["velDisp"]), dict(
        wavelength=wave, flux=np.nan_to_num(flux), uncertainty=np.where(valid, error, 1.), mask=valid,
        instrument=("sigma_aa", lsf, wave),
    ))


def control_groups(catalogue):
    z, sigma, fibre, model = (
        np.array([float(r[key]) for r in catalogue]) for key in ("z", "velDisp", "fiberFlux_r", "modelFlux_r")
    )
    selection = np.full(len(z), "SDSS")
    ratio = fibre / model
    return z, sigma, ratio, selection, stratified_groups(z, sigma, ratio, selection)


# Non-overlapping Cheng et al. 2025 objects, age_met_cat.dat from arXiv:2505.08858.
# SHA256 ea7655105a6bb40a825a3887ebdbc1f5723ae9e886eb0c7d38f6821f2d1dabd6.
# Medians after taking one median per galaxy (307 ages and Fe, 84 Mg).
LEGA_REFERENCE = np.array([3.0436871, -.0997, .2697375, 0., 0.])
LEGA_TRIALS = np.array([LEGA_REFERENCE, LEGA_REFERENCE + [0., 0., 0., .15, .30], [4.5, -.2, .2, 0., 0.]])
LEGA_EDGES = np.arange(3604., 7079.3, CELL_WIDTH)
# Cheng means weighted to the 4 × 4 redshift and dispersion cells of the 529.
# The other age and composition inputs come from Beverage et al. 2023,
# Figs 6 and 7 near 205 km/s. [Mg/Fe] is the proxy for [alpha/Fe].
LEGA_CALIBRATIONS = np.array([
    [3.14786, -.14297, LEGA_REFERENCE[2], .15, .24],
    [3.63, -.05, .27, .15, .24],
    [3.35, -.05, .27, .15, .24],
    [3.99, -.05, .27, .15, .24],
    [LEGA_REFERENCE[0], -.05, .27, .15, .24],
    [3.63, -.05, .27, 0., 0.],
    LEGA_REFERENCE,
])


def legac_exposures():
    from astropy.table import Table

    catalogue = Table.read(ROOT / "data/raw/legac_dr3/legac_DR3.fits", hdu=1).to_pandas()
    for col in ("SPECT_ID", "Filename"):
        catalogue[col] = catalogue[col].str.decode("ascii").str.strip()
    return catalogue


def legac_candidates(original_ids):
    """Keep the original exposure per object and add passive objects without requiring a full photometric fit."""
    import pandas as pd
    from astropy.constants import c
    from astropy.table import Table

    raw = ROOT / "data/raw"
    catalogue = legac_exposures()
    photo = Table.read(raw / "cosmos2015/cosmos2015_legac_dr3_photometry_1arcsec.fits").to_pandas()
    cat = catalogue.join(photo.set_index("LEGAC_INDEX")[["NUVMag", "RMag", "JMag", "Fipap3", "Fzppap3", "FKsap3"]])
    primary = (cat.FLAG_PRIMARY == 1) & (cat.FLAG_SPEC == 0) & (cat.SN > 0)
    galaxy = primary & (cat.FLAG_MORPH == 0) & cat.SIGMA_STARS_PRIME.notna() & (cat.Z >= .6) & (cat.Z < 1.)
    colour = cat.NUVMag - cat.RMag
    passive = (cat[["NUVMag", "RMag", "JMag"]] > -40).all(axis=1)
    passive &= (colour > 3.1) & (colour > 3. * (cat.RMag - cat.JMag) + 1.)
    passive &= (cat.OII_3727_EW < 5) | cat.OII_3727_EW.isna()
    for line in ("OII_3727", "OIII_5007"):
        passive &= ~((cat[line + "_EW"] / cat[line + "_EW_ERR"]).abs() >= 3.)
    sample = cat[galaxy & passive].copy()
    sample["initial"] = sample.SPECT_ID.isin(original_ids)
    sample = sample.sort_values(["initial", "SN", "SPECT_ID"], ascending=[False, False, True])
    sample = sample.drop_duplicates("OBJECT").sort_values("SPECT_ID")
    # Same library-width exclusion as in the original 347.
    instrument = c.to_value("km/s") / 2500 / np.sqrt(8 * np.log(2.))
    sample = sample[np.hypot(sample.SIGMA_STARS_PRIME, instrument) >= 100.].copy()
    # Estimate the relation of S/N to apparent i+ flux on other primary spectra.
    other = cat[primary & (cat.Fipap3 > 0) & ~cat.OBJECT.isin(sample.OBJECT)]
    coeff = np.polyfit(np.log10(other.Fipap3.to_numpy(float)), np.log10(other.SN.to_numpy(float)), 1)
    residual = np.log10(other.SN.to_numpy(float)) - np.polyval(coeff, np.log10(other.Fipap3.to_numpy(float)))
    masks = other.SPECT_ID.str.split("_").str[0]
    sample["slitmask"] = sample.SPECT_ID.str.split("_").str[0]
    sample["other_slits"] = sample.slitmask.map(pd.Series(residual, index=other.index).groupby(masks).mean())
    sample["sn_residual"] = np.log10(sample.SN.to_numpy(float)) - np.polyval(coeff, np.log10(sample.Fipap3.to_numpy(float)))
    return sample, coeff, len(other)


def legac_visits(selected):
    """Compare exposures of the same object on the selected redshift and dispersion scale."""
    catalogue = legac_exposures()
    valid = (catalogue.FLAG_SPEC == 0) & (catalogue.SN > 0)
    repeat = catalogue[valid & catalogue.OBJECT.isin(selected.OBJECT) & ~catalogue.SPECT_ID.isin(selected.SPECT_ID)]
    visits = catalogue[catalogue.SPECT_ID.isin(selected.SPECT_ID) | catalogue.SPECT_ID.isin(repeat.SPECT_ID)]
    visits = visits[visits.OBJECT.isin(repeat.OBJECT)].copy()
    visits["initial"] = visits.SPECT_ID.isin(selected.SPECT_ID)
    visits["own_z"] = visits.Z.copy()
    first = selected.set_index("OBJECT")
    for key in ("Z", "SIGMA_STARS_PRIME", "Fipap3"):
        visits[key] = visits.OBJECT.map(first[key])
    visits["slitmask"] = visits.SPECT_ID.str.split("_").str[0]
    return visits.sort_values(["OBJECT", "initial", "SPECT_ID"], ascending=[True, False, True])


def legac_spectrum(item):
    """Native LEGA-C DR3 pixels, in the units and masks of the wide fits."""
    from astropy.io import fits
    from specutils.utils.wcs_utils import air_to_vac

    with fits.open(ROOT / "data/raw/legac_dr3/sp" / item.Filename) as hdus:
        wave, flux, error, quality = (hdus[1].data[k][0] for k in ("WAVE", "FLUX", "ERR", "QUAL"))
        resolution = float(hdus[0].header["SPEC_RES"])
    z = float(item.Z)
    wavelength = air_to_vac(wave * u.AA)
    unit = 1.e-19 * u.erg / u.s / u.cm**2 / u.AA
    flux, error = [(v * unit).to_value(u.erg / u.s / u.cm**2 / u.Hz, equivalencies=u.spectral_density(wavelength))
                   for v in (flux, error)]
    wave = wavelength.to_value(u.AA).astype(float)
    valid = (quality == 0) & np.isfinite(flux) & np.isfinite(error) & (error > 0.)
    error = np.where(valid, error, 1.)
    rest = wave / (1. + z)
    valid &= (rest >= 3604.) & (rest <= 7079.3)
    windows = mask_windows((3934.77, 3966.6, 3973.3, 4227.92), ("NaD",), (("Telluric", 7590., 7660.),))
    for _, lo, hi, observed in windows:
        coord = wave if observed else rest
        valid &= (coord < lo) | (coord > hi)
    return ControlSpectrum(z, float(item.SIGMA_STARS_PRIME), dict(
        wavelength=wave, flux=np.nan_to_num(flux), uncertainty=error, mask=valid,
        instrument=("R_fwhm", resolution, None),
    ))


def matched_legac_groups(z, sigma, coverage, sn=None):
    """Maximise redshift leverage times common coverage across the two halves of each stratum."""
    import pandas as pd
    from scipy.optimize import linear_sum_assignment

    x = -np.log1p(z)
    bins = pd.qcut(sigma, 4, labels=False)
    if sn is not None:
        for i in range(4):
            subset = np.flatnonzero(bins == i)
            bins[subset] += 4 * pd.qcut(sn[subset], 4, labels=False)
    count = 0
    groups = np.full(len(x), -1)
    pixels = coverage.astype(np.int32)
    weight = (x[:, None] - x[None, :])**2 * (pixels @ pixels.T)
    for b in np.unique(bins):
        sub = np.flatnonzero(bins == b)
        sub = sub[np.argsort(z[sub], kind="stable")]
        half = len(sub) // 2
        low, high = sub[:half], sub[-half:]
        i, j = linear_sum_assignment(weight[np.ix_(low, high)], maximize=True)
        a, c = low[i], high[j]
        groups[a] = groups[c] = np.arange(count, count + half)
        if len(sub) % 2:
            # Add the middle galaxy where the gain in within-group variance is largest.
            m = sub[half]
            cells = (coverage[a] & coverage[c] & coverage[m]).sum(1)
            power = ((x[a] - x[c])**2 + (x[a] - x[m])**2 + (x[c] - x[m])**2) / 3.
            groups[m] = groups[a[np.argmax(cells * power - weight[a, c] / 2.)]]
        count += half
    return groups


def legac_inputs(sample, *, visits=False):
    z = sample.Z.to_numpy(float)
    dispersion = sample.SIGMA_STARS_PRIME.to_numpy(float)
    galaxies = [legac_spectrum(row) for row in sample.itertuples()]
    obs = [(g.spec["wavelength"] / (1. + g.z), g.spec["mask"]) for g in galaxies]
    limits = (LEGA_EDGES[0], LEGA_EDGES[-1])
    if visits:
        _, group, n = np.unique(sample.OBJECT, return_inverse=True, return_counts=True)
        masks, _ = shared_spectral_masks(obs, group, limits, CELL_WIDTH)
        log_sn = np.log10(sample.SN.to_numpy(float))
        offset = log_sn - (np.bincount(group, weights=log_sn) / n)[group]
        injected = offset[:, None] * np.array([0., -3., 3.])
        return galaxies, obs, group[None, :], [masks], offset, injected
    _, valid = shared_spectral_masks(obs, np.arange(len(z)), limits, CELL_WIDTH)
    groups = [matched_legac_groups(z, dispersion, valid, sn) for sn in (None, sample.SN.to_numpy())]
    masks = [shared_spectral_masks(obs, group, limits, CELL_WIDTH)[0] for group in groups]
    x = -np.log1p(z)
    histories = [Planck18, *(model for _, _, model in expansion_models())]
    models = np.stack([-m.lookback_time(z).value for m in histories], axis=1)
    return galaxies, obs, np.stack(groups), masks, x - x.mean(), models - models.mean(axis=0)


def write_legac_projections(handle, sample, original, *, references=LEGA_TRIALS, visits=False):
    """Cache native wavelength cells, trial contrasts and independent input histories."""
    import gc
    import hashlib
    import subprocess
    import jax
    from scripts.per_galaxy_diagnostics import legac_gradient_cells

    galaxies, spectra, groups, masks, dx, injected = legac_inputs(sample, visits=visits)
    manifest = ROOT / "results/legac-wide-clock/part01/run/manifest.json"
    source = json.loads(manifest.read_text())["source"]
    paths = [ROOT / "data/raw/legac_dr3/sp" / f for f in sample.Filename]
    # Require the youngest edge of every trial burst to remain positive.
    slopes = np.arange(-7., 7.125, .25) if visits else np.arange(-16., 19. if original else 23.)
    signature = dict(
        target=np.array(sample.SPECT_ID.tolist(), dtype="S"), object_id=sample.OBJECT.values,
        z=sample.Z.to_numpy(float), sigma=sample.SIGMA_STARS_PRIME.to_numpy(float),
        sn=sample.SN.values, initial=sample.initial.values, group=groups, reference=references,
        edges=LEGA_EDGES, shift=dx, trial_slopes=slopes, injected_ages=injected,
        file_sha256=np.array([hashlib.sha256(p.read_bytes()).hexdigest() for p in paths], dtype="S"),
    )
    if visits:
        signature["visit_z"] = sample.own_z.to_numpy(float)
    if "done" not in handle:
        for name, data in signature.items():
            handle.create_dataset(name, data=data)
        handle.attrs["grid"] = source["grid_sha256"]
        handle.attrs["shared_code_revision"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
        ).strip()
        tests = ("injected slopes 0,-3,+3 Gyr per dex of S/N" if visits else
                 "three expansion histories,other references in cyclic order flat and coeval")
        handle.attrs["columns"] = "signal,residual,age,Fe,alpha,C,N,dispersion,velocity,trial slopes," + tests
        n = len(sample)
        handle.create_dataset("matched_rest", (len(groups), n), dtype=h5py.vlen_dtype(np.dtype("f8")))
        size = len(LEGA_EDGES) - 1, 9 + len(slopes) + injected.shape[1] + 2 * (len(references) - 1)
        handle.create_dataset("cells", (len(groups), len(references), n, *size), "f4", chunks=(1, 1, 1, *size),
                              compression="lzf", shuffle=True)
        handle.create_dataset("done", (n,), dtype="bool")
    else:
        if handle.attrs["grid"] != source["grid_sha256"]:
            raise ValueError("The LEGA-C stellar grid has changed")
        for name, data in signature.items():
            if not np.array_equal(handle[name][:], data):
                raise ValueError(f"Different {name} in {handle.filename}. Use a separate --output directory.")
    pending = np.flatnonzero(~handle["done"][:])
    if not len(pending):
        return
    jax.config.update("jax_enable_x64", True)
    ssp, cn = stellar_grid_for_gradient(manifest, source["experiment"][0]["settings"]["abundance_response"])
    for count, i in enumerate(pending, 1):
        matched = [v[i] for v in masks]
        handle["cells"][:, :, i] = legac_gradient_cells(
            galaxies[i], matched, LEGA_EDGES, ssp, cn, references, slopes * dx[i], injected[i],
        )
        for k, mask in enumerate(matched):
            handle["matched_rest"][k, i] = spectra[i][0][mask]
        handle.flush()
        handle["done"][i] = True
        handle.flush()
        if count % 6 == 0:
            jax.clear_caches()
            gc.collect()
        if count % 20 == 0 or count == len(pending):
            print(f"Projected {count}/{len(pending)} pending LEGA-C spectra", flush=True)


def legac_response_fit(handle, mode=0, calibration=0, *, coverage=.2, draws=1000,
                        dispersion=False, covariate=None, injection=None, weights=None, clusters=None, subset=None):
    """Fit the same trial spectra after changing one projection or one group-level control."""
    z, sigma = handle["z"][:], handle["sigma"][:]
    x = handle["shift"][:] if "visit_z" in handle else -np.log1p(z)
    ref, grid = handle["reference"][calibration], handle["trial_slopes"][:]
    data = handle["cells"][mode, calibration]
    use = (data[:, :, 0] != 0).mean(axis=0) >= coverage
    if subset is not None:
        use &= subset
    data = data[:, use, :]
    if injection is not None:
        data[:, :, 1] = data[:, :, 9 + len(grid) + injection]
    # Zero young fraction leaves just the six nuisance slopes in this model.
    limits = tuple(v[:-1] for v in joint_gradient_bounds(x, sigma, ref, 0.))
    data = data[:, :, :9 + len(grid)]
    if weights is not None:
        data = data * np.asarray(weights)[:, None, None]
    fit = nonlinear_spectral_gradient(
        x, data, grid, groups=handle["group"][mode], nuisance_bounds=limits, draws=draws,
        dispersion=sigma if dispersion else None, aperture=covariate, seed=SEED, clusters=clusters,
    )
    return fit, use


def legac_objects(handle, sample, mode, keep):
    z, groups, sn = handle["z"][:], handle["group"][mode], handle["sn"][:]
    objects = []
    for i, (item, rest) in enumerate(zip(sample.itertuples(), handle["matched_rest"][mode], strict=True)):
        index = np.searchsorted(LEGA_EDGES, rest, side="right") - 1
        used = keep[index]
        w, index = rest[used], index[used]
        parts = np.split(w, np.flatnonzero(np.diff(index) > 1) + 1)
        objects.append(dict(
            id=item.SPECT_ID, group=int(groups[i]) + 1, z=z[i], sigma=float(item.SIGMA_STARS_PRIME),
            sn=float(sn[i]), pixels=len(w), cells=len(np.unique(index)), initial=bool(item.initial),
            low=w.min(), high=w.max(), coverage=", ".join(span(part) for part in parts),
            flux=float(item.Fipap3), mask=item.slitmask,
        ))
        if "visit_z" in handle:
            objects[-1].update(visit_z=float(item.own_z), label="Selected" if item.initial else "Repeat")
    return objects


def legac_projection_table(handle, sample, mode, draws=1000):
    z, groups, sn = handle["z"][:], handle["group"][mode], handle["sn"][:]
    x = -np.log1p(z)
    prediction = within_group_gradient(x, handle["injected_ages"][:], groups)[0]
    reference = handle["reference"][0]
    fit, keep = legac_response_fit(handle, mode, draws=draws)
    slope = fit[:, 0]
    objects = legac_objects(handle, sample, mode, keep)

    def summary(values):
        b, error = values[0], values[1:].std()
        return f"B = {b:.2f} ± {error:.2f} Gyr · B / prediction = {b/prediction[0]:.3f} ± {error/prediction[0]:.3f}"

    def variant(label, **kw):
        beta, _ = legac_response_fit(handle, mode, draws=draws, **kw)
        change = beta[:, 0] - slope
        return row(label, f"{summary(beta[:, 0])} · ΔB = {change[0]:+.2f} ± {change[1:].std():.2f} Gyr")

    coverage = handle["cells"][mode, 0, :, :, 0] != 0
    tests = [variant("Add log σ★", dispersion=True)]
    if mode == 0:
        tests.extend(variant(name, subset=subset) for name, subset in gradient_band_tests(LEGA_EDGES, keep))
        tests.extend([
            variant(f"At least 50% coverage · {np.sum(coverage.mean(axis=0) >= .5)} cells", coverage=.5),
            variant("Add S/N", covariate=sn),
            variant("Add log S/N", covariate=np.log10(sn)),
            variant("Add log i+ flux", covariate=np.log10(sample.Fipap3.to_numpy(float))),
            variant("Add log z++ flux", covariate=np.log10(sample.Fzppap3.to_numpy(float))),
            variant("Add log Kₛ flux", covariate=np.log10(sample.FKsap3.to_numpy(float))),
            variant("Add log S/N residual at fixed i+", covariate=sample.sn_residual.to_numpy()),
            variant("Add mean residual of other slits", covariate=sample.other_slits.to_numpy()),
            variant("Multiply spectral weights by (S/N)²", weights=sn / np.median(sn)),
        ])
    tests.extend([
        variant("Reference [C/Fe] +0.15, [N/Fe] +0.30", calibration=1),
        variant("Reference 4.5 Gyr, [Fe/H] −0.20, [α/Fe] +0.20", calibration=2),
    ])
    if mode == 0:
        recovery = [legac_response_fit(handle, mode, injection=i, draws=0)[0][0, 0] for i in range(7)]
        tests.extend([
            row("Recovery · three input histories", " · ".join(
                f"{a:.2f} → {b:.2f} Gyr" for a, b in zip(prediction, recovery[:3], strict=True))),
            row("Input with enhanced C and N", f"Flat → {recovery[3]:.2f} · coeval → {recovery[4]:.2f} Gyr"),
            row("Input with the 4.5 Gyr reference", f"Flat → {recovery[5]:.2f} · coeval → {recovery[6]:.2f} Gyr"),
        ])
    dx = x - x.mean()
    age = reference[0] + dx * slope[0]
    chemistry = reference[1:] + dx[:, None] * fit[0, 1:5]
    grid = handle["trial_slopes"][:]
    n = len(np.unique(groups))
    support = [p["cells"] for p in objects]
    metadata = [
        row("Spectral gradient", summary(slope)),
        row("Sample", f"{len(z)} galaxies · z {span(z, 4)} · {n} groups · median S/N {np.median(sn):.1f} per pixel"),
        row("Pairing", "Dispersion quartiles" + (" then S/N quartiles" if mode else "") +
            " · maximise shared cell count × squared difference in ln(1+z) across redshift halves"),
        row("Spectrum", f"{min(p['low'] for p in objects):.1f}–{max(p['high'] for p in objects):.1f} Å rest · "
            f"{sum(p['pixels'] for p in objects):,} pixels · {span(support, 0)} matched 4 Å cells per galaxy"),
        row("Coverage", f"{keep.sum()} cells in ≥20% of galaxies · {coverage.all(axis=0).sum()} in all"),
        row("Mean age", f"{span(age, 2)} Gyr · {np.sum(age + .5 > Planck18.age(z).value)} older burst edges above Planck18"),
        row("Mean abundance trends", " · ".join(f"{key} {span(values, 3)}" for key, values in zip(
            ("[Fe/H]", "[α/Fe]", "[C/Fe]", "[N/Fe]"), chemistry.T, strict=True))),
        row("Mean [Z/H] · MIST", span(mist_metallicity(chemistry[:, 0], chemistry[:, 1]), 3) + " dex"),
        row("Trial slopes", f"{grid[0]:g} to {grid[-1]:g} Gyr in 1 Gyr steps · {draws:,} group draws · seed {SEED}"),
        row("Predicted B · Planck18", f"{prediction[0]:.3f} Gyr"),
        *expansion_rows(z, groups, within_only=True),
        *tests,
        row("Unusual behaviour", f"{sum(q < 83 for q in support)} spectra below the original narrow minimum of 83 cells"),
    ]
    return {"title": f"{len(z)} galaxies · " + ("dispersion and S/N" if mode else "dispersion"),
            "rows": metadata, "objects": objects}


def legac_calibration_rows(handle, mode=0, draws=1000):
    """Compare reference choices on identical observed spectra and noiseless inputs."""
    references = handle["reference"][:]
    prediction = within_group_gradient(-np.log1p(handle["z"][:]), handle["injected_ages"][:],
                                       handle["group"][mode])[0, 0]
    slopes = [legac_response_fit(handle, mode, i, draws=draws)[0][:, 0] for i in range(len(references))]
    rows = [
        row("Literature checks", "Cheng et al. 2025 · 307 disjoint galaxies weighted to the redshift and σ★ "
            "quartiles of the 529 · 84 [Mg/Fe] measurements, all at z < 0.75"),
        row("Beverage et al. 2023", "Figs 6–7 · 135 UVJ quiescent galaxies at 0.6 < z < 0.75 · "
            "bin near 205 km/s · [Mg/Fe] proxy for [α/Fe] · single-population age"),
        row("Reference changes", "Age in Gyr · [Fe/H], [α/Fe], [C/Fe], [N/Fe] in dex · ΔB relative to the original reference"),
    ]
    names = ("Weighted Cheng with Beverage C and N", "Beverage", "Lower age", "Upper age",
             "Cheng age with Beverage abundances", "Beverage with solar C and N")
    for name, ref, slope in zip(names, references[:-1], slopes[:-1], strict=True):
        value, err = slope[0], slope[1:].std()
        difference = slope - slopes[-1]
        params = f"{ref[0]:.3f} · " + ", ".join(f"{v:+.3f}" for v in ref[1:])
        rows.append(row(name, f"{params} · B = {value:.2f} ± {err:.2f} Gyr · "
                        f"B / prediction = {value/prediction:.3f} ± {err/prediction:.3f} · "
                        f"ΔB = {difference[0]:+.2f} ± {difference[1:].std():.2f} Gyr"))
    if mode == 0:
        # Each fit stores the other input populations in cyclic order, flat then coeval.
        for i, name in ((0, "Weighted Cheng"), (1, "Beverage"), (len(references) - 1, "Original Cheng")):
            output = []
            for k in (0, 1, len(references) - 1):
                injection = 0 if k == i else 2 + 2 * ((k - i) % len(references))
                recovered = legac_response_fit(handle, mode, i, draws=0, injection=injection)[0][0, 0]
                output.append(f"{recovered:.2f}")
            rows.append(row(f"Recovery · {name} fit", f"Input B = {prediction:.2f} Gyr · "
                            "weighted, Beverage and original inputs give " + ", ".join(output) + " Gyr"))
    return rows


def legac_visit_table(handle, sample, draws=1000):
    """Measure a spurious age change between repeat spectra with one intercept per object."""
    group = handle["group"][0]
    blocks = connected_plates(group, sample.slitmask.to_numpy())
    n = len(np.unique(group))
    fit, keep = legac_response_fit(handle, draws=draws, clusters=blocks)
    by_object, _ = legac_response_fit(handle, draws=draws)
    beta = fit[:, 0]
    check = [legac_response_fit(handle, draws=0, injection=i)[0][0, 0] for i in range(3)]
    omit = [legac_response_fit(handle, draws=0, weights=blocks != k)[0][0, 0] for k in np.unique(blocks)]
    objects = legac_objects(handle, sample, 0, keep)
    dz = np.abs(handle["z"][:] - handle["visit_z"][:])
    rows = [
        row("Change with log₁₀ S/N", f"{beta[0]:+.2f} ± {beta[1:].std():.2f} Gyr per dex · expected zero"),
        row("Resampling", f"{draws:,} draws of {len(omit)} sets linked by slit mask · seed {SEED}"),
        row("Omit one set at a time", f"{span(omit, 2)} Gyr per dex"),
        row("Resample galaxies instead", f"{beta[0]:+.2f} ± {by_object[1:, 0].std():.2f} Gyr per dex"),
        row("Exposures", f"{len(sample)} spectra of {n} galaxies on {sample.slitmask.nunique()} masks · "
            f"S/N {span(sample.SN, 1)} per pixel"),
        row("Matching", "Same DR3 object · selected redshift, dispersion and i+ flux for both visits · "
            "one intercept per galaxy and wavelength"),
        row("Spectrum", f"{min(p['low'] for p in objects):.1f}–{max(p['high'] for p in objects):.1f} Å rest · "
            f"{sum(p['pixels'] for p in objects):,} pixels · {keep.sum()} cells in ≥20% of visits"),
        row("Reference", "3.044 Gyr with solar C and N · log₁₀ S/N centred within each galaxy"),
        row("Trial slopes", "−7 to +7 Gyr per dex in steps of 0.25"),
        row("Recovery · Gyr per dex", " · ".join(f"{a} → {b:+.2f}" for a, b in zip((0, -3, 3), check))),
        row("Unusual behaviour", f"Largest |Δz| = {dz.max():.5f} in {objects[dz.argmax()]['id']}"),
    ]
    return {"title": f"{n} galaxies · repeat observations", "objects": objects, "rows": rows}


def legac_gradients(ids, output, draws=1000):
    sample, coeff, count = legac_candidates(ids)
    rows = [
        row("Selection", "LEGA-C DR3 primary · FLAG_SPEC = FLAG_MORPH = 0 · 0.6 ≤ z < 1 · finite σ★ · positive S/N"),
        row("Quiescence", "COSMOS2015 NUV − r > 3.1 and > 3(r − J) + 1 · [O II] EW < 5 Å or missing · "
            "no ≥3σ [O II] or [O III] detection"),
        row("Exposures", f"Keep the {len(ids)} original spectra · add the highest S/N per other object · "
            "combined broadening ≥100 km/s"),
        row("Masks", "DR3 quality · Ca II H and K, 3973.3 Å, Ca I 4227 · telluric 7590–7660 Å observed air"),
        row("Estimator", "One intercept per group and cell · uniform 1 Gyr burst · mean age against −ln(1+z)"),
        row("Spectral model", "Free gas amplitudes and order 10 continuum · abundance, dispersion and velocity trends"),
        row("Reference", "Cheng et al. 2025 · 307 disjoint galaxies · 3.044 Gyr · [Fe/H] −0.100 · "
            "84 [Mg/Fe] measurements give [α/Fe] proxy +0.270 · solar C and N ratios"),
        row("Time support", "15 Gyr · distance fixed at 1000 Mpc · expansion histories used for comparison and recovery"),
        row("Imaging", "Spectra only · COSMOS2015 3″ fluxes in µJy used to test brightness selection"),
        row("log₁₀ S/N calibration", f"{count} other primary spectra · {coeff[1]:.4f} + {coeff[0]:.4f} log₁₀ i+ flux"),
    ]
    output.mkdir(parents=True, exist_ok=True)
    tables = []
    for original in (False, True):
        selected = sample[sample.initial] if original else sample
        filename = "legac-gradient-original.h5" if original else "legac-gradient.h5"
        with h5py.File(output / filename, "a") as handle:
            write_legac_projections(handle, selected, original)
            tables.extend(legac_projection_table(handle, selected, mode, draws) for mode in (0, 1))
    visits = legac_visits(sample)
    with h5py.File(output / "legac-visits.h5", "a") as handle:
        write_legac_projections(handle, visits, False, references=LEGA_TRIALS[:1], visits=True)
        tables.append(legac_visit_table(handle, visits, draws))
    with h5py.File(output / "legac-calibration.h5", "a") as handle:
        write_legac_projections(handle, sample, False, references=LEGA_CALIBRATIONS)
        for mode in (0, 1):
            tables[mode]["rows"].extend(legac_calibration_rows(handle, mode, draws))
    return {"title": "LEGA-C matched spectra", "rows": rows, "tables": tables}


def aaomega_inputs():
    """Native GAMA spectra. Rank by dispersion and fibre radius in units of R50."""
    from scripts.download_gama_dr4 import RAW

    catalogue = sorted(table(RAW / "control.csv"), key=lambda r: r["SPECID"])
    paths = [RAW / "spectra" / (r["SPECID"] + ".fit") for r in catalogue]
    z = np.array([float(r["Z"]) for r in catalogue])
    dispersion = np.array([float(r["SIG_STARCORR"]) for r in catalogue])
    aperture = 1. / np.array([float(r["R50"]) for r in catalogue])
    selection = np.full(len(z), "AAOmega")
    groups = stratified_groups(z, dispersion, aperture, selection)
    return catalogue, paths, z, dispersion, aperture, selection, groups


def aaomega_spectrum(item):
    """Use the observed redshift on the spectrum, and heliocentric z for the time coordinate."""
    from scripts.gama_spectra import C_KMS, aaomega
    from specutils.utils.wcs_utils import air_to_vac

    wave, flux, error, valid, lsf, hel_vc = aaomega(item)
    z = (1. + float(item["Z"])) / (1. + hel_vc / C_KMS) - 1.
    rest = wave / (1. + z)
    observed = (("Telluric", 7590., 7660.), ("Sky", 5571., 5583.))
    for _, low, high, obs in mask_windows((4227.92,), ("NaD",), observed):
        v = wave if obs else rest
        valid &= (v < low) | (v > high)
    # The native table is per Angstrom. Overall flux normalization cancels.
    scale = (1.e-17 * u.erg / (u.cm**2 * u.s * u.AA)).to_value(u.uJy, equivalencies=u.spectral_density(wave * u.AA))
    # Hopkins et al. 2013, section 3.1. Allow a level and slope change at the splice.
    join = air_to_vac(5700. * u.AA).to_value(u.AA) / (1. + z)
    return ControlSpectrum(z, float(item["SIG_STARCORR"]), dict(
        wavelength=wave, flux=flux * scale, uncertainty=np.where(valid, error * scale, 1.), mask=valid,
        instrument=("sigma_aa", lsf, wave), arm_join=join,
    ))


def project_control_batch(batch):
    """Each process reuses one stellar grid. Only the parent writes the result."""
    import gc
    import jax
    from scripts.per_galaxy_diagnostics import sdss_gradient_cells

    manifest, response, edges, references, residual, slopes, inputs = batch
    jax.config.update("jax_enable_x64", True)
    ssp, cn = stellar_grid_for_gradient(manifest, response)
    output = []
    for index, galaxy, mask, dx in inputs:
        cells = sdss_gradient_cells(
            galaxy, mask, edges, ssp, cn, references, CONTROL_FRACTIONS, residual, shifts=slopes * dx,
        )
        output.append((index, cells, sdss_width_limit(galaxy, ssp)[mask]))
    jax.clear_caches()
    gc.collect()
    return output


def write_control_projections(handle, catalogue, paths, calibration, train, edges, groups, x, *, workers=2,
                              slopes=JOINT_SLOPES, visits=False, aaomega=False):
    """Store the projected observations and model changes in the exact catalogue order."""
    import hashlib
    import multiprocessing as mp
    import subprocess
    from concurrent.futures import ProcessPoolExecutor

    reference, residual, _ = calibration
    references = np.tile(reference, (len(CONTROL_FRACTIONS), 1))
    references[-1] = CONTROL_ALTERNATIVE
    n = len(catalogue)
    primary = train[0]
    source = json.loads(primary.manifest.read_text())["source"]
    response = primary.settings["abundance_response"]
    if aaomega:
        import jax
        jax.config.update("jax_enable_x64", True)
        galaxies = [aaomega_spectrum(r) for r in catalogue]
        sample = dict(
            targets=np.asarray([r["SPECID"] for r in catalogue], dtype="S"),
            redshift=np.array([float(r["Z"]) for r in catalogue]),
            observed_z=np.array([g.z for g in galaxies]),
            dispersion=np.array([g.sigma_star_kms for g in galaxies]),
            ebv=np.array([float(r["EBV"]) for r in catalogue]),
            radius_ratio=np.array([1. / float(r["R50"]) for r in catalogue]),
            arm_join=np.array([g.spec["arm_join"] for g in galaxies]),
        )
    else:
        sample = dict(
            targets=np.asarray([control_target(r) for r in catalogue], dtype="S"),
            redshift=np.array([float(r["z"]) for r in catalogue]),
            dispersion=np.array([float(r["velDisp"]) for r in catalogue]),
            extinction_r=np.array([float(r["extinction_r"]) for r in catalogue]),
            fibre_ratio=np.array([float(r["fiberFlux_r"]) / float(r["modelFlux_r"]) for r in catalogue]),
        )
    signature = dict(
        **sample,
        sha256=np.asarray([hashlib.sha256(path.read_bytes()).hexdigest() for path in paths], dtype="S"),
        calibrators=np.asarray([r.point["id"] for r in train], dtype="S"),
        grid=np.bytes_(source["grid_sha256"]), response=np.bytes_(response),
        references=references, fractions=CONTROL_FRACTIONS, slopes=slopes,
        residual_edges=residual[0], residual=residual[1], edges=edges, groups=groups,
    )
    if visits:
        signature["sn_offset"] = x
    if "complete" not in handle:
        for k, v in signature.items():
            handle.create_dataset(k, data=v)
        handle.attrs["revision"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        handle.attrs["columns"] = "signal, residual, age, Fe, alpha, C, N, dispersion, velocity, f, template, trials"
        width = (len(edges) - 1, 11 + len(slopes))
        handle.create_dataset("cells", (len(references), n, *width), "f4", chunks=(1, 1, *width),
                              shuffle=True, compression="lzf")
        handle.create_dataset("matched_rest", (n,), h5py.vlen_dtype(np.dtype("f8")))
        handle.create_dataset("limited", (n,), h5py.vlen_dtype(np.dtype("u1")))
        handle.create_dataset("complete", (n,), "?")
    else:
        for k, v in signature.items():
            if not np.array_equal(handle[k][()], v):
                raise ValueError(f"Different {k} in {handle.filename}. Use a separate --output directory.")
    pending = np.flatnonzero(~handle["complete"][:])
    if not len(pending):
        return
    if not aaomega:
        galaxies = [control_spectrum(r, path) for r, path in zip(catalogue, paths, strict=True)]
    spectra = [(g.spec["wavelength"] / (1. + g.z), g.spec["mask"]) for g in galaxies]
    masks, _ = shared_spectral_masks(spectra, groups, (edges[0], edges[-1]), CELL_WIDTH)
    dx = x - x.mean()

    def batches():
        for start in range(0, len(pending), 4):
            inputs = [(int(i), galaxies[i], masks[i], dx[i]) for i in pending[start:start + 4]]
            yield primary.manifest, response, edges, references, residual, slopes, inputs

    done = n - len(pending)
    with ProcessPoolExecutor(max_workers=workers, mp_context=mp.get_context("spawn")) as pool:
        for block in pool.map(project_control_batch, batches()):
            for i, cells, limited in block:
                handle["cells"][:, i] = cells
                handle["matched_rest"][i] = spectra[i][0][masks[i]]
                handle["limited"][i] = limited.astype("u1")
            handle.flush()
            handle["complete"][[i for i, *_ in block]] = True
            handle.flush()
            done += len(block)
            if done % 20 < len(block) or done == n:
                survey = "AAOmega" if aaomega else "SDSS"
                print(f"Projected {done}/{n} {survey} {'visits' if visits else 'control spectra'}", flush=True)


def control_catalogue_rows(catalogue, z, groups, draws=1000):
    """Keep whole groups with positive ages and metallicities from both FIREFLY libraries."""
    from scripts.download_sdss_dr17 import RAW

    path = RAW / "control_firefly.csv"
    matches = {r["target"]: r for r in table(path)}
    fields = [lib + key for lib in ("MILES", "ELODIE") for key in ("_age_gyr", "_log_z_solar")]
    data = np.array([
        [float(matches.get(control_target(item), {}).get(k) or np.nan) for k in fields]
        for item in catalogue
    ])
    valid = np.isfinite(data).all(axis=1)
    select = ~np.isin(groups, groups[~valid])
    t = Planck18.age(z[select]).value
    ages = data[select, ::2]
    c = within_group_gradient(t, ages, groups[select], draws=draws, seed=SEED)
    b = within_group_gradient(-np.log1p(z[select]), ages, groups[select], draws=draws, seed=SEED)
    rows = [row(
        "FIREFLY DR16 · Chabrier IMF",
        f"{valid.sum():,} valid matches · {select.sum():,} in {len(np.unique(groups[select])):,} complete groups",
    )]
    for i, name in enumerate(("MILES", "ELODIE")):
        rows.append(row(
            f"FIREFLY · {name}",
            f"Median {np.median(ages[:, i]):.2f} Gyr · [Z/H] {np.median(data[select, 2*i+1]):+.3f} dex · "
            f"B = {b[0, i]:.2f} ± {b[1:, i].std():.2f} Gyr · C = {c[0, i]:.3f} ± {c[1:, i].std():.3f}",
        ))
    return rows


def control_objects(handle, catalogue, keep):
    """Pixel intervals and native resolution after both wavelength cuts."""
    aaomega = "radius_ratio" in handle
    key = "radius_ratio" if aaomega else "fibre_ratio"
    z, sigma, fibre, groups = (handle[k][:] for k in ("redshift", "dispersion", key, "groups"))
    observed = handle["observed_z"][:] if aaomega else z
    edges = handle["edges"][:]
    objects = []
    telluric = mask_windows((), (), (("Telluric", 7590., 7660.),))[0][1:3]
    for i, (item, rest, limited) in enumerate(zip(catalogue, handle["matched_rest"], handle["limited"], strict=True)):
        index = np.searchsorted(edges, rest, side="right") - 1
        retain = keep[index]
        centres = rest[retain]
        pieces = np.split(centres, np.flatnonzero(np.diff(index[retain]) > 1) + 1)
        objects.append(dict(
            id=item["SPECID"] if aaomega else control_target(item), group=int(groups[i]) + 1,
            z=z[i], sigma=sigma[i], fibre=fibre[i], sn=float(item["SNR_REST" if aaomega else "snMedian_r"]),
            pixels=len(centres), cells=len(np.unique(index[retain])),
            low=centres.min(), high=centres.max(), limited=int(limited[retain].sum()),
            coverage=", ".join(span(piece) for piece in pieces),
            telluric=bool(centres[0] < telluric[1] / (1 + observed[i]) and centres[-1] > telluric[0] / (1 + observed[i])),
        ))
        if aaomega:
            objects[-1].update(observed_z=observed[i], cataid=item["CATAID"], velocity=float(item["V_STAR"]))
    return objects


def control_report(handle, catalogue, calibration, draws=1000, *, randomized=False):
    """Read the precomputed model changes a fraction at a time."""
    from scripts.download_sdss_dr17 import RAW

    z, sigma, fibre, selection, groups = control_groups(catalogue)
    reference, _, contributors = calibration
    imaging = {v["specObjID"]: v for v in table(RAW / "control_flags.csv")}
    flags = np.array([r["specObjID"] in imaging for r in catalogue])
    slope, intercept = sdss_brightness_calibration()
    sn, flux = (np.log10([float(r[k]) for r in catalogue]) for k in ("snMedian_r", "fiberFlux_r"))
    rows, keep = joint_gradient_rows(
        z, sigma, fibre, groups, selection, handle["cells"], reference, draws, alternative=CONTROL_ALTERNATIVE,
        sensitivity=(("Add log r S/N", sn), ("Add log fibre r flux", flux),
                     ("Add log S/N residual at fixed fibre flux", sn - slope * flux - intercept)),
        flagged=flags, edges=handle["edges"][:],
    )
    objects = control_objects(handle, catalogue, keep)
    for item, obj in zip(catalogue, objects, strict=True):
        if match := imaging.get(item["specObjID"]):
            obj.update(children=int(match["siblings"]), position=match["bestObjID"], flux_match=match["fluxObjID"])
    meta = [
        row("Selection", f"{len(z):,} DR17 galaxies · z {span(z, 5)} · median r S/N {np.median([p['sn'] for p in objects]):.1f} per pixel"),
        row("Cuts", "Same quality, quiescence and WISE cuts as the 501 · σ★ 250–420 km/s · 0.05 ≤ z < 0.30"),
        row("Selection order", "Exclude prior SDSS and GAMA imaging IDs · up to 250 remaining per Δz = 0.01 by " +
            ("seeded hash of imaging ID" if randomized else "r S/N")),
        row("log₁₀ S/N calibration", f"Original 501 galaxies · {intercept:.4f} + {slope:.4f} log₁₀ fibre r flux in nanomaggies"),
        row("Matching", "Opposite redshift ranks within σ★ quartiles and then r fibre / model quartiles"),
        row("Spectrum", f"{min(p['low'] for p in objects):.1f}–{max(p['high'] for p in objects):.1f} Å rest · "
            f"{sum(p['pixels'] for p in objects):,} pixels · {span([p['cells'] for p in objects], 0)} matched cells per galaxy"),
        row("Masks", "Ca I 4227, Na D · 7590–7660 Å observed air in " +
            f"{sum(p['telluric'] for p in objects):,} spectra · reject incomplete cells within each group"),
        row("Model", "0.5 Gyr burst + 6.3 Myr–2 Gyr constant rate · order 10 continuum · free gas amplitudes"),
        row("Trial slopes", "−14 to +28 Gyr in 2 Gyr steps against −ln(1+z) · 15 Gyr support · distance 1000 Mpc with free continuum"),
        row("Calibration", f"62 SDSS repeat primaries · {reference[0]:.3f} Gyr · {np.sum(contributors >= 50)} residual cells"),
        row("Recent mass", "0.375% from fibre u · 1.75% from repeats · reference age and composition held fixed for resampling"),
        row("Reference [Fe/H], [α/Fe], [C/Fe], [N/Fe]", ", ".join(f"{v:+.3f}" for v in reference[1:]) + " dex"),
        row("Alternative reference", f"{CONTROL_ALTERNATIVE[0]:.3f} Gyr · " +
            ", ".join(f"{v:+.3f}" for v in CONTROL_ALTERNATIVE[1:]) + " dex"),
        row("Aperture", "SDSS fibre spectra · r fibre / model ratio for matching · photometry outside the test likelihood"),
        row("Unusual behaviour", f"{sum(fibre > 1)} fibre ratios above 1 · "
            f"{sum(p.get('position') != p.get('flux_match') for p in objects)} different imaging matches · "
            f"{sum(p['limited'] for p in objects):,} retained pixels at the library resolution limit"),
        row("Projection revision", handle.attrs["revision"][:12]),
    ]
    if randomized:
        return {"title": "Random SDSS selection", "rows": rows + meta, "objects": objects}
    return {"title": "Independent SDSS spectra",
            "rows": rows + meta + control_catalogue_rows(catalogue, z, groups, draws), "objects": objects}


# The independent SDSS repeat test uses a separate intercept per galaxy.
VISIT_SLOPES = np.arange(-10, 11) * .02  # Gyr per unit r signal-to-noise


def connected_plates(groups, plates):
    """Resample together all groups that have even one observing plate in common."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components

    group = np.unique(groups, return_inverse=True)[1]
    plate = np.unique(plates, return_inverse=True)[1]
    membership = csr_matrix((np.ones(len(plate)), (group, plate)))
    _, blocks = connected_components(membership @ membership.T, directed=False)
    return blocks[group]


def control_visits(primaries, repeats):
    """Apply primary z, dispersion and foreground attenuation to all spectra of each galaxy."""
    from scripts.download_sdss_dr17 import RAW

    visit = defaultdict(list)
    for other in repeats:
        visit[other["bestObjID"]].append(other)
    catalogue, paths = [], []
    for first in sorted(primaries, key=control_target):
        if others := visit[first["bestObjID"]]:
            for obs in [first, *sorted(others, key=control_target)]:
                keys = ("plate", "mjd", "fiberID", "snMedian_r")
                item = {**first, **{k: obs[k] for k in keys}, "visit_z": float(obs["z"])}
                catalogue.append(item)
                directory = RAW / "control" if obs is first else RAW / "control" / "repeats"
                paths.append(directory / f"spec-{control_target(obs)}.fits")
    _, group, n = np.unique([r["bestObjID"] for r in catalogue], return_inverse=True, return_counts=True)
    sn = np.array([float(r["snMedian_r"]) for r in catalogue])
    return catalogue, paths, group, sn - (np.bincount(group, weights=sn) / n)[group]


def project_visits(handle, catalogue, paths, calibration, train, groups, offset, *, workers=1):
    edges = np.arange(4030., 6739., CELL_WIDTH)
    write_control_projections(handle, catalogue, paths, calibration, train, edges, groups, offset,
                              workers=workers, slopes=VISIT_SLOPES, visits=True)


def visit_catalogue_rows(catalogue, repeats, draws=DRAWS):
    """Within-galaxy FIREFLY changes per unit signal-to-noise, averaging pairs per galaxy."""
    from scripts.download_sdss_dr17 import RAW, firefly

    matches = {r["target"]: r for r in table(RAW / "control_firefly.csv")}
    second = firefly([dict(r, PLATE=r["plate"], MJD=r["mjd"], FIBERID=r["fiberID"]) for r in repeats])
    ages = ("MILES_age_gyr", "ELODIE_age_gyr")
    primaries = {}
    hosts, plate1, plate2, ds, dt = [], [], [], [], []
    for obs in catalogue:
        ident = obs["bestObjID"]
        if ident not in primaries:
            primaries[ident] = obs
            continue
        first = primaries[ident]
        a = matches.get(control_target(first), {})
        b = second.get(tuple(int(obs[k]) for k in ("plate", "mjd", "fiberID")), {})
        if all(a.get(key) and b.get(key) for key in ages):
            hosts.append(control_target(first))
            plate1.append(first["plate"])
            plate2.append(obs["plate"])
            ds.append(float(first["snMedian_r"]) - float(obs["snMedian_r"]))
            dt.append([float(a[k]) - b[k] for k in ages])
    hosts, group, counts = np.unique(hosts, return_inverse=True, return_counts=True)
    clusters = connected_plates(np.tile(group, 2), plate1 + plate2)[:len(group)]
    n = len(np.unique(clusters))
    # Sum the numerator and denominator separately before resampling plates.
    u = np.array(ds)
    terms = np.column_stack([u[:, None] * dt, u ** 2]) / counts[group, None]
    sums = np.zeros((n, 3))
    np.add.at(sums, clusters, terms)
    indices = np.random.default_rng(SEED).integers(n, size=(draws, n))
    boot = np.vstack([sums.sum(axis=0), sums[indices].sum(axis=1)])
    beta = boot[:, :2] / boot[:, 2:]
    return [
        row("FIREFLY · same galaxy", f"{len(group)} paired changes · {len(hosts)} galaxies · "
            f"{draws:,} draws of {n} linked plate groups · average the products within each galaxy"),
        *[row(f"FIREFLY · {lib}", f"{beta[0, i]:+.3f} ± {beta[1:, i].std():.3f} Gyr per unit r S/N")
          for i, lib in enumerate(("MILES", "ELODIE"))],
    ]


def visit_result(handle, catalogue, repeats, draws=1000):
    """Test the response to signal-to-noise on repeated spectra at one redshift per galaxy."""
    group, ds, sigma = (handle[k][:] for k in ("groups", "sn_offset", "dispersion"))
    plates = np.array([int(r["plate"]) for r in catalogue])
    cluster = connected_plates(group, plates)
    keep = np.mean(handle["cells"][0, :, :, 0] != 0, axis=0) >= .2
    objects = control_objects(handle, catalogue, keep)
    for obj, obs in zip(objects, catalogue, strict=True):
        obj["dz"] = obs["visit_z"] - obj["z"]
    mismatch = np.array([abs(p["dz"]) > .0005 for p in objects])
    clean = ~np.isin(group, group[mismatch])
    rows = [
        row("Matched spectra", f"{len(catalogue)} visits · {len(np.unique(group))} galaxies · "
            f"{len(np.unique(plates))} plates · {sum(p['pixels'] for p in objects):,} pixels"),
        row("Comparison", "One intercept per galaxy and 4 Å cell · primary z, dispersion and foreground correction at all visits"),
        row("Trial slopes", "−0.20 to +0.20 Gyr per unit r S/N in steps of 0.02 · centre S/N within each galaxy"),
        row("Sampling", f"{draws:,} draws of {len(np.unique(cluster))} linked plate groups · seed {SEED}"),
        row("Visit flags · |Δz| > 0.0005", " · ".join(f"{p['id']} Δz {p['dz']:+.6f}" for p, bad in zip(objects, mismatch) if bad)),
    ]

    def result(name, data, reference, fraction, use):
        x = ds[use]
        limits = joint_gradient_bounds(x, sigma[use], reference, fraction)
        fit = nonlinear_spectral_gradient(
            x, data[use], VISIT_SLOPES, groups=group[use], clusters=cluster[use],
            draws=draws, seed=SEED, nuisance_bounds=limits,
        )
        age = mixture_age_gradient(fit, reference[0], fraction)
        rows.append(row(name, f"{age[0]:+.4f} ± {age[1:].std():.4f} Gyr per unit r S/N"))

    for i in [list(FIBRE_FRACTIONS).index(FIBRE_PREFERRED), -2, -1]:
        ref, fraction = handle["references"][i], CONTROL_FRACTIONS[i]
        data = handle["cells"][i][:, keep]
        result(f"Ceridwen · {ref[0]:.3f} Gyr · {fraction:.3%}", data, ref, fraction, np.ones(len(ds), bool))
        if i >= 0:
            result(f"Exclude flagged galaxies · {len(np.unique(group[clean]))} left", data, ref, fraction, clean)
    return {"rows": rows + visit_catalogue_rows(catalogue, repeats), "objects": objects}


def sdss_brightness_calibration():
    """Predict log r S/N using the original galaxies, outside both DR17 selections."""
    from scripts.download_sdss_dr17 import RAW

    old = sorted(table(RAW / "targets_sigma250.csv") + table(RAW / "targets_sigma250_new.csv"), key=control_target)
    imaging = {r["target"]: r for r in table(ROOT / "results/chronometer-results/SDSS-apertures.csv")}
    flux = [float(imaging[control_target(r)]["fiberFlux_r"]) for r in old]
    sn = [float(r["snMedian_r"]) for r in old]
    return np.polyfit(np.log10(flux), np.log10(sn), 1)


def selection_difference(catalogues, handles, reference, draws=1000):
    """Link both complete wavelength groups whenever a galaxy occurs in both SDSS selections."""
    sample = [control_groups(cat) for cat in catalogues]
    counts = [len(cat) for cat in catalogues]
    links = [[p["bestObjID"] for p in cat] for cat in catalogues]
    group = np.concatenate([sample[0][-1], sample[1][-1] + 1 + max(sample[0][-1])])
    linked = connected_plates(group, links[0] + links[1])
    n = len(np.unique(linked))
    clusters = np.split(linked, counts[:1])
    support = [(handle["cells"][0, :, :, 0] != 0).mean(axis=0) >= .2 for handle in handles]
    shared = support[0] & support[1]
    index = list(FIBRE_FRACTIONS).index(FIBRE_PREFERRED)
    slopes, ratios = [], []
    for (z, sigma, aperture, _, groups), handle, cluster in zip(sample, handles, clusters, strict=True):
        x = -np.log1p(z)
        prediction = within_group_gradient(x, Planck18.age(z).value[:, None], groups)[0, 0]
        beta, _ = joint_gradient_estimates(
            x, sigma, aperture, groups, handle["cells"][index][:, shared], reference, FIBRE_PREFERRED, draws,
            clusters=cluster, cluster_count=n,
        )
        slopes.append(beta)
        ratios.append(beta / prediction)
    db, dr = slopes[1] - slopes[0], ratios[1] - ratios[0]
    return [
        row("Overlap", f"{len(set(links[0]) & set(links[1])):,} shared imaging IDs · {n:,} connected sets of groups"),
        row("Selection contrast", f"{draws:,} joint draws · {shared.sum()} cells above the coverage threshold in both "
            f"selections · recent fraction {FIBRE_PREFERRED:.3%} at the pivot"),
        row("Random minus high S/N", f"ΔB = {db[0]:+.2f} ± {db[1:].std():.2f} Gyr · "
            f"Δ(B / prediction) = {dr[0]:+.3f} ± {dr[1:].std():.3f}"),
    ]


def independent_sdss_gradient(sdss, output, visits=False, randomized=False):
    from scripts.download_sdss_dr17 import RAW

    train, _ = repeat_primaries(sdss)
    calibration = gradient_reference(train)
    catalogue = sorted(table(RAW / "control.csv"), key=control_target)
    paths = [RAW / "control" / f"spec-{control_target(item)}.fits" for item in catalogue]
    z, _, _, _, groups = control_groups(catalogue)
    edges = np.arange(4030., 6739., CELL_WIDTH)
    output.mkdir(parents=True, exist_ok=True)
    with h5py.File(output / "sdss-control.h5", "a") as handle:
        write_control_projections(handle, catalogue, paths, calibration, train, edges, groups, -np.log1p(z))
        result = control_report(handle, catalogue, calibration)
        if randomized:
            other = sorted(table(RAW / "control_random.csv"), key=control_target)
            files = [RAW / "control" / f"spec-{control_target(r)}.fits" for r in other]
            z2, _, _, _, groups2 = control_groups(other)
            with h5py.File(output / "sdss-random.h5", "a") as second:
                write_control_projections(second, other, files, calibration, train, edges, groups2, -np.log1p(z2))
                random = control_report(second, other, calibration, randomized=True)
                random["rows"][:0] = selection_difference([catalogue, other], [handle, second], calibration[0])
                result["random"] = random
    if visits:
        repeats = table(RAW / "control_repeats.csv")
        visits, paths, group, offset = control_visits(catalogue, repeats)
        with h5py.File(output / "sdss-visits.h5", "a") as handle:
            project_visits(handle, visits, paths, calibration, train, group, offset)
            result["visits"] = visit_result(handle, visits, repeats)
    return result


def aaomega_gradient(sdss, output, draws=1000):
    """Test the same differential model on a distinct instrument and galaxy sample."""
    train, _ = repeat_primaries(sdss)
    calibration = gradient_reference(train)
    reference, _, _ = calibration
    catalogue, paths, z, sigma, aperture, selection, groups = aaomega_inputs()
    edges = np.arange(4030., 6739., CELL_WIDTH)
    output.mkdir(parents=True, exist_ok=True)
    with h5py.File(output / "gama-aaomega.h5", "a") as handle:
        write_control_projections(
            handle, catalogue, paths, calibration, train, edges, groups, -np.log1p(z), workers=1, aaomega=True,
        )
        rows, keep = joint_gradient_rows(
            z, sigma, aperture, groups, selection, handle["cells"], reference, draws,
            alternative=CONTROL_ALTERNATIVE, aperture_name="fibre radius / R₅₀", edges=edges,
        )
        objects = control_objects(handle, catalogue, keep)
        revision = handle.attrs["revision"][:12]
    meta = [
        row("Data", f"{len(z):,} GAMA DR4 AAOmega spectra · z {span(z, 5)} · median σ★ {np.median(sigma):.1f} km/s"),
        row("Selection", "SpecAllv27 · best GAMA spectrum · nQ ≥ 3 · 0.05 ≤ z < 0.30 · σ★ 250–420 km/s · "
            "velocity dispersion quality cuts · clean gkv galaxies · W1 and W2 S/N > 5"),
        row("Quiescence", "GaussFitSimplev05 · continuum S/N > 10 · [O II] EW < 5 Å · "
            "|EW| < 3 errors in [O II], [O III] and Hα"),
        row("Grouping", "Opposite redshift ranks in σ★ quartiles, then quartiles of fibre radius / gkv R₅₀"),
        row("Spectrum", f"{min(p['low'] for p in objects):.1f}–{max(p['high'] for p in objects):.1f} Å rest · "
            f"{sum(p['pixels'] for p in objects):,} pixels · {span([p['cells'] for p in objects], 0)} cells per galaxy"),
        row("Masks", "Ca I 4227, Na D · sky 5571–5583 Å and telluric 7590–7660 Å in observed air · shared 4 Å cells"),
        row("Instrument", "2″ fibre · FWHM 4.8 Å at 4800 Å and 4.5 Å at 7250 Å · heliocentric correction removed for pixels"),
        row("Continuum", "Order 10 · free level and tilt across 5700 Å in observed air · free gas amplitudes"),
        row("Clock", "−ln(1+z) at heliocentric z · −14 to +28 Gyr by 2 · fixed 15 Gyr grid · distance 1000 Mpc"),
        row("Model", "0.5 Gyr burst + constant rate from 6.3 Myr to 2 Gyr · free abundance and velocity trends"),
        row("Calibration", f"{len(train)} SDSS primaries · fibre u fraction 0.375% · repeat fraction 1.75% · spectra only in test"),
        row("Reference age, [Fe/H], [α/Fe], [C/Fe], [N/Fe]", f"{reference[0]:.3f} Gyr · " +
            ", ".join(f"{v:+.3f}" for v in reference[1:]) + " dex"),
        row("Unusual behaviour", f"{sum(p['sn'] < 3 for p in objects)} with rest S/N < 3 per Å · "
            f"{sum(abs(p['velocity']) > 300 for p in objects)} with |V★| > 300 km/s"),
        row("Projection revision", revision),
    ]
    return {"title": "GAMA AAOmega spectra", "rows": rows + meta, "objects": objects}


def build(inputs, output, arms=(), paper=False, sample=None, sdss_gradient=False, joint_gradient=False,
          sdss_control=False, sdss_visits=False, aaomega=False, legac_gradient=False, sdss_random=False):
    series = []
    spectra = {}
    gradient_inputs = {}
    gama_catalogue = None
    joint = {}
    for arm, name, cells in grouped_runs(inputs, arms, paper):
        print(f"Reading {arm} · {len(cells)} fits", flush=True)
        records = [read_fit(*cell, output) for cell in cells]
        records.sort(key=lambda r: (r.point["z"], r.point["id"]))
        points = [r.point for r in records]
        source = records[0].meta["selection_source"]
        survey = SURVEYS.get(source, source)
        stats = clock(*([p[key] for p in points] for key in ("z", "age", "universe")))
        settings, references = describe(records, stats, sample)
        if paper and (name, arm) in RECOVERY:
            recovery = paper_recovery(records, RECOVERY[name, arm], output)
            if recovery:
                settings.append({"title": "Clock recovery", "rows": recovery})
        if "truth" in records[0].meta:
            arm += f" · {records[0].meta['input']}"
        if sdss_gradient and name in {"sdss-500-2026-11-26", "gama-hunt-clock"} and arm in {"age15_nad", "hunt15"}:
            gradient_inputs[arm] = records
        if paper and (name, arm) == ("gama-hunt-clock", "hunt15"):
            gama_catalogue = records
            gama_settings = settings
        if legac_gradient and (name, arm) == ("legac-wide-clock", "Wide test · fixed 15 Gyr"):
            settings.append(legac_gradients({p["id"] for p in points}, output))
        if paper and (name, arm, len(records)) in {
            ("sdss-500-2026-11-26", "age15_nad", 501), ("gama-hunt-clock", "sdssphot", 170),
        }:
            joint[arm] = records, settings
        key = f"arm-{len(series) + 1}"
        spectra[key] = {r.point["galaxy"]: r.meta for r in records}
        series.append(
            dict(
                name=survey if paper and name in {"dr3_cn_free_w", *(root for root, _, _ in PAPER)} else name,
                survey=survey,
                arm=arm,
                id=key,
                points=points,
                settings=settings,
                references=references,
                **stats,
                origin=name,
            )
        )
    if not series:
        raise ValueError("No completed Ceridwen fits in the selected run(s) and arm(s)")
    if len(joint) == 2 and all("fibre_ratio" in r.point for records, _ in joint.values() for r in records):
        imaging = {r["target"]: r for r in table(ROOT / "results/chronometer-results/SDSS-apertures.csv")}
        rows = joint_aperture_rows(joint["age15_nad"][0], joint["sdssphot"][0], imaging,
                                   gama_catalogue=gama_catalogue)
        for _, settings in joint.values():
            settings.append({"title": "SDSS and GAMA with the same photometry", "rows": rows})
    if sdss_control:
        records, settings = joint["age15_nad"]
        settings.append(independent_sdss_gradient(records, output, sdss_visits, sdss_random))
    if aaomega:
        gama_settings.append(aaomega_gradient(joint["age15_nad"][0], output))
    if joint_gradient:
        if len(joint) != 2 or not all("fibre_ratio" in r.point for records, _ in joint.values() for r in records):
            raise ValueError("Supply --paper results/gama-hunt-clock --arm sdssphot with SDSS-apertures.csv")
        matched = joint_spectral_gradient(joint["age15_nad"][0], joint["sdssphot"][0])
        for _, settings in joint.values():
            settings.append(matched)
    if sdss_gradient:
        sdss_run = next(s for s in series if s["origin"] == "sdss-500-2026-11-26")
        sdss_run["settings"].append(sdss_spectral_gradient(gradient_inputs["age15_nad"], gradient_inputs["hunt15"]))
    labels = Counter((s["name"], s["arm"]) for s in series)
    output.mkdir(parents=True, exist_ok=True)
    for i, run in enumerate(series, 1):
        if labels[(run["name"], run["arm"])] > 1:
            run["arm"] += f" · {run['origin']} ({i})"
            run["name"] = run["survey"]
        run["svg"] = render_svg(run)
        filename = "age-vs-redshift" + ("" if len(series) == 1 else f"-{i:02}") + ".svg"
        (output / filename).write_text(run["svg"], encoding="utf-8")
    comparisons = [compare(a, b, spectra) for a, b in combinations(series, 2)]
    data = {"title": "Ceridwen stellar ages", "series": series, "comparisons": comparisons}
    template = (ROOT / "scripts/clock_viewer.html").read_text(encoding="utf-8")
    payload = json.dumps(
        data, default=np.generic.item, allow_nan=False, separators=(",", ":"), ensure_ascii=False
    ).replace("<", r"\u003c")
    viewer = output / "clock.html"
    viewer.write_text(template.replace("__CLOCK_JSON__", payload), encoding="utf-8")
    print(viewer)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", type=Path, nargs="*")
    parser.add_argument("--arm", action="append", default=[], help="Arm to include. Repeat for multiple arms.")
    parser.add_argument("--output", type=Path, help="Destination directory")
    parser.add_argument("--paper", action="store_true", help="Show the paper samples before any additional runs")
    parser.add_argument("--sdss-gradient", action="store_true",
                        help="Recompute the differential SDSS clock using GAMA (requires --paper and the stellar grid)")
    parser.add_argument("--joint-gradient", action="store_true",
                        help="Recompute matched spectra with --paper results/gama-hunt-clock --arm sdssphot")
    parser.add_argument("--sdss-control", action="store_true",
                        help="Measure the spectrum gradient of the independent DR17 sample with --paper")
    parser.add_argument("--sdss-visits", action="store_true",
                        help="Test signal-to-noise changes within galaxies from --sdss-control")
    parser.add_argument("--aaomega", action="store_true",
                        help="Measure the clock in native GAMA DR4 AAOmega spectra with --paper")
    parser.add_argument("--legac-gradient", action="store_true",
                        help="Compare matched LEGA-C spectra on the original and extended samples with --paper")
    parser.add_argument("--sdss-random", action="store_true",
                        help="Compare random and high signal-to-noise selections with --sdss-control")
    parser.add_argument("--sample", type=Path, help="JSON selection and aperture details for supplied runs")
    args = parser.parse_intermixed_args()
    if args.sdss_gradient and not args.paper:
        parser.error("--sdss-gradient requires --paper")
    if args.sdss_control and not args.paper:
        parser.error("--sdss-control requires --paper")
    if args.sdss_visits and not args.sdss_control:
        parser.error("--sdss-visits requires --sdss-control")
    if args.aaomega and not args.paper:
        parser.error("--aaomega requires --paper")
    if args.legac_gradient and not args.paper:
        parser.error("--legac-gradient requires --paper")
    if args.sdss_random and not args.sdss_control:
        parser.error("--sdss-random requires --sdss-control")
    if args.joint_gradient and not (args.paper and args.runs):
        parser.error("--joint-gradient needs --paper and the GAMA sdssphot fits")
    if args.paper and args.sample:
        parser.error("The paper samples have their own selection and aperture details")
    if args.paper and args.arm and not args.runs:
        parser.error("--arm filters additional runs. Supply a run alongside --paper")
    if not args.paper and not args.runs:
        parser.error("Supply a run or --paper")
    if args.output:
        output = args.output
    elif args.paper or len(args.runs) > 1:
        output = ROOT / "results" / ("chronometer-results" if args.paper else "clock-comparison")
    else:
        output = args.runs[0].parent if args.runs[0].is_file() else args.runs[0]
    build(args.runs, output, args.arm, args.paper, json.loads(args.sample.read_text()) if args.sample else None,
          args.sdss_gradient, args.joint_gradient, args.sdss_control, args.sdss_visits, args.aaomega,
          args.legac_gradient, args.sdss_random)


if __name__ == "__main__":
    main()
