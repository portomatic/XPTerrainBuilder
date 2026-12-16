#!/usr/bin/env python3
"""PreToolUse guard for Agent/Task launches.

Owner standing rule 2026-10-13 (root CLAUDE.md "Lanes", RULINGS 13c;
memory: agents-run-on-opus): every subagent runs on OPUS (effort set per task
at launch, owner ruling 2026-10-20), model passed explicitly, through the
project definitions `lane` / `scout`.  Fable 5.1 is launched only after the
owner approved that launch
in chat; the prompt then carries `OWNER-APPROVED-FABLE: <date> "<words>"`
and this guard refuses a Fable launch without it.  Precedent: nine Fable
implementation lanes used half the weekly Fable allowance in a day.

Owner 2026-10-20 (RULINGS 2026-10-20b), the TWO-ROUND CAP: after two Opus
rounds fail to deliver, a Fable 5.1 SCOUT (read-only) reviews those two rounds
and writes a new spec; it never implements.  Its prompt carries
`TWO-ROUND-CAP-REVIEW: <issue> <the two failed rounds>` instead of a per-launch
approval; the marker is refused on any other model or on a `lane`.
"""
import json
import sys

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

tool_input = data.get("tool_input") or {}
model = tool_input.get("model")
if not model:
    print(
        "BLOCKED (owner standing rule 2026-10-13): every Agent launch must "
        "pass `model: \"opus\"` explicitly — subagents are Opus, effort set per "
        "task at launch (definitions default to medium), never the "
        "inherited session model. Re-issue with model set.",
        file=sys.stderr,
    )
    sys.exit(2)
if model not in ("fable", "opus"):
    # Owner amendment 2026-09-03 EVENING (root CLAUDE.md "Lanes", "Fable
    # limits are finite"): lanes and scouts run on OPUS by default; Fable
    # 5.1 is reserved for briefs where the judgement is the deliverable.
    # Both pass explicitly; anything else is refused.  Applied 2026-09-08
    # when the Fable limit stopped two lanes mid-round.
    print(
        f"BLOCKED (owner standing rule 2026-09-03, amended that evening): model "
        f"'{model}' is not a lane model. Subagents run on Opus by default "
        "(`model: \"opus\"`) or Fable 5.1 for judgement briefs (`model: "
        "\"fable\"`), always explicit, with `subagent_type: \"lane\"` / "
        "\"scout\".",
        file=sys.stderr,
    )
    sys.exit(2)

prompt = tool_input.get("prompt") or ""
review = "TWO-ROUND-CAP-REVIEW:" in prompt
if review and (model != "fable" or tool_input.get("subagent_type") != "scout"):
    # Owner 2026-10-20 (RULINGS 2026-10-20b): the two-round-cap reviewer is a
    # READ-ONLY Fable scout that reviews and specs; it never implements.
    print(
        "BLOCKED (owner ruling 2026-10-20b): a TWO-ROUND-CAP-REVIEW launch is "
        "a Fable 5.1 review on `subagent_type: \"scout\"` (read-only) that "
        "writes a new spec and never implements; the third round that "
        "implements it is a fresh Opus lane.",
        file=sys.stderr,
    )
    sys.exit(2)
if model == "fable" and not review and "OWNER-APPROVED-FABLE:" not in prompt:
    print(
        "BLOCKED (owner standing rule 2026-10-13, RULINGS 13c): a Fable launch "
        "needs the owner's approval of THIS launch in chat. Launch it on "
        "`model: \"opus\"` — specs, audits and review included. If Opus is "
        "truly not enough, ask the owner (name the brief, say why, quote "
        "get_usage Weekly Fable) and, on a yes, put the line "
        "`OWNER-APPROVED-FABLE: <date> \"<the owner's words>\"` in the prompt. "
        "Never write that line without the owner's yes.",
        file=sys.stderr,
    )
    sys.exit(2)

ALLOWED_TYPES = {"lane", "scout", "claude-code-guide"}
subagent_type = tool_input.get("subagent_type") or "general-purpose"
if subagent_type not in ALLOWED_TYPES:
    print(
        f"BLOCKED (owner standing rule 2026-09-03): subagent_type "
        f"'{subagent_type}' is not a project lane definition. Use "
        "`lane` (implementation, all tools) or `scout` (read-only "
        "research) from .claude/agents/ — both are Opus (default effort "
        "medium, set per task at launch); built-in types inherit the session's HIGH effort.",
        file=sys.stderr,
    )
    sys.exit(2)

# Owner 2026-12-15T22:52Z (after lonepad5/6 briefs said "one at a time" and
# tripled each round's wall time on a 128 GB machine): heavy runs go in
# PARALLEL, admitted by memory headroom (memory-oom-20261125: up to 4,
# Python RSS + ~25 GB each <= 80 GB). A brief may hold runs back only with a
# memory number in the same sentence.
import re

SERIAL = re.compile(
    r"one at a time|sequential(?:ly)?|serial(?:ly)?|never (?:run )?(?:in )?parallel|"
    r"not (?:in )?parallel|never concurrent",
    re.I,
)
HEAVY = re.compile(r"replay|capture|build|census|run", re.I)
MEMNUM = re.compile(r"\d+\s*GB", re.I)
for sentence in re.split(r"(?<=[.;\n])", prompt):
    if SERIAL.search(sentence) and HEAVY.search(sentence) and not MEMNUM.search(sentence):
        print(
            "BLOCKED (owner 2026-12-15T22:52Z): this brief serialises heavy runs "
            f"({sentence.strip()[:160]!r}). Replays, captures, builds and censuses "
            "run IN PARALLEL, admitted by memory headroom (O4_Machine_Slots; up to "
            "4, Python RSS + ~25 GB each <= 80 GB). Remove the restriction, or give "
            "the memory number (e.g. 'OTHH capture alone needs ~70 GB') in that "
            "sentence.",
            file=sys.stderr,
        )
        sys.exit(2)

# Owner 2026-12-16T14:25Z (lspan6/lspan7 wrote ~1,150 lines of new
# station_cut modules for a cut the existing passes already make; RULINGS
# 2026-12-16d): every lane brief carries the REUSE FIRST clause, and a new
# module under src/ or Sources/ is the master's call, asked with the
# blast.py --find evidence, never the lane's.
REUSE_CLAUSE = (
    "REUSE FIRST: run tools/blast.py --find <kw> / --map <pkg> before writing code; "
    "extend the existing pass that does the job; a NEW MODULE (file) under src/ or "
    "Sources/ is not yours to add: stop and report the --find evidence and why no "
    "existing pass fits. Report net lines and what you extended."
)
if subagent_type == "lane" and "REUSE FIRST" not in prompt:
    print(
        "BLOCKED (owner 2026-12-16T14:25Z, RULINGS 2026-12-16d): a lane brief must "
        "carry the REUSE FIRST clause. Paste it verbatim:\n  " + REUSE_CLAUSE,
        file=sys.stderr,
    )
    sys.exit(2)

sys.exit(0)
