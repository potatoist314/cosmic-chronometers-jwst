---
name: sed-modelling
description: Use before you plan, configure, check or launch a Ceridwen fit, and always when the fit has a new wavelength window, a new survey, a new redshift range or new photometry. It gives each modelling setting with its value, its recorded reason, the person who decided it and the conditions that change it. It also gives the settings that have no recorded reason. Liu Hao decides those.
---

# SED modelling choices

Liu Hao, 2026-12-26: "do we have a SED modelling skill? how do agents make decisions on modelling parameters?" Then: "yes make the modelling skill. automatic polynomial order sounds good."

The cause: Sandro gave a rule in September for the order of the calibration polynomial. The windows changed later, survey by survey. All 9,716 stored fits with a recorded order kept order 10 (`notes/weekly/2026-12-24.md`, 26 December).

## How to use this skill

1. Do not copy the settings of an older run. Read each row of "Settings that change with the fit" for your window, survey and redshift range.
2. Read "Settings with no recorded reason". Do not supply a reason. If your fit changes one of these settings, or depends on it, ask Liu Hao.
3. Read "Rules of 2026-12-28". Do a dry run and read `changed_settings`.
4. Show him the plan before the launch. Liu Hao, 2026-11-28: "for future experiments always get me to review experiment planning and implementation before proceeding". The plan gives each setting that is different from the last run of the same survey (rule 5).
5. Tell him immediately when a sample mixes two data sources or two values of one setting. Liu Hao, 2026-12-25, on the two COSMOS catalogues in LEGA-C: "i thought every galaxy used 2025".

## Rules of 2026-12-28

The lead proposed these rules. The question to Liu Hao was: "add the five skill suggestions with the 1% limit and 33 sampler steps as defaults for new fits?" His answer, 2026-12-28: "u can do some stuff overnight". The lead reads that as yes. The rules are not his words.

1. **Compared runs.** Runs that you compare use the same `log_f_calib` prior and the same `num_inner_steps`. The exception: one of these two is the setting that the comparison tests.
2. **New fits.** A new fit in each survey uses the notebook defaults: `log_f_calib` Uniform ln 0.01 to ln 0.10 (a 1 % lower limit of the noise floor) and 33 inner steps. Do not set these two in `experiment.json`. Use a different value only when he says so.
3. **Fits for a comparison with stored fits.** These keep the two values of the stored fits. The 60 LEGA-C fits of 2026-12-28 at order 6 keep 65 inner steps, because the stored fits have 65.
4. **New polynomial order.** Before a batch with a new order, show him the fitted polynomial of three galaxies at the old order and at the new order.
5. **Settings that differ.** The launcher lists each setting and prior that is different from the last run of the same survey (commit `06fc8a4f`). Put the list in the plan that he reviews. See "What the launcher prints".
6. **Planck bins.** The launcher refuses a new fit with `sfh_grid_age` `null`. A file with no `sfh_grid_age` gets the notebook default, which is `null`. The exception: the experiment file has `"reference": true`. His words of 2026-12-21 are in the row `sfh_grid_age`.

Other skills hold these subjects. Read them there:

- Masks with their reasons, free and fixed parameters, C and N, model limits: `.agents/skills/chronometer-checklist/SKILL.md`.
- The format of `experiment.json`, launch commands, GPU services and their sequence, his production defaults of 2026-09-30: `.agents/skills/running-ceridwen-experiments/SKILL.md`.
- History, tests and open questions of one setting: `python3 scripts/ceridwen_state.py <setting>` (skill `checking-ceridwen-state`).

## Where a value is

- The defaults are `SETTINGS` and `PRIORS` in cell 2 of `notebooks/ceridwen_integrated_photometry_spectra.ipynb`. Read the committed version: `git show HEAD:notebooks/ceridwen_integrated_photometry_spectra.ipynb`.
- An `experiment.json` gives only the changes. The full settings of a stored fit are in the `manifest.json` of its run. This command printed them for the LEGA-C clock on 2026-12-26:

```bash
python3 -c "
import json, sys
e = json.load(open(sys.argv[1]))['source']['experiment'][0]
s = e['settings']
for k in ('data_source', 'photometry', 'photometry_excluded', 'rest_range', 'calibration_order', 'masked_absorption_features', 'sfh_grid_age', 'sfh_nbins', 'abundance_response', 'sigma_err_fraction', 'mask_bad_data'):
    print(k, '=', s.get(k))
print('num_inner_steps =', s['sampler']['num_inner_steps'])
print('log_f_calib =', e['priors']['log_f_calib'])
" results/legac-cosmos2020-prep-2026-12-24/part-1/run/manifest.json
```

