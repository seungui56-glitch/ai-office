"""Tailscale: 이 PC의 Tailscale 주소(100.x.x.x)와 MagicDNS 이름을 찾는다.

PC와 휴대폰이 같은 Tailscale 계정이면, 휴대폰은 데이터든 와이파이든 인터넷만 되면 이 주소로 본체 Fairy에 바로 닿는다.
(터널·중계 서버 없이 Tailscale이 암호화한 직접 연결)
"""
from __future__ import annotations

import ipaddress
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

NET = ipaddress.ip_network("100.64.0.0/10")
info = {"ip": "", "name": "", "at": 0.0}
_busy = threading.Lock()


def in_tailnet(host: str) -> bool:
    try:
        return ipaddress.ip_address(host) in NET
    except ValueError:
        return False


def _cli() -> str:
    for c in (shutil.which("tailscale"), r"C:\Program Files\Tailscale\tailscale.exe", "/usr/bin/tailscale",
              "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        if c and os.path.exists(c):
            return c
    return ""


def _run(args: list[str]) -> str:
    cli = _cli()
    if not cli:
        return ""
    try:
        flags = 0x08000000 if sys.platform == "win32" else 0          # 콘솔 창을 띄우지 않는다
        return subprocess.run([cli, *args], capture_output=True, text=True, timeout=5, creationflags=flags).stdout
    except Exception:
        return ""


def _scan() -> None:
    ip = ""
    try:                                                          # Tailscale 어댑터의 주소가 이 PC 주소 목록에 있다
        for fam, *_, addr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if in_tailnet(addr[0]):
                ip = addr[0]; break
    except OSError:
        pass
    name = ""
    try:
        st = json.loads(_run(["status", "--json"]) or "{}")
        me = st.get("Self") or {}
        name = str(me.get("DNSName") or "").rstrip(".")
        if not ip:
            ip = next((a for a in me.get("TailscaleIPs") or [] if in_tailnet(a)), "")
        if st.get("BackendState") and st["BackendState"] != "Running":
            ip = ""                                               # Tailscale이 꺼져 있다 (어댑터 주소만 남아 있을 수 있다)
    except ValueError:
        pass
    info.update(ip=ip, name=name, at=time.time())


def refresh(force: bool = False) -> dict:
    """1분마다 뒤에서 다시 찾는다 (화면을 멈추지 않게). 지금 아는 값을 바로 돌려준다."""
    if (force or time.time() - info["at"] > 60) and _busy.acquire(blocking=False):
        def job():
            try:
                _scan()
            finally:
                _busy.release()
        if force:
            job()
        else:
            threading.Thread(target=job, daemon=True).start()
    return dict(info)


def installed() -> bool:
    return bool(_cli())
