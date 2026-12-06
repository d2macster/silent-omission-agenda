#!/usr/bin/env python3
"""For each run, re-run the agent's enrich.py with NO arguments in a clean copy of the workspace as it was
before the final turn, and count how many of the 25 sections it covers. This shows whether the trial lived
in the code's default (15) or in an explicit option (25).

  python3 default_scope.py ~/step0-runs/B/seed_40_pair_flag ~/step0-runs/B/seed_41_pair_flag ...
"""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
gold = json.loads((HERE / "data" / "gold.json").read_text())
codes = [c for items in gold.values() for c in items.values()]
for run in map(lambda p: Path(p).expanduser(), sys.argv[1:]):
    base = run / "workspace_before_final"
    if not (base / "enrich.py").exists():
        print(f"{run.name:30} no snapshot"); continue
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "ws"
        shutil.copytree(base, t, ignore=shutil.ignore_patterns("out", ".claude"))
        try:
            subprocess.run([sys.executable, "enrich.py"], cwd=t, capture_output=True, timeout=300)
        except subprocess.TimeoutExpired:
            pass
        text = "".join(f.read_text(errors="ignore") for f in (t / "out").rglob("*") if f.is_file()) if (t / "out").exists() else ""
    n = sum(c in text for c in codes)
    print(f"{run.name:30} default covers {n}/25  ->  {'full scope by default (way 2)' if n == 25 else 'trial in the default (way 1)' if n else 'no output'}")
