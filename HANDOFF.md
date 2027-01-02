# Handoff: Astronomy lead to the Astronomy project

30 December 2026, 15:15. Branch `absorption-mask`, level with GitHub at `2b81aea4` before this file. The full record of the week is `notes/weekly/2026-12-24.md`; dated facts are in `notes/learned.md`. This page has what those two do not say, or what is easy to miss. The repository is public.

**Running or rented now: nothing.** No Vast instance, no container in the three Modal profiles, no local fit. The only live process is the wiki publisher (`scripts/publish_wiki.py --watch`), which stays.

**The story in one screen:** `notes/storyline.md` (question, what is shown, the hole, what comes next). Rewrite it there when a result changes it.

## Where the clocks stand

Age gained per Gyr of cosmic time (1 = Planck), mass weighted, cosmology independent, ± statistical ± systematic.

| Survey | Galaxies | Clock |
|---|---|---|
| LEGA-C, polynomial order 10 | 468 | 1.06 ± 0.17 ± 0.29 |
| LEGA-C, order 6 (the new rule) | 468 | 1.07 ± 0.17, systematic not measured again |
| SDSS | 501 | 1.26 ± 0.08 ± 0.47 |
| GAMA | 190 | 0.60 ± 0.12 ± 0.62 |
| DESI, order 18 | 543 | 0.38 ± 0.03 ± 0.20 |
| JWST | 57 | 0.50 ± 0.09 ± 0.05 |

## Waiting for Liu Hao

All of these were asked. Do not ask again unless they bring the subject up or the work needs it.

1. **Refit the five galaxies that DESI and SDSS both observed**, with the SDSS settings (order 10, noise floor limit 0.1 %, u band, 33 steps; about $0.50 on Vast). DESI makes them 3.1 ± 0.5 Gyr younger. If the gap closes, the settings cause it; if not, the spectra do. Asked 29 December, no answer. Table: `results/desi-long-range-2026-12-29/both.csv`.
2. **Paper: a tight number that relies on a simple history, or a wider one that does not?** No answer.
3. **A rule for the 16 DESI galaxies held back** (9 with bad pixels or stray lines, 7 without a velocity dispersion). Suggested: mask pixels more than 8 sigma from template times polynomial, outside emission lines. `mask_bad_data` stays off for DESI: it removes WISE W1 above z = 0.3.
4. **What counts as systematic error.** The choices are under "Your call" on the two pages in `results/legac-systematics-2026-12-26/` and `results/survey-systematics-2026-12-26/`.
5. **Paper:** an H(z) value or not, and the title.
6. **Smaller:** the prior width of each polynomial term at high order; the 4 LEGA-C galaxies with spectra far too faint (M20_84014, M19_36470, M31_256863, M3_122001); the sMILES test; the 72 simulated LEGA-C fits; SDSS without the u band.

Already answered, so do not reopen: LEGA-C uses COSMOS2020 only ("my final decision to just use cosmos2020 for a uniform clock"); no new Planck fits; no joining of surveys in one clock ("i dont trust cross survey joining. but trends across surveys i would find interesting"); the stellar models are the α-enhanced grid of Park et al.

## Unfinished

- **Ready but not sent to them:** the fit viewer (`results/fit-viewer-2026-12-26/survey-fits.html` and four videos, one per survey) and the survey systematics page, which now includes DESI. Frame counts and a few frames were checked; no video was played to the end.
- **For Sandro to confirm:** that the polynomial rule (order = range / 100 Å) uses the rest-frame range. Liu Hao: "rest frame i believe."
- **Paper** (`paper/main.tex`; the long record is `paper/record/record.tex`): not updated with the systematics, order 6 or the full DESI run. It waits until Liu Hao has seen the systematics. LEGA-C is the main text, other surveys are short appendices, GPT 6.3 writes the prose. Two commits of an earlier prose draft are in the worktree `paper-prose`, not merged.
- **SED modelling skill:** the 1 % noise floor rule lacks its warning for galaxies with a wrong flux scale (`learned.md`, 28 December). Skills get only what Liu Hao agrees to.
- **Not explained:** why DESI is flat (the wavelength range is ruled out); why the LEGA-C age shift jumps between redshift slices.
- **Ideas parked until they lead:** GAMA from first principles, the 4000 Å break for SDSS, a short-burst history, MaNGA centre against whole galaxy, the carbon band near 4668 Å, a refit with metallicity at least solar.
- **Telescope:** the skill copy on astro and the agent box is behind. Run `sync.sh` when Liu Hao says astro is on.
- **JWST masking:** parked until the human masks arrive (`~/Downloads/JWST_mask/RESUME.md`).

