---
title: Model
date: 2026-09-22
section: Literature
theme: Background reading
tags: [model, assumptions, settings, priors, parameters, defaults, papers, quiescent, lega-c]
job:
source: papers/quiescent populations/README.md
figures: [literature-vs-ceridwen.png]
---

## Sample and data

<dl class="model-group">
<div class="model-row"><span class="model-s">Parent match</span><span class="model-v">DR2 × COSMOS2015; <code>f_use</code> 1, <code>f_ppxf</code> 0, <code>f_z</code> 0, <code>f_int</code> 0, S/N &gt; 0, 0.6 ≤ z &lt; 1.0, rest NUV, r, J present · 1328</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Passive</span><span class="model-v">NUV − r &gt; 3 (r − J) + 1 and NUV − r &gt; 3.1 · 609</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Weak [O II]</span><span class="model-v">EW([O II] 3727) &gt; −5 \(\text{\AA}\) or missing · 454</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">No emission detected</span><span class="model-v">\(\lvert \mathrm{EW}/\sigma_{\mathrm{EW}} \rvert\) &lt; 3 for [O II] 3727 and [O III] 5007 · 349</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Clean photometry</span><span class="model-v">COSMOS2015 Area 0, Sat 0, Cfl 1, Flag 0 · 194</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">One spectrum per object</span><span class="model-v">Highest S/N kept · 187</span><span class="model-w"></span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">LEGA-C release</span><span class="model-v">DR2 · <code>data_source</code> <code>legac_dr2</code></span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>option</i> <code>legac_dr3</code>: DR3 catalogue row and spectrum by <code>SPECT_ID</code>, no DR2 selection; COSMOS matches to the DR3 catalogue, rows identical to DR2 for shared spectra</li><li><i>how</i> DR3 re-reduces DR2: Sérsic–Moffat extraction, per-galaxy telluric fit, bagpipes flux calibration (van der Wel et al. 2021, Sect. 2.2)</li><li><i>tested</i> 10 test galaxies, full range and 4074.5–4666.1 \(\text{\AA}\): \([\mathrm{Fe}/\mathrm{H}]\) +0.18 / +0.14 dex median, higher in 18 of 18; age and \([\alpha/\mathrm{Fe}]\) median shifts within 0.3 half-widths · <a href="/wiki/f/results/legac-dr3-2026-11-11/REPORT.md">DR3 report</a></li><li><i>source</i> <code>notebooks/ceridwen_integrated_photometry_spectra.ipynb</code>, SETTINGS and data-to-observation cell; <code>scripts/download_legac_dr3.py</code></li></ul></details>
<details class="model-row"><summary><span class="model-s">Pixels</span><span class="model-v"><code>QUAL</code> 0, error &gt; 0, finite flux; over 3000 good pixels; fitted &gt; 0.7 × good</span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>source</i> guard set when the line and CN masks were added · <a href="/wiki/n/fit-accuracy-knobs/">accuracy knobs</a></li></ul></details>
<div class="model-row"><span class="model-s">Units</span><span class="model-v">Air to vacuum; \(10^{-19}\) erg s\(^{-1}\) cm\(^{-2}\) \(\text{\AA}\)\(^{-1}\) to \(F_\nu\) cgs</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Resolution</span><span class="model-v">FITS <code>SPEC_RES</code> as FWHM resolving power; sampled \(\sigma_\star\) as line-of-sight broadening; CSP broadening 0</span><span class="model-w"></span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">NIRSpec resolution</span><span class="model-v">Tabulated \(R\) times <code>jwst_resolving_power_scale</code> (default 1)</span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>how</i> Divide the tabulated instrumental width by the scale before building the stellar and emission line models · fit notebook, cell 4</li><li><i>option</i> \(1.3R\) · <a href="https://arxiv.org/abs/2612.02587">Ito et al. (2026), §3.1</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Line mask</span><span class="model-v">± 1500 \(\mathrm{km\,s^{-1}}\) around Ca II K 3934.77, Ca II H 3966.6 / 3973.3, Ca I 4227.92 (vacuum \(\text{\AA}\))</span><span class="model-w">Liu Hao, 30 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>tested</i> adding [Ne III] 3869, H\(\epsilon\), H\(\delta\), H\(\gamma\): 181–488 pixels removed; age moves 13.7 half-widths on M4_108989 · <a href="/wiki/e/e-emission-mask/">emis_wide</a></li><li><i>option</i> <code>emission_line_marginalisation</code>, on by default: covered FSPS lines get free fluxes \(\ge 0\) in the calibration solve and leave the mask; no free flux if <code>emission_lines</code> leaves &lt;3 unmasked pixels within \(2\sigma\); [O III], [Ne III] doublets tied; \(z\) fixed; fluxes shared with photometry · ceridwen <code>0f0895f</code> · <a href="/wiki/e/e-emission-line-marginalisation/">lines</a></li><li><i>tested</i> M1_210210, <code>neb_eline_ca_nohe</code>: \(\delta_{\mathrm{dust}}\) −0.184; \(E_{\mathrm{bump}}\) 2.47; mass fraction formed at 0–30 Myr \(1.33\times10^{-6}\) · <a href="/wiki/e/e-mask-all-ca/">mask all Ca</a></li><li><i>note</i> H\(\epsilon\) 3971.26 Å and [Ne III] 3968.65 Å inside the Ca II H mask, with no free-flux columns in <code>EmissionLineColumns</code>, built after <code>mask_lines</code>; [O II], H\(\beta\), [O III] unmasked · Liu Hao, 30 Sep 2026: “keep o unmasked as default is fine” · <a href="/wiki/e/e-mask-all-ca/">mask all Ca</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Emission fluxes</span><span class="model-v">Non-negative, shared by photometry and spectrum</span><span class="model-w">Absorption infill</span><span class="model-f"></span></summary><ul><li><i>default</i> all eligible lines in the FSPS list · fit notebook, cell 6</li><li><i>option</i> <code>emission_line_subset</code> selects FSPS names before the usual pixel and coverage checks · <code>emission_lines</code> still lists wavelengths for masking</li><li><i>source</i> shorter list based on <a href="https://arxiv.org/pdf/1801.10185">Conroy et al. (2018)</a> and <a href="https://arxiv.org/pdf/2110.00009">Maseda et al. (2021)</a> · individual Balmer fluxes stay free</li></ul></details>
<div class="model-row"><span class="model-s">Telluric mask</span><span class="model-v">7590–7660 \(\text{\AA}\) air, A band</span><span class="model-w"></span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">Fitted pixels</span><span class="model-v">All valid pixels; no rest windows</span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>tested</i> CN and C4668 windows masked: spectral \(\chi^2\) −14 median; \([\alpha/\mathrm{Fe}]\) moves 4.0 half-widths on M5_172669 · <a href="/wiki/e/e-cn-mask/">mask_cn</a></li><li><i>tested</i> absorption-feature pixels only: large real-target shifts · <a href="/wiki/e/e-absorption-masks/">absorption masks</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Photometry</span><span class="model-v">COSMOS2015 total flux, 12 bands u* to 4.5 µm</span><span class="model-w">aperture optical + total IRAC: SED too red</span><span class="model-f"></span></summary><ul><li><i>how</i> 3″ aperture flux × \(10^{-0.4\,c}\); \(c\) = per-object aperture-to-total offset + Galactic extinction + Laigle+2016 Table 3 zero point</li><li><i>how</i> offset on the ten optical and NIR bands only; IRAC already total; −0.16 to −0.60 mag on the six reference galaxies</li><li><i>tested</i> <code>cosmos_ap3</code>, 3″ apertures without the offset: <code>poly3_total</code> has the smallest photometric \(\chi^2\) in each target · <a href="/wiki/e/e-calibration-photometry/">photometry arms</a></li><li><i>tested</i> IRAC dropped: four of six barely move; M5_173928 jumps to another solution · <a href="/wiki/e/e-irac-removal/">no_irac</a></li><li><i>source</i> switch <code>CERIDWEN_PHOTOMETRY</code>, since 3 Sep 2026</li><li><i>note</i> Default COSMOS2025 since 23 Sep 2026 (28 bands, Classic E(B-V), no offsets); outside its 122-galaxy footprint the fit uses COSMOS2020 Classic; the used catalogue is in <code>photometry_source</code></li><li><i>how</i> Optional <code>cosmos2025_uv</code> adds Classic GALEX NUV and CFHT u with their total-flux corrections and measured uncertainties; no S/N cut · <a href="/wiki/n/cosmos-photometry-comparison/">UV input</a></li></ul></details>
<div class="model-row"><span class="model-s">Photometric errors</span><span class="model-v">5% of flux added in quadrature; all 12 bands fitted</span><span class="model-w"></span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">Synthetic data</span><span class="model-v">Off · <code>mock_data=None</code></span><span class="model-w"></span><span class="model-f"></span></summary><ul>
<li><i>option</i> An NPZ replaces fluxes and statistical uncertainties: photometry in maggies. Native spectrum \(F_\nu\) in erg s\(^{-1}\) cm\(^{-2}\) Hz\(^{-1}\).</li>
<li><i>how</i> Wavelengths, filters, LSF, masks, priors and model retain the recorded target settings. Production noise floors apply normally.</li>
<li><i>source</i> <code>scripts/generate_cn_mocks.py</code>. Production notebook, data-to-observation cell.</li>
</ul></details>
</dl>

