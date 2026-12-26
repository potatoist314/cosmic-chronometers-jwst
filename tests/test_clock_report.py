"""Offline reports use the observations passed to the likelihood."""

import json
import shutil
import subprocess
from types import SimpleNamespace
from xml.etree import ElementTree

import h5py
import numpy as np
import pytest
from astropy.cosmology import Planck18

from scripts import clock_report as report
from scripts import download_sdss_dr17 as sdss
from scripts import experiment


def test_command_accepts_filters_between_run_paths(monkeypatch, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    calls = []
    monkeypatch.setattr(report, "build", lambda *args: calls.append(args))
    monkeypatch.setattr("sys.argv", [
        "clock_report.py", "--paper", str(first), "--arm", "lowz",
        str(second), "--arm", "highz", "--output", str(tmp_path),
    ])
    report.main()
    assert calls[0][:5] == ([first, second], tmp_path, ["lowz", "highz"], True, None)
    assert not any(calls[0][5:])
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--sdss-gradient"])
    report.main()
    assert calls[-1][5:10] == (True, False, False, False, False)
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", str(first), "--arm", "sdssphot", "--joint-gradient"])
    report.main()
    assert calls[-1][5:10] == (False, True, False, False, False)
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--sdss-control"])
    report.main()
    assert calls[-1][5:10] == (False, False, True, False, False)
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--sdss-control", "--sdss-visits"])
    report.main()
    assert calls[-1][5:10] == (False, False, True, True, False)
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--aaomega"])
    report.main()
    assert calls[-1][5:10] == (False, False, False, False, True)
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--legac-gradient"])
    report.main()
    assert calls[-1][10]
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--sdss-control", "--sdss-random"])
    report.main()
    assert calls[-1][11]
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--sdss-random"])
    with pytest.raises(SystemExit):
        report.main()
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--legac-gradient", str(first)])
    with pytest.raises(SystemExit):
        report.main()
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--aaomega", str(first)])
    with pytest.raises(SystemExit):
        report.main()
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--paper", "--sdss-visits"])
    with pytest.raises(SystemExit):
        report.main()
    monkeypatch.setattr("sys.argv", ["clock_report.py", str(first), "--sdss-control"])
    with pytest.raises(SystemExit):
        report.main()
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--joint-gradient", str(first)])
    with pytest.raises(SystemExit):
        report.main()
    monkeypatch.setattr("sys.argv", ["clock_report.py", "--sdss-gradient", str(first)])
    with pytest.raises(SystemExit):
        report.main()


def test_stratified_gradient_groups_do_not_cross_selection_or_quartile():
    # Four dispersions, each with four fibre ratios and five redshifts per ratio.
    z = np.tile([.17, .08, .16, .30, .22], 32)
    sigma = np.tile(np.repeat([255., 265., 280., 310.], 20), 2)
    fibre = np.tile(np.repeat([.15, .25, .4, .6], 5), 8)
    sample = np.repeat([0, 1], 80)
    groups = report.stratified_groups(z, sigma, fibre, sample)
    assert len(np.unique(groups)) == 64
    for i in np.unique(groups):
        use = groups == i
        for control in (sigma, fibre, sample):
            assert np.ptp(control[use]) == 0
        assert sorted(z[use]) in [[.08, .30], [.16, .17, .22]]


def test_gradient_band_tests_omit_whole_cells_only_in_the_fitted_spectrum():
    edges = np.arange(4030., 6739., 4.)
    keep = np.ones(len(edges) - 1, dtype=bool)
    keep[5] = False
    (higher, beta, all_three, metals) = [~mask & keep for _, mask in report.gradient_band_tests(edges, keep)]
    np.testing.assert_array_equal(all_three, higher | beta)
    assert not (metals & all_three).any()
    # Both partial cells around the vacuum Hβ limits enter this diagnostic.
    assert edges[:-1][beta].min() == 4846 and edges[1:][beta].max() == 4878
    short = dict(report.gradient_band_tests(edges, keep & (edges[1:] < 5000.)))
    assert all("Mg b" not in name and not mask[5] for name, mask in short.items())
    assert not list(report.gradient_band_tests(edges, np.zeros_like(keep)))


def test_reference_fraction_error_uses_training_and_test_resamples():
    conditional = np.array([[5., 3., 6., 7.], [8., 7., 8., 8.]])
    counts = np.array([1, 3])
    mean, error, extra = report.calibration_mixture(conditional, counts)
    full = np.repeat(conditional, counts, axis=0)
    assert mean == pytest.approx(full[:, 0].mean())
    assert error == pytest.approx(full[:, 1:].std())
    assert extra == pytest.approx(full[:, 1:].mean(axis=1).std())


def test_matched_spectral_gradient_recovers_injected_clock_with_controls(tmp_path):
    rng = np.random.default_rng(123)
    groups = np.repeat(np.arange(40), 2)
    z = rng.uniform(.06, .29, len(groups))
    x = -np.log1p(z)
    sigma = rng.uniform(250., 310., len(x))
    fibre = rng.uniform(.1, .5, len(x))
    selection = groups // 20
    reference = np.array([8.5, -.1, .3, .2, .25])
    signal = rng.uniform(.7, 1.3, (len(x), 22))
    response = rng.normal(size=(9, *signal.shape))
    dx = (x - x.mean())[:, None]
    baseline = signal * rng.normal(size=(40, 22))[groups]
    obs = baseline + dx * (12.5 * response[0] - .15 * response[1])
    trials = [dx * response[0] * b for b in report.JOINT_SLOPES]
    data = np.stack([signal, obs, *response, *trials], axis=-1)
    data[selection == 1, 0] = 0.
    for fraction in (0., .00375):
        y, pars = report.joint_gradient_estimates(
            x, sigma, fibre, groups, data, reference, fraction, 16, controls=True,
        )
        np.testing.assert_allclose(y, 12.5 * (1. - fraction), atol=1.e-9)
        assert pars[1] == pytest.approx(-.15)
    samples = np.stack([data] * (len(report.FIBRE_FRACTIONS) + 1))
    rows, keep = report.joint_gradient_rows(z, sigma, fibre, groups, selection, samples, reference, draws=16)
    assert not keep[0] and keep[1:].all()
    assert "12.45 ± 0.00 Gyr" in rows[0]["value"]
    assert report.FIBRE_SELECTIONS.sum() == 10_000
    with h5py.File(tmp_path / "observations.h5", "w") as h:
        h["cells"] = np.concatenate([samples, samples[-1:]])
        second, support = report.joint_gradient_rows(
            z, sigma, fibre, groups, selection, h["cells"], reference, draws=16, alternative=reference,
            flagged=np.arange(len(z)) == 1,
        )
    np.testing.assert_array_equal(support, keep)
    assert second[0] == rows[0]
    alt = next(r["value"] for r in second if r["label"].startswith("Reference age"))
    assert "ΔB = +0.00 ± 0.00" in alt
    omitted = [r for r in second if "omit 2 members of flagged imaging groups" in r["label"]]
    assert len(omitted) == 2 and all("12.45 ± 0.00" in r["value"] for r in omitted)


def test_matched_catalogue_keeps_only_complete_groups(monkeypatch):
    ids = [dict(plate="334", mjd="51919", fiberID=str(k)) for k in range(12)]
    z = np.linspace(.065, .27, len(ids))
    ages = Planck18.age(z).value
    matches = [
        dict(target=report.control_target(item), MILES_age_gyr=str(t-3.), MILES_log_z_solar="0.12",
             ELODIE_age_gyr=str(.5*t), ELODIE_log_z_solar="0.1" if i else "")
        for i, (item, t) in enumerate(zip(ids, ages))
    ]
    monkeypatch.setattr(report, "table", lambda path: matches)
    rows = report.control_catalogue_rows(ids, z, np.arange(len(ids)) % 6, draws=16)
    assert "11 valid matches · 10 in 5 complete groups" in rows[0]["value"]
    assert "C = 1.000 ± 0.000" in rows[1]["value"]
    assert "C = 0.500 ± 0.000" in rows[2]["value"]


def test_brightness_calibration_excludes_both_control_samples():
    slope, intercept = report.sdss_brightness_calibration()
    np.testing.assert_allclose([slope, intercept], [.428814, .689472], atol=.000001)
    old = {r["bestObjID"] for name in ("targets_sigma250.csv", "targets_sigma250_new.csv")
           for r in report.table(sdss.RAW / name)}
    samples = [{r["bestObjID"] for r in report.table(sdss.RAW / name)}
               for name in ("control.csv", "control_random.csv")]
    assert len(old) == 501 and not old.intersection(samples[0] | samples[1])
    assert len(samples[0]) == len(samples[1]) == 5259
    assert len(samples[0] & samples[1]) == 2318


def test_control_imaging_flags_keep_large_ids_and_ratios():
    samples = {r["specObjID"]: r for name in ("control.csv", "control_random.csv")
               for r in report.table(sdss.RAW / name)}
    flags = {r["specObjID"]: r for r in report.table(sdss.RAW / "control_flags.csv")}
    bright = {k for k, r in samples.items() if float(r["fiberFlux_r"]) > float(r["modelFlux_r"])}
    different = {k for k, r in flags.items() if r["bestObjID"] != r["fluxObjID"]}
    assert len(bright) == 14 and len(different) == 5 and len(bright & different) == 3
    assert bright | different == set(flags)
    for key, row in flags.items():
        assert row["bestObjID"] == samples[key]["bestObjID"]
        assert int(row["parentID"]) > 0 and int(row["siblings"]) >= 3
        for flux in ("fiberFlux_r", "modelFlux_r"):
            assert float(row[flux]) == pytest.approx(float(samples[key][flux]))


def test_control_visits_use_the_same_galaxy_and_link_plates():
    rows = [dict(plate=str(i), mjd="50000", fiberID="201", snMedian_r="20", bestObjID=str(i),
                 velDisp=str(250+i), z="0.15", extinction_r="0.12") for i in range(1, 6)]
    repeats = [dict(r, plate=str(j), fiberID="205", z="0.151", velDisp="310", snMedian_r="16")
               for j, r in zip([2, 3, 4, 8], rows)]
    repeats.append(dict(repeats[0], plate="9", snMedian_r="18"))
    catalog, paths, group, ds = report.control_visits(rows, repeats)
    assert len(paths) == len(set(paths)) == 9
    assert paths[1].name == "spec-0002-50000-0205.fits"
    assert paths[1].parent.name == "repeats"
    assert (catalog[1]["z"], catalog[1]["velDisp"], catalog[1]["visit_z"]) == ("0.15", "251", .151)
    np.testing.assert_array_equal(ds, [2., -2., 0., 2., -2., 2., -2., 2., -2.])
    clusters = report.connected_plates(group, [r["plate"] for r in catalog])
    assert len(set(clusters)) == 1
    clusters = report.connected_plates(group, [1, 2, 9, 2, 3, 3, 7, 4, 8])
    np.testing.assert_array_equal(clusters, [0]*7 + [1, 1])


def test_visit_catalogue_uses_the_same_galaxy_within_each_pair():
    visits, _, _, _ = report.control_visits(report.table(sdss.RAW / "control.csv"),
                                           report.table(sdss.RAW / "control_repeats.csv"))
    rows = report.visit_catalogue_rows(visits, report.table(sdss.RAW / "control_repeats.csv"), draws=100)
    assert "502 paired changes · 397 galaxies" in rows[0]["value"]
    assert "149 linked plate groups" in rows[0]["value"]
    assert rows[1]["value"].startswith("-0.106 ± ")
    assert rows[2]["value"].startswith("-0.112 ± ")


def test_legac_matching_preserves_strata_and_selects_shared_wavelengths():
    # Four sets of five. In each, opposite ranks would share no wavelength.
    z = np.tile([.61, .68, .73, .83, .94], 4)
    sigma = np.repeat([160., 190., 220., 250.], 5)
    coverage = np.tile([[1, 0], [0, 1], [1, 1], [1, 0], [0, 1]], (4, 1)).astype(bool)
    groups = report.matched_legac_groups(z, sigma, coverage)
    assert len(set(groups)) == 8
    for group in set(groups):
        indices = groups == group
        assert np.ptp(sigma[indices]) == 0 and indices.sum() in (2, 3)
        assert coverage[indices].all(axis=0).sum() == 1
    z = np.tile([.61, .68, .83, .94], 16)
    sigma = np.repeat([160., 190., 220., 250.], 16)
    sn = np.tile(np.repeat([10., 15., 21., 38.], 4), 4)
    groups = report.matched_legac_groups(z, sigma, np.ones((64, 4), bool), sn)
    for group in set(groups):
        indices = groups == group
        assert np.ptp(sigma[indices]) == np.ptp(sn[indices]) == 0.
        assert np.ptp(z[indices]) == pytest.approx(.15) or np.ptp(z[indices]) == pytest.approx(.33)


def test_legac_finite_fit_uses_only_the_trial_columns_and_selected_cells():
    rng = np.random.default_rng(16)
    pairs = np.repeat(np.arange(20), 2)
    z = rng.uniform(.61, .94, len(pairs))
    x = -np.log1p(z)
    grid = np.arange(-16., 23.)
    model = rng.normal(size=(1, 1, len(z), 10, 9 + len(grid) + 7))
    a = model[0, 0]
    a[..., 0] = 1.
    a[..., 2:9] = rng.normal(size=(1, 10, 7))
    a[..., 1] = (x - x.mean())[:, None] * a[..., 2] * 6.5
    a[..., 9:9+len(grid)] = a[..., 1, None] * (grid / 6.5)
    a[..., 9+len(grid)] = a[..., 1] * -1.
    a[6:, 0, :] = 0.
    a[:6, 0, 1] = 1000.
    sample = dict(z=z, sigma=np.full(len(z), 200.), reference=report.LEGA_TRIALS, trial_slopes=grid,
                  cells=model, group=pairs[None, :])
    r, cells = report.legac_response_fit(sample, draws=12)
    assert cells.sum() == 9
    np.testing.assert_allclose(r[:, 0], 6.5, atol=1.e-9)
    r, _ = report.legac_response_fit(sample, draws=0, injection=0)
    assert r[0, 0] == pytest.approx(-6.5)

    # Identical redshifts carry no leverage for the visit estimate.
    sample["visit_z"] = z.copy()
    sample["shift"] = x - x.mean()
    sample["z"] = np.full_like(z, .78)
    r, _ = report.legac_response_fit(sample, draws=12, clusters=pairs // 2)
    np.testing.assert_allclose(r[:, 0], 6.5, atol=1.e-9)


def test_legac_recovery_compares_the_same_three_inputs_for_each_reference(monkeypatch):
    refs = report.LEGA_CALIBRATIONS
    z = np.linspace(.62, .93, 6)
    signal = np.repeat((-9 * np.log1p(z))[:, None], 3, axis=1)
    mock = dict(reference=refs, z=z, injected_ages=signal, group=np.repeat(np.arange(3), 2)[None, :])

    def fit(handle, mode, calibration, *, draws, injection=None):
        order = np.roll(np.arange(len(refs)), -calibration)
        measured = calibration
        if injection is not None:
            if injection:
                assert injection >= 4 and injection % 2 == 0
            measured = order[0 if not injection else 1 + (injection - 4) // 2]
        return np.full((draws + 1, 1), float(measured)), None

    monkeypatch.setattr(report, "legac_response_fit", fit)
    rows = report.legac_calibration_rows(mock, draws=10)
    np.testing.assert_allclose(refs[-1], report.LEGA_REFERENCE)
    assert all(r["value"].endswith("0.00, 1.00, 6.00 Gyr") for r in rows[-3:])
    assert "ΔB = -6.00" in rows[3]["value"]


def test_legac_visits_fix_dispersion_and_redshift_to_the_selected_exposure(monkeypatch):
    import pandas as pd

    catalogue = pd.DataFrame(dict(SPECT_ID=["M3_5", "M1_5", "M6_8", "M5_8", "M4_9"],
                                  OBJECT=[5, 5, 8, 8, 9], FLAG_SPEC=[0, 0, 0, 1, 0],
                                  SN=[9., 16., 20., 8., 8.], Z=[.71, .72, .74, .73, .75],
                                  SIGMA_STARS_PRIME=[199., 210., 220., 219., 210.]))
    monkeypatch.setattr(report, "legac_exposures", lambda: catalogue)
    picked = catalogue.iloc[[0, 2]].assign(Fipap3=[12., 15.])
    visits = report.legac_visits(picked)
    assert list(visits.SPECT_ID) == ["M3_5", "M1_5"]
    assert list(visits.Z) == [.71, .71] and list(visits.own_z) == [.71, .72]
    assert list(visits.SIGMA_STARS_PRIME) == [199., 199.] and list(visits.SN) == [9., 16.]
    assert list(visits.slitmask) == ["M3", "M1"]


def test_native_gama_uses_observed_spectrum_and_heliocentric_clock():
    from astropy.io import fits
    from specutils.utils.wcs_utils import air_to_vac
    from scripts import gama_spectra as gs

    catalogue, paths, z, sigma, aperture, selection, groups = report.aaomega_inputs()
    assert len(z) == len(set(r["CATAID"] for r in catalogue)) == 1017
    assert len(set(groups)) == 505
    assert set(selection) == {"AAOmega"}
    i = next(i for i, r in enumerate(catalogue) if r["SPECID"] == "G09_Y1_DX1_208")
    galaxy = report.aaomega_spectrum(catalogue[i])
    h = fits.getheader(paths[i])
    assert 1. + galaxy.z == pytest.approx((1. + z[i]) / (1. + h["HEL_VC"] / gs.C_KMS))
    assert z[i] == pytest.approx(h["Z"])
    assert sigma[i] == galaxy.sigma_star_kms
    assert aperture[i] == pytest.approx(1. / float(catalogue[i]["R50"]))
    assert galaxy.spec["arm_join"] * (1. + galaxy.z) == pytest.approx(air_to_vac(5700. * gs.u.AA).value)
    wave = galaxy.spec["wavelength"][galaxy.spec["mask"]]
    assert np.all(np.diff(wave) > 0)
    for lo, hi in [(5571., 5583.), (7590., 7660.)]:
        a, b = air_to_vac([lo, hi] * gs.u.AA).value
        assert not np.any((wave >= a) & (wave <= b))


def test_control_native_pixels_use_the_original_masks():
    item = report.table(sdss.RAW / "targets_sigma250.csv")[0]
    path = sdss.RAW / "spectra" / f"spec-{report.control_target(item)}.fits"
    galaxy = report.control_spectrum(item, path)
    mask = galaxy.spec["mask"]
    wave = galaxy.spec["wavelength"]
    rest = wave / (1. + galaxy.z)
    assert not np.any(mask & ((rest < 3604.) | (rest > 7079.3)))
    assert not np.any(mask & (rest > 4207.) & (rest < 4249.))
    assert not np.any(mask & (rest > 5879.) & (rest < 5911.))
    assert not np.any(mask & (wave > 7593.) & (wave < 7662.))
    assert np.sum(mask & (rest > 4030.) & (rest < 6738.)) > 1500


def test_spectral_reference_excludes_a_shared_object_on_another_plate(monkeypatch):
    sdss = [SimpleNamespace(meta={"object_id": "777"})]
    gama = [SimpleNamespace(point={"id": "hunt-1"}), SimpleNamespace(point={"id": "hunt-2"})]
    catalogue = [{"CATAID": "1", "sdss_bestObjID": "777"}, {"CATAID": "2", "sdss_bestObjID": "778"}]
    monkeypatch.setattr(report, "table", lambda path: catalogue)
    assert report.sdss_reference(sdss, gama) == gama[1:]


def test_paired_bookmarks_distinguish_surveys_and_preserve_the_arm(tmp_path):
    roots = []
    for survey, folder in [("sdss-noise-clock", "run"), ("gama-hunt-clock", "run-t4"), ("legac-wide-clock", "run")]:
        path = tmp_path / survey / "paired_cells" / folder
        (path / "fits").mkdir(parents=True)
        cell = dict(arm="paired", target="1", name="paired/1", settings={}, priors={}, seed=7)
        data = dict(source=dict(experiment=[cell], commit="abc"), completed_cells=["paired/1"])
        (path / "manifest.json").write_text(json.dumps(data))
        roots.append(path.parent)
    groups = report.grouped_runs(roots, ["paired"], False)
    assert [(origin, arm) for arm, origin, _ in groups] == [(p.parent.name, "paired") for p in roots]


def test_resolution_check_uses_retained_centres_in_the_correct_frame():
    rest = np.array([4000., 4500., 4800., 5000.])
    wave = 1.25 * rest
    ssp = SimpleNamespace(ssp_wave=rest, ssp_resolution=[200., 10., 55., 150.])
    spectrum = dict(wavelength=wave, mask=np.array([False, True, True, True]),
                    instrument=("sigma_aa", np.ones(4), wave))
    galaxy = SimpleNamespace(z=.25, spec=spectrum)
    matched = np.array([False, True, True, False])
    flag = report.sdss_resolution_flag(galaxy, ssp, matched)
    assert "2 fitted pixels within 4800.0–5000.0 Å rest" in flag["text"]
    assert "1 in the differential clock" in flag["text"]
    spectrum["mask"][2:] = False
    assert report.sdss_resolution_flag(galaxy, ssp, matched) is None


def test_spectral_gradient_uses_matched_pixels_and_the_fraction_derivative():
    z = np.linspace(.05, .30, 60)
    x = -np.log1p(z)
    points = [dict(z=redshift, universe=14. + 12. * u) for redshift, u in zip(z, x)]
    groups = report.redshift_pairs(z)
    rng = np.random.default_rng(137)
    sigma = rng.uniform(250., 370., size=len(z))
    responses = rng.normal(size=(36, 9))
    spectra = np.zeros((2, len(z), len(responses), 11))
    spectra[..., 0] = 1.
    spectra[..., 2:] = responses
    for j, f in enumerate((0., .005)):
        young = 1.00315
        main = (9. - f * young) / (1. - f)
        df = -.01 if f else 0.
        dt = (12. - (young - main) * df) / (1. - f)
        signal = (x - x.mean())[:, None] * (dt * responses[:, 0] + df * responses[:, 7] + .4 * responses[:, 8])
        spectra[j, :, :, 1] = signal + rng.normal(size=(30, 36))[groups]
    spectra[:, :10, 0, 1] = 500.
    spectra[:, 10:, 0, :] = 0.  # fewer than 20 per cent of spectra use this cell
    rows = report.spectral_gradient_rows(points, sigma, groups, spectra, (0., .005), 9., draws=20)
    for r in rows[:2]:
        assert "C = 1.000" in r["value"] and "B = 12.000" in r["value"]
        assert "C at fixed σ = 1.000" in r["value"]
    assert rows[2]["value"] == "12.000 Gyr"
    expected = report.expansion_rows(z, groups)
    assert [r["value"] for r in rows[3:5]] == [r["value"].split("within groups ")[1] for r in expected[:2]]
    for item in rows[6:8]:
        assert "B at fixed σ = 12.000" in item["value"]
        assert "0.000 ± 0.000" in item["value"]
    # Impose a dispersion dependence confounded with the coordinate.
    logs = .12 * x + .1 * np.log10(sigma)
    spectra[0, :, :, 1] += 6 * (logs - logs.mean())[:, None] * responses[:, 0]
    changed = report.spectral_gradient_rows(points, 10**logs, groups, spectra[:1], (0.,), 9., draws=20)
    assert "C at fixed σ = 1.000" in changed[0]["value"]
    ratio = .3 + .2 * x + rng.uniform(-.02, .02, len(z))
    spectra[0, :, :, 1] -= 5. * ratio[:, None] * responses[:, 0]
    paired = report.spectral_gradient_rows(
        [dict(p, fibre_ratio=v) for p, v in zip(points, ratio)], 10**logs,
        groups, spectra[:1], (0.,), 9., draws=20,
    )
    controlled = next(r for r in paired if "Fixed σ and fibre ratio" in r["label"])
    assert "C = 1.000" in controlled["value"] and "B = 12.000" in controlled["value"]
    assert "ΔC = -" in changed[5]["value"] and "B at fixed σ = 12.000" in changed[5]["value"]


def test_clock_gradient_band_and_reference():
    z = np.array([0.2, 0.21, 0.5, 0.83, 1.05])
    t = Planck18.age(z).value
    fitted = report.clock(z, 0.7 * t - 1.5, t)
    assert fitted["slope"] == pytest.approx(0.7)
    assert fitted["se"] < 1e-10
    assert fitted["b"] == pytest.approx(0.7 * fitted["expected"])
    assert report.slope(t, [7.1] * len(t)) == 0
    for sample in fitted["curve"]:
        assert sample["fit"] == pytest.approx(0.7 * sample["universe"] - 1.5)
        assert sample["planck"] == pytest.approx(sample["universe"] - 0.3 * t.mean() - 1.5)
        assert sample["low"] == pytest.approx(sample["high"])
    ages = [0.4, 1.3, 2, 3, 3.1]
    assert report.clock(z, ages, t) == report.clock(z, ages, t)
    assert report.clock(z, ages, t)["slope"] < 0
    assert report.clock(z[:2], ages[:2], t[:2])["se"] is None
    assert report.clock([0.2, 0.2], [1, 2], [6, 6])["curve"] == []


def test_oldest_bin_components_sum_to_the_clock_and_match_explicit_pairs():
    x = np.array([8.1, 9.5, 10.3, 11.6, 13.2])
    m = np.array([0.1, 0.22, 0.13, 0.56, 0.3])
    u = np.array([5.7, 6., 7.3, 7.1, 8.8])
    a = 13.875
    i, j = np.triu_indices(len(x), 1)
    dx = x[i] - x[j]
    old = (a - (u[i] + u[j]) / 2) * (m[i] - m[j])
    other = (1 - (m[i] + m[j]) / 2) * (u[i] - u[j])
    parts = report.split_age_slope(x, m, u, a)
    np.testing.assert_allclose(parts, [dx @ old / (dx @ dx), dx @ other / (dx @ dx)])
    assert parts.sum() == pytest.approx(report.slope(x, m * a + (1 - m) * u))
    assert report.split_age_slope(x, m * 0, u, a)[0] == 0
    assert report.split_age_slope(x, m, u * 0, a)[1] == 0


def test_viewer_separates_posterior_means_and_omits_varying_or_continuous_grids(monkeypatch):
    monkeypatch.setattr(report, "DRAWS", 300)
    fits = [
        SimpleNamespace(
            point={"universe": t},
            meta={"rate_ratios": 1, "edges": np.array([0., 10., 14.]), "mean_mass": [1 - m, m]},
        )
        for t, m in [(8., 0.1), (9., 0.2), (10., 0.3), (12., 0.5)]
    ]
    rows = {r["label"]: r["value"] for r in report.oldest_bin_rows(fits)}
    assert rows["Entire bin above Planck18 age"] == "2 / 4 galaxies"
    assert rows["From mass in oldest bin"] == "+0.700 ± 0.000"
    assert rows["From age of remaining mass"] == "+0.000 ± 0.000"
    assert rows["C from posterior mean ages"].startswith("+0.700 ± 0.000")
    fits[1].meta["edges"][-1] = 13.
    assert not report.oldest_bin_rows(fits)
    fits[1].meta["edges"][-1] = 14.
    fits[1].meta["rate_ratios"] = None
    assert not report.oldest_bin_rows(fits)


def test_trial_expansion_histories_use_measured_redshifts_and_group_intercepts():
    z = np.array([0.07, 0.22, 0.13, 0.18, 0.29])
    labels = np.array([0, 0, 1, 1, 1])
    rows = report.expansion_rows(z, labels)
    x = -np.log1p(z)
    design = np.column_stack([x, np.ones(len(x)), labels])
    for entry, (w0, wa) in zip(rows[:2], [(-0.9, 0.3), (-1.1, -0.3)], strict=True):
        model = report.Flatw0waCDM(
            H0=67.66, Om0=0.30966, Tcmb0=Planck18.Tcmb0,
            Neff=Planck18.Neff, m_nu=Planck18.m_nu, w0=w0, wa=wa,
        )
        ages = model.age(z).value
        b = np.polyfit(x, ages, 1)[0]
        group_b = np.linalg.lstsq(design, ages, rcond=None)[0][0]
        assert entry["value"] == f"{b:.3f} Gyr · within groups {group_b:.3f} Gyr"
    assert "within groups" not in report.expansion_rows(z)[0]["value"]


def test_mask_and_actual_redshift_coverage():
    cfg = {
        "emission_lines": [4227.92],
        "rest_range": [4000.0, 6900.0],
        "masked_absorption_features": ["NaD"],
        "telluric_air": [7590.0, 7660.0],
    }
    w = np.arange(4000.0, 5000.0)
    mask = ((w < 4206) | (w > 4250)) & (w >= 4050) & (w < 4951)

    def saved(m):
        pt, meta = report.spectral_use(w * 1.5, m, 0.5, cfg)
        return SimpleNamespace(point=pt, meta=meta)

    a = saved(mask)
    assert a.point == {"wmin": 4050.0, "wmax": 4950.0, "pixels": int(mask.sum())}
    assert a.meta["masks"] == ["Ca I 4227"]
    assert a.meta["fractions"]["Hβ"] == pytest.approx(1)
    assert a.meta["fractions"]["Mg b"] == 0
    assert a.meta["fractions"]["Dₙ4000 blue"] == 0
    assert 0 < a.meta["fractions"]["Dₙ4000 red"] < 1
    b = saved(mask & ((w < 4600) | (w > 4650)))
    assert "Common endpoints" in report.coverage([a, b])[1]
    assert "Matched 4 Å" in report.coverage([a, a])[1]
    assert "Individual endpoints" == report.coverage([a, saved(mask & (w < 4800))])[1]
    a.meta["pair"], b.meta["pair"] = 0, 1
    assert "2 redshift groups" in report.coverage([a, a, b, b])[1]
    b.meta["pair"] = 0
    assert not report.matched_groups([a, b])


def test_partial_edge_pixels_and_masked_interior(monkeypatch):
    monkeypatch.setattr(report, "diagnostic_bands", lambda: {"band": (1000.25, 1004.25)})
    rest = np.array([1000., 1001., 1002., 1003.5, 1005.])
    mask = np.array([True, False, True, True, False])
    # Retained pixels overlap 0.25, 1.25 and 1.5 Å of the four-Å interval.
    assert report.fitted_fractions(rest, mask)["band"] == pytest.approx(.75)


def test_telluric_gap_can_cover_the_entire_sodium_mask():
    # SDSS 2583-54095-0541. Both configurations drop exactly the same pixels.
    wave = np.arange(7400., 7800.)
    cfg = {"masked_absorption_features": ["NaD"], "telluric_air": [7590., 7660.]}
    na, telluric = report.mask_windows((), ("NaD",), (("Telluric", 7590., 7660.),))
    keep = (wave < telluric[1]) | (wave > telluric[2])
    _, meta = report.spectral_use(wave, keep, 0.2930098, cfg)
    assert meta["masks"] == ["Telluric 7590–7660 Å observed air"]
    # For a partial overlap Na D excludes additional pixels.
    z = 0.286
    keep &= (wave / (1 + z) < na[1]) | (wave / (1 + z) > na[2])
    _, meta = report.spectral_use(wave, keep, z, cfg)
    assert meta["masks"] == ["Na D", "Telluric 7590–7660 Å observed air"]


@pytest.mark.parametrize("source", ["sdss_dr17_model", "gama_dr4"])
def test_alpha_comparison_uses_published_redshifts_and_input_dispersion(source, tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    cases = [(0.08, 250), (0.05, 250), (0.10, 250), (0.07, 410), (0.07, 95), (0.07, 265)]
    data = {str(i): {"sigma": str(s)} for i, (_, s) in enumerate(cases)}
    monkeypatch.setattr(report, "survey_properties", lambda _: data)
    records = [
        SimpleNamespace(
            point={"id": str(i), "alpha": 0.12 + i / 20, "z": z, "sigma": 330},
            meta={"truth": 3} if i == 5 else {},
        )
        for i, (z, _) in enumerate(cases)
    ]
    rows, refs = report.literature(records, source)
    result = next(r["value"] for r in rows if "0.05 < z < 0.10" in r["label"])
    assert "Fit +0.120" in result and "250.0 km/s" in result
    assert "TMJ +0.327" in result and "Knowles +0.266" in result
    assert any(r["url"].endswith("202555727") for r in refs)


def test_dr3_alpha_comparison_uses_catalogue_availability_and_redshift(tmp_path, monkeypatch):
    from astropy.table import Table

    monkeypatch.setattr(report, "ROOT", tmp_path)
    table = Table({
        "SPECT_ID": ["M1_1", "M1_2", "M1_3", "M1_4", "M1_5"],
        "LICK_MGB": [1., 2., np.nan, 1., 1.],
        "LICK_FE4383": [1., 2., 1., np.nan, 1.],
    })
    path = tmp_path / "data/raw/legac_dr3/legac_DR3.fits"
    path.parent.mkdir(parents=True)
    table.write(path)
    report.dr3_abundance_sample.cache_clear()
    try:
        records = [
            SimpleNamespace(point={"id": f"M1_{i}", "z": z, "alpha": alpha})
            for i, (z, alpha) in enumerate([(.6, .15), (.75, .25), (.7, .45), (.65, .35), (.8, .4)], 1)
        ]
        rows, refs = report.literature(records, "legac_dr3")
        assert rows[0]["value"].startswith("+0.200 (2 with DR3 Mg b and Fe4383)")
        assert any(c["url"].endswith("stad2403") for c in refs)
    finally:
        report.dr3_abundance_sample.cache_clear()


def test_matched_slope_and_comparison_use_group_intercepts(tmp_path):
    path = tmp_path / "source"
    cells = []
    for i, z in enumerate([0.1, 0.2, 0.25, 0.4, 0.9]):
        group = [0, 1, 1, 1, 0][i]
        age = Planck18.age(z).value
        for arm, y in [("wide", age * 0.6), ("matched", 0.7 * age + group * 3)]:
            c = save_target(path, arm, f"id-{i}", z, y, i)
            if arm == "matched":
                source = tmp_path / f"mask-{i}.npz"
                np.savez(source, pair=group)
                c["settings"]["mock_data"] = str(source)
            cells.append(c)
    (path / "manifest.json").write_text(
        json.dumps({"source": {"experiment": cells, "commit": "rev"}, "completed_cells": [c["name"] for c in cells]})
    )
    data = report.build([path], tmp_path / "out")
    wide, matched = data["series"]
    assert matched["arm"] == "matched"
    assert matched["slope"] != pytest.approx(0.7)
    clock = next(g for g in matched["settings"] if g["title"] == "Clock")
    assert report.row("Within groups · C", "+0.700 ± 0.000") in clock["rows"]
    assert report.row("Within groups · ΔC", "+0.100 ± 0.000") in data["comparisons"][0]["rows"]
    assert "matched" not in data["comparisons"][0]
    partial = {**wide, "points": wide["points"][1:]}
    pair = report.compare(partial, matched)
    assert not any("Within groups" in r["label"] for r in pair["rows"])
    subset = matched["points"][1:]
    ref = report.clock(*([p[field] for p in subset] for field in ("z", "age", "universe")))
    first, second = pair["matched"]
    assert first["n"] == second["n"] == len(subset)
    assert first["slope"] == pytest.approx(.6)
    for key in ("slope", "se", "b", "bse", "expected"):
        assert second[key] == pytest.approx(ref[key])
    assert second["slope"] != pytest.approx(matched["slope"])
    assert report.compare(matched, partial)["matched"] == [second, first]


def test_stronger_sampler_groups_verify_individual_velocities(monkeypatch):
    def cell(name, velocity, num):
        return None, dict(arm="base_1500_a", priors={}, seed=1, target=name,
                          settings=dict(data_source="jwst_ito2026", stellar_redshifts={name: 2.1},
                                        gas_kinematics={name: velocity}, sampler={"num_live": num})), "rev"

    setups = [cell("A", -25., 1500), cell("B", 80., 1500)]
    monkeypatch.setattr(report, "revised_jwst", lambda folder, targets: setups)
    combined = list(report.strong_jwst_cells({"base_1500_a": setups}))
    assert combined == [("base_1500_a", "jwst-fixed-clock", setups)]
    with pytest.raises(ValueError, match="gas_kinematics"):
        list(report.strong_jwst_cells({"base_1500_a": [setups[0], cell("B", 90., 1500)]}))
    with pytest.raises(ValueError, match="Mixed settings"):
        list(report.strong_jwst_cells({"base_1500_a": [setups[0], cell("B", 80., 500)]}))


def test_galex_histories_combine_only_identical_repeat_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    for parent in ("galex", "recent-galex"):
        (tmp_path / parent).mkdir()
        np.savez(tmp_path / parent / "A.npz", flux=[1., 3.])

    def group(arm, names):
        return [(None, dict(arm=arm, target=k, seed=10, priors={},
                            settings=dict(mock_data=("galex/" if arm=="galex" else "recent-galex/") + k + ".npz")),
                 "rev") for k in names]

    data = {1: group("galex", ["A", "C"]), 2: group("recent_galex", ["A", "B"]),
            3: group("continuity_galex", ["B"])}
    report.complete_galex_comparison(data)
    assert [c["target"] for _, c, _ in data[3]] == ["B", "A"]
    data[3] = group("continuity_galex", ["B"])
    np.savez(tmp_path / "galex" / "A.npz", flux=[1., 2.])
    with pytest.raises(ValueError, match="Different GALEX"):
        report.complete_galex_comparison(data)


def test_revised_jwst_uses_gas_measurements_only_on_matched_targets(tmp_path, monkeypatch):
    def completed(path):
        part = path.parent.parent.name
        ids = range(18) if part == "gas18" else range(20) if part == "stellar1" else []
        yield from (({"target": i, "arm": part}, "rev") for i in ids)

    monkeypatch.setattr(report, "manifest_cells", completed)
    cells = report.revised_jwst(tmp_path, set(range(20)))
    assert [c["arm"] for _, c, _ in cells] == ["gas18"] * 18 + ["stellar1"] * 2
    with pytest.raises(ValueError, match="Incomplete JWST"):
        report.revised_jwst(tmp_path, set(range(21)))


def test_abundance_and_flags_are_measurements():
    assert report.mist_metallicity(-0.25, 0.0) == pytest.approx(-0.25)
    assert report.mist_metallicity(-0.2, 0.4) == pytest.approx(0.10950399, abs=1e-7)
    p = {
        "age": 7.0,
        "universe": 6.0,
        "over": 0.11, "whole_above_bound": 0.10, "age_bound": 6.4,
        "zh": -0.1,
        "bands": [{"name": "NUV", "used": True, "pull": -3.0}, {"name": "FUV", "used": False, "pull": 15.0}],
    }
    warnings = report.flags(p, False, -4.9, -5.0)
    assert warnings[0] == {"type": "Photometry", "text": "NUV -3.00σ"}
    assert [a["type"] for a in warnings] == [
        "Photometry",
        "Metallicity",
        "Age",
        "Old mass",
        "Diagnostics",
        "Sampling",
    ]
    p.update(age=5, over=0.1, zh=0, bands=[])
    assert report.flags(p, True, -5.1, -5.0) == []
    p.update(age=5, over=.3, whole_above_bound=.15)
    warnings = report.flags(p, True, -5.1, -5.0)
    assert [r["type"] for r in warnings] == ["Old mass", "Age bound"]
    assert "15.0%" in warnings[-1]["text"] and "6.40 Gyr" in warnings[-1]["text"]


def test_mass_beyond_age_limit_counts_whole_bins_separately():
    edges = np.array([0., 1., 3., 5.])
    masses = np.array([[.1, .6, .3], [.4, .5, .1], [.3, .4, .3]])
    all_bins, whole = report.mass_above_ages(edges, masses, [0., 1., 2., 4., 5., 7.])
    np.testing.assert_allclose(all_bins, [1., .7, .50, .15, 0., 0.])
    np.testing.assert_allclose(whole, [1., .7, .3, 0., 0., 0.])


def test_apertures_match_by_large_object_id_and_retain_the_flagged_fit(tmp_path, monkeypatch):
    monkeypatch.setattr(sdss, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(report, "ROOT", tmp_path)
    prep = tmp_path / "results/sdss-500-prep-2026-11-26/sample.csv"
    hunt = tmp_path / "data/raw/gama_hunt2026/targets.csv"
    key = "1237651735758045206"
    other = str(int(key) + 1)
    prep.parent.mkdir(parents=True)
    hunt.parent.mkdir(parents=True)
    prep.write_text(f"target,objid\n0517-52024-0066,{key}\n")
    hunt.write_text(f"CATAID,sdss_bestObjID,sdss_plate\n11,{key},517\n12,{other},318\n")
    calls = []

    def query(sql):
        calls.append(sql)
        return [dict(objID=k, fiberFlux_r=value, modelFlux_r=10., petroR50_r=2.5)
                for k, value in [(other, 12.), (key, 3.)]]

    monkeypatch.setattr(sdss, "cas", query)
    sdss.aperture_matches()
    sdss.aperture_matches()
    assert len(calls) == 1 and calls[0].count(key) == 1
    rows = report.table(tmp_path / "results/chronometer-results/SDSS-apertures.csv")
    assert [r["shared"] for r in rows] == ["1", "1", "0"]
    assert [int(r["plate"]) for r in rows] == [517, 517, 318]
    fits = [SimpleNamespace(point=dict(id=f"hunt-{i}", age=4.5, parameters=[], flags=[])) for i in (11, 12)]
    measures = report.aperture_rows(fits, "gama_dr4")
    assert "2 matches" in measures[0]["value"]
    assert fits[0].point["parameters"][0]["value"] == key
    assert fits[0].point["parameters"][1]["value"] == "0.3000"
    assert not fits[0].point["flags"]
    assert fits[1].point["flags"][0]["type"] == "Aperture"
    assert fits[1].point["age"] == 4.5


def test_aperture_clock_recovers_partial_slope_for_known_age_dependence():
    rng = np.random.default_rng(407)
    z = np.linspace(.05, .3, 90)
    t = Planck18.age(z).value
    sig = rng.uniform(250, 360, len(z))
    frac = .1 + z + rng.uniform(-.04, .04, len(z))
    ages = t - 3. - 4. * frac + np.log10(sig / 250.)
    fits = [SimpleNamespace(point=dict(age=a, universe=u, z=v), meta=dict(catalogue_sigma=w))
            for a, u, v, w in zip(ages, t, z, sig)]
    images = [dict(fiberFlux_r=f, modelFlux_r=1., petroR50_r=r) for f, r in zip(frac, rng.uniform(1, 3, len(z)))]
    rows = report.aperture_clock(fits, images, np.arange(len(z)) // 2, draws=50)
    assert "1.000 ± 0.000" in rows[3]["value"]
    assert "1.000 ± 0.000" not in rows[2]["value"]
    assert "ΔC = -" in rows[6]["value"]


def test_joint_apertures_share_plates_and_drop_repeated_imaging_ids():
    rng = np.random.default_rng(19)
    imaging = {}

    def sample(k):
        records = []
        z = np.linspace(.04, .36, 81)
        for i, (v, t) in enumerate(zip(z, Planck18.age(z).value)):
            ident = f"{k}-{i}"
            imaging[ident] = {"objID": str(1237651752415133845 + i + k * 100), "plate": i // 2}
            s, q = rng.uniform(0., .15), rng.uniform(.1, .45)
            age = 1.1 * t - 4. + k + (2. - k) * s + (3. * k - 2.) * q
            point = dict(id=ident, z=v, universe=t, age=age, fibre_ratio=q, over=.2,
                         above_bound=.15, whole_above_bound=.03,
                         wmin=3604. + 69. * k, wmax=7079. - 250. * k)
            meta = dict(catalogue_sigma=250. * 10.**s, step=1., origin=k, cells=[i, i+1])
            records.append(SimpleNamespace(point=point, meta=meta))
        return records

    sdss, gama = sample(0), sample(1)
    imaging["1-3"]["objID"] = imaging["0-0"]["objID"]
    gama[3].point["age"] = -1000.
    rows = report.joint_aperture_rows(sdss, gama, imaging, draws=50)
    values = {r["label"]: r["value"] for r in rows}
    assert "81 SDSS + 80 GAMA" in values["Distinct galaxies"]
    assert "1.100 ± 0.000" in values["Joint slope"]
    assert "1.100 ± 0.000" in values["0.05 ≤ z < 0.30"]
    assert values["Separate slopes"] == "SDSS 1.100 ± 0.000 · GAMA 1.100 ± 0.000"
    assert "0.000 ± 0.000" in values["GAMA − SDSS"]
    assert "GAMA with original photometry" not in values
    assert "41 plates" in values["Uncertainties"]
    assert "161 above 10%" in values["Mass older than Planck18"]
    assert values["Over 10% beyond the age bound"] == "161/161 at the fitted rates · 0/161 counting only whole bins"
    assert "3673.0 Å" in values["GAMA fitted edges"]

    # The catalogue has a different order and omits the duplicate imaging ID.
    original = [SimpleNamespace(point=dict(r.point, age=r.point["age"] - .4 * r.point["universe"]))
                for r in reversed(gama) if r.point["id"] != "1-3"]
    rows = report.joint_aperture_rows(sdss, gama, imaging, draws=50, gama_catalogue=original)
    paired = {r["label"]: r["value"] for r in rows}
    assert paired["Joint slope"] == values["Joint slope"]
    assert "0.700 ± 0.000" in paired["GAMA with original photometry"]
    assert "GAMA − SDSS = -0.400 ± 0.000" in paired["Joint with original GAMA photometry"]
    assert "GAMA 0.400 ± 0.000" in paired["Switch GAMA to SDSS and WISE"]


def test_history_intervals_measure_mass_per_draw():
    edges = np.array([0., 1., 2., 3.])
    # Each of three different bursts lasts one Gyr at a constant rate.
    basis, q = report.history_quantiles(edges, np.eye(3))
    assert "3 saved draws" in basis
    np.testing.assert_allclose(q["t50"], [.82, 1.5, 2.18])
    np.testing.assert_allclose(q["d60"], .6)
    np.testing.assert_allclose(q["d80"], .8)


def test_weighted_history_uses_all_draws_and_analytic_delayed_times(monkeypatch):
    from scipy.special import gammainc

    edges = np.array([0., 1., 2.])
    monkeypatch.setattr(report, "sfh_bin_rates",
                        lambda ratios, times: np.eye(2)[ratios[:, 0]] / 1e9)
    weights = np.array([.2, .8])
    basis, q = report.history_quantiles(edges, None, {"logsfr_ratios": np.array([[0], [1]])}, weights)
    assert "Nested" in basis
    np.testing.assert_allclose(q["nested_age"], [.5, .875, 1.3])
    np.testing.assert_allclose(q["t50"], [.5, .875, 1.3])
    np.testing.assert_allclose(q["d60"], .6)
    samples = {"tau_gyr": np.array([.4]), "onset_gyr": np.array([1.])}
    basis, q = report.history_quantiles(edges, None, samples, np.ones(1))
    assert "analytic" in basis
    np.testing.assert_allclose(gammainc(2., (1. - q["t50"]) / .4) / gammainc(2., 2.5), .5)
    assert 0 < q["d60"][1] < q["d80"][1] < 1.


def test_history_literature_overlapping_source_and_resolution():
    _, age, width = report.published_history("DeepDive-106", report.DEEPDIVE_HISTORY)
    assert age[1] == pytest.approx(.386, abs=.001)
    np.testing.assert_allclose(age - age[1], [-.01, 0, .03])
    np.testing.assert_allclose(width, [.108, .13, .138])
    edges = np.array([0., .03, .1, .1406, .1977, .278, .391, .5498, .7731, 1.087, 5.])
    p = {"id": "DeepDive-106", "flags": [], "parameters": []}
    r = SimpleNamespace(point=p, meta=dict(history=dict(t50=age, d60=width + .1),
                                           edges=edges, rate_ratios=len(edges) - 2))
    rows = report.history_comparison([r], report.DEEPDIVE_HISTORY, "DeepDive", "d60")
    assert "1/1" in rows[0]["value"] and "0/1" in rows[1]["value"]
    assert len(p["flags"]) == 1 and "162 Myr" in p["flags"][0]["text"]
    p["flags"].clear()
    edges[3:9] = np.arange(2, 8) / 10
    report.history_comparison([r], report.DEEPDIVE_HISTORY, "DeepDive", "d60")
    assert not p["flags"]
    shared = report.DEEPDIVE_HISTORY.keys() & report.EXCELS_HISTORY.keys()
    assert shared == {"DeepDive-80"}
    _, _, shorter = report.published_history("DeepDive-80", report.DEEPDIVE_HISTORY)
    number, _, longer = report.published_history("DeepDive-80", report.EXCELS_HISTORY)
    assert number == 50789 and longer[2] < shorter[0]


def test_joint_likelihood_power_recovers_fixed_prior_and_known_age_quantiles(tmp_path, monkeypatch):
    edges = np.array([0., 1., 3.])
    # In units of solar masses per year each row forms one solar mass.
    rates = np.array([[1., 0.], [.5, .25], [0., .5]]) * 1e-9
    likelihood = np.array([1., 4., 16.])
    with h5py.File(tmp_path / report.POSTERIOR, "w") as f:
        f["samples/log_likelihoods"] = np.r_[-np.inf, np.log(likelihood) - 50000.]
        f["samples/log_weights"] = np.r_[-np.inf, np.log(likelihood) - 50003.]
        f["samples/logsfr_ratios"] = np.arange(4)[:, None]

    def binned(parameters, times):
        np.testing.assert_allclose(times, edges * 1e9)
        return rates[parameters[:, 0] - 1]

    monkeypatch.setattr(report, "sfh_bin_rates", binned)
    q, sizes = report.age_at_powers(tmp_path, edges)
    for i, power in enumerate(report.POWERS):
        w = likelihood**power
        np.testing.assert_allclose(q[i], np.interp([.16, .5, .84], w.cumsum() / w.sum(), [.5, 1.25, 2.]))
        assert sizes[i] == pytest.approx(w.sum()**2 / (w @ w))


def test_clock_recovery_keeps_simulations_paired_and_applies_both_controls():
    rng = np.random.default_rng(987)
    z = np.linspace(.05, .3, 90)
    t = Planck18.age(z).value
    fibre = .2 + z + rng.normal(0., .04, len(t))
    sigma = rng.uniform(250., 350., len(z))
    records = [SimpleNamespace(point=dict(z=v, universe=a, fibre_ratio=f),
                               meta=dict(catalogue_sigma=s, selection_source="sdss_dr17_model"))
               for v, a, f, s in zip(z, t, fibre, sigma)]
    hosts = np.arange(0, len(t), 2)
    truth = np.array([np.full(len(hosts), 8.), t[hosts] - 3.])
    shared = rng.normal(size=(len(hosts), 1))
    observed = (t - 2. - 3. * fibre + np.log10(sigma))[:, None] * np.array(report.POWERS)
    ages = truth[:, :, None] * np.array(report.POWERS) + shared
    trials = ages[..., None] + np.array([-2., 0., 2.])
    rows = report.clock_recovery_rows(records, observed, trials, truth, hosts, np.arange(len(t)) // 3, draws=60)
    values = {r["label"]: r["value"] for r in rows}
    for power in report.POWERS:
        main = values[f"All galaxies · weight {power:g}"]
        fixed = values[f"Fixed σ and fibre ratio · weight {power:g}"]
        assert f"recovered change = {power:.3f} ± 0.000" in main
        assert f"recovered change = {power:.3f} ± 0.000" in fixed
        assert f"Observed C = {power:.3f} ± 0.000" in fixed
        assert f"Observed C = {power:.3f} ± 0.000" not in main


def test_catalogue_units_and_invalid_measurements():
    key = (295, 51985, 1)
    raw = {
        "PLATE": "295",
        "MJD": "51985",
        "FIBERID": "001",
        "CLASS_NOQSO": "GALAXY",
        "Z_NOQSO": "0.1",
        "Chabrier_MILES_age_massW": "7.5e9",
        "Chabrier_MILES_metallicity_massW": "2",
        "Chabrier_ELODIE_age_massW": "-9999",
        "Chabrier_ELODIE_metallicity_massW": "-9999",
    }
    ff = sdss.firefly([raw])[key]
    assert ff["MILES_age_gyr"] == 7.5
    assert ff["MILES_log_z_solar"] == pytest.approx(np.log10(2))
    assert "ELODIE_age_gyr" not in ff
    assert sdss.gallazzi([b"295 51985 1 9.5 9.9 10"], {key}, age=True)[key] == 10
    assert sdss.gallazzi([b"295 51985 1 -2 -1.8 -1.699"], {key}, age=False)[key] == pytest.approx(0, abs=1e-4)
    assert sdss.gallazzi([b"295 51985 1 -99 -99 -99"], {key}, age=False) == {}


def save_target(path, arm, target, z, age, number):
    folder = path / "fits" / arm / f"{number}-{target}"
    folder.mkdir(parents=True)
    with h5py.File(folder / report.DERIVED, "w") as f:
        f.attrs.update(
            target_id=target,
            redshift=z,
            photometry_source="catalogue",
            random_seed=17,
            num_live=100,
            num_inner_steps=12,
            num_delete=10,
            logZ_tol=-5.0,
            n_likelihood_calls=155,
        )
        f.create_group("diagnostics").attrs.update(passed=True, posterior_weight_ess=820.0)
        f["sfh/mass_weighted_age_gyr"] = np.float32([age - 0.1, age, age + 0.1])
        f["sfh/mass_fraction_draws"] = [[0.5, 0.5]] * 3
        f["sfh/lookback_time_gyr"] = [0.0, 5.0, 15.0]
        f["spectrum/wavelength"] = np.arange(4000.0, 4004.0) * (1 + z)
        f["spectrum/mask"] = [0, 1, 1, 1]
        f["spectrum/observed"] = [50.0, 5.0, 5.0, 5.0]
        f["spectrum/uncertainty"] = np.ones(4)
        f["photometry/filters"] = [b"NUV", b"FUV"]
        f["photometry/wavelength"] = [2200.0, 1500.0]
        f["photometry/observed"] = [2.0e-9, np.nan]
        f["photometry/uncertainty"] = [1.0e-10, 0.0]
        f["photometry/posterior_q50"] = [2.5e-9, 1.0e-8]
        f["photometry/mask"] = [1, 0]
    with h5py.File(folder / report.POSTERIOR, "w") as f:
        f["model/param_names"] = [b"logzsol", b"afe", b"cfe", b"nfe"]
        f["model"].attrs["metallicity_axis_meaning"] = "feh"
        f.create_group("model/priors").attrs["afe"] = '{"type":"Uniform","low":-0.2,"high":0.6}'
        f["samples/log_weights"] = np.log([0.3, 0.7])
        for key, value in {"afe": 0.35, "logzsol": -0.12, "cfe": 0.18, "nfe": 0.40}.items():
            f["samples/" + key] = [value, value]
        f.create_group("obs/spectrum")
    (folder / "ns_progress.jsonl").write_text('{"iteration": 7, "delta_logZ": -5.1}\n')
    return {
        "target": target,
        "arm": arm,
        "name": f"{arm}/{target}",
        "priors": {},
        "seed": 17,
        "settings": {"data_source": "test", "rest_range": [3700, 7000]},
        "target_metadata": {"object_id": number},
    }


def test_recent_component_keeps_the_measured_nuv_source(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    monkeypatch.setattr(report, "survey_properties", lambda source: {})
    root = tmp_path / "results/gama-hunt-clock/recent-galex"
    cell = save_target(root / "run", "recent_galex", "hunt-123", .08, 8., 123)
    source = root / "hunt-123.npz"
    np.savez(source, photometry_flux=np.array([2.e-9, np.nan]))
    cell["settings"].update(data_source="gama_dr4", mock_data=str(source.relative_to(tmp_path)))
    record = report.read_fit(root / "run/manifest.json", cell, "rev", tmp_path)
    assert "GalexMainv02 NUV" in record.meta["photo"]
    assert "truth" not in record.meta
    assert report.row("Photometry", record.meta["photo"]) in record.point["parameters"]
    assert any(f["label"] == "Fit inputs" for f in record.point["files"])


def test_original_sdss_membership_and_independent_sample(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    monkeypatch.setattr(report, "members", report.members.__wrapped__)
    original = tmp_path / "results/sdss-500-prep-2026-11-26"
    original.mkdir(parents=True)
    (original / "sample.csv").write_text("target,in_existing_50\na,1\nb,0\n")
    assert report.members("sdss_dr17") == {"a"}
    assert report.members("sdss_dr17_model") == {"a", "b"}
    for key, name in (("correct50", "Independent test"), ("correct10", "Pilot")):
        path = tmp_path / key
        c = save_target(path, "corrected_wide", "b", .08, 8., 111)
        c["settings"].update(data_source="sdss_dr17_model", mock_data=f"results/sdss-noise-clock/{key}/b.npz")
        record = report.read_fit(path / "manifest.json", c, "rev", tmp_path)
        assert record.meta["subset"].startswith(name)
        assert "441 SDSS" in record.meta["adjustment"]


def test_paper_starts_with_the_same_galaxies_on_both_original_legac_grids(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "ROOT", tmp_path)
    monkeypatch.setattr(report, "PAPER", [(report.NARROW, "dr3_cn_free_age15", 2)])
    output = tmp_path / "results"
    first = output / report.LEGAC_PLANCK[1] / "run"
    recovery = output / report.LEGAC_PLANCK[2] / "run"
    fixed = output / report.NARROW / "pilot" / "run"

    def write_run(folder, cells):
        (folder / "manifest.json").write_text(json.dumps({
            "source": {"experiment": cells, "commit": "rev"},
            "completed_cells": [c["name"] for c in cells],
        }))

    a = save_target(first, "dr3_cn_free_w", "M1_111", .68, 5., 111)
    b = save_target(recovery, "dr3_cn_free_w", "M2_222", .88, 4., 222)
    write_run(first, [a, b])  # One retrieval exists only in the later batch.
    write_run(recovery, [b])
    write_run(fixed, [
        save_target(fixed, "dr3_cn_free_age15", "M1_111", .68, 8., 111),
        save_target(fixed, "dr3_cn_free_age15", "M2_222", .88, 7., 222),
    ])
    planck, constant = report.grouped_runs([], [], True)
    assert [planck[0], constant[0]] == ["Original · Planck bins", "Original · fixed 15 Gyr"]
    assert [p.parent for p, _, _ in planck[2]] == [first, recovery]
    assert [c["target"] for _, c, _ in planck[2]] == [c["target"] for _, c, _ in constant[2]]
    with pytest.raises(ValueError, match="same targets"):
        report.original_legac({"M1_111", "M3_333"})


def test_report_distinguishes_an_added_component_from_all_recent_stars(tmp_path):
    cell = save_target(tmp_path, "sample", "a", .68, 5., 111)
    folder = tmp_path / "fits/sample/111-a"
    with h5py.File(folder / report.POSTERIOR, "r+") as saved:
        names = list(saved["model/param_names"][:])
        del saved["model/param_names"]
        saved["model/param_names"] = names + [b"tau_gyr", b"log_recent_fraction"]
        for k, lo, hi, val in [("tau_gyr", 0.001, 2., 1.99), ("log_recent_fraction", -6., -1., -2.)]:
            saved["model/priors"].attrs[k] = json.dumps(dict(type="Uniform", low=lo, high=hi))
            saved["samples/" + k] = [val, val]
    fit = report.read_fit(tmp_path / "manifest.json", cell, "rev", tmp_path)
    rows = {r["label"]: r["value"] for r in fit.point["parameters"]}
    # The first 5 Gyr bin contains half of the mass. Two fifths of that bin enter the total.
    assert rows[report.RECENT_MASS["last_two_gyr"]] == "20.000%"
    assert rows[report.RECENT_MASS["constant_component"]] == "1.000%"
    assert any(f["type"] == "Prior edge" and "SFH τ" in f["text"] for f in fit.point["flags"])
    groups, _ = report.describe([fit], {"slope": None}, {})
    details = {r["label"]: r["value"] for g in groups for r in g["rows"]}
    assert "6.3 Myr to 2 Gyr" in details["Star formation"]
    assert details[report.RECENT_MASS["constant_component"] + " (%)"] == "1.000 [1.000, 1.000]"


@pytest.mark.parametrize("ratios, description", [(2, "mean of adjacent edge rates"), (1, "one rate per bin")])
def test_sfh_rate_count_from_posterior(tmp_path, ratios, description):
    cell = save_target(tmp_path, "sample", "a", .68, 5., 111)
    with h5py.File(tmp_path / "fits/sample/111-a" / report.POSTERIOR, "r+") as saved:
        saved["samples/logsfr_ratios"] = np.ones((2, ratios))
    record = report.read_fit(tmp_path / "manifest.json", cell, "rev", tmp_path)
    settings, _ = report.describe([record], {"slope": None}, {})
    text = next(r["value"] for g in settings for r in g["rows"] if r["label"] == "Star formation")
    assert f"{ratios} rate ratios, {description}" in text
    grid = next(r["value"] for g in settings for r in g["rows"] if r["label"] == "SFH edges (Gyr)")
    np.testing.assert_allclose(np.fromstring(grid, sep=","), record.meta["edges"], rtol=5e-5)


def test_manifest_to_self_contained_viewer(tmp_path):
    path = tmp_path / "source"
    cells = [
        save_target(path, arm, f"id-{i}", z, 7.0 - 2 * z + offset, i)
        for arm, offset in (("first", 0), ("second", 1))
        for i, z in enumerate((0.2, 0.4, 0.7))
    ]
    with h5py.File(path / "fits/second/0-id-0" / report.DERIVED, "r+") as saved:
        saved["spectrum/observed"][0] = 1.0  # masked pixel
        saved["spectrum/observed"][1] = np.nextafter(5.0, 6.0)
        saved["spectrum/uncertainty"][2] = 2.0
        saved["photometry/observed"][0] = 2.1e-9
    with h5py.File(path / "fits/second/1-id-1" / report.DERIVED, "r+") as saved:
        saved["spectrum/mask"][2] = 0
    manifest = path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "source": {"experiment": cells, "commit": "version"},
                "completed_cells": [c["name"] for c in cells[:-1]],
            }
        )
    )
    out = tmp_path / "report"
    report.build([path], out, sample={"cuts": "σ > 250 < 450 </script><script>bad()</script>"})
    html = (out / "clock.html").read_text()
    assert "__CLOCK_JSON__" not in html and "<script>bad()" not in html
    data = json.loads(html.split('id="clock-data">')[1].split("</script>")[0])
    first, second = data["series"]
    assert [len(s["points"]) for s in (first, second)] == [3, 2]
    assert first["slope"] > 0 and second["se"] is None
    point = first["points"][0]
    assert point["age"] == pytest.approx(6.6)
    assert point["sn"] == 5.0
    assert point["cfe"] == pytest.approx(0.18)
    assert point["bands"][0]["obs"] == pytest.approx(7.262)
    assert point["bands"][0]["pull"] == pytest.approx(-5.0)
    assert point["bands"][1]["pull"] is None
    assert all((out / item["href"]).is_file() for item in point["files"])
    assert not any(f["type"] == "Metallicity" for f in point["flags"])
    assert data["comparisons"][0]["rows"][:2] == [
        report.row("Matched IDs", 2),
        report.row("Median ΔT (Gyr)", "+1.000"),
    ]
    assert data["comparisons"][0]["rows"][3] == report.row("Mean |ΔT| (Gyr)", "1.000 ± 0.000")
    checks = {r["label"]: r["value"] for r in data["comparisons"][0]["rows"]}
    assert checks["Identical fitted wavelengths · observed"] == "1/2"
    assert checks["Same flux on those grids"] == "1/1"
    assert checks["Same statistical errors on those grids"] == "0/1"
    assert checks["Bands · + added, − removed, Δ flux or error"] == "ΔNUV (1/2)"
    assert len(list(out.glob("*.svg"))) == 2
    for svg in out.glob("*.svg"):
        ElementTree.parse(svg)
    single = tmp_path / "single"
    report.build([manifest], single, arms=["first"])
    ElementTree.parse(single / "age-vs-redshift.svg")


def test_parameters_give_the_span_of_automatic_calibration_orders(tmp_path):
    path = tmp_path / "source"
    cells = [save_target(path, "first", f"id-{i}", z, 7.0 - 2 * z, i) for i, z in enumerate((0.2, 0.4, 0.7))]
    for i, order in enumerate((29, 35, 35)):
        with h5py.File(path / f"fits/first/{i}-id-{i}" / report.DERIVED, "r+") as saved:
            saved.attrs.update(calibration_order=order, calibration_prior_sigma=[0.3] + [0.1] * order)
        with h5py.File(path / f"fits/first/{i}-id-{i}" / report.POSTERIOR, "r+") as saved:
            saved["model"].attrs["calibration_marginalized"] = True
    (path / "manifest.json").write_text(json.dumps(
        {"source": {"experiment": cells, "commit": "version"}, "completed_cells": [c["name"] for c in cells]}))
    report.build([path], tmp_path / "report")
    html = (tmp_path / "report/clock.html").read_text()
    data = json.loads(html.split('id="clock-data">')[1].split("</script>")[0])
    assert "Chebyshev degree 29–35, marginalised" in json.dumps(data, ensure_ascii=False)
    assert "constant 0.3, other terms 0.1" in json.dumps(data, ensure_ascii=False)


@pytest.mark.skipif(not shutil.which("node"), reason="viewer navigation uses JavaScript")
def test_bookmark_keeps_the_pair_after_a_new_run_changes_the_arm_numbers():
    html = (report.ROOT / "scripts/clock_viewer.html").read_text()
    navigation = html[html.index("const viewKey ="):html.index('window.addEventListener("hashchange"')]
    subprocess.run(["node"], check=True, input="""
        const assert = require("node:assert/strict");
        const series = [
            {id:"arm-1", origin:"pilot", arm:"continuity"},
            {id:"arm-2", origin:"50 & 10", arm:"continuity"}
        ];
        let run = series[1];
        const controls = {arm:{}, other:{value:"arm-1"}, compare:{hidden:false}};
        const $ = id => controls[id];
        const document = {querySelectorAll: () => []};
        const location = {hash:""};
        const history = {replaceState: (_, title, hash) => location.hash=hash};
        function showComparison(show) { controls.compare.hidden=!show; }
        function openRun() { run=series.find(s=>s.id===controls.arm.value); }
    """ + navigation + """
        saveView();
        series.unshift({origin:"earlier",arm:"continuity"});
        series.forEach((s,i) => s.id="arm-"+(i+1));
        run=undefined;
        restoreView();
        assert.equal(run.origin,"50 & 10");
        assert.equal(controls.other.value,"arm-2");
        assert.equal(controls.compare.hidden,false);
        showComparison(false);
        saveView();
        restoreView();
        assert.equal(controls.compare.hidden,true);
    """, text=True)


def test_archived_dr2_parameter_conventions(tmp_path):
    target = "M1_210210"
    cell = save_target(tmp_path, "neb", target, 0.6, 5.3, 210210)
    cell["settings"].pop("data_source")
    cell["target_metadata"]["filename"] = f"legac_{target}_v2.0.fits"
    with h5py.File(next(tmp_path.glob("fits/*/*/ceridwen_result.h5")), "r+") as f:
        model = f["model"]
        del model.attrs["metallicity_axis_meaning"]
        model.attrs["parameter_block"] = "grid axes: [Fe/H] 13 nodes"
        model["param_names"][0] = "Z"
        model["priors"].attrs["Z"] = '{"type":"Uniform","low":-4.2327,"high":-1.2329}'
        model["priors"].attrs["nfe"] = "ClippedNormal(mean=0.3, sigma=0.1, low=-0.3, high=1.0)"
        f["samples/Z"] = f["samples/logzsol"][:] + np.log10(0.0185)
    r = report.read_fit(tmp_path / "manifest.json", cell, "old", tmp_path)
    assert r.settings["data_source"] == "legac_dr2"
    assert r.meta["priors"]["nfe"]["sigma"] == 0.1
    assert r.meta["priors"]["logzsol"]["low"] == pytest.approx(-2.49987, abs=1e-5)
    assert r.point["feh"] == pytest.approx(-0.12)


def test_build_after_success(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(experiment, "preflight", lambda *a, **kw: {"commit": "test"})
    monkeypatch.setattr(experiment, "regenerate_figures", lambda *_: None)
    monkeypatch.setattr(experiment, "rebuild_run_register", lambda: None, raising=False)
    monkeypatch.setattr(experiment, "build_clock_report", lambda path: calls.append(path))
    for code in (1, 0):
        monkeypatch.setattr(experiment, "Run", lambda *_, status=code: SimpleNamespace(execute=lambda: status))
        assert (
            experiment.main(
                ["run", "example.json", "--gpu", "RTX 5090", "--backend", "vast", "--output", str(tmp_path)]
            )
            == code
        )
        assert calls == ([] if code else [tmp_path])


def test_photometry_swap_keeps_gama_selection_and_spectral_scale(tmp_path, monkeypatch):
    target = "hunt-101"
    cell = save_target(tmp_path, "sdssphot", target, 0.18, 8.5, 101)
    cell["settings"]["data_source"] = "sdss_dr17_model"
    with h5py.File(next(tmp_path.glob("fits/*/*/ceridwen_derived_outputs.h5")), "r+") as saved:
        saved.attrs["photometry_source"] = "sdss_model_wise"
    monkeypatch.setattr(report, "members", lambda source: {target} if source == "gama_dr4" else set())
    monkeypatch.setattr(report, "survey_properties", lambda source: {target: {"aperture_scale": "2.9"}}
                        if source == "gama_dr4" else {})
    fit = report.read_fit(tmp_path / "manifest.json", cell, "rev", tmp_path)
    assert fit.meta["selection_source"] == "gama_dr4"
    assert fit.meta["scale"] == 2.9
    assert fit.meta["photo"] == "sdss_model_wise"


def test_repeats_match_galaxies_without_counting_exposures_twice(tmp_path, monkeypatch):
    original = {"M1_111", "M2_222"}
    monkeypatch.setattr(report, "members", lambda source: original if source == "legac_dr3" else set())
    folder = tmp_path / "run"
    cells = []
    for label, number, z, age in [
        ("M1_111", 111, .65, 5.), ("M2_222", 222, .8, 4.),
        ("M3_111", 111, .6501, 7.), ("M4_222", 222, .8002, 6.),
    ]:
        cell = save_target(folder, "overlap", label, z, age, number)
        cell["settings"]["data_source"] = "legac_dr3"
        cells.append(cell)
    (folder / "manifest.json").write_text(json.dumps({
        "source": {"experiment": cells, "commit": "rev"}, "completed_cells": [c["name"] for c in cells],
    }))
    data = report.build([folder], tmp_path / "out")
    first, second = data["series"]
    assert first["arm"] == "overlap" and second["arm"] == "overlap · repeat"
    assert {p["id"] for p in second["points"]} == {"M3_111", "M4_222"}
    assert {p["galaxy"] for p in second["points"]} == original
    checks = {r["label"]: r["value"] for r in data["comparisons"][0]["rows"]}
    assert checks["Matched galaxies · DR3 OBJECT"] == "2"
    assert checks["Same 4 Å rest cells"] == "2/2"
    assert checks["Identical fitted wavelengths · observed"] == "0/2"
    assert checks["Mean ΔT (Gyr)"] == "2.000 ± 0.000"
    assert "Paired ΔC" not in checks


def test_partitions_group_by_settings_and_compare_only_shared_ids(tmp_path):
    for subdir, ids, floor in [("part-1", [1, 2], 0.05), ("part-2", [3], 0.05), ("adjusted", [2, 3], 0.10)]:
        folder = tmp_path / subdir / "run"
        cells = []
        for i in ids:
            c = save_target(folder, "fit", f"id-{i}", 0.1 * i, 4.0 if floor == 0.05 else 4.0 + (-1) ** i, i)
            c["settings"]["photometry_floor"] = floor
            cells.append(c)
        (folder / "manifest.json").write_text(
            json.dumps(
                {"source": {"experiment": cells, "commit": "rev"}, "completed_cells": [c["name"] for c in cells]}
            )
        )
    data = report.build([tmp_path], tmp_path / "out")
    assert [(s["name"], len(s["points"])) for s in data["series"]] == [(tmp_path.name, 3), ("adjusted", 2)]
    changed = {r["label"]: r["value"] for r in data["comparisons"][0]["rows"]}
    assert changed["Matched IDs"] == "2"
    assert changed["Mean ΔT (Gyr)"] == "0.000 ± 0.707"
    assert changed["Mean |ΔT| (Gyr)"] == "1.000 ± 0.000"
    assert changed["Photometric floor"] == "5.0% → 10.0%"
