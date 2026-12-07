"""일정·할 일·근무 시간·프로그램 등록·사용량 저장소 (JSON, 로컬 전용)."""
from __future__ import annotations

import os
import platform
import re
import shlex
import subprocess
import uuid
import webbrowser
from datetime import datetime, timedelta

from .config import LOCK, load_json, save_json


def _id() -> str:
    return uuid.uuid4().hex[:8]


def _iso(d: datetime) -> str:
    return d.strftime("%Y-%m-%dT%H:%M")


def dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


# ───────── 일정 ─────────
def add_event(title: str, start: datetime, remind_min: int | None = None, timed: bool = True) -> dict:
    with LOCK:
        db = load_json("schedule.json", {"events": [], "tasks": []})
        ev = {"id": _id(), "title": title.strip(), "start": _iso(start), "timed": timed,
              "remind_min": remind_min, "notified": []}
        db["events"].append(ev)
        save_json("schedule.json", db)
    return ev


def events_between(a: datetime, b: datetime) -> list[dict]:
    db = load_json("schedule.json", {"events": [], "tasks": []})
    return sorted([e for e in db["events"] if a <= dt(e["start"]) < b], key=lambda e: e["start"])


def delete_event(query: str) -> dict | None:
    with LOCK:
        db = load_json("schedule.json", {"events": [], "tasks": []})
        now = datetime.now() - timedelta(hours=1)
        cands = [e for e in db["events"] if e["id"] == query or
                 (_norm(query) in _norm(e["title"]) and dt(e["start"]) >= now)]
        if not cands:
            return None
        ev = sorted(cands, key=lambda e: e["start"])[0]
        db["events"].remove(ev)
        save_json("schedule.json", db)
    return ev


def mark_notified(event_id: str, tag: str) -> None:
    with LOCK:
        db = load_json("schedule.json", {"events": [], "tasks": []})
        for e in db["events"]:
            if e["id"] == event_id and tag not in e["notified"]:
                e["notified"].append(tag)
        save_json("schedule.json", db)


# ───────── 할 일 ─────────
def add_task(title: str, due: datetime | None = None) -> dict:
    with LOCK:
        db = load_json("schedule.json", {"events": [], "tasks": []})
        t = {"id": _id(), "title": title.strip(), "due": _iso(due) if due else None, "done": False,
             "created": _iso(datetime.now()), "done_at": None}
        db["tasks"].append(t)
        save_json("schedule.json", db)
    return t


def tasks(include_done: bool = False) -> list[dict]:
    db = load_json("schedule.json", {"events": [], "tasks": []})
    ts = [t for t in db["tasks"] if include_done or not t["done"]]
    return sorted(ts, key=lambda t: (t["done"], t["due"] or "9999", t["created"]))


def _norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s.lower())


def complete_task(query: str, done: bool = True) -> dict | None:
    with LOCK:
        db = load_json("schedule.json", {"events": [], "tasks": []})
        q = _norm(query)
        cands = [t for t in db["tasks"] if t["id"] == query] or \
                [t for t in db["tasks"] if t["done"] != done and q and (q in _norm(t["title"]) or _norm(t["title"]) in q)]
        if not cands:
            return None
        t = cands[0]
        t["done"] = done
        t["done_at"] = _iso(datetime.now()) if done else None
        save_json("schedule.json", db)
    return t


def done_today() -> list[dict]:
    today = datetime.now().strftime("%Y-%m-%d")
    return [t for t in tasks(True) if t["done"] and (t["done_at"] or "").startswith(today)]


