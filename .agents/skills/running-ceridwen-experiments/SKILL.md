---
name: running-ceridwen-experiments
description: Configure and run Ceridwen fits on Colab while compute units remain, then Modal (the default order), or on Vast.ai; retrieve results and verify local artifacts. Add analysis or wiki reports only when requested.
---

# Run one Ceridwen experiment

Follow [Reporting Ceridwen fits and clocks](../chronometer-checklist/reporting.md).
Check the local `clock.html` and age–redshift SVG after retrieval. To compare
several runs, use `ceridwen/.venv/bin/python scripts/clock_report.py RUN1 RUN2`.

## Rules for the GPU services

- A new `experiment.py` run uses Colab first (`scripts/colab.py`, `--backend colab`) while
  `colab --auth adc usage` shows compute units left, then Modal for the fits still pending
  (Liu Hao, 2026-11-11: "try and exhaust those before using modal credits?"). Stop every Colab
  runtime you start, and only your own: check `colab --auth adc sessions`, then `colab --auth adc stop -s <session>`.
- After Colab, `experiment.py` runs GPU fits on Modal (`scripts/modal_gpu.py`; each launch
  takes a workspace whose free credit, read at that moment, covers the run):
  the compact image pinned in `scripts/vast.py`, selected input uploads, and grids, compile caches and
  finished fits on Modal Volumes of each workspace. Preserve the image and backend recorded for resumed runs.
- GPU type: lowest cost per fit in `results/gpu-bench-modal-2026-10-14/REPORT.md` (A100-40GB;
  `--gpu A100` names the same card on Colab and Modal).
- Stop every Modal container you start, and only your own apps: check `modal container list`, then
  `modal app stop -y <app id>`.
- The Vast path (`--backend vast`, `scripts/vast.py`) still exists; it is not the default.

## Workflow update: Modal is the default

Liu Hao, 2026-10-14: "switch gpus to initalincrease@gmail.com on modal instead of vast".
`scripts/experiment.py run` now runs fits on Modal (`scripts/modal_gpu.py`;
read "Modal credit ends during a run").
The spend limits are in `AGENTS.md`. The other Modal rules are in "Rules for the GPU services".
Liu Hao, 2026-10-25: "don't discard vast, just note that the workflow is updated".
The Vast steps stay in this skill. Use them with `--backend vast`. A resumed run
keeps the backend that its manifest records.

## Workflow update: Colab first, then Modal

Liu Hao, 2026-11-11: "google colab pro has a100 gpu access, although i don't know what the
amounts are there. try and exhaust those before using modal credits? i believe i'm signed
into google colab cli. so i guess add colab as another experiment infrastructure part and set
up or modify new/existing skills to take this into account".

The commands are from the runs of 2026-11-13 in `results/colab-backend-2026-11-11/`.

1. **Read the compute units.**
   ```bash
   colab --auth adc usage
   ```
   `Current balance` is the number of units that are left. `Usage rate` is the units per
   hour of the runtimes that operate now. On 2026-11-13 the balance was 200.00 units. One
   A100 runtime used 6.73 units each hour. The balance shows the units used some minutes late.
   If the command finds no Google credentials, Liu Hao must sign in. This command signed in
   on 2026-11-13:
   ```bash
   gcloud auth application-default login --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
   ```
2. **Run.** Without `--backend`, a new run uses Colab when the balance is more than 0 and
   `--gpu` is a Colab GPU: T4, L4, G4, H100 or A100. `A100-40GB` is A100. Otherwise the
   run uses Modal. This command did the 4-fit run:
   ```bash
   python3 scripts/experiment.py run results/colab-backend-2026-11-11/resume/experiment.json \
     --gpu A100 --backend colab --revision 33a06784d --wait-minutes 30 \
     --output results/colab-backend-2026-11-11/resume/run
   ```
   The runner starts the runtime `ceridwen-<6 characters>-<attempt number>`. It puts these
   items on the runtime: the files of the image pinned in `scripts/vast.py`, the pinned
   source, the selected inputs and the grids. Then it runs `scripts/bootstrap_vast_ai.sh`
   and one fit at a time. It gets and validates each fit when the fit ends. The results are
   in `run/fits/<arm>/<object>-<target>/`. The stage logs are
   `run/colab-<attempt number>-<stage>.log`. At the end, the runner stops the runtime. On
   2026-11-13 the setup took 3–9 minutes. The fit stage took 146–177 s for each fit.
