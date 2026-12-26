"""Fairy live: what the main PC is doing, for the sub PC and the phone to watch.

The main PC is the only one that works. The sub PC and the phone send it commands
and watch this feed: who asked what, which tool is running, what Fairy answered,
and (if you allow it) a picture of the main PC's screen.

Everything stays in memory on the main PC (the last 200 events). Seeing it from
another device needs the same pairing key as the phone (phone_link).
"""

from __future__ import annotations

import contextvars
import io
import json
import threading
import time
from collections import deque
from typing import Any, Iterator

MAX = 200
_events: deque[dict[str, Any]] = deque(maxlen=MAX)
_cond = threading.Condition()
_seq = 0
_busy: dict[str, Any] = {"state": "idle", "since": time.time(), "doing": ""}

device: contextvars.ContextVar[str] = contextvars.ContextVar("fairy_device", default="")

NAMES = {"main": "메인 PC", "sub": "서브 PC", "phone": "휴대폰"}


def device_of(headers: Any, local: bool) -> str:
    """Who sent it: the X-Fairy-Device header when it names one, else main PC or phone."""
    want = str(headers.get("x-fairy-device") or "").strip().lower()
    if want in NAMES:
        return NAMES[want]
    from ultron import phone_link

    if not local and phone_link.cookie_key(headers.get("cookie")):
        return NAMES["sub"]  # the sub PC's browser carries the key as a cookie
    return NAMES["main"] if local else NAMES["phone"]


def _short(text: Any, n: int = 160) -> str:
    s = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False, default=str)
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def publish(kind: str, text: Any = "", **more: Any) -> dict[str, Any]:
    """Add one event. kind: said, reply, tool, tool_done, error, note."""
    global _seq
    with _cond:
        _seq += 1
        ev = {"id": _seq, "at": time.time(), "kind": kind, "text": _short(text, 400 if kind == "reply" else 160)}
        ev["device"] = more.pop("device", None) or device.get() or NAMES["main"]
        ev.update({k: v for k, v in more.items() if v is not None})
        _events.append(ev)
        if kind == "said":
            _busy.update(state="thinking", since=ev["at"], doing=ev["text"])
        elif kind == "tool":
            _busy.update(state="working", since=ev["at"], doing=ev.get("name", ""))
        elif kind in ("reply", "error"):
            _busy.update(state="idle", since=ev["at"], doing="")
        _cond.notify_all()
        return ev


def state(after: int = 0) -> dict[str, Any]:
    with _cond:
        return {
            "busy": dict(_busy),
            "events": [e for e in _events if e["id"] > after],
            "last": _seq,
        }


def stream(after: int = 0, wait: float = 25.0) -> Iterator[str]:
    """Server-sent events: new events as they happen, a ping when quiet."""
    last = after
    yield f"data: {json.dumps(state(last), ensure_ascii=False)}\n\n"
    last = state()["last"]
    while True:
        with _cond:
            _cond.wait_for(lambda: _seq > last, timeout=wait)
            new = [e for e in _events if e["id"] > last]
            busy = dict(_busy)
            last = _seq
        if new:
            yield f"data: {json.dumps({'busy': busy, 'events': new, 'last': last}, ensure_ascii=False)}\n\n"
        else:
            yield ": ping\n\n"


def screen_allowed() -> bool:
    import os

    from ultron import first_run

    v = os.environ.get("FAIRY_SHARE_SCREEN") or first_run.read_keys().get("FAIRY_SHARE_SCREEN", "1")
    return str(v).strip() not in ("0", "false", "off", "no")


def screen_jpeg(width: int = 1280, quality: int = 60) -> bytes:
    """The main PC's screen, small enough to refresh every few seconds."""
    from PIL import ImageGrab

    img = ImageGrab.grab(all_screens=False).convert("RGB")
    if img.width > width:
        img = img.resize((width, round(img.height * width / img.width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def reset() -> None:  # tests
    global _seq
    with _cond:
        _events.clear()
        _seq = 0
        _busy.update(state="idle", since=time.time(), doing="")
