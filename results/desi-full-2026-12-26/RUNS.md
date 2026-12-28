# DESI full sample: where each run is and how to start it

**Running since 2026-12-28.** Liu Hao, 28 Dec: "go ahead with desi as well". Part-1 is complete: 10 of 10 fits at order 18, 88 to 132 s of sampling each, $0.193. Parts 2 to 17 started at 16:03, 8 at once, process 16630. Log of the starter: `driver.log`. `mask_bad_data` is off.

- Order: every `experiment.json` has `calibration_order` "auto", one order per 100 Å of fitted rest-frame range. A dry run of all 17 parts at revision `06fc8a4f` gives order 18 for each of the 543 galaxies.
- `part-1` holds the first 10 galaxies and tests the upload and the cost. `part-2` to `part-16` hold the other 503. `part-17` is the pilot's 30 galaxies again: their fits have order 10.
- Fits: `part-N/run/fits/desi_cn_free_age15_wide/<id>-<id>/`. Log of a part: `part-N/driver.log`. Log of the starter: `driver.log`; process 55391. The machines are Vast RTX 5090 rentals.
- `part-1-stopped/` is the first try of 2026-12-26 at order 10: 5 rentals, $0.31, no fit. `--budget` still counts it.
- Pilot fits at order 10: `../desi-30-prep-2026-12-22/run-1`, `run-2`, `run-3`. All other settings are the same.

Start, when he says so. It fits part-1 first, and goes on only if all 10 fits are back:

    cd "/Users/liuhao/Downloads/Astro project" && nohup nice -n 5 sh -c 'R="ceridwen/.venv/bin/python results/desi-full-2026-12-26/run_parts.py --budget 16"; $R --jobs 1 part-1 && $R --jobs 4 part-2 part-3 part-4 part-5 part-6 part-7 part-8 part-9 part-10 part-11 part-12 part-13 part-14 part-15 part-16 part-17' >> results/desi-full-2026-12-26/driver.log 2>&1 &

- The same command resumes: complete parts and finished fits are skipped. Use this Python; the `python3` of pyenv has no `lzma`, which the upload needs.
- `--budget` is in USD and counts all parts in this folder. Vast credit on 2026-12-26 was $17.45. At the pilot's cost ($0.31 for 14 fits, order 10) 543 fits are about $12.
- To stop: end the `sh`, the `run_parts.py` process and its `--one` children with SIGTERM. Each child destroys its own rental. Then check `vastai show instances`.

Upload: 222 MB for each rental, in parallel. `pack_upload.py` makes the files in `upload/` (not in Git). The rental gets Ceridwen from GitHub and the published grid from Zenodo.

Checked on this Mac on 2026-12-28, with a local folder in place of the rental and the real downloads: all 39 input files, the grid, Ceridwen and sedpy_jax are the same as the originals, and the notebook's data cells run from the uploaded files alone.

Not tested yet:

- the upload to a rental from start to end (the first try stopped in it),
- a fit at order 18, its time and its cost: no stored fit has an order above 10,
- `clock.py`: it has never run, and it needs `review/galaxies.csv` of parts 1 to 17, without the pilot's old fits.

Not in any part (16 galaxies). The lead decided to fit them at the end, with a flag: bad pixels masked with one rule from the data alone, and FastSpecFit dispersion / 1.15 where it is a real measurement. This is not done yet.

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
