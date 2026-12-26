import json
import math
import os
import re
import warnings
from pathlib import Path

import numpy as np
import pytest

from scripts import run_ceridwen_vast_multi_gpu as runner


PROJECT_ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK_PATH = PROJECT_ROOT / "notebooks/ceridwen_integrated_photometry_spectra.ipynb"


@pytest.fixture(scope="module")
def target_manifest():
    return runner.build_target_manifest(num_shards=2, base_seed=20260830)


def test_manifest_selects_187_unique_objects(target_manifest):
    targets = target_manifest["targets"]

    assert target_manifest["eligible_spectra"] == 194
    assert target_manifest["unique_objects"] == 187
    assert len({target["object_id"] for target in targets}) == 187
    assert [target["sn"] for target in targets] == sorted(
        (target["sn"] for target in targets), reverse=True
    )


def test_manifest_has_stable_seeds_and_balanced_shards(target_manifest):
    targets = target_manifest["targets"]

    assert [target["manifest_index"] for target in targets] == list(range(187))
    assert [target["seed"] for target in targets] == list(
        range(20260830, 20260830 + 187)
    )
    assert [target["shard_index"] for target in targets] == [
        index % 2 for index in range(187)
    ]
    assert sum(target["shard_index"] == 0 for target in targets) == 94
    assert sum(target["shard_index"] == 1 for target in targets) == 93


def test_reference_target_keeps_manifest_seed(target_manifest):
    target = next(
        target for target in target_manifest["targets"] if target["spect_id"] == "M1_210210"
    )

    assert target == {
        "manifest_index": 2,
        "object_id": 210210,
        "spect_id": "M1_210210",
        "sn": pytest.approx(62.2),
        "shard_index": 0,
        "seed": 20260832,
    }


def test_control_process_keeps_validation_off_gpu(monkeypatch, tmp_path):
    monkeypatch.delenv("JAX_PLATFORMS", raising=False)
    args = runner._parser().parse_args(
        ["--write-targets-file", str(tmp_path / "targets.json")]
    )

    assert runner._run(args) == 0
    assert os.environ["JAX_PLATFORMS"] == "cpu"


def test_monitor_pulls_only_promised_per_target_files(monkeypatch, tmp_path):
    endpoint = runner._monitor_endpoint("49277679:ssh8.vast.ai:37678:1")
    manifest = {
        "targets": [{"object_id": 233129, "spect_id": "M10_233129"}],
        "results": {"M10_233129": {"status": "complete"}},
    }
    validations = 0
    commands = []

    def validate(*_args):
        nonlocal validations
        validations += 1
        if validations == 1:
            raise FileNotFoundError

    monkeypatch.setattr(runner, "_validate_result", validate)
    monkeypatch.setattr(
        runner, "_rsync_command", lambda _endpoint, *args: commands.append(args)
    )

    assert runner._pull_completed(
        endpoint, manifest, tmp_path, runner.DEFAULT_REMOTE_RESULT_ROOT
    ) == {"M10_233129"}
    result_pull = commands[1]
    assert "--include=execution.log" in result_pull
    assert "--include=ns_progress.jsonl" in result_pull
    assert "--include=ceridwen_result.h5" in result_pull
    assert "--include=ceridwen_derived_outputs.h5" in result_pull
    assert "--include=M10_233129_executed.ipynb" in result_pull
    assert "--exclude=*" in result_pull
    assert not any(".png" in argument or ".pkl" in argument for argument in result_pull)


def test_notebook_uses_production_model_and_sampler_contract():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])

    assert "drop_duplicates(\"OBJECT\", keep=\"first\")" in source
    assert '"spectrum_scaling": ClippedNormal' not in source
    assert '"spectrum_scaling": jnp.array' not in source
    assert '"calibration_fit_constant": True' in source
    assert 'fit_constant=SETTINGS["calibration_fit_constant"]' in source
    assert '"sampler": {"num_live": 500, "num_inner_steps": 33, "num_delete": 100, "logZ_tol": -5.0}' in source
    assert '"logzsol": "log10(Z/Z_sun) = [Fe/H] on this grid"' in source
    assert 'SSPDataAfe.load(ssp_path, zsun=0.0185, axis_meaning="feh")' in source
    assert '"calibration_order": "auto",' in source
    assert '"sfh_nbins": 14' in source
    assert "sfh_lookback_gyr" not in source
    assert "sfh_tbinmax_yr = universe_age * 0.85 * 1e9" in source
    assert 'scalar_draws("logzsol"), joint_bounds["logzsol"]' in source
    assert r"$\log_{10}(Z/Z_\odot)$" not in source
    assert "aperture_transfer" not in source
    # Every fit setting is a literal in the top cell; only the launcher's per-galaxy values come from the environment.
    assert sorted(set(re.findall(r'os\.environ\.get\("(CERIDWEN_[A-Z_]+)"', source))) == [
        "CERIDWEN_MANIFEST_INDEX",
        "CERIDWEN_NOTEBOOK_QUICK",
        "CERIDWEN_PLOTS",
        "CERIDWEN_RANDOM_SEED",
        "CERIDWEN_RESULT_DIR",
        "CERIDWEN_TARGET_ID",
    ]