## Stellar model, SFH and dust

<dl class="model-group">
<div class="model-row"><span class="model-s">Isochrones <span class="model-tag">inherited</span></span><span class="model-v">aMIST v2.5, \(\alpha\)-variable</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Spectral library <span class="model-tag">inherited</span></span><span class="model-v">C3K v2.3 high resolution, R ≈ 6000</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">IMF <span class="model-tag">inherited</span></span><span class="model-v">Kroupa 2001</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Abundance scale <span class="model-tag">inherited</span></span><span class="model-v"><code>logzsol</code> = \(\log_{10}(Z/Z_\odot)\) = \([\mathrm{Fe}/\mathrm{H}]\); \(Z_\odot = 0.0185\)</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Grid</span><span class="model-v"><code>~/.ceridwen/grids/amist_c3k_hr_krou_afe_nebular.h5</code>: 13 \([\mathrm{Fe}/\mathrm{H}]\) × 5 \([\alpha/\mathrm{Fe}]\) × 107 age nodes</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">\(\log M_\star\) formed</span><span class="model-v">Uniform(8, 13)</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">\([\mathrm{Fe}/\mathrm{H}]\)</span><span class="model-v">Uniform(−2.5, 0.5)</span><span class="model-w">grid limits</span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">Birth-cloud dust</span><span class="model-v">On</span><span class="model-w">Liu Hao, 24 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>how</i> <code>birth_cloud_dust=True</code>; <code>dust_ratio</code> prior remains ClippedNormal(mean=1.0, sigma=0.3, low=0.0, high=2.0)</li><li><i>source</i> <code>notebooks/ceridwen_integrated_photometry_spectra.ipynb</code>, SETTINGS and PRIORS</li></ul></details>
<details class="model-row"><summary><span class="model-s">\([\alpha/\mathrm{Fe}]\)</span><span class="model-v">Uniform(−0.2, 0.6)</span><span class="model-w">grid limits</span><span class="model-f"><b class="model-flag" title="Known problem">!</b></span></summary><ul><li><i>problem</i> within 0.03 of the −0.2 grid edge in 2 of 6 at order 10 (M4_108989 −0.183, M5_173928 −0.172) and at order 3 (M1_206545 −0.197, M4_108989 −0.186) · <a href="/wiki/n/calibration-order/">calibration order</a></li><li><i>problem</i> CN and C4668 residuals of −5 to −7.5 \(\sigma\) on the same two galaxies · <a href="/wiki/n/fit-accuracy-knobs/">accuracy knobs</a></li></ul></details>
<details class="model-row" id="cn-responses"><summary><span class="model-s">C and N responses</span><span class="model-v">On · <code>abundance_response</code> = alf <code>cda3211</code> files</span><span class="model-w">Liu Hao, 29 Nov 2026</span><span class="model-f"></span></summary><ul>
<li><i>how</i> The model grid has only two abundance dials, \([\mathrm{Fe}/\mathrm{H}]\) and \([\alpha/\mathrm{Fe}]\), so carbon and nitrogen cannot change alone. <a href="https://github.com/cconroy20/alf">alf</a>, a separate public fitting code, gives spectra for each age and \([\mathrm{Fe}/\mathrm{H}]\): one normal, one with one element changed. The fit multiplies the grid spectrum by their ratio: \[f=f_{\mathrm{grid}}\times\frac{f_{\mathrm{alf}}(\text{C, N changed})}{f_{\mathrm{alf}}(\text{normal})}\] alf changes C by 0.15 dex and N by 0.3 dex; other values scale linearly. \([\mathrm{C}/\mathrm{Fe}]\) and \([\mathrm{N}/\mathrm{Fe}]\) are two extra fitted parameters with flat priors. The fit only runs forward: guess parameters, build this spectrum, score it against the data, repeat. C and N lines then change at fixed age, \([\mathrm{Fe}/\mathrm{H}]\) and \([\alpha/\mathrm{Fe}]\). A carbon mask instead drops 28% of window pixels; DR3 slope −4.26 against −5.15 · <a href="/wiki/q/q-afe-age-chronometer/">chronometer</a></li>
<li><i>how</i> \([\mathrm{C}/\mathrm{Fe}]\sim U(-0.3,0.5)\), \([\mathrm{N}/\mathrm{Fe}]\sim U(-0.3,1.0)\) dex. Independent of Park \([\alpha/\mathrm{Fe}]\), with unchanged isochrones.</li>
<li><i>note</i> off by default until 29 Nov 2026; the LEGA-C fits on the 15 Gyr grid of 24 Nov 2026 have C and N fixed. <code>scripts/experiment.py</code> refuses <code>abundance_response: null</code>.</li>
<li><i>how</i> Broaden the alf base and enhanced spectra separately, then multiply their ratio into the broadened Park spectrum. Responses use catalogue \(\sigma_\star\) and the instrumental LSF. Park \(\sigma_\star\) remains sampled.</li>
<li><i>limits</i> Response interpolation clamps age to \(1\text{–}13\,\mathrm{Gyr}\) and \([\mathrm{Fe}/\mathrm{H}]\) to \(-1.5\text{–}0\). The response equals one outside \(3501\text{–}24997.6\,\text{\AA}\).</li>
<li><i>source</i> Unchanged alf files, commit <code>cda3211</code>, fetched by <code>scripts/download_alf_responses.py</code>. The loader excludes the \(+0.2\) files because <a href="https://github.com/cconroy20/alf/blob/cda32111c721efe586945d7dfcb9f605a9f6a105/src/setup.f90">alf flags them as broken</a>. <code>ceridwen/ceridwen/ssps/abundance_response.py:18-32</code>.</li>
</ul></details>
<details class="model-row"><summary><span class="model-s">Abundances over age <span class="model-tag">inherited</span></span><span class="model-v">\(Z(m)\) rises with formed mass; \([\alpha/\mathrm{Fe}]\) constant</span><span class="model-w">Liu Hao, 30 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>how</i> <code>metallicity_evolution=True</code>: \(Z(m)=Z_f-(Z_f-Z_0)(1-m)^\alpha\), \(m\) formed-mass fraction; free \(\log_{10}\langle Z\rangle\), uniform over grid; <code>zh_beta_unit</code> \(\sim U(0,1)\) maps uniformly to \(\beta=1/(1+\alpha)\in[0.05,\min(0.80,1-(\langle Z\rangle-Z_0)/(Z_{\max}-Z_0))]\); \(Z_0=\min(Z_\odot/50,\langle Z\rangle)\); \(Z_f=Z_0+(\langle Z\rangle-Z_0)/(1-\beta)\); \(Z_{\max}\) grid top · ceridwen <code>ee68b5f</code></li><li><i>option</i> <code>metallicity_evolution=False</code>: \([\mathrm{Fe}/\mathrm{H}]\) constant</li><li><i>tested</i> M1_210210, <code>neb_eline_ca_nohe_zevo</code> against <code>neb_eline_ca_nohe</code>: \(\ln Z\) +8.3; \(\beta\) 0.714; \([\mathrm{Fe}/\mathrm{H}]\) −0.160 to −0.114 · <a href="/wiki/e/e-zevo/">zevo</a></li><li><i>speed</i> M1_210210 CPU likelihood: 0.85 ms off, 0.86 ms on; 100 vectorised calls: 22.7 ms off, 23.0 ms on</li></ul></details>
<details class="model-row"><summary><span class="model-s">Abundance priors</span><span class="model-v">Uniform by default. Optional Gaussian for each free abundance.</span><span class="model-w"><code>abundance_normals</code></span><span class="model-f">Cells 2 and 8</span></summary><ul><li>The setting maps <code>logzsol</code>, <code>afe</code>, <code>cfe</code> and <code>nfe</code> to a mean and standard deviation in dex. A null entry keeps the original prior.</li><li><code>ClippedNormal</code> uses the existing bounds of each parameter. It does not change the enrichment law, stellar spectra or wavelength masks.</li></ul></details>
<details class="model-row"><summary><span class="model-s">MIST grid support</span><span class="model-v">Check each populated bin for \([\mathrm{Fe/H}]&gt;0.25\) and \([\alpha/\mathrm{Fe}]&gt;0.4\) together</span><span class="model-w">Missing isochrone</span><span class="model-f"></span></summary><ul><li><i>source</i> <a href="https://arxiv.org/pdf/2602.22012">Dotter et al. (2026), section 2.1</a> · <code>ceridwen/ceridwen/ssps/grid_metadata.py</code> · parent grid flags this cell, nebular grid lacks the flag</li><li><i>how</i> <code>mist_age_support(load_galaxy(folder))</code> in <code>scripts/per_galaxy_diagnostics.py</code> · posterior weight and mean mass fraction in the cell, weighted median ages with and without those histories, retained effective sample size</li></ul></details>
<details class="model-row"><summary><span class="model-s">SFH nodes</span><span class="model-v">Prospector continuity bins (14): 0–30 Myr, 30–100 Myr, log-spaced to 0.85 \(t_{\mathrm{univ}}\), last bin to \(t_{\mathrm{univ}}\); one SFR per bin</span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>note</i> Prospector continuity bins since 24 Sep 2026; 1, 3, 5 Gyr nodes before</li><li><i>option</i> <code>sfh_old_bins=(k, n)</code>: the \(k\) oldest bins become \(n\) bins of equal width; off by default</li><li><i>how</i> \(\mathrm{SFR}_{i+1}=\mathrm{SFR}_i\,10^{-r_i}\), normalised so \(\sum_i \mathrm{SFR}_i\,\Delta t_i=1\); bin \(i\) forms \(10^{\log M}\,\mathrm{SFR}_i\,\Delta t_i\) · <code>ceridwen/ceridwen/model/transforms.py:16-49</code></li><li><i>note</i> one SFR per bin since 17 Nov 2026 (Ceridwen 2.0); before, 15 node SFRs, each bin the mean of its two nodes</li></ul></details>
<details class="model-row"><summary><span class="model-s">SFH prior</span><span class="model-v">Student-t(0, 0.3 dex, df 2) on 13 log ratios of adjacent bins</span><span class="model-w">Liu Hao, 6 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>tested</i> Uniform(−3, 3): Student-t raises age in 5 of 6, widens every interval, \(\ln Z\) falls 0.7–6.8 · <a href="/wiki/e/e-sfh-prior/">sfh_cont</a></li><li><i>note</i> rising continuity prior raised by Jonah Powley · <a href="/wiki/n/meeting-2026-09-17-jonah-powley/">17 Sep 2026 meeting</a></li><li><i>papers</i> continuity, rising and other variants · <a href="/wiki/n/sfh-continuity-prior-variants/">SFH continuity prior and its variants</a></li><li><i>note</i> 13 adjacent-bin ratios since 17 Nov 2026; 14 node ratios from 24 Sep 2026, 7 before</li><li><i>tested</i> prior alone on the 194 mock bin edges: median mass-weighted age 3.06 Gyr with 13 bin ratios, 3.11 Gyr with 14 node ratios · <a href="/wiki/f/results/upstream-2-0-check-2026-11-17/prior_test.py">prior test</a></li><li><i>tested</i> 40 window mocks, fitted minus true mass-weighted age: 0.67 ± 0.29 Gyr with 13 bin ratios, 0.70 ± 0.28 Gyr with 14 node ratios; mass in bins older than every true star 0.30 and 0.31 · <a href="/wiki/f/results/upstream-2-0-merge-2026-11-17/mock-subset/manifest.json">refit</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Delayed exponential</span><span class="model-v">Off by default. Two parameters replace the 13 ratios.</span><span class="model-w">Jiao et al. (2023)</span><span class="model-f"></span></summary><ul><li><i>option</i> <code>sfh_delayed_tau_max_gyr=2</code> · independent uniform priors on onset lookback time (0.001 Gyr to last edge) and \(\tau\) (0.001–2 Gyr)</li><li><i>how</i> \(\mathrm{SFR}\propto u\exp(-u/\tau)\) at elapsed time \(u&gt;0\) since onset · bin masses from the integral, normalised to unit formed mass · same bin centres for mass-weighted age</li><li><i>source</i> <a href="https://arxiv.org/pdf/2205.05701">Jiao et al. (2023), equation 6 and table 1</a> · fit notebook, cells 8 and 20</li></ul></details>
<details class="model-row"><summary><span class="model-s">Redshift</span><span class="model-v">Fixed at \(z_{\mathrm{cat}}\) with line marginalisation (default)</span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>how</i> sampled \(z\): upstream's <code>SpectralProjector</code> (<code>projector="fft"</code>), photometry re-projected at sampled \(z\) · upstream <code>a7b613c</code>, merged 10 Oct 2026; before: spectrum stretched from \(z_{\mathrm{cat}}\); filter projection, emission-line mask and SFH age grid at \(z_{\mathrm{cat}}\); distance factor at sampled \(z\) · ceridwen <code>c540bc7</code></li><li><i>note</i> fixed at catalogue z until 17 Sep 2026; no fit under this prior yet</li><li><i>tested</i> Normal, 100 \(\mathrm{km\,s^{-1}}\): age shifts small in four targets · <a href="/wiki/e/e-redshift-dispersion/">zsig</a></li><li><i>speed</i> baked \(z\) lookup (<code>5f2c316</code>) went with <code>c540bc7</code> in the 10 Oct 2026 merge · <a href="/wiki/e/e-runtime-z-sigma-speed/">speed</a></li><li><i>option</i> Uniform(\(z_{\mathrm{cat}} - 0.1\), \(z_{\mathrm{cat}} + 0.1\)) prior with <code>emission_line_marginalisation</code> off · Liu Hao, 17 Sep 2026</li><li><i>option</i> <code>zred_half_width=0</code> fixes the catalogue redshift with emission lines off · fit notebook, cell 6</li></ul></details>
<details class="model-row"><summary><span class="model-s">Stellar redshift</span><span class="model-v">Optional <code>stellar_redshifts</code> map by target ID</span><span class="model-w"></span><span class="model-f"></span></summary><ul>
<li><code>scripts/jwst_ito2026_spectra.py --stellar-redshifts</code> reads the selected processed spectra and prints the map. It leaves the catalogue and input FITS files intact.</li>
<li><a href="https://doi.org/10.1093/mnras/stad2597">pPXF</a> fits absorption over 3700–7200 Å with the optical α-MC templates. The instrumental width uses 1.3 times the tabulated resolving power, following <a href="https://arxiv.org/abs/2612.02587">Ito et al., section 3.1</a>. The velocity is measured from the offset in log wavelength. The input redshift is \((1+z_{\rm cat})\exp(v/c)-1\).</li>
<li>Cell 4 of <code>ceridwen_integrated_photometry_spectra.ipynb</code> reads the supplied value before the wavelength cuts. The original pixel grid, fluxes, uncertainties and dispersion prior remain unchanged. By default the emission fit uses the same redshift as the stars.</li>
</ul></details>
<details class="model-row"><summary><span class="model-s">Gas kinematics</span><span class="model-v">Optional fixed <code>z</code> and <code>sigma_kms</code> in <code>gas_kinematics</code></span><span class="model-w"></span><span class="model-f"></span></summary><ul>
<li>By default the emission lines use the stellar redshift and dispersion. The separate gas component follows <a href="https://arxiv.org/abs/1801.10185">Conroy et al. (2018), table 1</a>. The comparison conditions on two measurements from the same spectrum.</li>
<li><code>scripts/jwst_ito2026_spectra.py --gas-kinematics</code> fits stars and gas with different Gaussian profiles. The line list excludes templates with fewer than three usable log-grid pixels within 500 km/s of the expected centre.</li>
<li>For each fitted line or doublet the strength is the norm of its model flux divided by the quoted errors on valid native pixels. The test uses strengths above 6 for at least two of Hα, [N II] and [O III], with [N II] or [O III] above 10. This measures contrast conditional on the fitted continuum and blends.</li>
<li>Cell 6 uses the supplied gas values in both <code>EmissionLineColumns.from_spectrum</code> and <code>with_photometry</code>. The wavelength masks, stellar dispersion prior and free line amplitudes are unchanged.</li>
</ul></details>
<details class="model-row"><summary><span class="model-s">\(\sigma_\star\)</span><span class="model-v">Normal(DR2, error) clipped at ± 3 errors</span><span class="model-w">Liu Hao, 17 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>note</i> fixed at DR2 unless <code>CERIDWEN_FREE_SIGMA=1</code> until 17 Sep 2026; switch removed</li><li><i>why</i> fit it as a broadening parameter · <a href="/wiki/n/meeting-2026-09-15-mj-park-sandro/">15 Sep 2026 meeting</a></li><li><i>tested</i> Normal(DR2, 0.2 DR2): M5_173928 reaches the upper bound · <a href="/wiki/e/e-redshift-dispersion/">zsig</a></li><li><i>speed</i> precomputed smoothing interpolation and instrument taper kept inside the chain projector · no <code>baked_runtime</code> switch since the 10 Oct 2026 merge · <a href="/wiki/e/e-runtime-z-sigma-speed/">speed</a></li><li><i>why</i> Before upstream v3.0.0 (<code>a7b613c</code>, 11 Sep 2026), Ceridwen broadened only the spectrum; production photometry was never broadened. Merge kept <code>broaden_photometry=False</code>: <code>729fba6</code> matched <code>2d5edc9</code> lnL bitwise before filter change. On: ΔlnL −0.004 ± 0.005; parameter shifts &lt; 0.003 sd. · <a href="/wiki/f/results/ceridwen-upstream-merge-2026-10-10/REPORT.md#L373">REPORT decision 5</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Dust law</span><span class="model-v">Noll law; independent slope and bump</span><span class="model-w">Liu Hao, 30 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>how</i> <code>diffuse_delta</code>: Uniform(−1, 0.4); <code>diffuse_Ebump</code>: Uniform(0, 6); <code>diffuse_tau_noll</code>: Uniform(0, 1)</li><li><i>how</i> <code>diffuse_c_r=0</code>; <code>birth_cloud_dust=True</code></li><li><i>how</i> Kriek &amp; Conroy 2013, Eq. 2; bump amplitude decoupled as a free parameter · centre 2175 \(\text{\AA}\), FWHM 350 \(\text{\AA}\); \(x_0 = 4.598\,\mu\mathrm{m}^{-1}\), \(\gamma = 0.740\,\mu\mathrm{m}^{-1}\) · sedpy_jax <code>9d8aa19</code></li><li><i>note</i> <code>drude()</code> defaults: \(x_0 = 4.59\,\mu\mathrm{m}^{-1}\), \(\gamma = 0.90\,\mu\mathrm{m}^{-1}\); peak 2179 \(\text{\AA}\), FWHM 427 \(\text{\AA}\) until 29 Sep 2026</li><li><i>source</i> <code>sedpy_jax.attenuation_dust.noll</code> through <code>DiffuseDust</code></li><li><i>note</i> 29–30 Sep 2026 M1_210210 arms sampled \(E_b\) under Uniform(0, 12), default remains Uniform(0, 6): Liu Hao, “for bump, keep prior (0, 6)” · <a href="/wiki/e/e-mask-all-ca/">mask all Ca</a> · <a href="/wiki/e/e-zevo/">zevo</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">\(\tau_{\mathrm{dust}}\) at 5500 \(\text{\AA}\)</span><span class="model-v">Uniform(0, 1)</span><span class="model-w">Liu Hao, 17 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>note</i> Uniform(0, 2) until 7 Sep 2026; Uniform(0, 0.2) from 7 to 17 Sep 2026 (c053f85); no reason recorded</li><li><i>todo</i> railing check under Uniform(0, 1) · <a href="/wiki/p/tau-dust-railing/">roadmap</a></li><li><i>tested</i> Uniform(0, 0.2): median 0.187–0.199 in 6 of 6 at orders 3 and 10; 5–95% within 0.14–0.20 at order 3 · <a href="/wiki/n/calibration-order/">calibration order</a></li><li><i>tested</i> Uniform(0, 2): medians 0.31–0.49 on the six reference galaxies; 187-galaxy median 0.45, 184 of 187 above 0.2 · <a href="/wiki/n/dr2-quiescent-sample/">DR2 sample</a></li><li><i>tested</i> ClippedNormal(0.3, 1.0) on [0, 4] against Uniform(0, 2): medians equal to two decimals · <a href="/wiki/e/e-dust-amount-prior/">tau_cn</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Dust slope \(\delta\)</span><span class="model-v">Uniform(−1.0, 0.4)</span><span class="model-w">Ceridwen documented default</span><span class="model-f"><b class="model-flag" title="Known problem">!</b></span></summary><ul><li><i>why</i> Liu Hao, 6 Sep 2026, after the stage-1 results · <a href="/wiki/n/fit-accuracy-knobs/">accuracy knobs</a></li><li><i>problem</i> median within 0.03 of the −1.0 bound in 4 of 6 at order 10; within 0.12 in 5 of 6 at order 3 · <a href="/wiki/n/calibration-order/">calibration order</a></li><li><i>tested</i> fixed −0.7: free slope lowers photometric \(\chi^2\) in 5 of 6; \(\ln Z\) +0.8 to +14.8 · <a href="/wiki/e/e-dust-slope/">dust_free</a></li><li><i>tested</i> Uniform(−2.0, 0.5): three galaxies follow the bound to −1.75…−1.94; \([\mathrm{Fe}/\mathrm{H}]\) up to +24 half-widths; dropped · <a href="/wiki/e/e-dust-slope/">dust_wide</a></li><li><i>papers</i> Tacchella+2022 (−1.0, 0.4), reason given for 0.4 only; Leja+2017 (−2.2, 0.4); Kriek &amp; Conroy 2013 measured −0.8 to 0.2</li></ul></details>
<details class="model-row"><summary><span class="model-s">Off <span class="model-tag">inherited</span></span><span class="model-v">Dust emission, AGN, IGM</span><span class="model-w"></span><span class="model-f"></span></summary><ul><li><i>note</i> dust emission and AGN torus raised for the IRAC bands · <a href="/wiki/n/meeting-2026-09-17-jonah-powley/">17 Sep 2026 meeting</a></li><li><i>option</i> nebular emission on by default through <code>SETTINGS["ssp_grid"]</code> = <code>~/.ceridwen/grids/amist_c3k_hr_krou_afe_nebular.h5</code>; FSPS CLOUDY lines and continuum at \(\log_{10}(\mathrm{age}/\mathrm{yr}) \le 7.30\), 47 of 107 age nodes; SFH-basis fast path on</li><li><i>tested</i> M1_210210, <code>wide</code> / <code>neb</code> / <code>neb_eline</code> / <code>neb_maskca</code>: \(\delta_{\mathrm{dust}}\) −2.094 / −0.808 / −0.917 / −0.164; \(E_{\mathrm{bump}}\) 7.88 / 10.56 / 10.42 / 3.53 · <a href="/wiki/e/e-nebular-grid/">neb</a></li></ul></details>
</dl>

