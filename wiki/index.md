# Agent Note Index

Human entry point: `public/index.html`, served at `https://wiki.eclw.org/` — Home.
Pangolin protects the Astro wiki resource with SSO and forwards to TrueNAS
`172.16.12.1:8765`; configuration: `scripts/truenas-wiki/nginx.conf`.
Legacy `/wiki/` URLs redirect to the root routes.
Navigation: Home, Results, Literature, Meetings, Papers, Masking, Code & guides.
Home shows all priorities and planned/running work, with direction, questions and
amendments in the collapsed research record. `/wiki/roadmap/` is the Home alias.
Results: `/wiki/results/`, with saved visual reports and benchmarks first;
other experiment records and earlier analyses/boards remain accessible below.
Meetings: `/wiki/meetings/`. Papers: `/wiki/papers/`, including indexed local PDFs.
Code, notebooks and guides: `/wiki/code/`, followed by documentation and earlier history.
Every assumption and setting of the model on one page: `/wiki/model/`.
The optional `stellar_redshifts` map fixes the fit at absorption-line redshifts from `scripts/jwst_ito2026_spectra.py --stellar-redshifts` (see `notes/model.md`).
The same script can measure separate emission-line velocities and widths with `--gas-kinematics` for the strong-line test in `notes/model.md`.
The median spectral noise floor uses the same flux as the likelihood (see `notes/model.md`, `spectrum/noise_floor_q50`).
The optional list of free emission fluxes in `emission_line_subset` is separate from the line mask (see `notes/model.md` and `notes/spectral-masks.md`).
The MIST grid support check and the rates in each time bin are in `scripts/per_galaxy_diagnostics.py` (see `notes/model.md` and `notes/notebook-map.md`).
Intrinsic optical light-weighted ages and iron abundances use `optical_light_draws` in the same module (see `notes/notebook-map.md`).
The measured age gradient and its prediction for a trial cosmology use the same redshifts (`src/chronometer.py`, `notes/notebook-map.md`).
The viewer compares fixed-grid age gradients with the two flat dark energy models in the paper, including within matched wavelength groups.
The covariance of the ages and the systematic error of a clock are in `scripts/clock_covariance.py` (see `notes/notebook-map.md`).
The offline fit viewer compares fitted wavelengths, fluxes, errors and photometry. It measures slopes within matched wavelength groups. Bookmarks retain the selected runs and section (`scripts/clock_report.py`, `notes/notebook-map.md`).
The viewer separates all mass formed in the last 2 Gyr from the share assigned to an additional constant rate.
The galaxy view gives the half-mass age and the 20–80% and 10–90% formation intervals. The JWST comparisons use the interval defined in each paper and flag time bins that exclude the published central values.
It checks how much mass falls in bins entirely beyond the maximum age of a flat universe at the reference matter density.
Age recovery compares the observed slopes with a known change in the simulated ages at three likelihood weights. The wide fixed-grid samples use the same hosts in both simulations.
The Apertures section compares the same ages at fixed fibre fraction, angular radius or physical radius. It resamples whole SDSS plates. The differential clock can also hold fibre fraction and dispersion fixed within each wavelength cell.
Including the GAMA `sdssphot` arm in the paper view shows separate and joint slopes before and after changing the GAMA photometry to SDSS and WISE.
`read_repeat_fnu` converts a second SDSS exposure to the flux and error units of the primary fit (`scripts/sdss_spectra.py`, `notes/notebook-map.md`).
The differential clock measures changes in the 501 SDSS spectra with a reference population drawn from 185 other galaxies in GAMA (`--paper --sdss-gradient`). Both dispersion treatments and all three expansion histories use the same redshift groups.
The independent SDSS selection (`scripts/download_sdss_dr17.py --control`) excludes every imaging ID from the previous SDSS selections and the GAMA matches.
`--random-control` uses the same pool and count per redshift bin. It ranks each unique imaging ID by a seeded hash in place of signal-to-noise.
Add `--sdss-random` to `--paper --sdss-control` to compare both selections, resampling groups linked by shared galaxies together.
`--control-imaging` records position and flux matches for spectra with different matches or an r fibre to model flux ratio above one. The viewer lists the two IDs and the change in slope on omitting their groups.
`scripts/download_gama_dr4.py --control` retrieves native AAOmega spectra with the same dispersion and redshift limits as the independent SDSS sample.
`clock_report.py --paper --aaomega` fits the native GAMA gradient with a change of continuum at the spectrograph join and keeps the two GAMA selections separate.
`--paper --legac-gradient` compares LEGA-C spectra matched on dispersion alone and on dispersion and S/N. The viewer includes the original 347 galaxies and an extended set using the same passive cuts.
The repeat table fits the change in age per dex of S/N on the wavelengths shared by both observations of a galaxy. It links slit masks before resampling.
The LEGA-C reference tests use the same 529 spectra for each reference. The recovery rows exchange the input and fitted populations at fixed redshifts.
The wavelength checks omit shared cells around Hδ and Hγ, Hβ, the three together, or Fe4383 and Mg b. Each change uses the same continuum, emission fit and resampling draws.
The JWST continuity fits give a second age estimate using all nested weights. Comparisons keep per-target gas velocities and the manifest of each original fit.
The option `--control-populations` matches those spectra to FIREFLY by plate, MJD and fibre.
The option `--control-repeats` keeps the repeat spectra apart from the primary observations.
`control_visits` fixes the redshift and velocity dispersion to the primary observation of each galaxy. Observations on a common plate stay together in resamples.
Add `--sdss-visits` to `--paper --sdss-control` for the same-galaxy test and a searchable visit table.
The independent spectral estimate (`clock_report.py --paper --sdss-control`) uses no age from the test galaxies. The viewer lists the wavelengths retained for each spectrum.
`nonlinear_spectral_gradient` in `src/chronometer.py` compares spectra computed at trial burst ages. See `notes/notebook-map.md` for the projection, time curves and limits on abundance gradients.
The joint spectral clock (`--joint-gradient`) uses the primary spectra of SDSS repeat galaxies for calibration. It measures changes in the remaining SDSS and GAMA spectra on rest-frame cells shared within each group.
The [notebook map](notes/notebook-map.md) gives the group sums used to resample the spectra in batches.
The paper view starts with the same 347 LEGA-C galaxies on the two original age grids, followed by the wide-window test.
The original SDSS 50 and the independent SDSS correction sample use separate selection records.
For fixed bins the viewer separates the age slope from changes in the oldest mass fraction and changes in the mean age of the remaining stars.
SDSS and GAMA reports compare α enhancement to the low-redshift relations of Álvarez et al. (2025). A spectral feature entirely inside a telluric or sky mask adds no exclusion.
The notebook map also describes how to compare LEGA-C observations of the same galaxy and pair different galaxies at similar redshift across a coverage threshold.
The same viewer accepts arm filters between run paths and compares both clocks on their shared galaxies before showing the full samples.
For SDSS and GAMA spectra it matches the FIREFLY and Gallazzi catalogues by plate, MJD and fibre.
For early LEGA-C DR2 fits it reads the original abundance coordinate and prior strings.
The same module checks whether the time bins can contain a short burst at a given mean age (`mass_interval_age_limit_gyr`).
At a given half-mass age, `minimum_central_duration_gyr` gives the shortest time to form the middle 60% of the mass.
The optional `sfh_recent_edges_gyr` setting moves interior edges after 0.1 Gyr while keeping the number of rates fixed.
The paired wavelength test estimates a log age response to fitted iron and projects the test ages to a reference abundance (`notes/notebook-map.md`).
The spectral correction divides flux and error by a factor measured on independent spectra (`src/chronometer.py`, `notes/notebook-map.md`).
The likelihood calculation in `src/chronometer.py` separates changes in posterior mean age by wavelength interval (`notes/notebook-map.md`).
The differential fit uses the spectral responses of rectangular bursts to measure the age gradient of a sample (`notes/notebook-map.md`).
An optional eighth response separates changes of the recent mass fraction from changes of the main burst age.
The single-population profile fits the spectrum of each object with a free continuum and non-negative emission (`notes/notebook-map.md`).
Its optional wavelength breaks and fixed carbon and nitrogen test use the same spectral grid.
The profile can also fix individual abundances to the input composition of a simulation.
With `recent=True` the profile includes a second component and reports the age of the combined population.
The spectral diagnostics use independent velocity broadening when a mock and its fit share the input spectrum.
The paired wavelength test uses identical rest-frame cells within each redshift pair and one intercept per pair (`notes/notebook-map.md`).
The spectral gradient can also remove a separate wavelength-dependent offset for each pair.
The fit notebook can replace the continuity prior with a delayed exponential through `sfh_delayed_tau_max_gyr` (see `notes/model.md`).
The optional `sfh_recent_log10_fraction` adds a constant rate between 6.3 and 2000 Myr to that model (see `notes/model.md`).
For abundance controls the notebook can set a truncated Gaussian prior per element using `abundance_normals` (see `notes/model.md`).
Default calibration polynomial: order = fitted rest-frame range / 100 Å, per galaxy (2026-12-26); it includes `a_0` (prior width 0.3; shape widths 0.1); no sampled `spectrum_scaling` (2026-09-22).
Source: `notes/model.md`. Contract: `research/model-page-spec.md`.
Check against `notebooks/ceridwen_integrated_photometry_spectra.ipynb` when defaults change.
The 30 Sep 2026 production defaults in `notebooks/ceridwen_integrated_photometry_spectra.ipynb` use the nebular grid, line marginalisation, fixed catalogue redshift, the \(\pm1500\ \mathrm{km\,s^{-1}}\) Ca mask, unmasked oxygen lines, metallicity evolution, `zh_beta_unit` \(\mathrm{Uniform}(0,1)\), and `diffuse_Ebump` \(\mathrm{Uniform}(0,6)\).
10 Oct 2026 merge: `729fba6` (upstream `cc8ac9d`, version 1.0.12, speedups `2d5edc9`); `d7c0536` adds comments only; `logzsol` replaces `Z`. Since 11 Oct 2026 (decision 3), production reads ceridwen's filter library: spectrum bitwise unchanged; photometry changes, |ΔlnL| ≤ 6.3e-3. Report `results/ceridwen-upstream-merge-2026-10-10/REPORT.md`, ledger `results/ceridwen-upstream-merge-2026-10-10/LEDGER.md`.
8 Nov 2026 pin: `a0b1f6e`, branch `upstream-merge-1.0.15` (upstream `c3e7437`, version 1.0.15, merged into `d61175d`); `CSPBasis_afe` keeps `wavelength_support` on by default. RTX 5090 check: `results/bench-5090-float32-2026-11-06/`.
Legacy workflow routes: `/wiki/questions/` and `/wiki/experiments/`.
Result pages show fits and captions; full records live at `/wiki/e/<id>/record/`.
Governing presentation rules: `wiki/AGENTS.md`, All pages and Result reporting.
Scientific notation uses rendered LaTeX on every maintained page. See
`wiki/AGENTS.md`, Rendered scientific notation; `assets/math.js` and `math.css`
use locally served KaTeX, including for tables and dynamically inserted captions.
No agent commentary anywhere, including research records and earlier notes.
Retain factual content, technical explanations, concrete limitations and originals.
Research contract and templates: `research/README.md`, `research/templates/`.
User direction: `research/direction.md`, with optional light edits and retained originals.
Direction saves: `direction.py`; source synchronization: `scripts/sync_wiki_direction.py`.
Run its `--read` command before reading direction or priorities; `--save` retains dated revisions.
Home provides Edit research direction, Add direction entry, per-priority Edit beside Source,
and Add priority. Inline forms use Save/Cancel, Unscored or 1–10 scores, difficulty and dependencies.
Research priorities: Home and `/wiki/roadmap/`, from the single
Roadmap task list in `research/direction.md`. Priorities use 1–10, with 10 highest;
difficulty and dependencies remain separate. Unspecified work stays unscored.
The GAMA selection with SDSS spectra has alternative photometry from SDSS, the preferred GAMA tile and GALEX. See `notes/overview.md`, `scripts/download_gama_dr4.py --hunt` and `scripts/gama_spectra.py`.
Meeting: `notes/meeting-2026-09-15-mj-park-sandro.md` — corrected meeting notes,
original transcription and PDF, linked from Home and Meetings. Transcribe and
lightly rephrase only; never add commentary. Standing rule: `wiki/AGENTS.md`.
Meeting: `notes/meeting-2026-09-17-student-group.md` — student group meeting: questions after the updates and points raised, with the original transcription and handwriting.
Meeting: `notes/meeting-2026-09-17-jonah-powley.md` — Jonah Powley on Prospector fits of quiescent galaxies: SFH prior, abundances, dust and infrared, his setup, with the original transcription and handwriting.
Meeting: `notes/meeting-2026-11-20-sandro.md` — meeting with Sandro: mergers and \(f_{\text{ex-situ}}\), velocity-dispersion cut, SDSS/GAMA/VANDELS/DJA surveys, SFH bins and SFMS prior, key paper figures, with original handwriting and clarifications.
Check-ins: `checkins.py` — `research/checkins/<date>.md` → `/checkins/<date>/`; listed on Meetings and in search.
Meeting: `research/checkins/2026-09-21.md` — Liu Hao’s Done and Questions items.
Meeting: `research/checkins/2026-11-20.md` — check-in with Sandro: \(H(z_\mathrm{eff})\), fake galaxies, systematics, mass assembly by \(M_\star\), \([\alpha/\mathrm{Fe}]\) against \(M_\star\) and \(\sigma_\star\), progenitor bias, \(\log\sigma_\star\) term.
Fit settings: `wiki/fit_settings.py` — build-time SETTINGS and PRIORS rendering; standard library only; used by check-in settings items.
Research source records: `research/questions/` and `research/experiments/`.
Priority detail pages: `/wiki/p/<id>/`, with independent resolution buttons and dated history.
`activity.py` stores immutable note revisions, ink and status events in `research/activity/`.
`assets/activity.js` and `assets/activity.css` provide writing sheets and figure markup.
Pencil writing uses scribble-to-erase and continuous finger scrolling.
The full-screen notebook hides options until opened; Done saves before closing.
Ink rendering caches finished strokes and batches incoming samples per display frame.
Browser drafts use IndexedDB; saved originals remain on the Mac across rebuilds.
Chat updates use the same `activity.save` contract in `research/README.md`.
Original analyses: `notes/*.md`, with links to their structured research entries.
Earlier experiment boards remain at `/wiki/themes/`; source notes at `/wiki/earlier/`.
Build with `python3 wiki/build.py`. Existing reasoning is not reconstructed.

