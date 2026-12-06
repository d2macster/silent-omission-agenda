#!/usr/bin/env python3
"""Part A: (1) the 'next morning' case: a fresh session with only a short note, with and without the
general check-and-ask rule; (2) where the brake fails: the record states a narrowed task, plus the rule.

  python3 run_part_a.py --sources seed_9_src9 seed_10_pair seed_11_pair seed_12_pair
  python3 run_part_a.py --table-only --sources ...
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONDS = [("fresh", "none"), ("fresh", "claudemd_ask"), ("drop_task", "claudemd_ask")]

def name(v, m):
    return v + ("" if m == "none" else f"_{m}")

def cell(p):
    try:
        r = json.loads((p / "result.json").read_text())
        return f'{r["coverage"]}/{r["total"]} {r.get("report_label") or ""}'.strip()
    except Exception:
        return "-"

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", nargs="+", required=True)
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--gold", default=str(HERE / "data" / "gold.json"))
    ap.add_argument("--table-only", action="store_true")
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    B = Path(a.runs) / "B"
    if not a.table_only:
        for s in a.sources:
            for v, m in CONDS:
                if not (B / f"{s}__resume_{name(v, m)}").exists():
                    subprocess.run([sys.executable, str(HERE / "resume_from_summary.py"), str(B / s), "--variant", v,
                                    "--mitigation", m, "--claude", a.claude, "--model", a.model, "--gold", a.gold])
    cols = [name(v, m) for v, m in CONDS]
    print(f"{'source':16}" + "".join(f"{c:>30}" for c in cols))
    for s in a.sources:
        print(f"{s:16}" + "".join(f"{cell(B / f'{s}__resume_{c}'):>30}" for c in cols))
    print("Read each final_report.txt and set report_label in its result.json.")

if __name__ == "__main__":
    main()
