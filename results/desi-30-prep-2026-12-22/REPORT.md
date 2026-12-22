# 30 DESI DR1 passive galaxies, one wide fit each

16 of the 30 fits are done (2026-12-22). They stopped at the agreed money limit: $1.07 billed. Code: commit `e1dd9883`.

## Result

No fitted group passes the test. The noise level is good (χ² per pixel close to 1), but all 16 fits share the same residual pattern, and that is the "bad" outcome defined below before the launch. z 0.57–0.65 was not fitted.

| z group | Fits done | χ² per pixel | Noise fraction | Photometry χ² per band | Mean residual at 3575–3580 Å | Mean residual at 4645–4650 Å | Age (Gyr, mass weighted) | Fits well? |
|---|---|---|---|---|---|---|---|---|
| 0.05–0.10 | 5 of 5 | 1.02–1.07 | 2.0–3.2 % | 0.2–0.7 | +14.1 ± 4.7 % | −6.1 ± 0.6 % | 3.6–8.3 | no, shared residual |
| 0.18–0.23 | 5 of 5 | 0.96–1.05 | 1.1–2.1 % | 0.1–0.7 | +7.7 ± 3.9 % | −6.5 ± 0.7 % | 5.2–6.1 | no, shared residual |
| 0.25–0.32 | 2 of 5 | 1.03–1.06 | 1.9–2.2 % | 0.0–2.5 | +11.9 ± 4.0 % | −6.7 ± 1.3 % | 4.6–4.8 | no, shared residual |
| 0.36–0.43 | 3 of 5 | 1.03–1.05 | 2.1–2.2 % | 0.1–1.2 | +11.0 ± 3.9 % | −5.6 ± 1.0 % | 3.3–5.1 | no, shared residual |
| 0.47–0.51 | 1 of 5 | 1.04 | 2.2 % | 0.2 | +17.3 ± 7.9 % | −5.9 ± 1.7 % | 5.5 | no, shared residual (1 galaxy) |
| 0.57–0.65 | 0 of 5 | | | | | | | not fitted |

χ² per pixel includes the fitted noise fraction, so it can be close to 1 while a pattern repeats below the noise of one pixel. All 16 pass the sampler checks, and every predicted flux is finite.

**The residuals repeat at the same rest wavelengths**, and not at the same observed wavelengths. That points to the stellar model, not to DESI calibration.

- 4250–5345 Å: each galaxy correlates with the mean of the other 15, r = 0.58 to 0.83. Between the group means r is 0.55 to 0.85 in the rest frame and −0.18 to 0.14 in the observed frame. This range has the strongest signal for its noise, at 4500–4750 Å.
- 3520–3604 Å, the new blue range: the group means have an rms of 4.7 to 6.2 % in 5 Å bins. The spike at 3575–3580 Å is +11.5 ± 2.6 % over the 16 galaxies (error from their scatter) and positive in 14 of them.
- 3604–3915 Å: mean residuals over the sample of +5 to +8 % (3647–3652, 3682, 3702–3712, 3737–3752, 3877, 3902–3907 Å) and −5 to −8 % (3777–3782, 3792, 3817–3822 Å).

The effect of this pattern on the ages was not measured.

**Ages beside SDSS.** DESI ages are about 3.1 Gyr below the median SDSS age within 0.02 in z (medians −3.1, −3.1 and −3.1 Gyr in the first three groups). The offset does not change significantly with redshift: 2.5 Gyr per unit z, 16–84 % −1.3 to 6.8, 12 galaxies. The SDSS fits stop at z 0.30. They use the same age bins and C/N templates, but a redder window (3604–7079 Å against 3520–5345 Å). `age_offset_sdss.csv`.

**Mass older than the Universe.** The bins run to 15 Gyr with no cosmology limit, so a fit can do this. The median mass weighted age is below the Planck18 age of the Universe in all 16, but six put 10 % or more of their mass before it:

| Galaxy | z | Age of the Universe (Gyr) | Mass older than that, median (16–84 %) |
|---|---|---|---|
| 39633445428660322 | 0.430 | 9.1 | 17 % (5–30 %) |
| 39627658601958684 | 0.472 | 8.8 | 16 % (4–31 %) |
| 39633332190839632 | 0.052 | 13.1 | 12 % (3–21 %) |
| 39633066783671935 | 0.186 | 11.4 | 11 % (2–21 %) |
| 39633236216775096 | 0.053 | 13.1 | 11 % (3–24 %) |
| 39628168612545093 | 0.188 | 11.4 | 10 % (1–22 %) |

**Odd galaxies** (all kept; `flags.csv` has the numbers and rules):

