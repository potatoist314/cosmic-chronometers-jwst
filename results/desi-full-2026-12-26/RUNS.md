# DESI full sample: where each run is and how to start it

**Running since 2026-12-28 at order 18.** Liu Hao, 28 Dec: "go ahead with desi as well", then "just finish desi". `mask_bad_data` is off. Cost limit: $30 for this folder, from the existing Vast credit.

Where the fits are, always `<part>/run/fits/desi_cn_free_age15_wide/<id>-<id>/`:

- `part-1` (10 fits, complete), `part-2` to `part-9` (120 fits) and `rest-01` to `rest-04` (21 fits) stopped early. `part-10` to `part-17`, `rest-05` to `rest-07` and `own-01` have no fit. They stay because their cost counts.
- `proof` (3 fits) tested the self-running rental.
- `solo-01` to `solo-10` hold the other 389 galaxies, the pilot's 30 and z > 0.3 first. `make_rest.py` made them.

Start or resume (process 24822 since 2026-12-29 00:00; logs `driver.log` and `<part>/driver.log`):

    cd "/Users/liuhao/Downloads/Astro project" && nohup caffeinate -i nice -n 5 ceridwen/.venv/bin/python results/desi-full-2026-12-26/run_parts.py --budget 30 --jobs 8 solo-01 solo-02 solo-03 solo-04 solo-05 solo-06 solo-07 solo-08 solo-09 solo-10 >> results/desi-full-2026-12-26/driver.log 2>&1 < /dev/null &

- One rental fits its whole part alone. This Mac uploads, then only collects, so it can sleep. The same command continues after a break: finished fits are skipped, and a rental in use is found again.
- A rental without a running fit for 25 minutes stops itself, and each stops after 3 hours. It uses the key that Vast gives each instance for itself. A stopped rental costs its disk only. The driver starts it again, collects the fits and destroys it.
- To stop: end `run_parts.py` and its `--one` children with SIGTERM. Each child destroys its own rental. Then check `vastai show instances`.

Why the first way failed on 28 December: this Mac slept with its lid closed (19:15 to 22:20) while the rentals waited for it and billed, interruptible rentals were lost to higher bids 32 times, and eight uploads at once timed out. $10.40 gave 151 fits. On a self-running rental a fit takes about 1.9 minutes, against 2.3 to 3.5 before, because all fits of the part share one Python process.

Upload: 222 MB for each rental. `pack_upload.py` makes the files in `upload/` (not in Git). The rental gets Ceridwen from GitHub and the published grid from Zenodo.

Checked on this Mac on 2026-12-28, with a local folder in place of the rental and the real downloads: all 39 input files, the grid, Ceridwen and sedpy_jax are the same as the originals, and the notebook's data cells run from the uploaded files alone.

Not in any part (16 galaxies). They stay out until Liu Hao chooses a rule for them.

- No STARLIGHT velocity dispersion, so the dispersion prior cannot be made: 2842514524471298, 2842527090606081, 2842594031697922, 2842599639482372, 2843375531196418, 39627805851389652, 39627841582665184.
- A pixel more than 8 sigma from the template (causes in the next section): 2843005354508291, 39633362129781579, 39628149075479853, 2843520167575553, 39633038207879512, 39628516798500545, 39627865754441145, 39627739661080065, 39627694786219799.

## Trial of `mask_bad_data` on DESI, 2026-12-28

Recommendation: leave it off for DESI as it is now. The spectrum test finds the large spikes, but the band test removes a real band, WISE W1, from most galaxies above z = 0.3. Liu Hao decides. No fit was run, so the effect on the clock is not measured.

![Right and wrong cases of the rule](bad_data_check.png)

All 559 galaxies: parts 1 to 16, the pilot's 30 and the 16 held back. Counts are pixels that the fit uses.

| What the rule masks | Galaxies | Pixels or bands | By eye |
|---|---|---|---|
| Spikes in the 9 galaxies over 8 sigma | 8 of 9 | 41 pixels | right |
| Spikes and drops in other galaxies | 5 | 15 pixels | right |
| [O II] emission of the galaxy | 2 | 11 pixels | real |
| Absorption lines, and the edge at 4317 Å rest | 10 | 31 pixels | real |
| W1 band | 188 | 188 bands | real |

- **W1.** Masked in 0 of 327 galaxies below z = 0.247 and in 144 of 157 above z = 0.35. There is no band between z and W1, so the peak of the old stellar light looks like an outlier. The pilot fits used W1: in the 16 pilot galaxies that would lose it, the data are within 0.9 sigma of the fit, 2 % above it on average.
- **Real absorption.** All 10 galaxies are at z < 0.09, where S/N is highest (29 to 63). They lose 3 or 4 pixels each.
- **Missed.** 39633362129781579 keeps three bad pixels beside a gap in the data. The worst is 8.5 sigma but only 26 % from the running median, and the rule needs 30 %.
- **Left in.** 71 galaxies keep a pixel 5 to 8 sigma from the template (one, above, over 8). Many are at the same observed wavelengths in different galaxies (5578, 5891 to 5898, 6563, above 7500 Å), so they come from the sky.
- **The pilot.** No pilot galaxy loses a spectrum pixel; 16 of 30 lose W1.

The 9 galaxies are not all cosmic rays:

- 3 have a narrow spike like a cosmic ray: 2843005354508291, 39628149075479853, 2843520167575553. 39633362129781579 has the bad pixels beside a gap.
- 3 have emission lines of a second galaxy in the fibre: 39628516798500545 (z = 0.537: [O II], H-beta, [O III]), 39627694786219799 (z = 0.882: the same lines) and 39627739661080065 (z = 0.571: [O II], [O III], weak H-beta). Masking the lines leaves that galaxy's continuum in the spectrum.
- 39633038207879512 has H-alpha, [N II] and [S II] at redshift zero, and 39627865754441145 has the [O I] 5577 sky line.

If he wants one written rule for all galaxies, the test that found the 9 is a candidate: more than 8 sigma from the template times polynomial, outside the emission lines. On the 559 it finds all 9 and no real absorption, but it needs a template. The repeated sky positions could go in `sky_lines_air`.

Files: `bad_data_check.py` makes `bad_data_galaxies.csv` (one row per galaxy) and `bad_data_pixels.csv` (each masked run and each run over 5 sigma). `bad_data_figure.py` makes the figure.
