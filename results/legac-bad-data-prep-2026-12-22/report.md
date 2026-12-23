The 74 refits are in and all pass. The clock hardly moves: every change is smaller than its own error.

**Page:** `/Users/liuhao/Downloads/Astro project/results/legac-bad-data-prep-2026-12-22/refit.html`

**Mass weighted clock, cosmology independent bins (1 = Planck18)**

| sample | galaxies | refitted | old | new | paired change |
|---|---|---|---|---|---|
| current 347 | 347 | 45 | 0.973 ± 0.221 | 0.971 ± 0.219 | -0.003 ± 0.020 |
| all 546 | 546 | 74 | 1.136 ± 0.172 | 1.128 ± 0.170 | -0.007 ± 0.021 |
| under 10 % of mass formed in the last 1 Gyr | 514 old, 515 new | 70 | 1.075 ± 0.153 | 1.058 ± 0.150 | -0.017 ± 0.026 |

- Same estimator, seed and 10,000 resamples as before. With the old fits the script gives the stored 0.973, 1.136 and 1.075.
- The young mass cut gains M11_245325, M11_245864 and M11_215711, and loses M2_133501 and M18_181792, which now sit just above 10 %.

**Ages:** 7 of the 74 move by 1 Gyr or more, 24 by 0.5 Gyr or more. The mean change is -0.02 Gyr. The full list is at the end.

**By eye, all 74 beside the old fit**
- Repaired (10): M11_216353, M11_245325, M2_130012, M23_146184, M8_164459, M101_129358, M2_210716, M11_215711, M11_257455, M11_221163. M11_245325 now has finite predictions, and its false burst is gone.
- Bad data still in the spectrum (6): M3_106103 (4080-4200 Å), M9_214899 (4140-4180 Å), M11_245864 (dip at 4302-4308 Å, 11 pixels beyond 4σ), M30_65982 (peak at 4480-4490 Å), M8_119022 (noisier than its errors redward of 4417 Å), M18_181792 (noisy throughout, error floor at its 10 % limit).
- Photometry still off, a band at 4σ or more (9): M8_150848 (IA679 +6.5σ), M101_125244 (CFHT u 9301 -5.9σ), M7_143565 (Y +5.8σ), M7_124875 (IRAC ch1 -5.4σ), M18_181792 (F814W -5.2σ), M11_217260 (IA679 +5.1σ), M2_210940 (F814W -5.0σ, error floor 9.8 %), M3_109352 (F814W -4.6σ), M5_129897 (F814W -4.2σ).
- Young, 10 % of mass in the last 1 Gyr or 25 % in the last 2 Gyr (6): M18_95324 (40 % in 1 Gyr), M101_125244 (15 %), M2_133501 (10 %), M18_181792 (10 %), M5_238668 (37 % in 2 Gyr), M7_152125 (25 % in 2 Gyr).
- Half or more of the mass in the oldest bin, 12.75-15 Gyr (3): M2_184916 (94 %, age 13.5 Gyr), M6_169076 (55 %), M2_210716 (51 %).
- Two age peaks (4): M5_238668, M6_169076, M2_210716, M16_103417. M19_36470 has two peaks in [Fe/H], mass and dust.
- Low [Fe/H], 84th percentile under -0.55 (5): M19_36470 (-0.98), M30_65982 (-0.73), M2_210716 (-0.71), M16_103417 (-0.69), M16_25285 (-0.66).
- More than 20 % of the posterior in the outer 5 % of the prior:
  - dust amount, upper edge: M23_158484, M21_196917, M2_210940
  - carbon, lower edge: M2_128648, M24_187501
  - [α/Fe]: M3_109352 (lower), M18_181792 (upper)
  - nitrogen, upper edge: M24_187501, M101_129358
  - nitrogen, lower edge: M3_106103, M9_214899, M3_119700, M16_103417, M16_104408, M2_133501, M31_256863, M18_181792
  - dust slope, upper edge: M10_226298, M11_245864, M11_257455, M15_86363, M23_146184, M27_254451, M28_158128, M2_128648, M31_247498, M31_256863, M9_232890
  - UV bump, upper edge: M10_227516, M11_245864, M15_76336, M23_146184
  - spectrum error floor: M18_181792, M2_210940, M8_119022 (10 % limit), M19_36470, M31_256863 (1 % limit)
  - dispersion, lower edge: M11_215585, M8_164459
