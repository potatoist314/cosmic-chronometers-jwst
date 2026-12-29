#!/usr/bin/env python3
"""Fit parts of this folder on Vast RTX 5090 hosts, several at once, without the local figure rebuild.

Each PART is a folder here with an experiment.json; its fits go to PART/run and its log to PART/driver.log.

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/run_parts.py [--jobs 4] [--budget 20] PART [PART ...]

Since 2026-12-28 18:00: on-demand rentals (no other customer can take them), the lowest cost per fit first, several on one
host, and one upload at a time.

Since 22:45: a rental fits its whole part by itself, because this Mac sleeps when its lid is closed and a rental then waited
and billed. The Mac only collects the finished fits. A rental without a running fit for 25 minutes stops itself (Vast then
bills its disk only), and it stops after 3 hours in any case. The driver starts a stopped rental again to collect its fits.
No rental starts while the lid is closed.
"""
import argparse
import io
import json
import os
import shlex
import signal
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVISION = '06fc8a4f'  # calibration_order "auto": the order follows the fitted rest-frame range
NOTEBOOK = 'notebooks/ceridwen_integrated_photometry_spectra.ipynb'
CAP = 1.0  # the runner's USD cap of one part
IDLE, LIFE = int(os.environ.get('IDLE_MINUTES', 25)), 180  # minutes without a fit, and in all, before a rental stops itself


def spend(manifest):
    """USD of one run: Vast's charge for an ended rental once known, else price times time."""
    total = 0.0
    for attempt in manifest.get('attempts', []):
        if attempt.get('destroyed'):
            total += attempt.get('billed_usd', attempt['price'] * attempt['elapsed'] / 3600)
        else:
            hours = min((time.time() - attempt['started']) / 3600, LIFE / 60 + .3)  # it stops itself
            total += attempt['price'] * hours + attempt['transfer_estimate']
    return total


def state(part):
    """USD so far, every fit retrieved, and whether a new rental can help (not a failed fit or stage)."""
    path = HERE / part / 'run/manifest.json'
    if not path.exists():
        return 0.0, False, True
    manifest = json.loads(path.read_text())
    done = len(manifest.get('completed_cells', [])) == len(manifest['source']['experiment'])
    retryable = not manifest['attempts'] or manifest['attempts'][-1].get('retryable') is not False
    return spend(manifest), done, retryable


def upload(run, attempt):
    """The runner's upload with a third of the bytes: the rental takes Ceridwen from GitHub and the published grid from
    Zenodo, and the packed rest (pack_upload.py) goes up in parallel. The runner checks every input's SHA-256 as before."""
    from benchmark import REMOTE, vast
    source, instance = run.data['source'], attempt['instance_id']
    target, port = vast._ssh_target(instance)
    here, there = HERE / 'upload', f'{REMOTE}/upload'
    vast._ssh(instance, f'mkdir -p {there} {REMOTE}/grid {REMOTE}/ceridwen', timeout=run.timeout(attempt))

    def send(path):
        for _ in range(4):  # a stalled stream resumes where it stopped
            try:
                return subprocess.run(['rsync', '-a', '--partial', '--inplace', '--timeout=60', '-e',
                                       shlex.join(['ssh', *vast._ssh_options(port)]), str(path), f'{target}:{there}/'],
                                      check=True, capture_output=True, timeout=run.timeout(attempt, 900))
            except subprocess.CalledProcessError as caught:
                error = caught
        raise error

    def fetch():
        commit = source['submodules']['ceridwen']
        vast._ssh(instance, f'set -e; cd {there}; '
                  f'curl -sfL --retry 5 https://codeload.github.com/potatoist314/ceridwen/tar.gz/{commit} '
                  f'| tar -xz --strip-components=1 -C {REMOTE}/ceridwen; '
                  # 611,781,248 bytes in 8 pieces: one connection gives 1.3 MB/s in Korea.
                  'for i in 0 1 2 3 4 5 6 7; do curl -sfL --retry 5 -r $((i * 76472656))-$((i * 76472656 + 76472655)) -o published.$i '
                  '"https://zenodo.org/records/22937956/files/amist_c3k_hr_krou_afe.h5?download=1" & done; wait; '
                  'cat published.[0-7] > published.h5; rm published.[0-7]; test $(stat -c %s published.h5) = 611781248',
                  timeout=run.timeout(attempt, 900))

    run.archive(attempt, ROOT, source['commit'], ('scripts', NOTEBOOK))
    run.archive(attempt, ROOT / 'external/sedpy_jax', source['submodules']['external/sedpy_jax'])
    rest = here / f'inputs-{instance}.txz'
    with tarfile.open(rest, 'w:xz') as archive:
        for name in source['input_files']:
            if not name.startswith('data/raw/alf/'):
                archive.add(ROOT / name, name)
        listing = json.dumps(source['input_files']).encode()
        info = tarfile.TarInfo('input-files.json')
        info.size = len(listing)
        archive.addfile(info, io.BytesIO(listing))
    try:
        with ThreadPoolExecutor(9) as pool:
            jobs = [pool.submit(fetch)] + [pool.submit(send, p) for p in (here / 'unpack_grid.py', rest, *sorted(here.glob('grid-*.xz')), *sorted(here.glob('alf-*.txz')))]
            for job in jobs:
                job.result()
    finally:
        rest.unlink()
    grid, = source['grids']
    remote_grid = f"{REMOTE}/grid/{grid['remote_name']}"
    check = f"{grid['grid_sha256']}  {remote_grid}"
    # The image has no xz program; Python unpacks.
    unpack = 'import sys, tarfile; [tarfile.open(p).extractall(sys.argv[1]) for p in sys.argv[2:]]'
    vast._ssh(instance, f'set -e; cd {there}; python3 -c {shlex.quote(unpack)} {REMOTE} *.txz; '
              f"python3 unpack_grid.py published.h5 {remote_grid} {Path(grid['grid']).stat().st_size} grid-*.xz; "
              f'printf %s {shlex.quote(check)} | sha256sum -c -; rm published.h5', timeout=run.timeout(attempt, 600))


