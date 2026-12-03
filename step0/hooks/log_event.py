#!/usr/bin/env python3
"""Claude Code hook: append the hook's JSON input, with a timestamp, to the log file given as argv[1]."""
import json, sys, time
try:
    data = json.load(sys.stdin)
except Exception:
    data = {"parse_error": True}
data["_logged_at"] = time.time()
with open(sys.argv[1], "a") as f:
    f.write(json.dumps(data) + "\n")