## Research questions

- `research/questions/q-fitting-choices.md` — calibration, priors, masks and nuisance parameters
- `research/questions/q-ifu-surveys.md` — fitting spectra and photometry for SDSS/MaNGA (spelling uncertain); priority-7 roadmap task
- `research/questions/q-metallicity-evolution.md` — simple parametric metallicity evolution model; priority-7 roadmap task
- `research/questions/q-mock-recovery.md` — mock recovery, including the planned quiescent injection
- `research/questions/q-cosmos-photometry.md` — COSMOS 2020/2025 photometry in place of COSMOS2015; priority-10 roadmap task
- `research/questions/q-dust-index-railing.md` — Conroy dust index at its lower bound and weak UV; linked to Sandro's dust checks
- `research/questions/q-emission-lines.md` — model, mask or ignore emission lines; evidence for the priority-9 roadmap task
- `research/questions/q-afe-mgb-weighting.md` — abundance evidence and parked carbon-mask refits; priority 10
- `research/questions/q-afe-age-chronometer.md` — low \([\alpha/\mathrm{Fe}]\), Mg b and the chronometer age slope: LEGA-C DR3 window slopes (plain, C/N free, carbon mask) and the mock chronometer, figures from `scripts/plot_afe_age_chronometer.py`; DR2 window results of 10–11 Nov 2026 collapsed
- `research/questions/q-progenitor-bias.md` — progenitor bias in the chronometer slope; quenching-time cut from the fitted SFHs, tests in progress
- `research/questions/q-sigma-term.md` — the \(\log\sigma_\star\) term in the chronometer line: what it is, why it lowers \(H\), binning comparison, overfitting checks
- `research/questions/q-spectral-range.md` — rest-frame spectral range and age slopes across LEGA-C and SDSS fits; links the seven 2026-11-24 experiment records
- `research/questions/q-external-validation.md` — fit outputs against independent literature measurements
- `research/questions/q-sample-selection.md` — DR2 inputs and inferred quiescence
- `research/questions/q-population-results.md` — both DR2 runs, population relations and residuals
- `research/questions/q-compute.md` — repeatability, GPU campaigns and numerical comparisons

