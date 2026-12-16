The user's contribution will be focused on overall research direction and methodology, yours is implementation.

## Reporting Ceridwen fits and clocks

Every fit result uses the fields below, in the viewer, paper, wiki and handoffs.
Use one block per arm. For a comparison give the common settings once, then
the changes, matched IDs or count, and paired differences. In chat link the
full block and give the result and the settings that changed.

- **Data and cuts** — survey, release, spectrum and catalogue, actual N and z range,
  parent sample, quality, S/N, resolution, mass and velocity-dispersion cuts,
  duplicate policy and the exact quiescence criteria with a source.
- **Wavelength control and masks** — read the retained pixels from the saved
  spectrum mask at each fitted redshift. Give actual rest-frame Å, whether
  endpoints or pixel sets match, and masks in the fitted range. Give the
  observed frame for telluric and sky masks. Omit requested bounds, unused
  masks and boilerplate warnings. Put each galaxy's values in the viewer.
- **Photometry and apertures** — bands used, catalogue, aperture, spectral
  rescaling, attenuation correction, error floors and calibration.
- **Age, SFH and priors** — age definition and statistic, SFH family, bin
  edges, bounds, priors, stellar grid, IMF, enrichment, abundances, dust,
  redshift, velocity dispersion, gas, free, fixed and marginalised terms.
- **Cosmology** — oldest bin and distance prescription, Planck18 age at
  the sample redshifts, any imposed age limit and its redshift dependence.
- **Sampler and provenance** — algorithm, live points, deletions, inner
  steps, evidence tolerance, actual iterations and stopping values, ESS,
  seeds, revisions and a link to the manifest and saved posteriors.
- **Clock and other posteriors** — T against z with uncertainties, slope
  estimator, Planck18 comparison and resampling unit. Show [Fe/H], [α/Fe],
  [C/Fe], [N/Fe], total metallicity with conversion, dispersion and dust.
  Compare like quantities with cited measurements and give the overlap.
- **Unusual behaviour** — give the ID, measurement and threshold, e.g.
  signed band residuals, subsolar total metallicity, prior boundaries,
  ages above the reference age, bad fits or sampling diagnostics. Show
  flags separately and keep the galaxies in the reported sample.

Run `ceridwen/.venv/bin/python scripts/clock_report.py RUN [RUN ...]`
for the offline `clock.html` viewer and age–redshift SVG. Use `--paper`
for the four survey samples. Add run paths after `--paper` to compare them
with those samples. Use `--paper --sdss-gradient` to recompute the separate
SDSS clock from matched spectral changes with a disjoint GAMA reference.
This step evaluates new stellar spectra for 501 galaxies on the CPU. Keep
its gradients separate from the regression of individual posterior ages.
Use `--paper results/gama-hunt-clock --arm sdssphot --joint-gradient`
for the joint clock from 439 SDSS and 165 GAMA spectra. The 62 SDSS
calibrators stay outside these groups. Report fixed and resampled recent
mass fractions separately, along with the wavelength coverage tests.
For the independent SDSS sample use `--paper --sdss-control` after
`python3 scripts/download_sdss_dr17.py --control`. The projected spectra
are saved in `sdss-control.h5` in the viewer directory. Keep the single
gradient of the 5,259 spectra separate from the catalogue ages of their
FIREFLY matches and the 501 previously fitted galaxies.
Add `--sdss-visits` after `python3 scripts/download_sdss_dr17.py --control-repeats`
for the same-galaxy test. Add `--sdss-random` after
`python3 scripts/download_sdss_dr17.py --random-control` to compare the
same redshift counts with random selection. Link groups by overlapping
imaging IDs when reporting the uncertainty of that difference.
Use `--paper --aaomega` after
`python3 scripts/download_gama_dr4.py --control` for the native GAMA spectra.
The GAMA Hunt selection uses SDSS spectra. Keep the instruments separate.
Use `--paper --legac-gradient` to compare the original 347 LEGA-C galaxies
with the extended selection. Report the dispersion matches, the S/N
matches and the apparent-flux controls together. These fits measure changes
in the spectra and provide no individual posterior ages.
For matched wavelength groups also report the slope
with one intercept per group and resample whole groups. Take each setting
from the fit, its pinned manifest or the sample definition. Leave unrecorded
fields out.

## Current project focus

- Ceridwen is the primary stellar-population model and inference path.
- Treat the Prospector, MilesPy, and Lick-index branches as inactive historical work.
- Do not extend or reactivate an inactive branch unless the user requests it.

## Local resources

