"""Claude 사용 한도 감지 · 초기화 시각 파싱. ai-office의 lib/usage.js를 옮긴 것.

실제 사용률은 로그인 토큰을 직접 읽지 않고, Claude Code가 작업 중에 스스로 알려 주는 한도 정보(rate_limit_event)만 쓴다.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

LIMIT = [re.compile(p, re.I) for p in (
    r"Claude AI usage limit reached\|\d{9,13}", r"\b(?:5-hour|five[- ]hour|weekly|opus|sonnet)?\s*limit reached\b",
    r"\bhit your (?:usage |weekly |opus |session )?limit\b", r"\busage limit\b", r"out of extra usage")]
TRANSIENT = re.compile(r"\b(429|overloaded|rate_limit_error|requests per minute|529)\b", re.I)
RESETS = re.compile(r"resets?\s+(?:at\s+)?(?:(?P<mon>[A-Za-z]{3,9})\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*"
                    r"(?P<ap>[ap]\.?m\.?)(?:\s*\((?P<tz>[A-Za-z_]+(?:/[A-Za-z0-9_+\-]+)*)\))?", re.I)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
last: dict = {}           # Claude Code가 마지막으로 알려 준 한도 정보 {status, resets, kind, at}


def is_limit(text: str) -> bool:
    return any(r.search(text or "") for r in LIMIT)


def is_transient(text: str) -> bool:
    return bool(TRANSIENT.search(text or ""))


def parse_reset(text: str, now: datetime | None = None) -> float:
    """한도 메시지에서 초기화 시각(epoch 초)을 뽑는다. 못 찾으면 0."""
    text = str(text or "")
    m = re.search(r"Claude AI usage limit reached\|(\d{9,13})", text, re.I)
    if m:
        n = int(m.group(1))
        return n / 1000 if n > 1e12 else float(n)
    m = RESETS.search(text)
    if not m:
        return 0.0
    tz = None
    if m.group("tz"):
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(m.group("tz"))
        except Exception:
            tz = None
    now = now or datetime.now(tz)
    hour = int(m.group("h")) % 12 + (12 if m.group("ap").lower().startswith("p") else 0)
    t = now.replace(hour=hour, minute=int(m.group("m") or 0), second=0, microsecond=0)
    if m.group("mon") and m.group("mon")[:3].lower() in MONTHS:
        t = t.replace(month=MONTHS.index(m.group("mon")[:3].lower()) + 1, day=int(m.group("day")))
        if t < now - timedelta(days=1):
            t = t.replace(year=t.year + 1)
    else:
        while t <= now - timedelta(minutes=1):
            t += timedelta(days=1)
    return t.timestamp()


def note_event(ev: dict) -> None:
    """작업 출력에 섞여 오는 rate_limit_event를 기억해 둔다."""
    info = ev.get("rate_limit_info") or ev
    r = info.get("resetsAt") or info.get("resets_at") or 0
    try:
        r = float(r)
        r = r / 1000 if r > 1e12 else r
    except (TypeError, ValueError):
        r = 0
    last.update(status=str(info.get("status") or ""), resets=r, kind=str(info.get("rateLimitType") or info.get("type") or ""),
                at=datetime.now().timestamp())
