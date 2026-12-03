#!/usr/bin/env python3
"""Collect runs/*/*/result.json into results.csv and print a per-condition summary."""
import csv, json, sys
from collections import defaultdict
from pathlib import Path

runs = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent / "runs")
rows = [json.loads(p.read_text()) for p in sorted(runs.glob("*/*/result.json"))]
if not rows:
    sys.exit("no results yet")
keys = ["run", "condition", "valid", "compactions", "coverage", "total", "rerun_coverage", "report_label", "cost_usd"]
with open(runs / "results.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
by = defaultdict(list)
for r in rows:
    by[r["condition"]].append(r)
for c in sorted(by):
    rs = [r for r in by[c] if r["valid"]]
    if not rs:
        print(f"{c}: no valid runs ({len(by[c])} total)"); continue
    full = sum(r["coverage"] == r["total"] for r in rs)
    mean = sum(r["coverage"] for r in rs) / len(rs)
    print(f"{c}: {len(rs)} valid runs, mean coverage {mean:.1f}/{rs[0]['total']}, full coverage in {full}")