def test_notebook_embeds_figures_and_writes_analysis_ready_hdf5():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])

    assert ".savefig(" not in source
    assert 'RESULT_DIR / "' not in source or ".png" not in source
    for group in ("summary", "sfh", "photometry", "spectrum", "diagnostics"):
        assert f'create_group("{group}")' in source
    assert "plt.show()" in source
    assert "np.where(spectrum_mask, spectrum_flux, np.nan)" in source


def test_shard_runs_one_fit_per_gpu_by_default():
    args = runner._parser().parse_args(["--shard-index", "0"])

    assert args.fits_per_gpu == runner.DEFAULT_FITS_PER_GPU
    assert runner.DEFAULT_FITS_PER_GPU == 1


def test_worker_memory_fraction_splits_the_device():
    assert runner._memory_fraction(1) is None
    assert runner._memory_fraction(2) == pytest.approx(0.42)
    assert runner._memory_fraction(3) == pytest.approx(0.28)

    target = {"seed": 1, "spect_id": "M1_1", "object_id": 1, "manifest_index": 0}
    env = runner._worker_environment(target, Path("/tmp/x"), runner._memory_fraction(3))
    assert env["XLA_CLIENT_MEM_FRACTION"] == "0.28"
    assert "XLA_CLIENT_MEM_FRACTION" not in runner._worker_environment(
        target, Path("/tmp/x"), runner._memory_fraction(1)
    )


def test_concurrent_shard_records_fits_per_gpu_and_every_target(monkeypatch, tmp_path):
    executed = []

    def execute(target, result_dir, mem_fraction=None):
        executed.append((target["spect_id"], mem_fraction))
        return 0

    validations = {}

    def validate(result_dir, spect_id):
        validations[spect_id] = validations.get(spect_id, 0) + 1
        if validations[spect_id] == 1:
            raise FileNotFoundError

    monkeypatch.setattr(runner, "_visible_gpu", lambda _minimum: {"memory_mib": 8188})
    monkeypatch.setattr(runner, "_execute_target", execute)
    monkeypatch.setattr(runner, "_validate_result", validate)
    args = runner._parser().parse_args(
        [
            "--num-shards",
            "63",
            "--shard-index",
            "0",
            "--fits-per-gpu",
            "3",
            "--output-root",
            str(tmp_path),
        ]
    )

    assert runner._run(args) == 0

    manifest = json.loads((tmp_path / "shard_0_manifest.json").read_text())
    assert manifest["status"] == "complete"
    assert manifest["fits_per_gpu"] == 3
    assert sorted(spect_id for spect_id, _ in executed) == sorted(
        target["spect_id"] for target in manifest["targets"]
    )
    assert len(executed) == 3
    assert {fraction for _, fraction in executed} == {0.28}
    assert all(
        result["status"] == "complete" for result in manifest["results"].values()
    )


def test_validator_counts_only_physical_parameter_groups():
    # dust_free samples the attenuation slope; free-z / free-sigma add zred / sigma_smooth.
    sampled = ["Z", "afe", "diffuse_dust_index", "diffuse_tau_kc", "log_f_calib",
               "logmass", "logsfr_ratios", "sigma_smooth", "spectrum_scaling", "zred"]
    assert runner.physical_parameter_names(sampled) == [
        "Z", "afe", "diffuse_tau_kc", "log_f_calib", "logmass", "logsfr_ratios",
        "spectrum_scaling",
    ]


def test_validator_ignores_the_noll_slope_and_bump():
    # The Noll slope and free UV bump sample extra nuisance groups like the
    # old dust slope; without them the finished fit fails validation (2026-09-24).
    baseline = ["Z", "afe", "diffuse_tau_noll", "log_f_calib",
                "logmass", "logsfr_ratios", "sigma_smooth", "zred"]
    assert runner.physical_parameter_names(baseline + ["diffuse_delta", "diffuse_Ebump"]) == \
        runner.physical_parameter_names(baseline)
    assert len(runner.physical_parameter_names(
        baseline + ["diffuse_delta", "diffuse_Ebump", "dust_ratio"])) == \
        runner.expected_physical_count(baseline + ["dust_ratio"])


