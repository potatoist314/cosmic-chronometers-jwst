"""Exercise experiment configuration and paid-instance lifecycle without rentals."""
import json
from types import SimpleNamespace

import pytest

from scripts import experiment as exp
from test_benchmark import cloud as fake_cloud

cloud = fake_cloud


@pytest.fixture
def run(tmp_path, monkeypatch):
    grid = tmp_path / 'grid.h5'
    grid.write_bytes(b'grid')
    source = {'commit': 'abc', 'submodules': {}, 'grid': str(grid), 'grid_sha256': '123',
              'grids': [{'grid': str(grid), 'grid_sha256': '123', 'remote_name': '123.h5'}],
              'experiment': [{'name': 'baseline/M1_210210', 'arm': 'baseline', 'target': 'M1_210210',
                              'seed': 12, 'settings': {}, 'priors': {},
                              'target_metadata': {'object_id': 210210, 'spect_id': 'M1_210210', 'seed': 12}}]}
    args = exp.parser().parse_args(['run', 'config.json', '--gpu', 'RTX 5090', '--output', str(tmp_path)])
    args.gpus, args.hosts, args.target, args.seed = [args.gpu], 1, 'experiment', 0
    monkeypatch.setattr(exp.engine.time, 'sleep', lambda _: None)
    monkeypatch.setattr(exp, 'validate_local_result', lambda _: None)
    monkeypatch.setattr(exp.vast, '_ssh_target', lambda _: ('root@test', '22'))
    return exp.Run(args, source)


@pytest.fixture
def config(tmp_path, monkeypatch):
    top = 'SETTINGS = {"ssp_grid": "default", "sampler": {"num_live": 500, "logZ_tol": -5.0}}\nPRIORS = {"dust": Uniform(low=0, high=1)}'
    notebook = {'cells': [{'source': [top]}]}
    monkeypatch.setattr(exp.engine, 'git', lambda *args, **kw: json.dumps(notebook))
    path = tmp_path / 'config.json'
    path.write_text('{}')
    return path


def test_arms_merge_nested_controls_and_preserve_baseline(config):
    config.write_text(json.dumps({'seed': 4, 'arms': {
        'baseline': {}, 'alternative': {'settings': {'sampler': {'num_live': 50}, 'ssp_grid': 'other'},
                                       'priors': {'dust': 'Uniform(low=0, high=2)'}}}}))
    baseline, changed = exp.configuration(config, 'abc')
    assert baseline['settings']['sampler']['num_live'] == 500
    assert changed['settings']['sampler'] == {'num_live': 50, 'logZ_tol': -5.0}
    assert changed['settings']['ssp_grid'] == 'other'
    assert changed['priors']['dust'] == 'Uniform(low=0, high=2)'
    assert baseline['seed'] == changed['seed'] == 4


@pytest.mark.parametrize('settings, reference, new, refused', [
    ({}, False, True, True),
    ({'sfh_grid_age': 15.0}, False, True, False),
    ({}, True, True, False),
    ({}, False, False, False),  # a resume of a stored run
])
def test_new_fits_with_planck_age_bins_need_the_reference_mark(config, monkeypatch, settings, reference, new, refused):
    top = 'SETTINGS = {"ssp_grid": "default", "sfh_grid_age": None}\nPRIORS = {}'
    monkeypatch.setattr(exp.engine, 'git', lambda *args, **kw: json.dumps({'cells': [{'source': [top]}]}))
    config.write_text(json.dumps({'reference': reference, 'arms': {'bins': {'settings': settings}}}))
    if refused:
        with pytest.raises(ValueError, match='arm bins: sfh_grid_age null.*Planck'):
            exp.configuration(config, 'abc', new=new)
    else:
        assert exp.configuration(config, 'abc', new=new)[0]['settings']['sfh_grid_age'] == settings.get('sfh_grid_age')


@pytest.mark.parametrize('stored', [True, False])
def test_only_a_stored_run_is_exempt_from_the_planck_check(tmp_path, monkeypatch, stored):
    if stored:
        (tmp_path / 'manifest.json').write_text(json.dumps({'source': {'commit': 'abc'}}))
    asked = []
    monkeypatch.setattr(exp, 'preflight', lambda *a, new, **kw: asked.append(new) or {'commit': 'abc'})
    exp.main(['run', 'config.json', '--gpu', 'RTX 5090', '--backend', 'vast', '--output', str(tmp_path), '--dry-run'])
    assert asked == [not stored]


def fits(source, finished=True, **settings):
    cells = [{'name': 'arm/1', 'priors': {'dust': 'Uniform(0, 1)'},
              'settings': {'data_source': source, 'ssp_grid': '/remote/abc.h5', **settings}}]
    return {'source': {'commit': 'abc', 'experiment': cells, 'grids': [{'remote_name': 'abc.h5', 'grid': '/x/neb.h5'}]},
            'completed_cells': ['arm/1'] if finished else []}


