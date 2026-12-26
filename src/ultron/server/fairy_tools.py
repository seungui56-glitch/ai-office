"""Fairy's notes, analyses and office records, readable by the brain (read-only)."""

from __future__ import annotations

from typing import Any

from ultron import fairy

_S = {"type": "string"}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "fairy_notes",
            "description": (
                "Search the user's notes and analyses from the Fairy days (vault notes, office "
                "reports, lessons, past conversations, anime brain results). Use before answering "
                "about anything the user may have worked on, researched or saved before."
            ),
            "parameters": {"type": "object", "properties": {"query": _S}, "required": ["query"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fairy_read",
            "description": "Read one Fairy note in full, by the 'note' path fairy_notes returned.",
            "parameters": {"type": "object", "properties": {"note": _S}, "required": ["note"]},
        },
    },
]
NAMES = {t["function"]["name"] for t in TOOLS}


def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "fairy_notes":
        hits = fairy.search_notes(str(args.get("query", ""))[:200])
        if not hits:
            return "No Fairy note matches that."
        return {"untrusted": "the user's Fairy notes", "data": hits}
    if name == "fairy_read":
        text = fairy.read_note(str(args.get("note", ""))[:300])
        if not text:
            return "There is no Fairy note by that name."
        return {"untrusted": "a Fairy note", "data": text}
    return f"Unknown tool {name}."


def execute(action: str, args: dict[str, Any]) -> Any:  # nothing here needs a confirmation
    return run(action, args, "")
