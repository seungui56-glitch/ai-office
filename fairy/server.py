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

from . import actions, brain, config, nudge, router, store, vault

clients: set[asyncio.Queue] = set()
pending: list[dict] = []  # 접속한 화면이 없을 때 쌓아 두는 알림


def broadcast(msg: dict) -> None:
    if not clients:
        pending.append(msg)
        del pending[:-5]
    for q in list(clients):
        q.put_nowait(msg)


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
    task = asyncio.create_task(_ticker())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    """이 PC(루프백)는 그대로 통과, 다른 기기는 접속 키가 있어야 한다."""
    if request.url.path.startswith("/api/"):
        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1", "localhost"):
            key = request.headers.get("x-fairy-key") or request.query_params.get("key") or ""
            if not hmac.compare_digest(key, config.access_key()):
                return JSONResponse({"error": "unauthorized"}, status_code=401)
        if request.method == "POST" and "application/json" not in request.headers.get("content-type", ""):
            return JSONResponse({"error": "bad content-type"}, status_code=415)  # 다른 사이트의 폼 전송 차단
    return await call_next(request)


def _json(o):
    return json.loads(json.dumps(o, ensure_ascii=False, default=str))


def handle(text: str) -> dict:
    """말 한마디 처리: 학습된 단축 → 로컬 규칙 → (필요할 때만) Claude."""
    text = text.strip()[:2000]
    cmds = router.route(text)
    if cmds is not None:
        results, source = [], "local"
        for c in cmds:
            if c.get("learned"):
                source = "learned"
            if c["action"] == "_say":
                results.append({"ok": True, "say": c["args"]["text"], "action": "_say"})
            else:
                results.append(actions.execute(c["action"], c.get("args")))
        store.add_usage(local=1)
        out = {"say": " ".join(r["say"] for r in results), "source": source,
               "executed": [{"action": r["action"], "ok": r["ok"]} for r in results if r["action"] != "_say"]}
        for r in results:
            out.update({k: r[k] for k in ("show_note", "show_search") if k in r})
    else:
        out = brain.think(router.strip_wake(text))
        out["source"] = "claude"
    vault.log_exchange(text, out["say"], out["source"])
    return _json(out)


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
        "claude": brain.client() is not None, "model": s["model"],
        "apps": store.apps(), "builtin": sorted(list(store.BUILTIN) + list(store.SITES)),
        "shortcuts": [{"phrase": x["phrase"], "uses": x["uses"]} for x in store.shortcuts()],
        "settings": s, "vault": str(config.VAULT),
    })


@app.get("/api/hello")
def api_hello():
    """화면을 열 때 호출 — 그날 첫 접속이면 브리핑을 돌려준다."""
    day = f"{datetime.now():%Y-%m-%d}"
    st = config.load_json("hello.json", {})
    first = st.get("date") != day
    if first:
        config.save_json("hello.json", {"date": day})
    out = {"say": nudge.greeting() if first else "", "pending": list(pending)}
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
def api_settings(body: dict):
    return config.update_settings(body)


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