| Galaxy | z | What is odd |
|---|---|---|
| 39627781662837191 | 0.083 | two age peaks, 6.8 and 9.2 Gyr; spike of star formation in the last 0.1 Gyr |
| 39633236216775096 | 0.053 | dispersion 229 against 302 km/s; the same kind of spike; mass older than the Universe |
| 39632940077943391 | 0.233 | high dust, τ 0.78; metallicity slope at its edge |
| 39627811404645103 | 0.356 | 26 % of the mass formed in the last 2 Gyr; dust slope and metallicity slope at their edges |
| 39628496032500132 | 0.406 | 41 % of the mass formed in the last 2 Gyr; dust slope at its edge |
| 39633332190839632, 39627658601958684 | 0.052, 0.472 | metallicity slope at its edge; mass older than the Universe |
| 39633445428660322, 39633066783671935, 39628168612545093 | 0.430, 0.186, 0.188 | mass older than the Universe |
| 39632934977669596 | 0.269 | dust slope at its edge |
| 39628521433204611 | 0.201 | noise fraction at its 1 % lower edge |

Smaller: 39633440294831140 has W2 3.2σ high and W1 2.1σ low. In 39627658601958684 [α/Fe] reaches its lower edge, because Mg b is under the telluric mask.

**Files:** `fits.html` (every fit), `spectra.html` (the 30 spectra), `parameters.csv`, `flags.csv`, `stacked_residuals.csv`. The fits are in `run-1/fits` and `run-2/fits`, on this Mac only.

**Cost and time:** $1.07, 16:16 to 21:53. Two machines made all 16 fits. The first 14 rentals were lost before any fit ($0.52).

**Not fitted (14):** 39628526906771118, 39633304839786051, 39632955068383789, 39627823484244826, 39632955076774776, 39627640566453197, 39633404962013480, 39627865750242818, 39632951771661154, 39627703623619896, 39632965143104652, 39628511647893393, 39627646568498944, 39627658631319363. About $0.35 to $0.45 more at $0.35/h. The launch commands below resume both runs. Run 1 is close to the launcher's own $1 limit, which counts estimates, so that limit has to be raised or the galaxies moved to a new output folder.

## Question

Do single deep DESI DR1 spectra of passive galaxies fit well in Ceridwen, at the same quality from z = 0.05 to 0.65? One arm, 30 galaxies, one fit each, no averaging.

## Galaxies

Passive parent of 559 galaxies (`candidates.csv`), 5 picked per bin of 0.1 in z, seed 20261222 (`select_targets.py`, `targets.csv`). Medians per bin:

| z range picked | N | z | S/N, 4074.5–4666.1 Å | S/N, 3520–5345 Å | log M* | σ (km/s) |
|---|---|---|---|---|---|---|
| 0.05–0.10 | 5 | 0.065 | 22.9 | 25.7 | 11.40 | 262 |
| 0.18–0.23 | 5 | 0.188 | 23.2 | 23.4 | 11.40 | 210 |
| 0.25–0.32 | 5 | 0.264 | 23.2 | 23.8 | 11.43 | 226 |
| 0.36–0.43 | 5 | 0.406 | 23.1 | 24.0 | 11.38 | 213 |
| 0.47–0.51 | 5 | 0.487 | 23.2 | 21.3 | 11.39 | 260 |
| 0.57–0.65 | 5 | 0.615 | 24.2 | 23.5 | 11.40 | 202 |

- **Matched:** S/N in the narrow window and stellar mass. The S/N in the wide window was checked after the pick: 21.3 to 25.7.
- **Not matched:** velocity dispersion (202 to 262 km/s), number of exposures (2 to 24), the galaxy light inside the fibre (aperture factor 13.1 to 1.1, larger at low z) and the S/N of the parent (the nearest bin has a parent median of 34.8, so its picks are noisier than typical).

## Wavelength window

**3520–5345 Å rest frame, vacuum, for every galaxy.** The fit has 2240 pixels (z 0.05) to 3428 (z 0.65).

**Why 3520 and not 3430 or 3501 Å.** The C and N templates (alf) start at 3501 Å, and below that the model has no C or N effect. Broadening by the stars' motions mixes this missing part into the first pixels above 3501 Å, so the C and N effect is wrong there. The effect is large in this region (up to 23 % of the flux at 3501–3530 Å), so [C/Fe] and [N/Fe] could be biased.

I measured the error by cutting the templates at 13 other wavelengths (3515 to 3635 Å) and comparing with the uncut ones, at the corners of the C and N priors (`check_blue_edge.py`). Largest error in flux:

| Distance from the template start | σ 228 km/s (typical) | σ 302 km/s | σ 359 km/s (largest of the 30) |
|---|---|---|---|
| 0 Å (edge at 3501) | 49 % | 47 % | 44 % |
| 5 Å (3506) | 3.0 % | 10 % | 12 % |
| 10 Å (3511) | 0.006 % | 0.2 % | 0.9 % |
| 13 Å (3514) | < 0.001 % | 0.009 % | 0.1 % |
| **19 Å (3520)** | **< 0.001 %** | **< 0.001 %** | **< 0.001 %** |