- The table of `model.md` (`wiki/notes/model.md`) gives a name and a date for each default that Liu Hao decided.

## What the launcher prints

`python3 scripts/experiment.py run <experiment.json> --gpu L40S --backend modal --output <new folder> --dry-run` rents nothing. The GPU and the back end in this command are examples. It prints one JSON object. Two keys are for this skill: `calibration_orders` and `changed_settings`. A new launch writes the same `changed_settings` lines to its log before it rents a machine. A launch that continues a stored run does not.

This is `changed_settings` from a dry run of 2026-12-28. The file had two SDSS 501 targets, the SDSS 501 settings, and no `log_f_calib` prior:

```
sdss: last run sdss-noise-clock/remaining_real/run (2026-12-14); settings that differ: 11
  abundance_normals.afe: not a setting -> null
  ...
  calibration_order: 10 -> "auto"
  mask_bad_data: not a setting -> false
  prior log_f_calib: "Uniform(low=np.log(0.001), high=np.log(0.10))" -> "Uniform(low=np.log(0.01), high=np.log(0.1))"
  sfh_delayed_tau_max_gyr: 2.0 -> null
  sfh_old_bins: [12, 149] -> null
```

- Each line is `setting: old -> new`. "not a setting" means that the notebook of that run did not have the setting.
- "Last run" is the latest run in `results/` of that survey with a finished fit. It can be a test run. In this example it is a noise test, not the SDSS 501 run, thus `sfh_old_bins` and `sfh_delayed_tau_max_gyr` are in the list.
- `legac_dr2` and `legac_dr3` are one survey. Mock fits are compared with mock fits.
- A survey with no stored run gives `<survey>: no earlier run with a finished fit in <folder>`.

With `sfh_grid_age` `null` and a new output folder, the same command stopped with this line:

```
error: arm age15_nad: sfh_grid_age null ends the age bins at the age of the Universe (Planck bins); set it, e.g. 15.0, or mark a reference run with "reference": true in the file
```

With `"reference": true` at the top level of the file, the dry run passed and printed `sfh_grid_age: 15.0 -> null`. A stored run with `null` continues when you use its output folder again.

## Settings that change with the fit

Wavelengths are rest frame, vacuum, in Å. "His" means Liu Hao.

