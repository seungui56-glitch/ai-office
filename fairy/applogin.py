"""Claude 앱 로그인 연동.

API 키 없이, 이 PC에 로그인되어 있는 Claude 계정(Claude Code 로그인 — 데스크톱 앱과 같은 claude.ai 계정)으로
Claude를 호출한다. 로그인 토큰을 직접 읽지 않고, 공식 CLI(`claude -p`)에 요청을 넘기는 방식이다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time

_status = {"at": 0.0, "ok": False}
TTL = 120  # 로그인 상태 재확인 간격(초)


def cli() -> str | None:
    return shutil.which("claude")


def _env() -> dict:
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):  # 키가 있으면 CLI가 구독 대신 API로 과금한다
        env.pop(k, None)
    return env


def logged_in(force: bool = False) -> bool:
    """앱 로그인이 살아 있는지 자동 확인 (결과는 잠시 캐시)."""
    if not force and time.time() - _status["at"] < TTL:
        return _status["ok"]
    ok = False
    exe = cli()
    if exe:
        try:
            r = subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True, timeout=20,
                               env=_env(), stdin=subprocess.DEVNULL)
            ok = bool(json.loads(r.stdout).get("loggedIn"))
        except (OSError, ValueError, subprocess.SubprocessError):
            ok = False
    _status.update(at=time.time(), ok=ok)
    return ok


class AppError(Exception):
    pass


def ask(system: str, prompt: str, effort: str = "medium", model: str = "", web: bool = True) -> tuple[str, dict]:
    """한 번 묻고 (답변 텍스트, usage)를 돌려준다. 파일·셸 도구는 꺼 두고 웹 검색만 허용한다."""
    exe = cli()
    if not exe:
        raise AppError("Claude Code가 설치되어 있지 않습니다.")
    with tempfile.TemporaryDirectory(prefix="fairy-") as tmp:  # 빈 폴더에서 실행: 프로젝트 설정이 섞이지 않게
        sys_path = os.path.join(tmp, "system.txt")
        with open(sys_path, "w", encoding="utf-8") as f:
            f.write(system)
        tools = "WebSearch,WebFetch" if web else ""
        cmd = [exe, "-p", "--output-format", "json", "--tools", tools, "--no-session-persistence",
               "--strict-mcp-config", "--system-prompt-file", sys_path, "--effort", effort]
        if web:
            cmd += ["--allowedTools", tools]
        if model:
            cmd += ["--model", model]
        try:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=300,
                               cwd=tmp, env=_env())
        except subprocess.TimeoutExpired:
            raise AppError("응답 시간이 초과되었습니다.")
        except OSError as e:
            raise AppError(str(e))
    try:
        d = json.loads(r.stdout)
    except ValueError:
        _status["at"] = 0  # 다음 호출 때 로그인 상태를 다시 확인
        raise AppError((r.stderr or r.stdout or "응답 없음").strip()[:200])
    if d.get("is_error"):
        _status["at"] = 0
        raise AppError(str(d.get("result") or d.get("subtype"))[:200])
    u = d.get("usage") or {}
    return str(d.get("result") or ""), {"input": (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0),
                                         "output": u.get("output_tokens") or 0}