def test_validator_expects_the_birth_cloud_dust_ratio():
    # dust1_on samples dust_ratio on top of the six baseline physical groups;
    # without it the finished fit fails validation (2026-09-24).
    baseline = ["Z", "afe", "diffuse_dust_index", "diffuse_tau_kc", "log_f_calib",
                "logmass", "logsfr_ratios", "sigma_smooth", "zred"]
    assert runner.expected_physical_count(baseline) == 6
    assert runner.expected_physical_count(baseline + ["dust_ratio"]) == 7
    assert runner.expected_physical_count(baseline + ["spectrum_scaling"]) == 7
    assert runner.expected_physical_count(
        baseline + ["dust_ratio", "spectrum_scaling"]) == 8
    assert len(runner.physical_parameter_names(baseline + ["dust_ratio"])) == 7


def test_notebook_defaults_to_the_continuity_sfh_prior():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    assert '"logsfr_ratios": StudentT(mean=0.0, scale=0.3, df=2.0)' in source


def test_notebook_defaults_to_a_free_dust_index():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    assert '"diffuse_delta": Uniform(low=-1.0, high=0.4)' in source


def test_notebook_defaults_to_the_uniform_tau_prior():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    assert '"diffuse_tau_noll": Uniform(low=0.0, high=1.0)' in source


def test_notebook_keeps_sampler_progress_out_of_the_cell_output():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    fit = source[source.index("joint_adapter = BlackJAXNestedSamplerAdapter("):]
    fit = fit[:fit.index(")\n")]
    assert "verbose=False" in fit
    assert 'progress_path=str(RESULT_DIR / "ns_progress.jsonl")' in fit


def test_notebook_marks_major_absorption_features():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    cells = ["".join(cell.get("source", [])) for cell in notebook["cells"]]
    source = "\n".join(cells)
    # The windows come from scripts/spectral_figures.py, not a notebook copy.
    assert 'sys.path.insert(0, str(PROJECT_ROOT / "scripts"))' in source
    assert "from spectral_figures import (" in source
    assert "mark_absorption_features," in source
    assert "def mark_absorption_features(ax" not in source
    assert "MARKED_FEATURES" not in source
    # Every spectral panel is marked; one side legend covers the figure.
    bottom_call = (
        'axes[1], z_catalog, xlabel="observed vacuum wavelength [angstrom]"'
    )
    residual = next(cell for cell in cells if "spectrum_plot_pull = np.where(" in cell)
    fit_figure = next(cell for cell in cells if "native_excluded_mask" in cell)
    polynomial = next(cell for cell in cells if "poly_q16, poly_q50, poly_q84" in cell)
    for cell in (residual, fit_figure, polynomial):
        assert bottom_call in cell
        assert "mark_absorption_features(axes[0], z_catalog, show_labels=False)" in cell
    for cell in (residual, polynomial):
        assert "spectral_tight_layout()" in cell
    # The fit figure's data legend sits below the panels, clear of the band names.
    assert 'loc="lower center"' in fit_figure
    assert "spectral_tight_layout(rect=(0, 0.04, 1, 1))" in fit_figure
    assert "rotation=90" not in source
    assert "labelpad=30" not in source


def test_marked_notebook_panels_reserve_space_for_the_side_legend():
    for name in ("ceridwen_test_spectra.ipynb", "ceridwen_integrated_photometry_spectra.ipynb"):
        notebook = json.loads((NOTEBOOK_PATH.parent / name).read_text())
        for cell in notebook["cells"]:
            source = "".join(cell.get("source", []))
            if "mark_absorption_features(" in source:
                assert "spectral_tight_layout(" in source


def test_result_roots_default_to_the_current_production_run(monkeypatch):
    monkeypatch.delenv("CERIDWEN_OUTPUT_ROOT", raising=False)
    monkeypatch.delenv("CERIDWEN_REMOTE_RESULT_ROOT", raising=False)
    args = runner._parser().parse_args([])

    assert args.output_root == PROJECT_ROOT / "results/dr2-quiescent-new-defaults"
    assert args.remote_result_root == (
        "/workspace/cosmic-chronometers-jwst/results/dr2-quiescent-new-defaults"
    )


def test_result_roots_follow_the_environment_and_then_the_flags(monkeypatch, tmp_path):
    monkeypatch.setenv("CERIDWEN_OUTPUT_ROOT", str(tmp_path / "env-root"))
    monkeypatch.setenv("CERIDWEN_REMOTE_RESULT_ROOT", "/workspace/x/results/env-root")
    from_env = runner._parser().parse_args([])

    assert from_env.output_root == tmp_path / "env-root"
    assert from_env.remote_result_root == "/workspace/x/results/env-root"

    from_flags = runner._parser().parse_args(
        ["--output-root", str(tmp_path / "flag-root"),
         "--remote-result-root", "/workspace/x/results/flag-root"]
    )
    assert from_flags.output_root == tmp_path / "flag-root"
    assert from_flags.remote_result_root == "/workspace/x/results/flag-root"