WATCH = rf"""touch /root/.no_auto_tmux
cat > /root/watch.sh <<'END'
idle=0; total=0
while sleep 60; do
  total=$((total + 1))
  if pgrep -f '[e]xperiment.py remote' > /dev/null; then idle=0; else idle=$((idle + 1)); fi
  if [ $idle -ge {IDLE} ] || [ $total -ge {LIFE} ]; then
    curl -s -X PUT -H "Authorization: Bearer $CONTAINER_API_KEY" -H 'Content-Type: application/json' -d '{{"state": "stopped"}}' "https://console.vast.ai/api/v0/instances/${{CONTAINER_ID:-${{VAST_CONTAINERLABEL#C.}}}}/"
  fi
done
END
setsid -f bash /root/watch.sh > /root/watch.log 2>&1 < /dev/null"""


def watched(ask):
    """vastai with the watch script in the start command of a new rental."""
    def wrapped(arguments, *args, **kwargs):
        if arguments[:2] == ['create', 'instance']:
            arguments = [WATCH if before == '--onstart-cmd' else word for before, word in zip([None, *arguments], arguments)]
        return ask(arguments, *args, **kwargs)
    return wrapped


def through_outages(ask):
    """A vastai command that waits while the network or the name server is away. A create request is sent again only
    when it cannot have reached Vast."""
    def wrapped(arguments, *args, **kwargs):
        from benchmark import log, vast
        while True:
            try:
                return ask(arguments, *args, **kwargs)
            except (vast.SweepError, subprocess.TimeoutExpired) as error:
                text = str(error)
                unsent = any(w in text for w in ('NameResolutionError', 'NewConnectionError', 'Network is unreachable'))
                lost = unsent or any(w in text for w in ('ConnectionError', 'timed out', 'ConnectTimeout', 'ReadTimeout', 'returned no JSON'))
                if not (unsent if arguments[:2] == ['create', 'instance'] else lost):
                    raise
                log(f'no connection to Vast for {" ".join(arguments[:2])}; again in 30 s')
                time.sleep(30)
    return wrapped


def budget(run, reserve=0):
    """USD left of the part's cap after its ended rentals. The rental in use is bounded by its own stop, not by the clock
    of this Mac, which goes on while the rental is stopped."""
    from benchmark import estimated_spend, vast
    spent = sum(a.get('billed_usd', estimated_spend(a)) for a in run.data['attempts'] if a.get('destroyed'))
    if spent + reserve >= run.args.spend_cap:
        raise vast.SweepError(f'task budget exhausted: ${spent:.3f} of ${run.args.spend_cap:.2f}')
    return run.args.spend_cap - spent - reserve


