"""Windows-MCP (github.com/CursorTouch/Windows-MCP, MIT) as extra hands on this PC.

An outside program the user switches on in Settings. It is fetched by uv at exactly the
version that was read through (and nothing newer than that day for its parts), runs on
this PC only, speaks over stdin/stdout (no port), and its usage statistics are off.

Of its tools Fairy uses what it didn't have: PowerShell, files anywhere, processes and
window size/position. Clicking and typing stay with desktop_control. Looking runs at once;
anything that changes, deletes or runs something is shown to the user first.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any

from ultron.server import assistant_tools as at

logger = logging.getLogger(__name__)
PACKAGE, NEWEST = "windows-mcp==0.9.1", "2026-12-10"
USED = {"win_powershell": "PowerShell", "win_files": "FileSystem", "win_process": "Process", "win_window": "App"}
_S, _I = {"type": "string"}, {"type": "integer"}
_INTS = {"type": "array", "items": {"type": "integer"}}
_STATE: dict[str, Any] = {"client": None, "state": "off", "detail": ""}
_lock = threading.Lock()

TOOLS = [
    at._fn(
        "win_powershell",
        "Run a PowerShell command on the user's PC and get its output. For what no other tool "
        "does: settings, scripts, batch work, details of the system.",
        {"command": _S, "timeout": {**_I, "description": "seconds, default 30"}},
        ["command"],
    ),
    at._fn(
        "win_files",
        "Files anywhere on the user's PC: read, write, copy, move, delete, list, search (glob "
        "'pattern') or info. Relative paths start at the Desktop.",
        {
            "mode": {**_S, "enum": ["read", "write", "copy", "move", "delete", "list", "search", "info"]},
            "path": _S,
            "destination": _S,
            "content": _S,
            "pattern": _S,
            "recursive": {"type": "boolean"},
            "append": {"type": "boolean"},
            "overwrite": {"type": "boolean"},
        },
        ["mode", "path"],
    ),
    at._fn(
        "win_process",
        "List running processes, or end one (mode 'kill', by pid or name).",
        {"mode": {**_S, "enum": ["list", "kill"]}, "name": _S, "pid": _I},
        ["mode"],
    ),
    at._fn(
        "win_window",
        "Bring a window to the front ('switch') or move and size it ('resize', window_loc [x, y] "
        "and window_size [width, height] in pixels).",
        {"mode": {**_S, "enum": ["switch", "resize"]}, "name": _S, "window_loc": _INTS, "window_size": _INTS},
        ["mode", "name"],
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}

# Keys, passwords and sign-ins: never read or sent to the model, whatever the tool.
_SECRET = re.compile(
    r"\.env\b|cloud-keys|credential|id_rsa|id_ed25519|\.ssh\b|\.pem\b|\.pfx\b|\.kdbx\b|owner\.key|"
    r"passwo?r?d|secret|login data|\\cookies|\.claude\b|get-clipboard",
    re.I,
)
# A command that only looks: every part of the pipe is one of these, with plain arguments.
_LOOKS = re.compile(
    r"(?:Get|Test|Measure|Select|Sort|Group|Resolve|Format|Out)-(?!Credential|File|Printer|Clipboard)"
    r"[A-Za-z]+(?:\s+[^|;&{}()`<>$@\r\n]*)?"
    r"|(?:Where-Object|\?)\s*\{\s*\$_\.\w+\s+-\w+\s+['\"]?[\w .*:%-]+['\"]?\s*\}",
    re.I,
)


def only_looks(command: str) -> bool:
    if "\\\\" in command or "://" in command or re.search(r"-ComputerName|-CimSession", command, re.I):
        return False  # reaches another machine
    parts = [p.strip() for p in command.strip().split("|")]
    return all(_LOOKS.fullmatch(p) for p in parts)


def _flag() -> Path:
    from ultron.core.paths import get_config_dir

    return get_config_dir() / "windows_mcp.on"


def available() -> bool:
    return sys.platform == "win32" and _uvx() is not None


def enabled() -> bool:
    return sys.platform == "win32" and _flag().exists()


def _uvx() -> str | None:
    if exe := shutil.which("uvx"):
        return exe
    here = Path.home() / ".local" / "bin" / "uvx.exe"
    return str(here) if here.exists() else None


def command() -> list[str]:
    return [
        _uvx() or "uvx", "--python", "3.14", "--exclude-newer", NEWEST, "--from", PACKAGE,
        "windows-mcp", "serve", "--transport", "stdio", "--no-control",
        "--tools", ",".join(USED.values()),
    ]  # fmt: skip


def _env() -> dict[str, str]:
    """No usage statistics, and none of Fairy's keys: it has no use for them."""
    drop = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|GMAIL|CALENDAR", re.I)
    env = {k: v for k, v in os.environ.items() if not drop.search(k)}
    return {**env, "ANONYMIZED_TELEMETRY": "false", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def _client() -> Any:
    """The running program, started when first needed."""
    with _lock:
        if _STATE["client"] is None:
            from ultron.mcp.client import MCPClient
            from ultron.mcp.transport import StdioTransport

            _STATE.update(state="starting", detail="")
            client = None
            try:
                # the first start downloads it (and Python 3.14): a few minutes at most
                client = MCPClient(StdioTransport(command(), response_timeout=420, env=_env()))
                client.initialize()
                have = {t.name for t in client.list_tools()}
                if missing := set(USED.values()) - have:
                    raise RuntimeError(f"missing tools: {', '.join(sorted(missing))}")
            except Exception as exc:
                if client is not None:
                    client.close()
                _STATE.update(state="error", detail=str(exc)[:200])
                raise
            _STATE.update(client=client, state="ready")
        return _STATE["client"]


def stop() -> None:
    with _lock:
        client, _STATE["client"] = _STATE["client"], None
        _STATE.update(state="off", detail="")
    if client is not None:
        client.close()


def _warm() -> None:
    try:
        _client()
    except Exception:  # noqa: BLE001 -- shown in Settings
        logger.warning("Windows-MCP didn't start", exc_info=True)


def switch(on: bool) -> None:
    if on:
        _flag().parent.mkdir(parents=True, exist_ok=True)
        _flag().write_text(PACKAGE, encoding="utf-8")
        if _STATE["state"] != "starting":
            _STATE.update(state="starting", detail="")
            threading.Thread(target=_warm, name="windows-mcp-start", daemon=True).start()
    else:
        _flag().unlink(missing_ok=True)
        threading.Thread(target=stop, name="windows-mcp-stop", daemon=True).start()


def info() -> dict[str, Any]:
    on = enabled()
    state = _STATE["state"] if on else "off"
    return {
        "available": available(),
        "on": on,
        "state": "idle" if on and state == "off" else state,
        "detail": _STATE["detail"] if on else "",
        "package": PACKAGE,
    }


def _call(name: str, args: dict[str, Any]) -> str:
    for again in (True, False):
        client = _client()
        try:
            got = client.call_tool(USED[name], args)
            break
        except Exception as exc:
            stop()  # it died or hangs: the next call starts a fresh one
            # Looking may be repeated; a change may have happened already, so never.
            if not again or _asks(name, args):
                raise RuntimeError(f"Windows-MCP failed: {exc}") from exc
    text = "\n".join(c.get("text", "") for c in got.get("content", []) if c.get("type") == "text")
    return ("Failed: " if got.get("isError") else "") + text[:12000]


def _asks(name: str, args: dict[str, Any]) -> str:
    """What the user must allow first ("" = nothing, it only looks)."""
    if name == "win_powershell":
        cmd = str(args.get("command", ""))
        return "" if only_looks(cmd) else f"PowerShell 명령을 실행하려고 합니다: {cmd[:600]}"
    if name == "win_process" and args.get("mode") == "kill":
        return f"프로세스를 종료하려고 합니다: {args.get('name') or args.get('pid')}. 저장하지 않은 작업이 사라질 수 있습니다."
    if name == "win_files":
        mode, path, dest = (str(args.get(k) or "") for k in ("mode", "path", "destination"))
        if path.startswith("\\\\") or dest.startswith("\\\\"):
            return f"다른 컴퓨터의 파일에 접근하려고 합니다: {path} {dest}"
        what = {"write": "쓰려고", "copy": "복사하려고", "move": "옮기려고", "delete": "삭제하려고"}.get(mode)
        if what:
            return f"파일을 {what} 합니다: {path}" + (f" → {dest}" if dest else "")
    return ""


def run(name: str, args: dict[str, Any], said: str) -> Any:
    args = {k: v for k, v in args.items() if v not in (None, "")}
    if _SECRET.search(" ".join(str(args.get(k, "")) for k in ("command", "path", "destination", "pattern"))):
        return "That touches passwords, keys or sign-ins, which I never open."
    if name == "win_window" and args.get("mode") not in ("switch", "resize"):
        return "mode must be 'switch' or 'resize'. To open a program use open_app."
    if question := _asks(name, args):
        return {"confirm": f"{question}\n진행할까요?", "action": name, "args": args}
    return {"untrusted": "this PC", "data": _call(name, args)}


def execute(action: str, args: dict[str, Any]) -> str:
    """After the user's yes, exactly what was shown."""
    started = time.time()
    out = _call(action, args)
    logger.info("Windows-MCP %s took %.1f s", action, time.time() - started)
    return out.strip()[:1500] or "했습니다."
