"""한국어 날짜·시간 표현 파서 (API 호출 없이 로컬에서 처리)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

WEEKDAYS = "월화수목금토일"
DAY_WORDS = {"오늘": 0, "내일": 1, "모레": 2, "글피": 3, "어제": -1}
PM_WORDS = ("오후", "저녁", "밤", "낮")
AM_WORDS = ("오전", "아침", "새벽")

_REL = re.compile(r"(\d+)\s*(분|시간|일|주)\s*(뒤|후|있다가|이따가)(에)?")
_DATE = re.compile(r"(?:(\d{1,2})\s*월\s*)?(\d{1,2})\s*일(?!\s*(?:뒤|후))")
_WD = re.compile(r"(이번\s*주|다음\s*주|담주)?\s*([월화수목금토일])요일")
_TIME = re.compile(
    r"(오전|오후|아침|저녁|밤|낮|새벽)?\s*(\d{1,2})\s*시\s*(?:(\d{1,2})\s*분|(반))?(에|까지|부터)?")
_CLOCK = re.compile(r"(오전|오후|아침|저녁|밤|낮|새벽)?\s*(\d{1,2}):(\d{2})(에|까지)?")


_NATIVE = {"열두": 12, "열한": 11, "열": 10, "한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9}
_NHOUR = re.compile(r"(오전|오후|아침|저녁|밤|낮|새벽|^|[^가-힣])(\s*)(열두|열한|열|한|두|세|네|다섯|여섯|일곱|여덟|아홉)\s*시")
_SINO = {"일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
_SMIN = re.compile(r"(?<![가-힣])(오십|사십|삼십|이십|십)(일|이|삼|사|오|육|칠|팔|구)?\s*분")


def _digits(text: str) -> str:
    """음성 인식이 글자로 적은 시각을 숫자로: '오후 세 시 삼십 분' → '오후 3시 30분', '두 시간 뒤' → '2시간 뒤'."""
    text = _NHOUR.sub(lambda m: f"{m.group(1)}{m.group(2)}{_NATIVE[m.group(3)]}시", text)
    def mins(m):
        tens = 1 if m.group(1) == "십" else _SINO[m.group(1)[0]]
        return f"{tens * 10 + (_SINO[m.group(2)] if m.group(2) else 0)}분"
    return _SMIN.sub(mins, text)


def parse(text: str, now: datetime | None = None):
    """(datetime|None, has_time, 남은 문장) 반환."""
    now = now or datetime.now()
    text = _digits(text)
    rest = text
    base = None
    has_time = False

    m = _REL.search(rest)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        delta = {"분": timedelta(minutes=n), "시간": timedelta(hours=n),
                 "일": timedelta(days=n), "주": timedelta(weeks=n)}[unit]
        rest = (rest[:m.start()] + " " + rest[m.end():]).strip()
        if unit in ("분", "시간"):
            return (now + delta).replace(second=0, microsecond=0), True, _clean(rest)
        base = now + delta

    day_explicit = base is not None
    for w, off in DAY_WORDS.items():
        if w in rest:
            base = now + timedelta(days=off)
            rest = rest.replace(w, " ", 1)
            day_explicit = True
            break

    m = _WD.search(rest)
    if m and not day_explicit:
        target = WEEKDAYS.index(m.group(2))
        diff = (target - now.weekday()) % 7
        pre = (m.group(1) or "").replace(" ", "")
        if pre in ("다음주", "담주"):
            diff = (target - now.weekday()) + 7
        elif pre == "이번주":
            diff = target - now.weekday()
        base = now + timedelta(days=diff)
        rest = rest[:m.start()] + " " + rest[m.end():]
        day_explicit = True

    m = _DATE.search(rest)
    if m and not day_explicit:
        month = int(m.group(1)) if m.group(1) else now.month
        day = int(m.group(2))
        try:
            cand = now.replace(month=month, day=day)
            if cand.date() < now.date():
                cand = cand.replace(year=now.year + 1) if m.group(1) else _next_month(cand)
            base = cand
            rest = rest[:m.start()] + " " + rest[m.end():]
            day_explicit = True
        except ValueError:
            pass

    hour = minute = None
    ampm = None
    m = _CLOCK.search(rest)
    if m:
        ampm, hour, minute = m.group(1), int(m.group(2)), int(m.group(3))
    else:
        m = _TIME.search(rest)
        if m:
            ampm, hour = m.group(1), int(m.group(2))
            minute = int(m.group(3)) if m.group(3) else (30 if m.group(4) else 0)
    if m is None:
        for w, (h, mi) in {"정오": (12, 0), "자정": (0, 0)}.items():
            if w in rest:
                hour, minute = h, mi
                rest = rest.replace(w, " ", 1)
    elif hour is not None and hour <= 24 and minute < 60:
        rest = rest[:m.start()] + " " + rest[m.end():]
    else:
        hour = minute = None

    if hour is not None:
        has_time = True
        if ampm in PM_WORDS and hour < 12:
            hour += 12
        elif ampm in AM_WORDS and hour == 12:
            hour = 0
        elif ampm is None and 1 <= hour <= 7:
            hour += 12  # "3시"는 보통 오후 3시
        hour %= 24
        d = (base or now).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if not day_explicit and d <= now:
            d += timedelta(days=1)
        return d, True, _clean(rest)

    if base is not None:
        return base.replace(hour=9, minute=0, second=0, microsecond=0), has_time, _clean(rest)
    return None, False, _clean(rest)


def _next_month(d: datetime) -> datetime:
    y, mo = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    try:
        return d.replace(year=y, month=mo)
    except ValueError:
        return d + timedelta(days=30)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" ,.")


def day_range(text: str, now: datetime | None = None):
    """'오늘/내일/이번주/다음주' → (시작, 끝, 라벨)."""
    now = now or datetime.now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    t = text.replace(" ", "")
    if "다음주" in t or "담주" in t:
        s = start + timedelta(days=7 - now.weekday())
        return s, s + timedelta(days=7), "다음 주"
    if "이번주" in t or "주간" in t:
        s = start - timedelta(days=now.weekday())
        return s, s + timedelta(days=7), "이번 주"
    for w, off in DAY_WORDS.items():
        if w in t:
            s = start + timedelta(days=off)
            return s, s + timedelta(days=1), w
    return start, start + timedelta(days=1), "오늘"


def speak_time(d: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now()
    diff = (d.date() - now.date()).days
    day = {0: "오늘", 1: "내일", 2: "모레", -1: "어제"}.get(diff) or f"{d.month}월 {d.day}일 {WEEKDAYS[d.weekday()]}요일"
    ap = "오전" if d.hour < 12 else "오후"
    h = d.hour % 12 or 12
    return f"{day} {ap} {h}시" + (f" {d.minute}분" if d.minute else "")