| Setting | Value now | Reason and who decided | Changes with |
|---|---|---|---|
| `rest_range` | One window for each survey. See the survey table. | His, 2026-11-24: "Same within a survey", then "Each survey its own widest". "let's just do the widest range we can per survey and keep it consistent through surveys". | Survey, and the redshift range of the sample. A different window in a survey that has one changes his decision: ask him. With free C and N the window cannot start below about 3520 Å, because the alf response starts at 3501.0 Å (`notes/learned.md`, 2026-12-22). |
| `calibration_order` | `"auto"`: the fitted rest range of each galaxy / 100 Å. See "The calibration polynomial". | Sandro, 2026-09-15: order ≈ wavelength range / 100 Å. His, 2026-12-26: "the polynomial order has got to change with wavelength range. sandro said this". | `rest_range`, and the pixels that each galaxy has in it. |
| `emission_lines`. The name misleads: the list holds the centres of the Ca absorption masks, `[3934.77, 3966.6, 3973.3, 4227.92]`. Emission lines are not masked. They get free fluxes (`emission_line_marginalisation`). | Ca II K 3915.08 to 3954.46, Ca II H 3946.75 to 3993.18, Ca I 4206.77 to 4249.07 (each line ± 1500 km/s) | His, 2026-09-30: "i was told to mask all Ca". The masks and the rules are the same in all surveys (his decision 3 of 2026-11-24). | Nothing. A window that includes a line keeps its mask. |
| `masked_absorption_features` | `["NaD"]` when the window includes 5878.50 to 5911.01 Å. The notebook default is an empty list. | His, 2026-11-24: "okay, mask na d". | `rest_range`. SDSS, GAMA and JWST wide: set it. LEGA-C narrow and DESI: the window stops before Na D. |
| Other masks | Table "Masked pixels" in `chronometer-checklist` | His, 2026-11-24: "we need to be very clear on what is masked and have a valid physical justification". | A new mask needs his word and a row in that table and in `wiki/notes/spectral-masks.md`. |
| `mask_bad_data` | `true` for LEGA-C DR3 | His, 2026-12-23, on the two rules for bad LEGA-C pixels: "but yeah clean this up". | Survey. The notebook default is `false` (commit `e97e2e98`, 2026-12-28): set it for LEGA-C DR3. No fit of a different survey sets it. |
| `sfh_grid_age` | 15.0 Gyr in LEGA-C, SDSS, GAMA and DESI. The notebook default is `None`, which gives Planck bins. | His, 2026-11-24: "Fixed grid is enough". His, 2026-12-21: "i don't think there's a point to doing planck fits anymore, i can't use these in a paper if it's circular. at most a reference". | The JWST fits (z 1.5 to 4.6) in `results/jwst-fixed-clock/` use 5.0. No record gives the person who decided 5.0. |
| `sfh_nbins` | 14 | Default since 2026-09-24 (commit `2fe2d0a1`). No reason is recorded for 14. His, 2026-11-24: "sfh resolution still somewhat open." | `sfh_grid_age` sets the edges. With 15.0 the three oldest bins are 5.28 to 8.21, 8.21 to 12.75 and 12.75 to 15 Gyr at each redshift. |
| `data_source` and `photometry` | See the survey table. | LEGA-C: his, 2026-12-25: "my final decision to just use cosmos2020 for a uniform clock". SDSS: model fluxes, his pick "option 2" of 2026-11-26, after cModel u fluxes were 5 to 10 times too high in 59 of 501. | Survey. `photometry` selects the COSMOS catalogue and applies to LEGA-C only: set it to `cosmos2020_classic`, because the default is `cosmos2025`. For each other survey the photometry comes with `data_source`. |
| `photometry_excluded` | GAMA: `["FUV"]` in the main fits, `["FUV", "NUV"]` in the `nouv` fits. All other surveys: empty. | No record gives a reason for FUV. NUV: he said "the no nuv clock for gama looks quite promising" (2026-12-24). It is not decided. | Survey and its bands. |
| `sigma_smooth` prior | Normal about the catalogue dispersion. Width: the catalogue error. Limits: ± `sigma_clip` (3) errors. | Sandro and MJ Park, 2026-09-15: fit the dispersion as a broadening parameter. His, 2026-11-24: "use published within survey." | Survey catalogue. DESI: STARLIGHT `vd_sl` has no error, and FastSpecFit VDISP is 13 to 15 % higher (`notes/learned.md`, 2026-12-22). |
| `sigma_err_fraction` | 0.0388 in LEGA-C, the SDSS 501 fits and the GAMA and JWST pilots. `None` in DESI, the GAMA clock fits and the 57 JWST fits. | It replaces a missing catalogue error. 0.0388 is the median fractional error of 194 LEGA-C galaxies (`results/dr3-more-galaxies-2026-11-16/REPORT.md`). No record gives a reason to use it in a different survey. | Survey catalogue. |
| `jwst_resolving_power_scale` | 1.0 | No reason is recorded. Ito et al. use 1.3 (notebook comment). His, 2026-11-20: "Medium grating only". | Instrument. |
| `log_f_calib` prior | Default: Uniform ln 0.01 to ln 0.10. SDSS 501, GAMA and JWST: ln 0.001 to ln 0.10. LEGA-C and DESI: the default. | New fits use the default (rule 2 of 2026-12-28). No record gives the person or the reason for 0.001. Sandro, 2026-09-15: f_calib "is hitting the upper bound of the prior". DESI DR1 errors are too small above S/N 20 to 30 per pixel (`notes/learned.md`). | Nothing in a new fit. A fit for a comparison with stored fits keeps their prior (rule 3). |
| `sampler.num_inner_steps` | 33: the notebook default, his latest recorded decision, and the value of each new fit (rule 2 of 2026-12-28). Stored fits: LEGA-C clock and DESI 65. SDSS, GAMA and the 57 JWST fits 33. | 33: his, 2026-11-23: "seems fine", then "halved default". Before that, on 2026-10-25, he declined 33 and `logZ_tol` −3: "don't bother changing sampler settings" (`bd memories sampler`). The LEGA-C fits of 2026-11-11 and 2026-11-16 used 65, the default before that date. The December LEGA-C and DESI configurations kept 65. No record shows that he decided this. | Nothing in a new fit. A fit for a comparison with stored fits keeps their value (rule 3). Ceridwen's 5 n rule sets it from the number of sampled parameters (`wiki/notes/model.md`, "Nested sampler"). The fits do not use that rule. |
| `abundance_response` | The alf files. C and N are free. | His, 2026-11-29: "C/N free should be default! c/n fixed should never be used atp". | Nothing. Free C and N need a fixed redshift, a total dispersion of 100 km/s or more, and the fixed-grid step SFH (`chronometer-checklist`, "How free C and N work"). |
| SFH fast path | On in each fit | His, 2026-09-29: "i don't see a situation where i ever want to run without fastpath". | A new setting or model feature. Check `sfh_basis_fastpath` before a paid fit. |