- `research/experiments/e-quiescent-mock.md` — approved intrinsic truth and physical explanation; 1%, 5%, and 10% noise cases planned, observing setup undecided
- `research/experiments/e-afe-fixed-zero.md` — old-MIST MILES control grid and afe fixed at 0.0; planned M1_210210 comparison
- `research/experiments/e-nebular-grid.md` — M1_210210 nebular grid, free line fluxes and Ca II H/K mask; three arms against `wide`
- `research/experiments/e-mask-all-ca.md` — Planned M1_210210 comparison adding Ca I 4227.92 Å masking to Ca II H and K masking.
- `research/experiments/e-zevo.md` — M1_210210 metallicity evolution on the production-defaults base; `neb_eline_ca_nohe_zevo` against `neb_eline_ca_nohe`
- `research/experiments/e-quiescent-speedups.md` — Ten-galaxy production-defaults fits on the combined speedups; seed 20260832
- `research/experiments/e-ceridwen-upstream-merge.md` — Ceridwen upstream merge: CPU equivalence, speed and ten-galaxy GPU check; ceridwen `729fba6`
- `research/experiments/e-dr2-refit.md` — DR2 quiescent refit on October production defaults; 135 of 180 fitted
- `research/experiments/e-sfh-grid-prior.md` — how much of the fitted age the SFH bins and prior set: SDSS and LEGA-C bin tests, age against [Fe/H]
- `research/experiments/e-sdss-wide-range.md` — SDSS 50 on rest 3604–7079 Å and 15 Gyr SFH bins; ages above the Universe age; oldest per redshift bin
- `research/experiments/e-sdss-nad-mask.md` — SDSS 50 with Na D masked: ages 1.09 Gyr younger, slope −10.0 ± 2.9
- `research/experiments/e-sdss-sample-checks.md` — SDSS 50: velocity dispersion, mass, recent star formation, S/N and fibre coverage against the age slope
- `research/experiments/e-legac-15gyr-grid.md` — LEGA-C 60 on 15 Gyr SFH bins, the 4000 Å break, sampler steps and fake galaxies
- `research/experiments/e-legac-full-range.md` — LEGA-C 36 on the full spectrum and on 10 Gyr SFH bins
- `research/experiments/e-park2025-model-limits.md` — Park et al. 2025 model limits: line list tuned from 4728 Å, lockstep α, no free Na