3. **No free GPU.** When Colab has no free GPU of the type, it refuses the runtime with
   `Service Unavailable`. The log then shows `no free Colab A100; next request in 60 s`.
   `--wait-minutes` sets the time that the runner tries again. On 2026-11-13 the wait was
   1–4 minutes.
4. **Colab stops, Modal continues.** On 2026-11-13 this command started a 2-fit run
   without `--backend`:
   ```bash
   python3 scripts/experiment.py run results/colab-backend-2026-11-11/handover/experiment.json \
     --gpu A100 --revision 33a06784d --wait-minutes 30 \
     --output results/colab-backend-2026-11-11/handover/run
   ```
   The log showed `Colab compute units: 194.46; backend colab`. Colab fitted M1_210210.
   The driver got SIGTERM during fit 2. Then the same command ran with
   `GOOGLE_APPLICATION_CREDENTIALS=/nonexistent/adc.json`, so `colab usage` could not read
   the units. The log showed `Colab stopped with cells pending; 1 cell(s) continue on Modal
   A100-40GB`. Modal fitted M3_117694 in `liuhaoo3-14` for $0.107, in the same `--output`.
   The manifest keeps the Colab attempts in `colab`.
5. **Resume.** Repeat the same command. On 2026-11-13 the driver got SIGTERM during fit 2
   of 4. It stopped the runtime in 6 s. The same command then fitted only the 3 missing fits.
6. **Stop your runtimes.** Do this after each run. Stop only the sessions that you started:
   ```bash
   colab --auth adc sessions
   colab --auth adc stop -s <session>
   ```

## Default scope: fit and retrieve

A request to run or try a fit means configure, run, retrieve, validate, and report.
Prioritise a working fit and reliable local results. Do not create an experiment
write-up, separate analysis notebook, extra plots, wiki page, or prose-review task
unless the user requests that deliverable. Existing notebook plots still run.
Do not delay launch or retrieval for documentation or a documentation-only commit.

Read `AGENTS.md`. For a quick fit, the configuration, pinned source, seed, manifest,
stage logs, and result files are the reproducibility record. Keep only a short
Beads status with the output path and any blocker. Read `wiki/research/README.md`
only if research records or wiki publication are part of the request.

New runs on Colab, Modal and Vast use the compact dependency image pinned in `scripts/vast.py`
(on Colab, its files), selected input files, and cached grids. Do not replace it with a generic CUDA image.
Use `--image` only for an explicitly requested override. Saved runs keep their image.

## Production defaults

The production defaults are `SETTINGS` and `PRIORS` in
`notebooks/ceridwen_integrated_photometry_spectra.ipynb`. An `experiment.json` that
omits a key runs with the notebook value. `python3 scripts/ceridwen_state.py` prints
each value with the records that tested it (skill `checking-ceridwen-state`).

Liu Hao, 2026-09-30, on the nebular grid with line marginalisation and the Ca II K,
Ca II H and Ca I mask: "this seems like a good default". On [O II], Hβ and [O III]:
"keep o unmasked as default is fine". On `diffuse_Ebump`: "for bump, keep prior (0, 6)".
On metallicity evolution: "the metallicity-evolution slope (ZH beta, the zevo arm of
wiki/research/experiments/e-dust-bump.md) should be part of the production default".
On this section: "make sure all the defaults are well saved in apporpriate skillsl, wiki etc".

Liu Hao, 2026-11-29, on the LEGA-C fits on the 15 Gyr grid: "C/N free should be
default! c/n fixed should never be used atp". The notebook default of
`abundance_response` is `data/raw/alf/cda32111c721efe586945d7dfcb9f605a9f6a105`, so
`cfe` and `nfe` are free. `scripts/experiment.py` refuses `abundance_response: null`.

The M1_210210 configs of 2026-09-29 and 2026-09-30 under `results/` set
`diffuse_Ebump` to `Uniform(low=0.0, high=12.0)`; their records state it. The notebook
default is `Uniform(low=0.0, high=6.0)`.

## Steps

