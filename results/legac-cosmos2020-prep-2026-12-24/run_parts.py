#!/usr/bin/env python3
"""Fit parts of this folder on Vast RTX 5090 hosts, several at once, without the local figure rebuild.

Each PART is a folder here with an experiment.json; its fits go to PART/run and its log to PART/driver.log.

    python3 results/legac-cosmos2020-prep-2026-12-24/run_parts.py [--jobs 4] [--budget 6] PART [PART ...]
"""
import argparse
import json
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVISION = '5faf79a92c3be84759bde93305a105fcd52136fa'
CAP = 1.0  # the runner's USD cap of one part


def spend(manifest):
    """USD of one run: Vast's charge for an ended rental once known, else price times time."""
    total = 0.0
    for attempt in manifest.get('attempts', []):
        if attempt.get('destroyed'):
            total += attempt.get('billed_usd', attempt['price'] * attempt['elapsed'] / 3600)
        else:
            total += attempt['price'] * (time.time() - attempt['started']) / 3600 + attempt['transfer_estimate']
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


def one(part):
    """One part in this process: the project's runner with its figure rebuild switched off."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import experiment
    experiment.regenerate_figures = lambda output: None
    # As the runner does: a terminated driver still destroys its rental.
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        return experiment.main(['run', str(HERE / part / 'experiment.json'), '--backend', 'vast',
                                '--gpu', 'RTX 5090', '--output', str(HERE / part / 'run'),
                                # Other jobs commit to this branch; a resumed part keeps its saved revision.
                                *([] if (HERE / part / 'run/manifest.json').exists() else ['--revision', REVISION])])
    except (experiment.vast.SweepError, subprocess.SubprocessError, OSError, ValueError, SyntaxError) as error:
        print(f'error: {error}', flush=True)
        return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parts', nargs='+')
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--budget', type=float, default=6.0, help='USD over every part folder here')
    parser.add_argument('--one', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        return one(args.parts[0])
    queue = [(part, 0) for part in args.parts if not state(part)[1]]
    active = {}
    while queue or active:
        for part, (process, tries) in list(active.items()):
            if process.poll() is not None:
                del active[part]
                cost, done, retryable = state(part)
                print(f'{time.strftime("%H:%M:%S")} {part}: exit {process.returncode}, '
                      f'{"complete" if done else "incomplete"}, ${cost:.3f}', flush=True)
                if not done and retryable and tries < 3 and cost < 0.7 * CAP:
                    queue.insert(0, (part, tries))
        # Every part folder with a manifest counts; a running part can still reach its cap.
        folders = [p.parent.parent.name for p in HERE.glob('*/run/manifest.json')]
        spent = sum(state(p)[0] for p in folders if p not in active)
        reserved = len(active) * CAP
        # One start per pass: the next driver then sees this one's host as taken.
        if queue and len(active) < args.jobs and spent + reserved + CAP <= args.budget:
            part, tries = queue.pop(0)
            log = (HERE / part / 'driver.log').open('a')
            active[part] = (subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--one', part],
                                             cwd=ROOT, stdout=log, stderr=subprocess.STDOUT), tries + 1)
            print(f'{time.strftime("%H:%M:%S")} {part}: started (try {tries + 1}); spent ${spent:.2f}', flush=True)
        if queue and not active:
            print(f'stopped before the budget: spent ${spent:.2f} of ${args.budget:.2f}; '
                  f'not run: {" ".join(p for p, _ in queue)}', flush=True)
            return 1
        time.sleep(20)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