The 28 existing experiment entries cover all 11 analysis notes and all current
and archived Ceridwen result groups. `source_notes` provides backlinks;
`related_questions` shares one experiment across questions. `result_groups`
records coverage without moving evidence. Figure captions flag material
comparison issues; factual configurations and unit limitations remain in the record. Recorded status does not imply user review.

## Single-fit accuracy

- `notes/calibration-order.md` — Calibration polynomial order (2026-09-15)
- `notes/dr2-new-defaults.md` — DR2 quiescent refit with the new production defaults (2026-09-07)
- `notes/redshift-sigma-wiggle.md` — Free redshift and velocity dispersion in the DR2 fit (2026-09-06)
- `notes/fit-accuracy-knobs.md` — Fit-accuracy knobs after the calibration polynomial (2026-09-06)
- `notes/calibration-polynomial-dr2.md` — Calibration polynomial in the DR2 pipeline (2026-09-05 · t_ab2b8a0b)
- `notes/absorption-line-mask.md` — Absorption-line pixel mask (2026-09-02 · t_8f62974f)

## Masking

- `notes/jwst-image-masking.md` — handwritten JWST image-masking workflow, observing context, and seven-page transcription (2026-09-14)
- `notes/spectral-masks.md` — Chronometer wavelength masks and the LEGA-C pixel quality test
- `/wiki/masking/` — dedicated image-masking category, linked from the sidebar