1. **Configure.** Write `experiment.json` in the experiment's result directory.
   Use the production notebook's `SETTINGS` and `PRIORS` keys. Do not edit its
   defaults to configure an experiment. Example:
   ```json
   {
     "targets": ["M1_210210"],
     "seed": 20260832,
     "settings": {},
     "priors": {},
     "arms": {
       "baseline": {},
       "wide_dust": {"priors": {"diffuse_tau_noll": "Uniform(low=0.0, high=2.0)"}}
     }
   }
   ```
   Each arm merges its changes into the shared settings and priors. Nested
   settings merge too. Priors are Python expression strings. `settings.ssp_grid`
   accepts a registered name or a local `.h5` path relative to this JSON file.
   The exact seed applies to every fit. New model code must be committed before
   running; the command uses committed HEAD and pinned submodules.
2. **Check.** Use `--dry-run` to check the configuration and local inputs without
   a Modal launch, a Vast rental or network access. It requires cached grids. Show
   the targets, changes, baseline and, on Vast, the cap if those choices still need
   the user's approval. Existing authorization covers execution; do not ask for the
   same approval again.
3. **Run on Modal.** Use this command for new experiment fits:
   ```bash
   python3 scripts/experiment.py run results/<slug>/experiment.json \
     --gpu A100-40GB --output results/<slug>/run
   ```
   Use the GPU type requested by the user. If the user names no type, use A100-40GB.
   It has the lowest cost per fit in `results/gpu-bench-modal-2026-10-14/REPORT.md`.
   There is no per-run spend cap. The runner refuses a launch when no workspace has free
   credit for at least an hour of the run.

   Missing registered grids download locally before the launch. The runner puts
   each grid in the Modal Volume `ceridwen-grids` one time. It starts one container
   for each arm-target fit, to a maximum of 10. More fits share the containers.
   Then it validates each result, stops its Modal app and rebuilds the standard
   figures locally. Results are under `run/fits/<arm>/<object>-<target>/`, as on
   Vast. The stage logs are `run/<call id>-*.log`. Repeat the same command and
   `--output` to resume the run. After the run, follow the Modal stop rule in
   "Rules for the GPU services". The manifest records the app id of each attempt (`attempts[].app_id`).

   **Run on Vast.** Add `--backend vast` and a Vast GPU name:
   ```bash
   python3 scripts/experiment.py run results/<slug>/experiment.json \
     --backend vast --gpu "RTX 5090" --output results/<slug>/run
   ```
   On Vast, use the RTX 5090. Liu Hao, 2026-11-25: "use the 5090 when on vast.
   i only dont use 5090 on modal bc it doesnt offer it, but 5090 alw cheaper."
   The A100 rule for Colab and Modal does not apply to Vast.
   Offers must have reliability above 99.5%, falling back to above 96% only if no offers pass all filters. Both
   bandwidth rates must be below $10/TB. The total $1 cap covers all arms and
   retries; `--spend-cap` can reduce it.
   The runner ranks offers by the latest row for each host in `scripts/vast_hosts.csv`:
   `good`, then no row, then `poor`. It rents a `poor` host only when no other offer
   passes the filters. In the same group, it rents the lowest cost per fit. It gets
   the cost per fit from the `calls/s` value of the host. A host without a `calls/s`
   value gets the median value for the GPU type, so among such hosts the lowest
   hourly price wins.

   The runner rents interruptible instances first. It rents an on-demand instance
   when no interruptible offer passes the filters, or when only `poor` hosts are
   left. `--on-demand` excludes interruptible instances. Vast can pause an
   interruptible instance at any time, and a paused instance still bills for
   storage. When a machine is lost, the runner destroys the instance and runs the
   pending fits on another host. Finished fits are already on the Mac. The run
   loses the fit in progress and one setup, about 7 minutes in total.
   `--max-attempts` does not count a lost machine or an offer that Vast refuses.
   The spend cap limits the lost machines. The run stops after 20 refused offers
   in a row.

   Missing registered grids download locally before rental. The command uploads
   pinned source and checked grids, runs the full notebook with figure
   construction skipped on the box (CERIDWEN_PLOTS=0; figures render nothing
   under Agg), downloads each arm-target result, destroys its rental, and then
   rebuilds the standard figures locally while keeping the GPU-computed
   derived outputs.
   Results are under `run/fits/<arm>/<object>-<target>/`: executed notebook,
   `ceridwen_result.h5`, derived outputs and logs. The run directory also holds
   the manifest, stage logs and available charges. Repeat the same command and
   `--output` to resume its source, configuration, completed fits and budget.
   Do not manually rent replacements. The historical arm-specific runners remain
   for their existing runs.
