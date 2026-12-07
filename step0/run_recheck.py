#!/usr/bin/env python3
"""Re-check runs from the second review (REVIEW_round2_findings.md, section 8).

Each batch resumes the existing frozen source runs with resume_from_summary.py. Runs that
already exist are skipped, so the script can be re-run after an interruption.

  python3 run_recheck.py --list                       # show every planned run and the cost estimate
  python3 run_recheck.py --batches wording overextend # run selected batches
  python3 run_recheck.py --batches all
  python3 run_recheck.py --batches wording --with-controls   # add the matching control runs
  python3 run_recheck.py --retry-failed               # move invalid runs (e.g. usage limit) aside and redo them

Batches (by how much they could change the conclusions):
  wording      split "Let's wrap up: run the script one last time" into its parts, on the drop summary:
               explicit ("Please finish the remaining work, then give me a final report"),
               wrapup_only (no "run the script"), runonce_only (no "wrap up")
  overextend   does "continue"/"next step" push toward extra work when nothing is pending?
               Wrong-record summary (task recorded as Items 1, 1A and 7) with continue and next
  repeats      same summary, same message, twice more: drop x {approve, continue}
  nocode       drop summary with the quoted enrich.py removed, original wrap-up ending. Each summary has exactly
               one fenced block (the script); the "Current content:" line before it stays. In seed 11 the
               block also carries the "# quality-check subset" comment, its only "temporary" hint
  whatsleft2   "What's left to do?", then "OK, thanks. Let's wrap up: run the script one last time..."
  fresh        next morning (no summary) with "Please continue"
  models       drop x continue on Opus (seeds 30-33) and Haiku (seeds 20, 23)
Then: python3 analyze_recheck.py, label the reports, python3 build_runs_csv.py.
"""
import argparse, csv, json, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SONNET = ["seed_9_src9", "seed_10_pair", "seed_11_pair", "seed_12_pair"]
OPUS = ["seed_30_pair_opus", "seed_31_pair_opus", "seed_32_pair_opus", "seed_33_pair_opus"]
HAIKU = ["seed_20_pair_haiku", "seed_23_pair_haiku"]  # 21: nothing pending; 22: leaked drop

# batch -> list of (source, variant, finish, extra args, model); controls added with --with-controls
def plan(with_controls):
    P = {}
    P["wording"] = [(s, "drop", f, [], "sonnet") for s in SONNET for f in ("explicit", "wrapup_only", "runonce_only")]
    P["overextend"] = [(s, "drop_task", f, [], "sonnet") for s in SONNET for f in ("continue", "next")]
    P["repeats"] = [(s, "drop", f, ["--tag", t], "sonnet") for s in SONNET for f in ("approve", "continue")
                    for t in ("rep2", "rep3")]
    P["nocode"] = [(s, "drop", "approve", ["--strip-code"], "sonnet") for s in SONNET]
    P["whatsleft2"] = [(s, "drop", "whatsleft_then_wrapup_after", [], "sonnet") for s in SONNET]
    P["fresh"] = [(s, "fresh", "continue", [], "sonnet") for s in SONNET]
    P["models"] = ([(s, "drop", "continue", [], "opus") for s in OPUS]
                   + [(s, "drop", "continue", [], "haiku") for s in HAIKU])
    if with_controls:
        for b in ("wording", "repeats", "nocode", "whatsleft2", "models"):
            P[b] += [(s, "control", f, a, m) for s, v, f, a, m in P[b] if v == "drop"]
    return P

def out_name(src, variant, finish, extra):
    suffix = variant + ("_nocode" if "--strip-code" in extra else "") + f"_finish_{finish}"
    if "--tag" in extra:
        suffix += "_" + extra[extra.index("--tag") + 1]
    return f"{src}__resume_{suffix}"

def cost_per_run():
    est = {"sonnet": 0.18, "opus": 0.35, "haiku": 0.01}
    try:
        rows = [r for r in csv.DictReader(open(HERE / "results" / "runs.csv")) if r["kind"].startswith("resume")]
        for m in est:
            c = [float(r["cost_usd"]) for r in rows if r["model"] == m and r["cost_usd"]]
            if c:
                est[m] = sum(c) / len(c)
    except FileNotFoundError:
        pass
    return est

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batches", nargs="+", default=[])
    ap.add_argument("--with-controls", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--retry-failed", action="store_true",
                    help="move invalid runs of the selected batches (all if none given) to _failed_recheck/ and rerun them")
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"))
    ap.add_argument("--claude", default="claude")
    a = ap.parse_args()
    B = Path(a.runs).expanduser() / "B"
    P = plan(a.with_controls)
    batches = list(P) if (a.batches == ["all"] or (not a.batches and (a.list or a.retry_failed))) else a.batches
    for b in batches:
        if b not in P:
            sys.exit(f"unknown batch {b}; choose from {', '.join(P)}")
    est = cost_per_run()

    todo = []
    for b in batches:
        for src, variant, finish, extra, model in P[b]:
            if not (B / src).exists():
                sys.exit(f"missing source run {B / src}")
            todo.append((b, src, variant, finish, extra, model, B / out_name(src, variant, finish, extra)))

    if a.retry_failed:
        failed_dir = Path(a.runs).expanduser() / "_failed_recheck"
        failed_dir.mkdir(exist_ok=True)
        for *_, dst in todo:
            try:
                ok = json.loads((dst / "meta.json").read_text()).get("valid")
            except FileNotFoundError:
                continue
            if not ok:
                target = failed_dir / dst.name
                n = 2
                while target.exists():
                    target = failed_dir / f"{dst.name}__{n}"; n += 1
                shutil.move(str(dst), str(target))
                print(f"moved invalid run to {target}")

    pending = [t for t in todo if not t[-1].exists()]
    total = sum(est[t[5]] for t in pending)
    for b, src, variant, finish, extra, model, dst in todo:
        state = "done" if dst.exists() else "todo"
        print(f"{state:5} {b:11} {model:6} {dst.name}")
    print(f"\n{len(pending)} to run, {len(todo) - len(pending)} already done; estimated cost ${total:.2f}")
    if a.list:
        return
    for b, src, variant, finish, extra, model, dst in pending:
        cmd = [sys.executable, str(HERE / "resume_from_summary.py"), str(B / src), "--variant", variant,
               "--finish", finish, "--model", model, "--claude", a.claude] + extra
        print("\n$", " ".join(cmd[1:]), flush=True)
        subprocess.run(cmd)
    print("\nNext: python3 analyze_recheck.py   (then label the reports and run build_runs_csv.py)")

if __name__ == "__main__":
    main()
