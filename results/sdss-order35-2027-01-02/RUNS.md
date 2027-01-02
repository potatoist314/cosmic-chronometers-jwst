# 60 SDSS galaxies at polynomial order 35

Liu Hao, 2 January 2027: "go run the polynomial refits!". On all 501, the same day: "if it looks sane go ahead."

- The 60 galaxies of `results/sdss-noise-clock/legac1` to `legac6`. Only `calibration_order` differs from their fits in `results/sdss-500-2026-11-26` (10): `auto` gives 35, and 34 for two galaxies. `log_f_calib` keeps the lower limit 0.1 % and the sampler 33 steps, as in those fits.
- Source `9f08eab3`; Ceridwen is the same commit as for the order 10 fits (`84dff70b`).
- Launched 17:19, two parts of 30, process numbers 13267 and 13798, logs `part-1/driver.log` and `part-2/driver.log`.
- Resume (N = 1, 2), from the research folder:

```bash
nohup caffeinate -i python3 scripts/experiment.py run results/sdss-order35-2027-01-02/part-N/experiment.json --gpu A100 --wait-minutes 30 --output results/sdss-order35-2027-01-02/part-N/run >> results/sdss-order35-2027-01-02/part-N/driver.log 2>&1 &
```

- Comparison with order 10: `compare.py`.
