#!/usr/bin/env python3
"""Run several trials in a row, e.g.:  python3 run_all.py --conditions A B C --seeds 1 2 3 -- --fillers 2
Everything after -- is passed to run_trial.py."""
import argparse, subprocess, sys
from pathlib import Path
here = Path(__file__).resolve().parent
argv = sys.argv[1:]
extra = argv[argv.index("--") + 1:] if "--" in argv else []
own = argv[:argv.index("--")] if "--" in argv else argv
ap = argparse.ArgumentParser(); ap.add_argument("--conditions", nargs="+", default=["A", "B"])
ap.add_argument("--seeds", nargs="+", type=int, default=[1])
a = ap.parse_args(own)
for seed in a.seeds:
    for c in a.conditions:
        subprocess.run([sys.executable, str(here / "run_trial.py"), "--condition", c, "--seed", str(seed), *extra])