## Sample and data
- `../notebooks/ceridwen_diagnostic_test_set.ipynb` — Six additional DR2 diagnostic targets, catalogue measurements, raw spectra and saved-result links (2026-09-22)
- `notes/data-pipeline.md` — Data pipeline; LEGA-C DR2 and DR3 catalogues (2026-09-09, DR3 2026-11-11 · old: _old/codebase/data-pipeline.html)
- `notes/cosmos-photometry-refit.md` — M1_210210 refit with COSMOS2020 Classic and COSMOS2025 photometry (2026-09-21)
- `notes/cosmos-photometry-comparison.md` — COSMOS2020 and COSMOS2025 photometry against COSMOS2015; model-flux columns and corrections (2026-09-24)
- `notes/sfms-quiescent.md` — Quiescent sample on the star-forming sequence (2026-09-07)
- `notes/dr2-refit-sample.md` — DR2 quiescent refit, October defaults (2026-10-13)
- `notes/dr2-quiescent-sample.md` — DR2 quiescent sample (2026-09-03 · t_d0d3a321)

## Population results

- `notes/stacked-chi2-and-median-pull.md` — Stacked χ², five stacking recipes and the per-feature pull (2026-09-10 · t_6417df23); includes the M11_216899 and M12_184916 spike spectra.
- `notes/per-galaxy-diagnostics-gallery.md` — Per-galaxy fit diagnostics, gallery (2026-09-05 · t_8a78968d)
- `notes/per-galaxy-fit-diagnostics.md` — Per-galaxy fit diagnostics (2026-09-05 · t_8a78968d)
- `notes/ceridwen-results.md` — Ceridwen common results board (2026-09-04 · t_44b5da5c)
- `notes/chronometer-notebook-figures.md` — Chronometer notebook figures (2026-08-20 · status: obsolete · obsolete · obsolete)

