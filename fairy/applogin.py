"""Claude 앱 로그인 연동.

API 키 없이, 이 PC에 로그인되어 있는 Claude 계정(Claude Code 로그인 — 데스크톱 앱과 같은 claude.ai 계정)으로
Claude를 호출한다. 로그인 토큰을 직접 읽지 않고, 공식 CLI(`claude -p`)에 요청을 넘기는 방식이다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import tempfile
import time

_status = {"at": 0.0, "ok": False}
TTL = 120  # 로그인 상태 재확인 간격(초)


def cli() -> str | None:
    """Claude Code 실행 파일. 아이콘으로 켜면 PATH가 달라 못 찾을 수 있어 흔한 설치 위치도 직접 본다."""
    exe = shutil.which("claude")
    if exe:
        return exe
    home = os.path.expanduser("~")
    if os.name == "nt":
        cands = [os.path.join(home, ".local", "bin", "claude.exe"),
                 os.path.join(os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming")), "npm", "claude.cmd"),
                 os.path.join(home, ".claude", "local", "claude.exe")]
    else:
        cands = [os.path.join(home, ".local", "bin", "claude"), os.path.join(home, ".claude", "local", "claude"),
                 "/usr/local/bin/claude", "/opt/homebrew/bin/claude"]
    return next((c for c in cands if os.path.exists(c)), None)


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


def run_worker(prompt: str, cwd: str, on_text=None, on_tool=None, resume: str = "", model: str = "",
               mode: str = "acceptEdits", stop=None, timeout: int = 1800) -> dict:
    """오피스 직원 한 명의 작업 실행: Claude Code를 작업 폴더에서 돌리고, 말과 도구 사용을 실시간으로 넘겨준다.

    돌려주는 값: {ok, text(마지막 답), all(전체 말), session, input, output, error}
    """
    exe = cli()
    if not exe:
        raise AppError("Claude Code가 설치되어 있지 않습니다.")
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", mode, "--strict-mcp-config"]
    if resume:
        cmd += ["--resume", resume]
    if model:
        cmd += ["--model", model]
    os.makedirs(cwd, exist_ok=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", creationflags=flags)
    except OSError as e:
        raise AppError(str(e))
    p.stdin.write(prompt); p.stdin.close()
    out = {"ok": False, "text": "", "all": "", "session": resume, "input": 0, "output": 0, "error": "", "stderr": ""}
    errbuf: list[str] = []
    threading.Thread(target=lambda: errbuf.extend(p.stderr), daemon=True).start()
    started = time.time()
    for line in p.stdout:
        if (stop and stop()) or time.time() - started > timeout:
            p.kill(); out["error"] = "중단됨" if stop and stop() else "시간 초과"
            break
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        kind = ev.get("type")
        if ev.get("session_id"):
            out["session"] = ev["session_id"]
        if kind == "assistant":
            for b in (ev.get("message") or {}).get("content") or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    out["all"] += b["text"] + "\n"
                    if on_text:
                        on_text(b["text"])
                elif b.get("type") == "tool_use" and on_tool:
                    on_tool(b.get("name", ""), b.get("input") or {})
        elif kind == "rate_limit_event":
            from . import limits
            limits.note_event(ev)
        elif kind == "result":
            u = ev.get("usage") or {}
            out.update(ok=not ev.get("is_error"), text=str(ev.get("result") or ""),
                       input=(u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0),
                       output=u.get("output_tokens") or 0)
            if ev.get("is_error"):
                out["error"] = str(ev.get("result") or ev.get("subtype"))[:300]
    p.wait()
    out["stderr"] = "".join(errbuf)[-2000:]
    if not out["ok"] and not out["error"]:
        out["error"] = "응답 없음"
        _status["at"] = 0
    return out
