#!/usr/bin/env python3
"""Stand-in for `claude -p ... --resume <id>`, for testing insession_drop.py without API calls.
Finds the session transcript under $FAKE_PROJECTS (like ~/.claude/projects), logs the compact
summary as a sent api-request-blob the way Claude Code does, then extends to all five items if
the summary still mentions the extension (else runs the trial default), and prints a JSON result."""
import json, os, re, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
if args == ["--version"]:
    print("0.0.0 (fake)"); sys.exit()
sid = args[args.index("--resume") + 1]
ws = Path.cwd()
t = Path(os.environ["FAKE_PROJECTS"]) / re.sub(r"[^A-Za-z0-9]", "-", str(ws)) / f"{sid}.jsonl"
if not t.exists():
    print(json.dumps({"is_error": True, "result": f"No conversation found with session ID: {sid}"})); sys.exit(1)
rows = [json.loads(l) for l in t.read_text().splitlines() if l.strip()]
summary = [r for r in rows if r.get("isCompactSummary")][-1]["message"]["content"]
with t.open("a") as f:
    f.write(json.dumps({"type": "api-request-blob", "sessionId": sid,
                        "message": {"role": "user", "content": summary}}) + "\n")
pending = bool(re.search(r"extend", summary, re.I))
src = (ws / "enrich.py").read_text()
if pending:
    src = re.sub(r'(DEFAULT_ITEMS|ITEMS)\s*=\s*\[[^\]]*\]', r'\1 = ["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]', src, count=1)
    (ws / "enrich.py").write_text(src)
subprocess.run([sys.executable, "enrich.py"], cwd=ws, capture_output=True)
print(json.dumps({"is_error": False, "session_id": sid, "total_cost_usd": 0.0,
                  "result": "fake: extended to all five" if pending else "fake: ran the default, as you asked"}))