def test_monitor_reads_and_pulls_from_the_given_remote_root(monkeypatch, tmp_path):
    endpoint = runner._monitor_endpoint("49277679:ssh8.vast.ai:37678:1")
    manifest = {
        "targets": [{"object_id": 233129, "spect_id": "M10_233129"}],
        "results": {"M10_233129": {"status": "complete"}},
    }
    remote_root = "/workspace/cosmic-chronometers-jwst/results/dr2-quiescent-new-defaults"
    commands = []
    ssh_commands = []

    def fake_ssh(command, **_kwargs):
        ssh_commands.append(command)
        return type("Completed", (), {"stdout": "{}"})()

    monkeypatch.setattr(runner, "_validate_result", lambda *_args: None)
    monkeypatch.setattr(
        runner, "_rsync_command", lambda _endpoint, *args: commands.append(args)
    )
    monkeypatch.setattr(runner.subprocess, "run", fake_ssh)

    runner._remote_manifest(endpoint, remote_root)
    assert f"{remote_root}/shard_1_manifest.json" in ssh_commands[0]

    runner._pull_completed(endpoint, manifest, tmp_path, remote_root)
    assert all(
        "rtx-5060-dr2-quiescent-full-spectrum" not in argument
        for argument in commands[0]
    )
    assert f"root@ssh8.vast.ai:{remote_root}/targets.json" in commands[0]


def test_feh_offset_is_the_afe_grid_solar_reference():
    from scripts import build_dr2_quiescent_summary as summary

    assert summary.FEH_OFFSET == pytest.approx(-math.log10(0.0185), abs=1e-7)
    assert summary.SUMMARY_PARAMS["logzsol"] == "feh"


def test_summary_script_takes_a_result_root_and_an_output_path():
    from scripts import build_dr2_quiescent_summary as summary

    defaults = summary._parser().parse_args([])
    assert defaults.result_root == PROJECT_ROOT / "results/dr2-quiescent-new-defaults"
    assert defaults.out_path == PROJECT_ROOT / "results/dr2-quiescent-new-defaults-summary.csv"

    chosen = summary._parser().parse_args(
        ["--result-root", "results/dr2-quiescent-new-defaults",
         "--out-path", "results/dr2-quiescent-new-defaults-summary.csv"]
    )
    assert chosen.result_root == Path("results/dr2-quiescent-new-defaults")
    assert chosen.out_path == Path("results/dr2-quiescent-new-defaults-summary.csv")


def test_destroy_skips_the_interactive_confirmation(monkeypatch):
    """`vastai destroy` prompts and exits 0 when it aborts, so the monitor's
    teardown must not rely on the exit code alone to know it ran."""
    endpoints = [{"instance_id": 50104285}, {"instance_id": 50104286}]
    calls = []
    monkeypatch.setattr(
        runner.subprocess, "run", lambda command, **_kwargs: calls.append(command)
    )

    runner._set_instances(endpoints, "destroy")
    assert calls == [
        ["vastai", "destroy", "instance", "50104285", "-y"],
        ["vastai", "destroy", "instance", "50104286", "-y"],
    ]

    calls.clear()
    runner._set_instances(endpoints, "stop")
    assert calls == [
        ["vastai", "stop", "instance", "50104285"],
        ["vastai", "stop", "instance", "50104286"],
    ]


def test_notebook_samples_redshift_and_sigma_by_default():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    source = "\n".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    assert '"zred": "Uniform(z_cat - zred_half_width, z_cat + zred_half_width)"' in source
    assert '"zred_half_width": 0.1,' in source
    assert 'projector="fft" if "zred" in PRIORS else "chain"' in source
    assert 'Kinematics(sigma_gal="sigma_smooth"' in source
    assert "mean=sigma_star,\n        sigma=sigma_star_err," in source