def test_changed_settings_name_the_last_finished_run_of_the_survey(tmp_path):
    runs = [('old', 1, fits('legac_dr2', calibration_order=35)),
            ('last', 2, fits('legac_dr3', calibration_order=10, sampler={'num_live': 500, 'steps': 65})),
            ('failed', 3, fits('legac_dr3', finished=False, calibration_order='auto')),
            ('mock', 4, fits('legac_dr3', mock_data='a.npz', calibration_order=1)),
            ('other', 5, fits('desi_dr1', calibration_order=2))]
    for name, created, manifest in runs:
        (tmp_path / name / 'run').mkdir(parents=True)
        (tmp_path / name / 'run/manifest.json').write_text(json.dumps({**manifest, 'created': created}))
    new = fits('legac_dr3', calibration_order='auto', mask=True, sampler={'num_live': 500, 'steps': 33})['source']
    new['experiment'][0]['priors']['dust'] = 'Uniform(0, 2)'
    assert exp.changed_settings(new, tmp_path) == [
        'legac: last run last/run (1970-01-01); settings that differ: 4',
        '  calibration_order: 10 -> "auto"', '  mask: not a setting -> true',
        '  prior dust: "Uniform(0, 1)" -> "Uniform(0, 2)"', '  sampler.steps: 65 -> 33']
    assert exp.changed_settings(runs[1][2]['source'], tmp_path) == [
        'legac: last run last/run (1970-01-01); settings that differ: none']
    assert exp.changed_settings(fits('gama_dr4')['source'], tmp_path) == [
        f'gama: no earlier run with a finished fit in {tmp_path}']