- Start at `wiki/index.md` for the maintained codebase map.
- Ceridwen papers and developer notes are in `ceridwen/`.
- LEGA-C release documentation and spectra are in `data/raw/legac_dr2/`.
- `papers/README.md` maps the local research papers.
- Ceridwen fetches the published alpha-enhanced grid through `fetch_grid()`.
- PDFs and raw data can be ignored by Git. Use `find` when `rg --files` misses them.

## Instruction precedence

- Direct user requests override conflicting repository Markdown instructions.
- System, developer, safety, permission, and tool constraints still apply.

## Answering style

- **2–3 lines.** Answer the question asked, nothing adjacent to it.
- **Explanations should be in the tone of a casual conversation, not your default writing style**
- **The goal of explanations is to build a coherent mental model**
- Use plain-text equations in scientific and mathematical chat messages. Do not use rendered LaTeX.
- Use the `asd-ste100` skill whenever you explain a technical detail.
- **Look up every physical or astronomical fact; never state one from memory.**
  Line wavelengths, atomic ratios, catalogue definitions, survey properties,
  published values: check a primary source (paper, NIST or another standard
  database, survey documentation) and cite it. Applies to leads and workers.
- **The user sets research direction.** Implement requested work directly.
- Flag a major error in research direction, or something genuinely missed. Nothing else.
- Do not argue. State a disagreement once, briefly; if the user restates, proceed.
- **Create nothing that wasn't asked for.** No backups, scratch files, helper
  scripts, extra docs, or README entries unless explicitly requested. Edit the
  file named and stop. Keep the repo clean. Do not add speculative defensive guards to code; rely on documented data contracts unless an observed failure or test justifies the check.
  - **Prefer established or existing libraries for standard operations. Avoid recreating functions that already exist.
  E.g. ** `ceridwen`, `jax`, `blackjax`, `astropy`, `scipy`, `specutils`, and `spectres` already implement many standard operations. Confirm their behavior before replacing them with hand-written code.


## Repository and reproducibility conventions

- Immediately commit and push completed, conflict-free work to the current branch; do not wait for a separate push request.
- Use notebooks as the primary files for explanation,
  exploration, and presentation.
- Notebook markdown cells are terse bullet points, roughly ten words each,
  saying what an otherwise unclear line of code does. No fluff, or restating results or numbers.
- Use LaTeX for mathematical symbols and parameter names in figures.
- Every figure that shows a fit or its posterior is designed by the `designer`
  agent before any plotting code is written. The agent that owns the figure runs
  `Agent(subagent_type: "designer")` itself, sends the brief, and reports the
  2-3 previews upward for Liu Hao to pick. An overseer does not run the designer
  in its own chat session. Never design a fit figure inline.
  Prefer points or lines to bars; bars use too much of the figure for one number.
- Every spectrum figure shows observed vacuum wavelength on the bottom axis and
  rest-frame wavelength on the top axis. Every flux axis states a physical unit
  (for example µJy), never a bare scale such as "10^-29" or "cgs".
- Absorption-feature labels use fixed colours from `scripts/spectral_figures.py`
  and one legend to the right of each figure. Use `mark_absorption_features`
  and `spectral_tight_layout`; do not place feature names under the axis.
- Before adding any figure to `wiki/analyses/<slug>/` or a wiki note, open the rendered PNG at
  the wiki column's 900 px display width and check for overlapping labels, legends or ticks,
  text clipped at axes edges, and unreadable fonts. Fix and re-render until clean; for new
  figures, then screenshot the built wiki page.
- For connected spectral plots, keep the full wavelength grid and set excluded
  values to `NaN`; never plot `wavelength[mask]` as one connected line or band.
- Experiments: follow `.agents/skills/running-ceridwen-experiments/SKILL.md`.
  Default to a quick fit: configure, run, retrieve, validate local results, and report.
  Do not create experiment prose, separate analysis notebooks, extra figures, or wiki
  pages unless requested. Configuration, pinned source, seeds, manifests, and logs
  provide the run record. Documentation must not delay launch or result retrieval.
  Use `python3 scripts/experiment.py run <config.json> --gpu "<GPU type>"` for new fits.
- Before another paid Ceridwen GPU benchmark, read `BENCHMARK_CHECK.md`.
- A new `experiment.py` run uses Colab first (`scripts/colab.py`, `--backend colab`) while
  `colab --auth adc usage` shows compute units left, then Modal for the fits still pending
  (Liu Hao, 2026-11-11: "try and exhaust those before using modal credits?"). Stop every Colab
  runtime you start, and only your own: check `colab --auth adc sessions`, then `colab --auth adc stop -s <session>`.
- After Colab, `experiment.py` runs GPU fits on Modal (`scripts/modal_gpu.py`; CLI profiles `censusgalaxy`,
  `initalincrease`, `liuhaoo3-14`: a launch uses the first one whose billed cost for the month is below its threshold):
  the compact image pinned in `scripts/vast.py`, selected input uploads, and grids, compile caches and
  finished fits on Modal Volumes of each workspace. Preserve the image and backend recorded for resumed runs.