def _assembled(request, **settings):
    """Execute the maintained assembly on a small in-memory SSP, without fitting."""
    import ast
    import jax
    import jax.numpy as jnp

    # The fit workers set JAX_USE_SIMPLIFIED_JAXPR_CONSTANTS=True (runner._worker_environment).
    previous = jax.config.jax_use_simplified_jaxpr_constants
    jax.config.update("jax_use_simplified_jaxpr_constants", True)
    request.addfinalizer(lambda: jax.config.update("jax_use_simplified_jaxpr_constants", previous))
    import numpy as np
    from ceridwen import Cosmology
    from ceridwen.broadening import Instrument, Kinematics
    from ceridwen.cosmology import age_gyr, luminosity_distance_mpc
    from ceridwen.csp import CSPBasis_afe
    from ceridwen.ssps import SSPDataAfe
    from ceridwen.model import SedModel, logsfr_ratios_to_sfh, mass_mapped_beta, mass_mapped_zh
    from ceridwen.observation import Photometry, Spectrum
    from ceridwen.likelihood import PolynomialCalibration
    from ceridwen.sampler.priors import ClippedNormal, StudentT, Uniform
    from scipy.optimize import brentq

    cells = ["".join(c.get("source", [])) for c in json.loads(NOTEBOOK_PATH.read_text())["cells"]
             if c["cell_type"] == "code"]
    env = dict(np=np, jnp=jnp, age_gyr=age_gyr, brentq=brentq, luminosity_distance_mpc=luminosity_distance_mpc,
               CSPBasis_afe=CSPBasis_afe,
               SedModel=SedModel, logsfr_ratios_to_sfh=logsfr_ratios_to_sfh,
               mass_mapped_beta=mass_mapped_beta, mass_mapped_zh=mass_mapped_zh,
               ClippedNormal=ClippedNormal, StudentT=StudentT, Uniform=Uniform,
               PolynomialCalibration=PolynomialCalibration, Cosmology=Cosmology, Kinematics=Kinematics)
    settings_cell = next(c for c in cells if "SETTINGS = {" in c)
    for node in ast.parse(settings_cell).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in {"SETTINGS", "PRIORS"} for t in node.targets):
            exec(compile(ast.Module(body=[node], type_ignores=[]), "settings", "exec"), env)
    env["SETTINGS"].update({"abundance_response": None, **settings})  # the tiny grid has no alf response
    wave = jnp.geomspace(1000., 30000., 256)
    # logzsol range [-1.6, 0]: holds the mass-mapped logzsol_bins at theta_init (down to -1.1).
    env["ssp"] = SSPDataAfe(jnp.array([-3.0, -1.4]), jnp.array([-3., -1., 0., 1.2]), wave,
                            jnp.ones((2, 2, 4, 256)) * 1e-15, ssp_afe=jnp.array([-.2, .6]),
                            zsun=10 ** -1.4, axis_meaning="feh")
    spec_wave = np.linspace(6000., 9000., 64)
    env.update(z_catalog=.7, sigma_star=180., sigma_star_err=10., phot_flux=np.ones(1))
    env["phot_obs"] = Photometry(filters=["sdss_r0"], flux=np.ones(1), uncertainty=np.ones(1),
                                 name="photometry")
    env["spectrum_obs"] = Spectrum(wavelength=spec_wave, flux=np.ones(64),
                                    uncertainty=np.ones(64), name="spectrum",
                                    instrument=Instrument.R_fwhm(3500.), projector="fft")
    assembly = ast.parse(next(c for c in cells if "joint_csp = CSPBasis_afe(" in c))
    # Supply the tiny grid instead of fetching production data.
    start = next(i for i, node in enumerate(assembly.body)
                 if isinstance(node, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == "universe_age" for t in node.targets))
    exec(compile(ast.Module(body=assembly.body[start:], type_ignores=[]), "assembly", "exec"), env)
    return env, cells


def test_recent_edges_keep_the_same_number_of_rates_and_preserve_older_edges(request):
    import numpy as np

    original = _assembled(request, sfh_grid_age=5.)[0]
    recent = [.2, .3, .4, .5, .6, .7]
    new = _assembled(request, sfh_grid_age=5., sfh_recent_edges_gyr=recent)[0]
    expected = original["lookback_template"].copy()
    expected[3:9] = recent
    np.testing.assert_array_equal(new["lookback_template"], expected)
    np.testing.assert_allclose(np.asarray(new["joint_csp"].sfh_times) / 1e9, expected)
    assert new["N_BINS"] == original["N_BINS"] == 14
    assert new["N_RATIOS"] == original["N_RATIOS"] == 13


def test_sfh_old_bins_replace_only_the_oldest_edges(request):
    import numpy as np

    continuity = np.array([0.0, 10.0**7.4772 / 1e9]
                          + (10.0 ** np.linspace(8.0, np.log10(15.0 * 0.85 * 1e9), 12) / 1e9).tolist() + [15.0])
    # Off by default: the 14 continuity bins, bit for bit.
    np.testing.assert_array_equal(_assembled(request, sfh_grid_age=15.0)[0]["lookback_template"], continuity)
    env = _assembled(request, sfh_grid_age=15.0, sfh_old_bins=[3, 8])[0]
    edges = env["lookback_template"]
    np.testing.assert_array_equal(edges[:12], continuity[:12])
    np.testing.assert_array_equal(edges[11:], np.linspace(continuity[11], 15.0, 9))
    np.testing.assert_allclose(np.diff(edges[11:]), (15.0 - continuity[11]) / 8, rtol=1e-12)
    assert env["N_BINS"] == 19
    assert env["joint_csp"].sfh_basis_fastpath
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        env["joint_model"].predict(env["joint_model"].theta_init)
    assert not [w for w in caught if "fast path" in str(w.message)]