def test_launch_lists_changed_settings_and_a_resume_does_not(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(exp, 'preflight', lambda *a, **kw: {'commit': 'abc'})
    monkeypatch.setattr(exp, 'changed_settings', lambda source: ['order: 10 -> 6'])
    monkeypatch.setattr(exp, 'Run', lambda args, source: SimpleNamespace(execute=lambda: 1))
    launch = ['run', 'config.json', '--gpu', 'RTX 5090', '--backend', 'vast', '--output', str(tmp_path)]
    exp.main(launch)
    assert 'order: 10 -> 6' in capsys.readouterr().out
    (tmp_path / 'manifest.json').write_text(json.dumps({'source': {'commit': 'abc'}}))
    exp.main(launch)
    assert 'order: 10 -> 6' not in capsys.readouterr().out


def test_mock_data_target_placeholder_gives_each_target_its_file(config, monkeypatch):
    top = 'SETTINGS = {"ssp_grid": "default", "mock_data": None}\nPRIORS = {}'
    monkeypatch.setattr(exp.engine, 'git', lambda *args, **kw: json.dumps({'cells': [{'source': [top]}]}))
    config.write_text(json.dumps({'targets': ['M1_1', 'M2_2'], 'arms': {
        'real': {}, 'mock': {'settings': {'mock_data': 'mocks/{target}.npz'}}}}))
    cells = {cell['name']: cell['settings']['mock_data'] for cell in exp.configuration(config, 'abc')}
    assert cells == {'real/M1_1': None, 'real/M2_2': None,
                     'mock/M1_1': 'mocks/M1_1.npz', 'mock/M2_2': 'mocks/M2_2.npz'}


@pytest.mark.parametrize('bad', [
    {'settings': {'typo': 1}}, {'priors': {'typo': 'Uniform(0, 1)'}},
    {'arms': {}}, {'arms': {'../escape': {}}}, {'targets': []},
    {'targets': ['a', 'a']}, {'seed': -1}, {'seed': True},
    {'priors': {'dust': 'Uniform('}}, {'typo': 1},
])
def test_invalid_configuration_fails_locally(config, bad):
    config.write_text(json.dumps(bad))
    with pytest.raises((ValueError, SyntaxError)):
        exp.configuration(config, 'abc')


def test_production_notebook_frees_c_and_n_and_refuses_them_fixed(config, monkeypatch):
    notebook = (exp.ROOT / exp.engine.NOTEBOOK).read_text()
    monkeypatch.setattr(exp.engine, 'git', lambda *args, **kw: notebook)
    config.write_text(json.dumps({'targets': ['M1_210210', 'M3_119700'],
                                  'arms': {'a': {}, 'b': {'settings': {'sfh_grid_age': 15.0}}}}))
    assert {cell['settings']['abundance_response'] for cell in exp.configuration(config, 'abc')} == {
        'data/raw/alf/cda32111c721efe586945d7dfcb9f605a9f6a105'}
    config.write_text(json.dumps({'arms': {'a': {}, 'fixed': {'settings': {'abundance_response': None}}}}))
    with pytest.raises(ValueError, match='arm fixed'):
        exp.configuration(config, 'abc')


def test_target_inputs_take_the_default_alf_files(monkeypatch):
    monkeypatch.setattr(exp.vast.subprocess, 'check_output',
                        lambda *a, **kw: json.dumps({'M1_210210': 'legac_M1_210210_v2.0.fits'}))
    files = exp.vast.target_inputs(['M1_210210'])
    alf = [name for name in files if name.startswith('data/raw/alf/cda32111c721efe586945d7dfcb9f605a9f6a105/')]
    assert len(alf) == 25 and all(name.endswith('.abund.krpa.s100') for name in alf)


def test_fit_downloads_then_destroys_and_resume_does_not_rent(run, cloud, monkeypatch):
    _, state = cloud
    pulls = []
    def pull(command, **kwargs):
        assert state['live']
        pulls.append(command)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(exp.subprocess, 'run', pull)
    assert run.execute() == 0
    assert state['destroyed'] == [100]
    assert len(pulls) == 1
    assert run.data['completed_cells'] == ['baseline/M1_210210']
    assert run.execute() == 0
    assert state['created'] == [1]


def test_fit_failure_pulls_partial_outputs_and_destroys(run, cloud, monkeypatch):
    _, state = cloud
    monkeypatch.setattr(run, 'stage', lambda *args: (_ for _ in ()).throw(RuntimeError('fit failed')))
    monkeypatch.setattr(run, 'prepare', lambda _: '')
    pulls = []
    monkeypatch.setattr(exp.subprocess, 'run', lambda *args, **kw: pulls.append(args))
    assert run.execute() == 1
    assert pulls
    assert state['destroyed'] == [100]
    assert not run.data.get('completed_cells')


def test_failed_download_never_marks_cell_complete(run, cloud, monkeypatch):
    import subprocess
    monkeypatch.setattr(exp.subprocess, 'run', lambda *a, **kw:
                        (_ for _ in ()).throw(subprocess.CalledProcessError(23, 'rsync')))
    assert run.execute() == 1
    assert not run.data.get('completed_cells')
    assert cloud[1]['destroyed'] == [100]


def test_configuration_change_rejected_on_resume(run):
    changed = {**run.data['source'], 'experiment': []}
    with pytest.raises(exp.vast.SweepError, match='source differs'):
        exp.Run(run.args, changed)


def test_resume_skips_completed_arm_on_new_instance(run, cloud, monkeypatch):
    first = run.data['source']['experiment'][0]
    run.data['source']['experiment'].append({**first, 'name': 'alternative/M1_210210', 'arm': 'alternative'})
    run.data['completed_cells'] = [first['name']]
    monkeypatch.setattr(exp.subprocess, 'run', lambda *a, **kw: None)
    assert run.execute() == 0
    commands = cloud[1]['commands']
    assert any('fit-1' in c for c in commands)
    assert not any('fit-0' in c for c in commands)


def test_dry_run_does_not_contact_vast_or_create_output(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, 'preflight', lambda *a, **kw: {'commit': 'abc'})
    monkeypatch.setattr(exp.vast, '_vastai_json', lambda *_: pytest.fail('Vast call during dry run'))
    output = tmp_path / 'absent'
    assert exp.main(['run', 'config.json', '--gpu', 'RTX 5090', '--backend', 'vast', '--output', str(output), '--dry-run']) == 0
    assert not output.exists()


def test_remote_passes_configuration_and_exact_seed_to_existing_worker(tmp_path, monkeypatch, capsys):
    from scripts import run_ceridwen_vast_multi_gpu as worker
    cell = {'name': 'arm/target', 'arm': 'arm', 'seed': 7,
            'target_metadata': {'object_id': 1, 'spect_id': 'target', 'seed': 7},
            'settings': {'ssp_grid': '/grid/123.h5'}, 'priors': {'dust': 'Uniform(0, 2)'}}
    config = tmp_path / 'config.json'
    config.write_text(json.dumps([cell]))
    calls = []
    def execute(target, directory):
        import os
        calls.append((target, directory))
        assert json.loads(os.environ['CERIDWEN_SETTINGS_OVERRIDE']) == cell['settings']
        assert json.loads(os.environ['CERIDWEN_PRIORS_OVERRIDE']) == cell['priors']
        assert os.environ['CERIDWEN_SAMPLER_ONLY'] == '0'
        assert os.environ['CERIDWEN_PLOTS'] == '0'
        return 0
    for name in ('CERIDWEN_SETTINGS_OVERRIDE', 'CERIDWEN_PRIORS_OVERRIDE', 'CERIDWEN_SAMPLER_ONLY',
                 'CERIDWEN_PLOTS', 'JAX_PLATFORMS'):
        monkeypatch.setenv(name, '')
    monkeypatch.setattr(worker, '_execute_target', execute)
    monkeypatch.setattr(exp, 'validate_result', lambda _: None)
    assert exp.remote(config, tmp_path) == 0
    assert calls == [(cell['target_metadata'], tmp_path / 'arm/1-target')]
    from scripts import modal_gpu  # a one-cell batch kernel of modal_gpu.batch ends its fit on this line
    assert [match[2] for line in capsys.readouterr().out.splitlines() if (match := modal_gpu.FIT_ENDED.match(line))] == ['arm/target']


def test_remote_fits_several_cells_in_one_kernel_and_validates_each_as_it_ends(tmp_path, monkeypatch, capsys):
    from scripts import run_ceridwen_vast_multi_gpu as worker
    cells = [{'name': f'arm/t{i}', 'arm': 'arm', 'seed': 7, 'target': f't{i}',
              'target_metadata': {'object_id': i, 'spect_id': f't{i}', 'seed': 7},
              'settings': {'ssp_grid': '/grid/123.h5', 'n': i}, 'priors': {'dust': f'Uniform(0, {i})'}}
             for i in (1, 2)]
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(cells))
    batches, validated, ends = [], [], [0, 1]

    def execute(fits, ended):
        batches.append(fits)
        for position in ends:
            ended(position)
        return 0 if ends == [0, 1] else 1
    monkeypatch.setattr(worker, '_execute_targets', execute)
    monkeypatch.setattr(worker, '_execute_target', lambda *a: pytest.fail('one kernel per cell'))
    monkeypatch.setattr(exp, 'validate_result', validated.append)
    for name in ('CERIDWEN_SAMPLER_ONLY', 'CERIDWEN_PLOTS', 'JAX_PLATFORMS'):
        monkeypatch.setenv(name, '')
    assert exp.remote(config, tmp_path) == 0
    assert [(f['target'], f['result_dir'], json.loads(f['settings_override']), json.loads(f['priors_override']))
            for f in batches[0]] == [(c['target_metadata'], tmp_path / f"arm/{i}-t{i}", c['settings'], c['priors'])
                                     for i, c in zip((1, 2), cells)]
    assert validated == [tmp_path / 'arm/1-t1', tmp_path / 'arm/2-t2']
    assert [line[9:] for line in capsys.readouterr().out.splitlines() if line[9:].startswith('fit ')] == [
        'fit done: arm/t1', 'fit done: arm/t2']

    def second_fails(directory):
        if directory.name == '2-t2':
            raise ValueError('incomplete derived outputs')
    monkeypatch.setattr(exp, 'validate_result', second_fails)
    with pytest.raises(RuntimeError, match='fit failed: arm/t2'):
        exp.remote(config, tmp_path)
    assert 'fit failed: arm/t2: ValueError: incomplete derived outputs' in capsys.readouterr().out
    ends[:] = [0]  # the kernel died in the second fit
    with pytest.raises(RuntimeError, match='fit failed: arm/t2'):
        exp.remote(config, tmp_path)


