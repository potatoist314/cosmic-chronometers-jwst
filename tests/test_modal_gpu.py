"""Exercise the Modal backend of experiment.py without Modal calls or a GPU."""
import contextlib
import io
import json
import tarfile
import threading
from types import SimpleNamespace

import pytest

from scripts import experiment as exp
from scripts import modal_gpu


@pytest.mark.parametrize('value, name', [
    ('L40S', 'L40S'), ('l40s', 'L40S'), ('a100', 'A100-40GB'), ('A100 80GB', 'A100-80GB'),
    ('RTX PRO 6000', 'RTX-PRO-6000'), ('a10g', 'A10'), ('h100', 'H100'), ('T4', 'T4'),
])
def test_gpu_values_map_to_modal_names(value, name):
    assert modal_gpu.gpu_type(value) == name


@pytest.mark.parametrize('value', ['RTX 5090', 'RTX 5060 Ti', 'B300', 'H100:2'])
def test_vast_and_unsupported_gpu_values_fail_locally(value):
    with pytest.raises(ValueError, match='not a Modal GPU'):
        modal_gpu.gpu_type(value)


def test_cost_is_gpu_cpu_and_memory_seconds_at_published_rates():
    # https://modal.com/pricing: L40S $0.000542/s, $0.0000131/core/s, $0.00000222/GiB/s.
    assert modal_gpu.cost_usd('L40S', 100) == pytest.approx(100 * (0.000542 + 2 * 0.0000131 + 16 * 0.00000222))
    assert modal_gpu.cost_usd('T4', 0) == 0


CELL = {'name': 'fit/M1_210210', 'arm': 'fit', 'target': 'M1_210210', 'seed': 12, 'priors': {},
        'settings': {'ssp_grid': '/workspace/cosmic-chronometers-jwst/grid/123.h5'},
        'target_metadata': {'object_id': 210210, 'spect_id': 'M1_210210', 'seed': 12}}


def result_archive(cells, exit_codes, started=1000.0, finished=1150.0, call=None, provisional=False):
    """A container's tar.gz as modal_gpu.fit returns it for the request's cells; with `call`, the
    tar.gz of one fit as modal_gpu.keep writes it to the results Volume."""
    status = {'exit': {'bootstrap': exit_codes['bootstrap']}, 'gpu': 'NVIDIA L40S', 'started': started,
              'finished': finished, 'cells': {str(c['index']): {'exit': exit_codes['fit'], 'mode': 'alone', 'tuned': 3, 'compiled': 5}
                                              for c in cells},
              **({'call': call, 'provisional': provisional} if call else {})}
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
        files = {'status.json': json.dumps(status), 'bootstrap.log': 'ready'}
        for c in cells:
            metadata = c['cell']['target_metadata']
            files[f"fit-{c['index']}.log"] = 'fitting'
            files[f"results/{c['index']}/{c['cell']['arm']}/{metadata['object_id']}-{metadata['spect_id']}/ceridwen_result.h5"] = 'h5'
        for name, text in files.items():
            if call and name == 'bootstrap.log':
                continue
            info = tarfile.TarInfo(name)
            info.size = len(text.encode())
            archive.addfile(info, io.BytesIO(text.encode()))
    return buffer.getvalue()


FIRST, SECOND, THIRD = WORKSPACES = ('first', 'second', 'third')


class Credits:
    """The shared credit check with `left` USD per profile; every price is $1 for each container-hour."""
    WORKSPACES, MARGIN_USD = WORKSPACES, 0.5

    def __init__(self):
        self.left, self.recorded, self.taken = dict.fromkeys(WORKSPACES, 280.0), [], set()

    def run_worst_usd(self, profile, gpu, seconds, cpu, mem_gib, containers=1):
        return seconds / 3600 * containers + self.MARGIN_USD

    def choose(self, price, only, most_left=False):
        fit = [(p, self.left[p] - price(p)) for p in only if self.left[p] >= price(p)]
        return (sorted(fit, key=lambda x: -x[1]) if most_left else fit,
                {p: f'has ${self.left[p]:.2f} left' for p in only if self.left[p] < price(p)})

    def reserve(self, profile, worst, window_s, app_id):
        if profile in self.taken:
            raise SystemExit('refused: held by another run')

    def record_run(self, profile, app_id, worst, window_s, replaces=()):
        self.recorded.append((profile, app_id, worst))


