#!/usr/bin/env python3
"""Master session context guard (owner 2026-11-06T15:01Z; context-only since
owner 2026-12-11T13:17Z: "there's not supposed to be a TIME limit on
sessions, it's supposed to be a context limit").

A master hands off when its context has been summarized a SECOND time
(handoff protocol, owner 2026-12-04); session age is never a trigger.

UserPromptSubmit: from the WARN_SUMMARIES-th summary on, every turn opens
  with the instruction to write the handoff.
PreToolUse (Agent, Bash app builds): from the BLOCK_SUMMARIES-th summary on,
  refused.
Subagent transcripts (lanes) are not checked.
"""
import json
import os
import sys

WARN_SUMMARIES, BLOCK_SUMMARIES = 2, 3
BUILD_WORDS = ("make_app.sh", "make_engine.sh", "build_test_app.sh")

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
path = data.get("transcript_path") or ""
if not path or "/subagents/" in path or not os.path.exists(path):
    sys.exit(0)


def summaries(p):
    n = 0
    with open(p, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"isCompactSummary":true' in line.replace(" ", ""):
                n += 1
    return n


n = summaries(path)
event = data.get("hook_event_name")
msg = (f"MASTER CONTEXT SUMMARIZED {n} TIMES: "
       "update memory handoff-<date>-master.md, post it in the thread with "
       "\"handoff ready\" so the coordinator starts a fresh master, and start no new work.")

if event == "UserPromptSubmit":
    if n >= WARN_SUMMARIES:
        print(msg)
    sys.exit(0)

if event == "PreToolUse" and n >= BLOCK_SUMMARIES:
    tool = data.get("tool_name")
    cmd = (data.get("tool_input") or {}).get("command", "")
    if tool in ("Agent", "Task") or (tool == "Bash" and any(w in cmd for w in BUILD_WORDS)):
        print("REFUSED: " + msg, file=sys.stderr)
        sys.exit(2)
sys.exit(0)