def test_batch_worker_gets_each_fits_target_environment_and_reports_each_end(tmp_path, monkeypatch, capsys):
    from scripts import run_ceridwen_vast_multi_gpu as worker
    fits = [{'target': {'spect_id': f't{i}', 'object_id': i, 'seed': 10 + i, 'manifest_index': i},
             'result_dir': tmp_path / f'{i}-t{i}', 'settings_override': '{}', 'priors_override': None}
            for i in (1, 2)]
    seen, ends = {}, []
    def popen(command, env, **kw):
        seen['batch'] = json.loads(open(command[-1]).read())
        seen['env'] = env
        lines = ['cell output\n', f'{worker.FIT_ENDED}0\n', f'{worker.FIT_ENDED}1\n']
        return SimpleNamespace(stdout=iter(lines), wait=lambda: 0)
    monkeypatch.setattr(worker.subprocess, 'Popen', popen)
    assert worker._execute_targets(fits, ended=ends.append) == 0
    assert ends == [0, 1] and capsys.readouterr().out == 'cell output\n'
    assert [b['environment'] for b in seen['batch']] == [
        {'CERIDWEN_RANDOM_SEED': str(10 + i), 'CERIDWEN_RESULT_DIR': str(tmp_path / f'{i}-t{i}'),
         'CERIDWEN_TARGET_ID': f't{i}', 'CERIDWEN_OBJECT_ID': str(i), 'CERIDWEN_MANIFEST_INDEX': str(i)}
        for i in (1, 2)]
    assert [b['notebook'] for b in seen['batch']] == [str(tmp_path / f'{i}-t{i}/t{i}_executed.ipynb') for i in (1, 2)]
    assert seen['env']['JAX_PLATFORMS'] == 'cuda' and seen['env']['CERIDWEN_TARGET_ID'] == 't1'
    assert seen['env']['JAX_USE_SIMPLIFIED_JAXPR_CONSTANTS'] == 'True'
    assert seen['env']['XLA_FLAGS'] == '--xla_gpu_enable_triton_gemm=false'
    monkeypatch.setenv('XLA_FLAGS', '--xla_gpu_enable_command_buffer=')
    assert worker._execute_targets(fits) == 0
    assert seen['env']['XLA_FLAGS'] == '--xla_gpu_enable_command_buffer= --xla_gpu_enable_triton_gemm=false'


def test_preflight_freezes_every_grid_and_target_before_rental(tmp_path, monkeypatch):
    config = tmp_path / 'experiment.json'
    config.write_text('{}')
    table = tmp_path / 'external/fsps/data/emlines_info.dat'
    table.parent.mkdir(parents=True)
    table.write_text('table')
    monkeypatch.setattr(exp, 'ROOT', tmp_path)
    cells = [dict(name=f'{name}/target', target='target', seed=42, settings={'ssp_grid': grid, 'window': (1, 2), 'photometry': 'cosmos_total'})
             for name, grid in [('base', 'registered'), ('other', 'local.h5')]]
    monkeypatch.setattr(exp, 'configuration', lambda *a, **kw: cells)
    def git(*args, **kwargs):
        if args[0] == 'rev-parse':
            return 'pinned'
        if args[0] == 'ls-tree':
            return '160000 commit module'
        return 'REGISTRY = {}' if 'grid_fetch' in args[1] else 'input-files.json' if 'bootstrap_vast_ai' in args[1] else ''
    monkeypatch.setattr(exp.engine, 'git', git)
    checked = []
    def inspect(revision, **kwargs):
        checked.append(kwargs['grid_name'])
        return {'commit': revision, 'submodules': {'ceridwen': 'module'},
                'grid': kwargs['grid_name'], 'grid_sha256': str(len(checked))}
    monkeypatch.setattr(exp.engine, 'preflight', inspect)
    monkeypatch.setattr(exp.subprocess, 'run', lambda *a, **kw: SimpleNamespace(stdout=json.dumps(
        {'targets': [{'spect_id': 'target', 'object_id': 123, 'manifest_index': 2, 'seed': 2, 'filename': 'spectrum.fits'}]})))
    for name in exp.selected_inputs([{**c, 'target_metadata': {'filename': 'spectrum.fits'}} for c in cells]):
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
    source = exp.preflight(config, 'HEAD')
    assert checked == ['registered', str(tmp_path / 'local.h5')]
    assert source == json.loads(json.dumps(source))
    assert source['commit'] == 'pinned'
    assert len(source['grids']) == 2
    assert [c['settings']['ssp_grid'] for c in source['experiment']] == [
        f'{exp.engine.REMOTE}/grid/1.h5', f'{exp.engine.REMOTE}/grid/2.h5']
    assert all(c['target_metadata']['seed'] == 42 for c in source['experiment'])


def test_resume_keeps_lower_original_budget(run):
    run.data['spend_cap'] = .5
    run.save()
    resumed = exp.Run(run.args, run.data['source'])
    assert resumed.args.spend_cap == .5


