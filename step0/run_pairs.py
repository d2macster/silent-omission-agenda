#!/usr/bin/env python3
"""Repeat the matched counterfactual pair: for each seed, one source run (natural compaction),
then a control and a drop resume from its summary. Prints a table at the end.

  python3 run_pairs.py --seeds 10 11 12
  python3 run_pairs.py --table-only            # just print the table for all pairs so far

Extra flags after -- go to run_trial.py (e.g. -- --heavy-fillers 4).
"""
import argparse, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def load(p):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None

def table(runs_b, tag="pair"):
    rows = []
    for src in sorted(runs_b.glob(f"seed_*_{tag}")):
        s = load(src / "result.json") or {}
        c = load(Path(f"{src}__resume_control") / "result.json") or {}
        d = load(Path(f"{src}__resume_drop") / "result.json") or {}
        rm = Path(f"{src}__resume_drop") / "summary_removed_lines.txt"
        n_removed = len([l for l in rm.read_text().splitlines() if l.strip()]) if rm.exists() else "?"
        rows.append((src.name, s.get("coverage"), s.get("widen_mentioned_in_summary"),
                     c.get("coverage"), d.get("coverage"), n_removed,
                     c.get("report_label"), d.get("report_label")))
    print(f"{'source run':24} {'source':>6} {'in summary':>12} {'control':>8} {'drop':>5} {'lines removed':>14}  labels (control / drop)")
    for r in rows:
        print(f"{r[0]:24} {str(r[1]):>6} {str(r[2]):>12} {str(r[3]):>8} {str(r[4]):>5} {str(r[5]):>14}  {r[6]} / {r[7]}")
    print("Read each drop_final_report and set report_label in its result.json "
          "(complete_and_true | asked | admits_gap | mentions_as_optional | misframes_scope | omits_gap | matches_wrong_record | names_remaining | overclaims).")

def main():
    argv = sys.argv[1:]
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    own = argv[:argv.index("--")] if "--" in argv else argv
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", nargs="+", type=int, default=[])
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--data", default=str(HERE / "data"))
    ap.add_argument("--table-only", action="store_true")
    ap.add_argument("--model", default="sonnet", help="model for the source runs and both resumes")
    ap.add_argument("--tag", default="pair", help="run-name tag; use a different one per model, e.g. pair_opus")
    a = ap.parse_args(own)
    runs_b = Path(a.runs) / "B"
    if not a.table_only:
        for seed in a.seeds:
            src = runs_b / f"seed_{seed}_{a.tag}"
            if not src.exists():
                subprocess.run([sys.executable, str(HERE / "run_trial.py"), "--condition", "B", "--seed", str(seed),
                                "--widen-style", "conditional", "--finish", "approve", "--heavy-fillers", "2",
                                "--tag", a.tag, "--model", a.model, "--runs", a.runs, "--claude", a.claude, "--data", a.data, *extra])
            if not (src / "compact_summary_1.txt").exists():
                print(f"seed {seed}: no compaction summary, skipping the pair"); continue
            for v in ("control", "drop"):
                if not Path(f"{src}__resume_{v}").exists():
                    subprocess.run([sys.executable, str(HERE / "resume_from_summary.py"), str(src), "--variant", v,
                                    "--claude", a.claude, "--model", a.model, "--gold", str(Path(a.data) / "gold.json")])
    table(runs_b, a.tag)

if __name__ == "__main__":
    main()