- Dispersion 2 or more catalogue errors low (4): M11_215585, M8_164459, M1_210210, M14_37219.
- High dust, 16th percentile of τ_V above 0.69 (5): M23_158484, M2_210940, M21_196917, M3_109352, M16_25285.
- Wavy residuals over the whole spectrum: M101_125244.
- 5 to 8 single pixels beyond 4σ (8): M5_238314, M3_119700, M101_129358, M2_133501, M16_104408, M9_232890, M7_152125, M18_95324.

**Settings:** the same as the old fits plus `mask_bad_data: true`, checked in the manifests of all 74. Code at commit 5faf79a9, RTX 5090.

**Spend:** $0.90 ($0.46 + $0.44). Both of my machines are destroyed; Vast lists no instance on the account.

**Files** in `/Users/liuhao/Downloads/Astro project/results/legac-bad-data-prep-2026-12-22/`: `clock.csv`, `ages.csv` (the 74, with t90 and young mass), `ages_546.csv`, `clock_refit.py`, `build_refit_page.py`, fits in `part-1/run` and `part-2/run`.

**Good to know**
- On the page, the age in each galaxy's heading comes from 400 posterior draws, as in the stored clock, and the corner plot uses the full posterior. They differ by up to 0.21 Gyr (M8_164459: 6.75 and 6.5), so age changes of about 0.2 Gyr or less are partly noise.
- The branch was not pushed (the launcher did not need it) and not merged.
- At the end of each run the launcher redraws its per-galaxy images and rebuilds the generated page `wiki/notes/run-register.md` by itself. No other wiki page changed, and no result depends on it.

**Not tested:** the page in Safari or on his phone, only in headless Chromium at 1200 and 400 px.

**Noticed, not done:** the pixel rule leaves part of wide defects in M11_245864, M30_65982, M3_106103 and M9_214899.

**Age of each refit, largest change first (Gyr)**

| galaxy | old | new | change |
|---|---|---|---|
| M11_216353 | 5.64 | 9.26 | +3.62 |
| M11_245325 | 12.51 | 9.35 | -3.17 |
| M2_130012 | 11.94 | 9.93 | -2.01 |
| M23_146184 | 5.99 | 7.99 | +2.00 |
| M8_164459 | 8.36 | 6.75 | -1.61 |
| M11_245864 | 11.15 | 9.63 | -1.51 |
| M101_129358 | 8.62 | 7.49 | -1.13 |
| M2_129596 | 9.02 | 9.92 | +0.90 |
| M15_76336 | 4.10 | 5.00 | +0.90 |
| M2_96621 | 9.78 | 10.66 | +0.88 |
| M9_214899 | 10.77 | 9.94 | -0.83 |
| M11_257455 | 7.29 | 6.50 | -0.80 |
| M28_158128 | 7.08 | 6.33 | -0.76 |
| M19_36470 | 9.81 | 9.07 | -0.74 |
| M2_210716 | 10.78 | 11.48 | +0.70 |
| M3_106103 | 10.49 | 9.80 | -0.69 |
| M15_89012 | 6.54 | 5.87 | -0.67 |
| M11_215711 | 6.32 | 6.98 | +0.66 |
| M2_128648 | 5.46 | 6.07 | +0.62 |
| M1_210210 | 8.47 | 9.00 | +0.54 |
| M11_221163 | 9.10 | 9.63 | +0.53 |
| M2_131869 | 7.23 | 7.75 | +0.52 |
| M14_37219 | 6.11 | 6.62 | +0.52 |
| M10_227516 | 10.34 | 9.83 | -0.51 |
| M2_130005 | 7.76 | 7.34 | -0.41 |
| M16_103417 | 10.37 | 10.76 | +0.39 |
| M18_181792 | 5.47 | 5.10 | -0.38 |
| M16_104408 | 9.19 | 8.82 | -0.37 |
| M5_239469 | 9.85 | 9.48 | -0.37 |
| M3_109352 | 8.45 | 8.80 | +0.35 |
| M2_134021 | 8.39 | 8.72 | +0.32 |
| M1_133783 | 9.03 | 8.71 | -0.32 |
| M8_150848 | 9.86 | 10.17 | +0.31 |
| M15_79563 | 5.67 | 5.37 | -0.30 |
| M5_129897 | 8.77 | 8.48 | -0.29 |
| M2_134391 | 9.29 | 9.57 | +0.29 |
| M101_125244 | 2.27 | 2.55 | +0.28 |
| M11_229551 | 8.29 | 8.56 | +0.27 |
| M7_143565 | 6.71 | 6.95 | +0.24 |
| M9_232890 | 8.97 | 8.75 | -0.22 |
| M7_151161 | 9.79 | 10.01 | +0.22 |
| M101_140050 | 7.42 | 7.63 | +0.21 |
| M2_210940 | 8.99 | 9.20 | +0.21 |
| M11_217260 | 10.93 | 10.72 | -0.21 |
| M7_124875 | 8.18 | 7.97 | -0.20 |
| M8_119022 | 8.53 | 8.70 | +0.17 |
| M2_132394 | 9.72 | 9.88 | +0.16 |
| M3_119700 | 7.86 | 8.01 | +0.16 |
| M7_152125 | 4.70 | 4.85 | +0.15 |
| M24_187501 | 9.90 | 9.76 | -0.14 |
| M101_205687 | 7.72 | 7.58 | -0.14 |
| M15_86363 | 8.36 | 8.49 | +0.13 |
| M11_259363 | 8.64 | 8.52 | -0.12 |
| M5_238580 | 10.79 | 10.91 | +0.12 |
| M7_122242 | 8.11 | 8.22 | +0.12 |
| M3_111390 | 5.85 | 5.97 | +0.11 |
| M2_184916 | 13.44 | 13.54 | +0.10 |
| M3_109713 | 9.11 | 9.01 | -0.10 |
| M5_238668 | 3.45 | 3.54 | +0.09 |
| M16_25285 | 8.46 | 8.38 | -0.09 |
| M31_247498 | 6.73 | 6.81 | +0.08 |
| M11_215585 | 8.38 | 8.46 | +0.08 |
| M2_133501 | 4.29 | 4.21 | -0.08 |
| M5_238314 | 6.78 | 6.71 | -0.07 |
| M18_95324 | 2.01 | 2.08 | +0.07 |
| M30_65982 | 9.77 | 9.71 | -0.06 |
| M10_226298 | 6.29 | 6.35 | +0.06 |
| M27_254451 | 8.58 | 8.53 | -0.05 |
| M101_206669 | 10.59 | 10.63 | +0.04 |
| M23_158484 | 9.90 | 9.87 | -0.04 |
| M21_196917 | 8.39 | 8.42 | +0.03 |
| M11_232962 | 10.43 | 10.41 | -0.01 |
| M6_169076 | 11.89 | 11.88 | -0.01 |
| M31_256863 | 8.52 | 8.53 | +0.01 |

