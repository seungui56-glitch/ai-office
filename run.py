#!/usr/bin/env python3
"""Fairy 실행기.

  python run.py            PC 프로그램으로 실행 (브라우저 없음)
  python run.py --lan      휴대폰용 웹 화면 서버 (같은 와이파이, HTTPS + 접속 키)
  python run.py --web      PC에서 웹 화면으로 실행 (http://127.0.0.1:8765)
"""
from __future__ import annotations

import argparse
import ipaddress
import os
import platform
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from datetime import datetime, timedelta, timezone

from fairy import config


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def find_browser() -> str | None:
    """창을 띄우는 데 쓸 Chrome/Edge 실행 파일 (주소창·탭 없는 '앱 창' 모드를 지원하는 브라우저)."""
    sysname = platform.system()
    if sysname == "Windows":
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        rels = [r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"]
        cands = [os.path.join(r, rel) for rel in rels for r in roots if r]
    elif sysname == "Darwin":
        cands = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    else:
        cands = [shutil.which(n) or "" for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    return next((c for c in cands if c and os.path.exists(c)), None)


def open_window(url: str) -> None:
    """Fairy 전용 창을 연다. 브라우저 탭이 아니라 독립된 프로그램 창으로 뜬다."""
    exe = find_browser()
    if not exe:
        webbrowser.open(url)
        return
    profile = config.STATE / "window"  # 전용 프로필: 평소 쓰는 브라우저와 섞이지 않고 마이크 허용도 따로 기억한다
    cmd = [exe, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1280,860", "--no-first-run",
           "--no-default-browser-check", "--disable-features=Translate"]
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        webbrowser.open(url)


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def make_cert(ip: str):
    """휴대폰 브라우저는 HTTPS에서만 마이크를 허용하므로 자체 서명 인증서를 만든다."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    cert_p, key_p = config.STATE / "cert.pem", config.STATE / "key.pem"
    mark = config.STATE / "cert.ip"
    if cert_p.exists() and key_p.exists() and mark.exists() and mark.read_text() == ip:
        return cert_p, key_p
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Fairy")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                                        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
                                                        x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
            .sign(key, hashes.SHA256()))
    cert_p.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_p.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                        serialization.NoEncryption()))
    mark.write_text(ip)
    return cert_p, key_p


def fail() -> int:
    """창 없이 실행 중 오류가 나면 조용히 죽지 않고, 오류 내용을 파일로 남겨 메모장으로 열고 알림 창을 띄운다."""
    import traceback
    text = traceback.format_exc()
    entry = f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] Fairy 시작 실패\n{text}"
    saved = ""
    # 설치 폴더(늘 있음) → 볼트의 .fairy → 임시 폴더 순으로, 쓸 수 있는 곳에 남긴다
    for d in (Path(__file__).resolve().parent, getattr(config, "STATE", None), Path(os.environ.get("TEMP", "/tmp"))):
        if not d:
            continue
        try:
            Path(d).mkdir(parents=True, exist_ok=True)
            f = Path(d) / "fairy-error.txt"
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(entry)
            saved = str(f); break
        except OSError:
            continue
    tail = "\n".join(text.strip().splitlines()[-4:])
    msg = f"Fairy를 시작하지 못했습니다.\n\n{tail}\n\n오류 내용: {saved or '(저장하지 못함)'}\n이 내용을 그대로 알려 주시면 고치겠습니다."
    if platform.system() == "Windows":
        import ctypes, subprocess
        if saved:
            try:
                subprocess.Popen(["notepad.exe", saved])
            except OSError:
                pass
        ctypes.windll.user32.MessageBoxW(0, msg, "Fairy", 0x10)
    else:
        print(msg, file=sys.__stderr__ or sys.stderr)
    return 1


def main():
    ap = argparse.ArgumentParser(description="Fairy — 개인 AI 비서")
    ap.add_argument("--lan", action="store_true", help="휴대폰 등 같은 네트워크 기기에서 접속 허용 (웹 화면)")
    ap.add_argument("--web", action="store_true", help="PC에서 웹 화면으로 실행")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="창을 띄우지 않고 백그라운드로만 실행")
    ap.add_argument("--restart", action="store_true", help=argparse.SUPPRESS)       # 업데이트 후 스스로 다시 켤 때
    a = ap.parse_args()

    config.ensure_dirs()
    if not (a.lan or a.web):
        try:
            from fairy import desktop
            code = desktop.main([sys.argv[0]], start_hidden=a.no_browser, restarted=a.restart)
        except Exception:
            code = fail()
        sys.exit(code)
    import uvicorn
    if sys.stdout is None or sys.stderr is None:  # 창 없이 실행(pythonw)될 때는 로그 파일로 보낸다
        sys.stdout = sys.stderr = open(config.STATE / "fairy.log", "a", encoding="utf-8", buffering=1)
    if not a.lan and port_open(a.port):  # 이미 켜져 있으면 화면만 다시 연다
        if not a.no_browser:
            open_window(f"http://127.0.0.1:{a.port}")
        return
    kw = dict(host="127.0.0.1", port=a.port, log_level="warning")
    local = f"http://127.0.0.1:{a.port}"
    print("\n  ◉ Fairy 가동")
    print(f"  볼트(Obsidian으로 열 수 있음): {config.VAULT}")
    if a.lan:
        ip = lan_ip()
        cert, key = make_cert(ip)
        kw.update(host="0.0.0.0", ssl_certfile=str(cert), ssl_keyfile=str(key))
        local = f"https://127.0.0.1:{a.port}"
        print(f"  이 PC:   {local}")
        print(f"  휴대폰:  https://{ip}:{a.port}/?key={config.access_key()}")
        print("  (처음 접속 시 '안전하지 않음' 경고가 뜨면 '고급 → 계속'을 누르세요. 자체 서명 인증서입니다.)")
    else:
        print(f"  주소:    {local}")
    print("  종료: Ctrl+C\n")
    if not a.no_browser:
        threading.Timer(1.2, lambda: open_window(local)).start()
    uvicorn.run("fairy.server:app", **kw)


if __name__ == "__main__":
    main()