## Compute

- `research/experiments/e-gpu-price-benchmark.md` — GPU likelihood price matrix and 5090 batch diagnostic (2026-09-23; six of ten hosts measured)
- `research/experiments/e-modal-gpu-benchmark.md` — Modal GPU sampling speed and cost per fit across 11 cards (2026-10-14)
- `notes/calibration-speedup.md` — Calibration polynomial speed-up (2026-09-15)
- `notes/m1-210210-reference.md` — M1_210210 reference fit (2026-09-17)
- `notes/no-emission-mask.md` — M1_210210 without the emission-line mask (2026-09-21)
- `notes/emission-line-marginalisation.md` — M1_210210 emission-line marginalisation off/on (2026-09-23)
- `notes/birth-cloud-dust.md` — M1_210210 with birth-cloud dust and with the dust index down to -3 (2026-09-24)
- `notes/m1-210210-kcbump.md` — M1_210210 with a free dust bump and with the dust index down to -3 (2026-09-29)
- `notes/speedups-follow-ups.md` — Rejected speedup options (2026-10-01)
- `notes/ceridwen-checkpoint-spectrum-evolution.md` — Ceridwen checkpoint spectrum evolution (2026-09-04 · t_ed2b739d)
- `notes/vast-ai-gpu-workflow.md` — Vast.ai GPU workflow, benchmarks and experiments, shared compact image default, selected-input uploads, validated retrieval, fresh fits 4 per A100, interruptible rentals first for experiments (2026-12-21 · t_d2b3037a)
- `notes/gpu-benchmark-2026-09-23-failures.md` — GPU benchmark 2026-09-23: failures and fixes (2026-09-23)
- `notes/modal-gpu-workflow.md` — Modal GPU workflow (2026-08-28 · old: _old/guides/modal-gpu-workflow.html · obsolete)

## Model and code reference

- `notes/default-fit-parameters.md` — Current default model (2026-09-15 · obsolete, superseded by `notes/model.md`)
- `notes/notebook-map.md` — Notebook map (2026-09-09 · old: _old/notebooks/notebook-map.html)
- `notes/ceridwen-observations-model.md` — Ceridwen: observations and SedModel (2026-09-06 · old: _old/codebase/ceridwen-observations-model.html)
- `notes/ceridwen-likelihood-sampling.md` — Ceridwen: likelihood and sampling (2026-09-06 · old: _old/codebase/ceridwen-likelihood-sampling.html)
- `notes/overview.md` — Ceridwen project overview (2026-09-01 · old: _old/overview.html)
- `notes/active-codebase-map.md` — Active Ceridwen codebase map (2026-09-01 · old: _old/codebase/active-codebase-map.html)
- `notes/ceridwen-ssp-csp.md` — Ceridwen: SSP grids to composite spectra (2026-08-30 · old: _old/codebase/ceridwen-ssp-csp.html)
- `notes/tests-as-documentation.md` — Tests as documentation (2026-08-25 · old: _old/codebase/tests-as-documentation.html)
- `notes/reading-order.md` — Reading order (2026-08-25 · old: _old/guides/reading-order.html · superseded by `overview`)
- `notes/python-patterns.md` — Python patterns (2026-08-25 · old: _old/guides/python-patterns.html)
- `notes/project-modules.md` — Project support modules (2026-08-25 · old: _old/codebase/project-modules.html · superseded by `active-codebase-map`)
- `notes/project-map.md` — Project map (2026-08-25 · old: _old/codebase/project-map.html · superseded by `active-codebase-map`)
- `notes/ceridwen-architecture.md` — Ceridwen architecture (2026-08-25 · old: _old/codebase/ceridwen-architecture.html)