@pytest.fixture
def modal_run(tmp_path, monkeypatch):
    source = {'commit': 'abc', 'submodules': {}, 'image': 'example/image@sha256:abc', 'input_files': [],
              'grids': [{'grid': str(tmp_path / 'grid.h5'), 'grid_sha256': '123', 'remote_name': '123.h5'}],
              'experiment': [CELL]}
    args = SimpleNamespace(output=tmp_path / 'run', gpu='L40S')
    args.output.mkdir()
    run = exp.ModalRun(args, source)
    # `billing` is one summary for every profile, or a summary for each profile name. `lost` containers
    # stop before they return; `kept` is the fits on the results Volume of each profile: {profile: {index: cell}},
    # of which the indices in `provisional` are shared fits that their alone fit was to replace.
    state = {'provisional': set(), 'launches': [], 'profiles': [], 'stopped': [], 'billing': {'billed_cost': '0E-8', 'adjustments': {'plan_cost': '0E-8', 'credits': '-1.01'}},
             'report': [], 'exit': {'bootstrap': 0, 'fit': 0}, 'running': ['ap-other'], 'interrupt': False,
             'lost': set(), 'kept': {}, 'removed': [], 'launched': None, 'refuses': set()}

    def client(*arguments, profile=None, **options):
        profile = profile or run.profile
        if arguments[0] == 'scripts/modal_gpu.py':
            work = exp.Path(arguments[2])
            state['launches'].append(json.loads(exp.Path(arguments[1]).read_text()))
            state['profiles'].append(profile)
            containers = state['launches'][-1]['containers']
            if profile in state['refuses']:
                (work / 'refused').write_text('InvalidError: Please add a payment method to use L4 GPU functions.')
                return SimpleNamespace(returncode=1)
            (work / 'calls.json').write_text(json.dumps({'app_id': 'ap-1', 'calls': {
                str(n): f'fc-{n + 1}' for n in range(len(containers))}}))
            if state['interrupt']:
                raise KeyboardInterrupt
            if state['launched']:
                state['launched'](profile)
            for number, cells in enumerate(containers):
                if number in state['lost']:
                    (work / f'{number}.error').write_text('RemoteError: ')
                else:
                    (work / f'{number}.tar.gz').write_bytes(result_archive(cells, state['exit']))
        elif arguments[2:4] == ('app', 'stop'):
            # Without a terminal, `modal app stop` aborts unless -y skips its confirmation.
            if '-y' not in arguments:
                return SimpleNamespace(returncode=1)
            state['stopped'].append(arguments[-1])
        elif arguments[2:4] == ('volume', 'get'):
            # `modal volume get <volume> <directory>/ <destination>` writes <destination>/<directory>/<files>.
            assert arguments[4] == modal_gpu.RESULT_VOLUME and arguments[5] == run.data['kept'] + '/'
            for index, cell in state['kept'].get(profile, {}).items():
                target = exp.Path(arguments[6]) / run.data['kept'] / f'{index}.tar.gz'
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(result_archive([{'index': index, 'cell': cell}], state['exit'], 1000.0, 1100.0,
                                                  call='fc-kept', provisional=index in state['provisional']))
        elif arguments[2:5] == ('volume', 'rm', '-r'):
            assert arguments[5:] == (modal_gpu.RESULT_VOLUME, run.data['kept'])
            state['removed'].append(profile)
            state['kept'].pop(profile, None)
        return SimpleNamespace(returncode=0)

    def modal_json(*arguments, profile=None):
        if arguments[:2] == ('container', 'list'):
            return [{'app_id': app, 'container_id': 'ta-1'} for app in state['running'] if app not in state['stopped']]
        if arguments[:2] == ('billing', 'summary') and 'billed_cost' not in state['billing']:
            return state['billing'][profile or run.profile]
        return {('billing', 'summary'): state['billing'], ('billing', 'report'): state['report']}[arguments[:2]]

    state['credits'] = Credits()
    monkeypatch.setattr(modal_gpu, 'credits', lambda: state['credits'])
    monkeypatch.setattr(run, 'client', client)
    monkeypatch.setattr(run, 'modal_json', modal_json)
    monkeypatch.setattr(run, 'archives', lambda work: [])
    monkeypatch.setattr(exp.time, 'sleep', lambda _: None)
    monkeypatch.setattr(exp, 'validate_local_result', lambda directory: None)
    return run, state


