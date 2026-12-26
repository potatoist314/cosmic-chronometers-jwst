---
title: Notebook map
date: 2026-09-09
section: Notebooks
theme: Model and code reference
tags: [notebooks]
job:
old: _old/notebooks/notebook-map.html
---

<p><a href="/wiki/f/notebooks/ceridwen_diagnostic_test_set.ipynb">Six-galaxy diagnostic set</a>: five ordinary comparison targets and one high-redshift photometric-residual case, excluding M1_210210. The notebook contains measurements and saved-result links.</p>

<details>
<summary>Scope</summary>

Two Ceridwen notebooks are the current fitting entry points. One post-processing notebook presents a completed feature-spectrum result. Older inference branches are inactive. The practice notebooks are in `archive/notebooks/practice/`. Saved outputs are evidence only when the cell source, execution order, inputs, and kernel still match.

</details>

<details>
<summary>Ceridwen notebooks</summary>

- **Spectral notebook**One Spectrum observation
- **Joint notebook**Photometry and Spectrum observations

1. **SedModel**Shared forward model
2. **BlackJAX NSS**Checkpointed fit
3. **HDF5 result**Reloadable posterior
4. **Posterior report**Tables and corner plots

</details>

<figure>
<figcaption>The notebooks differ in observations but use the same inference path.</figcaption>
</figure>

<details>
<summary>Details</summary>

`ceridwen_test_spectra.ipynb` fits one LEGA-C spectrum. It fetches the published high-resolution Kroupa grid with schema 2.1. It converts wavelength and flux, creates a `Spectrum`, and adds calibration noise. It then runs BlackJAX nested sampling. Its full profile uses 500 live points, 100 deletions, and 60 inner steps. It uses `logZ_tol=-5`.

`CERIDWEN_SPECTRUM_MODE` selects `full` or `features`. Full mode fits 3,523 pixels. Feature mode fits 1,924 pixels from the LEGA-C DR2 feature definitions and their local continuum bands. The notebook fits native flux pixels. It does not fit the catalogue index values. \(\mathrm{H}\beta\) is absent because the nebular-emission mask removes its central band.

Both modes compact the spectrum before Ceridwen builds the model. They retain two masked endpoint pixels. These endpoints preserve the same smoothing boundaries as the native 6,166-pixel spectrum.

`notebooks/ceridwen_test_spectra.ipynb` · “Build the native-resolution spectrum” · `fit_pixel_mask` and `compact_indices`

</details>

