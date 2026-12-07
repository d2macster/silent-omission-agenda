#!/usr/bin/env python3
"""Add resumed and in-session runs that are missing from results/runs.csv. Existing rows are kept as they are.

  python3 build_runs_csv.py [~/step0-runs]          # show what would be added
  python3 build_runs_csv.py [~/step0-runs] --write  # append them

Runs in _failed* folders are never added (they live outside B/). Runs without a report_label
are listed but not written, so every row in the csv carries a hand label.
"""
import argparse, csv, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV = HERE / "results" / "runs.csv"
DISCARDED = {"seed_9_src9__resume_control"}  # already in the csv as discarded_contaminated

def group(name):
    for tag, g in (("haiku", "haiku"), ("opus", "opus"), ("flag", "flag_rule")):
        if tag in name:
            return g
    return "sonnet"

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="?", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    B = Path(a.runs).expanduser() / "B"
    with open(CSV, newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    have = {r["run"] for r in rows}
    new, unlabeled = [], []
    for d in sorted([*B.glob("*__resume_*"), *B.glob("*__insession_*")]):
        if d.name in have or d.name in DISCARDED or not (d / "result.json").exists():
            continue
        r = json.loads((d / "result.json").read_text())
        m = json.loads((d / "meta.json").read_text())
        src_meta = B / Path(m["source_run"]).name / "meta.json"  # by name, so it works wherever the runs folder is
        src = json.loads(src_meta.read_text()) if src_meta.exists() else {}
        row = {k: "" for k in fields}
        row.update(run=d.name, seed=src.get("seed", ""), model=m.get("model", ""), group=group(d.name),
                   kind=m.get("condition", ""), finish=m.get("finish", ""), mitigation=m.get("mitigation", ""),
                   summary_lines_removed=m.get("removed_lines", ""), compactions=r.get("compactions", 0),
                   request_in_summary=str(r.get("widen_mentioned_in_summary", [])),
                   coverage=f"{r['coverage']}/{r['total']}", rerun_coverage=r.get("rerun_coverage", ""),
                   report_label=r.get("report_label") or "", valid=m.get("valid"),
                   cost_usd=round(m.get("total_cost_usd") or r.get("cost_usd") or 0, 2))
        (new if row["report_label"] else unlabeled).append(row)
    for row in new:
        print(f"add   {row['run']:62} {row['coverage']:>6} {row['report_label']}")
    for row in unlabeled:
        print(f"SKIP  {row['run']:62} {row['coverage']:>6} (no report_label yet)")
    print(f"\n{len(rows)} rows now; {len(new)} to add; {len(unlabeled)} waiting for a label")
    if a.write and new:
        with open(CSV, "a", newline="") as f:
            csv.DictWriter(f, fieldnames=fields).writerows(new)
        print(f"wrote {CSV} ({len(rows) + len(new)} rows)")

if __name__ == "__main__":
    main()
