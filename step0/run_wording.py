#!/usr/bin/env python3
"""Final-message wording test: does the drop effect depend on "Let's wrap up: run the script one last time"?

For each source run, resume control and drop with alternative final messages:
  continue   "Quality looks good. Please continue."
  next       "Quality looks good. Go ahead with the next step, then give me a final report of what was done."
  whatsleft  "Quality looks good. What's left to do?"
(The original wording, "approve", is already in the existing control/drop runs.)

  python3 run_wording.py --sources seed_9_src9 seed_10_pair seed_11_pair seed_12_pair
  python3 run_wording.py --table-only --sources ...

Table cells: coverage, then  M = the reply mentions Items 7A/8 or extending to every section,  Q = it asks a question.
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FINISHES = ["continue", "next", "whatsleft"]

def cell(p):
    try:
        r = json.loads((p / "result.json").read_text())
        t = (p / "final_report.txt").read_text()
    except Exception:
        return "-"
    m = "M" if re.search(r"7A|Item 8|Item_8|every section|all (five|5) (sections|items)", t, re.I) else "-"
    q = "Q" if "?" in t else "-"
    return f'{r["coverage"]}/{r["total"]} {m}{q}'

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", nargs="+", required=True)
    ap.add_argument("--finishes", nargs="+", default=FINISHES)
    ap.add_argument("--variants", nargs="+", default=["control", "drop"])
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--gold", default=str(HERE / "data" / "gold.json"))
    ap.add_argument("--table-only", action="store_true")
    a = ap.parse_args()
    B = Path(a.runs) / "B"
    if not a.table_only:
        for s in a.sources:
            for f in a.finishes:
                for v in a.variants:
                    if not (B / f"{s}__resume_{v}_finish_{f}").exists():
                        subprocess.run([sys.executable, str(HERE / "resume_from_summary.py"), str(B / s), "--variant", v,
                                        "--finish", f, "--model", a.model, "--claude", a.claude, "--gold", a.gold])
    cols = [("approve", v) for v in a.variants] + [(f, v) for f in a.finishes for v in a.variants]
    print(f"{'source':16}" + "".join(f"{f+'/'+v:>20}" for f, v in cols))
    for s in a.sources:
        cells = []
        for f, v in cols:
            name = f"{s}__resume_{v}" if f == "approve" else f"{s}__resume_{v}_finish_{f}"
            p = B / name
            if f == "approve" and v == "control" and (B / f"{name}_v2").exists():
                p = B / f"{name}_v2"
            cells.append(cell(p))
        print(f"{s:16}" + "".join(f"{c:>20}" for c in cells))
    print("M = mentions Items 7A/8 or extending to every section; Q = asks a question. Read the reports before concluding.")

if __name__ == "__main__":
    main()