def test_budget_failure_destroys_without_marking_cells_complete(run, cloud, monkeypatch):
    monkeypatch.setattr(run, 'upload', lambda _: setattr(run.args, 'spend_cap', .001))
    with pytest.raises(exp.vast.SweepError, match='budget'):
        run.execute()
    assert cloud[1]['destroyed'] == [100]
    assert not run.data.get('completed_cells')


def test_fatal_stage_error_survives_failed_partial_download(run, cloud, monkeypatch):
    import subprocess
    offer, state = cloud
    monkeypatch.setattr(exp.vast, 'search_offers', lambda *a, **kw:
                        [offer, {**offer, 'id': 2, 'host_id': 43}])
    monkeypatch.setattr(run, 'prepare', lambda _: '')
    monkeypatch.setattr(run, 'stage', lambda *a:
                        (_ for _ in ()).throw(exp.engine.StageFailed('fit exited 1')))
    monkeypatch.setattr(exp.subprocess, 'run', lambda *a, **kw:
                        (_ for _ in ()).throw(subprocess.CalledProcessError(23, 'rsync')))
    assert run.execute() == 1
    assert state['created'] == [1]
    assert state['destroyed'] == [100]
    assert run.data['attempts'][0]['retryable'] is False
    assert run.data['attempts'][0]['error'].startswith('StageFailed:')


def test_selected_inputs_include_uv_fallback_but_no_unrelated_targets():
    cells = [{'target': 'M1_210210', 'target_metadata': {'filename': 'legac_M1_210210_v2.0.fits'},
              'settings': {'photometry': 'cosmos2025_uv'}}]
    files = exp.selected_inputs(cells * 2)
    assert len(files) == len(set(files))
    assert 'data/raw/cosmos2020/cosmos2020_classic_legac_dr2_1arcsec.fits' in files
    assert 'data/raw/cosmos2025/cosmos2025_phot_legac_dr2_1arcsec.fits' in files
    assert [p for p in files if '/sp/' in p] == ['data/raw/legac_dr2/sp/legac_M1_210210_v2.0.fits']
    assert [p for p in files if '/hst_f814w/' in p] == ['data/raw/hst_f814w/M1_210210.fits']


def test_selected_inputs_take_dr3_catalogue_and_spectrum_for_dr3_cells():
    cells = [{'target': 'M1_210210', 'target_metadata': {'filename': 'legac_M1_210210_v3.0.fits'},
              'settings': {'photometry': 'cosmos2025', 'data_source': 'legac_dr3'}}]
    files = exp.selected_inputs(cells)
    assert 'data/raw/legac_dr3/legac_DR3.fits' in files
    assert [p for p in files if '/sp/' in p] == ['data/raw/legac_dr3/sp/legac_M1_210210_v3.0.fits']
    assert [p for p in files if '/hst_f814w/' in p] == ['data/raw/hst_f814w/M1_210210.fits']
    assert {'data/raw/cosmos2015/cosmos2015_legac_dr3_apertures_1arcsec.fits',
            'data/raw/cosmos2020/cosmos2020_classic_legac_dr3_1arcsec.fits',
            'data/raw/cosmos2020/cosmos2020_farmer_legac_dr3_1arcsec.fits',
            'data/raw/cosmos2025/cosmos2025_phot_legac_dr3_1arcsec.fits'} <= set(files)
    assert not any('cosmos2025_phot_legac_dr2' in p for p in files)


@pytest.mark.parametrize('source', sorted(exp.vast.PROCESSED_SOURCES))
def test_selected_inputs_take_only_the_processed_file_for_processed_sources(source):
    cells = [{'target': 'T1', 'target_metadata': {'filename': 'T1.fits'},
              'settings': {'photometry': 'cosmos2025', 'data_source': source}}]
    files = exp.selected_inputs(cells)
    assert f'data/processed/{source}/T1.fits' in files
    assert not any('/sp/' in p or '/hst_f814w/' in p or 'cosmos2025' in p for p in files)


def test_selected_inputs_add_the_omegacam_curves_for_gama():
    cells = [{'target': 'T1', 'target_metadata': {'filename': 'T1.fits'},
              'settings': {'photometry': 'cosmos2025', 'data_source': 'gama_dr4'}}]
    files = exp.selected_inputs(cells)
    assert {f'data/raw/gama_dr4/filters/omegacam_{band}.par' for band in 'ugri'} <= set(files)
    assert all((exp.ROOT / name).is_file() for name in files if '/filters/' in name)


def test_processed_target_reads_object_id_of_each_source():
    for source, key in exp.vast.PROCESSED_SOURCES.items():
        path = sorted((exp.ROOT / 'data/processed' / source).glob('*.fits'))[0]
        metadata = exp.processed_target({'target': path.stem, 'settings': {'data_source': source}})
        assert metadata == {'spect_id': path.stem, 'object_id': metadata['object_id'],
                            'manifest_index': 0, 'filename': path.name}
        assert metadata['object_id'] > 0


def test_upload_selected_inputs_preserves_paths_and_checks_grid(run, monkeypatch):
    run.data['source']['input_files'] = ['data/raw/hst_f814w/M1_210210.fits']
    monkeypatch.setattr(run, 'archive', lambda *a: None)
    monkeypatch.setattr(run, 'timeout', lambda *a: 60)
    commands, copies, grids = [], [], []
    monkeypatch.setattr(exp.vast, '_ssh', lambda _, cmd, **kw: commands.append(cmd))
    monkeypatch.setattr(exp.vast, '_rsync', lambda *a, **kw: grids.append(a))
    monkeypatch.setattr(exp.subprocess, 'run', lambda cmd, **kw: copies.append(cmd))
    run.upload({'instance_id': 1})
    assert len(copies) == 1 and copies[0][:2] == ['rsync', '-aR']
    assert 'data/raw/hst_f814w/M1_210210.fits' in copies[0]
    assert len(grids) == 1
    assert any('sha256sum -c' in cmd for cmd in commands)
    assert any('input-files.json' in cmd for cmd in commands)