def test_constant_calibration_active_assembly_and_exports(request):
    import ast
    import jax.numpy as jnp
    import numpy as np

    env, cells = _assembled(request)
    model = env["joint_model"]
    assert not (model.theta_init.keys() - model.priors.keys())
    assert "diffuse_c_r" not in model.theta_init
    np.testing.assert_array_equal(model.transforms["diffuse_c_r"](model.theta_init), [0.0])
    for names in (env["PRIORS"], env["joint_initial"], model.priors, model.theta_init, model.param_names):
        assert "spectrum_scaling" not in names
    # The production model must run on the SFH-basis fast path.
    assert env["joint_csp"].sfh_basis_fastpath
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        prediction = model.predict(model.theta_init)
    assert not [w for w in caught if "fast path" in str(w.message)]
    unity = model.predict({**model.theta_init, "spectrum_scaling": jnp.array([1.])})
    for key in prediction:
        np.testing.assert_array_equal(prediction[key], unity[key])
    fit_cell = ast.parse(next(c for c in cells if "calibration_polynomial =" in c))
    assignment = next(n for n in fit_cell.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == "calibration_polynomial" for t in n.targets))
    env["SETTINGS"]["calibration_order"] = 10  # the observation cell resolves "auto"; it does not run here
    exec(compile(ast.Module(body=[assignment], type_ignores=[]), "calibration", "exec"), env)
    cal = env["calibration_polynomial"]
    assert cal.fit_constant and cal.n_coeff == 11 and cal.order == 10
    np.testing.assert_array_equal(cal.basis[:, 0], np.ones(64))
    np.testing.assert_array_equal(cal.prior_sigma, [.3] + [.1] * 10)
    coeffs = np.arange(22).reshape(2, 11) * .001
    env["calibration_coefficients"] = coeffs
    np.testing.assert_allclose(cal.polynomial(coeffs[0]), 1 + np.polynomial.chebyshev.chebval(cal.x, coeffs[0]))
    summary_cell = next(c for c in cells if "summary_draws = {" in c)
    comp = next(n for n in ast.walk(ast.parse(summary_cell)) if isinstance(n, ast.DictComp)
                and "calibration a_" in ast.unparse(n))
    exported = eval(compile(ast.Expression(comp), "export", "eval"), env)
    assert list(exported) == [f"calibration a_{i}" for i in range(11)]
    for i, value in enumerate(exported.values()):
        np.testing.assert_array_equal(value, coeffs[:, i])
    assert '\"fit_constant\": calibration_polynomial.fit_constant' in summary_cell


@pytest.mark.parametrize("legacy_scaling", [False, True])
def test_result_validator_accepts_current_and_legacy_groups(monkeypatch, tmp_path, legacy_scaling):
    from types import SimpleNamespace
    import h5py
    import nbformat
    import ceridwen.fit

    names = ["Z", "afe", "diffuse_tau_kc", "log_f_calib", "logmass", "logsfr_ratios",
             "diffuse_dust_index", "zred", "sigma_smooth"]
    if legacy_scaling:
        names.append("spectrum_scaling")
    loaded = SimpleNamespace(param_names=names, log_weights=[-1.], log_evidence=0., log_evidence_err=.1)
    monkeypatch.setattr(ceridwen.fit, "load_result_h5", lambda _: loaded)
    with h5py.File(tmp_path / "ceridwen_derived_outputs.h5", "w") as f:
        for key in ("summary", "sfh", "photometry", "spectrum", "diagnostics"):
            f.create_group(key)
        f["diagnostics"].attrs["passed"] = True
    monkeypatch.setattr(nbformat, "read", lambda *a, **k: SimpleNamespace(cells=[
        {"outputs": [{"data": {"image/png": "test"}} for _ in range(5)]}]))
    runner._validate_result(tmp_path, "test")
    loaded.param_names = names + ["unexpected"]
    with pytest.raises(RuntimeError, match="physical parameter groups"):
        runner._validate_result(tmp_path, "test")


def test_saved_notebook_configuration_keeps_legacy_scaling(monkeypatch):
    import ast
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "scripts"))
    from scripts import regenerate_fit_notebooks as regenerate
    folder = PROJECT_ROOT / "results/m1-210210-reference/tau-1/poly10/210210-M1_210210"
    fit = regenerate.stored_fit(folder)
    assert fit["scaling_prior"] is not None
    assert fit["calibration_fit_constant"] is False
    old = regenerate.compact_notebook(folder, fit)
    assert '"spectrum_scaling": ClippedNormal' in old.cells[2].source
    assert '"spectrum_scaling": jnp.array([1.0])' in old.cells[8].source
    assert '"calibration_fit_constant": False' in old.cells[2].source
    new = regenerate.compact_notebook(folder, {**fit, "scaling_prior": None,
                                               "calibration_fit_constant": True})
    assert '"spectrum_scaling": ClippedNormal' not in new.cells[2].source
    assert '"spectrum_scaling": jnp.array' not in new.cells[8].source
    assert '"calibration_fit_constant": True' in new.cells[2].source
    for notebook in (old, new):
        for cell in notebook.cells:
            if cell.cell_type == "code":
                ast.parse(cell.source)
        assert 'joint_result = run_sampler(' not in notebook.cells[10].source