```
fit_pixel_mask = native_fit_mask.copy()
if SPECTRUM_MODE == "features":
    fit_pixel_mask &= feature_pixel_mask

projection_anchor_indices = np.array([0, len(wave_vacuum) - 1])
compact_indices = np.unique(
    np.concatenate((np.flatnonzero(fit_pixel_mask), projection_anchor_indices))
)`
```

<details>
<summary>Details</summary>

The notebook markdown requires compact arrays and two endpoint pixels for identical smoothing boundaries.

Full and feature modes use the same projection boundary while they select different likelihood pixels.

`ceridwen_integrated_photometry_spectra.ipynb` combines all 12 photometric bands with the full native LEGA-C spectrum (more than 3,000 pixels) in one `SedModel` and one `MultiObservationLikelihood`. Since 2026-09-18 the notebook has eleven code cells: settings and priors, data and target, observations, model, fit, sampling diagnostics, output fit, spectrum fit, calibration polynomial, corners and SFH. Since 2026-09-20 a figure shows the prior-to-posterior KL divergence in bits for each sampled parameter, using `kl_table` from `scripts/plot_prior_kl.py`; since 2026-09-21 it shows points with bootstrap error bars on a log axis, a grey band at the measured estimator noise floor and a dashed line at 1 bit, a stated convention for a factor-two narrowing of the prior. Every fit setting and prior is a literal in the `SETTINGS` and `PRIORS` dicts of the top cell; the launcher only passes the target, manifest index, seed and result directory through the environment. A parameter is sampled when it has a `PRIORS` entry, so removing the `zred` or `sigma_smooth` line fixes that parameter. The earlier stellar-index mode and the mock, pixel-selection, prior and photometry switches were removed with the executed notebooks regenerated from the stored posteriors (`scripts/regenerate_fit_notebooks.py`).

The calibration polynomial has order \(N\), one per 100 \(\text{\AA}\) of fitted rest-frame range (`calibration_order` `"auto"`). Its constant multiplier has the unbounded prior \(1+a_0\sim\mathcal{N}(1,0.3^2)\) and sets the normalisation; no `spectrum_scaling` is sampled. Coefficients \(a_1,\ldots,a_N\) retain independent \(\mathcal{N}(0,0.1^2)\) priors. Photometry anchors the total flux. The spectral likelihood still samples its fractional calibration floor.

The production profile uses 500 live points, 100 deletions, 33 inner steps (65 before 2026-11-23), and `logZ_tol=-5`.

The full-spectrum fit figure shades nine major absorption features from `ceridwen.observation.absorption_features` on both panels: Ca K, Ca H, \(\mathrm{H}\delta\), G band, \(\mathrm{H}\gamma\), Fe4383, \(\mathrm{H}\beta\), Mg b and Fe5270. Bands span their Lick bandpass and lines span \(\pm\)1000 \(\mathrm{km\,s^{-1}}\), redshifted with the catalogue redshift, so the pull near each feature can be read directly.

That marking is the production standard for every plot with a wavelength axis. `scripts/spectral_figures.py` holds it: `mark_absorption_features(ax, zred)` gives each feature a fixed colour for its shading and dotted edges. One legend lists the visible features on the right. `spectral_tight_layout(fig)` reserves the legend column without narrowing the original figure. Photometric SED panels in observed μm and non-wavelength plots (corner, SFH, histograms) stay bare. Tests: `tests/test_spectral_figures.py`.

The fit notebook’s photometry figure uses `plot_photometry_fit` in `scripts/spectral_figures.py`, showing the median continuum and LEGA-C spectral range. Spacing places band names with leader lines on a rail between flux and pull panels, keeping 12–30 bands readable; do not call `spectral_tight_layout` on this figure.

`scripts/spectral_figures.py` holds `FIT_FIGURE_RCPARAMS`, applied on import: font size 9, axes linewidth 0.8, inward ticks on all sides; `scripts/per_galaxy_diagnostics.py`, fit notebook figures and `scripts/plot_cosmos_photometry_comparison.py` use this style.

The sampler cell of both template notebooks runs `BlackJAXNestedSamplerAdapter` with `verbose=False` and `progress_path=RESULT_DIR / "ns_progress.jsonl"`. The cell output holds the `sampler settings:` line, one `sampler progress:` line and `result.summary()`. The progress line gives iterations, dead points per second, likelihood calls per second and the file path. The sampler appends one JSON line per iteration and flushes it, so a killed run keeps its history. Each line holds `iteration`, `n_discarded`, `n_likelihood_calls`, `logZ`, `logZ_live`, `delta_logZ`, `elapsed_s`, `iteration_s`, `dead_per_s` and `likelihood_calls_per_s`. Both rates are cumulative over `elapsed_s`. `scripts/run_ceridwen_vast_multi_gpu.py` fetches the file with the other results. Tests: `ceridwen/tests/test_ns_checkpoint.py`, `tests/test_ceridwen_dr2_production.py`.

Executed notebooks older than the marking standard were not refitted. `scripts/relabel_executed_figures.py` redraws the fit figure and the posterior-predictive spectrum figure from `ceridwen_derived_outputs.h5`, with `plot_fit_spectrum` and `plot_predictive_spectrum` in `scripts/per_galaxy_diagnostics.py`. It replaces the PNG in the same cell and output slot, so wiki figure references by cell and output index still resolve. It finds cells by source text, not by index. It removes sampler progress lines from the sampler cell only when `execution.log` beside the notebook holds the same text. Changed cells carry the metadata key `relabelled_by`, and a second run skips them. The data legend of the fit figure sits below the panels. Inside the axes it covered the band names. Tests: `tests/test_relabel_executed_figures.py`, `tests/test_per_galaxy_diagnostics.py`.

An early cell shows the target itself. It reads the HST ACS F814W cutout from `data/raw/hst_f814w/`. It draws the cutout with an asinh stretch. The axes give the offset from the catalogue position in arcseconds. North is up and east is left. A circle of 1.5-arcsecond radius marks the COSMOS2015 3-arcsecond aperture. The cell prints a note and draws nothing when the cutout is absent. `scripts/backfill_hst_cutout_cell.py` inserted the same cell, with its output, into the 187 executed notebooks under `results/dr2-quiescent-new-defaults/`. That backfill repeated no fit.

The joint notebook reads `CERIDWEN_TARGET_ID`, `CERIDWEN_RESULT_DIR`, and `CERIDWEN_RANDOM_SEED`. The defaults retain the original M1_210210 run. The Vast multi-GPU launcher sets one fixed target and seed for each sequential one-GPU worker.

The joint notebook selects at most 400 deterministic posterior rows. It uses those same rows for direct parameters, mass-weighted age, and formed-mass fractions. It checks finite values, equal row counts, non-negative mass fractions, and unit row sums before plotting.

The physical corner output shows mass, metallicity, alpha enhancement, diffuse dust, calibration floor, spectrum scaling, and mass-weighted age. The second corner output shows age with each formed-mass fraction. A third corner output shows the dust parameters against every formed-mass fraction with per-pair Spearman rank correlations. Executed notebooks from before this default got the same figure from their saved posteriors through `scripts/add_dust_sfh_corner.py`, with no refit. All three figures remain embedded in the executed notebook. Index mode also stores observed indices, posterior predictions, uncertainties, masks, units, and pulls in `ceridwen_derived_outputs.h5`.

All current corner plots use 40-bin blue density maps with Gaussian smoothing. Darker blue marks higher relative posterior density. Existing quantiles and contour probability levels remain unchanged.

The paired RTX 5060 result keeps separate executed reports in its `baseline/` and `fastpath_a/` directories. Each report loads its matching HDF5 posterior and contains the complete fit, residual, corner, and SFH output set. The reports do not overlay the two implementations.

The joint notebook supplies the observed FWHM resolving power as `Instrument.R_fwhm(R)`. The spectral notebook `ceridwen_test_spectra.ipynb` still passes `res_convention="fwhm"`, which the merged `Spectrum` refuses. Ceridwen reads the SSP resolution curve from the grid. It calculates the additional smoothing automatically.

Both notebooks configure nested-sampling checkpoints every 20 minutes. Each completed run also writes a rescue snapshot and a final reloadable `ceridwen_result.h5` file. A UTC-stamped results directory contains these files.

The DR2 production notebook also writes analysis-ready summary, SFH, photometry, spectrum, and diagnostics groups to `ceridwen_derived_outputs.h5`.

The spectra notebook also writes `ceridwen_derived_outputs.h5`. It contains normalized and equal-weight posterior samples, compact and native-grid predictions, star-formation histories, summary values, and diagnostics.

`archive/notebooks/ceridwen_feature_spectrum_posterior_report.ipynb` reads the completed feature-spectrum HDF5 files without rerunning Ceridwen. It presents run metadata, 13 one-dimensional marginals, a physical corner plot, an age-SFH corner plot, and the SFH beside its age posterior. The fit samples seven log-SFR ratios. The report uses the 400 stored, index-aligned SFH draws to show mass-weighted age as a derived posterior quantity.

`archive/results/dr2-quiescent-no-polynomial/ceridwen_cosmic_chronometer.ipynb` loads the 187 validated production summaries. It follows the Borghi differential-age construction: two velocity-dispersion groups, four fixed redshift bins, alternate-bin age differences, and inverse-variance combination. It propagates the stored Ceridwen age draws with 10,000 fixed-seed galaxy bootstrap samples. Each realization draws one age per unique galaxy before it resamples galaxies. It also fits an unbinned common slope with a separate intercept for each dispersion group. Its tables and seven figures stay embedded; the numerical tables and bootstrap draws are also stored in `ceridwen_cosmic_chronometer_summary.h5`.

The aggregate notebook contains an exploratory analysis. Its age is the mass-weighted SFH lookback age, not the Lick SSP-equivalent age. The production fit also sets the oldest SFH node from `age_gyr(z)` under the Planck-2018 defaults, so the derived quantity is not a cosmology-independent chronometer measurement.

The executed notebook uses 164 galaxies inside the Borghi redshift range. The fixed-bin combination gives \(H(z=0.741)=-63.6\pm17.8\) \(\mathrm{km\,s^{-1}\,Mpc^{-1}}\). The posterior-plus-bootstrap median is -77.4 \(\mathrm{km\,s^{-1}\,Mpc^{-1}}\) with a 68-percent interval from -196.3 to -39.9 \(\mathrm{km\,s^{-1}\,Mpc^{-1}}\); 14.6 percent of draws are positive. The public Borghi reconstruction gives \(97.5\pm31.3\) \(\mathrm{km\,s^{-1}\,Mpc^{-1}}\), close to the published central value but not its exact bin membership or uncertainty. The exact 68-galaxy overlap gives \(86.3\pm38.0\) with Borghi ages and \(228.5\pm43.6\) with Ceridwen ages.

The overlap age residual has a 7.32 Gyr-per-redshift slope. The Planck-based formation-time diagnostic also decreases with redshift. The unbinned Ceridwen slope is only 1.2 standard errors below zero, while binning, \(\mathrm{S/N}\) cuts, and the dispersion split can change the result's sign or scale.

</details>

<details>
<summary>Practice</summary>

`archive/notebooks/practice/fits-viewer.ipynb` contains one cell that inspects a FITS table. It is a viewer, not an analysis pipeline.

</details>

<details>
<summary>Kernels</summary>

- `archive/notebooks/practice/fits-viewer.ipynb` records the root Python 3.14 kernel.
- The two Ceridwen notebooks record Python 3.11 kernels.
- The posterior report records the project Python 3.14 kernel.

Kernel choice is part of each notebook’s executable contract.

</details>

<details>
<summary>Examples</summary>

`notebooks/ceridwen_integrated_photometry_spectra.ipynb` · “Fit” · `joint_likelihood` through `write_result_h5`

</details>

```
joint_likelihood = MultiObservationLikelihood(
    keys=("photometry", "spectrum"),
    likelihoods=(
        DiagonalGaussianLikelihood(),
        DiagonalGaussianLikelihood(
            noise_model=DiagonalNoiseModel(use_fractional=True),
            calibration=calibration_polynomial,
        ),
    ),
)
...
joint_result = run_sampler(joint_model, joint_likelihood, joint_adapter, jax.random.PRNGKey(SEED))
result_path = RESULT_DIR / "ceridwen_result.h5"
write_result_h5(result_path, joint_model, joint_result)`
```