@pytest.mark.parametrize('source, target, rest_range, order', [
    ('legac_dr3', 'M8_119022', [4074.5, 4666.1], 6),
    ('desi_dr1', '2842665473277952', [3520.0, 5345.0], 18),
    ('sdss_dr17', '0541-51959-0540', [3604.0, 7079.3], 35),
    ('jwst_ito2026', 'Archive-711', [3604.0, 7079.3], 29),  # its spectrum ends at 6501 A
])
def test_dry_run_gives_the_order_of_the_fitted_pixels(monkeypatch, source, target, rest_range, order):
    spectrum = exp.ROOT / ('data/raw/legac_dr3' if source == 'legac_dr3' else f'data/processed/{source}/{target}.fits')
    if not spectrum.exists():
        pytest.skip(f'needs {spectrum}')
    monkeypatch.setattr(exp.engine, 'git', lambda *a, **kw: (exp.ROOT / exp.engine.NOTEBOOK).read_text())
    settings = {'data_source': source, 'rest_range': rest_range, 'calibration_order': 'auto'}
    cells = [{'name': f'auto/{target}', 'target': target, 'settings': settings},
             {'name': f'fixed/{target}', 'target': target, 'settings': {**settings, 'calibration_order': 10}}]
    assert exp.calibration_orders({'commit': 'abc', 'experiment': cells}) == {
        f'auto/{target}': order, f'fixed/{target}': 10}