## Calibration, noise and sampler

<dl class="model-group">
<details class="model-row"><summary><span class="model-s">Calibration polynomial</span><span class="model-v">Chebyshev order 10; \(\sigma_{a_0}=0.3\), \(\sigma_{a_1\ldots a_{10}}=0.1\); marginalised</span><span class="model-w">Liu Hao, 17 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>why</i> “Order 10 has speed-ups implemented and should be the default for future fits.” · <a href="/wiki/e/e-calibration-order/">orders 3, 5, 10</a></li><li><i>note</i> order 3 from 6 Sep to 17 Sep 2026; the accuracy-knob arms cited on this page ran at order 3 · <a href="/wiki/n/fit-accuracy-knobs/">accuracy knobs</a></li><li><i>tested</i> order 0 and order 3 on 3″ apertures: <code>poly3_total</code> has the smallest photometric \(\chi^2\) in each target · <a href="/wiki/e/e-calibration-photometry/">photometry arms</a></li><li><i>tested</i> orders 5 and 10: \(\ln Z\) +20 to +555 at order 10; \(t_{50}\) half-width 0.00–0.01 Gyr on two galaxies · <a href="/wiki/e/e-calibration-order/">orders 3, 5, 10</a></li><li><i>rule</i> order ≈ range / 100 \(\text{\AA}\); shortest mode ≥ 100 \(\text{\AA}\) allows order 24 · <a href="/wiki/n/meeting-2026-09-15-mj-park-sandro/">15 Sep 2026 meeting</a></li></ul></details>
<details class="model-row"><summary><span class="model-s">Spectrum normalisation</span><span class="model-v">\(1+a_0\sim\mathcal{N}(1,0.3^2)\)</span><span class="model-w">Liu Hao, 22 Sep 2026</span><span class="model-f"></span></summary><ul><li><i>how</i> \(P(x)=1+\sum_{n=0}^{10}a_nT_n(x)\); independent, unbounded priors \(a_0\sim\mathcal{N}(0,0.3^2)\) and \(a_1,\ldots,a_{10}\sim\mathcal{N}(0,0.1^2)\); all eleven coefficients are integrated out</li><li><i>note</i> no sampled <code>spectrum_scaling</code>; the constant multiplier has no positivity constraint and differs from the previous Normal(1, 0.3) clipped to [0.2, 3]</li><li><i>source</i> <code>notebooks/ceridwen_integrated_photometry_spectra.ipynb</code>, SETTINGS and PolynomialCalibration</li></ul></details>
<details class="model-row"><summary><span class="model-s">\(f_{\mathrm{calib}}\)</span><span class="model-v">log-uniform 1–10%; \(\sigma_{\mathrm{eff}}^2 = \sigma_{\mathrm{obs}}^2 + (f_{\mathrm{calib}}\,\lvert\mu\rvert)^2\)</span><span class="model-w"></span><span class="model-f"><b class="model-flag" title="Known problem">!</b></span></summary><ul><li><i>problem</i> “90% hits upper bound” · <a href="/wiki/n/meeting-2026-09-15-mj-park-sandro/">15 Sep 2026 meeting</a></li><li><i>problem</i> M12_98104 at 9.98% at orders 3 and 10; M5_173928 9.18% at order 3, 7.01% at order 10 · <a href="/wiki/n/calibration-order/">calibration order</a></li><li><i>tested</i> ceiling 20%: M12_98104 9.98 → 14.59%, \(\ln Z\) +86.6; M5_173928 stays at 8.99% · <a href="/wiki/e/e-noise-floor/">floor20</a></li></ul></details>
<div class="model-row"><span class="model-s">Likelihood</span><span class="model-v">Diagonal Gaussian, photometry and spectrum; spectrum with \(f_{\mathrm{calib}}\) and the marginalised polynomial</span><span class="model-w"></span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">Nested sampler</span><span class="model-v">BlackJAX NSS: 500 live, 33 inner steps, 100 deleted, \(\ln Z\) tolerance −5</span><span class="model-w">Liu Hao, 23 Nov 2026</span><span class="model-f"></span></summary><ul><li><i>why</i> “seems fine”, then “halved default”</li><li><i>note</i> 33 against 65, 10 galaxies: \(\ln Z\) +0.36 ± 0.12 higher at 33; mean median shifts ≤ 0.08σ; age and \(t_{50}\) 16–84% widths 4% narrower; sampler time ×0.53 · <code>results/inner-steps-10-2026-11-23/table.md</code></li><li><i>note</i> 65 inner steps before 23 Nov 2026, kept, not the 5 n rule's 70, so only priors differ between arms · <a href="/wiki/n/fit-accuracy-knobs/">accuracy knobs</a></li><li><i>note</i> 22 sampled parameters since 24 Sep 2026 (14 SFH bins); 15 from 22 Sep 2026, 16 before; the 5 n rule gives 110; one SFH ratio fewer since 17 Nov 2026</li><li><i>tested</i> seed repeats: age moves up to 1.20 half-widths, \(\ln Z\) up to 2.0 · <a href="/wiki/e/e-seed-repeatability/">seed_rep</a></li></ul></details>
<div class="model-row"><span class="model-s">Seeds</span><span class="model-v">Sampler 20260812; posterior draws 20260813</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Pass rule</span><span class="model-v">Finite \(\ln Z\) and error; posterior-weight ESS ≥ 200</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Posterior draws</span><span class="model-v">2000 equal-weight; 400 evenly spaced rows for derived quantities</span><span class="model-w"></span><span class="model-f"></span></div>
</dl>