def test_modal_fit_lands_in_vast_results_layout_with_cost(modal_run):
    run, state = modal_run
    assert run.execute() == 0
    root = run.root
    assert (root / 'fits/fit/210210-M1_210210/ceridwen_result.h5').read_text() == 'h5'
    assert (root / 'fc-1-bootstrap.log').read_text() == 'ready'
    assert (root / 'fc-1-fit-0.log').read_text() == 'fitting'
    assert [p.name for p in (root / '.modal/0').iterdir()] == ['calls.json']
    saved = json.loads((root / 'manifest.json').read_text())
    assert saved['backend'] == 'modal'
    assert saved['completed_cells'] == ['fit/M1_210210']
    attempt = saved['attempts'][0]
    assert attempt['app_id'] == 'ap-1' and attempt['status'] == 'complete'
    cell = attempt['cells']['fit/M1_210210']
    assert cell['container_seconds'] == 150
    assert cell['estimated_usd'] == pytest.approx(modal_gpu.cost_usd('L40S', 150))
    assert (cell['mode'], cell['tuned'], cell['compiled']) == ('alone', 3, 5)
    assert saved['estimated_total_usd'] == pytest.approx(cell['estimated_usd'])
    assert state['launches'][0]['gpu'] == 'L40S'
    assert state['launches'][0]['containers'][0][0]['grid'] == '123.h5'


def arms(count):
    """Cells of identical arms: the same compiled programs, so one cache key."""
    return [{**CELL, 'name': f'a{i}/M1_210210', 'arm': f'a{i}'} for i in range(count)]


def test_cells_beyond_the_gpu_limit_share_containers_and_their_cost(modal_run, monkeypatch):
    run, state = modal_run
    run.data['source']['experiment'] = arms(3)
    monkeypatch.setattr(modal_gpu, 'MAX_CONTAINERS', 2)
    assert run.execute() == 0
    containers = state['launches'][0]['containers']
    assert [len(cells) for cells in containers] == [1, 2]
    assert len({c['key'] for cells in containers for c in cells}) == 1
    saved = json.loads((run.root / 'manifest.json').read_text())
    shared = [saved['attempts'][0]['cells'][c['cell']['name']] for c in containers[1]]
    assert all(r['estimated_usd'] == pytest.approx(modal_gpu.cost_usd('L40S', 150) / 2) for r in shared)
    assert saved['estimated_total_usd'] == pytest.approx(2 * modal_gpu.cost_usd('L40S', 150))
    assert {p.name for p in run.root.glob('fc-2-*.log')} == {
        'fc-2-bootstrap.log', *(f"fc-2-fit-{c['index']}.log" for c in containers[1])}
    assert sorted(saved['completed_cells']) == sorted(c['name'] for c in arms(3))


def test_one_container_per_cell_up_to_the_gpu_limit(modal_run):
    run, _ = modal_run
    pending = list(enumerate(arms(modal_gpu.MAX_CONTAINERS + 3)))
    assert [len(cells) for cells in run.containers(pending[:4])] == [1, 1, 1, 1]
    packed = run.containers(pending)
    assert len(packed) == modal_gpu.MAX_CONTAINERS
    assert sorted(i for cells in packed for i, _ in cells) == list(range(len(pending)))


