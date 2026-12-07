"""인터넷 어디서나 접속 — Cloudflare 임시 터널(계정 불필요)로 이 PC의 Fairy를 밖에서 열 수 있게 한다.

ai-office의 lib/tunnel.js를 옮긴 것. 터널 주소는 켤 때마다 바뀌므로, 바뀐 주소를 "연동 아이디"에서 만든 이름의
ntfy 토픽에 올려 둔다(주소만 올리고 접속 키는 올리지 않는다). Cloudflare가 막히면 ssh(localhost.run) 예비 통로로 연다.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

from . import config

NTFY = os.environ.get("NTFY_BASE", "https://ntfy.sh").rstrip("/")
DL = os.environ.get("CLOUDFLARED_BASE", "https://github.com/cloudflare/cloudflared/releases/latest/download/")
URL_RE = re.compile(os.environ.get("TUNNEL_URL_RE", r"https://[a-z0-9-]+\.trycloudflare\.com"))
FB_RE = re.compile(r"https://[a-z0-9-]+\.lhr\.life")
READY_RE = re.compile(r"Registered tunnel connection|Connection [0-9a-f-]+ registered")
st = {"on": False, "status": "off", "url": "", "error": ""}
on_change = None
_gen = 0
_proc: subprocess.Popen | None = None


def clean_id(c: str) -> str:
    return str(c or "").strip().lower()


def is_id(c: str) -> bool:
    return bool(re.fullmatch(r"[a-z0-9가-힣_-]{6,30}", clean_id(c)))


def topic(c: str) -> str:
    return "fairy-" + hashlib.sha256(("fairy-id:" + clean_id(c)).encode()).hexdigest()[:32]


def _set(**p):
    st.update(p)
    if on_change:
        try:
            on_change()
        except Exception:
            pass


def _bin_name() -> str | None:
    a = {"amd64": "amd64", "x86_64": "amd64", "arm64": "arm64", "aarch64": "arm64", "x86": "386", "i386": "386"}.get(platform.machine().lower())
    if not a:
        return None
    if sys.platform == "win32":
        return "cloudflared-windows-amd64.exe" if a == "arm64" else f"cloudflared-windows-{a}.exe"
    return f"cloudflared-linux-{a}" if sys.platform.startswith("linux") else None


def ensure_bin() -> str:
    if os.environ.get("CLOUDFLARED_BIN"):
        return os.environ["CLOUDFLARED_BIN"]
    found = shutil.which("cloudflared")
    if found:
        return found
    name = _bin_name()
    if not name:
        raise RuntimeError("이 운영체제에서는 자동 설치를 지원하지 않습니다. cloudflared를 직접 설치해 주십시오.")
    d = config.STATE / "bin"; f = d / ("cloudflared.exe" if sys.platform == "win32" else "cloudflared")
    if f.exists() and f.stat().st_size > 5e6:
        return str(f)
    d.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(DL + name, timeout=180) as r:
        buf = r.read()
    if len(buf) < 5e6:
        raise RuntimeError("터널 프로그램 파일이 올바르지 않습니다.")
    tmp = f.with_suffix(".part"); tmp.write_bytes(buf); tmp.replace(f)
    try:
        f.chmod(0o755)
    except OSError:
        pass
    return str(f)


def publish(code: str, body: str) -> bool:
    try:
        req = urllib.request.Request(f"{NTFY}/{topic(code)}", data=body.encode(), headers={"Content-Type": "text/plain", "Title": "Fairy"})
        urllib.request.urlopen(req, timeout=15).close()
        return True
    except Exception as e:
        _set(error=f"아이디 등록 실패(주소로는 접속 가능): {str(e)[:80]}")
        return False


def proof(key: str, nonce: str, url: str) -> str:
    """이 주소의 본체가 접속 키를 안다는 증명. 키는 오가지 않고, 다른 주소에서 중계한 답은 맞지 않는다."""
    return hmac.new(key.encode(), f"fairy-proof|{nonce}|{url.rstrip('/')}".encode(), hashlib.sha256).hexdigest()


def verify(url: str, key: str) -> bool:
    """연동 아이디로 찾은 주소가 정말 내 본체인지 확인한다 (남이 같은 아이디로 가짜 주소를 올렸을 수 있으므로)."""
    import secrets
    n = secrets.token_hex(16)
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/fairy-proof?n={n}", timeout=15) as r:
            got = str(json.loads(r.read()).get("proof") or "")
    except Exception:
        return False
    return hmac.compare_digest(got, proof(key, n, url))


def resolve(code: str) -> str:
    """연동 아이디로 지금 터널 주소를 찾는다. 못 찾으면 ''"""
    if not is_id(code):
        return ""
    with urllib.request.urlopen(f"{NTFY}/{topic(code)}/json?poll=1&since=12h", timeout=15) as r:
        lines = r.read().decode("utf-8", "replace").split("\n")
    url = ""
    for line in lines:
        try:
            j = json.loads(line)
        except ValueError:
            continue
        m = str(j.get("message") or "").strip() if j.get("event") == "message" else ""
        if m == "off":
            url = ""
        elif URL_RE.fullmatch(m) or FB_RE.fullmatch(m):
            url = m
    return url


def _spawn(cmd):
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _session(my: int, cmd: list[str], url_re, ready_re, code: str) -> tuple[bool, float, str]:
    """터널 프로세스 하나를 띄워 끝날 때까지 지켜본다. (한 번이라도 열렸나, 열려 있던 초, 마지막 출력)"""
    global _proc
    try:
        p = _proc = _spawn(cmd)
    except OSError as e:
        return False, 0, str(e)
    url, ready, t0, tail, last_pub = "", False, time.time(), "", 0.0

    def watchdog():                      # 주소를 받고도 1분 안에 열리지 않으면 포기하고 다른 방식으로
        time.sleep(60)
        if my == _gen and p.poll() is None and not ready:
            p.kill()
    threading.Thread(target=watchdog, daemon=True).start()
    for line in p.stdout:
        if my != _gen:
            p.kill(); break
        tail = (tail + line)[-1500:]
        if not url:
            m = url_re.search(line)
            if m:
                url = m.group(0); _set(status="starting", url=url, error="")
        if url and not ready and (ready_re is None or ready_re.search(line)):
            ready = True; _set(status="on", url=url, error="")
            if code:
                publish(code, url); last_pub = time.time()
        if ready and code and time.time() - last_pub > 3600:
            publish(code, url); last_pub = time.time()
    p.wait()
    return ready, time.time() - t0, tail


def _run(my: int, port: int, code: str):
    proto, fails, cool = "http2", 0, 0.0
    try:
        exe = ensure_bin()
    except Exception as e:
        exe = ""; _set(error=str(e)[:160])
    ssh = shutil.which("ssh") or (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "OpenSSH", "ssh.exe") if sys.platform == "win32" else "")
    while my == _gen:
        use_fb = not exe or time.time() < cool or fails >= 2
        if use_fb and ssh and os.path.exists(ssh):          # 예비 통로
            ok, up, tail = _session(my, [ssh, "-T", "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={config.STATE / 'known_hosts'}",
                                         "-o", "ServerAliveInterval=30", "-o", "ExitOnForwardFailure=yes", "-R", f"80:localhost:{port}", "nokey@localhost.run"],
                                    FB_RE, None, code)
            if ok:
                fails = 0
        elif exe:
            ok, up, tail = _session(my, [exe, "tunnel", "--no-autoupdate", "--protocol", proto, "--url", f"http://localhost:{port}"], URL_RE, READY_RE, code)
            limited = bool(re.search(r"status 429|Too Many Requests", tail, re.I))
            if limited:
                cool = time.time() + 1800                   # 너무 자주 받아 막혔으면 30분은 새 주소를 청하지 않는다
            elif not ok:
                proto = "quic" if proto == "http2" else "http2"
            fails = 0 if up > 300 else fails + 1
        else:
            _set(status="error", error=st["error"] or "터널 프로그램도 ssh도 쓸 수 없습니다."); return
        if my != _gen:
            return
        wait = min(300, 5 * 2 ** min(fails, 6))
        _set(status="starting", url="", error=f"연결이 끊겨 {wait}초 뒤 다시 연결합니다…")
        t = time.time()
        while my == _gen and time.time() - t < wait:
            time.sleep(1)


def start(port: int, code: str = "") -> None:
    global _gen
    stop(); _gen += 1
    _set(on=True, status="starting", url="", error="")
    threading.Thread(target=_run, args=(_gen, port, clean_id(code) if is_id(code) else ""), daemon=True).start()


def stop() -> None:
    global _gen, _proc
    code = clean_id(config.settings().get("remote_id", ""))
    if st["url"] and is_id(code):
        threading.Thread(target=publish, args=(code, "off"), daemon=True).start()
    _gen += 1
    if _proc and _proc.poll() is None:
        try:
            _proc.kill()
        except OSError:
            pass
    _proc = None
    st.update(on=False, status="off", url="", error="")
