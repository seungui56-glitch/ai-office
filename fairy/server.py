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

from . import actions, brain, config, core, nudge, office, store, vault

clients: set[asyncio.Queue] = set()
pending: list[dict] = []  # 접속한 화면이 없을 때 쌓아 두는 알림


def broadcast(msg: dict) -> None:
    if not clients:
        pending.append(msg)
        del pending[:-5]
    for q in list(clients):
        q.put_nowait(msg)


_loop_ref: list = []
EMBEDDED = False          # 데스크톱 프로그램 안에서 돌 때는 알림을 프로그램이 맡는다


def _office_event(kind, d):
    """오피스의 보고(완료·확인 요청)를 접속한 화면에 알림으로 보낸다."""
    if kind in ("done", "ask") and isinstance(d, dict) and d.get("text") and _loop_ref:
        _loop_ref[0].call_soon_threadsafe(broadcast, {"type": "nudge", "mood": "alert", "say": d["text"]})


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
        office.listeners.append(_office_event)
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


@app.post("/api/command")
def api_command(body: dict):
    if not isinstance(body.get("text"), str) or not body["text"].strip():
        raise HTTPException(400, "text required")
    out = handle(body["text"])
    broadcast({"type": "state"})
    return out


@app.post("/api/action")
def api_action(body: dict):
    """UI 버튼용 직접 실행 (체크박스, 업무 시작 버튼, 프로그램 등록 등)."""
    r = actions.execute(str(body.get("action")), body.get("args") if isinstance(body.get("args"), dict) else {})
    broadcast({"type": "state"})
    return _json(r)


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
            while not await request.is_disconnected():
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=20)
                    yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            clients.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/")
def index():
    return FileResponse(config.WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=config.WEB_DIR), name="web")