- GPU type: lowest cost per fit in `results/gpu-bench-modal-2026-10-14/REPORT.md` (A100-40GB;
  `--gpu A100` names the same card on Colab and Modal).
- No per-run spend cap. Monthly billed-cost limits per profile (Liu Hao, 2026-11-23: "it only bills my card
  once 100 in charges accumulates. to keep it safe keep the charges on both accounts under 70", then
  "initialincrease bills at 100, liuhaoo bills at 20"): under $70 in `initalincrease`, under $14 in
  `liuhaoo3-14` (70 % of $20, set by the lead), $0 in `censusgalaxy` (credits only). `experiment.py` refuses
  a launch, and stops a run, once a profile's billed cost is above its limit less 10 containers of the run's
  GPU for 17 minutes (`CHARGE_LIMIT_USD`, `charge_threshold` in `scripts/modal_gpu.py`).
  Never add a payment method.
- Stop every Modal container you start, and only your own apps: check `modal container list`, then
  `modal app stop -y <app id>`.
- The Vast path (`--backend vast`, `scripts/vast.py`) still exists; it is not the default.
- Keep raw data immutable. Produce processed data through documented scripts or
  functions.
- Put one-time download and bookkeeping utilities in `scripts/`, not notebooks.
- Use fixed and recorded random seeds for reference mock analyses.
- Add tests for equations, units, limiting cases, and numerical benchmarks.
- Prefer a smaller analysis that is understood, tested, and documented over a
  broad analysis whose assumptions have not been examined. E.g., get a small test case of 1 sample or 10 samples working well before attempting to fit a full sample.

## Codebase wiki

- No agent commentary on any wiki page, including research records, papers,
  guides and archived pages. Remove process narration, editorial advice,
  generic caveats, assessments and agent-role labels. Keep factual content,
  necessary technical explanations, concrete limitations, citations and the
  user's own reasoning. This applies to existing pages and future additions.
- `wiki/` is an agent-maintained guide for learning this codebase.
- Read `wiki/AGENTS.md` before creating or changing wiki pages.
- After substantive code, notebook, or data-flow changes, update affected wiki
  pages, `wiki/index.md`, and `wiki/log.md` without waiting for confirmation.
- Skip wiki updates for formatting-only changes or unchanged behavior.
- Quick fits and per-run setting overrides do not require wiki updates. The
  experiment skill defines completion through verified local results. Changes to
  shared model code or production defaults still require the affected reference updates.
- Human wiki pages use clean HTML with short, exact code excerpts and source locations; agent-facing memory may remain Markdown.

## Research result presentation

- Liu Hao is the research supervisor. Follow the result-reporting contract in
  `wiki/AGENTS.md` for every existing and future wiki result page.
- Every wiki page for an experiment fit shows the full spectrum-fit figure and the
  photometry-fit figure for each arm, before any summary table or corner plot.
- Show fits and relevant figures with short, factual captions. No agent source
  summaries, explanatory essays, process narration or agent-role labels.
- Keep research reasoning, originals, run metadata and evidence in a separate
  research-record view. Do not discard them or invent scientific interpretations.

## Research priorities

- Before reading or discussing direction or priorities, run `python3 scripts/sync_wiki_direction.py --read`.
  Save through `--save` with revision-checked JSON; never edit `direction.md` directly.
  Follow the field contract in `wiki/research/README.md`. Reconcile conflicts before retrying.
- Use a 1–10 priority scale in all future research roadmap guidance and discussion;
  10 is highest. Priority records research importance, separately from difficulty
  and dependencies.
- The canonical task list is the Roadmap section of `wiki/research/direction.md`.
  Use its current user-approved scores in discussion, plans and handoffs.
- Preserve user-assigned scores. Label agent-suggested scores as proposed and
  record them as canonical only after user acceptance. Leave unspecified tasks
  unscored; do not invent priorities or retroactively score existing work.
- Record explicit dependencies and difficulty separately. Do not infer that a
  high score removes a dependency or that an easy task must rank higher.
- Retain dated user amendments and original wording when priorities change.

## Meeting notes

- Transcribe and lightly rephrase meeting notes. Join fragments into complete
  sentences where the meaning is clear. Preserve questions, uncertainty and emphasis.
- Do not add commentary, explanations, interpretations, caveats or assessments.
  Do not narrate what the notes say or judge whether their claims are established.
- Use brief uncertainty markers for unclear handwriting; do not guess missing words.
- Keep the original handwriting and user clarifications accessible beside the
  cleaned notes. Apply this rule to existing and future meeting notes.