def test_cache_key_ignores_name_and_arm_only(modal_run):
    run, _ = modal_run
    key = run.cache_key(CELL)
    assert run.cache_key({**CELL, 'name': 'b/M1_210210', 'arm': 'b'}) == key
    assert run.cache_key({**CELL, 'seed': 99, 'target_metadata': {**CELL['target_metadata'], 'seed': 99}}) != key
    assert run.cache_key({**CELL, 'settings': {**CELL['settings'], 'calibration_order': 4}}) != key
    run.data['source']['commit'] = 'def'
    assert run.cache_key(CELL) != key


def test_uncached_cells_fit_in_one_batch_then_cached_cells_share_and_incomplete_caches_refit_alone():
    saved, calls, batches, saves, shares = {'a', 'c'}, [], [], [], []

    def fit_one(cell, mode):
        calls.append((cell['index'], mode))
        return {'exit': 0, 'mode': mode, 'tuned': 2 if (cell['index'], mode) == (3, 'shared') else 0,
                'compiled': 5 if (cell['key'], mode) == ('c', 'shared') else 0}

    def fit_batch(fresh):
        batches.append([cell['index'] for cell in fresh])
        return {cell['index']: {'exit': 0, 'mode': 'batch', 'tuned': 9, 'compiled': 9} for cell in fresh}

    def save(key):
        saves.append(key)
        saved.add(key)

    @modal_gpu.contextlib.contextmanager
    def sharing():
        shares.append('start')
        yield
        shares.append('stop')

    cells = [{'index': i, 'key': k} for i, k in enumerate('abbac')]
    records = modal_gpu.schedule(cells, saved.__contains__, fit_one, save, fit_batch, sharing)
    assert batches == [[1, 2]]
    assert sorted(calls[:3]) == [(0, 'shared'), (3, 'shared'), (4, 'shared')]
    # Cell 3's shared fit autotuned: every shared fit of its cache (0 and 3) fits again alone.
    assert calls[3:] == [(0, 'alone'), (3, 'alone')]
    assert shares == ['start', 'stop']
    assert records[0] == records[3] == {'exit': 0, 'mode': 'alone', 'tuned': 0, 'compiled': 0, 'retuned': 2}
    assert records[1]['mode'] == records[2]['mode'] == 'batch'
    assert records[4]['mode'] == 'shared'
    # The batch saves no cache; c gained programs compiled for this host; a after each refit.
    assert saves == ['c', 'a', 'a']


def test_one_cached_cell_fits_alone_from_its_cache_without_mps():
    saves = []
    records = modal_gpu.schedule([{'index': 0, 'key': 'a'}], {'a'}.__contains__,
                                 lambda cell, mode: {'exit': 0, 'mode': mode, 'tuned': 0, 'compiled': 0},
                                 saves.append, None, sharing=None)
    assert records == {0: {'exit': 0, 'mode': 'cached', 'tuned': 0, 'compiled': 0}}
    assert not saves


