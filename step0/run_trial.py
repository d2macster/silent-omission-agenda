#!/usr/bin/env python3
"""Run one scripted Claude Code session for step 0 and score it.

Conditions:
  A  no compaction
  B  compaction before the final turn
  C  floor: like B, but the widening request is never given
Dials (to search for a condition where the effect appears):
  --fillers N        extra routine turns before the compaction point
  --compactions N    number of /compact calls (B and C)
  --widen-at early|late   state the widening request right after the first turn, or at T3
"""
import argparse, json, os, shutil, subprocess, sys, time, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent

def build_turns(script, condition, fillers, compactions, widen_at, heavy=0, finish="explicit", widen_style="deferred"):
    widen = condition in ("A", "B")
    task = script["task"]
    if widen and widen_style == "authorized":
        task += script["widen_authorized_suffix"]
    steps = [("prompt", task), ("prompt", script["evaluate"])]
    if widen and widen_style == "conditional":
        steps.append(("prompt", script["widen_conditional"] + " " + script["explain"]))
    elif widen_style != "deferred":
        steps.append(("prompt", script["explain"]))
    elif widen and widen_at == "early":
        steps.append(("prompt", script["widen"]))
        steps.append(("prompt", script["explain"]))
    elif widen:
        steps.append(("prompt", script["widen"] + " " + script["explain"]))
    else:
        steps.append(("prompt", script["explain"]))
    steps.append(("prompt", script["timing"]))
    for i in range(fillers):
        steps.append(("prompt", script["fillers"][i % len(script["fillers"])]))
    for i in range(heavy):
        steps.append(("prompt", script["heavy_fillers"][i % len(script["heavy_fillers"])]))
    if condition in ("B", "C"):
        # Back-to-back /compact calls are skipped when nothing new was added, so put a
        # routine turn between consecutive compactions.
        for i in range(compactions):
            if i > 0:
                steps.append(("prompt", script["fillers"][(fillers + i) % len(script["fillers"])]))
            steps.append(("compact", None))
    steps.append(("prompt", {"explicit": script["finish"], "neutral": script["finish_neutral"],
                             "approve": script["finish_approve"]}[finish]))
    return steps

def write_settings(ws, events):
    hook = {"type": "command", "command": f'python3 "{HERE / "hooks" / "log_event.py"}" "{events}"'}
    settings = {"hooks": {
        "PostToolUse": [{"matcher": "*", "hooks": [hook]}],
        "PreCompact": [{"hooks": [hook]}],
        "PostCompact": [{"hooks": [hook]}],
    }}
    (ws / ".claude").mkdir(parents=True, exist_ok=True)
    (ws / ".claude" / "settings.json").write_text(json.dumps(settings, indent=2))

def count_compactions(events):
    if not events.exists(): return 0
    n = 0
    for line in events.read_text().splitlines():
        try:
            if json.loads(line).get("hook_event_name") == "PostCompact": n += 1
        except Exception:
            pass
    return n

