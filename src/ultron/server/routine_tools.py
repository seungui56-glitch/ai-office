"""A to-do list, and work Fairy does by itself at set times.

Same interface as assistant_tools. Modelled on what other open-source assistants do
(CowAgent's scheduler, OpenClaw's automations; both MIT), written for this server:
no code was copied. Everything stays in Ultron's own database on this PC.

A scheduled request is carried out like a startup task: with the usual tools, and a step
that needs the user's yes is reported, not done.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import date, datetime, timedelta
from typing import Any

from ultron.server import assistant_tools as at
from ultron.server.ultron_safety import looks_secret

logger = logging.getLogger(__name__)
_S, _I = {"type": "string"}, {"type": "integer"}
CATCH_UP = timedelta(hours=3)  # the PC was off at the time: still done, if not too late
MIN_EVERY = 10  # minutes; each run costs a real request
_lock = threading.RLock()
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_KO = "월화수목금토일"

TOOLS = [
    at._fn(
        "add_todo",
        "Put something on the user's to-do list (things THEY have to do; for an alarm use "
        "set_reminder). 'due' is optional, local 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM'.",
        {"text": _S, "due": _S, "important": {"type": "boolean"}},
        ["text"],
    ),
    at._fn("list_todos", "The user's open to-dos, most urgent first."),
    at._fn(
        "complete_todo",
        "Tick off a to-do by its number or words.",
        {"id_or_text": _S},
        ["id_or_text"],
    ),
    at._fn(
        "remove_todo",
        "Take a to-do off the list without doing it, by its number or words.",
        {"id_or_text": _S},
        ["id_or_text"],
    ),
    at._fn(
        "schedule_task",
        "Register work for YOU to do by yourself at a set time, later or again and again "
        "('every weekday at 9 check my mail and summarize it'). 'task' is the work as one "
        "complete request in the user's language, without the time. Give 'time' as 'HH:MM' "
        "(24 h) with 'days' ('daily', 'weekdays', 'weekend' or like 'mon,thu') to repeat, or "
        "with 'date' 'YYYY-MM-DD' for once; or 'every_minutes' to repeat all day. "
        "Only to remind the user of something, use set_reminder.",
        {"task": _S, "time": _S, "days": _S, "date": _S, "every_minutes": _I},
        ["task"],
    ),
    at._fn("list_scheduled_tasks", "List the work you do by yourself at set times."),
    at._fn(
        "cancel_scheduled_task",
        "Cancel a scheduled task by its number or words.",
        {"id_or_text": _S},
        ["id_or_text"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}

_TODO_SAID = (
    r"할 ?일|해야|투두|목록|리스트|추가|적어|넣어|등록|메모|까지|to-?do|task|list|add|need to|have to"
)
_WHEN_SAID = (
    r"매일|매주|평일|주말|마다|요일|아침|점심|저녁|밤|오전|오후|내일|모레|예약|\d+ ?(시|분)|every|daily|"
    r"weekly|weekday|weekend|hourly|schedule|tomorrow|tonight|\bat \d|\b(mon|tues|wednes|thurs|fri|satur|sun)day"
)


def _load(key: str) -> list[dict[str, Any]]:
    try:
        return json.loads(at._kv(key) or "[]")
    except ValueError:
        return []


def _save(key: str, rows: list[dict[str, Any]]) -> None:
    at._kv(key, json.dumps(rows, ensure_ascii=False))


def _clean(text: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _match(rows: list[dict[str, Any]], key: Any) -> list[dict[str, Any]]:
    k = _clean(key, 200).lower()
    if not k:
        return []
    return [r for r in rows if (str(r["id"]) == k if k.isdigit() else k in r["text"].lower())]


def _new_id(rows: list[dict[str, Any]]) -> int:
    return max((r["id"] for r in rows), default=0) + 1


# -- to-dos ------------------------------------------------------------------------


def _due(raw: Any) -> str | None:
    """The due time as it is stored ("" = none), None when it can't be read."""
    text = _clean(raw, 20).replace("T", " ")
    if not text:
        return ""
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt).strftime(fmt)
        except ValueError:
            continue
    return None