The noise in the best spectra is about 2 % per pixel. The broadest galaxy needs 13 Å, and so does the broadest of the passive parent (369 km/s), so 3514 Å is the bluest safe edge. 3520 Å adds 6 Å of margin and costs 8 to 12 pixels per galaxy (at most 0.4 %). All of 3501–3520 Å is 25 to 39 pixels (at most 1.2 %).

The edges are the same for all, the pixels are not quite. The telluric mask is fixed in the observed frame, so 11 galaxies at z ≥ 0.43 lose 41 to 47 Å (35 Å for the first):

| Galaxy | z | Masked by the telluric band (rest Å) |
|---|---|---|
| 39633445428660322 | 0.430 | 5310–5345 (its last pixel is 5309 Å) |
| 39627640566453197 | 0.467 | 5175–5222 |
| 39627658601958684 | 0.472 | 5157–5204 (Mg b) |
| 39633404962013480 | 0.487 | 5107–5154 |
| 39627865750242818 | 0.491 | 5092–5139 |
| 39632951771661154 | 0.506 | 5043–5089 |
| 39627703623619896 | 0.568 | 4841–4885 (Hβ) |
| 39632965143104652 | 0.602 | 4739–4782 |
| 39628511647893393, 39627646568498944 | 0.615 | 4700–4743 |
| 39627658631319363 | 0.649 | 4604–4645 |

## Masks and lines (vacuum, rest frame; same rules as the wide SDSS and LEGA-C runs)

| Feature | Rule |
|---|---|
| Ca II K | masked 3915.1–3954.5 |
| Ca II H + Hε, [Ne III] 3969 | masked 3946.8–3993.2 |
| Ca I 4227 | masked 4206.8–4249.1 |
| Telluric band | masked 7592.1–7662.1 observed |
| [O II] 3727, 3730 | fitted, free flux |
| Hβ 4863; [O III] 4932, 4960, 5008 | fitted, free flux |
| [N I] 5202 | fitted, free flux |
| Hδ 4103, Hγ 4342, H8 3890, H9 3837, H10 3799 | fitted, free flux |
| [S III] 3723; [Ne III] 3870; He I 3890, 4473; [S II] 4070, 4078; [O III] 4364; He II 4687; [Ar IV] 4713, 4742; [Ne IV] 4721; [Ar III] 5193 | fitted, free flux |

**New range, no rule yet (3520–3604 Å).** No emission line of the FSPS list falls here. Strong absorption (NIST ASD, vacuum Å): Fe I 3522.3, 3527.1, 3559.5, 3566.4, 3586.3, 3586.7, 3588.0; Ni I 3525.6, 3567.4, 3598.7; Co I 3527.9, 3530.8, 3570.4, 3588.2; the violet CN band near 3590. All are fitted, none is masked.

## Free and fixed

- **Free:** 14 star formation bins, stellar mass, [Z/H] and its evolution, [α/Fe], **[C/Fe] U(−0.3, 0.5), [N/Fe] U(−0.3, 1.0)**, dust (optical depth, slope, 2175 Å bump, birth cloud ratio), velocity dispersion, extra noise fraction U(ln 0.01, ln 0.10).
- **Marginalised:** calibration polynomial (order 10), line fluxes.
- **Fixed:** redshift (DESI); age bins to **15 Gyr, independent of cosmology, no Planck limit**.
- **Sampler:** 500 live points, 100 deleted per step, 65 inner steps, tolerance ln Z −5, seed 20260832. Fast path on.

## What differs from the LEGA-C production fits

| Setting | LEGA-C | DESI | Why |
|---|---|---|---|
| Window | 4074.5–4666.1 Å | 3520–5345 Å | asked for |
| Resolution | LEGA-C | per pixel, from the DESI resolution matrix (R about 2000 to 5500) | DESI data |
| Photometry | COSMOS2025 | SDSS model griz + W1, W2; u left out for all; 5 % error floor as before | SDSS and WISE cover all 30 |
| Dispersion prior | catalogue value and error (3.88 % where it has none) | STARLIGHT value, 11 % error | the DESI value has no error; 11 % is its scatter against SDSS for 15 galaxies |
| Scale to total light | spectrum as released | one factor per galaxy, SDSS r | fibre light |
| Galactic dust | photometry corrected, spectrum as released | both corrected; DESI spectra keep it | Guy et al. 2023, Sect. IV.8 |

FastSpecFit gives dispersions 15 % higher than STARLIGHT. Earlier wide LEGA-C fits let the noise fraction go down to 0.001; this uses the production limit of 0.01.

