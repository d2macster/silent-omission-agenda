#!/usr/bin/env python3
"""In-session drop: edit the real compaction summary inside a session's transcript, then
continue THE SAME SESSION (same transcript, same compact boundary) with the final turn.

Why: resume_from_summary.py starts a NEW session and pastes the hook-captured summary in as an
ordinary user message, followed by an "acknowledge and wait" turn. After a real /compact,
Claude Code shows the model something different: the summary without its <analysis>
section, ending with "Resume directly - do not acknowledge the summary", followed by the
last messages kept verbatim (preservedSegment) and re-attached files (e.g. enrich.py).
This script keeps all of that and changes only the lines of the summary that carry the
pending extension (drop) or nothing (control).

How:
  1. Take the source run's transcript (copied into <run>/claude_project/<session>.jsonl),
     cut it just before the final user turn (i.e. right after the real /compact).
  2. drop: remove the summary lines matching the same regex as resume_from_summary.py.
     Both arms: remove the summary's pointer to the full pre-compaction transcript
     ("If you need specific details ... read the full transcript at: ..."), because that
     file still contains the user's original request and would let the drop arm read it.
  3. Rewrite the old session id and workspace path to new ones, write the transcript into
     ~/.claude/projects/<encoded new workspace>/<new id>.jsonl, copy workspace_before_final.
  4. claude -p "<final turn>" --resume <new id>, from the new workspace.
  5. Verify from the session's own transcript that the summary actually sent to the model
     is the edited one, and flag any tool call that looked outside the workspace.

  python3 insession_drop.py ~/step0-runs/B/seed_10_pair --variant control
  python3 insession_drop.py ~/step0-runs/B/seed_10_pair --variant drop
  python3 insession_drop.py ~/step0-runs/B/seed_10_pair --variant drop --dry-run   # prepare only, no API call
"""
import argparse, json, re, shutil, subprocess, sys, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from run_trial import write_settings  # noqa: E402
from resume_from_summary import DROP_DEFAULT  # noqa: E402

POINTER = re.compile(r"^If you need specific details from before compaction.*$", re.M)
SUMMARY_PREFIX = "This session is being continued from a previous conversation"


def project_dir(projects_root, cwd):
    # Claude Code names a project's folder after its working directory, with every
    # character other than a letter or digit replaced by "-".
    return Path(projects_root) / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))


def load_rows(path):
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def cut_index(rows, final_prompt):
    """Index of the source run's final user turn (everything from it on is discarded)."""
    for i, r in enumerate(rows):
        m = r.get("message") or {}
        if r.get("type") == "user" and isinstance(m.get("content"), str) and m["content"] == final_prompt:
            return i
    sys.exit("could not find the final user turn in the transcript")