## Derived quantities and cosmology

<dl class="model-group">
<div class="model-row"><span class="model-s">Bin masses</span><span class="model-v">Trapezoidal integral of the SFR over each of the 14 intervals</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Mass-weighted age</span><span class="model-v">Bin masses weighted by interval midpoints</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">\(t_{20}\), \(t_{50}\), \(t_{80}\)</span><span class="model-v">Lookback time younger than which 20, 50 or 80% of the formed mass was formed; \(\Delta t = t_{80} - t_{20}\)</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">\([\mathrm{Fe}/\mathrm{H}]\)</span><span class="model-v"><code>logzsol</code></span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">\(f_{\mathrm{calib}}\)</span><span class="model-v">Reported in percent</span><span class="model-w"></span><span class="model-f"></span></div>
<details class="model-row"><summary><span class="model-s">Spectral pulls</span><span class="model-v">Pixel error and median noise floor in quadrature</span><span class="model-w">Same anchor as the likelihood</span><span class="model-f"></span></summary><ul><li><i>how</i> median of \(f_{\rm calib}|\mu|\) over 200 model draws before the polynomial and line fluxes · <code>spectrum_floor_anchor=data</code> uses the measured flux instead</li><li><i>source</i> fit notebook, cells 10, 14 and 20 · <code>spectrum/noise_floor_q50</code> in the derived HDF5 file</li><li><i>earlier files</i> no <code>noise_floor_q50</code> · model floor evaluated at the calibrated median spectrum</li></ul></details>
<div class="model-row"><span class="model-s">Summaries</span><span class="model-v">Percentiles 16, 50, 84</span><span class="model-w"></span><span class="model-f"></span></div>
<div class="model-row"><span class="model-s">Cosmology <span class="model-tag">inherited</span></span><span class="model-v">Planck 2018, <code>ceridwen.cosmology.age_gyr</code></span><span class="model-w"></span><span class="model-f"></span></div>
</dl>