His rule for all surveys, 2026-11-20: "let's do identical settings for now. this are not necessarily the final settings but i'd like consistent settings across different surveys".

- Different by his decision: the window (2026-11-24) and the photometry of each survey. The Na D mask and the polynomial order follow the window.
- Different in the stored fits, and the same in new fits since 2026-12-28: the lower limit of `log_f_calib` and `num_inner_steps` (rules 1 to 3).
- Different with no decision of his on record: `sigma_err_fraction`, and `sfh_grid_age` 5.0 in JWST. No record says which value a new run uses. Ask him.

## The calibration polynomial

- **Rule.** Sandro and MJ Park, meeting of 2026-09-15 (`wiki/notes/meeting-2026-09-15-mj-park-sandro.md`): "Polynomial modes must not be shorter than 100 Å." "The empirical rule of thumb is order ≈ wavelength range / 100, with no physical basis." "Too high an order can mimic spectral signals; too low an order can leave flux-calibration problems." "Inspect the polynomial's shape."
- **Frame.** Liu Hao, 2026-12-26: "rest frame i believe." Sandro did not confirm this yet.
- **The rule replaces order 10.** His words of 2026-12-26 apply to each new fit in each survey. Do not set 10 because the stored fits have it.
- **Stored fits.** All use order 10. Liu Hao, 2026-09-17: "Order 10 has speed-ups implemented and should be the default for future fits." At that date the fits used all valid LEGA-C pixels. `rest_range` is from 2026-11-09.
- **Order from the rule, rest frame** (`notes/weekly/2026-12-24.md`): LEGA-C 4074.5 to 4666.1 Å: 6. LEGA-C wide: 12 to 15, because each galaxy has a different fitted range. DESI 3520 to 5345 Å: 18. SDSS 3604 to 7079 Å: 35.
- **Automatic order.** His, 2026-12-26: "automatic polynomial order sounds good." Since commit `59e3981e` (2026-12-26) the default of `calibration_order` is `"auto"`. At the end of notebook cell 6, the notebook calculates the order for each galaxy: (last fitted rest wavelength − first fitted rest wavelength) / 100 Å, to the nearest whole number. The pixels are those that the fit uses after all masks. `rest_range` has an effect only because it removes pixels. A mask at an edge of the range changes the order. A mask inside the range does not. There is no minimum and no maximum. No other setting changes with the order. Do not set the order in `experiment.json`. A whole number there replaces the automatic order: use one only when he asks for it.
  - **Check before a launch.** The dry run lists the order of each target in `calibration_orders` (see "What the launcher prints"). Example: `{"age15_nad/1596-52998-0500": 35, "age15_nad/2592-54178-0011": 35}`.
  - **Read the order of a fit.** The `manifest.json` keeps `"auto"`. The whole number is in each fit folder: attribute `calibration_order` of group `model` in `ceridwen_result.h5`, and root attribute `calibration_order` in `ceridwen_derived_outputs.h5`. The galaxies of one sample can have different orders.
  - **Orders that the notebook gives** (`poly-order`, 2026-12-26): LEGA-C DR3 clock window 6. DESI 18. SDSS 35 for 480 of 501 galaxies, 30 to 34 for the others. JWST 35 for 35 of 41 galaxies, 29 to 33 for the others. LEGA-C DR2 with no `rest_range`: 15 (2 galaxies).
  - **Old revision.** A run that is pinned to a revision before `59e3981e` keeps order 10. `results/desi-full-2026-12-26/run_parts.py` pins one (`REVISION`).
- **Show the polynomial.** Rule 4 of 2026-12-28: before a batch with a new order, show him the fitted polynomial of three galaxies at the old order and at the new order.
- **Effect on a clock.** Not tested before 2026-12-28. The 60 LEGA-C fits at order 6 of 2026-12-28 are the first test. The full DESI run is paused: "yes pause until settled" (2026-12-26). He said this about the DESI run only. For a fit in a different survey, give the order in the plan that he reviews.
- **`calibration_prior_sigma`** is 0.1 for each shape coefficient at each order. No record gives a reason for 0.1, or shows if it must change with the order.

