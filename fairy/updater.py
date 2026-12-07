"""자동 업데이트 — 지정한 GitHub 저장소의 update.json(파일 목록+해시)을 보고 새 버전을 내려받아 설치 폴더에 적용한다.

ai-office의 lib/updater.js를 옮긴 것. 모든 파일의 해시가 맞을 때만 적용하고, 적용된 버전은 다음 실행부터 쓰인다.
update.json은 저장소에서 scripts/make_update.py로 만든다. (파이썬 패키지 추가가 필요한 버전은 install.bat을 다시 실행)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import urllib.parse
import urllib.request

from . import __version__, config

RAW = os.environ.get("UPDATE_RAW_BASE", "https://raw.githubusercontent.com")
OK_PATH = re.compile(r"(run\.py|requirements\.txt|README\.md|[\w.-]+\.(bat|vbs|sh|ico)|(fairy|web|scripts)/[\w.-]+(/[\w.-]+)*)")
state = {"status": "", "latest": "", "error": "", "pending": False}


def cmp(a: str, b: str) -> int:
    x, y = ([int(n) for n in str(v).split(".")[:3]] for v in (a, b))
    return (x > y) - (x < y)


def valid_repo(r: str) -> bool:
    return bool(re.fullmatch(r"[\w.-]{1,40}/[\w.-]{1,100}", r or ""))


def check(apply: bool = True) -> dict:
    """새 버전 확인 + 내려받기. status: latest | downloaded | off | error"""
    s = config.settings(); repo, branch = s["update_repo"].strip(), s["update_branch"].strip() or "main"
    if not valid_repo(repo):
        state.update(status="off", error="업데이트 저장소가 지정되지 않았습니다 (예: 내아이디/fairy)")
        return dict(state)
    base = f"{RAW}/{repo}/{urllib.parse.quote(branch)}/"

    def get(p: str) -> bytes:
        with urllib.request.urlopen(base + "/".join(urllib.parse.quote(x) for x in p.split("/")), timeout=30) as r:
            return r.read(8_000_000)
    try:
        m = json.loads(get("update.json"))
        if not re.fullmatch(r"\d+\.\d+\.\d+", str(m.get("version"))) or not isinstance(m.get("files"), list) or len(m["files"]) > 400:
            raise ValueError("update.json 형식이 올바르지 않습니다")
        state["latest"] = m["version"]
        if cmp(m["version"], __version__) <= 0:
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
        for f in m["files"]:                                   # 전부 검증된 뒤에만 설치 폴더에 반영
            dst = config.ROOT / f["p"]; dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(tmp / f["p"], dst)
        shutil.rmtree(tmp, ignore_errors=True)
        state.update(status="downloaded", error="", pending=True)
    except Exception as e:
        state.update(status="error", error=str(e)[:200])
    return dict(state)
