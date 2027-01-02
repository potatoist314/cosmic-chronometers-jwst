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

## Result

Finished 17:46, 60 of 60, $2.52 of free credit (profile `nonnoxer`). A fit takes 118 s, against 123 s at order 10.

- **Clock:** 1.38 ± 0.22 at order 10, 0.35 ± 0.18 at order 35, paired change -1.03 ± 0.17. Least-squares slope of the mass weighted age against the Planck18 age of the Universe, age bins to 15 Gyr that assume no cosmology. Errors: resampling of the galaxies only, no systematics.
- **Ages:** -1.72 ± 0.18 Gyr on average; -2.59 below z = 0.15, -1.06 above z = 0.2. The error of one age grows from 1.01 to 1.33 Gyr.
- **Trade-off:** dust optical depth +0.100 ± 0.004, higher in all 60, and a greyer dust curve (slope +0.22 ± 0.03). [Fe/H] -0.030 ± 0.007, [alpha/Fe] -0.035 ± 0.005, [C/Fe] -0.086 ± 0.008, [N/Fe] +0.052 ± 0.018. Correlation of the age change with the change in dust -0.74, in metallicity 0.04.
- **Fit quality:** spectral chi2 per pixel 1.04 to 0.97 at the same noise floor, lower in all 60. Photometry chi2 +0.30 ± 0.21. Mean change in ln evidence -2 ± 6, so neither order is preferred over the sample.
- **What the curve follows:** the mean difference of the two curves repeats at fixed rest wavelength (58 % of its variance over 3650-7000 Å rest, 55 % over the whole saved grid, from `curves.npz`; 12 % at fixed observed wavelength, the same as with shuffled redshifts). An instrument error would be expected to repeat at fixed observed wavelength. Largest near 3800 Å, C2 4668, Hbeta and Mg b. The step over the 4000 Å break changes by 2.3 ± 0.4 % (3850-3915 against 4000-4100 Å), with no correlation with the age change.
- **By eye:** all 60 spectra, photometry and posteriors looked at; no failed fit (`review/notes.csv`). One band is off by more than 2 sigma (galaxy 59, u, 2.8). Dust slope at its upper limit in 4.
- This does not show which order is right. Figure: `curves.png`.
- Outside review by a second model, 2 January 2027: passed; it reproduced the clock change and the 55 % and 12 %.