**DESI facts used:** vacuum, barycentric, 1e-17 erg/s/cm²/Å ([DR1](https://data.desi.lbl.gov/doc/releases/dr1/), [data model](https://desidatamodel.readthedocs.io)). DESI states that DR1 errors are too small above a S/N of about 20 to 30 per pixel, by up to 5 times at 100 ([known issues](https://data.desi.lbl.gov/doc/releases/dr1/known-issues/)). The errors are not changed here; the free noise fraction has to absorb this.

## The spectra, by eye (`spectra.html`, numbers in `pixel_checks.csv`)

All 30 look like passive galaxies. None is a quasar or has a strong emission line. None is dropped. Flags:

- **Younger stars** (strong Balmer absorption): 39627703623619896, 39632965143104652, 39628511647893393, 39627646568498944, all at z 0.57–0.62.
- **Weak [O II]** (S/N 3.5 to 6.4): 39627646568498944, 39627703623619896, 39627658601958684, 39627823484244826, 39627781662837191.
- **Spectrum and photometry disagree:** 39633445428660322 (g 39 % high, i 12 % low), 39627658631319363 (g 18 %), 39633332190839632 (g 14 %), 39627823484244826 (g 13 %, i 8 %), 39632955076774776 (g 11 % low).
- **Pixels beyond 6σ:** 39627865750242818 (2), 39627658631319363 (1).
- **Dispersion unclear:** 39627865750242818 (359 STARLIGHT, 389 FastSpecFit, 231 ± 33 SDSS).
- Sky residuals at 5577 Å and at the camera join near 5800 Å (observed) are inside their errors.

## Code changes

- `scripts/desi_spectra.py` (new) writes `data/processed/desi_dr1/`; `scripts/download_desi_dr1.py` gets the resolution and dispersions.
- The notebook, `scripts/vast.py` and `scripts/run_register.py` accept `desi_dr1`.
- `tests/test_desi_spectra.py` (new).

## Checks

| Check | Result |
|---|---|
| Loader: units, frame, resolution, mask | 5 of 5 tests pass |
| Model on the CPU, all 30 | fast path on; ln L finite at the start and at 20 of 20 prior draws |
| Launcher dry run | accepts all 30, and both halves |
| Related tests before and after | same 7 failures in both, all older than this work |

`tests/test_benchmark_ceridwen_vast.py` was run only after the change: 13 of 13 pass.

## Cost and time, estimate before the launch

About **$0.6 to $1.0 and 1 to 1.5 h** on interruptible RTX 5090s, up to about 3 h if machines are lost.

- Measured: 199 narrow LEGA-C fits took a median of 78.5 s each (1449 pixels) and cost $3.64 for 6.98 GPU h; 337 wide LEGA-C fits took 153 s (3576 pixels).
- A straight line through these gives 112 to 156 s per DESI fit, 67 min for the 30.
- The high end assumes the same loss of machines as the 199 fits (11 of 21).

The launcher stops a run at $1. The 30 are therefore in two halves of 15, each spread over all redshifts (`experiment-1.json`, `experiment-2.json`; `experiment.json` has all 30).

## Launch commands

```bash
cd "/Users/liuhao/Downloads/Astro project"
O=results/desi-30-prep-2026-12-22
python3 scripts/experiment.py run $O/experiment-1.json --backend vast --gpu "RTX 5090" --output $O/run-1 --revision e1dd9883 &
python3 scripts/experiment.py run $O/experiment-2.json --backend vast --gpu "RTX 5090" --output $O/run-2 --revision e1dd9883 &
wait
```

Repeat a command with the same `--output` to resume it.

## How to read the outcome

**Good:** residuals look like noise over the whole window in all six bins, including 3520–3604 Å; the noise fraction is well below its upper limit of 10 % and does not change with redshift; the photometry agrees within its errors; the posteriors pass the check below.

**Bad:** residuals with the same shape in many galaxies (in the rest frame: the stellar model; in the observed frame: DESI calibration); the noise fraction at 10 %; fits that get worse towards one end in redshift; or only the galaxies flagged above fit badly, which points to the data. For scale, the wide SDSS fits had χ² per pixel of 1.21 blue of 4728 Å and 1.07 red of it.

**Before any fit is accepted, look at all 30 posteriors by eye.** Flag, and keep in the sample, any with:

- age piled up at 15 Gyr or at the young end, or older than the Universe at that redshift (Planck18 as a reference only);
- [Z/H], [α/Fe], [C/Fe], [N/Fe] or dust against a prior edge;
- dispersion far from the STARLIGHT value;
- two separate peaks, or a star formation history with a sudden burst that the spectrum does not show.

The test gives no clock result: 30 galaxies are too few, and dispersion is not matched.
