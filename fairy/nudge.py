"""먼저 말을 거는 엔진. 전부 로컬 규칙이라 Claude 사용량이 없다(자동 회고 1회 제외)."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import brain, config, store, timeparse


def _hm(s: str) -> tuple[int, int]:
    try:
        h, m = s.split(":")
        return int(h), int(m)
    except ValueError:
        return 10, 0


def _once(state: dict, key: str, gap_min: int = 10**6) -> bool:
    now = datetime.now()
    last = state.get(key)
    if last and (now - datetime.fromisoformat(last)).total_seconds() < gap_min * 60:
        return False
    state[key] = now.isoformat(timespec="minutes")
    return True


def greeting() -> str:
    """하루 첫 접속 시 브리핑."""
    now = datetime.now()
    T = config.settings()["user_title"]
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    evs = store.events_between(now, day0 + timedelta(days=1))
    ts = store.tasks()
    hello = "좋은 아침입니다" if now.hour < 11 else ("안녕하십니까" if now.hour < 18 else "좋은 저녁입니다")
    say = f"{hello}, {T}. "
    say += (f"오늘 남은 일정은 {len(evs)}건, 첫 일정은 {timeparse.speak_time(store.dt(evs[0]['start'])).split(' ', 1)[1]} "
            f"'{evs[0]['title']}'입니다. ") if evs else "오늘 예정된 일정은 없습니다. "
    say += f"할 일은 {len(ts)}건 남아 있습니다." if ts else "할 일 목록은 비어 있습니다."
    b = config.load_json("brief.json", {})
    if b.get("brief") and b.get("date") == f"{now - timedelta(days=1):%Y-%m-%d}":
        say += " 어제 회고 요약입니다. " + b["brief"]
    return say


def tick() -> list[dict]:
    """1분마다 호출. 보낼 알림 목록을 돌려준다."""
    s = config.settings()
    if not s["nudges"]:
        return []
    now = datetime.now()
    T = s["user_title"]
    day = f"{now:%Y-%m-%d}"
    st_all = config.load_json("nudge.json", {})
    st = st_all.get(day, {})
    out = []

    # 1) 일정 알림
    for e in store.events_between(now - timedelta(minutes=2), now + timedelta(hours=3)):
        start = store.dt(e["start"])
        before = e["remind_min"] if e.get("remind_min") is not None else s["remind_before_min"]
        mins = (start - now).total_seconds() / 60
        if before > 0 and 0 < mins <= before and "pre" not in e["notified"]:
            store.mark_notified(e["id"], "pre")
            out.append({"mood": "alert", "say": f"{T}, {int(mins) + 1}분 뒤 '{e['title']}' 일정입니다."})
        elif mins <= 0 and "at" not in e["notified"]:
            store.mark_notified(e["id"], "at")
            out.append({"mood": "alert", "say": f"{T}, '{e['title']}' 시간입니다."})

    w = store.work_state()
    h, m = _hm(s["work_start"])
    # 2) 업무 시작 재촉 (최대 3회, 30분 간격)
    if now.weekday() in s["work_days"] and not w["working"] and w["sessions_today"] == 0 \
            and now >= now.replace(hour=h, minute=m) and now.hour < 18 and st.get("start_n", 0) < 3 \
            and _once(st, "start_nudge", 30):
        st["start_n"] = st.get("start_n", 0) + 1
        ts = store.tasks()
        first = f" 첫 작업으로 '{ts[0]['title']}'부터 5분만 해 보시죠." if ts else " 오늘 끝낼 일 한 가지만 정해 보시죠."
        msg = [f"{T}, 아직 업무를 시작하지 않으셨습니다.", f"{T}, 시작이 늦어지고 있습니다.",
               f"{T}, 마지막으로 알려 드립니다. 오늘 아직 아무 기록이 없습니다."][st["start_n"] - 1]
        out.append({"mood": "nudge", "say": msg + first})

    # 3) 장시간 연속 작업 → 휴식
    if w["working"] and w["current_min"] >= s["break_after_min"] and _once(st, "break", s["break_after_min"]):
        out.append({"mood": "nudge", "say": f"{T}, {store.fmt_min(w['current_min'])}째 연속 작업 중입니다. 5분 쉬고 오시죠."})

    # 4) 기한 지난 할 일 (오후 2시, 저녁 8시)
    over = [t for t in store.tasks() if t["due"] and store.dt(t["due"]) < now]
    for hh in (14, 20):
        if over and now.hour == hh and _once(st, f"overdue{hh}"):
            out.append({"mood": "nudge", "say": f"{T}, 기한이 지난 할 일이 {len(over)}건 있습니다. '{over[0]['title']}'부터 처리하시죠."})

    # 5) 하루 마감 + 자동 회고
    rh, rm = _hm(s["reflect_time"])
    if now >= now.replace(hour=rh, minute=rm) and _once(st, "reflect"):
        done = len(store.done_today())
        say = f"{T}, 하루를 마감합니다. 오늘 근무 {store.fmt_min(w['today_min'])}, 완료한 할 일 {done}건입니다."
        if s["auto_reflect"] and brain.backend() is not None:
            r = brain.reflect()
            if r["ok"]:
                say += " 회고를 노트로 정리해 두었습니다."
        out.append({"mood": "speak", "say": say})

    st_all = {day: st}  # 지난 날짜 상태는 버린다
    config.save_json("nudge.json", st_all)
    return out


def hello() -> str:
    """그날 첫 실행이면 브리핑 문장을, 아니면 빈 문자열을 돌려준다."""
    day = f"{datetime.now():%Y-%m-%d}"
    if config.load_json("hello.json", {}).get("date") == day:
        return ""
    config.save_json("hello.json", {"date": day})
    return greeting()