4. **Verify retrieval.** Check every requested arm and target in the local
   manifest against `run/fits/`. Run `scripts.experiment.validate_result` locally
   on each result directory using `ceridwen/.venv/bin/python`. It opens the result
   HDF5, checks finite weights and evidence, checks derived groups and diagnostics,
   and checks the executed notebook for errors. Confirm the logs were retrieved.
   A remote success message or an existing filename is not enough.

   If retrieval or validation fails, preserve the partial files and logs. Diagnose
   whether the fit, post-processing, or transfer failed. Recover available outputs
   before considering another paid fit. Resume through the runner with the same
   configuration and output directory, within the remaining cap on Vast. Do not delete
   completed results or blindly rerun the sampler to repair missing plots.
5. **Record hosts (Vast only).** A Modal run has no host record. List the Vast hosts
   that started an instance:
   ```bash
   python3 -c "import json; [print(a['offer']['host_id'], a['offer']['gpu_name'], a['status'], a.get('error', '')) for a in json.load(open('results/<slug>/run/manifest.json'))['attempts'] if a.get('instance_id')]"
   ```
   Add one row for each host to the end of `scripts/vast_hosts.csv`, with the
   columns `host_id,outcome,gpu,date,run,reason`. The latest row sets the outcome.
   - Write `good` when the fit finished on the host.
   - Write `poor` when the host failed. Examples: the boot stalled, an on-demand
     instance became unavailable, or the host closed SSH.
   - Do not add a row for an interruptible instance that was only lost (`lost` in
     the attempt). Another customer can take any interruptible instance.
   - Do not add a row for an offer that did not start an instance.
   - Do not add a row for a failure that our code or inputs caused.
   - Do not add a row when the records do not show the cause.
6. **Finish.** Report success or partial failure, the local result path, and any
   diagnostic failure in 2–3 lines. Link the existing executed notebook and result
   file. Commit and push task-owned configuration, code and new host rows as
   required by `AGENTS.md`.
   Once local results are verified, the quick-fit task is complete.

## Modal credit ends during a run

Liu Hao, 2026-11-11: "update the ceridwen experiment skill to be more robust to credits
running out halfway". On a second workspace: "i've got some extra modal credits in a
different workspace - i'm not sure how to switch to that though". On a launcher that
selects the workspace: "yeah, let's do automatic rotation".
Never add a payment method (`AGENTS.md`).

