"""HTTP 서버: 웹 UI + 명령 API + 실시간 알림(SSE)."""
from __future__ import annotations

import asyncio
import hmac
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import actions, brain, config, core, nudge, office, pilot, store, vault

clients: set[asyncio.Queue] = set()
pending: list[dict] = []  # 접속한 화면이 없을 때 쌓아 두는 알림


def broadcast(msg: dict) -> None:
    if not clients and msg.get("type") == "nudge":   # 화면이 없을 때는 알림만 모아 둔다 (대화는 /api/history 가 따로 남긴다)
        pending.append(msg)
        del pending[:-5]
    for q in list(clients):
        q.put_nowait(msg)


_loop_ref: list = []
_chat: list = []          # 어느 기기에서 나눈 대화든 모아 둔다 → 모든 기기가 같은 대화를 본다 (최근 80개, 파일에도 남김)


def _chat_load() -> list:
    if not _chat:
        _chat.extend(config.load_json("chat.json", [])[-80:])
    return _chat


def record_chat(dev: str, text: str, out: dict, cid: str = "") -> dict:
    """대화 한 번(말 + Fairy의 대답)을 기록하고 연결된 모든 기기에 바로 알린다."""
    import uuid
    e = {"id": uuid.uuid4().hex[:10], "at": datetime.now().strftime("%H:%M"), "dev": dev[:30], "me": text[:2000],
         "say": str(out.get("say", ""))[:4000], "src": out.get("source", ""), "cid": cid[:40]}
    log = _chat_load(); log.append(e); del log[:-80]
    try:
        config.save_json("chat.json", log)
    except Exception:
        pass
    if _loop_ref:
        _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "chat", **e})
    return e


EMBEDDED = False          # 데스크톱 프로그램 안에서 돌 때는 알림을 프로그램이 맡는다


def _relay(src: str, kind: str, d) -> None:
    """본체에서 일어난 일을 그대로 보조 기기에 넘긴다 → 보조 PC의 뇌·오피스·앱 화면이 실시간으로 같이 움직인다."""
    if not _loop_ref or not clients:
        return
    msg = {"type": "ev", "src": src, "kind": kind, "d": d if isinstance(d, dict) else {},
           "live": {"office": dict(office.live), "pilot": dict(pilot.live)}}
    _loop_ref[0].call_soon_threadsafe(broadcast, msg)


def _office_event(kind, d):
    """오피스의 보고(완료·확인 요청)를 접속한 화면에 알림으로 보낸다."""
    if not isinstance(d, dict):
        return
    _relay("office", kind, d)
    if kind in ("done", "ask") and d.get("text") and _loop_ref:
        _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "nudge", "mood": "alert", "say": d["text"], "from": "office"})
    elif kind == "report":
        note_activity(f"[{d['who']}] {d['text']}")
    if kind in ("state", "report", "done") and _loop_ref:
        _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "office"})


def _pilot_event(kind, d):
    _relay("pilot", kind, d)
    note_activity(f"{d['app']} 조종 {d['n']}: {d['say']}" if kind == "step" else d.get("say", ""))
    if kind == "done" and _loop_ref:
        _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "nudge", "mood": "alert", "say": d["say"], "from": "pilot"})


def _pulse_event(kind, d):
    from . import pulse
    _relay("pulse", kind, d)
    if kind == "ask":
        note_activity("▶ " + d["text"])
    elif kind == "action":
        note_activity(("명령 실행: " if d["ok"] else "명령 실패: ") + pulse.ACTION_KO.get(d["action"], d["action"]))
    elif kind == "route":
        note_activity("로컬 규칙으로 처리" if d["source"] == "local" else "Claude에게 명령 생성을 요청")
    elif kind == "model":
        note_activity(f"모델 전환: {d['main']} → {d['now']}" + (" (한도 해제, 원래 모델로 복귀)" if d.get("back") else " (주 모델 한도)"))