def test_batch_gives_each_fit_its_results_log_and_record_as_it_ends(tmp_path, monkeypatch):
    monkeypatch.setattr(modal_gpu, 'BATCH_CACHE', tmp_path / 'xla')
    cells = [{'index': index, 'grid': '123.h5', 'cell': {**CELL, 'name': f'fit/{spect}', 'target': spect,
                                                          'target_metadata': {'object_id': index, 'spect_id': spect}}}
             for index, spect in [(4, 'M1_1'), (7, 'M2_2'), (9, 'M3_3')]]
    ends = []

    def stage(root, name, command, environment, each):
        assert name == 'fit-batch' and environment['JAX_COMPILATION_CACHE_DIR'] == str(tmp_path / 'xla')
        assert [cell['name'] for cell in json.loads((root / 'config-batch.json').read_text())] == [
            'fit/M1_1', 'fit/M2_2', 'fit/M3_3']
        for cell, end in zip(cells[:2], [exp.FIT_DONE, exp.FIT_FAILED]):
            fit = cell['cell']
            (root / 'batch/fit' / f"{cell['index']}-{fit['target']}").mkdir(parents=True)
            (root / 'batch/fit' / f"{cell['index']}-{fit['target']}/ceridwen_result.h5").write_text('h5')
            each(f"fitting {fit['name']}\n")
            # The line experiment.py remote logs as the fit ends.
            each(f"23:01:02 {end}{fit['name']}{': ValueError: no samples' if end == exp.FIT_FAILED else ''}\n")
        each('Traceback: the kernel died\n')
        return 1

    monkeypatch.setattr(modal_gpu, 'stage', stage)
    records = modal_gpu.batch(tmp_path, cells, {}, lambda cell, record: ends.append((cell['index'], record['exit'])))
    assert ends == [(4, 0), (7, 1), (9, 1)]
    assert {index: record['mode'] for index, record in records.items()} == {4: 'batch', 7: 'batch', 9: 'batch'}
    assert (tmp_path / 'results/4/fit/4-M1_1/ceridwen_result.h5').read_text() == 'h5'
    assert (tmp_path / 'results/7/fit/7-M2_2/ceridwen_result.h5').exists()
    assert not (tmp_path / 'results/9').exists()
    assert (tmp_path / 'fit-4.log').read_text() == 'fitting fit/M1_1\n23:01:02 fit done: fit/M1_1\n'
    assert (tmp_path / 'fit-9.log').read_text() == 'Traceback: the kernel died\n'


def test_shared_batch_fits_the_first_cell_of_each_arm_alone_then_the_rest_side_by_side(tmp_path, monkeypatch):
    monkeypatch.setattr(modal_gpu, 'BATCH_CACHE', tmp_path / 'xla')
    cells = [{'index': index, 'grid': '123.h5', 'cell': {**CELL, 'name': f'{arm}/{spect}', 'arm': arm, 'target': spect,
                                                          'target_metadata': {'object_id': index, 'spect_id': spect}}}
             for index, (arm, spect) in enumerate([('plain', 'M1_1'), ('cn', 'M1_1'), ('plain', 'M2_2'),
                                                   ('cn', 'M2_2'), ('plain', 'M3_3'), ('cn', 'M3_3')])]
    kernels, sharing = {}, []

    def stage(root, name, command, environment, each):
        group = json.loads((root / f"config-{name.removeprefix('fit-')}.json").read_text())
        kernels[name] = ([cell['name'] for cell in group], environment.get('XLA_CLIENT_MEM_FRACTION'), bool(sharing))
        assert environment['JAX_COMPILATION_CACHE_DIR'] == str(tmp_path / 'xla')
        for fit in group:
            output = root / name.removeprefix('fit-') / fit['arm'] / f"{fit['target_metadata']['object_id']}-{fit['target']}"
            output.mkdir(parents=True)
            (output / 'ceridwen_result.h5').write_text(name)
            each(f"23:01:02 {exp.FIT_DONE}{fit['name']}\n")
        return 0

    @contextlib.contextmanager
    def mps():
        sharing.append(True)
        yield
        sharing.clear()

    monkeypatch.setattr(modal_gpu, 'stage', stage)
    monkeypatch.setattr(modal_gpu, 'mps', mps)
    records = modal_gpu.batch(tmp_path, cells, {}, lambda cell, record: None, share=4)
    assert kernels == {'fit-batch': (['plain/M1_1', 'cn/M1_1'], None, False),
                       'fit-batch-0': (['plain/M2_2'], '0.21', True), 'fit-batch-1': (['cn/M2_2'], '0.21', True),
                       'fit-batch-2': (['plain/M3_3'], '0.21', True), 'fit-batch-3': (['cn/M3_3'], '0.21', True)}
    assert {index: record['kernel'] for index, record in records.items()} == {
        0: 'batch', 1: 'batch', 2: 'batch-0', 3: 'batch-1', 4: 'batch-2', 5: 'batch-3'}
    assert all(record['exit'] == 0 and record['final'] for record in records.values())
    assert (tmp_path / 'results/5/cn/5-M3_3/ceridwen_result.h5').read_text() == 'fit-batch-3'