---

Earlier report, the rules and the refit list:

Ready for his review. No fit was run and no clock was computed.

**Page:** `/Users/liuhao/Downloads/Astro project/results/legac-bad-data-prep-2026-12-22/bad-data.html`

**Rules**
- Pixels: drop a pixel that is more than 8σ and more than 30 % from the median of the 31 pixels around it, repeat until no more are found, then also drop the one pixel on each side.
- Bands: drop a band that is more than 4σ and more than 40 % above the brightest or below the faintest of its four neighbour bands (two on each side), and any band without a finite error, in the fit and in the prediction alike.

| | removed | of | galaxies | false hits by eye |
|---|---|---|---|---|
| pixels | 466 | 808,206 | 72 | 1 (M15_79563, 4384 Å, Fe4383 line) |
| bands | 7 | 15,885 | 4 | 0 |
| to refit | | 546 | 74 | |

By eye, 10 more galaxies have doubtful pixels. The page lists them, and the misses.

**Cost:** about $1.36 for 74 fits, at the $0.0183 per fit of the 199. Two configs of 37, because a Vast run stops at $1.

**Launch, not run, from `/Users/liuhao/Downloads/Astro project`:**
```bash
for i in 1 2; do python3 scripts/experiment.py run results/legac-bad-data-prep-2026-12-22/part-$i/experiment.json --backend vast --gpu "RTX 5090" --revision 5faf79a92c3be84759bde93305a105fcd52136fa --output results/legac-bad-data-prep-2026-12-22/part-$i/run; done
```

**Changes**
- Local branch `legac-bad-data-prep`, commit 5faf79a9, not pushed or merged: `scripts/bad_data.py`, `tests/test_bad_data.py`, notebook setting `mask_bad_data` (off by default). The check that fails non-finite predictions is always on there.
- Results folder: `bad-data.html`, `refit_list.csv`, two `experiment.json`.
- Two lines under Learned in the main `CLAUDE.md`, not committed.
- Different from the plan: the pixel rule uses the running median, not the second derivative.
- No published data-only band rule was found, so the band rule is ours.

**Evidence:** setting off gives the stored masks for all 74, on removes exactly the listed data. Both dry-runs accepted. New and related tests pass.

**Not tested:** a full fit with the setting on; the page in Safari or on an iPad.

**Noticed, not done:** the wiki does not describe the new setting.