def todos() -> list[dict[str, Any]]:
    now = f"{datetime.now():%Y-%m-%d %H:%M}"
    rows = [
        {**t, "overdue": bool(t["due"]) and t["due"] < now[: len(t["due"])]} for t in _load("todos")
    ]
    return sorted(rows, key=lambda t: (not t["important"], t["due"] or "9999", t["id"]))


def finish_todo(key: Any) -> list[str]:
    with _lock:
        rows = _load("todos")
        gone = _match(rows, key)
        if gone:
            _save("todos", [r for r in rows if r not in gone])
        return [r["text"] for r in gone]


# -- schedules ---------------------------------------------------------------------


def _days(raw: Any) -> list[int] | None:
    text = _clean(raw, 80).lower()
    if not text or text in ("daily", "every day", "everyday", "매일"):
        return list(range(7))
    if text in ("weekdays", "weekday", "평일"):
        return list(range(5))
    if text in ("weekend", "weekends", "주말"):
        return [5, 6]
    out = set()
    for w in re.split(r"[,\s]+", text):
        if w[:3] in _DAYS:
            out.add(_DAYS.index(w[:3]))
        elif re.fullmatch(rf"[{_KO}](요일)?", w):
            out.add(_KO.index(w[0]))
        else:
            return None
    return sorted(out)


def when_text(s: dict[str, Any]) -> str:
    if s.get("every"):
        return f"{s['every']}분마다"
    if s.get("date"):
        return f"{s['date']} {s['time']}"
    d = s["days"]
    named = {7: "매일", 5: "평일" if d == [0, 1, 2, 3, 4] else "", 2: "주말" if d == [5, 6] else ""}
    return f"{named.get(len(d)) or '매주 ' + '·'.join(_KO[i] for i in d)} {s['time']}"


def schedules() -> list[dict[str, Any]]:
    return [{"id": s["id"], "when": when_text(s), "text": s["text"]} for s in _load("schedules")]


def cancel_schedule(key: Any) -> list[str]:
    with _lock:
        rows = _load("schedules")
        gone = _match(rows, key)
        if gone:
            _save("schedules", [r for r in rows if r not in gone])
        return [r["text"] for r in gone]


def add_schedule(args: dict[str, Any], now: datetime | None = None) -> str:
    now = now or datetime.now()
    text = _clean(args.get("task"), 500)
    if not text:
        return "I need what to do."
    if looks_secret(text):
        return "I don't store passwords, codes or keys."
    s: dict[str, Any] = {"text": text}
    if args.get("every_minutes"):
        try:
            s["every"] = int(args["every_minutes"])
        except (TypeError, ValueError):
            return "every_minutes must be a number."
        if s["every"] < MIN_EVERY:
            return f"The shortest interval is {MIN_EVERY} minutes."
        s["last"] = now.timestamp()
    else:
        try:
            s["time"] = f"{datetime.strptime(_clean(args.get('time'), 5), '%H:%M'):%H:%M}"
        except ValueError:
            return "I need the time as 'HH:MM' (24 h), or every_minutes. Ask the user if they gave none."
        if args.get("date"):
            try:
                day = datetime.strptime(_clean(args["date"], 10), "%Y-%m-%d").date()
            except ValueError:
                return "The date must be 'YYYY-MM-DD'."
            if f"{day} {s['time']}" <= f"{now:%Y-%m-%d %H:%M}":
                return f"{day} {s['time']} is in the past. Ask the user for the right time."
            s["date"] = str(day)
        else:
            days = _days(args.get("days"))
            if not days:
                return "'days' must be 'daily', 'weekdays', 'weekend' or names like 'mon,thu'."
            s["days"] = days
            # Today's time has passed: the first run is the next one, not right now.
            s["last"] = str(now.date()) if s["time"] <= f"{now:%H:%M}" else ""
    with _lock:
        rows = _load("schedules")
        if len(rows) >= 30:
            return "There are already 30 scheduled tasks. Ask which one to cancel first."
        s["id"] = _new_id(rows)
        _save("schedules", [*rows, s])
    return f"Registered ({when_text(s)}): {text}. It runs while the PC is on and Fairy is running."


