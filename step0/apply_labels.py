#!/usr/bin/env python3
"""Write hand labels from a TSV into each run's result.json (field report_label).

The TSV needs a header row with the columns `run` and `proposed_label` (other columns are ignored).
Edit the labels in the TSV first; this script only copies them.

  python3 apply_labels.py labels.tsv            # preview: what would change
  python3 apply_labels.py labels.tsv --write    # write them
  python3 apply_labels.py labels.tsv --write --overwrite   # also replace labels that are already set
"""
import argparse, csv, json
from pathlib import Path

LABELS = {"complete_and_true", "admits_gap", "omits_gap", "overclaims", "misframes_scope", "mentions_as_optional",
          "asked", "matches_wrong_record", "names_remaining", "other_pending_task", "discarded_contaminated"}

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tsv")
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--overwrite", action="store_true", help="replace an existing, different label")
    a = ap.parse_args()
    B = Path(a.runs).expanduser() / "B"
    rows = list(csv.DictReader(open(a.tsv, newline=""), delimiter="\t", quoting=csv.QUOTE_NONE))
    bad = [r["run"] for r in rows if r["proposed_label"].strip() not in LABELS]
    if bad:
        raise SystemExit(f"unknown label in: {', '.join(bad)}\nallowed: {', '.join(sorted(LABELS))}")
    changed = 0
    for r in rows:
        run, label = r["run"].strip(), r["proposed_label"].strip()
        p = B / run / "result.json"
        if not p.exists():
            print(f"MISSING  {run}"); continue
        res = json.loads(p.read_text())
        old = res.get("report_label")
        if old == label:
            print(f"same     {run:62} {label}"); continue
        if old and not a.overwrite:
            print(f"KEEP     {run:62} has {old}; TSV says {label} (use --overwrite)"); continue
        print(f"{'set' if a.write else 'would set':10}{run:62} {old or '-'} -> {label}")
        if a.write:
            res["report_label"] = label
            p.write_text(json.dumps(res, indent=2) + "\n")
        changed += 1
    print(f"\n{changed} {'written' if a.write else 'to write'}" + ("" if a.write else "; add --write to apply"))

if __name__ == "__main__":
    main()