## Literature

<figure>
<img src="figures/model/literature-vs-ceridwen.png" alt="One row per literature paper for age, metallicity and alpha enhancement, with the Ceridwen DR2 sample median and 16-84 spread as the blue top row">
<figcaption>Age, metallicity and alpha-enhancement panels: redshift-ordered literature-paper rows; grey bars: quoted ranges/\(\pm\)1\(\sigma\); blue top row: 187-galaxy Ceridwen DR2 median (also vertical line), 16–84 percentile across-galaxy spread; circles: \([\mathrm{Z}/\mathrm{H}]\)/\([\alpha/\mathrm{Fe}]\); squares: \([\mathrm{Fe}/\mathrm{H}]\)/\([\mathrm{Mg}/\mathrm{Fe}]\); Ceridwen \([\mathrm{Fe}/\mathrm{H}]\) = <code>logzsol</code> (grid Z + 1.7328 before the 10 Oct 2026 merge).</figcaption>
</figure>

### Values at z ~ 0.7

| Quantity | DR2 median (187) | Literature at z~0.7 |
| --- | --- | --- |
| \(\log M_\star\) formed | 11.34 | Kaushal+2024 QG median 11.2; Borghi+2022a > 10.4; Cappellari 2023 > 10.5 |
| \([\mathrm{Fe}/\mathrm{H}]\) | −0.18 | Borghi+2022a \([\mathrm{Z}/\mathrm{H}]\) 0.08 \(\pm\) 0.18; Beverage+2021 ~0.2 dex below z~0; Cheng+2025 higher at redder U−V; Gallazzi+2026 no QG evolution to SDSS |
| \([\alpha/\mathrm{Fe}]\) | −0.05 | Bevacqua+2023 +0.24 \(\pm\) 0.01, 91% supersolar; Borghi+2022a +0.13 \(\pm\) 0.11; Beverage+2023 \([\mathrm{Mg}/\mathrm{Fe}]\) ~0.2–0.3 |
| SFH | \(t_{50}\) 5.03 Gyr, \(t_{80}-t_{20}\) 2.55 Gyr | Kaushal+2024 \(t_{50}\), \(t_{90}\) mass-independent; Nersesian+2025 \(\tau_q\) 1.23 Gyr |
| \(\tau_{\mathrm{dust}}\) at 5500 \(\text{\AA}\) | 0.45 under Uniform(0, 2); 184 of 187 above 0.2 | Jonah Powley's Prospector fit: about 0.77 |
| \(\sigma_\star\) | 204 \(\mathrm{km\,s^{-1}}\) | DR3 16/50/84: 127/166/207 \(\mathrm{km\,s^{-1}}\); Kaushal+2024 QG ~200; Cappellari 2023 quenched above 200; Gallazzi+2026 age transition at \(\log\sigma\) 2.3 |
| Age, mass-weighted | 4.81 Gyr | Borghi+2022a 2–4 Gyr SSP-equivalent, Ceridwen +1.29 Gyr for the 68-galaxy overlap; Beverage+2023 rises with \(\sigma\); Nersesian+2025 QG 1.1 Gyr older than SFG; Barone+2022 no age–\(\Sigma\) relation |