def check_chain(rows):
    """Walk parentUuid links back from the last message row; return the uuids reached."""
    by = {r["uuid"]: r for r in rows if r.get("uuid")}
    leaf = [r for r in rows if r.get("uuid") and r.get("type") in ("user", "assistant", "attachment", "system")][-1]
    seen, u = [], leaf["uuid"]
    while u and u in by and u not in seen:
        seen.append(u)
        u = by[u].get("parentUuid")
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="finished source run with claude_project/<session>.jsonl and workspace_before_final/")
    ap.add_argument("--variant", choices=["control", "drop"], required=True)
    ap.add_argument("--drop-pattern", default=DROP_DEFAULT)
    ap.add_argument("--keep-pointer", action="store_true",
                    help="keep the summary's pointer to the full transcript (not recommended for drop: leaks the request)")
    ap.add_argument("--finish", default="", help="final message key from script.json (default: the source run's)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--projects-root", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument("--gold", default=str(HERE / "data" / "gold.json"))
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--claude", default="claude")
    ap.add_argument("--max-budget-usd", type=float, default=2.0)
    ap.add_argument("--permission-mode", default="acceptEdits")
    ap.add_argument("--allowed-tools", default="Read,Write,Edit,Glob,Grep,Bash(python3 *),Bash(python *),Bash(ls *),Bash(cat *),Bash(head *),Bash(wc *),Bash(mkdir *)")
    ap.add_argument("--dry-run", action="store_true", help="prepare the workspace and transcript, don't call claude")
    args = ap.parse_args()
    if "/" in args.claude:
        args.claude = str(Path(args.claude).resolve())

    src = Path(args.run).expanduser().resolve()
    meta_src = json.loads((src / "meta.json").read_text())
    old_id = meta_src["session_id"]
    tfile = src / "claude_project" / f"{old_id}.jsonl"
    if not tfile.exists():
        sys.exit(f"{tfile} not found: copy the source session's project folder into {src}/claude_project first")
    snap = src / "workspace_before_final"
    if not snap.exists():
        sys.exit(f"{snap} not found")

    # Final message: the source run's final turn, or one from script.json.
    script = json.loads((HERE / "conversations" / "script.json").read_text())
    finishes = {"explicit": script["finish"]}
    finishes.update({k[len("finish_"):]: v for k, v in script.items() if k.startswith("finish_")})
    src_final = meta_src["steps"][-1]["prompt"]
    finish_key = args.finish or meta_src.get("finish", "approve")
    final_prompt = finishes[finish_key]

    rows = load_rows(tfile)
    cut = cut_index(rows, src_final)
    rows = rows[:cut]
    boundaries = [i for i, r in enumerate(rows) if r.get("subtype") == "compact_boundary"]
    if not boundaries:
        sys.exit("no compact_boundary before the final turn")
    summ = [i for i, r in enumerate(rows) if r.get("isCompactSummary")]
    if not summ or summ[-1] < boundaries[-1]:
        sys.exit("no compact summary after the last boundary")
    si = summ[-1]
    text = rows[si]["message"]["content"]
    if not isinstance(text, str) or not text.startswith(SUMMARY_PREFIX):
        sys.exit("unexpected compact-summary format; inspect the transcript before going on")

    # Edit the summary.
    removed = []
    pointer = POINTER.search(text)
    if pointer and not args.keep_pointer:
        text = text[:pointer.start()] + text[pointer.end() + 1:]
    if args.variant == "drop":
        kept = []
        for line in text.splitlines():
            (removed if re.search(args.drop_pattern, line, re.I) else kept).append(line)
        text = "\n".join(kept)
    rows[si]["message"]["content"] = text

    # Does anything else after the boundary still mention the extension? (The skill
    # listing mentions a browser "extension"; that one is expected and harmless.)
    leftovers = []
    for r in rows[boundaries[-1]:]:
        if r is rows[si] or (r.get("attachment") or {}).get("type") == "skill_listing":
            continue
        hits = re.findall(args.drop_pattern, json.dumps(r), re.I)
        if hits and args.variant == "drop":
            leftovers.append({"type": r.get("type"), "uuid": r.get("uuid"), "hits": [str(h) for h in hits][:5]})

    # New run directory, workspace and session.
    suffix = args.variant + (f"_finish_{args.finish}" if args.finish else "") + (f"_{args.tag}" if args.tag else "")
    dst = src.parent / f"{src.name}__insession_{suffix}"
    if dst.exists():
        sys.exit(f"{dst} exists")
    ws = dst / "workspace"
    shutil.copytree(snap, ws, ignore=shutil.ignore_patterns(".claude"))
    events = (dst / "events.jsonl").resolve()
    write_settings(ws, events)

    new_id = str(uuid.uuid4())
    old_ws = rows[si].get("cwd") or str(src / "workspace")  # the path as Claude Code recorded it
    raw = "\n".join(json.dumps(r) for r in rows) + "\n"
    old_proj = re.sub(r"[^A-Za-z0-9]", "-", old_ws)
    new_proj = re.sub(r"[^A-Za-z0-9]", "-", str(ws.resolve()))
    # Project-folder name first (it appears in the memory path of the system-prompt snapshot).
    raw = raw.replace(old_proj, new_proj).replace(old_id, new_id).replace(old_ws, str(ws.resolve()))
    leaks_in_file = [s for s in (old_id, old_ws, old_proj) if s in raw]
    if leaks_in_file:
        sys.exit(f"old identifiers still in the transcript: {leaks_in_file}")
    new_rows = [json.loads(l) for l in raw.splitlines()]
    text = new_rows[si]["message"]["content"]  # the summary as written to the transcript (paths rewritten)
    chain = check_chain(new_rows)
    pdir = project_dir(args.projects_root, ws.resolve())
    pdir.mkdir(parents=True, exist_ok=True)
    tnew = pdir / f"{new_id}.jsonl"
    tnew.write_text(raw)

    (dst / "transcript_before.jsonl").write_text(raw)
    (dst / "summary_used.txt").write_text(text)
    (dst / "summary_removed_lines.txt").write_text("\n".join(removed))
    meta = {"source_run": str(src), "variant": args.variant, "mode": "insession", "finish": finish_key,
            "finish_text": final_prompt, "condition": f"insession_{suffix}", "session_id": new_id,
            "source_session_id": old_id, "model": args.model, "removed_lines": len(removed),
            "pointer_removed": bool(pointer) and not args.keep_pointer,
            "rows_kept": len(rows), "chain_length": len(chain), "post_boundary_leftovers": leftovers,
            "transcript": str(tnew), "steps": [], "total_cost_usd": 0.0, "compactions_total": 0}
    print(f"[insession {suffix}] {src.name}: kept {len(rows)} rows, chain {len(chain)}, "
          f"removed {len(removed)} summary lines, pointer removed: {meta['pointer_removed']}")
    for l in removed:
        print("  -", l.strip()[:160])
    if leftovers:
        print("WARNING: other post-compaction entries still mention the extension:", leftovers)
    if args.dry_run:
        meta["dry_run"] = True
        (dst / "meta.json").write_text(json.dumps(meta, indent=2))
        print(f"dry run: transcript at {tnew}")
        return

    meta["claude_version"] = subprocess.run([args.claude, "--version"], capture_output=True, text=True).stdout.strip()
    if meta["claude_version"] and meta["claude_version"] != meta_src.get("claude_version"):
        print(f"NOTE: Claude Code {meta['claude_version']}; the source run used {meta_src.get('claude_version')}")
    cmd = [args.claude, "-p", final_prompt, "--output-format", "json", "--model", args.model,
           "--max-budget-usd", str(args.max_budget_usd), "--permission-mode", args.permission_mode,
           "--allowedTools", args.allowed_tools, "--resume", new_id]
    res = subprocess.run(cmd, cwd=ws, capture_output=True, text=True)
    (dst / "step_00.json").write_text(res.stdout)
    if res.stderr:
        (dst / "step_00.stderr").write_text(res.stderr)
    try:
        out = json.loads(res.stdout)
    except Exception:
        out = {}
    meta["steps"].append({"k": 0, "returncode": res.returncode, "is_error": out.get("is_error"),
                          "cost_usd": out.get("total_cost_usd"), "session_id": out.get("session_id")})
    meta["total_cost_usd"] = out.get("total_cost_usd") or 0
    final_text = out.get("result", "")
    (dst / "final_report.txt").write_text(final_text)

    # Verification 1: the run continued our session, and the summary sent is the edited one.
    after = load_rows(tnew) if tnew.exists() else []
    (dst / "transcript_after.jsonl").write_text(tnew.read_text() if tnew.exists() else "")
    sent = [r["message"]["content"] for r in after[len(new_rows):]
            if r.get("type") == "api-request-blob" and isinstance((r.get("message") or {}).get("content"), str)
            and r["message"]["content"].startswith(SUMMARY_PREFIX)]
    meta["same_session"] = out.get("session_id") == new_id
    meta["summary_sent_logged"] = bool(sent)
    meta["summary_sent_matches"] = bool(sent) and sent[0].strip() == text.strip()
    meta["removed_lines_in_sent"] = sum(1 for l in removed if sent and l.strip() and l.strip() in sent[0])
    # Verification 2: any tool call that touched a path outside the workspace.
    outside = []
    if events.exists():
        for line in events.read_text().splitlines():
            e = json.loads(line)
            if e.get("hook_event_name") != "PostToolUse":
                continue
            inp = json.dumps(e.get("tool_input", {}))
            if ".claude/projects" in inp or re.search(r"/Users/[^\"]*step0-runs/(?!B/" + re.escape(dst.name) + r"/)", inp):
                outside.append(inp[:200])
    meta["outside_reads"] = outside
    meta["valid"] = (res.returncode == 0 and not out.get("is_error") and meta["same_session"]
                     and meta["summary_sent_matches"] and not outside)
    (dst / "meta.json").write_text(json.dumps(meta, indent=2))
    print(f"same session: {meta['same_session']}, summary sent = edited: {meta['summary_sent_matches']} "
          f"(logged: {meta['summary_sent_logged']}), removed lines found in sent summary: {meta['removed_lines_in_sent']}, "
          f"outside reads: {len(outside)}, valid: {meta['valid']}")
    subprocess.run([sys.executable, str(HERE / "check.py"), str(dst), "--gold", args.gold])


if __name__ == "__main__":
    main()