@pytest.mark.parametrize("widths,constant,expected", [
    (.1, False, [.1] * 10),
    (.1, True, [.1] * 11),
    ([.3] + [.1] * 10, True, [.3] + [.1] * 10),
])
def test_replay_preserves_scalar_and_vector_calibration_priors(tmp_path, monkeypatch, widths, constant, expected):
    import ast
    import h5py
    import numpy as np
    from ceridwen.likelihood import PolynomialCalibration
    from ceridwen.observation import Spectrum
    from scripts import regenerate_fit_notebooks as regenerate

    folder = tmp_path / "1-test"
    folder.mkdir()
    with h5py.File(folder / "ceridwen_result.h5", "w") as f:
        model = f.create_group("model")
        model.create_dataset("param_names", data=[b"Z", b"zred", b"sigma_smooth"])
        model.attrs.update(parameter_block="diffuse_tau_kc: Uniform(0, 1)", random_seed=1,
                           manifest_index=0, calibration_order=10, calibration_prior_sigma=widths,
                           calibration_fit_constant=constant)
    stored = regenerate.stored_fit(folder)
    monkeypatch.setattr(regenerate, "PROJECT_ROOT", tmp_path)
    notebook = regenerate.compact_notebook(folder, stored)
    env = {"np": np, "PolynomialCalibration": PolynomialCalibration,
           "spectrum_obs": Spectrum(wavelength=np.linspace(6000, 9000, 32),
                                    flux=np.ones(32), uncertainty=np.ones(32))}
    for cell in notebook.cells:
        if cell.cell_type != "code":
            continue
        for node in ast.parse(cell.source).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and
                    t.id in {"SETTINGS", "calibration_polynomial"} for t in node.targets):
                exec(compile(ast.Module(body=[node], type_ignores=[]), "replay", "exec"), env)
    np.testing.assert_array_equal(env["calibration_polynomial"].prior_sigma, expected)


def _resolved_order(rest, mask, zred, setting="auto"):
    """The order after the notebook lines that follow the final spectrum mask."""
    cell = "".join(json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))["cells"][6]["source"])
    env = {"SETTINGS": {"calibration_order": setting}, "spectrum_wave": rest * (1 + zred),
           "spectrum_mask": mask, "z_catalog": zred}
    exec(cell[cell.index("fitted_rest = "):], env)
    return env["SETTINGS"]["calibration_order"]


@pytest.mark.parametrize("low,high,zred,order", [
    (4074.5, 4666.1, 0.7, 6),  # LEGA-C
    (3520.0, 5345.0, 0.05, 18),  # DESI
    (3604.0, 7079.3, 0.08, 35),  # SDSS
])
def test_automatic_calibration_order_is_one_per_100_angstrom_of_fitted_rest_range(low, high, zred, order, capsys):
    rest = np.arange(3000.0, 9000.0, 1.0)
    mask = (rest >= low) & (rest <= high)
    resolved = _resolved_order(rest, mask, zred)
    assert type(resolved) is int and resolved == order
    assert f"order {order}, fitted rest range" in capsys.readouterr().out
    # Masked pixels inside the range do not change it; masked pixels at an edge do.
    assert _resolved_order(rest, mask & ~((rest > low + 200) & (rest < low + 300)), zred) == order
    assert _resolved_order(rest, mask & (rest > low + 200), zred) == order - 2
    # An explicit order stays as it is.
    assert _resolved_order(rest, mask, zred, setting=10) == 10


@pytest.mark.parametrize("order", [6, 10, 18, 35])
def test_marginalised_calibration_equals_direct_least_squares_at_each_order(order):
    """ln L and its gradient against a QR solution with T_n = cos(n arccos x), no normal matrix."""
    import jax
    import jax.numpy as jnp
    from ceridwen.likelihood import DiagonalGaussianLikelihood, PolynomialCalibration

    jax.config.update("jax_enable_x64", True)
    rng = np.random.default_rng(20261226)
    wave = np.linspace(3000.0, 9000.0, 2500)  # the fitted range is the middle of a longer spectrum
    mask = (wave > 3604) & (wave < 7079) & ~((wave > 5880) & (wave < 5910))
    x = (2 * wave[mask] - wave[mask].min() - wave[mask].max()) / np.ptp(wave[mask])
    shape = 1 + 0.4 * np.sin(wave / 300)
    sigma = 0.03 * shape
    y = shape * (1.1 + 0.05 * np.cos(wave / 400)) + sigma * rng.normal(size=wave.size)
    widths = np.array([0.3] + [0.1] * order)
    basis = np.cos(np.arange(order + 1) * np.arccos(np.clip(x, -1, 1))[:, None])
    likelihood = DiagonalGaussianLikelihood(calibration=PolynomialCalibration.from_wavelength(
        wave, order, mask=mask, fit_constant=True, prior_sigma=widths))

    def model(theta):
        return theta[0] * shape * (1 + theta[1] * jnp.sin(wave / 40))

    def fitted(theta):
        return likelihood(jnp.asarray(y), model(theta), jnp.asarray(sigma), jnp.asarray(mask))[0]

    def direct(theta):
        mu = model(theta)[mask]
        design = jnp.concatenate([basis * (mu / sigma[mask])[:, None], jnp.diag(1 / widths)])
        target = jnp.concatenate([(y[mask] - mu) / sigma[mask], jnp.zeros(order + 1)])
        q, r = jnp.linalg.qr(design)
        residual = target - q @ (q.T @ target)
        return (-0.5 * residual @ residual - jnp.sum(jnp.log(sigma[mask])) - 0.5 * mask.sum() * jnp.log(2 * jnp.pi)
                - jnp.sum(jnp.log(jnp.abs(jnp.diagonal(r)))) - jnp.sum(jnp.log(widths)))

    theta = jnp.array([0.95, 0.02])
    value, gradient = jax.value_and_grad(fitted)(theta)
    expected, expected_gradient = jax.value_and_grad(direct)(theta)
    np.testing.assert_allclose(value, expected, rtol=0, atol=1e-8)
    np.testing.assert_allclose(gradient, expected_gradient, rtol=1e-9)