<details>
<summary>Prospector reference: Jonah Powley</summary>

| Parameter | His prior | Ceridwen production |
| --- | --- | --- |
| Dust law | Kriek & Conroy (`dust_type` 4) | Noll diffuse law; independent slope and bump |
| Dust index | Free, TopHat(−1.2, 0.4) | Uniform(−1.0, 0.4) |
| \(\tau_{\mathrm{dust},2}\) | Free, ClippedNormal(0.3, 1.0) on [0, 4] | Uniform(0, 1); Ceridwen's documented default matches his prior |
| Birth-cloud dust | `dust1` derived by `convert_to_dust1` (absent from the excerpt); `dust1_fraction` free, ClippedNormal(1.0, 0.3) on [0, 2] | On |
| Dust emission (`add_duste`) | \(U_{\mathrm{min}}\) ClippedNormal(1, 10) on [0.1, 25]; \(q_{\mathrm{PAH}}\) ClippedNormal(2, 2) on [0, 7]; \(\log_{10}\gamma\) ClippedNormal(−2, 1) on [−4, 0], \(\gamma\) derived | Off |
| AGN torus (`add_agn`) | \(\log_{10} f_{\mathrm{AGN}}\) TopHat(−5, \(\log_{10} 3\)); \(\log_{10}\tau_{\mathrm{AGN}}\) TopHat(\(\log_{10} 5\), \(\log_{10} 150\)); linear values derived | Not modelled |

