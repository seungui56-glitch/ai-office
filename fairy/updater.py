"""자동 업데이트 — 지정한 GitHub 저장소의 update.json(파일 목록+해시)을 보고 새 버전을 내려받아 설치 폴더에 적용한다.

ai-office의 lib/updater.js를 옮긴 것. 모든 파일의 해시가 맞을 때만 적용하고, 적용된 버전은 다음 실행부터 쓰인다.
update.json은 저장소에서 scripts/make_update.py로 만든다. 새 버전에 필요한 파이썬 패키지가 늘었으면 적용 전에 알아서 설치한다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__, config

RAW = os.environ.get("UPDATE_RAW_BASE", "https://raw.githubusercontent.com")
OK_PATH = re.compile(r"(run\.py|requirements\.txt|README\.md|[\w.-]+\.(bat|vbs|sh|ico)|(fairy|web|scripts)/[\w.-]+(/[\w.-]+)*)")
state = {"status": "", "latest": "", "error": "", "pending": False}
on_ready = None        # 새 버전을 받아 설치 폴더에 반영했을 때 부르는 콜백 (버전) → 화면이 알맞은 때 다시 켠다


def _install_packages(req) -> str:
    """새 requirements.txt로 부품을 설치한다. 실패하면 오류 문장, 성공하면 빈 문자열."""
    try:
        r = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(req)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "" if r.returncode == 0 else "새 부품 설치 실패: " + (r.stderr or r.stdout).strip()[-160:]
    except (OSError, subprocess.TimeoutExpired) as e:
        return "새 부품 설치 실패: " + str(e)[:120]


def _trial(tmp) -> str:
    """받은 새 파일 + 지금 설치된 나머지 파일로, 새 버전의 프로그램 코드가 불러와지는지 따로 시험한다.
    (예: 새 버전에 필요한 파일이 업데이트 목록에서 빠졌으면 여기서 걸러져 적용하지 않는다)"""
    try:
        old = config.ROOT / "fairy"
        if not (old / "__init__.py").is_file():
            old = Path(__file__).resolve().parent                # 설치 폴더가 비어 있으면 지금 실행 중인 코드로 채운다
        if old.is_dir():
            for f in old.rglob("*.py"):
                q = tmp / "fairy" / f.relative_to(old)
                if "__pycache__" not in f.parts and not q.exists():
                    q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(f, q)
        (tmp / "web").mkdir(exist_ok=True)                    # 화면 폴더가 있어야 서버 코드가 불러와진다 (시험용)
        env = dict(os.environ, PYTHONPATH=str(tmp), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable.replace("pythonw.exe", "python.exe"), "-c", "import fairy.desktop, fairy.server, fairy.hub, fairy.core"],
                           cwd=str(tmp), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return "" if r.returncode == 0 else "새 버전 시험 실행 실패 (적용하지 않음): " + (r.stderr or r.stdout).strip().splitlines()[-1][:200]
    except (OSError, subprocess.TimeoutExpired, IndexError) as e:
        return "새 버전 시험 실행 실패 (적용하지 않음): " + str(e)[:120]


NEEDED = {"pyautogui": "pyautogui", "pyperclip": "pyperclip", "PIL": "Pillow"}   # 늦게 추가된 부품 (모듈 이름: 패키지 이름)


def heal() -> str:
    """예전 업데이트가 부품을 설치하지 못했을 수 있다: 빠진 부품이 있으면 requirements.txt로 채운다. 결과 문장(없으면 빈 문자열)."""
    import importlib.util
    missing = [pkg for mod, pkg in NEEDED.items() if importlib.util.find_spec(mod) is None]
    if not missing or not (config.ROOT / "requirements.txt").exists():
        return ""
    err = _install_packages(config.ROOT / "requirements.txt")
    return err or f"빠져 있던 부품({', '.join(missing)})을 설치했습니다."


def cmp(a: str, b: str) -> int:
    x, y = ([int(n) for n in str(v).split(".")[:3]] for v in (a, b))
    return (x > y) - (x < y)


def valid_repo(r: str) -> bool:
    return bool(re.fullmatch(r"[\w.-]{1,40}/[\w.-]{1,100}", r or ""))


def disk_version() -> str:
    """설치 폴더에 지금 깔려 있는 버전 (새 버전을 받아 두고 아직 다시 켜지 않았으면 실행 중인 버전보다 높다)."""
    try:
        t = (config.ROOT / "fairy" / "__init__.py").read_text(encoding="utf-8")
        return re.search(r'__version__ = "([\d.]+)"', t).group(1)
    except Exception:
        return __version__


def local_manifest() -> dict:
    """본체가 보조 PC에 나눠 줄 파일 목록 — 이 PC 설치 폴더의 실제 파일과 해시."""
    files = []
    cand = [f for f in config.ROOT.iterdir() if f.is_file()]       # .venv 같은 큰 폴더는 아예 훑지 않는다
    for d in ("fairy", "web", "scripts"):
        if (config.ROOT / d).is_dir():
            cand += list((config.ROOT / d).rglob("*"))
    for f in sorted(cand):
        if not f.is_file():
            continue
        p = f.relative_to(config.ROOT).as_posix()
        if "__pycache__" in p or p.endswith((".pyc", ".apk")) or not OK_PATH.fullmatch(p):
            continue
        files.append({"p": p, "h": hashlib.sha256(f.read_bytes()).hexdigest(), "n": f.stat().st_size})
        if len(files) >= 400:
            break
    return {"version": disk_version(), "files": files}


def local_file(p: str) -> bytes | None:
    if not OK_PATH.fullmatch(p or "") or ".." in p or "__pycache__" in p:
        return None
    f = config.ROOT / p
    return f.read_bytes() if f.is_file() else None


def check(apply: bool = True, main: tuple | None = None) -> dict:
    """새 버전 확인 + 내려받기. status: latest | downloaded | off | error
    main=(주소, 접속 키)이면 GitHub 대신 본체 PC에서 받는다 (보조 PC가 본체 버전을 그대로 따라간다)."""
    if main:
        mb, mk = main

        def get(p: str) -> bytes:
            path = "/api/update/manifest" if p == "update.json" else "/api/update/file?p=" + urllib.parse.quote(p)
            req = urllib.request.Request(mb + path, headers={"X-Fairy-Key": mk})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read(8_000_000)
    else:
        s = config.settings(); repo, branch = s["update_repo"].strip(), s["update_branch"].strip() or "main"
        if not valid_repo(repo):
            state.update(status="off", error="업데이트 저장소가 지정되지 않았습니다 (예: 내아이디/fairy)")
            return dict(state)
        base = f"{RAW}/{repo}/{urllib.parse.quote(branch)}/"

        def get(p: str) -> bytes:
            with urllib.request.urlopen(base + "/".join(urllib.parse.quote(x) for x in p.split("/")), timeout=30) as r:
                return r.read(8_000_000)
    if state.get("busy"):
        return dict(state)
    state["busy"] = True
    try:
        return _check(get, apply)
    finally:
        state["busy"] = False


def _check(get, apply: bool) -> dict:
    try:
        m = json.loads(get("update.json"))
        if not re.fullmatch(r"\d+\.\d+\.\d+", str(m.get("version"))) or not isinstance(m.get("files"), list) or len(m["files"]) > 400:
            raise ValueError("update.json 형식이 올바르지 않습니다")
        state["latest"] = m["version"]
        if cmp(m["version"], disk_version()) <= 0:   # 이미 받아 둔 버전이면 다시 받지 않는다
            state.update(status="latest", error="", pending=False); return dict(state)
        if not apply:
            state.update(status="available", error=""); return dict(state)
        tmp = config.STATE / "update.new"
        shutil.rmtree(tmp, ignore_errors=True); total = 0
        for f in m["files"]:
            p = str(f["p"])
            if not OK_PATH.fullmatch(p) or ".." in p:
                raise ValueError("허용되지 않는 파일 경로: " + p)
            buf = get(p); total += len(buf)
            if total > 30e6:
                raise ValueError("업데이트가 너무 큽니다")
            if hashlib.sha256(buf).hexdigest() != f["h"]:
                raise ValueError("파일 검증 실패: " + p)
            dst = tmp / p; dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(buf)
        new_req, old_req = tmp / "requirements.txt", config.ROOT / "requirements.txt"
        if new_req.exists() and (not old_req.exists() or new_req.read_bytes() != old_req.read_bytes()):
            state.update(status="installing", error="")
            err = _install_packages(new_req)                   # 부품부터 갖춘 뒤에 코드를 바꾼다 (실패하면 지금 버전 그대로)
            if err:
                raise RuntimeError(err)
        err = _trial(tmp)                                      # 새 버전이 실제로 켜지는지 먼저 시험 (안 켜지면 지금 버전 그대로)
        if err:
            raise RuntimeError(err)
        for f in m["files"]:                                   # 전부 검증된 뒤에만 설치 폴더에 반영
            dst = config.ROOT / f["p"]; dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(tmp / f["p"], dst)
        shutil.rmtree(tmp, ignore_errors=True)
        state.update(status="downloaded", error="", pending=True)
        if on_ready:
            on_ready(m["version"])
    except Exception as e:
        state.update(status="error", error=str(e)[:200])
    return dict(state)