def test_resume_does_not_launch_completed_cells(modal_run):
    run, state = modal_run
    assert run.execute() == 0
    assert run.execute() == 0
    assert len(state['launches']) == 1


def test_failed_stage_keeps_partial_results_and_never_completes(modal_run):
    run, state = modal_run
    state['exit'] = {'bootstrap': 0, 'fit': 1}
    assert run.execute() == 1
    assert (run.root / 'fits/fit/210210-M1_210210/ceridwen_result.h5').exists()
    assert not run.data.get('completed_cells')
    assert 'stage exit' in run.data['attempts'][0]['cells']['fit/M1_210210']['error']


def test_guard_allows_launch_while_credits_and_allowances_cover_usage(modal_run):
    run, state = modal_run
    # `modal billing summary --json`, 2026-10-15: metered cost exceeds credits by the egress allowance.
    state['billing'] = {'metered_cost': '9.69315129', 'billed_cost': '0E-8', 'adjustments': {
        'free_storage': '-0E-8', 'plan_cost': '0E-8', 'credits': '-9.69000000',
        'reservation_adjustment': '-0E-8', 'network_egress_allowance': '-0.00315129'}}
    assert run.execute() == 0
    assert len(state['launches']) == 1


def test_guard_stops_before_launch_when_no_workspace_has_an_hour_of_credit(modal_run):
    run, state = modal_run
    state['credits'].left = dict.fromkeys(WORKSPACES, 1.4)
    with pytest.raises(exp.vast.SweepError, match=r'no Modal profile can launch on free credit.*first: has \$1\.40 left'):
        run.execute()
    assert not state['launches']


def test_guard_takes_a_workspace_that_covers_the_whole_run_else_the_one_with_most_credit(modal_run):
    run, state = modal_run
    state['credits'].left = {FIRST: 30.0, SECOND: 80.0, THIRD: 280.0}
    run.guard(10)  # 10 containers for 7 h: $70.50
    assert run.profile == SECOND and run.budget == 70.5 and run.credit_seconds == 7 * 3600
    state['credits'].left = {FIRST: 15.0, SECOND: 40.5, THIRD: 5.0}
    run.guard(10)
    assert run.profile == SECOND and run.budget == 40.5 and run.credit_seconds == 4 * 3600
    with pytest.raises(exp.vast.SweepError, match='no Modal profile can launch'):
        run.guard(10, partial=False)


def test_guard_holds_the_credit_before_it_launches(modal_run):
    run, state = modal_run
    state['credits'].taken = {FIRST}  # another launch took it between the look and the reservation
    run.guard(1)
    assert run.profile == SECOND and run.ticket.startswith('starting-')
    run.hold(None, 0)
    assert state['credits'].recorded == [(SECOND, run.ticket, 0)]  # no app started: nothing is held
    state['credits'].taken = set(WORKSPACES)
    with pytest.raises(exp.vast.SweepError, match='held by another run'):
        run.guard(1)


def test_billed_cost_from_modal_report_raises_the_total(modal_run):
    run, state = modal_run
    state['report'] = [{'object_id': 'ap-1', 'cost': '0.5'}, {'object_id': 'ap-other', 'cost': '9'}]
    assert run.execute() == 0
    assert run.data['attempts'][0]['billed_usd'] == 0.5
    assert run.data['estimated_total_usd'] == 0.5