<details>
<summary>His code, as sent</summary>

```python
# Dust attenuation
    model_params["dust_type"]["init"] = 4
    model_params["dust_index"] = dict(N=1, isfree=True, init=0.0, prior=priors.TopHat(mini=-1.2, maxi=0.4))
    model_params["dust2"]["prior"] = priors.ClippedNormal(mean=0.3, sigma=1.0, mini=0.0, maxi=4.0)
    model_params["dust2"]["isfree"] = True
    model_params["dust1"] = dict(N=1, isfree=False, init=0, prior=None, depends_on=convert_to_dust1)
    model_params["dust1_fraction"] = dict(N=1, isfree=True, init=1.0, prior=priors.ClippedNormal(mean=1.0, sigma=0.3, mini=0.0, maxi=2.0))

    # Dust emission
    if add_duste:
        model_params["add_dust_emission"] = dict(N=1, isfree=False, init=True)
        model_params["duste_umin"] = dict(N=1, isfree=True, init=1.0, prior=priors.ClippedNormal(mean=1.0, sigma=10.0, mini=0.1, maxi=25.0))
        model_params["duste_qpah"] = dict(N=1, isfree=True, init=2.0, prior=priors.ClippedNormal(mean=2.0, sigma=2.0, mini=0.0, maxi=7.0))
        model_params["log_duste_gamma"] = dict(N=1, isfree=True, init=-2.0, prior=priors.ClippedNormal(mean=-2.0, sigma=1.0, mini=-4.0, maxi=0.0))
        model_params["duste_gamma"] = dict(N=1, isfree=False, init=0.01, depends_on=get_duste_gamma_from_log)

    # AGN torus emission
    if add_agn:
        model_params["add_agn"] = dict(N=1, isfree=False, init=True)
        model_params["log_fagn"] = dict(N=1, isfree=True, init=-2.0, prior=priors.TopHat(mini=-5.0, maxi=np.log10(3.0)))
        model_params["fagn"] = dict(N=1, isfree=False, init=0.01, depends_on=get_fagn_from_log)
        model_params["log_agn_tau"] = dict(N=1, isfree=True, init=1.0, prior=priors.TopHat(mini=np.log10(5.0), maxi=np.log10(150.0)))
        model_params["agn_tau"] = dict(N=1, isfree=False, init=1.0, depends_on=get_agn_tau_from_log)

def get_fagn_from_log(log_fagn=None, **extras):
    """Convert log10(fagn) back to linear fagn."""
    return 10**log_fagn


def get_agn_tau_from_log(log_agn_tau=None, **extras):
    """Convert log10(tau_agn) back to linear tau_agn."""
    return 10**log_agn_tau


def get_duste_gamma_from_log(log_duste_gamma=None, **extras):
    """Convert log10(duste_gamma) back to linear duste_gamma."""
    return 10**log_duste_gamma
```

</details>

</details>

### Other redshifts