async def _ticker():
    while True:
        try:
            for n in await asyncio.to_thread(nudge.tick):
                broadcast({"type": "nudge", **n})
            broadcast({"type": "state"}) if clients else None
        except Exception as e:  # 알림 엔진이 죽어도 서버는 계속 돈다
            print("[nudge]", e)
        await asyncio.sleep(60 - datetime.now().second % 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    _loop_ref[:] = [asyncio.get_running_loop()]
    if _office_event not in office.listeners:
        from . import pulse
        office.listeners.append(_office_event); pilot.listeners.append(_pilot_event); pulse.listeners.append(_pulse_event)
    task = None if EMBEDDED else asyncio.create_task(_ticker())
    yield
    if task:
        task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """이 PC(루프백)는 그대로 통과, 다른 기기는 접속 키가 있어야 한다."""
    if request.url.path.startswith("/api/"):
        if not is_local(request):
            key = request.headers.get("x-fairy-key") or request.query_params.get("key") or ""
            if not hmac.compare_digest(key, config.access_key()):
                return JSONResponse({"error": "unauthorized"}, status_code=401)
        if request.method == "POST" and "application/json" not in request.headers.get("content-type", ""):
            return JSONResponse({"error": "bad content-type"}, status_code=415)  # 다른 사이트의 폼 전송 차단
    return await call_next(request)


def is_local(request: Request) -> bool:
    """이 PC에서 직접 온 요청인가. 터널(cloudflared·ssh)을 거친 요청은 루프백으로 들어오지만 전달 헤더가 붙어 있다."""
    host = request.client.host if request.client else ""
    fwd = any(h in request.headers for h in ("cf-connecting-ip", "x-forwarded-for", "x-forwarded-host", "forwarded", "x-real-ip", "cf-ray"))
    return host in ("127.0.0.1", "::1", "localhost") and not fwd


_json = core.to_json
handle = core.handle


on_remote = None          # 다른 기기에서 온 명령을 본체 화면에도 보여 주는 콜백 (device, text, reply)
activity: list[dict] = []  # 최근 처리 기록 (다른 기기 화면에 그대로 보여 준다)


def note_activity(text: str) -> None:
    item = {"at": datetime.now().strftime("%H:%M:%S"), "text": str(text)[:200]}
    activity.append(item); del activity[:-60]
    if _loop_ref:
        try:
            _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "activity", **item})
        except RuntimeError:
            pass


def _device(request: Request) -> str:
    from urllib.parse import unquote
    ua = request.headers.get("user-agent", "")
    return unquote(request.headers.get("x-fairy-device", ""))[:30] or ("휴대폰" if "Mobile" in ua else "다른 기기")


@app.post("/api/command")
def api_command(body: dict, request: Request):
    if not isinstance(body.get("text"), str) or not body["text"].strip():
        raise HTTPException(400, "text required")
    out = handle(body["text"])               # 어디서 말했든 실행은 이 본체에서
    local = is_local(request)
    if on_remote and not local:
        on_remote(_device(request), body["text"], out)
    record_chat("본체 브라우저" if local else _device(request), body["text"], out, request.headers.get("x-fairy-client", ""))
    broadcast({"type": "state"})
    return out


@app.get("/api/office")
def api_office():
    return _json(office.summary())


@app.post("/api/office")
def api_office_do(body: dict):
    op, jid = body.get("op"), str(body.get("job") or "")
    if op == "order" and str(body.get("title") or "").strip():
        t = str(body["title"]).strip()
        office.order(t.split("\n")[0], t, meeting=bool(body.get("meeting")), staff=str(body.get("staff") or ""))
    elif op == "answer":
        office.answer(jid, str(body.get("text") or ""))
    elif op == "cancel":
        office.cancel(jid)
    elif op == "retry":
        office.retry(jid)
    elif op == "switch":
        office.switch(str(body.get("company") or ""))
    else:
        raise HTTPException(400, "bad op")
    return _json(office.summary())