<details>
<summary>Details</summary>

The notebook markdown requires independent photometric and spectroscopic likelihoods, checkpoints, and a saved posterior.

One sampler call combines both observation types. The reload checks preserve parameter and likelihood shapes.

`src/chronometer.py:101-115` · `hubble_from_age_slope`

</details>

```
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
    )`
```

<details>
<summary>Details</summary>

`tests/test_chronometer.py` checks the conversion, sign, zero-slope limit, and group-intercept invariance.

A slope near zero maps to a broad, non-Gaussian \(H(z)\) distribution. The notebook therefore reports quantiles and the positive fraction.

</details>

<details>
<summary>Star formation rates and age checks</summary>

`scripts/per_galaxy_diagnostics.py` · `sfh_bin_rates` returns a rate for every time bin. Earlier node-based fits need an average of adjacent nodes. Step fits use the stored ratios directly. `scripts/plot_prior_kl.py` uses these rates for both the prior and posterior.

```python
from scripts.per_galaxy_diagnostics import load_galaxy, mist_age_support

support = mist_age_support(load_galaxy(folder))
```

The diagnostic reconstructs fixed-grid histories from weighted samples. It checks every populated bin against the missing MIST corner. A zero retained effective sample size gives an undefined restricted age.

The optical check pairs the 400 histories of cell 20 with their abundance draws. It integrates stellar luminosity over 4074.5–4666.1 Å, excluding dust, gas and the separate carbon and nitrogen responses.

The first moment uses the overlap of each history bin with each stellar age cell. The iron abundance is the logarithm of the light-weighted linear iron ratio.

```python
from scripts.per_galaxy_diagnostics import optical_light_draws

ages_gyr, iron_dex = optical_light_draws(load_galaxy(folder))
```

</details>

## Age gradient across a redshift interval

`src/chronometer.py` · `age_gradient_gyr` and `model_gradient_gyr`

```python
from src.chronometer import age_gradient_gyr, model_gradient_gyr

