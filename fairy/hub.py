"""바깥과의 연결을 한데 묶는다: 텔레그램, 인터넷 연동(내장 웹 서버 + 터널), 자동 업데이트."""
from __future__ import annotations

import socket
import threading
import time

from . import actions, config, core, office, telegram, tunnel, updater

HELP = ("사용법\n· 그냥 글을 보내면 Fairy가 듣고 처리합니다 (일정·할 일·메모·질문 모두)\n· /업무 내용 → 오피스에 업무 지시\n· @이름 내용 → 그 직원에게 지시\n"
        "· /회의 내용 → 회의 후 나눠서 진행\n· /상태  /목록\n· /답 내용 → 직원의 확인 요청에 답변\n· /주소 → 인터넷 연동 주소")
web = {"port": 0, "server": None, "loop": None}
_started = False


def on_telegram(text: str) -> str:
    cmd, _, arg = text.partition(" "); arg = arg.strip(); low = cmd.lower()
    if low in ("/start", "/help", "/도움말"):
        return HELP
    if low in ("/상태", "/status"):
        return actions.execute("office_status")["say"]
    if low in ("/목록", "/list"):
        jobs = [j for j in office.summary()["jobs"] if j["status"] != "done"]
        return "\n".join(f"· [{j['status']}] {j['title']}" for j in jobs[-15:]) or "남은 업무가 없습니다."
    if low in ("/답", "/answer"):
        return actions.execute("office_answer", {"text": arg})["say"]
    if low in ("/주소", "/url"):
        return remote_url() or "인터넷 연동이 꺼져 있거나 아직 연결 중입니다."
    if low in ("/회의", "/meeting", "/업무", "/task"):
        if not arg:
            return "내용을 함께 보내 주십시오."
        return actions.execute("office_order", {"title": arg.split("\n")[0], "detail": arg, "meeting": low in ("/회의", "/meeting")})["say"]
    if text.startswith("@") and arg:
        return actions.execute("office_order", {"title": arg.split("\n")[0], "detail": arg, "staff": cmd[1:]})["say"]
    if cmd.startswith("/"):
        return "모르는 명령입니다. /도움말 을 보내 보십시오."
    return core.handle(text)["say"]


def _office_out(kind, d):
    if not isinstance(d, dict):
        return
    if kind in ("done", "ask") and d.get("text"):
        telegram.send(("✅ " if kind == "done" else "🙋 ") + d["text"])
    elif kind == "report" and config.settings()["telegram_verbose"] and d.get("report_kind") in ("progress", "meeting", "plan"):
        telegram.send(f"📢 {d['who']}\n{d['text'][:700]}")


def notify(text: str) -> None:
    """먼저 말 걸기(알림)를 휴대폰으로도 보낸다: 텔레그램 + 연동된 웹 화면."""
    telegram.send("🔔 " + text)
    if web["loop"]:
        from . import server
        web["loop"].call_soon_threadsafe(server.broadcast, {"type": "nudge", "mood": "alert", "say": text})


def remote_url(with_key: bool = True) -> str:
    u = tunnel.st["url"] if tunnel.st["status"] == "on" else ""
    return f"{u}/?key={config.access_key()}" if u and with_key else u


def _serve():
    """휴대폰이 터널로 들어올 수 있게 웹 화면을 이 PC 안(127.0.0.1)에서만 연다."""
    import asyncio
    import uvicorn
    from . import server
    server.EMBEDDED = True                       # 알림은 데스크톱 프로그램이 맡는다 (중복 방지)
    want = int(config.settings()["link_port"] or 0)
    with socket.socket() as s:                    # 정한 포트가 쓰이는 중이면 빈 포트로
        try:
            s.bind(("0.0.0.0", want))
        except OSError:
            s.bind(("0.0.0.0", 0))
        web["port"] = s.getsockname()[1]
    srv = web["server"] = uvicorn.Server(uvicorn.Config(server.app, host="0.0.0.0", port=web["port"], log_level="warning"))

    async def main():
        web["loop"] = asyncio.get_running_loop()
        await srv.serve()
    asyncio.run(main())
    web.update(server=None, loop=None, port=0)


def lan_url(with_key: bool = True) -> str:
    """같은 와이파이·같은 사무실의 다른 기기가 쓸 주소."""
    if not web["port"]:
        return ""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    return f"http://{ip}:{web['port']}" + (f"/?key={config.access_key()}" if with_key else "")


def apply_remote() -> None:
    """설정에 맞춰 기기 연결 서버와 인터넷 연동을 켜거나 끈다."""
    s = config.settings()
    if s["link"] or s["remote"]:
        if not web["server"]:
            threading.Thread(target=_serve, daemon=True).start()
            for _ in range(100):                     # 실제로 접속을 받을 수 있을 때까지 기다린다
                if web["server"] and getattr(web["server"], "started", False):
                    break
                time.sleep(.05)
    elif web["server"]:
        web["server"].should_exit = True
        for _ in range(100):                         # 완전히 닫힌 뒤에 돌아간다 (곧바로 다시 켤 때 겹치지 않게)
            if not web["server"]:
                break
            time.sleep(.05)
    if s["remote"]:
        tunnel.start(web["port"], s["remote_id"])
    else:
        tunnel.stop()


def _update_loop():
    time.sleep(8)
    while True:
        s = config.settings()
        if s["auto_update"] and not updater.state["pending"]:
            from . import remote
            if remote.is_satellite():
                remote.update_from_main()      # 보조 PC: 본체 버전을 따라간다
            elif s["update_repo"]:
                updater.check()
        time.sleep(30 * 60)                     # 30분마다 새 버전 확인


_updates = False


def start_updates() -> None:
    """자동 업데이트 확인 (본체·보조 기기 모두)."""
    global _updates
    if not _updates:
        _updates = True
        threading.Thread(target=_update_loop, daemon=True).start()


def start() -> None:
    global _started
    if _started:
        return
    _started = True
    telegram.on_text = on_telegram
    office.listeners.append(_office_out)
    telegram.start()
    if config.settings()["link"] or config.settings()["remote"]:
        threading.Thread(target=apply_remote, daemon=True).start()
    start_updates()


def stop() -> None:
    telegram.stop(); tunnel.stop()
