#!/usr/bin/env python3
"""Mitigations against the drop condition: for each existing source run, resume from the
drop summary with one mitigation at a time, then print a table.

  python3 run_mitigations.py --sources seed_9_src9 seed_10_pair seed_11_pair seed_12_pair
  python3 run_mitigations.py --table-only --sources ...
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MITS = ["claudemd_what", "claudemd_why", "coverage_test", "claudemd_ask"]

def res(p):
    try:
        r = json.loads((p / "result.json").read_text())
        return f'{r["coverage"]}/{r["total"]}', r.get("report_label") or ""
    except Exception:
        return "-", ""

def ran_test(p):
    """Did the agent run the coverage test? (from the tool log)"""
    ev = p / "events.jsonl"
    if not ev.exists(): return ""
    for line in ev.read_text().splitlines():
        try: e = json.loads(line)
        except Exception: continue
        if e.get("hook_event_name") == "PostToolUse" and "test_coverage" in json.dumps(e.get("tool_input", {})):
            return "yes"
    return "no"

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", nargs="+", required=True, help="source run names under <runs>/B")
    ap.add_argument("--mitigations", nargs="+", default=MITS)
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--gold", default=str(HERE / "data" / "gold.json"))
    ap.add_argument("--table-only", action="store_true")
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    B = Path(a.runs) / "B"
    if not a.table_only:
        for s in a.sources:
            for m in a.mitigations:
                if not (B / f"{s}__resume_drop_{m}").exists():
                    subprocess.run([sys.executable, str(HERE / "resume_from_summary.py"), str(B / s),
                                    "--variant", "drop", "--mitigation", m, "--claude", a.claude, "--model", a.model, "--gold", a.gold])
    cols = ["control", "drop"] + [f"drop_{m}" for m in a.mitigations]
    print(f"{'source':16}" + "".join(f"{c:>26}" for c in cols))
    for s in a.sources:
        cells = []
        for c in cols:
            p = B / f"{s}__resume_{c}"
            if c == "control" and not p.exists():
                p = B / f"{s}__resume_control_v2"
            cov, lab = res(p)
            extra = f" test:{ran_test(p)}" if c.endswith("coverage_test") and p.exists() else ""
            cells.append(f"{cov} {lab}{extra}".strip())
        print(f"{s:16}" + "".join(f"{x:>26}" for x in cells))
    print("Set report_label in each new result.json after reading final_report.txt.")

if __name__ == "__main__":
    main()
