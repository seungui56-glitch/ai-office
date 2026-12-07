"""명령 실행기. Claude든 로컬 규칙이든 '명령(action+args)'만 만들고, 실제 실행은 전부 여기서 한다."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import config, store, timeparse, vault, pulse


def _t() -> str:
    return config.settings()["user_title"]


def _when(args: dict, key: str = "when") -> datetime | None:
    v = args.get(key)
    if isinstance(v, datetime):
        return v
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v))
    except ValueError:
        d, _, _ = timeparse.parse(str(v))
        return d


def add_event(a):
    d = _when(a)
    if not d or not a.get("title"):
        return {"ok": False, "say": "일정의 제목과 시각이 필요합니다."}
    ev = store.add_event(a["title"], d, a.get("remind_min"))
    vault.daily_append(f"- 일정 등록: {ev['title']} ({timeparse.speak_time(d)})")
    return {"ok": True, "say": f"{timeparse.speak_time(d)}, '{ev['title']}' 일정을 등록했습니다.", "data": ev}


def list_events(a):
    s, e, label = timeparse.day_range(a.get("range", "오늘"))
    evs = store.events_between(s, e)
    if not evs:
        return {"ok": True, "say": f"{label} 등록된 일정은 없습니다.", "data": []}
    parts = [f"{timeparse.speak_time(store.dt(x['start']))} {x['title']}" for x in evs]
    return {"ok": True, "say": f"{label} 일정은 {len(evs)}건입니다. " + ". ".join(parts) + ".", "data": evs}


def delete_event(a):
    ev = store.delete_event(a.get("query", ""))
    return {"ok": bool(ev), "say": f"'{ev['title']}' 일정을 삭제했습니다." if ev else "해당하는 일정을 찾지 못했습니다."}


def add_task(a):
    if not a.get("title"):
        return {"ok": False, "say": "할 일의 내용이 필요합니다."}
    t = store.add_task(a["title"], _when(a, "due"))
    due = f" 기한은 {timeparse.speak_time(store.dt(t['due']))}입니다." if t["due"] else ""
    return {"ok": True, "say": f"할 일에 '{t['title']}'을(를) 추가했습니다.{due}", "data": t}


def list_tasks(a):
    ts = store.tasks()
    if not ts:
        return {"ok": True, "say": "남은 할 일이 없습니다. 깔끔하군요.", "data": []}
    head = ", ".join(t["title"] for t in ts[:5])
    more = f" 외 {len(ts) - 5}건" if len(ts) > 5 else ""
    return {"ok": True, "say": f"남은 할 일은 {len(ts)}건입니다. {head}{more}.", "data": ts}


def complete_task(a):
    t = store.complete_task(a.get("query", ""), a.get("done", True))
    if not t:
        return {"ok": False, "say": "해당하는 할 일을 찾지 못했습니다."}
    left = len(store.tasks())
    vault.daily_append(f"- {datetime.now():%H:%M} ✅ 완료: {t['title']}")
    return {"ok": True, "say": f"'{t['title']}' 완료 처리했습니다. 남은 할 일은 {left}건입니다." if t["done"]
            else f"'{t['title']}'을(를) 다시 미완료로 돌렸습니다.", "data": t}


def save_note(a):
    if not a.get("title") or not a.get("content"):
        return {"ok": False, "say": "노트 제목과 내용이 필요합니다."}
    r = vault.save_note(a["title"], a["content"], a.get("tags"), a.get("links"), a.get("append", True))
    return {"ok": True, "say": f"'{r['title']}' 노트{'를 만들었습니다' if r['created'] else '에 내용을 추가했습니다'}.", "data": r}


def memo(a):
    if not a.get("text"):
        return {"ok": False, "say": "메모할 내용이 없습니다."}
    vault.memo(a["text"])
    return {"ok": True, "say": "오늘 노트에 기록했습니다."}


def read_note(a):
    n = vault.read_note(a.get("title", ""))
    if not n:
        return {"ok": False, "say": f"'{a.get('title')}' 노트를 찾지 못했습니다."}
    return {"ok": True, "say": f"'{n['title']}' 노트를 열었습니다.", "data": n, "show_note": n["title"]}


def search_notes(a):
    rs = vault.search(a.get("query", ""), a.get("limit", 6))
    if not rs:
        return {"ok": True, "say": "관련된 노트를 찾지 못했습니다.", "data": []}
    return {"ok": True, "say": f"관련 노트 {len(rs)}건을 찾았습니다. " + ", ".join(r["title"] for r in rs[:4]) + ".",
            "data": [{k: r[k] for k in ("title", "snippet")} for r in rs], "show_search": a.get("query", "")}


def launch_app(a):
    ok, name = store.launch(a.get("name", ""), a.get("args"))
    if ok:
        return {"ok": True, "say": f"{name} 실행합니다."}
    return {"ok": False, "say": f"'{name}'은(는) 등록되지 않았거나 실행에 실패했습니다. 설정 탭에서 프로그램을 등록해 주십시오."}


def app_task(a):
    """연결된 앱을 켜고 화면을 보면서 마우스·키보드로 직접 작업한다 (시간이 걸려 뒤에서 진행, 끝나면 보고)."""
    from . import pilot
    kind, real, _ = store.resolve_app(a.get("name", ""))
    if kind != "app":
        return {"ok": False, "say": f"'{a.get('name', '')}'은(는) 연결된 앱이 아닙니다. 앱 탭에서 먼저 연결해 주십시오."}
    if not str(a.get("task") or "").strip():
        return {"ok": False, "say": "그 앱에서 무엇을 할지 알려 주십시오."}
    if pilot.busy():
        return {"ok": False, "say": "이미 다른 화면 조종 작업이 진행 중입니다."}
    import threading
    threading.Thread(target=pilot.run, args=(real, str(a["task"])), daemon=True).start()
    return {"ok": True, "say": f"{real}을(를) 열어 직접 조작하겠습니다. 멈추려면 '조종 중지'라고 하시거나 마우스를 화면 왼쪽 위 구석으로 밀어 주십시오."}


def app_stop(a):
    from . import pilot
    pilot.stop()
    return {"ok": True, "say": "화면 조종을 중지합니다."}


def open_url(a):
    ok = store.open_url(a.get("url", ""))
    return {"ok": ok, "say": "페이지를 열었습니다." if ok else "열 수 없는 주소입니다."}


def work_start(a):
    r = store.work_start(a.get("label", ""))
    if r["already"]:
        return {"ok": True, "say": f"이미 {store.fmt_min(r['current_min'])}째 업무 중입니다."}
    vault.daily_append(f"- {datetime.now():%H:%M} ▶ 업무 시작 {a.get('label', '')}")
    return {"ok": True, "say": f"업무 시작을 기록했습니다. 집중하시죠, {_t()}."}


def work_stop(a):
    s = store.work_stop()
    if not s:
        return {"ok": False, "say": "진행 중인 업무 기록이 없습니다."}
    st = store.work_state()
    vault.daily_append(f"- {datetime.now():%H:%M} ■ 업무 종료 ({store.fmt_min(s['minutes'])})")
    return {"ok": True, "say": f"수고하셨습니다. 이번 세션 {store.fmt_min(s['minutes'])}, 오늘 누적 {store.fmt_min(st['today_min'])}입니다."}


def work_report(a):
    now = datetime.now()
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    st = store.work_state()
    week = store.work_minutes(day0 - timedelta(days=now.weekday()), day0 + timedelta(days=1))
    say = f"오늘 근무 시간은 {store.fmt_min(st['today_min'])}, 이번 주 누적은 {store.fmt_min(week)}입니다."
    if st["working"]:
        say += f" 현재 세션은 {store.fmt_min(st['current_min'])}째입니다."
    return {"ok": True, "say": say, "data": {"today_min": st["today_min"], "week_min": week}}


def remember(a):
    if not a.get("fact"):
        return {"ok": False, "say": "기억할 내용이 없습니다."}
    vault.remember(a["fact"], "Goals" if a.get("kind") == "goal" else "Profile")
    return {"ok": True, "say": "기억해 두겠습니다."}


def learn_shortcut(a):
    cmds = [c for c in a.get("commands", []) if isinstance(c, dict) and c.get("action") in SHORTCUT_SAFE]
    if not a.get("phrase") or not cmds:
        return {"ok": False, "say": "단축 명령으로 등록할 수 없는 구성입니다."}
    store.learn_shortcut(a["phrase"], cmds)
    return {"ok": True, "say": f"'{a['phrase']}' 명령을 학습했습니다. 다음부터는 바로 처리합니다."}


def next_action(a):
    """게으름 방지: 지금 당장 할 '한 가지'만 짚어 준다."""
    now = datetime.now()
    T = _t()
    soon = store.events_between(now - timedelta(minutes=5), now + timedelta(hours=1))
    if soon:
        e = soon[0]
        return {"ok": True, "say": f"{timeparse.speak_time(store.dt(e['start']))}에 '{e['title']}' 일정이 있습니다. 지금은 그 준비가 우선입니다."}
    ts = store.tasks()
    if not ts:
        return {"ok": True, "say": f"등록된 할 일이 없습니다, {T}. 오늘 꼭 끝낼 일 한 가지만 말씀해 주십시오. 제가 기록하겠습니다."}
    over = [t for t in ts if t["due"] and store.dt(t["due"]) < now]
    t = (over or ts)[0]
    pre = "기한이 지난 " if over else ""
    tail = "" if store.work_state()["working"] else " '일 시작'이라고 말씀하시면 시간도 재겠습니다."
    return {"ok": True, "say": f"지금 할 일은 하나입니다. {pre}'{t['title']}'. 딱 5분만 먼저 시작해 보시죠.{tail}", "data": t}


def office_order(a):
    """큰 일은 오피스 직원들에게 맡긴다. CEO Fairy가 배분·검토하고 끝나면 보고한다."""
    from . import office
    if not a.get("title"):
        return {"ok": False, "say": "맡길 업무의 내용이 필요합니다."}
    j = office.order(a["title"], a.get("detail", ""), a.get("folder", ""), meeting=bool(a.get("meeting")), staff=str(a.get("staff") or ""))
    how = "회의를 열어 나눈 뒤 진행하고" if j["meeting"] and not j["assign"] else "지정하신 직원에게 맡기고" if j["assign"] else "직원에게 배분하고"
    return {"ok": True, "say": f"'{j['title']}' 업무를 오피스에 접수했습니다. {how}, 끝나면 보고드리겠습니다.", "data": {"id": j["id"]}}


def office_answer(a):
    from . import office
    wait = [j for j in office.load()["jobs"] if j["status"] == "waiting"]
    if not wait:
        return {"ok": False, "say": "답변을 기다리는 업무가 없습니다."}
    if not a.get("text"):
        return {"ok": False, "say": "답변 내용이 필요합니다."}
    office.answer(wait[0]["id"], a["text"])
    return {"ok": True, "say": f"'{wait[0]['title']}' 업무에 답변을 전달했습니다. 이어서 진행합니다."}


def office_status(a):
    from . import office
    o = office.summary()
    run = [j for j in o["jobs"] if j["status"] in ("queued", "running", "review")]
    wait = [j for j in o["jobs"] if j["status"] == "waiting"]
    say = f"회사는 레벨 {o['level']}, {o['title']}입니다. 직원 {len(o['staff'])}명, 완수한 업무 {o['done']}건, 누적 지식 {o['lessons']}건."
    say += f" 진행 중인 업무는 {len(run)}건" + (": " + ", ".join(j["title"] for j in run[:3]) if run else "") + "입니다."
    if wait:
        say += f" 확인이 필요한 업무가 {len(wait)}건 있습니다. {wait[0]['question'][:120]}"
    return {"ok": True, "say": say}


def register_app(a):  # UI(사용자 본인) 전용 — Claude 도구에는 노출하지 않는다
    if not a.get("name") or not a.get("cmd"):
        return {"ok": False, "say": "이름과 실행 경로가 필요합니다."}
    store.register_app(a["name"], a["cmd"], a.get("desc", ""))
    return {"ok": True, "say": f"'{a['name']}' 프로그램을 등록했습니다."}


def remove_app(a):
    ok = store.remove_app(a.get("name", ""))
    return {"ok": ok, "say": "삭제했습니다." if ok else "해당 프로그램이 없습니다."}


ACTIONS = {f.__name__: f for f in (
    add_event, list_events, delete_event, add_task, list_tasks, complete_task, save_note, memo, read_note,
    search_notes, launch_app, open_url, work_start, work_stop, work_report, remember, learn_shortcut,
    next_action, app_task, app_stop, office_order, office_answer, office_status, register_app, remove_app)}
USER_ONLY = {"register_app", "remove_app"}
SHORTCUT_SAFE = set(ACTIONS) - USER_ONLY - {"learn_shortcut", "delete_event", "office_order", "office_answer", "app_task"}


def execute(action: str, args: dict | None = None, from_ai: bool = False) -> dict:
    fn = ACTIONS.get(action)
    if not fn or (from_ai and action in USER_ONLY):
        return {"ok": False, "say": f"알 수 없는 명령입니다: {action}"}
    try:
        r = fn(args or {})
    except Exception as e:  # 실행 실패는 대화로 돌려준다
        r = {"ok": False, "say": f"명령 실행 중 오류가 발생했습니다: {e}"}
    r["action"] = action
    a = args or {}
    touched = [str(a[k]) for k in ("title", "query", "name") if a.get(k)] + ([str(r["show_note"])] if r.get("show_note") else [])
    touched += [x["title"] for x in (r.get("show_search") or []) if isinstance(x, dict) and x.get("title")][:6]
    pulse.emit("action", action=action, ok=r["ok"], titles=touched, from_ai=from_ai)
    return r