def _remote_action(action, args=None):
    if str(action) in ("register_app", "remove_app"):
        return {"ok": False, "say": "프로그램 연결과 해제는 본체에서만 할 수 있습니다.", "action": action}
    r = actions.execute(str(action), args if isinstance(args, dict) else {})
    broadcast({"type": "state"})
    return r


def _rpc_table() -> dict:
    """보조 PC가 본체에 대신 부탁할 수 있는 일 (휴대폰 화면에서 할 수 있는 일과 같은 범위).
    프로그램 연결·설정 변경은 없고, 작업 폴더 경로는 받지 않는다 (보조 PC의 경로는 본체에서 의미가 없다)."""
    from . import graph, applogin
    return {
        "office.summary": office.summary, "office.load": office.load, "office.answer": office.answer, "office.cancel": office.cancel,
        "office.retry": office.retry, "office.switch": office.switch, "office.hire": office.hire, "office.fire": office.fire,
        "office.equip": office.equip, "office.remove_company": office.remove_company,
        "office.order": lambda title, detail="", folder="", meeting=False, staff="", cid=None: office.order(title, detail, "", bool(meeting), str(staff or ""), cid),
        "office.add_company": lambda name, team_id="", project="": office.add_company(name, team_id, ""),
        "store.tasks": store.tasks, "store.done_today": store.done_today, "store.work_state": store.work_state,
        "store.usage_today": store.usage_today, "store.apps": store.apps, "store.shortcuts": store.shortcuts,
        "store.events_between": lambda a, b: store.events_between(store.dt(a), store.dt(b)),
        "vault.search": vault.search, "vault.read_note": vault.read_note, "graph.build": graph.build,
        "brain.backend_info": brain.backend_info, "brain.reflect": brain.reflect, "applogin.model_info": applogin.model_info,
        "pilot.windows": pilot.windows, "pilot.is_running": pilot.is_running, "pilot.busy": pilot.busy, "pilot.stop": pilot.stop,
        "actions.execute": _remote_action,
    }


@app.post("/api/rpc")
def api_rpc(body: dict):
    """보조 PC 화면의 모든 기능이 본체의 데이터·실행으로 동작하도록 (정해 둔 함수만)."""
    fn, args, kw = str(body.get("fn") or ""), body.get("args") or [], body.get("kw") or {}
    table = _rpc_table()
    if fn not in table or not isinstance(args, list) or not isinstance(kw, dict):
        raise HTTPException(400, "not allowed")
    try:
        v = table[fn](*args, **kw)
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}
    return JSONResponse({"ok": True, "v": json.loads(json.dumps(v, ensure_ascii=False, default=str))})


@app.get("/api/apps")
def api_apps():
    titles = pilot.windows()
    return {"apps": [{"name": n, "cmd": a["cmd"], "running": pilot.is_running(n, titles), "doing": pilot.live.get(n, "")} for n, a in store.apps().items()],
            "busy": pilot.busy(), "activity": activity[-30:], "screen": config.settings()["remote_screen"]}


