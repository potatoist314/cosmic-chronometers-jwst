"""Fit pilot/, rest/ (the 60) or others/ (the other 408 of the clock) on Modal; the project's runner with its local figure rebuild switched off.

    python3 results/legac-order6-2026-12-28/run.py pilot|rest|others
"""
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import experiment  # noqa: E402
import modal_gpu  # noqa: E402

REVISION = "e97e2e98579f34952d04fb05daaaa931a8548c12"
part = HERE / sys.argv[1]
modal_gpu.PROFILES = ("censusgalaxy", "liuhaoo3-14")
modal_gpu.CHARGE_LIMIT_USD.clear()  # credits only in both
experiment.regenerate_figures = lambda output: None
signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))  # stops its Modal app
sys.exit(experiment.main(["run", str(part / "experiment.json"), "--backend", "modal", "--gpu", "A100-40GB", "--output", str(part / "run"),
                          *([] if (part / "run/manifest.json").exists() else ["--revision", REVISION])]))