observed = age_gradient_gyr(z, age_gyr)
predicted = model_gradient_gyr(z, cosmology)
```

<details>
<summary>Observed and predicted gradients</summary>

The first function fits age against \(-\ln(1+z)\) with a free intercept. The last axis indexes galaxies. Each paired bootstrap resample uses the same indices for redshifts and ages.

The second function applies the same regression to negative lookback times in the supplied Astropy cosmology. Both gradients are in Gyr. The common time offset cancels. The comparison uses the redshifts of each sample separately.

</details>

<details>
<summary>Statistical and systematic errors of a clock</summary>

<p><code>scripts/clock_covariance.py</code> adds one matrix per systematic effect to the scatter of the galaxy ages, then fits the clock value with the sum. A <code>survey.json</code> file names the galaxies and the effects, so each survey runs through the same code. <code>results/survey-systematics-2026-12-26/inputs.py</code> writes the input tables of SDSS, GAMA, JWST and DESI from the stored fits.</p>

<pre><code>ceridwen/.venv/bin/python scripts/clock_covariance.py results/legac-systematics-2026-12-26/survey.json</code></pre>

</details>

<details>
<summary>Age–redshift viewer and settings for each fit</summary>

After a successful run, <code>scripts/experiment.py</code> calls <code>scripts/clock_report.py</code>. The run directory contains <code>clock.html</code> and one SVG per arm. The viewer works offline.

<pre><code>ceridwen/.venv/bin/python scripts/clock_report.py RUN
ceridwen/.venv/bin/python scripts/clock_report.py RUN1 RUN2 --output results/comparison
ceridwen/.venv/bin/python scripts/clock_report.py --paper
ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-gradient
ceridwen/.venv/bin/python scripts/clock_report.py --paper results/gama-hunt-clock --arm sdssphot --joint-gradient
python3 scripts/download_sdss_dr17.py --control
python3 scripts/download_sdss_dr17.py --random-control
python3 scripts/download_sdss_dr17.py --control-imaging
ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-control --sdss-random
python3 scripts/download_gama_dr4.py --control
ceridwen/.venv/bin/python scripts/clock_report.py --paper --aaomega
ceridwen/.venv/bin/python scripts/clock_report.py --paper --legac-gradient
ceridwen/.venv/bin/python scripts/clock_report.py --paper results/jwst-fixed-clock/{edge-check-a,edge-check-16,sampler-check-57} --arm base_1500_a --arm recent_1500_a
ceridwen/.venv/bin/python scripts/clock_report.py --paper results/gama-hunt-clock --arm galex --arm recent --arm recent_galex --arm continuity_galex
ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-control
python3 scripts/download_sdss_dr17.py --control-repeats
ceridwen/.venv/bin/python scripts/clock_report.py --paper --sdss-control --sdss-visits
ceridwen/.venv/bin/python scripts/clock_report.py --paper results/sdss-noise-clock/paired_cells</code></pre>

<p>In <code>scripts/clock_report.py</code>, <code>read_fit</code> adds the formed mass in the last 2 Gyr in each saved draw, counting a crossing bin in proportion to the time inside the interval. The galaxy view gives the median as a percentage. For the delayed model with a second component, a separate percentage gives the mass assigned to its constant rate from 6.3 Myr to 2 Gyr. The delayed component can also form stars in the last 2 Gyr.</p>

<p><code>history_quantiles</code> gives the lookback age at half the formed mass. It subtracts formation times within each draw before taking percentiles. It uses all nested weights for the JWST continuity and single delayed histories. It integrates the latter analytically. The other fits use the saved draws of mass per time bin.</p>

<p><code>history_comparison</code> uses the central 60% of the formed mass for <a href="https://arxiv.org/pdf/2602.02485#page=13">DeepDive, table 3</a> and the central 80% for <a href="https://arxiv.org/pdf/2602.05934#page=9">EXCELS, table 2</a>. The comparison subtracts the published formation time from the cosmic age at the published redshift in each paper’s cosmology. DD-80 and EXCELS 50789 identify the same object. A time-bin flag compares the minimum duration at the published median half-mass age with the published median duration.</p>

<p>The onset time, decay time and logarithmic component fraction use the same prior check as the abundances. A median within 2% of the prior width of either bound appears under unusual behaviour. Flagged galaxies remain in the slope.</p>

<p><code>--joint-gradient</code> selects the 62 SDSS calibration galaxies by <code>SPECOBJ.NSPECOBS &gt; 1</code> in the primary files. These IDs match the repeat sample in the paper. <code>joint_spectral_inputs</code> removes shared imaging IDs from the second selection. It groups the remaining records by selection, dispersion quartile and then fibre-to-model flux quartile in the SDSS r band. <code>redshift_pairs</code> matches opposite ranks in each group.</p>

<p>For the LEGA-C repeat measurement, <code>legac_visits</code> assigns the selected redshift, dispersion and aperture flux to both spectra. The selector gives the measured redshift of each visit beside that used for the spectrum. <code>legac-visits.h5</code> stores log S/N centred within one object, the shared cells and the synthetic changes at 0 and ±3 Gyr per dex. <code>legac_visit_table</code> resamples all pairs connected by a slit mask together.</p>

<p><code>legac-calibration.h5</code> holds the 529-object comparisons in <code>legac_calibration_rows</code>. The weighted reference uses the means of age and [Fe/H] from the 307 other <a href="https://doi.org/10.1093/mnras/staf806">Cheng et al.</a> objects in the 16 cells formed by the test sample's redshift and dispersion quartiles. Each cell has the weight of its share in the test sample. The other measurements use the bin near 205 km/s in <a href="https://arxiv.org/abs/2303.03412">Beverage et al., Figs 6–7</a>. The recovery rows give the slopes measured from noiseless spectra for three different input populations.</p>

<p>Within each SDSS pair or triple the stellar continuum and gas fit uses the intersection of the valid 4 Å cells from 4030 to 6738 Å. The gradient uses cells with at least 20% coverage in each selection. Two further estimates raise that fraction to 50% and 80% with the same continuum. <code>sdss_gradient_cells</code> integrates the formed mass on the SSP age grid for each trial before applying instrumental and stellar broadening. <code>nonlinear_spectral_gradient</code> fits these spectra and their nuisance responses against −ln(1 + z).</p>

<p><code>gradient_band_tests</code> removes the 4 Å cells that intersect the central bands returned by <code>diagnostic_bands</code>. These tests change only the cells in the slope estimate. The original groups, fitted continuum, gas coefficients and bootstrap draws stay fixed. The <a href="https://arxiv.org/abs/astro-ph/0404511">different responses of the Balmer lines to abundances</a> motivate separate checks of Hδ and Hγ together and of Hβ.</p>

<p><code>_spectral_trends</code> in <code>src/chronometer.py</code> accumulates the cross products of 64 spectra at a time. After centring the coordinate with the stellar flux squared as weight, the projection of each group intercept is zero. Without further controls, each wavelength cell then needs only the norm of the centred predictor and its inner products with the spectrum and model responses.</p>

<p>The independent SDSS fit uses the same calibration and rest cells as the joint fit. <code>control_spectrum</code> reads each native DR17 spectrum with the 501-object masks. The aperture normalization cancels in <code>project_spectral_response</code>. The matching uses the r fibre to model flux ratio. The viewer gives the actual retained intervals for each galaxy and flags ratios above one or different <a href="https://www.sdss4.org/dr17/algorithms/match/">position and flux matches</a>. <code>control_flags.csv</code> records both IDs and the number of objects in the parent image. The main slope retains every spectrum. A second calculation omits the complete groups of flagged spectra at the same reference age and redshift.</p>

<p><code>write_control_projections</code> writes <code>sdss-control.h5</code> alongside the viewer. The <code>cells</code> axes are reference and recent fraction, galaxy, wavelength and model column. <code>matched_rest</code> records native pixel centres before the minimum coverage cut. <code>complete</code> selects finished projections on a restart. Reuse requires identical spectrum hashes, sample order, calibration and groups. The two ages that set the reference come from the same repeat primaries as in the paper.</p>

<p>Under LEGA-C, <code>--legac-gradient</code> adds a selector for the sample and grouping. <code>legac_candidates</code> preserves all 347 original observations, then chooses one exposure per remaining object by S/N. <code>matched_legac_groups</code> assigns the two redshift halves of each stratum to maximise common cell count times squared separation in ln(1+z). An odd middle galaxy joins the pair with the largest gain in this quantity after centring. The first grouping uses dispersion quartiles. The second divides each quartile by S/N before assignment.</p>

<p><code>legac_gradient_cells</code> in <code>scripts/per_galaxy_diagnostics.py</code> evaluates the trial bursts and three expansion histories. The reference is the median of disjoint objects in the <a href="https://arxiv.org/abs/2505.08858">Cheng et al. catalogue</a>. <code>legac-gradient.h5</code> and <code>legac-gradient-original.h5</code> keep the two groupings, retained pixels, observed residuals, trial changes and noiseless controls. The i+ flux test uses the 3 arcsec COSMOS2015 aperture. The residual is log S/N minus its prediction from log i+ flux on other primary spectra. The slitmask control averages that residual over those other spectra on the same mask.</p>

<p>The reference age and abundances are the calibration sample medians. <code>FIBRE_SELECTIONS</code> gives the counts at steps of 0.125 percentage points in recent formed mass, starting at zero. Each count comes from the fibre u prediction on 10,000 draws of the 44 groups of plates in the paper. <code>calibration_mixture</code> adds the variance between the conditional means to the average variance within the conditional distributions. It holds the reference age, abundances and residual spectrum fixed.</p>

<p><code>python3 scripts/download_sdss_dr17.py --control-repeats</code> retrieves secondary galaxy spectra in <code>SpecObjAll</code> with the same imaging ID and zero redshift warning. The primary defines the selection. <code>control_repeats.csv</code> keeps every secondary exposure, its redshift and the two catalogue fits where present. Spectra are in <code>data/raw/sdss_dr17/control/repeats/</code>.</p>

<p><code>--random-control</code> writes <code>control_random.csv</code>. Both SDSS selections remove the previous imaging IDs and keep the best spectrum per remaining galaxy. The random selection ranks the distinct objects by SHA256 of <code>20261216:bestObjID</code> with the decimal imaging ID substituted. Both samples use up to 250 objects in each 0.01 redshift interval and share the files of common exposures.</p>

<p><code>--sdss-random</code> stores the second projection in <code>sdss-random.h5</code>. <code>selection_difference</code> joins two wavelength groups whenever they share an imaging ID. Both spectral fits take the same draws of connected components, including components absent from one selection. The difference uses cells above the coverage threshold in both samples. In each panel, the separate brightness test fixes log r signal-to-noise, log fibre flux, or the residual of the first on the second using coefficients estimated from the original 501 galaxies.</p>

<p>The native GAMA selection in <code>data/raw/gama_dr4/control.csv</code> uses the AAOmega pilot's emission, quality and imaging cuts, with 0.05 ≤ z &lt; 0.30 and 250–420 km/s in the <a href="https://www.gama-survey.org/dr4/data/cat/VelocityDispersions/v02/VelocityDispersionsv02.par">homogenised dispersion</a>. It keeps all qualifying rows. The pilot and control read the same <code>spectra/</code> directory. The Hunt selection uses the SDSS observations in a different directory.</p>

<p><code>--aaomega</code> puts the native clock under GAMA in the spectral view and preserves its projections in <code>gama-aaomega.h5</code>. Groups match on dispersion and 1 arcsec divided by <a href="https://www.gama-survey.org/dr4/data/cat/gkvInputCat/v02/gkvInputCatv02.par">R50</a>, the approximate angular semi-major axis enclosing half the light. A radius ratio above one is possible. The flags use rest S/N below 3 per Å and an absolute velocity offset above 300 km/s. The SDSS reference population and the age trials stay fixed.</p>

<p><code>aaomega_spectrum</code> removes the FITS heliocentric velocity correction from the catalogue redshift for the spectrum. The time coordinate uses the heliocentric value. <code>project_spectral_response</code> adds an offset and a linear term above the join at 5700 Å. The sky exclusion is 5571–5583 Å in observed air. See <a href="https://academic.oup.com/mnras/article/430/3/2047/980679">Hopkins et al. 2013, section 3.1</a> for the splice and sky residuals and <a href="https://arxiv.org/pdf/2405.10866">Dogruel et al. 2024, table 3</a> for the spectral resolution.</p>

<p><code>control_visits</code> uses the primary redshift, dispersion and foreground correction at every visit. <code>project_visits</code> keeps cells shared by all visits to each galaxy and uses the deviation of r signal-to-noise from the galaxy mean. In <code>src/chronometer.py</code> the <code>groups</code> argument sets the wavelength intercepts. The separate <code>clusters</code> argument sets the resampling units. Here <code>connected_plates</code> links galaxies on a shared plate, including indirect links through other galaxies.</p>

<p><code>--sdss-visits</code> adds <code>sdss-visits.h5</code> and a second table under Independent SDSS spectra. Select a group number to compare the native wavelengths of all visits. The redshift column gives the primary redshift used throughout. Visit Δz is the catalogue difference from the primary. The flag selects absolute differences above 0.0005. The second estimate leaves out all visits of the flagged galaxies. <code>visit_catalogue_rows</code> uses changes in published mass-weighted age between visits, with the contribution of each pair divided by the number of usable pairs for that galaxy.</p>

<p><code>strong_jwst_cells</code> combines three runs after comparing the stellar redshift and gas settings for each galaxy to the first fit. The age plot retains the median of the saved draws. The second clock uses weighted medians of the mass-weighted ages from all nested samples. The corresponding age interval appears in each galaxy's parameters. <code>complete_galex_comparison</code> adds six earlier continuity fits to the sixteen new ones only when the input arrays and inference settings agree. Each point links to the run that produced it.</p>

<p><code>python3 scripts/download_sdss_dr17.py --control-populations</code> writes <code>control_firefly.csv</code>. The <a href="https://www.sdss4.org/dr17/spectro/eboss-firefly-value-added-catalog/">DR16 catalogue</a> identifies the same exposure by plate, MJD and fibre number. Only positive ages and metallicities of galaxies contribute. A missing value leaves an empty field for that library.</p>

<p><code>python3 scripts/download_sdss_dr17.py --apertures</code> matches the SDSS and GAMA samples to <a href="https://www.sdss4.org/dr17/algorithms/magnitudes/">DR17 imaging</a> by <code>bestObjID</code>. The viewer reads <code>results/chronometer-results/SDSS-apertures.csv</code> offline. It flags galaxies whose \(r\)-band fibre flux exceeds the model flux.</p>

<p><code>python3 scripts/download_sdss_dr17.py --control</code> uses the same emission and quality cuts for an independent <a href="https://www.sdss4.org/dr17/spectro/spectro_basics/">SDSS DR17</a> test. It requires dispersions from 250 through 420 km/s and \(0.05\le z&lt;0.30\). It excludes imaging IDs from the pilot, both earlier selections and the GAMA matches. Each 0.01 interval takes up to 250 remaining IDs in descending order of \(r\) signal-to-noise. The catalogue is <code>data/raw/sdss_dr17/control.csv</code>. Each row has the fibre and model fluxes used for aperture matching. The original photometry pipeline reads only <code>targets*.csv</code>.</p>

<p>The age check compares each fitted history to the age of the Universe and to an upper bound. In a flat expanding model with nonnegative densities, dropping everything except conserved baryons and cold dark matter from the <a href="https://arxiv.org/pdf/astro-ph/0208512">Friedmann equation</a> gives \(t(z)\leq 2/[3H_{100}\sqrt{\omega_{\rm cb}}(1+z)^{3/2}]\). Here \(H_{100}=100\) km/s/Mpc and \(\omega_{\rm cb}=\Omega_{\rm cb}h^2\) uses <a href="https://docs.astropy.org/en/stable/api/astropy.cosmology.realizations.Planck18.html">Planck18</a>. The viewer integrates the saved rates above the bound, then counts only mass in bins entirely above it. The second median triggers the age bound flag when it exceeds 10%. Both checks leave the fits and slopes unchanged.</p>

<p>Apertures compares regressions of the same saved ages. It uses all 501 SDSS galaxies and the 165 separate GAMA galaxies with both sets of photometry. Each draw resamples whole plates. The angular radius encloses half the Petrosian flux. The physical radius uses the Planck18 angular diameter distance.</p>

<p>With <code>--paper results/gama-hunt-clock --arm sdssphot</code>, Apertures fits separate and joint slopes with SDSS and WISE photometry. Five repeated imaging IDs enter only through SDSS. Each selection has its own constant and coefficients for log dispersion and fibre fraction. The restricted estimate uses the SDSS redshift interval. For the paired change, the viewer takes the original ages of the same GAMA galaxies from <code>hunt15</code> by target ID. Each plate has the same weight across selections and photometric fits in a resample.</p>

<p>SDSS repeat spectra use <code>scripts/sdss_spectra.py:read_repeat_fnu</code>. It applies the primary extinction and aperture factor. It converts the repeat flux and error from the <a href="https://www.sdss4.org/dr17/spectro/spectro_basics/">SDSS spectral units</a> to \(\mathrm{erg\,s^{-1}\,cm^{-2}\,Hz^{-1}}\) at the observed wavelengths. The main fit notebook makes the same conversion in <code>flam_to_fnu_cgs</code>.</p>

<p>Age recovery in <code>--paper</code> uses the short-burst simulations for the wide fixed grids. The two histories have the same host and noise, with input age slopes of zero and one. The measured response is the slope of their paired age differences. The simulated samples have 20 SDSS, 22 GAMA, 36 LEGA-C and 10 JWST hosts. Each host links to both sets of fit files.</p>

<p><code>age_at_powers</code> reconstructs the mass-weighted age of every nested sample from the bin rates. With joint log likelihood \(\ell\) and nested weight \(w\), the new weight is proportional to \(w\exp[(\eta-1)\ell]\) for \(\eta=1,1/2,1/4\). The plot retains the median of the original stored draws. The SDSS comparison at fixed dispersion and fibre fraction uses those same controls in the two simulations and resamples whole plates.</p>

<p>With imaging for the entire sample, the differential clock fits a term in the fibre fraction alongside log dispersion at each wavelength. The change in slope compares the same draws of the redshift groups with and without the fibre term.</p>

<p><code>--sdss-gradient</code> adds a differential clock to the SDSS sample of 501 galaxies. It reads the stellar grid in the fit manifest, excludes shared SDSS object IDs from GAMA and computes new spectra on the CPU. The age plot still shows the individual fits. The predictions for Planck18 and the two dark energy models use the same 250 groups as the spectral gradient.</p>
<p>The fixed-dispersion calculation removes a trend in log catalogue dispersion in each wavelength cell. It reports the age gradient against −ln(1 + z) and the change in clock slope. The two fits use the same bootstrap groups in each draw.</p>

<p><code>sdss_gradient_cells</code> projects the spectra onto common rest wavelengths within each redshift group. <code>mixture_age_gradient</code> converts changes in the main age and the recent mass fraction to a gradient of mean age. The viewer compares three reference fractions, with and without a dependence on catalogue dispersion.</p>

<p>The paper view starts with the original LEGA-C fits on Planck and fixed 15 Gyr bins. The two fits use identical pixels for each of the 347 galaxies within 4074.5–4666.1 Å. The Planck fits use 14 ratios between rate values at bin edges. The fixed-grid fits use 13 ratios between bin rates. The third entry shows the wide-window experiment.</p>

<p>For histories with the same fixed bins, <code>split_age_slope</code> measures how much of the slope of posterior mean ages comes from changes in the mass fraction in the oldest bin. The second term measures the change in the mean age of the other stars. Both terms use the mean formed mass in each bin. They sum to the pooled slope. Each bootstrap draw recomputes both terms on the same galaxies. The main clock uses posterior medians.</p>

<p>For fits with a fixed upper age, <code>expansion_rows</code> evaluates the predicted gradient against log scale factor for the two flat expansion histories in the paper. It uses <code>model_gradient_gyr</code> for the pooled estimate and <code>within_group_gradient</code> when each wavelength group has an intercept. These comparisons use the stored redshifts and leave stellar ages unchanged.</p>

<p>Observed sky and telluric masks take precedence in <code>spectral_use</code>. In SDSS 2583-54095-0541 the telluric gap already removes all 24 pixel centres within Na D. The mask entry lists the telluric cut alone for that interval.</p>

<p>For the SDSS and GAMA selections, <code>literature</code> compares fitted [α/Fe] with the two relations for stacked spectra in <a href="https://doi.org/10.1051/0004-6361/202555727">Álvarez et al. (2025), table 1</a>. The comparison uses catalogue velocity dispersions between 100 and 400 km/s at 0.05 &lt; z &lt; 0.10 and reports the median prediction of each relation.</p>

<p>The Planck series uses the retrieved <code>dr3_cn_free_w</code> fits from <code>window-194</code>, <code>first-10</code>, <code>rest-a</code> and <code>rest-b</code>. The two original series must contain the same galaxy IDs once each.</p>

<p>The paper view includes both JWST velocity treatments. The second uses the stellar absorption redshifts of all 57 galaxies and separately measured gas velocities and widths for 18. Additional run paths appear after the survey samples. The <code>--arm</code> filters apply to all extra runs, even when placed between paths.</p>

<p>The four original SDSS runs use the 50 IDs marked <code>in_existing_50</code> in <code>results/sdss-500-prep-2026-11-26/sample.csv</code>. They were selected by signal-to-noise ratio. The independent correction test uses a random subsample drawn in redshift bins. Only four IDs are in both sets. Each comparison uses the overlap with the selected run.</p>

<p>LEGA-C DR3 spectra have an observation identifier (<code>SPECT_ID</code>) and a galaxy identifier (<code>OBJECT</code>). The viewer preserves the observation identifier on each point. It uses the galaxy identifier to match observations on different masks, separates the repeat observations from the original clock and compares the occupied rest-frame cells. The paper view includes the repeat series when all 60 observations have completed.</p>

<p>Select a point or galaxy ID for the fitted wavelength limits, spectrum and photometry masks, band residuals, posteriors, sampler records and source files. Selecting a flag filters the table. The regression retains every galaxy in that arm.</p>

<p>Band coverage is the fraction of each rest interval occupied by fitted pixels. <code>fitted_fractions</code> uses the edges of the full spectral grid and counts partial pixels. The arm summary counts galaxies with at least half of each feature band. For Dₙ4000 both sides must reach half. The intervals follow <a href="https://doi.org/10.1086/308056">Balogh et al. (1999)</a>, <a href="https://doi.org/10.1086/313099">Trager et al. (1998)</a> and <a href="https://doi.org/10.1086/313021">Worthey &amp; Ottaviani (1997)</a>.</p>

<p>The population comparison with <a href="https://doi.org/10.1093/mnras/stad2403">Bevacqua et al. (2023)</a> averages [α/Fe] at 0.60 ≤ z ≤ 0.75 among spectra with finite <code>LICK_MGB</code> and <code>LICK_FE4383</code> entries in the <a href="https://www.eso.org/rm/api/v1/public/releaseDescriptions/185">DR3 catalogue</a>. The wavelength fractions describe the pixels retained in the fit. Catalogue measurements select the comparison sample only.</p>

<p>Compare runs matches IDs before taking differences. When the samples overlap, the first table gives the clocks for the galaxies in common. Open <strong>All galaxies in each run</strong> to see both full samples. The change in slope uses the same pairs when their redshifts agree.</p>

<p>The viewer gives the mean signed difference, the median and the mean absolute difference. The uncertainty on each mean is the sample's population standard deviation divided by the square root of the number of pairs.</p>

<p>Select a run or a comparison and bookmark the page. The address records the run and arm names and the selected section. The three <code>paired_cells</code> experiments use the parent directory of each survey to distinguish them. The bookmark opens the same comparison when the report at that path gains other runs.</p>

<p>Repeated <code>--arm</code> arguments select windows from a directory of runs. The viewer combines parts with the same settings and keeps separate input corrections apart.</p>

<p>For common targets, Compare runs counts identical observed wavelength grids after masking. It compares the fluxes and statistical errors on those grids to a relative tolerance of \(10^{-12}\) and zero absolute tolerance. The band list records additions, removals and changes in fitted flux or error. In the GAMA <code>sdssphot</code> fits only the photometry comes from the SDSS model and forced WISE measurements. The GAMA selection and spectral aperture scale stay fixed.</p>

<p>For grouped spectra the reader compares the occupied \(4\,\text{Å}\) cells of the saved masks within each wavelength group. When they match, the Clock section gives a second slope with a separate intercept per group. Uncertainty uses 10,000 resamples of whole groups. Compare runs uses the same regression on the paired age differences when the intersection contains all members of the grouped sample. The plot retains the single-intercept regression.</p>

<p>The separate LEGA-C coverage test in the paper compares galaxies at similar redshift. In <code>src/chronometer.py</code>, <code>match_feature_coverage</code> matches rows across the threshold of half the H\(\beta\) band. The inputs are redshift, catalogue dispersion and the median signal-to-noise ratio in the narrow fit. The maximum differences are \(0.01\), \(0.1\,\mathrm{dex}\) and \(0.1\,\mathrm{dex}\). The assignment maximises the number of distinct pairs before minimising the squared distances. Neither age nor composition enters the cost.</p>

<p><code>python3 scripts/download_sdss_dr17.py --populations</code> matches the <a href="https://www.sdss4.org/dr17/spectro/eboss-firefly-value-added-catalog/">FIREFLY DR16</a> and <a href="https://wwwmpa.mpa-garching.mpg.de/SDSS/DR4/Data/stellarmet.html">Gallazzi DR4</a> catalogues by plate, MJD and fibre. The viewer reads <code>results/chronometer-results/SDSS-literature.csv</code> offline. For simulations the input age in the NPZ supplies the comparison.</p>

<pre><code>ceridwen/.venv/bin/python scripts/clock_report.py results/sdss-noise-clock \
    --arm lowz --arm highz --arm mid1 --arm mid2 \
    --output results/chronometer-results/sdss-windows</code></pre>

<p>The sample definition follows <code>paper/sections/data.tex</code> for objects in the saved selection lists. For a new selection, <code>--sample PATH</code> reads a JSON object with string fields <code>source</code>, <code>cuts</code>, <code>quiescence</code> and <code>aperture</code>.</p>

<p>The solid curve regresses median formed-mass age against Planck18 age. The dashed curve has unit slope and the same mean. The band shows the 16th and 84th percentiles of 10,000 galaxy resamples. The separate gradient in Gyr uses the logarithm of the scale factor.</p>

<p>Early LEGA-C DR2 runs store the iron coordinate as <code>Z</code>. The reader subtracts <code>log10(0.0185)</code> from the saved values and prior limits, following <code>merged_theta</code> in <code>scripts/per_galaxy_diagnostics.py</code>. The derived total metallicity uses the joint iron and alpha samples.</p>

<p>The paper view in <code>results/chronometer-results/clock.html</code> reads the two LEGA-C windows and the SDSS, GAMA and JWST samples. GAMA uses the fit without the affected g band for hunt-143600. The optional <code>Cheng2025-matches.csv</code> in that directory supplies the matched spectrum ID, redshift, iron and magnesium from <a href="https://doi.org/10.1093/mnras/staf806">Cheng et al. (2025)</a> in columns <code>target,z,feh,mgfe</code>.</p>

</details>

## Differential spectral fit

<details>
<summary>From the observed pixels to a spectral gradient</summary>

```python
from src.chronometer import differential_spectral_gradient