@app.get("/api/screen")
def api_screen():
    """본체 화면 한 장 (연결된 기기에서 본체가 무엇을 하는지 본다)."""
    if not config.settings()["remote_screen"]:
        raise HTTPException(403, "screen sharing off")
    import io
    from fastapi.responses import Response
    try:
        from PIL import ImageGrab
        im = ImageGrab.grab().convert("RGB")
    except Exception as e:
        raise HTTPException(503, f"screen unavailable: {e}")
    im.thumbnail((1280, 1280)); buf = io.BytesIO(); im.save(buf, "JPEG", quality=55)
    return Response(buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/api/action")
def api_action(body: dict, request: Request):
    """UI 버튼용 직접 실행 (체크박스, 업무 시작 버튼, 프로그램 등록 등)."""
    if str(body.get("action")) in ("register_app", "remove_app") and not is_local(request):
        return {"ok": False, "say": "프로그램 연결과 해제는 본체에서만 할 수 있습니다.", "action": body.get("action")}   # 밖에서 실행 명령을 심지 못하게
    r = actions.execute(str(body.get("action")), body.get("args") if isinstance(body.get("args"), dict) else {})
    broadcast({"type": "state"})
    return _json(r)


@app.post("/api/phone/sync")
def api_phone_sync(body: dict):
    """휴대폰 앱이 단독 모드(PC 꺼짐)에서 나눈 대화와 가계부를, PC가 켜졌을 때 넘긴다. 같은 대화를 두 번 받아도 한 번만 남긴다."""
    seen = {e.get("cid") for e in _chat_load() if e.get("cid")}
    n = 0
    for c in (body.get("chats") or [])[:60]:
        if not isinstance(c, dict) or not isinstance(c.get("me"), str) or not c["me"].strip():
            continue
        cid = str(c.get("id", ""))[:40]
        if cid and cid in seen:
            continue
        record_chat("휴대폰 (단독)", c["me"], {"say": str(c.get("say", "")), "source": "phone"}, cid)
        seen.add(cid); n += 1
    b = body.get("budget")
    if isinstance(b, dict) and b.get("level"):
        config.save_json("phone_budget.json", b)
        try:
            _budget_note(b)
        except Exception:
            pass
    return {"ok": True, "chats": n}


def _budget_note(b: dict) -> None:
    """휴대폰 가계부 → 볼트의 Fairy/가계부.md (Obsidian에서 보고, Fairy도 찾아 읽을 수 있게)"""
    won = lambda v: f"{int(v or 0):,}원"
    day = lambda t: datetime.fromtimestamp(int(t) / 1000).strftime("%m/%d %H:%M")
    cfg = b.get("cfg") or {}
    lines = ["# 가계부 (휴대폰에서 자동 기록)", "", f"갱신: {datetime.now():%Y-%m-%d %H:%M}", "",
             f"- **남은 돈: {won(b.get('remaining'))}** ({b.get('days', 0)}일 남음, 하루 {won(b.get('perDay'))})",
             f"- 쓸 수 있는 돈 {won(b.get('usable'))} = 월급 {won(b.get('salary'))} − 대출·고정 {won(b.get('loans'))} − 구독 {won(b.get('subs'))} − 비상금 {won(b.get('emergency'))}",
             f"- 이번 기간 결제 {won(b.get('spent'))}", ""]
    for k, title in (("loans", "대출 상환·고정 지출"), ("subs", "구독")):
        items = cfg.get(k) or []
        if items:
            lines += [f"## {title}"] + [f"- {str(x.get('n', ''))[:30]} {won(x.get('a'))}" for x in items[:40] if isinstance(x, dict)] + [""]
    pays = [x for x in (b.get("pays") or [])[:60] if isinstance(x, dict)]
    if pays:
        lines.append("## 이번 기간 결제")
        for x in pays:
            tag = " (취소)" if x.get("x") else (f" (구독: {x.get('sub')})" if x.get("sub") else "")
            lines.append(f"- {day(x.get('t', 0))} {won(x.get('a'))}{tag} — {str(x.get('m', ''))[:80]}")
    f = config.VAULT / "Fairy" / "가계부.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")


@app.get("/api/history")
def api_history(after: str = ""):
    """지금까지 나눈 대화 (after=마지막으로 본 id 이후만). 연결이 잠깐 끊겼던 기기가 놓친 대화를 채운다."""
    log = list(_chat_load())
    if after:
        ids = [e["id"] for e in log]
        log = log[ids.index(after) + 1:] if after in ids else log
    return JSONResponse(log[-40:])


@app.get("/api/graph")
def api_graph():
    """뇌 지도 (휴대폰 화면의 눈 주변 브레인맵용)."""
    from . import graph
    return JSONResponse(graph.build())