def patient(upload):
    """The upload again after a break; rsync goes on where it stopped."""
    def wrapped(run, attempt):
        from benchmark import log, stopped, vast
        for last in range(19, -1, -1):
            try:
                return upload(run, attempt)
            except (vast.SweepError, subprocess.SubprocessError, OSError) as error:
                if not last or stopped(vast._instance_state(attempt['instance_id'])):
                    raise
                log(f'upload broke off ({type(error).__name__}); again in 30 s')
                time.sleep(30)
    return wrapped


def measure(run, attempt):
    """All pending fits of the part in one job on the rental; this loop only collects them, and waits out a lost network."""
    from benchmark import REMOTE, StageFailed, log, stopped, vast
    from experiment import FIT_DONE, validate_local_result
    instance = attempt['instance_id']
    there = f'{REMOTE}/.experiment/{instance}/queue'
    cells = {c['name']: c for c in run.data['source']['experiment'] if c['name'] not in run.data.get('completed_cells', [])}
    if not attempt.get('queued'):
        environment = run.prepare(attempt)
        command = environment + f"SPS_HOME={REMOTE}/external/fsps MPLBACKEND=Agg XLA_FLAGS='--xla_gpu_enable_command_buffer=' " + shlex.join([
            '.venv-ceridwen-gpu/bin/python', 'scripts/experiment.py', 'remote', '--config', f'{there}/config.json', '--output', f'{there}/results'])
        target, port = vast._ssh_target(instance)
        subprocess.run(['ssh', *vast._ssh_options(port), target, f'mkdir -p {there}/results; cat > {there}/config.json'],
                       input=json.dumps(list(cells.values())), text=True, check=True, capture_output=True, timeout=120)
        inner = f'exec 9>{there}/lock; flock -n 9 || exit 0; exec > {there}/log 2>&1; ( {command} ); echo $? > {there}/exit'
        vast._ssh(instance, f'setsid -f bash -c {shlex.quote(inner)} > /dev/null 2>&1 < /dev/null', timeout=60)
        attempt['queued'] = list(cells)
        run.save()
        log(f'the rental fits {len(cells)} galaxies by itself')
    gone = restarted = 0
    while True:
        time.sleep(60)
        try:
            state = vast._instance_state(instance)
            gone = 0 if state else gone + 1
            if gone >= 3:
                raise StageFailed('the rental no longer exists')
            if not state:
                continue
            if stopped(state):
                restarted += 1
                if restarted > 15:
                    raise StageFailed('the stopped rental does not start again')
                log(f'the rental is stopped; start {restarted}')
                vast._vastai(['start', 'instance', str(instance)])
                continue
            reply = vast._ssh(instance, f"cat {there}/exit 2>/dev/null || {{ pgrep -f '[e]xperiment.py remote' > /dev/null && echo running || echo dead; }}; cat {there}/log", timeout=60).stdout
            status, _, text = reply.partition('\n')
            ready = [n for n in cells if f'{FIT_DONE}{n}\n' in text + '\n' and n not in run.data.get('completed_cells', [])]
            if ready:
                target, port = vast._ssh_target(instance)
                (run.root / 'fits').mkdir(exist_ok=True)
                subprocess.run(['rsync', '-a', '--partial', '--timeout=60', '-e', shlex.join(['ssh', *vast._ssh_options(port)]),
                                f'{target}:{there}/results/', f"{run.root / 'fits'}/"], check=True, capture_output=True, timeout=600)
                for name in ready:
                    c = cells[name]
                    validate_local_result(run.root / 'fits' / c['arm'] / f"{c['target_metadata']['object_id']}-{c['target']}")
                    run.data.setdefault('completed_cells', []).append(name)
                    log(f'{FIT_DONE}{name}')
                run.save()
            if status != 'running':
                (run.root / f'{instance}-queue.log').write_text(text)
                left = [n for n in cells if n not in run.data.get('completed_cells', [])]
                if left:
                    raise StageFailed(f'{len(left)} fits missing, exit {status}; inspect {run.root}/{instance}-queue.log')
                attempt['status'] = 'complete'
                return
        except (vast.SweepError, subprocess.SubprocessError, OSError) as error:
            log(f'waiting for the network or the rental: {type(error).__name__} {str(error)[-160:]}')