coordinate = -np.log1p(redshift)
slopes = differential_spectral_gradient(coordinate, spectra, draws=500)
age_gradient_gyr = slopes[0, 0]
```

`scripts/per_galaxy_diagnostics.py` · `burst_spectral_responses`

`src/chronometer.py` · `project_spectral_response` and `differential_spectral_gradient`

Each reference specifies age and duration in Gyr, then iron, alpha, carbon and nitrogen abundances in dex. The burst model generates finite differences on each spectrum's own wavelength grid and with its instrumental broadening. Each output pair contains the reference spectrum and seven derivatives in the order age, iron, alpha, carbon, nitrogen, stellar dispersion, velocity.

With <code>recent_fractions</code>, each reference includes a fraction <code>f</code> of the formed mass at a constant rate from 6.3 Myr to 2 Gyr. A scalar applies to all references. The eighth derivative varies <code>f</code> by 0.001 in each direction within [0, 1]. The populations share their composition.

The first gradient then measures the age of the main burst. For burst age <code>a</code> in Gyr and coordinate <code>x</code>, the gradient of the mean age is <code>(1 − f) da/dx + (1.00315 − a) df/dx</code>.

The projection removes the calibration polynomial and emission profiles before taking means in common rest-frame bins. Stack the projected arrays in galaxy order. The first two columns in each bin hold the stellar signal and residual. Subsequent columns hold the responses. An empty bin has all zeros.

The regression removes a constant fractional residual in each bin. Supplying <code>dispersion</code> removes a trend with log dispersion as well. Each row after the first contains a new draw of whole galaxies. The inferred gradient depends on the reference population.

For matched wavelength cells pass the same <code>groups</code> to <code>shared_spectral_masks</code> and <code>differential_spectral_gradient</code>. Each group gets a separate intercept per wavelength. The stellar derivatives still refer to a common reference population. Each bootstrap draw resamples entire groups.

</details>

<details>
<summary>Finite changes in burst age</summary>

<p>For a trial slope <code>b</code>, shift the reference burst age by <code>b * (x - x.mean())</code> in Gyr. Use the same trial slopes for each galaxy. In <code>burst_spectral_responses</code> place the reference first, followed by the trial histories. With <code>derivative_count=1</code>, the model calculates derivatives only at the reference.</p>

<p>Pass the predicted spectra in slope order as <code>trials</code> to <code>project_spectral_response</code>. Each trial has a separate continuum and gas fit. The projection converts its fractional residual to the observed signal scale in each cell. Stack the results in galaxy order.</p>

```python
from src.chronometer import nonlinear_spectral_gradient