@app.get("/api/state")
def api_state():
    now = datetime.now()
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    s = config.settings()
    return _json({
        "now": now.isoformat(timespec="seconds"), "title": s["user_title"],
        "events": store.events_between(day0, day0 + timedelta(days=7)),
        "tasks": store.tasks() + store.done_today(), "work": store.work_state(),
        "usage": store.usage_today(), "budget": s["daily_token_budget"],
        "claude": brain.backend_info(), "model": s["model"],
        "apps": store.apps(), "builtin": sorted(list(store.BUILTIN) + list(store.SITES)),
        "shortcuts": [{"phrase": x["phrase"], "uses": x["uses"]} for x in store.shortcuts()],
        "settings": {k: v for k, v in s.items() if k != "telegram_token"}, "vault": str(config.VAULT),
        "office": office.summary(),
    })


@app.get("/api/hello")
def api_hello():
    """화면을 열 때 호출 — 그날 첫 접속이면 브리핑을 돌려준다."""
    out = {"say": nudge.hello(), "pending": list(pending)}
    pending.clear()
    return out


@app.get("/api/notes")
def api_notes(q: str = ""):
    return vault.search(q, 40)


@app.get("/api/note")
def api_note(title: str):
    n = vault.read_note(title)
    if not n:
        raise HTTPException(404, "not found")
    return n


@app.post("/api/settings")
def api_settings(body: dict, request: Request):
    if not is_local(request):
        body = {k: v for k, v in body.items() if k not in config.LOCAL_ONLY}
    return {k: v for k, v in config.update_settings(body).items() if k != "telegram_token"}


@app.post("/api/reflect")
def api_reflect(body: dict):
    return _json(brain.reflect())


@app.get("/api/events")
async def api_events(request: Request):
    q: asyncio.Queue = asyncio.Queue()
    clients.add(q)

    async def gen():
        try:
            yield "retry: 3000\n\n"
            from . import updater
            yield f"data: {json.dumps({'type': 'ver', 'v': updater.disk_version()})}\n\n"   # 접속하자마자 본체 버전을 알린다
            while not await request.is_disconnected():
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20)
                    yield f"data: {json.dumps(msg, ensure_ascii=False, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            clients.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/update/manifest")
def api_update_manifest():
    """보조 PC 업데이트용: 본체에 깔린 파일 목록 (보조 PC는 GitHub 대신 여기서 받아 본체와 같은 버전이 된다)."""
    from . import updater
    return JSONResponse(updater.local_manifest())


@app.get("/api/update/file")
def api_update_file(p: str = ""):
    from fastapi.responses import Response
    from . import updater
    b = updater.local_file(p)
    if b is None:
        return JSONResponse({"error": "not found"}, status_code=404)
    return Response(b, media_type="application/octet-stream")


def announce_version() -> None:
    """본체 버전을 연결된 기기에 알린다 (새 버전을 받았을 때) → 보조 PC가 바로 따라 업데이트한다."""
    from . import updater
    if _loop_ref and clients:
        _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "ver", "v": updater.disk_version()})


@app.get("/health")
def health():
    """연결 확인용 (키 없이도 됨, 아무 정보도 내주지 않는다): 휴대폰 앱이 'PC에 닿는지'와 '키가 맞는지'를 나눠 알려 줄 때 쓴다."""
    from . import __version__
    return {"ok": True, "app": "Fairy", "version": __version__}


@app.get("/fairy-proof")
def fairy_proof(n: str = ""):
    """연동 아이디로 이 본체를 찾아온 기기에게: 접속 키를 아는 진짜 본체임을 증명한다 (키 자체는 보내지 않는다)."""
    import re as _re
    from . import tunnel
    url = tunnel.st.get("url") or ""
    if not _re.fullmatch(r"[0-9a-f]{16,64}", n) or not url:
        return JSONResponse({"error": "bad request"}, status_code=400)
    return {"proof": tunnel.proof(config.access_key(), n, url)}


@app.get("/")
def index():
    return FileResponse(config.WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=config.WEB_DIR), name="web")