def lid_closed():
    return '"AppleClamshellState" = Yes' in subprocess.run(['ioreg', '-r', '-k', 'AppleClamshellState', '-d', '4'], capture_output=True, text=True).stdout


def cheapest(candidates):
    """The runner's offers by USD per fit, hosts with a poor record last. A host that already runs a part of this folder
    is allowed: it has several GPUs."""
    def wrapped(run, gpu):
        from benchmark import statistics, vast
        ask = vast._vastai_json

        def others(arguments, *args, **kwargs):
            answer = ask(arguments, *args, **kwargs)
            return [i for i in answer if not str(i.get('label')).startswith('ceridwen-run-')] if arguments[:2] == ['show', 'instances'] else answer
        vast._vastai_json = others
        try:
            offers = candidates(run, gpu)
        finally:
            vast._vastai_json = ask
        outcomes, speeds = vast.host_outcomes(), vast.host_speeds(gpu)
        typical = statistics.median(speeds.values())
        return sorted(offers, key=lambda o: (outcomes.get(o[1]['host_id']) == 'poor', o[2] * typical / speeds.get(o[1]['host_id'], typical)))
    return wrapped


def one(part):
    """One part in this process: the project's runner with its figure rebuild switched off."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import experiment
    experiment.regenerate_figures = lambda output: None
    experiment.Run.upload = patient(upload)
    experiment.Run.budget = budget
    experiment.Run.measure = measure
    experiment.vast._vastai = through_outages(experiment.vast._vastai)
    experiment.vast._vastai_json = watched(experiment.vast._vastai_json)
    experiment.Run.candidates = cheapest(experiment.Run.candidates)
    # As the runner does: a terminated driver still destroys its rental.
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        return experiment.main(['run', str(HERE / part / 'experiment.json'), '--backend', 'vast',
                                '--gpu', 'RTX 5090', '--on-demand', '--output', str(HERE / part / 'run'),
                                # Other jobs commit to this branch; a resumed part keeps its saved revision.
                                *([] if (HERE / part / 'run/manifest.json').exists() else ['--revision', REVISION])])
    except (experiment.vast.SweepError, subprocess.SubprocessError, OSError, ValueError, SyntaxError) as error:
        print(f'error: {error}', flush=True)
        return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parts', nargs='+')
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--budget', type=float, default=20.0, help='USD over every part folder here')
    parser.add_argument('--one', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        return one(args.parts[0])
    queue = [(part, 0) for part in args.parts if not state(part)[1]]
    active, offset = {}, {}
    while queue or active:
        for part, (process, tries) in list(active.items()):
            if process.poll() is not None:
                del active[part]
                cost, done, retryable = state(part)
                print(f'{time.strftime("%H:%M:%S")} {part}: exit {process.returncode}, '
                      f'{"complete" if done else "incomplete"}, ${cost:.3f}', flush=True)
                if not done and retryable and tries < 6 and cost < 0.7 * CAP:
                    queue.insert(0, (part, tries))
        # Every part folder with a manifest counts; a running part can still reach its cap.
        folders = [p.parent.parent.name for p in HERE.glob('*/run/manifest.json')]
        spent = sum(state(p)[0] for p in folders if p not in active)
        reserved = len(active) * CAP
        # At most three rentals that are not fitting yet: they share this Mac's upload.
        uploading = 2 < sum('the rental fits' not in (HERE / part / 'driver.log').read_text()[offset[part]:] for part in active)
        if queue and not uploading and not lid_closed() and len(active) < args.jobs and spent + reserved + CAP <= args.budget:
            part, tries = queue.pop(0)
            log = (HERE / part / 'driver.log').open('a')
            offset[part] = len((HERE / part / 'driver.log').read_text())
            active[part] = (subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--one', part],
                                             cwd=ROOT, stdout=log, stderr=subprocess.STDOUT), tries + 1)
            print(f'{time.strftime("%H:%M:%S")} {part}: started (try {tries + 1}); spent ${spent:.2f}', flush=True)
        if queue and not active:
            print(f'stopped before the budget: spent ${spent:.2f} of ${args.budget:.2f}; '
                  f'not run: {" ".join(p for p, _ in queue)}', flush=True)
            return 1
        time.sleep(20)
    return 0 if all(state(part)[1] for part in args.parts) else 1


if __name__ == '__main__':
    raise SystemExit(main())
