# DESI full sample: where each run is and how to resume it

- Fits: `part-N/run/fits/desi_cn_free_age15_wide/<id>-<id>/`. Log of a part: `part-N/driver.log`. Log of the starter: `driver.log`.
- Pilot fits (30 galaxies): `../desi-30-prep-2026-12-22/run-1`, `run-2`, `run-3`. Settings are the same.
- `part-1` holds the first 10 galaxies, `part-2` to `part-16` the other 503. The machines are Vast RTX 5090 rentals.

Start or resume (complete parts and finished fits are skipped):

    nohup nice -n 5 python3 results/desi-full-2026-12-26/run_parts.py --jobs 4 --budget 16 part-1 part-2 part-3 part-4 part-5 part-6 part-7 part-8 part-9 part-10 part-11 part-12 part-13 part-14 part-15 part-16 >> results/desi-full-2026-12-26/driver.log 2>&1 &

- `--budget` counts all parts in this folder. Vast credit at the start was $17.79.
- To stop: end the `run_parts.py` process and its `--one` children with SIGTERM. Each child destroys its own rental. Then check `vastai show instances`.

Not in any part (16 galaxies, waiting for a decision):

- No STARLIGHT velocity dispersion, so the dispersion prior cannot be made: 2842514524471298, 2842527090606081, 2842594031697922, 2842599639482372, 2843375531196418, 39627805851389652, 39627841582665184.
- A pixel more than 8 sigma from the template (cosmic ray left in the spectrum): 2843005354508291, 39633362129781579, 39628149075479853, 2843520167575553, 39633038207879512, 39628516798500545, 39627865754441145, 39627739661080065, 39627694786219799.