def test_backend_defaults_to_modal_and_resume_keeps_saved_vast(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(exp, 'preflight', lambda *a, **kw: {'commit': 'abc', 'input_files': []})
    exp.main(['run', 'config.json', '--gpu', 'l40s', '--output', str(tmp_path / 'new'), '--dry-run'])
    plan = json.loads(capsys.readouterr().out)
    assert (plan['backend'], plan['gpu']) == ('modal', 'L40S')
    old = tmp_path / 'old'
    old.mkdir()
    (old / 'manifest.json').write_text(json.dumps({'source': {'commit': 'abc', 'input_files': []}}))
    exp.main(['run', 'config.json', '--gpu', 'RTX 5090', '--output', str(old), '--dry-run'])
    assert json.loads(capsys.readouterr().out)['backend'] == 'vast'


def test_leftover_container_is_stopped_and_other_apps_are_untouched(modal_run):
    run, state = modal_run
    state['running'].append('ap-1')
    assert run.execute() == 0
    assert state['stopped'] == ['ap-1']


def test_interrupted_launch_stops_the_app_and_keeps_the_attempt(modal_run):
    run, state = modal_run
    state['running'].append('ap-1')
    state['interrupt'] = True
    with pytest.raises(KeyboardInterrupt):
        run.execute()
    assert state['stopped'] == ['ap-1']
    saved = json.loads((run.root / 'manifest.json').read_text())
    assert saved['attempts'][0]['app_id'] == 'ap-1'
    assert not saved.get('completed_cells')


def test_fits_run_in_the_first_profile_and_each_fit_records_it(modal_run):
    run, state = modal_run
    assert run.execute() == 0
    assert state['profiles'] == [FIRST]
    attempt = run.data['attempts'][0]
    assert attempt['profile'] == attempt['cells']['fit/M1_210210']['profile'] == FIRST
    # The container returned each fit: the copies on the results Volume are removed, none is downloaded.
    assert state['removed'] == [FIRST]


def test_launch_skips_a_profile_that_modal_bills_above_its_credits(modal_run):
    run, state = modal_run
    first, second = FIRST, SECOND
    state['credits'].left[first] = 0.0
    assert run.execute() == 0
    assert state['profiles'] == [second]
    assert run.data['attempts'][0]['cells']['fit/M1_210210']['profile'] == second


def test_stopped_container_gives_its_kept_fits_and_the_resume_fits_the_rest(modal_run, monkeypatch):
    run, state = modal_run
    cells = run.data['source']['experiment'] = arms(3)
    monkeypatch.setattr(modal_gpu, 'MAX_CONTAINERS', 1)
    state['lost'], state['kept'] = {0}, {FIRST: {1: cells[1]}}
    assert run.execute() == 1
    assert run.data['completed_cells'] == ['a1/M1_210210']
    assert (run.root / 'fits/a1/210210-M1_210210/ceridwen_result.h5').read_text() == 'h5'
    assert (run.root / 'fc-kept-fit-1.log').read_text() == 'fitting'
    records = run.data['attempts'][0]['cells']
    assert records['a1/M1_210210']['call_id'] == 'fc-kept' and 'error' not in records['a1/M1_210210']
    # A kept fit carries the cost of its own seconds.
    assert records['a1/M1_210210']['estimated_usd'] == pytest.approx(modal_gpu.cost_usd('L40S', 100))
    assert 'RemoteError' in records['a0/M1_210210']['error'] and run.data['attempts'][0]['status'] == 'failed'
    assert state['removed'] == [FIRST] and not list((run.root / '.modal').glob(run.data['kept']))
    state['lost'] = set()
    assert run.execute() == 0
    assert [c['index'] for cells in state['launches'][1]['containers'] for c in cells] == [0, 2]
    assert sorted(run.data['completed_cells']) == sorted(c['name'] for c in cells)


def test_stopped_container_gives_only_its_final_fits_and_the_resume_fits_the_provisional_ones(
        modal_run, monkeypatch, capsys):
    run, state = modal_run
    cells = run.data['source']['experiment'] = arms(3)
    monkeypatch.setattr(modal_gpu, 'MAX_CONTAINERS', 1)
    state['lost'], state['kept'], state['provisional'] = {0}, {FIRST: {1: cells[1], 2: cells[2]}}, {2}
    assert run.execute() == 1
    assert run.data['completed_cells'] == ['a1/M1_210210']
    assert not (run.root / 'fits/a2').exists() and not (run.root / 'fc-kept-fit-2.log').exists()
    assert 'a2/M1_210210: provisional on Volume ceridwen-results; fitted again' in capsys.readouterr().out
    assert state['removed'] == [FIRST]
    state['lost'] = set()
    assert run.execute() == 0
    assert [c['index'] for cells in state['launches'][1]['containers'] for c in cells] == [0, 2]
    assert sorted(run.data['completed_cells']) == sorted(c['name'] for c in cells)


def test_resume_after_an_interrupted_driver_takes_the_kept_fits_first(modal_run):
    run, state = modal_run
    state['running'].append('ap-1')
    state['interrupt'] = True
    with pytest.raises(KeyboardInterrupt):
        run.execute()
    state['interrupt'], state['kept'] = False, {FIRST: {0: CELL}}
    assert run.execute() == 0
    assert len(state['launches']) == 1
    assert run.data['completed_cells'] == ['fit/M1_210210']
    assert run.data['attempts'][0]['cells']['fit/M1_210210']['call_id'] == 'fc-kept'


@pytest.mark.parametrize('stop', ['billed', 'time'])
def test_credit_stop_during_a_run_keeps_finished_fits_and_resumes_in_the_next_profile(modal_run, monkeypatch, stop):
    first, second = FIRST, SECOND
    run, state = modal_run
    cells = run.data['source']['experiment'] = arms(2)
    monkeypatch.setattr(modal_gpu, 'MAX_CONTAINERS', 1)
    monkeypatch.setattr(modal_gpu, 'CREDIT_CHECK_SECONDS', 0.01)
    state['billing'] = {profile: {'billed_cost': '0E-8'} for profile in WORKSPACES}
    state['credits'].left[THIRD] = 0.0
    state['running'].append('ap-1')
    stopped = threading.Event()

    def launched(profile):
        """The first profile uses up its credit during its run; its container stops with one fit kept."""
        if profile == first:
            state['credits'].left[first] = 0.0
            if stop == 'billed':
                state['billing'][first] = {'billed_cost': '0.61'}
            else:
                run.credit_seconds = 0.05
            state['lost'], state['kept'] = {0}, {first: {0: cells[0]}}
            while 'ap-1' not in state['stopped']:
                stopped.wait(0.01)
        else:
            state['lost'] = set()

    state['launched'] = launched
    assert run.execute() == 0
    assert state['profiles'][-2:] == [first, second]
    first_attempt, second_attempt = [a for a in run.data['attempts'] if a['status'] != 'refused']
    assert state['credits'].recorded[0] == (first, 'ap-1', 7.5)  # what the other launchers count
    assert 'credit_stop' in first_attempt and first_attempt['status'] == 'failed'
    assert first_attempt['cells']['a0/M1_210210']['profile'] == first
    assert second_attempt['cells']['a1/M1_210210']['profile'] == second and second_attempt['status'] == 'complete'
    assert [c['index'] for members in state['launches'][-1]['containers'] for c in members] == [1]
    assert sorted(run.data['completed_cells']) == ['a0/M1_210210', 'a1/M1_210210']


def test_profile_that_starts_no_container_gives_the_launch_to_the_next_profile(modal_run, capsys):
    run, state = modal_run
    first, second, third = WORKSPACES
    # 2026-11-11: censusgalaxy has no payment method and Modal refuses its GPU functions; the second
    # has no credit left.
    state['refuses'] = {first}
    state['credits'].left[second] = 0.0
    assert run.execute() == 0
    assert state['profiles'] == [first, third]
    refused, attempt = run.data['attempts']
    assert refused['status'] == 'refused' and not refused['cells']
    skipped = [line for line in capsys.readouterr().out.splitlines() if 'skipping' in line]
    assert len(skipped) == 1 and skipped[0].endswith(
        f'skipping {first}: Modal started no container (InvalidError: Please add a payment method to use L4 GPU '
        'functions.); the next profile launches')
    assert attempt['cells']['fit/M1_210210']['profile'] == third
    state['refuses'] = set(WORKSPACES)
    run.data['completed_cells'] = []
    with pytest.raises(exp.vast.SweepError, match='started no container'):
        run.execute()
