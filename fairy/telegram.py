"""텔레그램 봇 연동 — 휴대폰 메신저로 Fairy에게 말하고 보고받기 (롱폴링, PC로 들어오는 포트 불필요).

ai-office의 lib/telegram.js를 옮긴 것. 처음에는 "/start 접속키"로 주인을 등록하고, 그 뒤로는 등록된 채팅만 듣는다.
"""
from __future__ import annotations

import hmac
import json
import os
import threading
import time
import urllib.request

from . import config

API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
_gen = 0
status = {"bot": "", "error": "", "running": False}
on_text = None            # 받은 글을 처리해 답할 함수 (str) -> str


def _call(token: str, method: str, body: dict | None = None, timeout: int = 15):
    req = urllib.request.Request(f"{API}/bot{token}/{method}", data=json.dumps(body or {}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read())
    if not j.get("ok"):
        raise RuntimeError(j.get("description") or "요청 실패")
    return j["result"]


def send(text: str) -> None:
    s = config.settings()
    if not s["telegram_token"] or not s["telegram_chat"] or not str(text).strip():
        return

    def job():
        try:
            _call(s["telegram_token"], "sendMessage", {"chat_id": s["telegram_chat"], "text": str(text)[:3900],
                                                       "disable_web_page_preview": True})
        except Exception as e:
            status["error"] = f"전송 실패: {str(e)[:100]}"
    threading.Thread(target=job, daemon=True).start()


def start() -> None:
    """토큰이 바뀌면 다시 부른다."""
    global _gen
    _gen += 1
    my = _gen
    token = config.settings()["telegram_token"]
    status.update(bot="", error="", running=bool(token))
    if token:
        threading.Thread(target=_loop, args=(my, token), daemon=True).start()


def stop() -> None:
    global _gen
    _gen += 1
    status["running"] = False


def handle_update(token: str, u: dict) -> None:
    m = u.get("message") or {}
    if not m.get("text") or (m.get("chat") or {}).get("type") != "private":
        return
    chat, text = str(m["chat"]["id"]), m["text"].strip()
    owner = config.settings()["telegram_chat"]
    if not owner:                                  # 아직 주인이 없다: "/start 접속키"로 등록
        key = text.removeprefix("/start").strip()
        if key and hmac.compare_digest(key.encode(), config.access_key().encode()):
            config.update_settings({"telegram_chat": chat})
            reply = "✅ 등록 완료. 이제 이 채팅으로 Fairy에게 말씀하십시오.\n/도움말 로 사용법을 볼 수 있습니다."
        else:
            reply = "Fairy 접속 키를 붙여서 보내 주십시오.\n예: /start 접속키  (키는 Fairy 설정 탭에 있습니다)"
        _call(token, "sendMessage", {"chat_id": chat, "text": reply})
        return
    if chat != owner:
        return                                     # 등록된 주인 외에는 무시
    try:
        reply = on_text(text) if on_text else ""
    except Exception as e:
        reply = f"⚠️ {e}"
    if reply:
        _call(token, "sendMessage", {"chat_id": chat, "text": str(reply)[:3900], "disable_web_page_preview": True})


def _loop(my: int, token: str) -> None:
    try:
        status["bot"] = _call(token, "getMe").get("username", "")
    except Exception as e:
        status["error"] = f"봇 토큰 확인 실패: {str(e)[:100]}"
    offset = 0
    while my == _gen:
        try:
            ups = _call(token, "getUpdates", {"offset": offset, "timeout": 40, "allowed_updates": ["message"]}, timeout=55)
            status["error"] = ""
            for u in ups:
                offset = u["update_id"] + 1
                handle_update(token, u)
        except Exception as e:
            if my != _gen:
                return
            status["error"] = str(e)[:120]
            time.sleep(10)