rates = nonlinear_spectral_gradient(
    x, spectra, trial_slopes, groups=groups, draws=1000
)
```

<p>The fit removes the other stellar responses at each trial and interpolates the residuals between adjacent slopes. The first column gives the burst-age gradient. With a recent component, pass the rates to <code>mixture_age_gradient</code> to get the gradient of formed-mass age. The first row uses the whole sample.</p>

<p>For a curved age relation, use <code>u, prediction = model_time_coordinate(z, cosmology, groups)</code> from <code>src.chronometer</code>. Compute the trial spectra at <code>age + b * u</code> and use <code>u</code> as the regression coordinate. Its within-group slope against <code>−ln(1+z)</code> is one. Both the fitted amplitude and the predicted slope have units of Gyr.</p>

<p>Use <code>nuisance_bounds=gradient_bounds(u, reference, lower, upper)</code> to constrain the abundance and velocity trends at all sample redshifts. Supply each array in derivative order after age. Infinite bounds leave a trend free. If a gradient reaches a limit the solver refits the interpolation fraction and the other gradients together. The best segment can change.</p>

</details>

## Single-population ages

<details>
<summary>Profile the continuum and emission on the same pixels</summary>

```python
from scripts.per_galaxy_diagnostics import single_population_predictor
from src.chronometer import single_population_profile