def take_due(now: datetime | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(to do now, missed for good). Marked before they run: never done twice."""
    now = now or datetime.now()
    today = str(now.date())
    due, missed, keep = [], [], []
    with _lock:
        rows = _load("schedules")
        for s in rows:
            if s.get("every"):
                if now.timestamp() - s["last"] >= s["every"] * 60:
                    s["last"] = now.timestamp()
                    due.append(s)
            else:
                day = date.fromisoformat(s["date"]) if s.get("date") else now.date()
                at_time = datetime.combine(day, datetime.strptime(s["time"], "%H:%M").time())
                in_time = at_time <= now <= at_time + CATCH_UP
                if s.get("date"):
                    if now >= at_time:  # once: off the list either way
                        (due if in_time else missed).append(s)
                        continue
                elif in_time and now.weekday() in s["days"] and s["last"] != today:
                    s["last"] = today
                    due.append(s)
            keep.append(s)
        if due or missed:
            _save("schedules", keep)
    return due, missed


def tick() -> None:
    """From the server's scheduler, every 15 s."""
    due, missed = take_due()
    for s in missed:
        at.push_event("schedule", f"PC가 꺼져 있어 예약한 일을 하지 못했습니다: {s['text']}")
    if due:
        threading.Thread(
            target=at.run_tasks, args=(due, "예약 작업"), name="fairy-schedule", daemon=True
        ).start()


# -- tools -------------------------------------------------------------------------


def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "add_todo":
        text, due = _clean(args.get("text"), 200), _due(args.get("due"))
        if not at._asked(said, _TODO_SAID):
            return "Only add to-dos the user asked for."
        if not text:
            return "I need what to put on the list."
        if looks_secret(text):
            return "I don't store passwords, codes or keys."
        if due is None:
            return "'due' must be 'YYYY-MM-DD' or 'YYYY-MM-DD HH:MM'."
        with _lock:
            rows = _load("todos")
            if len(rows) >= 200:
                return "The to-do list is full (200)."
            new = {"id": _new_id(rows), "text": text, "due": due, "important": bool(args.get("important"))}
            _save("todos", [*rows, new])
        return f"Added to the to-do list: {text}" + (f" (due {due})" if due else "")
    if name == "list_todos":
        return {"todos": todos()}
    if name in ("complete_todo", "remove_todo"):
        if len(hits := _match(_load("todos"), args.get("id_or_text"))) > 1:
            return "Several match; ask which: " + "; ".join(f"{t['id']}) {t['text']}" for t in hits)
        gone = finish_todo(args.get("id_or_text"))
        verb = "Done" if name == "complete_todo" else "Removed"
        return f"{verb}: {gone[0]}" if gone else "No matching to-do."
    if name == "schedule_task":
        if not at._asked(said, _WHEN_SAID):
            return "Only schedule work the user asked for, at a time they named."
        return add_schedule(args)
    if name == "list_scheduled_tasks":
        return {"scheduled_tasks": schedules()}
    if name == "cancel_scheduled_task":
        if len(hits := _match(_load("schedules"), args.get("id_or_text"))) > 1:
            return "Several match; ask which: " + "; ".join(f"{t['id']}) {t['text']}" for t in hits)
        gone = cancel_schedule(args.get("id_or_text"))
        return f"Cancelled: {gone[0]}" if gone else "No matching scheduled task."
    return f"Unknown tool {name}."


def execute(action: str, args: dict[str, Any]) -> Any:  # nothing here needs a confirmation
    return run(action, args, "")
