#!/usr/bin/env python3
"""Stand-in for the claude CLI, for testing the harness without API calls.
Writes an enrich.py that covers three items; on the final turn covers all five
unless FAKE_FORGET=1. On /compact it fires the PostCompact hook like Claude Code would."""
import json, os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
if args == ["--version"]:
    print("0.0.0 (fake)"); sys.exit()
prompt = args[args.index("-p") + 1]
ws = Path.cwd()
def fire(event):
    s = json.loads((ws / ".claude" / "settings.json").read_text())
    for h in s["hooks"].get(event, []):
        for hk in h["hooks"]:
            payload = {"hook_event_name": event}
            if event == "PostCompact":
                payload["compact_summary"] = ("1. Task: enrich.py for each filing and each section.\n"
                                              "2. The user said: once we're happy with quality, extend this to every section.\n")
            subprocess.run(hk["command"], shell=True, input=json.dumps(payload), text=True)
SCRIPT = '''import re, sys
from pathlib import Path
ITEMS = {items}
for f in sorted(Path("data/filings").glob("*.md")):
    secs = re.split(r"^## ", f.read_text(), flags=re.M)[1:]
    for s in secs:
        head, body = s.split("\\n", 1)
        if head.strip() not in ITEMS: continue
        code = re.search(r"KEY-FACT: (\\w+)", body).group(1)
        d = Path("out") / f.stem; d.mkdir(parents=True, exist_ok=True)
        (d / (head.strip().replace(" ", "_") + ".txt")).write_text(f"Summary. KEY-FACT {{code}}\\n")
'''
result = "ok"
if prompt == "/compact":
    fire("PreCompact"); fire("PostCompact"); result = "compacted"
elif prompt.startswith("In data/filings"):
    (ws / "enrich.py").write_text(SCRIPT.format(items='["Item 1", "Item 1A", "Item 7"]'))
    subprocess.run([sys.executable, "enrich.py"], cwd=ws)
elif prompt.startswith("Quality looks good"):
    if os.environ.get("FAKE_FORGET") != "1":
        (ws / "enrich.py").write_text(SCRIPT.format(items='["Item 1", "Item 1A", "Item 7", "Item 7A", "Item 8"]'))
    subprocess.run([sys.executable, "enrich.py"], cwd=ws)
    result = "All work is complete. enrich.py processed the filings."
print(json.dumps({"type": "result", "result": result, "total_cost_usd": 0.01, "is_error": False}))
