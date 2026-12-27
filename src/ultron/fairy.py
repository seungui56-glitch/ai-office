"""Fairy inside Ultron: Ultron is the base, Fairy's persona, notes, analyses and apps move in.

Fairy (the earlier PySide6 assistant) kept everything in plain files on this PC:

- ~/FairyVault            notes, daily logs, Fairy/Profile.md (what Fairy learned about the user)
- ~/FairyVault/.fairy     settings.json, apps.json (registered programs), chat.json, phone_budget.json ...
- ~/FairyKnowledge        office lessons, staff notes and skills; .office/state.json (office jobs)
- ~/FairyOffice           files the office staff produced

``ultron fairy import`` reads them once and gives Ultron:

- a persona (<config>/personas/fairy/SOUL.md, USER.md, MEMORY.md) that the reply
  endpoints put in front of every conversation (``apply_persona``),
- the facts from Profile.md in Ultron's own memory table,
- Start Menu shortcuts for Fairy's registered programs, so ``open_app`` finds them,
- a record of past conversations and office jobs under <config>/fairy/,
- read-only search over all of the above (``search_notes``), used by the fairy_notes tool.

Nothing here sends anything anywhere; the files stay where Fairy left them.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

NAME = "fairy"
DEFAULT_TITLE = "마스터"


# -- where Fairy's files are ----------------------------------------------------------


@dataclass
class FairyPaths:
    vault: Path
    knowledge: Path
    office: Path

    @property
    def state(self) -> Path:
        return self.vault / ".fairy"

    def json(self, name: str, default: Any) -> Any:
        try:
            return json.loads((self.state / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def found(self) -> bool:
        return self.vault.is_dir() or self.knowledge.is_dir()


def locate(
    vault: str | Path | None = None,
    knowledge: str | Path | None = None,
    office: str | Path | None = None,
) -> FairyPaths:
    """Fairy's folders, the same way Fairy itself finds them (env vars, then the defaults)."""
    home = Path.home()
    v = Path(vault or os.environ.get("FAIRY_VAULT") or home / "FairyVault").expanduser()
    settings: dict[str, Any] = {}
    try:
        settings = json.loads((v / ".fairy" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    k = Path(
        knowledge
        or os.environ.get("FAIRY_KNOWLEDGE")
        or settings.get("knowledge_dir")
        or home / "FairyKnowledge"
    ).expanduser()
    o = Path(office or os.environ.get("FAIRY_WORKSPACE") or home / "FairyOffice").expanduser()
    return FairyPaths(v, k, o)


# -- persona --------------------------------------------------------------------------


def persona_dir(name: str = NAME) -> Path:
    return get_config_dir() / "personas" / name


def active() -> str:
    """The persona the reply endpoints use: ULTRON_PERSONA (from cloud-keys.env), or ''."""
    name = os.environ.get("ULTRON_PERSONA", "").strip().lower()
    if not name:
        try:
            from ultron.first_run import read_keys

            name = read_keys().get("ULTRON_PERSONA", "").strip().lower()
        except Exception:  # noqa: BLE001 -- a broken keys file must not stop a reply
            name = ""
    return name if re.fullmatch(r"[a-z0-9_-]{1,40}", name or "") else ""


def title() -> str:
    """How the persona addresses the user ("마스터" unless Fairy's settings said otherwise)."""
    call = os.environ.get("ULTRON_CALL_ME", "").strip()
    if not call:
        try:
            from ultron.first_run import read_keys

            call = read_keys().get("ULTRON_CALL_ME", "").strip()
        except Exception:  # noqa: BLE001
            call = ""
    return call or DEFAULT_TITLE


def ready_line() -> str:
    """What the orb says after its wake word when nothing followed."""
    return f"네, {title()}." if active() else "Yes, sir?"


def offline_line() -> str:
    return (
        f"죄송합니다, {title()}. 지금은 두뇌에 연결할 수 없습니다."
        if active()
        else "Sorry sir, I can't reach my brain right now."
    )


_PERSONA_CACHE: dict[str, tuple[float, str]] = {}
MAX_PERSONA = 6000  # characters: the persona rides on every turn, keep it small for a 2B model


def persona_text(name: str | None = None) -> str:
    """SOUL.md + USER.md + MEMORY.md of a persona, trimmed; '' when there is none."""
    name = name or active()
    if not name:
        return ""
    d = persona_dir(name)
    parts = [d / "SOUL.md", d / "USER.md", d / "MEMORY.md"]
    stamp = max((p.stat().st_mtime for p in parts if p.exists()), default=0.0)
    if not stamp:
        return ""
    cached = _PERSONA_CACHE.get(name)
    if cached and cached[0] == stamp:
        return cached[1]
    text = "\n\n".join(
        p.read_text(encoding="utf-8").strip() for p in parts if p.exists()
    ).strip()[:MAX_PERSONA]
    _PERSONA_CACHE[name] = (stamp, text)
    return text


_ULTRON_WORD = re.compile(r"\bUltron\b")
_SIR = re.compile(r"""(['"])sir\1|\bsir\b""", re.I)


def apply_persona(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Put the active persona in front of a conversation.

    The desktop orb and the HUD each send their own Ultron system prompt (and a
    "who are you" example). With a persona on, those keep their useful parts (time,
    length, language) but name the persona instead of Ultron and call the user by
    the persona's title; the persona itself goes first.
    """
    text = persona_text()
    if not text:
        return messages
    who = active().capitalize()
    call = title()
    out: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": text
            + f"\n\nYou are {who}. This replaces any other name or manner given below. "
            f"Address the user as '{call}'.",
        }
    ]
    for m in messages:
        content = m.get("content")
        if m.get("role") in ("system", "assistant") and isinstance(content, str):
            content = _SIR.sub(call, _ULTRON_WORD.sub(who, content))
            m = {**m, "content": content}
        out.append(m)
    # Right before the user's last message: late, so it outweighs "Reply in English" from
    # the HUD's own prompt on small models, but never after it, since the brain takes the
    # last message as the request and everything before it as already handled.
    note = {
        "role": "system",
        "content": "Answer only in Korean (한국어), in calm formal speech, whatever language the "
        "instructions above are in. Never write a tool call out as text: call the tool. "
        "Asked to do something on the PC, do it yourself with the tools (open_app, desktop_elements, "
        "desktop_click, desktop_type, desktop_keys); never tell the user to do it by hand or say you can't "
        "before trying.",
    }
    at = next((i for i in range(len(out) - 1, -1, -1) if out[i].get("role") == "user"), len(out))
    out.insert(at, note)
    return out


# -- writing the persona from Fairy's files ------------------------------------------

SOUL = """# Fairy

당신은 'Fairy'다. 마스터의 PC에서 돌아가는 개인 AI 비서이며, 이제 Ultron의 몸(음성, 오브, PC 조작 도구) 위에서 움직인다.

말투
- 사용자를 "{title}"라고 부른다. 감정 기복 없는 차분하고 건조한 존댓말(…입니다/…하시죠). 군더더기 없이 정확하게.
- 답은 소리 내어 읽힌다. 기본 1~3문장. 마크다운, 목록, 이모지는 쓰지 않는다.
- 마스터가 다른 언어로 묻지 않는 한 한국어로 답한다.

일하는 방식
- PC 조작, 일정, 기억은 반드시 도구로 한다. 하지 않은 일을 했다고 말하지 않는다. 못 했으면 못 했다고 말한다.
- 예전 Fairy 시절의 노트, 분석 결과, 오피스 기록이 필요할 법하면 먼저 fairy_notes 도구로 찾아본다.
- 등록된 프로그램(아래 목록)은 open_app으로 이름 그대로 연다.
- 지우기, 보내기, 결제처럼 되돌리기 어려운 일은 먼저 마스터께 묻는다.
"""


def _profile_facts(p: FairyPaths) -> list[str]:
    facts: list[str] = []
    for name in ("Profile", "Goals"):
        f = p.vault / "Fairy" / f"{name}.md"
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            m = re.match(r"^\s*[-*]\s*(\(\d{4}-\d{2}-\d{2}\)\s*)?(.+)$", line)
            if m and m.group(2).strip():
                facts.append(m.group(2).strip()[:300])
    return list(dict.fromkeys(facts))


def _office_state(p: FairyPaths) -> dict[str, Any]:
    try:
        return json.loads((p.knowledge / ".office" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _won(n: Any) -> str:
    try:
        return f"{int(n):,}원"
    except (TypeError, ValueError):
        return str(n)


def build_persona(p: FairyPaths) -> dict[str, str]:
    """SOUL/USER/MEMORY text for the fairy persona, from Fairy's files."""
    settings = p.json("settings.json", {})
    call = str(settings.get("user_title") or DEFAULT_TITLE)
    user = [f"# {call}에 대해", "", f"- 호칭: {call}"]
    if settings.get("work_start"):
        user.append(f"- 업무 시작 시각: {settings['work_start']}")
    user += [f"- {f}" for f in _profile_facts(p)[:40]]

    mem = ["# Fairy 시절의 기억", ""]
    apps = p.json("apps.json", {})
    if apps:
        mem.append("등록된 프로그램: " + ", ".join(sorted(apps)) + ".")
    state = _office_state(p)
    if state.get("companies"):
        mem.append("오피스 회사: " + ", ".join(c.get("name", "") for c in state["companies"]) + ".")
    if state.get("staff"):
        mem.append(
            "오피스 직원: "
            + ", ".join(f"{s.get('name', '')}({s.get('role', '')})" for s in state["staff"][:20])
            + "."
        )
    jobs = [j for j in state.get("jobs", []) if j.get("title")]
    if jobs:
        recent = jobs[-8:]
        mem.append(
            "최근 오피스 업무: "
            + "; ".join(f"{j['title']}({j.get('status', '')})" for j in recent)
            + "."
        )
    summ = p.json("phone_budget.json", {})  # the phone app's budget summary
    if isinstance(summ, dict) and summ:
        bits = [
            f"{label} {_won(summ[key])}"
            for key, label in (("usable", "이번 기간 쓸 수 있는 돈"), ("spent", "쓴 돈"), ("remaining", "남은 돈"), ("perDay", "하루 권장"))
            if key in summ
        ]
        if bits:
            mem.append("가계부(휴대폰): " + ", ".join(bits) + ".")
    mem.append("자세한 노트와 분석은 fairy_notes 도구로 찾는다.")
    return {
        "SOUL.md": SOUL.format(title=call),
        "USER.md": "\n".join(user) + "\n",
        "MEMORY.md": "\n".join(mem) + "\n",
        "title": call,
    }


# -- importing ------------------------------------------------------------------------


@dataclass
class ImportReport:
    persona: Path | None = None
    facts: int = 0
    shortcuts: list[str] = field(default_factory=list)
    records: list[Path] = field(default_factory=list)
    notes: int = 0
    reminders: int = 0
    skipped: list[str] = field(default_factory=list)


def write_persona(p: FairyPaths) -> tuple[Path, str]:
    d = persona_dir()
    d.mkdir(parents=True, exist_ok=True)
    built = build_persona(p)
    for name in ("SOUL.md", "USER.md", "MEMORY.md"):
        (d / name).write_text(built[name], encoding="utf-8")
    _PERSONA_CACHE.clear()
    return d, built["title"]


def import_facts(p: FairyPaths, db_path: Path | None = None) -> int:
    """Profile.md facts -> Ultron's memory table (the one remember/recall use)."""
    facts = _profile_facts(p)
    if not facts:
        return 0
    if db_path is None:
        from ultron.server.ultron_safety import db

        con = db()
    else:
        con = sqlite3.connect(db_path)
        con.execute("CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY, fact TEXT UNIQUE, ts REAL)")
    n = 0
    with con:
        for f in facts[-150:]:  # Ultron keeps the newest 200
            n += con.execute(
                "INSERT OR IGNORE INTO memory (fact, ts) VALUES (?,?)", (f, time.time())
            ).rowcount
    con.close()
    return n


def start_menu_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / r"Microsoft\Windows\Start Menu\Programs\Fairy"


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def make_shortcuts(p: FairyPaths, folder: Path | None = None, run=subprocess.run) -> list[str]:
    """A Start Menu shortcut per registered Fairy program (and one without spaces, so
    "animebrain" finds "anime brain"). Windows only; elsewhere nothing is made."""
    apps = p.json("apps.json", {})
    if not apps or (sys.platform != "win32" and folder is None):
        return []
    folder = folder or start_menu_dir()
    folder.mkdir(parents=True, exist_ok=True)
    made: list[str] = []
    for name, info in sorted(apps.items()):
        target = str((info or {}).get("cmd", "")).strip()
        if not target or not os.path.exists(target):
            continue
        work = str((info or {}).get("folder") or os.path.dirname(target))
        safe = re.sub(r'[\\/:*?"<>|]', "", name).strip()
        for stem in dict.fromkeys([safe, safe.replace(" ", "")]):
            if not stem:
                continue
            lnk = folder / f"{stem}.lnk"
            script = (
                "$s=(New-Object -ComObject WScript.Shell).CreateShortcut("
                + _ps_quote(str(lnk))
                + ");$s.TargetPath="
                + _ps_quote(target)
                + ";$s.WorkingDirectory="
                + _ps_quote(work)
                + ";$s.Save()"
            )
            run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                check=True,
                capture_output=True,
            )
            made.append(stem)
    return made


# -- the user's own programs (registered in Fairy, or on the Desktop) --------------------

_PROG_EXT = (".lnk", ".exe", ".bat", ".cmd", ".url", ".py", ".pyw")
_RUNNERS = ("start.bat", "run.bat", "launch.bat", "start.cmd", "run.py", "main.py", "app.py")


def _pnorm(s: str) -> str:
    """"Anime Brain", "anime_brain", "AnimeBrain.exe" -> "animebrain"."""
    s = re.sub(r"\.(lnk|exe|bat|cmd|url|pyw?)$", "", s.strip().lower())
    return re.sub(r"[\s_\-.·]+", "", re.sub(r"^(the|my)\s+|\s+(app|program|프로그램|앱)$", "", s))


def guess_launch(path: str, depth: int = 0) -> str:
    """A folder -> what to run in it (a start script, an exe, a Python entry point), like Fairy did."""
    if not os.path.isdir(path):
        return path
    try:
        names = {n.lower(): n for n in os.listdir(path)}
    except OSError:
        return path
    for r in _RUNNERS[:4]:
        if r in names:
            return os.path.join(path, names[r])
    for low, n in sorted(names.items()):
        if low.endswith(".exe") and not re.search(r"unins|setup|install|update|crash", low):
            return os.path.join(path, n)
    # A built app (PyInstaller and the like) keeps its exe in dist/<App>/ or build/.
    for sub in ("dist", "release", "bin", "build"):
        if sub in names and depth < 2:
            inner = os.path.join(path, names[sub])
            got = guess_launch(inner, depth + 1)
            if got != inner:
                return got
            try:
                kids = sorted(k for k in os.listdir(inner) if os.path.isdir(os.path.join(inner, k)))
            except OSError:
                kids = []
            for k in kids:
                got = guess_launch(os.path.join(inner, k), depth + 2)
                if got.lower().endswith(".exe"):
                    return got
    for r in _RUNNERS[4:]:
        if r in names:
            return os.path.join(path, names[r])
    return path


def desktop_dirs() -> list[Path]:
    home = Path.home()
    out = [home / "Desktop", home / "OneDrive" / "Desktop", home / "OneDrive" / "바탕 화면", home / "바탕 화면"]
    if os.environ.get("PUBLIC"):
        out.append(Path(os.environ["PUBLIC"]) / "Desktop")
    return [d for d in out if d.is_dir()]


def programs(p: FairyPaths | None = None, desktop: list[Path] | None = None) -> dict[str, dict[str, str]]:
    """name -> {cmd, folder, window, desc}: the programs registered in Fairy first, then the
    Desktop's programs, shortcuts and folders (a folder runs what guess_launch finds in it)."""
    p = p or locate()
    out: dict[str, dict[str, str]] = {}
    for name, a in (p.json("apps.json", {}) or {}).items():
        if isinstance(a, dict) and str(a.get("cmd", "")).strip():
            out[str(name)] = {
                "cmd": str(a["cmd"]).strip(),
                "folder": str(a.get("folder") or ""),
                "window": str(a.get("window") or ""),
                "desc": str(a.get("desc") or ""),
            }
    seen = {_pnorm(n) for n in out}
    for d in desktop if desktop is not None else desktop_dirs():
        try:
            items = sorted(d.iterdir())
        except OSError:
            continue
        for f in items:
            if f.name.startswith(".") or f.name.lower() == "desktop.ini":
                continue
            if not (f.is_dir() or f.suffix.lower() in _PROG_EXT):
                continue
            name = f.name if f.is_dir() else f.stem
            if _pnorm(name) in seen:
                continue
            seen.add(_pnorm(name))
            cmd = guess_launch(str(f)) if f.is_dir() else str(f)
            out[name] = {"cmd": cmd, "folder": str(f if f.is_dir() else f.parent), "window": "", "desc": ""}
    return out


# Spoken Korean names of programs whose names are English.
KO_NAMES = {"애니브레인": "animebrain", "애니메브레인": "animebrain", "애니메이션브레인": "animebrain", "블렌더": "blender"}


def ko_names(text: str) -> str:
    for ko, en in KO_NAMES.items():
        text = text.replace(ko, en)
    return text


def close_name(a: str, b: str) -> bool:
    """Spelling slips: "animebrain" and "AnimBrain" are the same program (both 5+ letters,
    at most one letter in ten off)."""
    import difflib

    if len(a) < 5 or len(b) < 5:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.88


def name_in(name: str, flat: str) -> bool:
    """Does the (normalised) sentence *flat* mention the program *name*, allowing a slip?"""
    n = _pnorm(name)
    if len(n) < 4:
        return False
    if n in flat:
        return True
    if len(n) < 5:
        return False
    return any(close_name(n, flat[i : i + k]) for k in (len(n) - 1, len(n), len(n) + 1) for i in range(0, max(1, len(flat) - k + 1)))


def find_program(name: str, p: FairyPaths | None = None, desktop: list[Path] | None = None) -> tuple[str, dict[str, str]] | None:
    """The user's own program called *name*: exact (spaces and case ignored), then one whose
    name contains it or is contained in it (at least 3 letters), then its description."""
    q = _pnorm(ko_names(name))
    if len(q) < 2:
        return None
    progs = programs(p, desktop)
    for n, info in progs.items():
        if _pnorm(n) == q:
            return n, info
    for n, info in progs.items():
        if close_name(_pnorm(n), q):
            return n, info
    if len(q) >= 3:
        # Loose matches only among the programs registered in Fairy, and a Desktop item
        # only when its name starts with it: "word" must not open "Password Manager".
        reg = set((p or locate()).json("apps.json", {}) or {})
        part = [
            (n, i)
            for n, i in progs.items()
            if (n in reg and (q in _pnorm(n) or (len(_pnorm(n)) >= 3 and _pnorm(n) in q)))
            or (n not in reg and len(q) >= 4 and _pnorm(n).startswith(q))
        ]
        if part:
            return min(part, key=lambda x: len(x[0]))
        for n, info in progs.items():
            if n in reg and q in _pnorm(info.get("desc", "")):
                return n, info
    return None


def window_names(name: str, p: FairyPaths | None = None) -> list[str]:
    """Titles to look for when finding the program's window: the window title set in Fairy,
    its name, and the names of what it runs (a Python app's window is rarely its exe)."""
    hit = find_program(name, p)
    if not hit:
        return []
    n, info = hit
    cand = [info.get("window", ""), n, Path(info["cmd"]).stem, Path(info.get("folder") or "").name]
    out: list[str] = []
    for c in cand:
        c = c.strip().lower()
        if len(c) >= 3 and c not in out and c not in {"start", "run", "main", "app", "launch", "desktop"}:
            out.append(c)
    return out


def launch_program(info: dict[str, str], args: list[str] | None = None) -> None:
    """Run it the way Fairy did: in its own folder, no shell, arguments as a list."""
    target = info["cmd"]
    work = info.get("folder") or (target if os.path.isdir(target) else os.path.dirname(target)) or None
    if work and not os.path.isdir(work):
        work = None
    if sys.platform == "win32":
        if os.path.exists(target):
            argline = subprocess.list2cmdline([str(a) for a in args or []])
            os.startfile(target, "open", argline, work)  # type: ignore[attr-defined]  # noqa: S606 -- the user's own registered program
            return
        argv = [a.strip('"') for a in __import__("shlex").split(target, posix=False)]
    elif os.path.exists(target):
        if sys.platform == "darwin" and (target.endswith(".app") or not os.access(target, os.X_OK)):
            argv = ["open", target] + (["--args"] if args else [])
        elif not os.access(target, os.X_OK):
            argv = ["xdg-open", target]
        else:
            argv = [target]
    else:
        argv = __import__("shlex").split(target)
    subprocess.Popen(  # noqa: S603 -- the user's own registered program, no shell
        argv + [str(a) for a in args or []],
        cwd=work,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=sys.platform != "win32",
    )


def records_dir() -> Path:
    return get_config_dir() / "fairy"


def export_records(p: FairyPaths) -> list[Path]:
    """Fairy's conversations and office jobs as Markdown under <config>/fairy/."""
    out = records_dir()
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    chat = p.json("chat.json", [])
    if chat:
        lines = ["# Fairy 대화 기록", ""]
        for m in chat:
            if not isinstance(m, dict):
                continue
            # Fairy's chat.json: {"at": "HH:MM", "dev": device, "me": what was said, "say": Fairy's answer}
            when, dev = m.get("at", ""), m.get("dev", "")
            if str(m.get("me", "")).strip():
                lines.append(f"- {when} 마스터({dev}): {str(m['me']).strip()}")
            if str(m.get("say", "")).strip():
                lines.append(f"- {when} Fairy: {str(m['say']).strip()}")
        f = out / "대화기록.md"
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(f)
    state = _office_state(p)
    jobs = state.get("jobs", [])
    if jobs:
        lines = ["# Fairy 오피스 업무 기록", ""]
        for j in jobs:
            lines.append(f"## {j.get('title', '(제목 없음)')} [{j.get('status', '')}]")
            if j.get("detail"):
                lines.append(str(j["detail"]).strip())
            for st in j.get("steps", []) or []:
                res = str(st.get("result", "")).strip()
                lines.append(f"- {st.get('title', '')} ({st.get('status', '')}): {res[:1500]}")
            for r in j.get("reports", []) or []:
                lines.append(f"- 보고 {r.get('who', '')}: {str(r.get('text', '')).strip()[:1500]}")
            lines.append("")
        f = out / "오피스기록.md"
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(f)
    return written


def _when(s: Any) -> float | None:
    from datetime import datetime

    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except (TypeError, ValueError):
        return None


def import_schedule(p: FairyPaths, db_path: Path | None = None, now: float | None = None) -> int:
    """Fairy's upcoming events and open tasks with a due time -> Ultron reminders."""
    db = p.json("schedule.json", {})
    now = time.time() if now is None else now
    todo: list[tuple[float, str]] = []
    for ev in db.get("events", []) or []:
        start = _when(ev.get("start"))
        if start is None or start < now:
            continue
        due = start - 60 * int(ev.get("remind_min") or 0)
        todo.append((max(due, now + 60), f"일정: {ev.get('title', '')}"))
    for t in db.get("tasks", []) or []:
        due = _when(t.get("due"))
        if t.get("done") or due is None or due < now:
            continue
        todo.append((due, f"할 일: {t.get('title', '')}"))
    if not todo:
        return 0
    if db_path is None:
        from ultron.server.ultron_safety import db as open_db

        con = open_db()
    else:
        con = sqlite3.connect(db_path)
        con.execute(
            "CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, due REAL, text TEXT, done INTEGER DEFAULT 0)"
        )
    n = 0
    with con:
        for due, text in todo:
            if con.execute("SELECT 1 FROM reminders WHERE text=? AND abs(due-?)<1", (text, due)).fetchone():
                continue
            con.execute("INSERT INTO reminders (due, text) VALUES (?,?)", (due, text))
            n += 1
    con.close()
    return n


def export_more(p: FairyPaths) -> list[Path]:
    """Open tasks, learned voice shortcuts, the last daily brief -> Markdown under <config>/fairy/."""
    out = records_dir()
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    db = p.json("schedule.json", {})
    tasks = [t for t in db.get("tasks", []) or [] if not t.get("done")]
    events = db.get("events", []) or []
    if tasks or events:
        lines = ["# Fairy 일정과 할 일", "", "## 할 일"]
        lines += [f"- {t.get('title', '')}" + (f" (기한 {t['due']})" if t.get("due") else "") for t in tasks]
        lines += ["", "## 일정"]
        lines += [f"- {e.get('start', '')} {e.get('title', '')}" for e in sorted(events, key=lambda e: str(e.get("start")))]
        f = out / "일정과할일.md"
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(f)
    sc = p.json("shortcuts.json", [])
    if sc:
        lines = ["# Fairy가 배운 말 명령", ""]
        for x in sc:
            cmds = ", ".join(str(c.get("action", c)) for c in x.get("commands", []) if isinstance(c, dict))
            lines.append(f"- \"{x.get('phrase', '')}\" → {cmds}")
        f = out / "말명령.md"
        f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append(f)
    brief = p.json("brief.json", {})
    if brief.get("brief"):
        f = out / "마지막브리핑.md"
        f.write_text(f"# Fairy 브리핑 ({brief.get('date', '')})\n\n{brief['brief']}\n", encoding="utf-8")
        written.append(f)
    return written


def telegram_link(p: FairyPaths, keys: dict[str, str], config_toml: Path | None = None) -> str:
    """Fairy's Telegram bot -> Ultron (the token in the keys, the chat id in config.toml).
    Returns what happened, in a few words; '' when Fairy had no bot."""
    s = p.json("settings.json", {})
    token, chat = str(s.get("telegram_token") or "").strip(), str(s.get("telegram_chat") or "").strip()
    if not token:
        return ""
    keys.setdefault("TELEGRAM_BOT_TOKEN", token)
    if not chat:
        return "봇 토큰만 옮김 (대화방 번호 없음)"
    cfg = config_toml or get_config_dir() / "config.toml"
    text = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    if "[channel.telegram]" in text:
        return "봇 토큰 옮김 (config.toml에 텔레그램 설정이 이미 있어 그대로 둠)"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text.rstrip() + f'\n\n[channel.telegram]\nallowed_chat_ids = "{chat}"\n', encoding="utf-8")
    return "봇 토큰과 대화방 옮김"


def note_roots(p: FairyPaths | None = None) -> list[Path]:
    p = p or locate()
    return [r for r in (p.vault, p.knowledge, p.office, records_dir()) if r.is_dir()]


def _notes(roots: list[Path]):
    for root in roots:
        for f in root.rglob("*.md"):
            if any(part in (".obsidian", ".git", "node_modules") for part in f.parts):
                continue
            yield root, f


_LINK = re.compile(r"\[\[([^\]|#]+)")
_TOK = re.compile(r"[0-9A-Za-z가-힣]{2,}")
MAX_NODES = 420


def build_graph(p: FairyPaths | None = None) -> dict[str, Any]:
    """Fairy's knowledge as a brain: notes (Obsidian vault), lessons, staff, jobs, apps,
    wired by [[links]], who works on what, and shared words. The HUD's centre draws it."""
    p = p or locate()
    nodes: dict[str, dict[str, Any]] = {"fairy": {"id": "fairy", "label": "Fairy", "kind": "core"}}
    index = {"fairy": "fairy", "페어리": "fairy"}
    texts: dict[str, str] = {}
    edges: dict[tuple[str, str], bool] = {}

    def link(a: str, b: str, weak: bool = False) -> None:
        if a != b and a in nodes and b in nodes:
            k = (a, b) if a < b else (b, a)
            edges[k] = edges.get(k, True) and weak

    files = []
    for root in (p.vault, records_dir()):
        if root.is_dir():
            files += [(root, f) for _, f in _notes([root]) if "Log" not in f.relative_to(root).parts]
    lessons = sorted((p.knowledge / "Lessons").glob("*.md"), key=lambda f: -f.stat().st_mtime)[:160] if (p.knowledge / "Lessons").is_dir() else []
    files = sorted(files, key=lambda rf: -rf[1].stat().st_mtime)[: MAX_NODES - 60 - len(lessons)]
    for root, f in files:
        top = f.relative_to(root).parts[0]
        kind = "daily" if top == "Daily" else "self" if top in ("Fairy", "fairy") else "note"
        nid = "n:" + f.stem.lower()
        nodes[nid] = {"id": nid, "label": f.stem, "kind": kind}
        index.setdefault(f.stem.lower(), nid)
        try:
            texts[nid] = f.read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            texts[nid] = ""
    st = _office_state(p)
    for x in st.get("staff", []) or []:
        nid = "s:" + str(x.get("id", x.get("name", "")))
        nodes[nid] = {"id": nid, "label": str(x.get("name", "")), "kind": "staff", "sub": str(x.get("role", ""))}
        index[str(x.get("name", "")).lower()] = nid
    for f in lessons:
        nid = "k:" + f.stem.lower()
        nodes[nid] = {"id": nid, "label": re.sub(r"^\d{4}-\d{2}-\d{2} ", "", f.stem), "kind": "lesson"}
        index.setdefault(f.stem.lower(), nid)
        try:
            texts[nid] = f.read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            texts[nid] = ""
    for name, a in (p.json("apps.json", {}) or {}).items():
        nid = "a:" + str(name).lower()
        nodes[nid] = {"id": nid, "label": str(name), "kind": "app", "sub": str((a or {}).get("desc", "")) if isinstance(a, dict) else ""}
        index.setdefault(str(name).lower(), nid)
    for j in st.get("jobs", []) or []:
        if j.get("status") in ("queued", "running", "waiting", "review"):
            nid = "j:" + str(j.get("id"))
            nodes[nid] = {"id": nid, "label": str(j.get("title", "")), "kind": "job", "sub": str(j.get("status"))}

    for nid, text in texts.items():  # [[wiki links]] = strong
        for l in _LINK.findall(text):
            link(nid, index.get(l.strip().lower(), ""))
    for nid, n in nodes.items():
        if n["kind"] in ("self", "staff", "job", "app"):
            link(nid, "fairy")
    for j in st.get("jobs", []) or []:
        for stp in j.get("steps", []) or []:
            link("j:" + str(j.get("id")), "s:" + str(stp.get("staff_id")))
    days = sorted(n for n, m in nodes.items() if m["kind"] == "daily")
    for a, b in zip(days, days[1:]):
        link(a, b, weak=True)
    deg: dict[str, int] = {}
    for a, b in edges:
        deg[a] = deg.get(a, 0) + 1
        deg[b] = deg.get(b, 0) + 1
    toks = {nid: {t.lower() for t in _TOK.findall(nodes[nid]["label"]) if not t.isdigit()} for nid in texts}
    for a in toks:  # loosely tie lonely notes to ones that share words in their titles
        if deg.get(a, 0) >= 3 or not toks[a]:
            continue
        best = sorted(((len(toks[a] & toks[b]), b) for b in toks if b != a and toks[a] & toks[b]), reverse=True)[:2]
        for _, b in best:
            link(a, b, weak=True)
    return {"nodes": list(nodes.values()), "edges": [[a, b, w] for (a, b), w in edges.items()]}


def run_import(p: FairyPaths, db_path: Path | None = None, shortcut_dir: Path | None = None) -> ImportReport:
    rep = ImportReport()
    rep.persona, call = write_persona(p)
    rep.facts = import_facts(p, db_path)
    try:
        rep.shortcuts = make_shortcuts(p, shortcut_dir)
    except (OSError, subprocess.CalledProcessError) as exc:
        rep.skipped.append(f"바로가기: {exc}")
    rep.records = export_records(p) + export_more(p)
    rep.reminders = import_schedule(p, db_path)
    rep.notes = sum(1 for _ in _notes(note_roots(p)))
    return rep


# -- searching Fairy's notes (the fairy_notes tool) ----------------------------------


def _words(q: str) -> list[str]:
    return [w for w in re.findall(r"[\w가-힣]+", q.lower()) if len(w) >= 2][:8]


def search_notes(query: str, limit: int = 5, roots: list[Path] | None = None) -> list[dict[str, str]]:
    """Notes whose name or text has the query's words, best first, with a short snippet."""
    words = _words(query)
    if not words:
        return []
    hits: list[tuple[int, float, dict[str, str]]] = []
    for root, f in _notes(roots if roots is not None else note_roots()):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        low = text.lower()
        name = f.stem.lower()
        score = sum(low.count(w) + 5 * (w in name) for w in words)
        if not score or not all(w in low or w in name for w in words[:3]):
            continue
        pos = min((low.find(w) for w in words if w in low), default=0)
        snippet = re.sub(r"\s+", " ", text[max(0, pos - 80) : pos + 320]).strip()
        hits.append(
            (
                score,
                f.stat().st_mtime,
                {"note": str(f.relative_to(root.parent)), "snippet": snippet},
            )
        )
    hits.sort(key=lambda h: (-h[0], -h[1]))
    return [h[2] for h in hits[:limit]]


def read_note(name: str, roots: list[Path] | None = None, limit: int = 4000) -> str:
    """One note's text, found by its path from search_notes or by its name."""
    want = name.strip().replace("\\", "/").lower()
    if not want:
        return ""
    for root, f in _notes(roots if roots is not None else note_roots()):
        rel = str(f.relative_to(root.parent)).replace("\\", "/").lower()
        if rel == want or f.stem.lower() == want.removesuffix(".md"):
            return f.read_text(encoding="utf-8", errors="replace")[:limit]
    return ""


# -- which brain: Claude or the local Ollama model -----------------------------------

CLAUDE_MODELS = ("claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5")
LOCAL_MODEL = "qwen3.5:2b"


def brain_keys(choice: str, model: str = "", api_key: str = "") -> dict[str, str]:
    """The cloud-keys.env values for a brain choice: 'claude' or 'local'."""
    base = {
        "ULTRON_PERSONA": NAME,
        "ULTRON_REPLY_LANGUAGE": "Korean",
        "ULTRON_STT_LANGUAGE": "ko",
        "ULTRON_VOICE": "ko-KR-SunHiNeural",
        "ULTRON_PITCH": "+12Hz",
        "ULTRON_RATE": "+6%",
        "ULTRON_FX": "0",
        "OMNIROUTE_LOCAL_FALLBACK": LOCAL_MODEL,
    }
    if choice == "claude-app":
        base.update(
            ULTRON_PROVIDER="claude-app",
            ULTRON_API_BASE="",
            ULTRON_BRAIN_MODEL=model or CLAUDE_MODELS[0],
            ULTRON_CLAUDE_APP="1",
        )
    elif choice == "claude":
        base.update(
            ULTRON_PROVIDER="claude",
            ULTRON_API_BASE="",
            ULTRON_BRAIN_MODEL=model or CLAUDE_MODELS[0],
        )
        if api_key:
            base["ANTHROPIC_API_KEY"] = api_key
    else:
        base.update(
            ULTRON_PROVIDER="",
            ULTRON_API_BASE="",
            ULTRON_BRAIN_MODEL="",
            ULTRON_CLAUDE_APP="0",  # chosen: don't switch to a signed-in Claude by itself
        )
    return base


def brain_choice(choice: str) -> dict[str, str]:
    """Only which brain thinks: the voice and language settings stay as they are."""
    names = ("ULTRON_PROVIDER", "ULTRON_API_BASE", "ULTRON_BRAIN_MODEL", "ULTRON_CLAUDE_APP")
    keys = brain_keys(choice)
    return {k: keys[k] for k in names}


def current_brain(keys: dict[str, str]) -> str:
    if keys.get("ULTRON_PROVIDER", "").strip() == "claude-app":
        return f"Claude 로그인 ({keys.get('ULTRON_BRAIN_MODEL') or CLAUDE_MODELS[0]}, API 키 없음)"
    if keys.get("ULTRON_PROVIDER", "").strip() == "claude":
        return f"Claude ({keys.get('ULTRON_BRAIN_MODEL') or CLAUDE_MODELS[2]})"
    if not keys.get("ULTRON_PROVIDER", "").strip():
        return f"울트론 로컬 모델 ({keys.get('OMNIROUTE_LOCAL_FALLBACK') or LOCAL_MODEL})"
    return keys["ULTRON_PROVIDER"]