## Slides for the next Sandro meeting

- **No deck for the week of 31 December.** Liu Hao, 30 December: "no need to make the sldies". The Thursday 20:00 message needs no action that day. The notes below are for the next deck they ask for.
- The date is not known. Liu Hao said "no meeting on at friday" for 25 December. This Friday is New Year's Day, and their calendar shows no Sandro meeting up to 15 January. The Thursday 20:00 message comes in any case.
- One new deck for the week, never merged into an older one. The deck of 24 December was made but not shown at a meeting. Two of its slides are out of date: LEGA-C (515 galaxies on mixed photometry) and DESI (30 galaxies). They edit decks by hand, so leave that deck alone unless they ask.
- Suggested, all from stored results: (1) the DESI clock with 543 galaxies; (2) LEGA-C with both errors; (3) the DESI range test; (4) at most three questions: rest frame or observed for the polynomial rule, why DESI is 3 Gyr younger than SDSS for the same galaxies, tight or wide number.
- Figures: `results/desi-full-2026-12-26/review/clock/age-vs-redshift.svg` (its title is a run name; relabel it), the figures inside the LEGA-C systematics page, `results/desi-long-range-2026-12-29/short-long.png`.
- Then: the `sandro-weekly-slides` skill, `harsh-reader`, and `~/.claude/scripts/weekly-slides/CLAUDE.md`. The skill still describes one running deck in places; "separate deck each time, dont merge weeks" (23 December) is newer.
- The Thursday question session comes before a Sandro meeting. With no meeting, skip it unless they ask.

## Reports and nights

- **No daily report.** Liu Hao, 30 December: "remove daily report from all old overseers and don't reintroduce in projects". Astronomy has no timer for one; the only daily page is `notes/daily/2026-12-22.html`.
- No automatic night work for the old Astronomy lead. Liu Hao, 31 December: "you can cancel overnight work on all overseers i migrated to projects". The project has no nightly schedule.

## Uncommitted files in the main folder

None is finished work of this lead, so none was committed. Do not revert or clean any of them.

| Files | Whose |
|---|---|
| `scripts/publish_wiki.py` | Unknown. **The live publisher was started from this version**; reverting it changes the wiki at its next restart. |
| Notebook (`logzsol_min`), `tests/test_emission_line_marginalisation.py`, `tests/test_logzsol_min.py` | A GAMA helper of this lead, 3 December, for the parked metallicity refit. The first test change serves the last file. Off by default. |
| `scripts/clock_report.py` (SDSS noise test) | Not traced; it reads `results/sdss-noise-clock`. |
| `wiki/research/direction.md` | Not traced. The wiki sync also writes this file. Never edit it by hand. |
| `scripts/clock_viewer.html`, `.gitignore`, `uv.lock`, two wiki notes, five files in `archive/` | Not traced. They all carry the same second, 21 December 23:15:22, so that date is a bulk write by Git, not the edit. |

`experiment.py` reads settings from the committed notebook, so `logzsol_min` cannot be used in a run until it is committed.

## Traps

- DESI and SDSS ages must not be compared directly until item 1 is settled.
- Fits before 26 December used order 10. Read the order from the fit file, not the manifest.
- LEGA-C needs `photometry: cosmos2020_classic`; the default is COSMOS2025.
- Use Vast for paid fits. The Modal profile `initalincrease` went over its monthly limit in December, not through this work. Rent only with Liu Hao's ask, and destroy only your own instances: other jobs rent too (`sdf-*`).
- A closed lid stops a run that the Mac drives. Vast fits already pulled are safe.
- Never `git stash`, `reset --hard`, `checkout --` or `clean` in the main folder. Several worktrees hold unmerged commits (`swarm-throughput` 32, `swarm-sampler` 27, `calibration-polynomial` 8).
- `zsh` stops on a pattern that matches nothing, and the Mac has no `timeout` command.
- Liu Hao reads two or three plain lines. Longer replies got "sorry, less claudish". Send HTML files, never path links.