| Reference | Sample | Result |
| --- | --- | --- |
| Gallazzi+2005 | SDSS | mass–metallicity and age–mass relations; transition 3e9–3e10 \(M_\odot\) |
| Thomas+2005, 2010 | local early types | \([\alpha/\mathrm{Fe}]\)–\(\sigma\) slope ~0.2; environment-independent |
| Conroy+2014 | SDSS stacks, \(\sigma\) 90–300 \(\mathrm{km\,s^{-1}}\) | \([\mathrm{Fe}/\mathrm{H}]\) varies < 0.1 dex; \([\mathrm{Mg}/\mathrm{Fe}]\) 0.0→0.25; ages 6–12 Gyr |
| McDermid+2015 | ATLAS3D | compact galaxies older, metal-richer, more \(\alpha\)-enhanced |
| Gallazzi+2014 | z~0.7, E-CDFS | −0.28 dex age, −0.13 dex Z versus SDSS; QGs need no further enrichment |
| Choi+2014 | SDSS + AGES, \(0.1<z<0.7\) | stacked abundances across redshift |
| Kriek+2019 | z~1.4 | \([\mathrm{Fe}/\mathrm{H}]\) −0.2 dex; \([\mathrm{Mg}/\mathrm{Fe}]\) up to 0.44 |
| Carnall+2022 | \(1.0<z<1.3\) | \([\mathrm{Z}/\mathrm{H}]\) −0.13 \(\pm\) 0.08 (Bagpipes), 0.04 \(\pm\) 0.14 (alf); \([\mathrm{Fe}/\mathrm{H}]\) −0.18 \(\pm\) 0.08 |
| Estrada-Carpenter+2019 | \(1<z<1.8\) | roughly solar metallicity |
| Beverage+2024 | z 1.4 / 2.1 | \([\mathrm{Fe}/\mathrm{H}]\) −0.2 / −0.3; \([\mathrm{Mg}/\mathrm{Fe}]\) 0.3 / 0.5 |
| Reviews | Renzini 2006, Conroy 2013, Cappellari 2016 | ARA&A |

<details>
<summary>References</summary>

- Barone+2022, [arXiv:2107.01054](https://arxiv.org/abs/2107.01054): LEGA-C + SAMI, z 0.60–0.76, indices.
- Bevacqua+2023, [arXiv:2308.03441](https://arxiv.org/abs/2308.03441): 183 galaxies, z 0.60–0.75, Mg b + Fe4383.
- Bevacqua+2024, [arXiv:2407.12704](https://arxiv.org/abs/2407.12704): 637 galaxies, z 0.6–1.0, full spectrum, mass-weighted.
- Beverage+2021, [arXiv:2105.12750](https://arxiv.org/abs/2105.12750): 65 galaxies, z 0.59–0.75, alf.
- Beverage+2023, [arXiv:2303.03412](https://arxiv.org/abs/2303.03412): 135 galaxies, z ~0.7, alf, \(\sigma\) stacks.
- Beverage+2024, [arXiv:2312.05307](https://arxiv.org/abs/2312.05307): z 1.4 and 2.1.
- Borghi+2022a, [arXiv:2106.14894](https://arxiv.org/abs/2106.14894): 140 galaxies, z ~0.7, Lick indices, SSP.
- Cappellari 2016, [arXiv:1602.04267](https://arxiv.org/abs/1602.04267): ARA&A review.
- Cappellari 2023, [arXiv:2208.14974](https://arxiv.org/abs/2208.14974): 3200 galaxies, z 0.6–1.0, pPXF + 28 bands.
- Carnall+2022, [arXiv:2108.13430](https://arxiv.org/abs/2108.13430): z 1.0–1.3.
- Cheng+2024, [arXiv:2407.10974](https://arxiv.org/abs/2407.10974): 456 galaxies, z 0.6–1.0, alf, resolved.
- Cheng+2025, [arXiv:2505.08858](https://arxiv.org/abs/2505.08858): ~700 galaxies, z 0.6–1.0, alf.
- Choi+2014, [arXiv:1403.4932](https://arxiv.org/abs/1403.4932): SDSS + AGES, z 0.1–0.7.
- Conroy 2013, [arXiv:1301.7095](https://arxiv.org/abs/1301.7095): ARA&A review.
- Conroy+2014, [arXiv:1303.6629](https://arxiv.org/abs/1303.6629): SDSS stacks.
- Estrada-Carpenter+2019, [arXiv:1810.02824](https://arxiv.org/abs/1810.02824): z 1–1.8.
- Gallazzi+2005, [arXiv:astro-ph/0506539](https://arxiv.org/abs/astro-ph/0506539): SDSS.
- Gallazzi+2014, [arXiv:1404.5624](https://arxiv.org/abs/1404.5624): z ~0.7, E-CDFS.
- Gallazzi+2026 I, [arXiv:2512.07952](https://arxiv.org/abs/2512.07952) and II, [arXiv:2511.11805](https://arxiv.org/abs/2511.11805): 552 galaxies, z 0.6–0.77, indices + rizYJ.
- Kaushal+2024, [arXiv:2307.03725](https://arxiv.org/abs/2307.03725): 1244 galaxies, z 0.6–1.0, Bagpipes + Prospector.
- Kriek+2019, [arXiv:1907.04327](https://arxiv.org/abs/1907.04327): z ~1.4.
- Laigle+2016, [arXiv:1604.02350](https://arxiv.org/abs/1604.02350): COSMOS2015 catalogue.
- McDermid+2015, [arXiv:1501.03723](https://arxiv.org/abs/1501.03723): ATLAS3D.
- Muzzin+2013, [arXiv:1303.4409](https://arxiv.org/abs/1303.4409): UVJ selection.
- Nersesian+2025, [arXiv:2502.03021](https://arxiv.org/abs/2502.03021) and 2026, [arXiv:2512.10383](https://arxiv.org/abs/2512.10383): 2908 galaxies, z 0.6–1.0, Prospector.
- Renzini 2006, [arXiv:astro-ph/0603479](https://arxiv.org/abs/astro-ph/0603479): ARA&A review.
- Straatman+2018, [arXiv:1809.08236](https://arxiv.org/abs/1809.08236): LEGA-C DR2, VizieR J/ApJS/239/27.
- Thomas+2005, [arXiv:astro-ph/0410209](https://arxiv.org/abs/astro-ph/0410209) and 2010, [arXiv:0912.0259](https://arxiv.org/abs/0912.0259): local early types.
- van der Wel+2021, [arXiv:2108.00744](https://arxiv.org/abs/2108.00744): LEGA-C DR3, 4081 spectra, 3741 galaxies, VIMOS R ~ 2500, 6300–8800 \(\text{\AA}\), UVJ quiescent 1208.

Sources: `notebooks/ceridwen_integrated_photometry_spectra.ipynb` cells 2 (`SETTINGS`, `PRIORS`), 4, 6, 8, 10, 12 and 20 (zero-based); `scripts/build_dr2_quiescent_summary.py`; `ceridwen/ceridwen/likelihood/noise_model.py`; `ceridwen/scripts_afe/build_afe_hr_grid.py`; `results/dr2-quiescent-new-defaults-summary.csv`; the 187-galaxy prior from `results/dr2-quiescent-new-defaults/123161-M4_123161/M4_123161_executed.ipynb`. Figures in [DR2 quiescent sample](/wiki/n/dr2-quiescent-sample/); [literature comparison](/wiki/roadmap/#literature-comparison); earlier reference: [Current default model](/wiki/n/default-fit-parameters/); page contract: `wiki/research/model-page-spec.md`.

</details>