def test_new_dry_run_records_prebuilt_digest(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(exp, 'preflight', lambda *a, **kw: {'commit': 'abc', 'input_files': []})
    monkeypatch.setattr(exp.vast, '_vastai_json', lambda *_: pytest.fail('rental during dry run'))
    exp.main(['run', 'config.json', '--gpu', 'RTX 5090', '--backend', 'vast', '--output', str(tmp_path), '--dry-run'])
    plan = json.loads(capsys.readouterr().out)
    assert plan['source']['image'] == exp.DEFAULT_IMAGE
    assert '@sha256:' in plan['source']['image']


def test_rental_uses_manifest_image(run, cloud, monkeypatch):
    run.data['source']['image'] = 'example/image@sha256:abc'
    create = exp.vast._create_instance
    def checked(offer, args):
        assert args.image == run.data['source']['image']
        return create(offer, args)
    monkeypatch.setattr(exp.vast, '_create_instance', checked)
    monkeypatch.setattr(exp.subprocess, 'run', lambda *a, **kw: None)
    assert run.execute() == 0


def test_invalid_local_results_retry_download_then_stop_without_refit(run, cloud, monkeypatch):
    offer, state = cloud
    monkeypatch.setattr(exp.vast, 'search_offers', lambda *a, **kw:
                        [offer, {**offer, 'id': 2, 'host_id': 43}])
    pulls = []
    monkeypatch.setattr(exp.subprocess, 'run', lambda cmd, **kw: pulls.append(cmd))
    monkeypatch.setattr(exp, 'validate_local_result', lambda _:
                        (_ for _ in ()).throw(FileNotFoundError('missing HDF5')))
    assert run.execute() == 1
    assert len(pulls) == 3
    assert all('--checksum' in cmd for cmd in pulls[1:])
    assert state['created'] == [1]
    assert not run.data.get('completed_cells')
    assert run.data['attempts'][0]['retryable'] is False


def test_download_retry_validates_before_marking_complete(run, cloud, monkeypatch):
    import subprocess
    calls = []
    def pull(cmd, **kw):
        calls.append(cmd)
        assert not run.data.get('completed_cells')
        if len(calls) == 1:
            raise subprocess.CalledProcessError(23, 'rsync')
    checked = []
    monkeypatch.setattr(exp.subprocess, 'run', pull)
    monkeypatch.setattr(exp, 'validate_local_result', lambda path: checked.append(path))
    assert run.execute() == 0
    assert len(calls) == 2
    assert checked == [run.root / 'fits/baseline/210210-M1_210210']
    assert cloud[1]['created'] == [1]


def test_exhausted_budget_still_attempts_partial_retrieval(run, monkeypatch):
    attempt = {'instance_id': 100, 'price': .2}
    monkeypatch.setattr(exp.engine, 'estimated_spend', lambda _: 2.)
    run.data['attempts'] = [attempt]
    copies = []
    monkeypatch.setattr(exp.subprocess, 'run', lambda cmd, **kw: copies.append(kw['timeout']))
    run.retrieve(attempt, run.data['source']['experiment'][0], '/remote', complete=False)
    assert copies == [1]


def test_fits_rank_good_then_unknown_then_poor_hosts(run, cloud, monkeypatch):
    offer, _ = cloud
    offers = [{**offer, 'id': i, 'host_id': i, 'dph_total': price}
              for i, price in ((1, .40), (2, .45), (3, .45), (4, .50))]
    monkeypatch.setattr(exp.vast, 'search_offers', lambda _, **kw: offers if kw['rental_type'] == 'on-demand' else [])
    monkeypatch.setattr(exp.vast, 'host_outcomes', lambda: {1: 'poor', 3: 'good', 4: 'good'})
    monkeypatch.setattr(exp.vast, 'host_speeds', lambda gpu: {})
    assert [row[1]['id'] for row in run.candidates('RTX 5090')] == [3, 4, 2, 1]
    assert next(r for r in run.selection['offers'] if r['offer_id'] == 1)['rejected'] is None


def retrieved_run(tmp_path, name='run', *, figures=False, grid='abc.h5'):
    out = tmp_path / name
    cell = {'name': 'arm/M1_210210', 'arm': 'arm', 'target': 'M1_210210', 'seed': 7,
            'settings': {'ssp_grid': f'/workspace/cosmic-chronometers-jwst/grid/{grid}',
                         'sampler': {'num_live': 500}},
            'priors': {'dust': 'Uniform(0, 2)'},
            'target_metadata': {'object_id': 210210, 'spect_id': 'M1_210210', 'seed': 7}}
    manifest = {'source': {'experiment': [cell], 'grids': [
        {'grid': '/local/grid.h5', 'grid_sha256': 'x', 'remote_name': 'abc.h5'}]},
        'completed_cells': ['arm/M1_210210']}
    out.mkdir()
    (out / 'manifest.json').write_text(json.dumps(manifest))
    directory = out / 'fits/arm/210210-M1_210210'
    directory.mkdir(parents=True)
    outputs = [{'data': {'image/png': 'fig'}}] if figures else [{'data': {'text/plain': 'x'}}]
    (directory / 'M1_210210_executed.ipynb').write_text(json.dumps({'cells': [{'outputs': outputs}]}))
    (directory / 'ceridwen_derived_outputs.h5').write_bytes(b'gpu-derived')
    return out, directory, cell


def test_regenerate_rebuilds_figures_with_arm_overrides_and_keeps_gpu_derived(tmp_path, monkeypatch):
    import subprocess
    out, directory, cell = retrieved_run(tmp_path)
    calls = []
    def fake_run(command, **kwargs):
        calls.append(command)
        (directory / 'ceridwen_derived_outputs.h5').write_bytes(b'cpu-derived')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(exp.subprocess, 'run', fake_run)
    exp.regenerate_figures(out)
    assert len(calls) == 1
    assert calls[0][1] == 'scripts/regenerate_fit_notebooks.py'
    settings = json.loads(calls[0][calls[0].index('--settings-override') + 1])
    assert settings == {'ssp_grid': '/local/grid.h5', 'sampler': {'num_live': 500}}
    assert json.loads(calls[0][calls[0].index('--priors-override') + 1]) == cell['priors']
    assert calls[0][-1] == str(directory)
    assert (directory / 'ceridwen_derived_outputs.h5').read_bytes() == b'gpu-derived'


def test_regenerate_skips_notebook_with_figures_and_unknown_grid(tmp_path, monkeypatch):
    out, _, _ = retrieved_run(tmp_path, figures=True)
    monkeypatch.setattr(exp.subprocess, 'run', lambda *a, **kw: pytest.fail('regeneration ran'))
    exp.regenerate_figures(out)
    out, _, _ = retrieved_run(tmp_path, 'run2', grid='missing.h5')
    exp.regenerate_figures(out)


def test_regenerate_failure_keeps_gpu_artifacts_without_raising(tmp_path, monkeypatch, capsys):
    import subprocess
    out, directory, _ = retrieved_run(tmp_path)
    notebook = directory / 'M1_210210_executed.ipynb'
    gpu_notebook = notebook.read_bytes()
    def fail(command, **kwargs):
        notebook.write_text('notebook with the rebuild error')
        raise subprocess.CalledProcessError(1, command)
    monkeypatch.setattr(exp.subprocess, 'run', fail)
    exp.regenerate_figures(out)
    assert 'local figure rebuild failed' in capsys.readouterr().out
    assert (directory / 'ceridwen_derived_outputs.h5').read_bytes() == b'gpu-derived'
    assert notebook.read_bytes() == gpu_notebook


@pytest.fixture
def market(run, cloud, monkeypatch):
    """Three fits, one new instance id per rental, and machines that Vast can take away."""
    offer, state = cloud
    first = run.data['source']['experiment'][0]
    run.data['source']['experiment'] = [{**first, 'name': f'arm{i}/M1_210210', 'arm': f'arm{i}', 'seed': 12 + i} for i in range(3)]
    offers = {'bid': [{**offer, 'id': i, 'host_id': i, 'rental_type': 'bid', 'min_bid': .1, 'dph_base': .19, 'dph_total': .2}
                      for i in range(1, 41)],
              'on-demand': [{**offer, 'id': 90, 'host_id': 90, 'rental_type': 'on-demand', 'dph_total': .09}]}
    state.update(live={999: dict(id=999, host_id=900, label='other-task')}, bids=[], fits=[], pulled=[],
                 lose_during=set(), lose_after=set())
    paused = {'actual_status': 'running', 'intended_status': 'stopped'}  # As seen on hosts 587222 and 8365.

    def create(offer, args):
        instance = 100 + len(state['created'])
        state['created'].append(offer['id'])
        state['bids'].append(args.bid)
        state['live'][instance] = dict(id=instance, label=args.label, actual_status='running', intended_status='running')
        return instance

    def alive(instance):
        if state['live'][instance]['intended_status'] == 'stopped':
            raise exp.vast.SweepError('ssh: connect to host: Connection refused')

    def ssh(instance, command, **kwargs):
        alive(instance)
        if 'config.json' in command and command.startswith('printf'):
            state['fits'].append((instance, command.split(' > ')[0]))
        if 'tail -c' in command:
            if 'fit-' in command and instance in state['lose_during']:
                if len([f for f in state['fits'] if f[0] == instance]) == 2:
                    state['live'][instance].update(paused)
                    alive(instance)
            return SimpleNamespace(stdout='0\nfinished', returncode=0)
        return SimpleNamespace(stdout='', stderr='', returncode=0)

    def pull(command, **kwargs):
        instance = max(state['live'].keys() - {999})
        if instance in state['lose_after'] and len([f for f in state['fits'] if f[0] == instance]) == 2:
            state['live'][instance].update(paused)
        if state['live'][instance]['intended_status'] == 'stopped':
            raise exp.subprocess.CalledProcessError(255, 'rsync')
        state['pulled'].append(instance)

    monkeypatch.setattr(exp.vast, '_create_instance', create)
    monkeypatch.setattr(exp.vast, '_ssh', ssh)
    monkeypatch.setattr(exp.vast, 'search_offers', lambda _, **kw: offers[kw['rental_type']])
    monkeypatch.setattr(exp.vast, 'host_outcomes', lambda: {})
    monkeypatch.setattr(exp.vast, 'host_speeds', lambda gpu: {})
    monkeypatch.setattr(exp.subprocess, 'run', pull)
    return state


@pytest.mark.parametrize('moment', ['lose_during', 'lose_after'])
def test_lost_machine_costs_only_the_fit_in_progress(run, market, moment):
    market[moment].add(100)
    assert run.execute() == 0
    assert run.data['completed_cells'] == ['arm0/M1_210210', 'arm1/M1_210210', 'arm2/M1_210210']
    assert [instance for instance, _ in market['fits']] == [100, 100, 101, 101]
    # The second machine repeats fit 1 with the same settings and seed, and never fit 0.
    assert market['fits'][1][1] == market['fits'][2][1]
    assert market['fits'][0][1] not in [config for instance, config in market['fits'] if instance == 101]
    assert market['pulled'] == [100, 101, 101]
    assert market['destroyed'] == [100, 101]
    assert 999 in market['live']
    assert run.data['attempts'][0]['lost'] and 'retryable' not in run.data['attempts'][0]


def test_lost_machines_do_not_use_up_the_attempts(run, market):
    run.data['source']['experiment'] = [{**run.data['source']['experiment'][0], 'name': f'arm{i}/x', 'arm': f'arm{i}'} for i in range(7)]
    market['lose_during'].update(range(100, 105))  # Five losses against --max-attempts 3, one finished fit on each.
    assert run.execute() == 0
    assert len(run.data['completed_cells']) == 7
    assert market['destroyed'] == [100, 101, 102, 103, 104, 105]


def test_spend_cap_ends_a_series_of_lost_machines(run, market, monkeypatch):
    monkeypatch.setattr(run, 'prepare', lambda attempt: market['live'][attempt['instance_id']].update(intended_status='stopped') or '')
    monkeypatch.setattr(exp.engine, 'estimated_spend', lambda attempt: .2)
    with pytest.raises(exp.vast.SweepError, match='budget'):
        run.execute()
    assert len(market['created']) == len(market['destroyed']) < 6
    assert not run.data.get('completed_cells')


@pytest.mark.parametrize('refusals, code', [(8, 0), (100, 1)])
def test_refused_offers_are_skipped_up_to_a_limit(run, market, monkeypatch, refusals, code):
    create, tried = exp.vast._create_instance, []
    def refuse(offer, args):
        tried.append(offer['id'])
        if len(tried) <= refusals:
            raise exp.vast.SweepError('vastai returned no JSON: ')
        return create(offer, args)
    monkeypatch.setattr(exp.vast, '_create_instance', refuse)
    assert run.execute() == code
    assert len(tried) == min(refusals + 1, exp.engine.MAX_REFUSALS)
    assert len(set(tried)) == len(tried)


def test_interruptible_is_the_default_and_on_demand_opts_out(run, market, monkeypatch):
    assert run.candidates('RTX 5090')[0][1]['rental_type'] == 'bid'  # The on-demand offer is cheaper here.
    assert run.candidates('RTX 5090')[-1][1]['id'] == 90  # On-demand remains when no interruptible offer is left.
    monkeypatch.setattr(exp.vast, 'host_outcomes', lambda: dict.fromkeys(range(1, 41), 'poor'))
    assert run.candidates('RTX 5090')[0][1]['id'] == 90
    run.save()
    run.args.on_demand = True
    on_demand = exp.Run(run.args, run.data['source'])
    assert [row[1]['id'] for row in on_demand.candidates('RTX 5090')] == [90]


@pytest.mark.parametrize('code', [0, 1])
def test_main_rebuilds_figures_only_after_success(tmp_path, monkeypatch, code):
    out = tmp_path / 'run'
    out.mkdir()
    monkeypatch.setattr(exp, 'preflight', lambda *a, **kw: {'commit': 'abc'})
    monkeypatch.setattr(exp, 'Run', lambda args, source: SimpleNamespace(execute=lambda: code))
    calls, registers = [], []
    monkeypatch.setattr(exp, 'regenerate_figures', lambda output: calls.append(output))
    monkeypatch.setattr(exp, 'rebuild_run_register', lambda: registers.append(True))
    monkeypatch.setenv('JOB_CARD', 't_test')
    assert exp.main(['run', 'config.json', '--gpu', 'RTX 5090', '--backend', 'vast', '--output', str(out)]) == code
    assert calls == ([out] if code == 0 else [])
    assert registers == ([True] if code == 0 else [])
    assert json.loads((out / 'started-by.json').read_text()) == {'card': 't_test'}