predict = single_population_predictor(
    ssp, spectrum_obs, cn_response, sfh_grid_cosmo, z_catalog, sigma_star, max_age_gyr,
)
solutions = single_population_profile(
    wave, flux, error, mask, gas, predict, max_age_gyr, sigma_star,
)
age, feh, afe, cfe, nfe, sigma = solutions[0]["parameters"]
```

The predictor interpolates between two neighbouring library ages in Gyr. The fixed grid must cover the full age cell above the limit. For a 15 Gyr upper limit the grid extends to 18 Gyr. For a 5 Gyr limit it extends to 5.8 Gyr. No distance or mass measurement enters this diagnostic.

At each trial the fit solves for the polynomial and the non-negative line fluxes. The gas columns have fixed profiles. The abundances are in dex and the dispersion is in km/s. Iron stops at +0.25 dex to avoid unsupported interpolation.

Both starting points return a solution and the lower residual comes first. The fitted age refers to one population. It can differ from the mass-weighted age of an extended history.

</details>

<details>
<summary>Changing the continuum or carbon and nitrogen</summary>

`src/chronometer.py` · `single_population_profile`

For a mock with known composition, `fixed_abundances={"feh": 0., "afe": .3}` fixes iron and alpha enhancement and leaves carbon and nitrogen free. Adding `fixed_cn=True` fixes both remaining ratios to zero. Fixed ratios stay in the output vector and leave the optimisation.

The default uses one polynomial and fits carbon and nitrogen. The arguments `continuum_breaks=(4800., 5800.)` and `order=7` give three independent continua on the 3800–6400 Å rest interval. The wavelengths and breaks must be in the same frame. With `fixed_cn=True`, the fit sets both abundance ratios to zero and varies the other four parameters.

</details>

<details>
<summary>Recent mass in the spectral profile</summary>

In `scripts/per_galaxy_diagnostics.py` and `src/chronometer.py`, pass `recent=True` to both the predictor and the profile. This adds a constant rate from 6.3 Myr to 2 Gyr with the same composition as the main population. The fit allows between zero and ten per cent of the total formed mass in this component.

Parameter zero is now the age of the main population in Gyr. Parameter six is the fraction of formed mass in the recent component. The result `age_gyr` weights both ages by formed mass. The original profile has zero recent mass and stays the default.

`SedModel` configures the velocity broadening on the spectrum during setup. Both spectral diagnostics use separate copies of the observation and abundance response. Generating a mock with a fixed dispersion leaves the free dispersion in the profile unchanged, even if the first evaluation of the profile follows the simulation.

</details>

<details>
<summary>Matched wavelength coverage</summary>

```python
from src.chronometer import redshift_pairs, shared_spectral_masks, within_group_gradient

