# The story so far

2 January 2027. One screen, plain words. When a result changes the story, rewrite it here; do not add to the end.

The question: **can old galaxies that stopped forming stars work as clocks for the expanding Universe?**

If they can, galaxies seen a billion years later should look a billion years older. Call that a clock speed of 1. The goal is 1 to within about 10 %, in several surveys.

**The story so far:**

1. **One survey looks like a clock.** In LEGA-C, 468 galaxies run at 1.07. The full error was ±0.34 when last measured, on the fits before the current ones. But one patch of its sky gives 1.61 and the rest 0.64, and we can't explain that.
2. **The other surveys don't back it up.** DESI (0.38 ± 0.21) and JWST (0.50 ± 0.11) look too slow. SDSS (1.26 ± 0.48) and GAMA (0.60 ± 0.64) are too uncertain to say.
3. **The clock speed changes with how we measure it.** The same 60 SDSS galaxies run at 1.38 when we fit most of the visible spectrum and at 0.15 when we fit only a shorter, bluer part. (Nobody has checked those shorter fits by eye.) They drop to 0.35 when the smooth curve that corrects the spectrum's shape is allowed more wiggles. Our starting guess about when the stars formed matters too: loosening it moves LEGA-C from 0.94 to 1.26.
4. **The same kind of fit does better on what galaxies are made of.** In 543 DESI galaxies, those with faster-moving stars have more metals, carbon, nitrogen and alpha elements (such as magnesium). Published SDSS work finds close to the same rise in metals and alpha elements. Our own SDSS fits miss the alpha part.

So the answer right now is: **we haven't shown that they work as clocks. The ages still depend too much on how we measure them.**

**The hole is in step 2.** We don't know why the surveys disagree. The part of the spectrum we fit is not the whole reason: it moves SDSS a lot, but giving DESI the wider range leaves its clock where it was. Liu Hao's idea is an error in age that changes with distance. Noise does exactly that, but it speeds SDSS up and slows DESI down, and taking it out still leaves DESI and JWST near 0.6. Five galaxies are in both DESI and SDSS, and DESI makes them about 3 billion years younger. One galaxy can't have two ages, so at least that gap comes from the measurement.

**Refitting those five DESI spectra with the SDSS settings would narrow it down.** It has not been run, and it could go two ways:

- **The gap closes.** Our settings made it, and refitting more of DESI might fix its slow clock.
- **The gap stays.** Those settings aren't the cause, and the DESI spectra themselves become the main suspect.

**The population trends (step 4) could fit in two ways.** This is open, for Liu Hao to decide:

- **As a check on the clock.** A clock needs near and far galaxies to be the same kind, and what they are made of could test that. It can't yet: DESI sees only the centre of near galaxies and most of far ones, which could look like a real change.
- **As a second result beside it.** The trends themselves are mostly known. Fitting brightnesses and spectra together with these new stellar models, for a whole population, looks new. It doesn't need the clock to work.

## Where each number comes from

Clock speed: Gyr of mass-weighted age gained per Gyr of cosmic time (Planck), age bins that assume no cosmology, each survey on its own. Errors are statistical and measured systematic added in quadrature. The choice of stellar models is not in them, and some tests are missing for DESI and JWST.

| Step | Source |
|---|---|
| 1 | Current fits (order 6 of the smooth curve that corrects the spectrum's shape): `results/legac-order6-2026-12-28/clock.csv`, 1.07 ± 0.17, scatter between galaxies only. Fits before (order 10): `results/legac-systematics-2026-12-26/clock.csv`, 1.06 ± 0.17 ± 0.29. Sky patch, also order 10: `notes/weekly/2026-12-24.md`, 25 December; statistical errors 0.23 and 0.22, noticed after the fits. |
| 2 | `results/survey-systematics-2026-12-26/*/clock.csv`. DESI range: 60 galaxies at two redshift ends, 3520 to 5345 Å against 3604 to 7079 Å, change +0.01 ± 0.09 (`results/desi-long-range-2026-12-29`). Five shared galaxies: `results/desi-long-range-2026-12-29/both.csv`, 3.1 ± 0.5 Gyr. A shift that is equal for every galaxy would leave a clock unchanged; whether this one is equal is not known. |
| Noise | Change of the clock when every spectrum gets the same signal-to-noise weight: SDSS -0.35 ± 0.02, GAMA -0.17 ± 0.05, LEGA-C -0.04 ± 0.04, JWST +0.05 ± 0.02, DESI +0.19 ± 0.01 (`noise_trend` in the two `budget.csv` files of the systematics folders). Less weight pulls ages towards the average of the starting guess, 6.4 Gyr, so this is a test and not a better age. |
| 3 | SDSS 60: 1.38 ± 0.22 over 3604 to 7079 Å, 0.15 ± 0.19 over 3809 to 5295 Å, change -1.23 ± 0.22, scatter between galaxies only (`results/sdss-noise-clock/legac1` to `legac6`, arm `lowz`; recomputed 2 January 2027). No record of an eye check. Correction curve: order 10 to 35, 1.38 to 0.35 ± 0.18, change -1.03 ± 0.17, all 60 checked by eye (`results/sdss-order35-2027-01-02`). LEGA-C also changes with range, 0.97 to -0.59 in 347 galaxies, but there the fitted range changes with redshift and two brightness catalogues are mixed, so it is not used above. Starting guess: `results/legac-cosmos2020-prep-2026-12-24/prior_width.csv`, width of the star formation history prior 0.2 to 0.5 dex. |
| 4 | `results/population-trends-2027-01-01/FINDINGS.md`. Errors there are statistical only. Published slopes: Thomas et al. 2010, arXiv:0912.0259, eq. 1. |
| "Looks new" | Literature check of 1 January 2027: one galaxy found (Park et al. 2026, arXiv:2611.38147). Not an exhaustive search. |