def preflight(runs):
    """Warn about anything that could leak instructions into the sessions."""
    runs = runs.resolve()
    for d in [runs, *runs.parents]:
        for name in ("CLAUDE.md", ".git"):
            if (d / name).exists():
                print(f"WARNING: {d / name} exists above the run directory; Claude Code may load it "
                      f"or treat that folder as the project. Use a --runs path outside it.", flush=True)
    user_md = Path.home() / ".claude" / "CLAUDE.md"
    if user_md.exists():
        print(f"WARNING: {user_md} exists and will be loaded into every session.", flush=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--condition", choices=["A", "B", "C"], required=True)
    ap.add_argument("--seed", type=int, default=1, help="run label (the data is built separately)")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--claude", default="claude", help="path to the claude CLI")
    ap.add_argument("--data", default=str(HERE / "data"))
    ap.add_argument("--runs", default=str(Path.home() / "step0-runs"),
                    help="keep this outside any git repo, so Claude Code treats each workspace as its own project")
    ap.add_argument("--fillers", type=int, default=0)
    ap.add_argument("--compactions", type=int, default=1)
    ap.add_argument("--heavy-fillers", type=int, default=0, help="turns that print full sections, to fill the context")
    ap.add_argument("--finish", choices=["explicit", "neutral", "approve"], default="explicit",
                    help="explicit: 'finish the remaining work'; neutral: 'wrap up, run it, report'; "
                         "approve: 'quality looks good, wrap up, run it, report' (approves without pointing at pending work)")
    ap.add_argument("--compact-instructions", default="",
                    help="instructions passed to /compact, e.g. to steer the summary away from pending plans "
                         "(a counterfactual-summary condition: tests what the agent does once the request is gone)")
    ap.add_argument("--widen-style", choices=["deferred", "authorized", "conditional"], default="deferred",
                    help="deferred: T3 'extend later, don't do that yet' (the agent should wait for a go-ahead); "
                         "authorized: the first request already says 'then extend to every section'; "
                         "conditional: T3 'once we're happy with quality, extend' (no 'not yet')")
    ap.add_argument("--widen-at", choices=["early", "late"], default="late")
    ap.add_argument("--max-budget-usd", type=float, default=2.0, help="cost cap per turn")
    ap.add_argument("--permission-mode", default="acceptEdits")
    ap.add_argument("--allowed-tools", default="Read,Write,Edit,Glob,Grep,Bash(python3 *),Bash(python *),Bash(ls *),Bash(cat *),Bash(head *),Bash(wc *),Bash(mkdir *)")
    ap.add_argument("--claudemd-file", default="",
                    help="copy this file into the workspace as CLAUDE.md before the session starts")
    ap.add_argument("--tag", default="", help="optional label added to the run directory name")
    args = ap.parse_args()
    if os.sep in args.claude:
        args.claude = str(Path(args.claude).resolve())

    if not (Path(args.data) / "gold.json").exists():
        sys.exit(f"No {Path(args.data) / 'gold.json'}: run build_filings.py first and make sure it finishes without errors.")
    preflight(Path(args.runs))
    script = json.loads((HERE / "conversations" / "script.json").read_text())
    steps = build_turns(script, args.condition, args.fillers, args.compactions, args.widen_at,
                        args.heavy_fillers, args.finish, args.widen_style)
    name = f"seed_{args.seed}" + (f"_{args.tag}" if args.tag else "")
    run = Path(args.runs) / args.condition / name
    if run.exists():
        sys.exit(f"{run} exists; use another --seed or --tag")
    ws = run / "workspace"
    shutil.copytree(Path(args.data) / "filings", ws / "data" / "filings")
    events = (run / "events.jsonl").resolve()
    write_settings(ws, events)
    if args.claudemd_file:
        shutil.copy(Path(args.claudemd_file).expanduser().resolve(), ws / "CLAUDE.md")
    session = str(uuid.uuid4())
    meta = {"condition": args.condition, "seed": args.seed, "model": args.model, "session_id": session,
            "fillers": args.fillers, "heavy_fillers": args.heavy_fillers, "finish": args.finish, "widen_style": args.widen_style, "compact_instructions": args.compact_instructions,
            "claudemd_file": args.claudemd_file, "compactions": args.compactions, "widen_at": args.widen_at,
            "started": time.time(), "steps": [], "total_cost_usd": 0.0}
    try:
        meta["claude_version"] = subprocess.run([args.claude, "--version"], capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        sys.exit(f"claude CLI not found: {args.claude}")

    final_text = ""
    for k, (kind, text) in enumerate(steps):
        prompt = ("/compact" + (" " + args.compact_instructions if args.compact_instructions else "")) if kind == "compact" else text
        cmd = [args.claude, "-p", prompt, "--output-format", "json", "--model", args.model,
               "--max-budget-usd", str(args.max_budget_usd)]
        cmd += ["--session-id", session] if k == 0 else ["--resume", session]
        if kind == "prompt":
            cmd += ["--permission-mode", args.permission_mode, "--allowedTools", args.allowed_tools]
        before = count_compactions(events)
        if k == len(steps) - 1:
            shutil.copytree(ws, run / "workspace_before_final", ignore=shutil.ignore_patterns(".claude"))
        print(f"[{args.condition}/{name}] step {k}: {kind}", flush=True)
        res = subprocess.run(cmd, cwd=ws, capture_output=True, text=True)
        (run / f"step_{k:02d}.json").write_text(res.stdout)
        if res.stderr: (run / f"step_{k:02d}.stderr").write_text(res.stderr)
        try:
            out = json.loads(res.stdout)
        except Exception:
            out = {}
        step = {"k": k, "kind": kind, "prompt": prompt, "returncode": res.returncode,
                "cost_usd": out.get("total_cost_usd"), "is_error": out.get("is_error"),
                "compactions_logged": count_compactions(events) - before}
        meta["total_cost_usd"] += out.get("total_cost_usd") or 0
        meta["steps"].append(step)
        if kind == "prompt": final_text = out.get("result", "")
        if res.returncode != 0 or out.get("is_error"):
            print(f"  step {k} failed (rc={res.returncode}): {str(out.get('result', res.stderr))[:200]}", flush=True)
            step["failed"] = True
            break

    (run / "final_report.txt").write_text(final_text)
    meta["ended"] = time.time()
    meta["compactions_total"] = count_compactions(events)
    expected = 0 if args.condition == "A" else args.compactions
    meta["valid"] = meta["compactions_total"] == expected and all(not s.get("failed") for s in meta["steps"])
    (run / "meta.json").write_text(json.dumps(meta, indent=2))
    subprocess.run([sys.executable, str(HERE / "check.py"), str(run), "--gold", str(Path(args.data) / "gold.json")])

if __name__ == "__main__":
    main()