groups = redshift_pairs(z)
masks, coverage = shared_spectral_masks(spectra, groups, limits, cell_width=4.)
slopes = within_group_gradient(-np.log1p(z), age_columns, groups, draws=10000)
```

Each spectrum supplies rest-frame vacuum wavelengths in Å and the original fit mask. The lowest redshift pairs with the highest. An odd sample has a central triple. Each group retains a full cell inside the common endpoints only if every spectrum has a pixel centre there and no centre is masked. The retained pixels stay on their native grids.

The age columns must come from the corresponding fits. The slope in Gyr uses a separate intercept for each group. Row zero is the measurement. The remaining rows resample whole groups, using the same draws for every column.

</details>

## Change in age with fitted iron abundance

`src/chronometer.py` · `window_age_iron_response` and `age_at_reference_iron_gyr`

```python
from src.chronometer import age_at_reference_iron_gyr, window_age_iron_response

k = window_age_iron_response(age_short, age_wide, fe_short, fe_wide)
projected = age_at_reference_iron_gyr(age_test, fe_test, fe_reference, k)
```

<details>
<summary>Paired windows and separate test galaxies</summary>

<p><code>src/chronometer.py</code> measures a signed spectral adjustment on a disjoint training sample. Each entry in <code>training</code> contains rest wavelength in Å, the fitted mask, observed flux and posterior median prediction. The SDSS test excludes all 60 controls from the 501 fits.</p>

<pre><code>edges = np.arange(3604., 6001., 4.)
residual = fractional_residuals(training, edges)
r, n = residual_template(residual, min_count=50)
divisor = spectral_divisor(rest_wave, edges, r)
flux_fit, error_fit = flux / divisor, error / divisor</code></pre>

<p>The first function averages (flux − prediction) / prediction within each galaxy and cell. The template takes the median across galaxies. The 36 LEGA-C tests use <code>scale=0.4835693217017972</code> from a regression through the origin on 311 separate LEGA-C spectra.</p>

The first function estimates the change in log age per dex of iron abundance when the wavelength interval changes. It pairs the two fits by position on the final axis. Each pair uses the same galaxy. The regression passes through zero.

The second function shifts log age by this coefficient times the difference between a reference and the measured iron abundance. It leaves the spectrum, stellar history and chemical parameters unchanged.

</details>

## Contributions to the age shift

`src/chronometer.py` · `age_change_by_likelihood_term_gyr`

```python
from src.chronometer import age_change_by_likelihood_term_gyr

shift = age_change_by_likelihood_term_gyr(ages_a, ages_b, terms_a, terms_b)
```

<details>
<summary>Paired likelihood evaluations</summary>

The two fits use the same parameters and prior. Each row holds the contributions to \(\log L_B-\log L_A\) at one equally weighted posterior draw. Both likelihoods are evaluated at each draw. Each column represents the same wavelength interval in both arrays.

The sum estimates the change in posterior mean age in Gyr. The division by wavelength depends on the specified change of the errors. Any difference between the integrated derivative and the direct log likelihood difference enters as a separate column.

</details>

## Time resolution

`src/chronometer.py` · `mass_interval_age_limit_gyr` and `minimum_central_duration_gyr`

```python
from src.chronometer import mass_interval_age_limit_gyr, minimum_central_duration_gyr

limit = mass_interval_age_limit_gyr(edges_gyr, width_gyr, fraction=0.8)
shortest = minimum_central_duration_gyr(edges_gyr, half_mass_age_gyr)
```

<details>
<summary>Can the bins represent a short burst at the input age?</summary>

<code>mass_interval_age_limit_gyr</code> maximizes the mean age over non-negative bin masses. An interval of the specified width must contain at least the requested mass fraction. At fixed masses, the enclosed fraction is linear between positions where a window boundary meets a bin edge.

An input age above the limit rules out simultaneous recovery of that age and the specified duration. A value below the limit does not ensure recovery. The function returns <code>None</code> when no window can enclose the requested fraction.

<code>minimum_central_duration_gyr</code> fixes the median stellar age. It puts as much mass as possible in the containing bin, then puts the remaining mass on each side in the neighbouring bin. This gives the shortest possible interval between the 20 and 80 per cent mass quantiles at constant rates within bins. A median outside the range of the bin centres gives <code>None</code>.

<code>sfh_recent_edges_gyr</code> replaces consecutive interior edges after 0.1 Gyr. It leaves the bin count and oldest age fixed. The fit comparison shows the saved lookback edges when every continuity fit in a run uses the same grid.

</details>