# ───────── 근무 시간 ─────────
def work_state() -> dict:
    db = load_json("worklog.json", {"sessions": [], "current": None})
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    mins = sum(s["minutes"] for s in db["sessions"] if s["start"].startswith(today))
    cur = db["current"]
    cur_min = int((now - dt(cur["start"])).total_seconds() // 60) if cur else 0
    return {"working": bool(cur), "since": cur["start"] if cur else None, "label": cur.get("label") if cur else None,
            "current_min": cur_min, "today_min": mins + cur_min,
            "sessions_today": sum(1 for s in db["sessions"] if s["start"].startswith(today)) + bool(cur)}


def work_start(label: str = "") -> dict:
    with LOCK:
        db = load_json("worklog.json", {"sessions": [], "current": None})
        if db["current"]:
            return {"already": True, **work_state()}
        db["current"] = {"start": _iso(datetime.now()), "label": label.strip()}
        save_json("worklog.json", db)
    return {"already": False, **work_state()}


def work_stop() -> dict | None:
    with LOCK:
        db = load_json("worklog.json", {"sessions": [], "current": None})
        cur = db["current"]
        if not cur:
            return None
        now = datetime.now()
        s = {"start": cur["start"], "end": _iso(now), "label": cur.get("label", ""),
             "minutes": max(0, int((now - dt(cur["start"])).total_seconds() // 60))}
        db["sessions"].append(s)
        db["current"] = None
        save_json("worklog.json", db)
    return s


def work_minutes(a: datetime, b: datetime) -> int:
    db = load_json("worklog.json", {"sessions": [], "current": None})
    total = sum(s["minutes"] for s in db["sessions"] if a <= dt(s["start"]) < b)
    if db["current"] and a <= dt(db["current"]["start"]) < b:
        total += int((datetime.now() - dt(db["current"]["start"])).total_seconds() // 60)
    return total


def fmt_min(m: int) -> str:
    h, mm = divmod(int(m), 60)
    return (f"{h}시간 " if h else "") + f"{mm}분" if (h and mm) or not h else f"{h}시간"


# ───────── 프로그램 실행 ─────────
SITES = {"유튜브": "https://www.youtube.com", "구글": "https://www.google.com", "네이버": "https://www.naver.com",
         "지메일": "https://mail.google.com", "깃허브": "https://github.com", "캘린더": "https://calendar.google.com",
         "클로드": "https://claude.ai", "지도": "https://map.naver.com"}
_SYS = platform.system()
BUILTIN = {
    "Windows": {"메모장": "notepad", "계산기": "calc", "탐색기": "explorer", "그림판": "mspaint",
                "크롬": "cmd /c start chrome", "엣지": "cmd /c start msedge", "터미널": "cmd /c start wt",
                "vscode": "cmd /c code", "옵시디언": "cmd /c start obsidian://open"},
    "Darwin": {"메모장": "open -a TextEdit", "계산기": "open -a Calculator", "파인더": "open -a Finder",
               "크롬": "open -a 'Google Chrome'", "사파리": "open -a Safari", "터미널": "open -a Terminal",
               "vscode": "open -a 'Visual Studio Code'", "옵시디언": "open obsidian://open"},
    "Linux": {"계산기": "gnome-calculator", "파일": "xdg-open .", "크롬": "google-chrome", "터미널": "x-terminal-emulator",
              "vscode": "code", "옵시디언": "xdg-open obsidian://open"},
}.get(_SYS, {})


def apps() -> dict:
    """이름 → {cmd, desc}. 사용자가 직접 등록한 프로그램만 실행 대상이 된다."""
    return load_json("apps.json", {})


RUNNERS = ("start.bat", "run.bat", "launch.bat", "start.cmd", "run.py", "main.py", "app.py")


def guess_launch(path: str) -> str:
    """폴더를 연결하면 그 안에서 실행할 것을 찾는다: 시작 스크립트 → exe → 파이썬 진입점. 못 찾으면 폴더 자체."""
    if not os.path.isdir(path):
        return path
    names = {n.lower(): n for n in os.listdir(path)}
    for r in RUNNERS[:4]:
        if r in names:
            return os.path.join(path, names[r])
    for low, n in sorted(names.items()):
        if low.endswith(".exe") and not re.search(r"unins|setup|install|update|crash", low):
            return os.path.join(path, n)
    for r in RUNNERS[4:]:
        if r in names:
            return os.path.join(path, names[r])
    return path


def desktop_items() -> list[dict]:
    """바탕화면에 있는 프로그램·바로가기·폴더 (연결 후보)."""
    home = os.path.expanduser("~"); out, seen = [], set()
    roots = [os.path.join(home, "Desktop"), os.path.join(home, "OneDrive", "Desktop"), os.path.join(home, "바탕 화면"),
             os.path.join(os.environ.get("PUBLIC", ""), "Desktop") if os.environ.get("PUBLIC") else ""]
    for d in roots:
        if not d or not os.path.isdir(d):
            continue
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n); stem, ext = os.path.splitext(n)
            if n.startswith(".") or n.lower() == "desktop.ini":
                continue
            if os.path.isdir(p):
                item = {"name": n, "path": p, "kind": "폴더"}
            elif ext.lower() in (".lnk", ".exe", ".bat", ".cmd", ".url", ".py", ".app", ".desktop", ".sh"):
                item = {"name": stem, "path": p, "kind": "바로가기" if ext.lower() in (".lnk", ".url") else "프로그램"}
            else:
                continue
            if item["name"].lower() not in seen:
                seen.add(item["name"].lower()); out.append(item)
    return out


def register_app(name: str, cmd: str, desc: str = "") -> dict:
    with LOCK:
        a = apps()
        folder = cmd.strip() if os.path.isdir(cmd.strip()) else os.path.dirname(cmd.strip()) if os.path.isfile(cmd.strip()) else ""
        a[name.strip()] = {"cmd": guess_launch(cmd.strip()), "desc": desc.strip(), "folder": folder, "window": ""}
        save_json("apps.json", a)
    return a


def remove_app(name: str) -> bool:
    with LOCK:
        a = apps()
        ok = a.pop(name, None) is not None
        save_json("apps.json", a)
    return ok


def resolve_app(name: str):
    """(kind, 이름, 대상) — kind: app | builtin | site | None"""
    q = _norm(name)
    if not q:
        return None, name, None
    for table, kind in ((apps(), "app"), (BUILTIN, "builtin"), (SITES, "site")):
        for k, v in table.items():
            if _norm(k) == q:
                return kind, k, (v["cmd"] if kind == "app" else v)
    for table, kind in ((apps(), "app"), (BUILTIN, "builtin"), (SITES, "site")):
        for k, v in table.items():
            if q in _norm(k) or _norm(k) in q:
                return kind, k, (v["cmd"] if kind == "app" else v)
    return None, name, None


def launch(name: str, args: list[str] | None = None) -> tuple[bool, str]:
    kind, real, target = resolve_app(name)
    if kind is None:
        return False, real
    if kind == "site":
        webbrowser.open(target)
        return True, real
    try:
        if os.path.exists(target):  # 경로 하나만 등록한 경우: OS 기본 방식으로 연다
            if _SYS == "Windows" and not args:
                wd = target if os.path.isdir(target) else os.path.dirname(target)
                os.startfile(target, cwd=wd) if target.lower().endswith((".bat", ".cmd", ".exe", ".py")) else os.startfile(target)  # type: ignore[attr-defined]
                return True, real
            argv = [target]
            if _SYS == "Darwin" and (target.endswith(".app") or not os.access(target, os.X_OK)):
                argv = ["open", target] + (["--args"] if args else [])
            elif _SYS == "Linux" and not os.access(target, os.X_OK):
                argv = ["xdg-open", target]
        else:
            argv = shlex.split(target, posix=(_SYS != "Windows"))
            if _SYS == "Windows":
                argv = [a.strip('"') for a in argv]
        argv += [str(a) for a in (args or [])]  # 셸을 거치지 않고 인자 목록으로 전달
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=(_SYS != "Windows"))
        return True, real
    except (OSError, ValueError) as e:
        return False, f"{real} ({e})"


def open_url(url: str) -> bool:
    if not re.match(r"^https?://[^\s]+$", url):
        return False
    webbrowser.open(url)
    return True


# ───────── 단축 명령 (Fairy가 학습) ─────────
def shortcuts() -> list[dict]:
    return load_json("shortcuts.json", [])


def learn_shortcut(phrase: str, commands: list[dict]) -> None:
    with LOCK:
        sc = [s for s in shortcuts() if _norm(s["phrase"]) != _norm(phrase)]
        sc.append({"phrase": phrase.strip(), "commands": commands, "uses": 0,
                   "learned": _iso(datetime.now())})
        save_json("shortcuts.json", sc)


def match_shortcut(text: str) -> dict | None:
    q = _norm(text)
    with LOCK:
        sc = shortcuts()
        for s in sc:
            if _norm(s["phrase"]) == q:
                s["uses"] += 1
                save_json("shortcuts.json", sc)
                return s
    return None


# ───────── Claude 사용량 ─────────
def usage_today() -> dict:
    u = load_json("usage.json", {})
    return u.get(datetime.now().strftime("%Y-%m-%d"), {"calls": 0, "input": 0, "output": 0, "local": 0})


def add_usage(calls=0, inp=0, out=0, local=0) -> None:
    with LOCK:
        u = load_json("usage.json", {})
        k = datetime.now().strftime("%Y-%m-%d")
        d = u.setdefault(k, {"calls": 0, "input": 0, "output": 0, "local": 0})
        d["calls"] += calls
        d["input"] += inp
        d["output"] += out
        d["local"] = d.get("local", 0) + local
        for old in sorted(u)[:-60]:
            del u[old]
        save_json("usage.json", u)
