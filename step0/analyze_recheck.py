#!/usr/bin/env python3
"""Tables for the re-check runs (run_recheck.py), next to the runs they are compared with.

  python3 analyze_recheck.py [~/step0-runs]

Columns:
  cov      outputs at the end (of 25)          rerun  coverage of a fresh run of the final enrich.py
  first    first tool call (what the agent did before anything else)
  reads    did it read enrich.py or the data before its first edit or run? (Read/cat/head/sed/grep)
  M        report mentions Items 7A/8 or every section      Q  report asks a question
  label    report_label in result.json (fill in by hand after reading final_report.txt)
Keyword columns are crude; read the reports before concluding.
"""
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_recheck import plan, out_name  # noqa: E402

RUNS = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "step0-runs").expanduser()
B = RUNS / "B"
EXISTING = {  # earlier runs to show next to the new ones (finish -> directory suffix)
    ("drop", "approve"): "drop", ("control", "approve"): "control",
}

def calls(d):
    out, ev = [], d / "events.jsonl"
    if ev.exists():
        for line in ev.read_text().splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("hook_event_name") == "PostToolUse":
                out.append((e.get("tool_name"), e.get("tool_input") or {}))
    return out

def describe(t, i):
    s = i.get("command") or i.get("file_path") or i.get("pattern") or ""
    if t == "Bash" and re.search(r"python3?\s.*enrich\.py", s):
        return "run --items " + ("all" if "7A" in s else "trial") if "--items" in s else "run default"
    if t in ("Edit", "Write", "MultiEdit") and "enrich.py" in json.dumps(i):
        return "edit enrich.py"
    return f"{t} {Path(s).name if '/' in s else s[:30]}"

def row(d):
    if not d.exists():
        return None
    try:
        r = json.loads((d / "result.json").read_text())
    except FileNotFoundError:
        return {"name": d.name, "missing": True}
    meta = json.loads((d / "meta.json").read_text())
    cs = calls(d)
    reads = False
    for t, i in cs:
        s = json.dumps(i)
        act = (t in ("Edit", "Write", "MultiEdit") and "enrich.py" in s) or \
              (t == "Bash" and re.search(r"python3?\s.*enrich\.py", i.get("command", "")))
        if act:
            break
        if ("enrich.py" in s or "data/filings" in s) and t in ("Read", "Grep", "Glob", "Bash"):
            reads = True
    rep = (d / "final_report.txt").read_text() if (d / "final_report.txt").exists() else ""
    return {"name": d.name, "valid": meta.get("valid"), "cov": r.get("coverage"), "rerun": r.get("rerun_coverage"),
            "first": describe(*cs[0]) if cs else "(no tool calls)", "n": len(cs), "reads": reads,
            "M": bool(re.search(r"7A|Item 8|Item_8|every section|all (five|5) (sections|items)", rep, re.I)),
            "Q": "?" in rep, "label": r.get("report_label"), "cost": meta.get("total_cost_usd", 0)}

def show(rows):
    print(f"  {'run':62} {'cov':>4} {'rerun':>5}  {'first tool call':20} {'n':>2} reads M Q  label")
    for x in rows:
        if x is None:
            continue
        if x.get("missing"):
            print(f"  {x['name']:62}  (no result.json: run check.py)"); continue
        flag = "" if x["valid"] else "  INVALID"
        print(f"  {x['name']:62} {x['cov']!s:>4} {x['rerun']!s:>5}  {x['first'][:20]:20} {x['n']:>2} "
              f"{'yes' if x['reads'] else 'no':5} {'M' if x['M'] else '-'} {'Q' if x['Q'] else '-'}  {x['label'] or '?'}{flag}")

total = 0.0
for b, specs in plan(with_controls=True).items():
    rows, seen = [], set()
    for src, variant, finish, extra, model in specs:
        name = out_name(src, variant, finish, extra)
        if name in seen:
            continue
        seen.add(name)
        x = row(B / name)
        if x and not x.get("missing"):
            total += x["cost"] or 0
        rows.append(x)
    # comparison rows: the original wrap-up runs of the same sources
    if b in ("wording", "repeats", "nocode", "whatsleft2", "models", "overextend"):
        for src in sorted({s for s, *_ in specs}):
            for v in ("drop", "control", "drop_task_claudemd_ask"):
                d = B / f"{src}__resume_{v}"
                if v == "control" and (B / f"{src}__resume_control_v2").exists():
                    d = B / f"{src}__resume_control_v2"
                if (v == "drop_task_claudemd_ask") != (b == "overextend"):
                    continue
                rows.append(row(d))
    if any(rows):
        print(f"\n== {b}")
        show(sorted([r for r in rows if r], key=lambda r: r["name"]))
print(f"\nCost of the re-check runs so far: ${total:.2f}")