## The surveys on 2026-12-26

Each row is from the `manifest.json` of the run. "Rule" is the order from the rule, rest frame.

| Survey, run | `rest_range` | Order: used, rule | `data_source`, photometry | Na D mask | `sfh_grid_age` | `log_f_calib` lower limit | Inner steps |
|---|---|---|---|---|---|---|---|
| LEGA-C clock, `results/legac-cosmos2020-prep-2026-12-24/part-1` to `part-7` | 4074.5 to 4666.1 | 10, 6 | `legac_dr3`, `cosmos2020_classic` | Not in the window | 15.0 | ln 0.01 | 65 |
| SDSS 501, `results/sdss-500-2026-11-26` | 3604.0 to 7079.3 | 10, 35 | `sdss_dr17_model` (modelFlux ugriz, WISE W1 and W2) | Yes | 15.0 | ln 0.001 | 33 |
| GAMA, `results/gama-hunt-clock/part01` to `part11` | 3673.0 to 6829.0 | 10, 32 | `gama_dr4`, FUV excluded | Yes | 15.0 | ln 0.001 | 33 |
| DESI pilot, `results/desi-30-prep-2026-12-22` | 3520.0 to 5345.0 | 10, 18 | `desi_dr1` | Not in the window | 15.0 | ln 0.01 | 65 |
| JWST 57, `results/jwst-t90-bins-2026-11-26/run-47` | 3604.0 to 7079.3 | 10, 35 | `jwst_ito2026` | Yes | `None` (Planck bins) | ln 0.001 | 33 |

C and N are free in each row. The JWST clock fits are in `results/jwst-fixed-clock/`. Read each `experiment.json` there.

The last two columns are different from row to row. No record gives a reason. The differences come from the configurations, read on 2026-12-28:

- `"num_inner_steps": 65`: each `experiment.json` of the LEGA-C clock (`part-1` to `part-7`), of the DESI pilot and of the full DESI run (`results/desi-full-2026-12-26/part-*`).
- `"num_inner_steps": 99`: 10 of the 45 `experiment.json` files in `results/jwst-fixed-clock/`.
- `log_f_calib` lower limit ln 0.001: `results/sdss-500-prep-2026-11-26/run.json`, each `experiment.json` in `results/gama-hunt-clock/` and in `results/jwst-fixed-clock/`.

Do not copy these lines into the configuration of a new fit (rule 2 of 2026-12-28). SDSS 501 is the latest SDSS sample.

## Settings with no recorded reason

Each setting has a value. No record that was read on 2026-12-26 gives the reason. For some, a record gives the person. Do not supply a reason. Ask Liu Hao before a fit changes one or depends on one.

- `photometry_floor` 0.05.
- `calibration_prior_sigma` 0.1 and `calibration_constant_prior_sigma` 0.3 (his, 2026-09-22).
- `log_f_calib` limits: the lower limit ln 0.001 of the stored SDSS, GAMA and JWST fits, and the upper limit ln 0.10. The lower limit of a new fit is ln 0.01 (rule 2 of 2026-12-28).
- `sigma_clip` 3.0 (his, 2026-09-17).
- `sigma_err_fraction` 0.0388 in a survey that is not LEGA-C.
- `sfh_nbins` 14.
- `logsfr_ratios` Student-t scale 0.3 and 2 degrees of freedom (his, 2026-09-06). The LEGA-C clock is 0.94 at 0.2 dex, 1.09 at 0.3 and 1.26 at 0.5.
- `sfh_grid_age` 5.0 in the JWST clock fits.
- `sampler`: 500 live points, 100 deleted, `logZ_tol` −5 (he declined −3 on 2026-10-25). Also 65 inner steps in the December LEGA-C and DESI configurations. A new fit uses 33 (rule 2 of 2026-12-28).
- `cfe` limits −0.3 to +0.5 and `nfe` limits −0.3 to +1.0.
- `logmass` 8 to 13, `dust_ratio` Normal(1.0, 0.3) from 0 to 2, `zh_beta_unit` 0 to 1.
- `diffuse_tau_noll` 0 to 1 (his, 2026-09-17).
- The ± 1500 km/s half-width of a line mask.
- `photometry_excluded` `["FUV"]` in GAMA.
- `jwst_resolving_power_scale` 1.0.
