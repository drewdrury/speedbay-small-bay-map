"""Run the whole pipeline in order with one command.

    .venv/bin/python run.py                 # all steps
    .venv/bin/python run.py --from 03       # resume from a step
    .venv/bin/python run.py --only 05       # one step
    RUN_DATE=2026-12-08 .venv/bin/python run.py --from 03   # rerun on an earlier raw pull
"""
from __future__ import annotations

import argparse
import importlib
import time

from lib.common import log, run_date

STEPS = ["01_fetch_county", "02_fetch_overture", "03_standardize", "04_details", "05_spatial",
         "06_owners", "07_score", "08_export"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="01")
    ap.add_argument("--only", default=None)
    a = ap.parse_args()
    todo = [s for s in STEPS if (s.split("_")[0] == a.only if a.only else s.split("_")[0] >= a.start)]
    log("run", "start", todo, f"RUN_DATE={run_date()}")
    for s in todo:
        t = time.time()
        importlib.import_module(f"steps.s{s}").main()
        log("run", f"done_{s}", round(time.time() - t, 1), "seconds")


if __name__ == "__main__":
    main()
