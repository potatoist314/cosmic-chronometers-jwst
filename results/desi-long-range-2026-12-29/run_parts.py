#!/usr/bin/env python3
"""The self-running Vast launcher of ../desi-full-2026-12-26/run_parts.py for the parts of this folder.

    nice -n 5 ceridwen/.venv/bin/python results/desi-long-range-2026-12-29/run_parts.py --budget 8 --jobs 3 PART [PART ...]

`upload` is a link to the packed grid of that folder. The revision is the same as for the 543 fits.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'desi-full-2026-12-26'))
import run_parts  # noqa: E402

run_parts.HERE, run_parts.__file__ = HERE, __file__
raise SystemExit(run_parts.main())
