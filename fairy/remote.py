"""보조 기기 쪽: 이 PC는 화면·마이크·스피커만 맡고, 말한 내용은 본체(노트북)로 보내 거기서 실행한다."""
from __future__ import annotations

import json
import platform
import time
import urllib.parse
import urllib.request

from . import config, tunnel

_base = {"url": "", "at": 0.0}


def is_satellite() -> bool:
    s = config.settings()
    return s["role"] == "satellite" and bool(s["main_url"].strip())


def fix_self_loop() -> bool:
    """켤 때 확인: '보조 기기'인데 본체 접속 키가 이 PC 자신의 키다 = 자기 자신을 본체로 가리킨다 → 이 PC가 본체다. 되돌린다."""
    s = config.settings()
    if s["role"] == "satellite" and s["main_key"].strip() and s["main_key"].strip() == config.access_key():
        config.update_settings({"role": "main"})
        return True
    return False


def base(force: bool = False) -> str:
    """본체 주소. 주소 대신 연동 아이디를 적었으면 지금 주소를 찾아온다 (터널 주소는 켤 때마다 바뀌므로)."""
    a = config.settings()["main_url"].strip()
    if a.startswith(("http://", "https://")):
        return a.split("?")[0].rstrip("/")
    if force or not _base["url"] or time.time() - _base["at"] > 600:
        url = tunnel.resolve(a) if tunnel.is_id(a) else ""
        if url and not tunnel.verify(url, config.settings()["main_key"].strip()):
            url = ""                                    # 접속 키를 모르는 곳: 내 본체가 아니다 → 키를 보내지 않는다
        _base.update(url=url, at=time.time())
    return _base["url"]


CLIENT_ID = "pc-" + __import__("uuid").uuid4().hex[:12]     # 이 보조 PC가 한 말인지 구별 (같은 대화가 두 번 뜨지 않게)


def main_src():
    """보조 PC 업데이트용 (본체 주소, 접속 키). 본체를 못 찾으면 None."""
    b = base()
    return (b, config.settings()["main_key"].strip()) if b else None


def update_from_main():
    """보조 PC: 본체에 깔린 버전으로 맞춘다. 본체에 닿지 않으면 GitHub에서 받는다."""
    from . import updater
    src = None
    try:
        src = main_src()
    except Exception:
        pass
    st = updater.check(main=src) if src else None
    if not st or st.get("status") == "error":
        if config.settings()["update_repo"]:
            st = updater.check()
    return st


def call(path: str, body: dict | None = None, timeout: int = 320):
    b = base()
    if not b:
        raise RuntimeError("본체를 찾지 못했습니다. 본체가 켜져 있고 인터넷 연동이 켜져 있는지 확인해 주십시오.")
    req = urllib.request.Request(b + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "X-Fairy-Key": config.settings()["main_key"].strip(),
                                          "X-Fairy-Client": CLIENT_ID,
                                          "X-Fairy-Device": urllib.parse.quote(platform.node() or "PC")})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError("접속 키가 맞지 않습니다." if e.code == 401 else f"본체 오류 {e.code}")
    except OSError as e:
        _base["at"] = 0
        raise RuntimeError(f"본체에 연결하지 못했습니다 ({str(getattr(e, 'reason', e))[:60]})")


def command(text: str) -> dict:
    try:
        return call("/api/command", {"text": text})
    except RuntimeError as e:
        return {"say": str(e), "source": "local", "executed": []}


def listen(on_msg, alive) -> None:
    """본체가 보내는 알림·진행 상황을 계속 받는다."""
    while alive():
        try:
            b = base()
            if not b:
                raise RuntimeError
            req = urllib.request.Request(b + "/api/events?key=" + urllib.parse.quote(config.settings()["main_key"].strip()))
            with urllib.request.urlopen(req, timeout=70) as r:
                for raw in r:
                    if not alive():
                        return
                    line = raw.decode("utf-8", "replace").strip()
                    if line.startswith("data:"):
                        try:
                            on_msg(json.loads(line[5:]))
                        except ValueError:
                            pass
        except Exception:
            time.sleep(5)