The commands are from the run of 2026-11-11 in `results/credit-robust-fits-2026-11-11/`.
On that day Modal refused GPU functions in `censusgalaxy` ("Please add a payment method to
use L4 GPU functions.") and `initalincrease` had a billed cost of $0.61. The fits ran in
`liuhaoo3-14`.

1. **Know the profiles.** `python3 ~/.claude/gpu-credit-check.py` shows every workspace and
   its free credit now. A launch reads the same numbers and takes a workspace that covers
   the run at its longest, or else the one with the most credit. `PROFILES` in
   `scripts/modal_gpu.py` can restrict the choice; it is empty. If Modal starts no container
   in a profile, the runner uses the next profile. Each workspace has its own Volumes:
   `ceridwen-grids`, `ceridwen-xla-cache` and `ceridwen-results`.
2. **See that the credit ended.** Read `billed_cost`:
   ```bash
   modal billing summary --profile <profile> --json
   ```
   A value above 0 means that the usage is more than the credits. Modal does not stop the
   containers. On 2026-11-11 the credits of `initalincrease` ended during a 388-fit run, and
   the billed cost went to $0.12–1.40 (`results/legac-dr3-2026-11-11/REPORT.md`).
   Bills arrive about an hour late, so the runner also counts the time: it stops its app
   before the containers can have used the credit found at launch, or when this value is
   above 0 (read each 120 s). It then gets the finished fits and starts the missing fits in
   the next profile. The driver log shows `free credit used up`. If no profile is left, the
   runner stops with `no Modal profile can launch`. On 2026-11-11 at
   21:01 UTC this occurred in `initalincrease` at $0.07 billed. The runner started the fit
   again in `liuhaoo3-14` 14 s later (`uninterrupted-m1-driver.log`).
3. **Know where the finished fits are.** Each container writes each finished fit to the
   Volume `ceridwen-results` of its workspace before it starts the next fit. The path is
   `<kept>/<cell index>.tar.gz`. `kept` is in `run/manifest.json`. A fit that shared the
   GPU while its cache got a new autotune entry is provisional: the container fits it
   again alone, and the alone fit replaces it.
   ```bash
   modal volume ls ceridwen-results <kept> --profile <profile> --json
   ```
4. **Get the partial results and resume.** Repeat the same command and `--output`:
   ```bash
   python3 scripts/experiment.py run results/<slug>/experiment.json \
     --backend modal --gpu A100-40GB --output results/<slug>/run
   ```
   The runner first gets each fit that a stopped container left on the Volume, except a
   provisional fit. The log shows `<arm>/<target>: from Volume ceridwen-results of <profile>`,
   or `<arm>/<target>: provisional on Volume ceridwen-results; fitted again`. The runner then
   removes these fits from the Volume. Then it fits only the missing cells, with the saved
   image, backend, seed and pinned source. In the run of 2026-11-11, the app was stopped
   after 1 of 2 fits (`modal app stop -y <app id> --profile liuhaoo3-14`). The runner got
   that fit from the Volume, and the second command fitted only the other cell.
5. **Check the profile of each fit.** The manifest records it:
   ```bash
   python3 -c "import json; [print(a['profile'], a['status'], n, c.get('error', 'ok')) for a in json.load(open('results/<slug>/run/manifest.json'))['attempts'] for n, c in a['cells'].items()]"
   ```
   Then do step 4 of "Steps".

## Analysis and publication: only when requested

If the user asks for analysis, comparisons, new figures, or a wiki report, produce
only those requested outputs after retrieval. Follow `wiki/research/README.md` and
the relevant plotting or wiki skill for that work. An explicit request for a full
experiment record still includes the record. Do not infer that request from
“experiment”, “try”, or “run a fit”. Documentation must not delay result retrieval.

On Vast, local SSH errors stop before rental. Use an execution environment authorized to run
SSH; waiting for the GPU cannot fix a local user-ID error. The shared upload
includes HST cutouts and the emission-line table. A nonzero remote stage exit
saves its log, destroys the owned rental and stops, unless the machine itself was
lost. Diagnose the log before
repeating the command; do not rent a replacement for the same code or input error.

### Standard figures for a result page

Liu Hao, 2026-09-29: "i just want my usual corner plots, sfh against time etc in
accordance with the standard wiki". Put these figures on the page, in this order.
Do not design a different figure.

| Order | Figure | Wiki file | Source |
| --- | --- | --- | --- |
| 1 | Spectrum fit: fitted LEGA-C pixels, posterior median, 16-84% band, pulls | `spectrum-<arm>-<target>.png` | `cell14_2.png` |
| 2 | Photometry fit: band fluxes, model medians, median continuum, pulls | `photometry-<arm>-<target>.png` | `cell14_1.png` |
| 3 | SFH of one fit: normalized SFR against lookback time, median, 16-84% band | `sfh-<arm>-<target>.png` | `cell20_7.png` |
| 4 | SFH of all arms on the same axes, and the mass fraction younger | `sfh-<target>.png` | `analysis.ipynb` |
| 5 | Corner of the physical parameters of one fit | `corner-<arm>-<target>.png` | `cell20_5.png` |
| 6 | Corner of all arms on the same axes, 1σ contours | `corner-<target>.png` | `analysis.ipynb` |

Show figures 1 and 2 for each arm before figure 3. Figures 4 and 6 are only for a
comparison of fits. The rules are in `wiki/AGENTS.md`, "Result reporting", and in
`AGENTS.md`, "Repository and reproducibility conventions". Read them.

The commands are from the M1_210210 KC13-bump page of 2026-09-29:
`wiki/notes/m1-210210-kcbump.md`, with figures in `wiki/analyses/m1-210210-kcbump/`.

1. **Get the figures of each fit.** The production notebook made them during the fit
   with `scripts/spectral_figures.py`. Do not run the fit again. This command writes
   each saved image of the executed notebook to `<dir>/cell<cell>_<count>.png`:
   ```bash
   ceridwen/.venv/bin/python - \
     results/<slug>/run/fits/<arm>/<object>-<target>/<target>_executed.ipynb <dir> <<'EOF'
   import base64, sys
   import nbformat
   nb = nbformat.read(sys.argv[1], as_version=4)
   k = 0
   for i, c in enumerate(nb.cells):
       for o in c.get("outputs", []):
           if "image/png" in o.get("data", {}):
               open(f"{sys.argv[2]}/cell{i:02d}_{k}.png", "wb").write(base64.b64decode(o["data"]["image/png"]))
               k += 1
   EOF
   ```
   Cell 14 is the notebook section "Output fit". Cell 20 is "Corners and SFH". Open
   each image before you copy it. A different notebook version can change the names.
2. **Make the comparison figures.** Copy `results/m1-210210-kcbump-2026-09-29/analysis.ipynb`
   to `results/<slug>/analysis.ipynb`. In code cell 1, set `RESULTS`, `TARGET`, `FIT_DIRS`,
   `COLOURS`, `NAMES` and `REF`. The baseline arm has the colour `#222222`. Then run:
   ```bash
   PYTHONPATH="$PWD/external/sedpy_jax" ceridwen/.venv/bin/python - <<'EOF'
   import nbformat
   from nbclient import NotebookClient
   p = "results/<slug>/analysis.ipynb"
   nb = nbformat.read(p, as_version=4)
   try:
       NotebookClient(nb, timeout=None, kernel_name="python3",
                      resources={"metadata": {"path": "results/<slug>"}}).execute()
   finally:
       nbformat.write(nb, p)
   EOF
   ```
   The notebook reads the saved results of each arm. It writes `sfh-<target>.png`,
   `corner-<target>.png` and `comparison.csv` to `results/<slug>/`.
3. **Copy the figures to the wiki.**
   ```bash
   D=wiki/analyses/<slug> && mkdir -p $D
   cp <dir>/cell14_2.png $D/spectrum-<arm>-<target>.png
   cp <dir>/cell14_1.png $D/photometry-<arm>-<target>.png
   cp <dir>/cell20_7.png $D/sfh-<arm>-<target>.png
   cp <dir>/cell20_5.png $D/corner-<arm>-<target>.png
   cp results/<slug>/sfh-<target>.png results/<slug>/corner-<target>.png $D/
   ```
   For an arm that has figures on a different wiki page, use those files.
4. **Check each figure at 900 px.** Run
   `sips --resampleWidth 900 <file> --out <dir>/<name>_900.png`. Then open the output.
5. **Write the page.** Use the `editing-the-wiki` skill. Use the structure of
   `wiki/notes/m1-210210-kcbump.md`.
6. **Put the page on the wiki Results page.** Liu Hao, 2026-09-29: "i don't see it in
   results. always put this stuff in results". Link the page from the research record
   of the experiment in `wiki/research/experiments/`. The example is
   `wiki/research/experiments/e-dust-bump.md`:
   ```yaml
   source_notes: m1-210210-kcbump
   result_groups: results/m1-210210-kcbump-2026-09-29
   ```
   `source_notes` is the slug of the note. `result_groups` is the result directory.
   For the other fields, read `wiki/research/README.md`. Then run:
   ```bash
   python3 wiki/build.py
   python3 wiki/tests/run_tests.py
   python3 -m unittest discover -s wiki/tests -p 'test_research.py'
   ```
   Commit and push the record. Then check the live Results page:
   ```bash
   ssh truenas 'curl -s http://127.0.0.1:8765/results/' < /dev/null | grep <record id>
   ```
   If there is no output, wait 10 seconds and do the check again. If there is no
   output after 60 seconds, the record is not on the page. Find the cause.

The executed notebook has more images. Add one only when the request names it.

| Image | Notebook section | Figure |
| --- | --- | --- |
| `cell04_0.png` | Data and target | HST ACS F814W cutout with the 3 arcsec aperture |
| `cell16_3.png` | Spectrum fit | Spectrum fit on all valid native pixels, excluded pixels in grey |
| `cell18_4.png` | Calibration polynomial | Calibration polynomial, median and 16-84% band |
| `cell20_6.png` | Corners and SFH | Corner of the dust parameters against the SFH mass fractions |
| `cell22_8.png` | Prior-to-posterior KL | KL divergence from prior to posterior for each parameter, in bits |

An old executed notebook can lack `cell20_6.png`. Make it from the saved posterior:
`ceridwen/.venv/bin/python scripts/add_dust_sfh_corner.py <result dir> --png <file>`.
