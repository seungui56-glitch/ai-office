"""Claude 앱 로그인 연동.

API 키 없이, 이 PC에 로그인되어 있는 Claude 계정(Claude Code 로그인 — 데스크톱 앱과 같은 claude.ai 계정)으로
Claude를 호출한다. 로그인 토큰을 직접 읽지 않고, 공식 CLI(`claude -p`)에 요청을 넘기는 방식이다.
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import threading
import tempfile
import time

_status = {"at": 0.0, "ok": False}
TTL = 120  # 로그인 상태 재확인 간격(초)
from . import config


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


# ── 모델 선택: 주 모델(Fable 최신)을 쓰다가 한도를 다 쓰면 예비 모델(Opus 최신)로 자동 전환, 한도가 풀리면 복귀 ──
model_state = {"until": 0.0, "why": ""}      # until: 이 시각까지는 예비 모델을 쓴다


def models() -> tuple[str, str]:
    s = config.settings()
    main = s["app_model"].strip() or "fable"
    fb = s["fallback_model"].strip()
    return main, ("" if fb == main else fb)


def on_fallback() -> bool:
    return bool(models()[1]) and time.time() < model_state["until"]


def model_now() -> str:
    main, fb = models()
    if on_fallback():
        return fb
    if model_state["until"]:                       # 예비 모델 기간이 끝났다: 주 모델로 복귀를 한 번 알린다
        model_state.update(until=0.0, why="")
        try:
            from . import pulse
            pulse.emit("model", main=fb, now=main, until=0, back=True)
        except Exception:
            pass
    return main


def model_flags() -> list[str]:
    main, fb = models()
    if model_now() == fb and fb:
        return ["--model", fb]
    return ["--model", main] + (["--fallback-model", fb] if fb else [])     # 과부하·일시 장애는 CLI가 알아서 넘긴다


def model_info() -> dict:
    main, fb = models()
    return {"main": main, "fallback": fb, "now": model_now(), "until": model_state["until"] if on_fallback() else 0}


MODEL_GONE = re.compile(r"model.{0,40}(not (?:found|available|exist)|unavailable|access|invalid)|(invalid|unknown|no access to).{0,20}model", re.I)


def switch_if_limited(error: str) -> bool:
    """주 모델이 한도에 걸렸거나 쓸 수 없으면 예비 모델로 넘어간다. 넘어갔으면 True (같은 일을 한 번 더 시도하면 된다)."""
    from . import limits
    main, fb = models()
    if not fb or on_fallback():
        return False
    if limits.is_limit(error):
        until = limits.parse_reset(error) or float(limits.last.get("resets") or 0)
        model_state.update(until=until if until > time.time() else time.time() + 5 * 3600, why="한도")
    elif MODEL_GONE.search(error or ""):
        model_state.update(until=time.time() + 6 * 3600, why="사용 불가")
    else:
        return False
    try:
        from . import pulse
        pulse.emit("model", main=main, now=fb, until=model_state["until"])
    except Exception:
        pass
    return True


def ask(system: str, prompt: str, effort: str = "medium", model: str = "", web: bool = True) -> tuple[str, dict]:
    """한 번 묻고 (답변 텍스트, usage)를 돌려준다. 주 모델이 한도면 예비 모델로 한 번 더 묻는다."""
    try:
        return _ask(system, prompt, effort, web)
    except AppError as e:
        if not switch_if_limited(str(e)):
            raise
    return _ask(system, prompt, effort, web)


def _ask(system: str, prompt: str, effort: str, web: bool) -> tuple[str, dict]:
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
        cmd += model_flags()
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
    out = _run_worker(prompt, cwd, on_text, on_tool, resume, mode, stop, timeout)
    if not out["ok"] and not (stop and stop()) and switch_if_limited(out["error"] + " " + out["all"][-400:] + " " + out["stderr"]):
        if on_text:
            on_text(f"[모델 전환] {models()[0]} 한도 — {models()[1]} 최신 버전으로 이어서 진행합니다.")
        nxt = _run_worker("방금 하던 작업을 이어서 끝까지 진행하세요." if out["session"] else prompt, cwd, on_text, on_tool, out["session"], mode, stop, timeout)
        nxt["input"] += out["input"]; nxt["output"] += out["output"]; nxt["all"] = out["all"] + nxt["all"]
        return nxt
    return out


def _run_worker(prompt, cwd, on_text, on_tool, resume, mode, stop, timeout) -> dict:
    """오피스 직원 한 명의 작업 실행: Claude Code를 작업 폴더에서 돌리고, 말과 도구 사용을 실시간으로 넘겨준다.

    돌려주는 값: {ok, text(마지막 답), all(전체 말), session, input, output, error}
    """
    exe = cli()
    if not exe:
        raise AppError("Claude Code가 설치되어 있지 않습니다.")
    cmd = [exe, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", mode, "--strict-mcp-config"]
    if resume:
        cmd += ["--resume", resume]
    cmd += model_flags()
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
