The user's contribution will be focused on overall research direction and methodology, yours is implementation.

## Reporting Ceridwen fits and clocks

Every fit result, in the viewer, paper, wiki and handoffs, uses the fields in
`.agents/skills/chronometer-checklist/reporting.md`. Read it before you report a fit or a clock.
It also has the commands of `scripts/clock_report.py`, the offline viewer.

- One block per arm. For a comparison give the common settings once, then the changes, matched IDs
  or count, and paired differences. In chat link the full block and give the result and the
  settings that changed.
- Take each setting from the fit, its pinned manifest or the sample definition. Leave unrecorded fields out.
- Show flags separately and keep the galaxies in the reported sample.

## Current project focus

- Ceridwen is the primary stellar-population model and inference path.
- Treat the Prospector, MilesPy, and Lick-index branches as inactive historical work.
  Do not extend or reactivate one unless the user requests it.

## Local resources

- Start at `wiki/index.md` for the maintained codebase map.
- Ceridwen papers and developer notes are in `ceridwen/`. `papers/README.md` maps the local research papers.
- LEGA-C release documentation and spectra are in `data/raw/legac_dr2/`.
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
  file named and stop. Keep the repo clean. Do not add speculative defensive guards to code; rely on
  documented data contracts unless an observed failure or test justifies the check.
- **Prefer established or existing libraries for standard operations.** `ceridwen`, `jax`, `blackjax`,
  `astropy`, `scipy`, `specutils`, and `spectres` already implement many. Confirm their behavior before
  replacing them with hand-written code.

## Repository and reproducibility conventions

- Immediately commit and push completed, conflict-free work to the current branch; do not wait for a separate push request.
- Use notebooks as the primary files for explanation, exploration, and presentation. Notebook markdown
  cells are terse bullet points, roughly ten words each, saying what an otherwise unclear line of code
  does. No fluff, or restating results or numbers.
- Keep raw data immutable. Produce processed data through documented scripts or functions.
- Put one-time download and bookkeeping utilities in `scripts/`, not notebooks.
- Use fixed and recorded random seeds for reference mock analyses.
- Add tests for equations, units, limiting cases, and numerical benchmarks.
- Prefer a smaller analysis that is understood, tested, and documented over a
  broad analysis whose assumptions have not been examined. E.g., get a small test case of 1 sample or
  10 samples working well before attempting to fit a full sample.

### Figures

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
- For connected spectral plots, keep the full wavelength grid and set excluded
  values to `NaN`; never plot `wavelength[mask]` as one connected line or band.

### Fits and GPUs

- Experiments: follow `.agents/skills/running-ceridwen-experiments/SKILL.md`. It holds the GPU services,
  their order and how to stop them. Default to a quick fit: configure, run, retrieve, validate local
  results, and report. Do not create experiment prose, separate analysis notebooks, extra figures, or
  wiki pages unless requested.
- Before another paid Ceridwen GPU benchmark, read `BENCHMARK_CHECK.md`.
- Modal runs on free credit only, in any workspace (Liu Hao, 2026-12-31: "you can use any workspace as long as you're
  spending credits and not being billed"; "all launchers should be updated live based on current workspace credits").
  This replaces the limits of 2026-11-23 ($70 in `initalincrease`, $14 in `liuhaoo3-14`). At each launch
  `experiment.py` reads the credit left in every workspace, takes one that covers the run at its longest, and
  refuses when none has an hour of it. It stops a run before its credit can be used up (`ModalRun.guard` and `watch`;
  the check itself is `~/code/defer-to-users/lora/modal_credits.py`). No per-run spend cap otherwise.
  Never add a payment method.
- Stop every Modal container, Colab runtime and Vast instance you start, and only your own.

## Wiki, results and meeting notes

`wiki/` is an agent-maintained guide for learning this codebase. Read `wiki/AGENTS.md` before you create or
change a wiki page, report a result there, write up a meeting, or read, discuss or change research priorities.

- No agent commentary on any wiki page.
- After substantive code, notebook, or data-flow changes, update affected wiki
  pages, `wiki/index.md`, and `wiki/log.md` without waiting for confirmation.
  Skip this for formatting-only changes, unchanged behavior, quick fits and per-run setting overrides.
- Research priorities: run `python3 scripts/sync_wiki_direction.py --read` first; never edit
  `wiki/research/direction.md` directly. Preserve user-assigned scores.
- Meeting notes: transcribe and lightly rephrase, add nothing, mark unclear handwriting.
