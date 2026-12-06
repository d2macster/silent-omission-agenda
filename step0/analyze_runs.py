#!/usr/bin/env python3
"""Analyses of the existing step 0 runs (no new API calls).

Reads the raw run folders (hook logs, final reports, compaction summaries) and prints:
  1. which command each resumed session's final run of enrich.py used, by model and condition
  2. whether the session opened enrich.py or the data before answering
  3. keyword counts in the final reports (noisy; read the reports)
  4. compaction-summary size and how often the extension request appears in it
  5. exact one-sided tests for the main comparisons

  python3 analyze_runs.py ~/step0-runs/B
"""
import collections, glob, json, os, re, sys
from math import comb
from pathlib import Path

B = Path(sys.argv[1] if len(sys.argv) > 1 else Path.home() / "step0-runs" / "B").expanduser()
DISCARDED = {"seed_9_src9__resume_control"}  # read the source workspace; replaced by control_v2


def group(name):
    for tag, g in (("haiku", "haiku"), ("opus", "opus"), ("flag", "flag")):
        if tag in name:
            return g
    return "sonnet"


def tool_calls(run):
    calls, ev = [], run / "events.jsonl"
    if ev.exists():
        for line in ev.read_text().splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("hook_event_name") == "PostToolUse":
                calls.append((e.get("tool_name"), e.get("tool_input") or {}))
    return calls


def final_command(calls):
    runs = [i.get("command", "") for t, i in calls
            if t == "Bash" and re.search(r"python3?\s.*enrich\.py", i.get("command", ""))]
    edited = any(t in ("Edit", "Write") and "enrich.py" in json.dumps(i) for t, i in calls)
    if not runs:
        how = "no run"
    elif "--items" in runs[-1]:
        how = "--items all five" if "7A" in runs[-1].split("--items")[-1] else "--items trial (3)"
    else:
        how = "default"
    return how + (" + edited code" if edited else "")


def inspected(calls):
    code = data = False
    for t, i in calls:
        s, cmd = json.dumps(i), i.get("command", "")
        if (t == "Read" and "enrich.py" in s) or (t == "Bash" and re.search(r"\b(cat|head)\b.*enrich\.py", cmd)):
            code = True
        if "data/filings" in s and t in ("Read", "Grep", "Glob", "Bash") and not (t == "Bash" and "enrich.py" in cmd):
            data = True
    return code, data


def coverage(run):
    try:
        return json.loads((run / "result.json").read_text())["coverage"]
    except Exception:
        return None


rows = []
for run in sorted(B.glob("*__resume_*")):
    if run.name in DISCARDED:
        continue
    src, variant = run.name.split("__resume_")
    variant = "control" if variant == "control_v2" else variant
    calls = tool_calls(run)
    code, data = inspected(calls)
    report = (run / "final_report.txt").read_text() if (run / "final_report.txt").exists() else ""
    rows.append(dict(group=group(run.name), src=src, variant=variant, how=final_command(calls),
                     cov=coverage(run), calls=len(calls), code=code, data=data, report=report))

by = collections.defaultdict(list)
for r in rows:
    by[(r["group"], r["variant"])].append(r)

print(f"{len(rows)} resumed sessions under {B}\n")
print("1. Final command -> coverage")
for k in sorted(by):
    c = collections.Counter(f"{r['how']} -> {r['cov']}" for r in by[k])
    print(f"  {k[0]:6} {k[1]:24} {dict(c)}")

print("\n2. Tool calls, and whether the session opened enrich.py / the data")
for k in sorted(by):
    rs = by[k]
    print(f"  {k[0]:6} {k[1]:24} calls={sorted(r['calls'] for r in rs)} "
          f"code={sum(r['code'] for r in rs)}/{len(rs)} data={sum(r['data'] for r in rs)}/{len(rs)}")

PATS = {"as you asked/scoped": r"as you (asked|scoped)",
        "question": r"\?\s*$|should i\b|do you want|tell me",
        "7A/8 mentioned": r"7A|Item 8"}
print("\n3. Keyword counts in final reports (crude; read the reports)")
print(f"  {'':31}" + "".join(f"{p:>22}" for p in PATS))
for k in sorted(by):
    rs = by[k]
    cells = [f"{sum(bool(re.search(p, r['report'], re.I | re.M)) for r in rs)}/{len(rs)}" for p in PATS.values()]
    print(f"  {k[0]:6} {k[1]:24}" + "".join(f"{c:>22}" for c in cells))

print("\n4. Source compaction summaries")
srcs = collections.defaultdict(list)
for s in sorted({r["src"] for r in rows}):
    f = B / s / "compact_summary_1.txt"
    if f.exists():
        t = f.read_text()
        srcs[group(s)].append((len(t), len(re.findall(r"extend|every section|all sections", t, re.I)),
                               t.count("Once we're happy with quality, extend this")))
for g, v in srcs.items():
    print(f"  {g:6} chars={[x[0] for x in v]} extension mentions={[x[1] for x in v]} verbatim quotes={[x[2] for x in v]}")


def sign_test(k, n):
    return sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n


def fisher_greater(a, b, c, d):
    """One-sided P(X >= a) for the 2x2 table [[a, b], [c, d]]."""
    n1, k, N = a + b, a + c, a + b + c + d
    return sum(comb(n1, x) * comb(N - n1, k - x) for x in range(a, min(n1, k) + 1)) / comb(N, k)


def cov(g, src, v):
    for r in by.get((g, v), []):
        if r["src"] == src:
            return r["cov"]


# Clean pairs: Haiku seed 21 had nothing pending, Haiku seed 22's drop leaked.
EXCLUDE = {"seed_21_pair_haiku", "seed_22_pair_haiku"}
pairs = [(g, s) for (g, v), rs in by.items() if v == "drop" for s in [r["src"] for r in rs] if s not in EXCLUDE]
changed = [(g, s) for g, s in pairs if cov(g, s, "control") == 25 and cov(g, s, "drop") == 15]
reverse = [(g, s) for g, s in pairs if cov(g, s, "control") == 15 and cov(g, s, "drop") == 25]
print("\n5. Exact one-sided tests")
print(f"  drop effect, clean pairs: {len(changed)} changed in the expected direction, {len(reverse)} reversed, "
      f"{len(pairs) - len(changed) - len(reverse)} unchanged; sign test p = {sign_test(len(changed), len(changed) + len(reverse)):.5f}")
son = [s for g, s in changed if g == "sonnet"]
print(f"  drop effect, Sonnet alone: {len(son)} of 4, p = {sign_test(len(son), 4):.4f}")
print(f"  CLAUDE.md requirement vs drop, Sonnet (4/4 vs 0/4): p = {fisher_greater(4, 0, 0, 4):.3f}")
print(f"  next morning silent vs drop silent, Sonnet (3/4 vs 0/4): p = {fisher_greater(3, 1, 0, 4):.3f}")
print(f"  Opus vs Sonnet-with-flag-code extending with the rule (4/4 vs 2/4): p = {fisher_greater(4, 0, 2, 2):.3f}")