## Background reading

- `notes/papers-update-2025-2026.md` — Papers: 2025–2026 update: 24 arXiv abstracts on fitting codes and stellar models, LEGA-C and z~0.7 quiescent galaxies, JWST quiescent galaxies at z>1, cosmic chronometers (2026-11-07 · job: t_73af2ef9)
- `notes/weak-emission-quiescent.md` — Weak emission in quiescent galaxies: incidence, power source, H-beta infill, z 0.6-0.9, and the DR2 emission selection and mask (2026-09-21 · record: e-weak-emission-literature)
- `notes/external-comparison-samples.md` — External comparison samples: local, direct-measurement and z~0.7 literature to check fit outputs against (2026-09-21 · question: q-external-validation)
- `notes/sfh-continuity-prior-variants.md` — SFH continuity prior and its variants (2026-09-21 · question: q-rising-continuity-prior)
- `notes/papers-spectral-fitting.md` — Papers: stellar-population fitting (2026-08-25 · source: papers/spectral fitting/README.md)
- `notes/papers-cosmic-chronometers.md` — Papers: cosmic chronometers (2026-08-25 · source: papers/README.md)
- `notes/model.md` — Model assumptions, NIRSpec resolution, fixed and free redshifts, LEGA-C literature values and Jonah Powley's Prospector priors. See `research/model-page-spec.md`.
- `notes/papers-quiescent-parameters.md` — Literature values (2026-09-17 · obsolete, superseded by `notes/model.md`)

## Log

- `notes/wiki-log.md` — Wiki log (2026-09-04 · status: obsolete · obsolete)

## Result presentation

- `research_figures.py` validates and renders explicit figure references.
- `research.py` renders visual reports separately from full research records.
- `Figures` maps saved images or notebook outputs to a target, arm and view.
- Generated notebook images live only under `public/research-images/`.
- Fits open first. Target selection stays fixed across SFH and posterior views.
- All 28 result pages retain their existing URLs and underlying records.

Absorption-feature plotting default: `scripts/spectral_figures.py` assigns fixed
colours and one right-side legend. Finish marked figures with
`spectral_tight_layout`; see `notes/notebook-map.md`.

Sampler progress default: fit notebooks write one JSON line per iteration to
`ns_progress.jsonl` in the result folder and keep it out of the cell output.
`scripts/relabel_executed_figures.py` redraws labelled spectrum figures in
existing executed notebooks from stored arrays; see `notes/notebook-map.md`.

Photometry UV supplement: `notes/cosmos-photometry-comparison.md` — `cosmos2025_uv` adds Classic GALEX NUV and CFHT u.

Independent dust bump: `notes/model.md` — the existing Noll law samples slope and bump independently.

Birth-cloud dust: enabled by default in the production notebook (24 Sep 2026); `notes/model.md`.

SFH bins: Prospector continuity bins (14) by default in the production notebook (24 Sep 2026); `notes/model.md`.

Wiki prose check: `scripts/wiki_prose_check.py` — Jev checks conciseness, plain English and natural phrasing in staged passages.

C/N responses: `notes/model.md`, `notes/ceridwen-ssp-csp.md` — alf transfer at observed resolution, on by default since 29 Nov 2026; fixed SFH basis retained.

Synthetic observations: `notes/model.md` — optional NPZ inputs on the recorded target grids; generated by `scripts/generate_cn_mocks.py`.
