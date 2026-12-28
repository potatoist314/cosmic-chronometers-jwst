# DESI full sample: where each run is and how to start it

**PAUSED since 2026-12-26, no fit has finished. Do not start it.** Liu Hao: "yes pause until settled" (the order of the calibration polynomial). The folder is ready for order 18 since 2026-12-28.

- Order: every `experiment.json` has `calibration_order` "auto", one order per 100 Å of fitted rest-frame range. A dry run of all 17 parts at revision `06fc8a4f` gives order 18 for each of the 543 galaxies.
- `part-1` holds the first 10 galaxies and tests the upload and the cost. `part-2` to `part-16` hold the other 503. `part-17` is the pilot's 30 galaxies again: their fits have order 10.
- Fits: `part-N/run/fits/desi_cn_free_age15_wide/<id>-<id>/`. Log of a part: `part-N/driver.log`. Log of the starter: `driver.log`. The machines are Vast RTX 5090 rentals.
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

Not in any part (16 galaxies). The lead decided to fit them at the end, with a flag: cosmic rays masked with one rule from the data alone, and FastSpecFit dispersion / 1.15 where it is a real measurement. This is not done yet.

- No STARLIGHT velocity dispersion, so the dispersion prior cannot be made: 2842514524471298, 2842527090606081, 2842594031697922, 2842599639482372, 2843375531196418, 39627805851389652, 39627841582665184.
- A pixel more than 8 sigma from the template (cosmic ray left in the spectrum): 2843005354508291, 39633362129781579, 39628149075479853, 2843520167575553, 39633038207879512, 39628516798500545, 39627865754441145, 39627739661080065, 39627694786219799.
