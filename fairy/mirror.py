"""보조 PC: 화면의 모든 기능을 본체(노트북)의 데이터와 실행으로 돌린다.

화면 코드는 그대로 두고, 화면이 부르는 함수(오피스·일정·노트·뇌 그래프·앱 상태 …)를 본체에 부탁하는 함수로 바꿔 끼운다.
본체에서 일어나는 일(질문 처리·직원 작업·앱 조종)은 실시간 신호로 받아 이 PC의 화면에 그대로 다시 흘려보낸다.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

from . import remote

# 본체에 부탁할 함수들 (본체 server._rpc_table 과 같은 이름)
PROXY = {
    "office": ["summary", "load", "answer", "cancel", "retry", "switch", "hire", "fire", "equip", "remove_company", "order", "add_company"],
    "store": ["tasks", "done_today", "work_state", "usage_today", "apps", "shortcuts", "events_between"],
    "vault": ["search", "read_note"],
    "graph": ["build"],
    "brain": ["backend_info", "reflect"],
    "applogin": ["model_info"],
    "pilot": ["windows", "is_running", "busy", "stop"],
    "actions": ["execute"],
}
installed = False
_cache: dict = {}                 # 자주 그리는 화면용 짧은 캐시 (오피스 요약)
_lock = threading.Lock()


class RemoteError(RuntimeError):
    pass


def call(fn: str, *args, **kw):
    body = json.loads(json.dumps({"fn": fn, "args": list(args), "kw": kw}, default=lambda o: o.isoformat(sep=" ") if isinstance(o, datetime) else str(o)))
    try:
        r = remote.call("/api/rpc", body, timeout=60)
    except RuntimeError as e:
        raise RemoteError(str(e))
    if not r.get("ok"):
        raise RemoteError(r.get("error") or "본체에서 처리하지 못했습니다")
    return r.get("v")


def _proxy(name: str):
    def f(*args, **kw):
        return call(name, *args, **kw)
    f.__name__ = name.split(".")[-1]
    return f


def _office_summary(cid=None):
    """오피스 화면은 신호가 올 때마다 다시 그린다 → 1.5초 안의 같은 요청은 받아 둔 것을 쓴다."""
    with _lock:
        hit = _cache.get(("summary", cid))
        if hit and time.time() - hit[0] < 1.5:
            return hit[1]
    v = call("office.summary", cid)
    with _lock:
        _cache[("summary", cid)] = (time.time(), v)
    return v


def _forget():
    with _lock:
        _cache.clear()


def _wrap_changing(name: str):
    """상태를 바꾸는 부탁 뒤에는 받아 둔 화면 정보를 버린다."""
    base = _proxy(name)

    def f(*args, **kw):
        try:
            return base(*args, **kw)
        finally:
            _forget()
    return f


def install() -> None:
    """보조 PC로 켜질 때 한 번: 화면이 부르는 함수들을 본체에 부탁하는 함수로 바꿔 끼운다."""
    global installed
    if installed:
        return
    from . import actions, applogin, brain, core, graph, nudge, office, pilot, store, vault
    mods = {"office": office, "store": store, "vault": vault, "graph": graph, "brain": brain, "applogin": applogin,
            "pilot": pilot, "actions": actions}
    for mod, names in PROXY.items():
        for n in names:
            full = f"{mod}.{n}"
            setattr(mods[mod], n, _wrap_changing(full) if mod in ("office", "actions", "pilot") and n not in ("load", "windows", "is_running", "busy") else _proxy(full))
    office.summary = _office_summary
    office.start = lambda: None                      # 오피스 업무는 본체에서만 돈다
    office.shutdown = lambda: None
    core.handle = lambda text: remote.command(text)  # 말한 것은 본체에서 처리 (본체 화면에 "📡 이 PC에서"로 표시)
    nudge.hello = lambda: (remote.call("/api/hello", timeout=20) or {}).get("say", "")
    nudge.tick = lambda: []                          # 먼저 말 걸기는 본체가 보내 준다

    def no_register(*_a, **_k):
        raise RemoteError("프로그램 연결은 본체(노트북)에서 해 주십시오.")
    store.register_app = no_register
    installed = True


def dispatch(msg: dict) -> str:
    """본체 신호 하나를 이 PC의 화면으로 흘려보낸다. 화면이 따로 처리할 것이면 그 종류를 돌려준다 (nudge·state)."""
    from . import office, pilot, pulse
    t = msg.get("type")
    if t == "ev":
        live = msg.get("live") or {}
        for mod, key in ((office, "office"), (pilot, "pilot")):
            if isinstance(live.get(key), dict):
                mod.live.clear(); mod.live.update(live[key])
        src, kind, d = msg.get("src"), str(msg.get("kind") or ""), msg.get("d") or {}
        if src == "office":
            _forget()
        lst = {"office": office.listeners, "pilot": pilot.listeners, "pulse": pulse.listeners}.get(src, [])
        for fn in list(lst):
            try:
                fn(kind, d)
            except Exception:
                pass
        return ""
    if t == "nudge" and msg.get("from"):             # 오피스·앱 조종 보고는 위 신호로 이미 화면에 나왔다
        return ""
    if t == "office":
        _forget()
        return ""
    return t or ""