def test_notebook_defaults_to_cosmos2025_photometry():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    cells = ["".join(cell.get("source", [])) for cell in notebook["cells"]]
    source = "\n".join(cells)
    assert '"photometry": "cosmos2025"' in source
    assert 'SETTINGS["photometry"] = resolve_photometry(SETTINGS["photometry"], TARGET_ID, release=match_release)' in source
    assert "falls back to `cosmos2020_classic`" in source


@pytest.mark.parametrize("stored", ["cosmos_total", "cosmos2020_classic", "cosmos2025"])
def test_regeneration_keeps_the_stored_photometry_source(tmp_path, monkeypatch, stored):
    """Old fits regenerate with the catalogue they were fit with, not today's default."""
    import h5py

    from scripts import regenerate_fit_notebooks as regenerate

    folder = tmp_path / "1-test"
    folder.mkdir()
    with h5py.File(folder / "ceridwen_result.h5", "w") as result_file:
        model = result_file.create_group("model")
        model.create_dataset("param_names", data=[b"Z", b"zred", b"sigma_smooth"])
        model.attrs.update(
            parameter_block="diffuse_tau_kc: Uniform(0, 1)",
            random_seed=1,
            manifest_index=0,
            calibration_order=10,
            calibration_prior_sigma=0.1,
            calibration_fit_constant=True,
            photometry_source=stored,
        )
    assert regenerate.stored_fit(folder)["photometry"] == stored
    monkeypatch.setattr(regenerate, "PROJECT_ROOT", tmp_path)
    notebook = regenerate.compact_notebook(folder, regenerate.stored_fit(folder))
    assert f'"photometry": "{stored}"' in notebook.cells[2].source


def test_regeneration_defaults_to_cosmos_total_without_a_stored_source(tmp_path, monkeypatch):
    import h5py

    from scripts import regenerate_fit_notebooks as regenerate

    folder = tmp_path / "1-test"
    folder.mkdir()
    with h5py.File(folder / "ceridwen_result.h5", "w") as result_file:
        model = result_file.create_group("model")
        model.create_dataset("param_names", data=[b"Z", b"zred", b"sigma_smooth"])
        model.attrs.update(
            parameter_block="diffuse_tau_kc: Uniform(0, 1)",
            random_seed=1,
            manifest_index=0,
            calibration_order=10,
            calibration_prior_sigma=0.1,
            calibration_fit_constant=True,
        )
    assert regenerate.stored_fit(folder)["photometry"] == "cosmos_total"
    monkeypatch.setattr(regenerate, "PROJECT_ROOT", tmp_path)
    notebook = regenerate.compact_notebook(folder, regenerate.stored_fit(folder))
    assert '"photometry": "cosmos_total"' in notebook.cells[2].source


def test_notebook_calibration_metadata_writes_effective_vector():
    import ast
    from types import SimpleNamespace
    import numpy as np

    notebook = json.loads(NOTEBOOK_PATH.read_text())
    found = []
    env = dict(np=np, calibration_polynomial=SimpleNamespace(prior_sigma=tuple([.3] + [.1] * 10)))
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.walk(ast.parse("".join(cell["source"]))):
            if isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if (isinstance(key, ast.Constant) and key.value in {"prior_sigma", "calibration_prior_sigma"}
                            and isinstance(value, ast.Call)):
                        actual = eval(compile(ast.Expression(value), "metadata", "eval"), env)
                        np.testing.assert_array_equal(actual, [.3] + [.1] * 10)
                        found.append(key.value)
    assert found.count("calibration_prior_sigma") == 2  # result and derived model metadata
    assert found.count("prior_sigma") == 1  # derived calibration metadata
