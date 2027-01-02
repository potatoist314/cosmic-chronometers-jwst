# The story so far

2 January 2027. One screen, plain words. When a result changes the story, rewrite it here; do not add to the end.

The question: **can old galaxies that stopped forming stars work as clocks for the expanding Universe?**

If they can, galaxies seen a billion years later should look a billion years older. Call that a clock speed of 1. The goal is 1 to within about 10 %, in several surveys.

**The story so far:**

1. **One survey looks like a clock.** In LEGA-C, 468 galaxies run at 1.06 ± 0.34. But one patch of its sky gives 1.61 and the rest 0.64, and we can't explain that.
2. **The other surveys don't back it up.** DESI (0.38 ± 0.21) and JWST (0.50 ± 0.11) look too slow. SDSS (1.26 ± 0.48) and GAMA (0.60 ± 0.64) are too uncertain to say.
3. **The light doesn't tell us well enough when the stars formed.** Our starting guess fills the gap. Loosening that guess moves LEGA-C from 0.94 to 1.26.
4. **The same kind of fit does better on what galaxies are made of.** In 543 DESI galaxies, those with faster-moving stars have more metals, alpha elements, carbon and nitrogen. Published SDSS work finds close to the same rise in metals and alpha. Our own SDSS fits miss the alpha part.

So the answer right now is: **we haven't shown that they work as clocks. The ages still depend too much on how we measure them.**

**The hole is in step 2.** We don't know why the surveys disagree. Five galaxies are in both DESI and SDSS, and DESI makes them about 3 billion years younger. One galaxy can't have two ages, so at least that gap comes from the measurement.

**Refitting those five DESI spectra with the SDSS settings would narrow it down.** It has not been run, and it could go two ways:

- **The gap closes.** Our settings made it, and refitting more of DESI might fix its slow clock.
- **The gap stays.** Those settings aren't the cause, and the DESI spectra themselves become the main suspect.

**The population trends (step 4) could fit in two ways.** This is open, for Liu Hao to decide:

- **As a check on the clock.** A clock needs near and far galaxies to be the same kind, and what they are made of could test that. It can't yet: DESI sees only the centre of near galaxies and most of far ones, which could look like a real change.
- **As a second result beside it.** The trends themselves are mostly known. Fitting photometry and spectra together with this new stellar grid, for a whole population, looks new. It doesn't need the clock to work.

## Where each number comes from

Clock speed: Gyr of mass-weighted age gained per Gyr of cosmic time (Planck), age bins that assume no cosmology, each survey on its own. Errors are statistical and measured systematic added in quadrature. The choice of stellar models is not in them, and some tests are missing for DESI and JWST.

| Step | Source |
|---|---|
| 1 | `results/legac-systematics-2026-12-26/clock.csv` (1.06 ± 0.17 ± 0.29, polynomial order 10; order 6 gives 1.07). Sky patch: `notes/weekly/2026-12-24.md`, 25 December; statistical errors 0.23 and 0.22, noticed after the fits. |
| 2 | `results/survey-systematics-2026-12-26/*/clock.csv`. Five shared galaxies: `results/desi-long-range-2026-12-29/both.csv`, 3.1 ± 0.5 Gyr. A shift that is equal for every galaxy would leave a clock unchanged; whether this one is equal is not known. |
| 3 | `results/legac-cosmos2020-prep-2026-12-24/prior_width.csv`, prior width 0.2 to 0.5 dex. |
| 4 | `results/population-trends-2027-01-01/FINDINGS.md`. Errors there are statistical only. Published slopes: Thomas et al. 2010, arXiv:0912.0259, eq. 1. |
| "Looks new" | Literature check of 1 January 2027: one galaxy found (Park et al. 2026, arXiv:2611.38147). Not an exhaustive search. |
