# 60 SDSS galaxies at polynomial order 35

Liu Hao, 2 January 2027: "go run the polynomial refits!". On all 501, the same day: "if it looks sane go ahead."

- The 60 galaxies of `results/sdss-noise-clock/legac1` to `legac6`. Only `calibration_order` differs from their fits in `results/sdss-500-2026-11-26` (10): `auto` gives 35, and 34 for two galaxies. `log_f_calib` keeps the lower limit 0.1 % and the sampler 33 steps, as in those fits.
- Source `9f08eab3`; Ceridwen is the same commit as for the order 10 fits (`84dff70b`).
- Colab had no free A100 from 17:20 to 17:32, so the run is on Modal free credit. Launched 17:33, process number 72471, log `sixty/driver.log`.
- Resume, from the research folder:

```bash
nohup caffeinate -i python3 scripts/experiment.py run results/sdss-order35-2027-01-02/sixty/experiment.json --gpu A100-40GB --backend modal --output results/sdss-order35-2027-01-02/sixty/run >> results/sdss-order35-2027-01-02/sixty/driver.log 2>&1 &
```

- Comparison with order 10: `compare.py`.
