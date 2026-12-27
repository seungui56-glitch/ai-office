"""Fairy inside Ultron: persona, import of Fairy's files, notes search, brain choice."""

from __future__ import annotations

import json
import sqlite3

import pytest
from click.testing import CliRunner

from ultron import fairy, first_run


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An Ultron config dir and Fairy's three folders, as Fairy leaves them."""
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path / "oj"))
    for k in ("ULTRON_PERSONA", "ULTRON_CALL_ME", "FAIRY_VAULT", "FAIRY_KNOWLEDGE", "FAIRY_WORKSPACE"):
        monkeypatch.delenv(k, raising=False)
    fairy._PERSONA_CACHE.clear()
    vault, know, office = tmp_path / "FairyVault", tmp_path / "FairyKnowledge", tmp_path / "FairyOffice"
    (vault / ".fairy").mkdir(parents=True)
    (vault / "Fairy").mkdir()
    (vault / "Notes").mkdir()
    (know / ".office").mkdir(parents=True)
    office.mkdir()
    app = tmp_path / "anime brain"
    app.mkdir()
    (app / "start.bat").write_text("@echo off")
    (vault / ".fairy" / "settings.json").write_text(json.dumps({"user_title": "마스터", "work_start": "10:00"}))
    (vault / ".fairy" / "apps.json").write_text(
        json.dumps({"anime brain": {"cmd": str(app / "start.bat"), "desc": "", "folder": str(app), "window": ""}})
    )
    (vault / ".fairy" / "chat.json").write_text(
        json.dumps([{"at": "10:01", "dev": "휴대폰", "me": "오늘 일정", "say": "오늘은 회의가 있습니다."}], ensure_ascii=False)
    )
    (vault / ".fairy" / "phone_budget.json").write_text(
        json.dumps({"usable": 900000, "spent": 120000, "remaining": 780000, "perDay": 40000, "level": "ok"})
    )
    (vault / "Fairy" / "Profile.md").write_text(
        "# Fairy가 마스터에 대해 배운 것\n\n- (2026-11-02) 커피는 아메리카노\n- (2026-11-03) 애니 분석을 좋아함\n",
        encoding="utf-8",
    )
    (vault / "Notes" / "귀멸 3화 분석.md").write_text(
        "# 귀멸 3화 분석\n\nanime brain 결과: 전투 장면 작화 밀도가 높다.\n", encoding="utf-8"
    )
    (know / ".office" / "state.json").write_text(
        json.dumps(
            {
                "companies": [{"id": "c1", "name": "Fairy 오피스"}],
                "staff": [{"id": "s1", "name": "모모", "role": "리서치"}],
                "jobs": [
                    {
                        "id": "j1",
                        "title": "영상 분석",
                        "status": "done",
                        "detail": "animebrain으로 분석",
                        "steps": [{"title": "조종", "status": "done", "result": "분석 완료"}],
                        "reports": [{"who": "모모", "text": "정리했습니다"}],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_import_moves_fairy_in(home):
    p = fairy.locate(home / "FairyVault", home / "FairyKnowledge", home / "FairyOffice")
    rep = fairy.run_import(p, db_path=home / "u.db", shortcut_dir=home / "menu")
    soul = (rep.persona / "SOUL.md").read_text(encoding="utf-8")
    mem = (rep.persona / "MEMORY.md").read_text(encoding="utf-8")
    user = (rep.persona / "USER.md").read_text(encoding="utf-8")
    assert "Fairy" in soul and '"마스터"' in soul and "fairy_notes" in soul
    assert "anime brain" in mem and "모모(리서치)" in mem and "영상 분석(done)" in mem and "780,000원" in mem
    assert "커피는 아메리카노" in user and "10:00" in user
    facts = [r[0] for r in sqlite3.connect(home / "u.db").execute("SELECT fact FROM memory ORDER BY id")]
    assert facts == ["커피는 아메리카노", "애니 분석을 좋아함"] and rep.facts == 2
    assert fairy.import_facts(p, home / "u.db") == 0  # running it again adds nothing twice
    chat = (fairy.records_dir() / "대화기록.md").read_text(encoding="utf-8")
    office = (fairy.records_dir() / "오피스기록.md").read_text(encoding="utf-8")
    assert "마스터(휴대폰): 오늘 일정" in chat and "Fairy: 오늘은 회의가 있습니다." in chat
    assert "## 영상 분석 [done]" in office and "분석 완료" in office and "모모: 정리했습니다" in office
    assert rep.notes >= 4


def test_shortcuts_for_registered_programs(home):
    p = fairy.locate(home / "FairyVault")
    calls = []
    made = fairy.make_shortcuts(p, home / "menu", run=lambda cmd, **k: calls.append(cmd))
    assert made == ["anime brain", "animebrain"]  # "animebrain" also finds it
    assert all(c[0] == "powershell" and "CreateShortcut" in c[-1] and "start.bat" in c[-1] for c in calls)
    assert "'" + str(home / "menu" / "animebrain.lnk").replace("'", "''") + "'" in calls[1][-1]


def test_persona_replaces_ultron_only_when_on(home, monkeypatch):
    p = fairy.locate(home / "FairyVault", home / "FairyKnowledge")
    fairy.write_persona(p)
    msgs = [
        {"role": "system", "content": "You are Ultron. Address the user as 'sir'."},
        {"role": "assistant", "content": "I am Ultron, sir, an Artificial Intelligence."},
        {"role": "user", "content": "Ultron 켜 줘"},
    ]
    assert fairy.apply_persona(msgs) is msgs  # no persona: unchanged
    assert fairy.ready_line() == "Yes, sir?"
    monkeypatch.setenv("ULTRON_PERSONA", "fairy")
    out = fairy.apply_persona(msgs)
    assert out[0]["role"] == "system" and "당신은 'Fairy'" in out[0]["content"] and "'마스터'" in out[0]["content"]
    assert out[1]["content"] == "You are Fairy. Address the user as 마스터."
    assert out[2]["content"] == "I am Fairy, 마스터, an Artificial Intelligence."
    assert out[-1] == msgs[2]  # what the user said is never rewritten
    assert fairy.ready_line() == "네, 마스터." and "마스터" in fairy.offline_line()


def test_persona_name_comes_from_the_keys_file(home, monkeypatch):
    first_run.write_keys({"ULTRON_PERSONA": "fairy", "ULTRON_CALL_ME": "주인님"})
    assert fairy.active() == "fairy" and fairy.title() == "주인님"
    first_run.write_keys({"ULTRON_PERSONA": "../../etc"})
    assert fairy.active() == ""  # only a plain name, never a path


def test_notes_search_and_read(home):
    roots = [home / "FairyVault", home / "FairyKnowledge"]
    hits = fairy.search_notes("귀멸 분석", roots=roots)
    assert hits and hits[0]["note"].replace("\\", "/") == "FairyVault/Notes/귀멸 3화 분석.md"
    assert "작화 밀도" in hits[0]["snippet"]
    assert "작화 밀도" in fairy.read_note(hits[0]["note"], roots=roots)
    assert "작화 밀도" in fairy.read_note("귀멸 3화 분석", roots=roots)
    assert fairy.search_notes("없는단어조합", roots=roots) == [] and fairy.read_note("", roots=roots) == ""


def test_fairy_tools_answer_as_untrusted_notes(home, monkeypatch):
    from ultron.server import fairy_tools

    monkeypatch.setenv("FAIRY_VAULT", str(home / "FairyVault"))
    monkeypatch.setenv("FAIRY_KNOWLEDGE", str(home / "FairyKnowledge"))
    r = fairy_tools.run("fairy_notes", {"query": "귀멸"}, "")
    assert r["untrusted"] and "작화" in r["data"][0]["snippet"]
    assert fairy_tools.run("fairy_notes", {"query": "zzzz"}, "") == "No Fairy note matches that."
    assert "작화" in fairy_tools.run("fairy_read", {"note": r["data"][0]["note"]}, "")["data"]


def test_fairy_tools_load_only_with_the_persona(home, monkeypatch):
    from ultron.server import ultron_brain

    names = lambda: {t["function"]["name"] for t in ultron_brain._all_tools()}  # noqa: E731
    assert "fairy_notes" not in names()
    monkeypatch.setenv("ULTRON_PERSONA", "fairy")
    assert {"fairy_notes", "fairy_read"} <= names()


def test_brain_choice_claude_or_local(home):
    claude = fairy.brain_keys("claude", "claude-opus-5-5", "sk-ant-test")
    assert claude["ULTRON_PROVIDER"] == "claude" and claude["ULTRON_BRAIN_MODEL"] == "claude-opus-5-5"
    assert claude["ANTHROPIC_API_KEY"] == "sk-ant-test" and claude["OMNIROUTE_LOCAL_FALLBACK"] == "qwen3.5:2b"
    local = fairy.brain_keys("local")
    assert local["ULTRON_PROVIDER"] == "" and "ANTHROPIC_API_KEY" not in local
    assert local["ULTRON_PERSONA"] == "fairy" and local["ULTRON_STT_LANGUAGE"] == "ko"
    assert fairy.current_brain(claude).startswith("Claude (claude-opus-5-5")
    assert fairy.current_brain(local).startswith("울트론 로컬 모델")


def test_cli_import_asks_which_brain(home):
    from ultron.cli import cli

    args = ["fairy", "import", "--vault", str(home / "FairyVault"), "--knowledge", str(home / "FairyKnowledge")]
    r = CliRunner().invoke(cli, args, input="2\n")
    assert r.exit_code == 0, r.output
    assert "어느 두뇌로 생각할까요?" in r.output and "울트론 로컬 모델" in r.output
    keys = first_run.read_keys()
    assert keys["ULTRON_PERSONA"] == "fairy" and keys["ULTRON_PROVIDER"] == "" and keys["ULTRON_CALL_ME"] == "마스터"
    r = CliRunner().invoke(cli, ["fairy", "brain", "--claude", "--model", "claude-haiku-5-5"])
    assert r.exit_code == 0 and first_run.read_keys()["ULTRON_PROVIDER"] == "claude-app"
    r = CliRunner().invoke(cli, ["fairy", "status"])
    assert "Claude 로그인 (claude-haiku-5-5" in r.output


def test_korean_wake_word_and_pack():
    from ultron import languages, ultron_desktop

    assert ultron_desktop._WAKE_ANY.search("페어리야 날씨 알려 줘")
    assert ultron_desktop._WAKE_ANY.search("hey fairy")
    assert languages.get("ko")["tts_voice"] == "ko-KR-SunHiNeural"


def test_schedule_shortcuts_brief_and_telegram_move_too(home):
    from datetime import datetime, timedelta

    p = fairy.locate(home / "FairyVault", home / "FairyKnowledge")
    soon = datetime.now() + timedelta(days=1)
    past = datetime.now() - timedelta(days=1)
    st = home / "FairyVault" / ".fairy"
    (st / "schedule.json").write_text(json.dumps({
        "events": [{"title": "치과", "start": soon.isoformat(timespec="minutes"), "remind_min": 30},
                   {"title": "지난 일", "start": past.isoformat(timespec="minutes")}],
        "tasks": [{"title": "보고서", "due": soon.isoformat(timespec="minutes"), "done": False},
                  {"title": "끝난 일", "due": soon.isoformat(timespec="minutes"), "done": True},
                  {"title": "기한 없음", "due": None, "done": False}],
    }, ensure_ascii=False), encoding="utf-8")
    (st / "shortcuts.json").write_text(json.dumps([{"phrase": "출근", "commands": [{"action": "work_start"}]}]), encoding="utf-8")
    (st / "brief.json").write_text(json.dumps({"date": "2026-12-20", "brief": "오늘은 맑습니다."}, ensure_ascii=False), encoding="utf-8")
    settings = json.loads((st / "settings.json").read_text())
    (st / "settings.json").write_text(json.dumps({**settings, "telegram_token": "123:abc", "telegram_chat": "42"}))
    db = home / "u.db"
    assert fairy.import_schedule(p, db) == 2
    assert fairy.import_schedule(p, db) == 0  # not twice
    rows = dict((t, d) for d, t in sqlite3.connect(db).execute("SELECT due, text FROM reminders"))
    assert set(rows) == {"일정: 치과", "할 일: 보고서"}
    assert abs(rows["일정: 치과"] - (soon.replace(second=0, microsecond=0).timestamp() - 1800)) < 61
    files = {f.name: f.read_text(encoding="utf-8") for f in fairy.export_more(p)}
    assert "보고서" in files["일정과할일.md"] and "끝난 일" not in files["일정과할일.md"]
    assert '"출근" → work_start' in files["말명령.md"] and "맑습니다" in files["마지막브리핑.md"]
    keys: dict[str, str] = {}
    cfg = home / "config.toml"
    assert fairy.telegram_link(p, keys, cfg) == "봇 토큰과 대화방 옮김"
    assert keys["TELEGRAM_BOT_TOKEN"] == "123:abc" and 'allowed_chat_ids = "42"' in cfg.read_text()
    assert "이미 있어" in fairy.telegram_link(p, keys, cfg)


def test_knowledge_graph_from_vault(home):
    p = fairy.locate(home / "FairyVault", home / "FairyKnowledge")
    (home / "FairyVault" / "애니 분석.md").write_text("animebrain 결과 [[작화 노트]]", encoding="utf-8")
    (home / "FairyVault" / "작화 노트.md").write_text("선과 색", encoding="utf-8")
    g = fairy.build_graph(p)
    ids = {n["id"]: n for n in g["nodes"]}
    assert ids["fairy"]["kind"] == "core"
    assert ids["n:애니 분석"]["label"] == "애니 분석"
    pairs = {tuple(sorted(e[:2])) for e in g["edges"]}
    assert tuple(sorted(("n:애니 분석", "n:작화 노트"))) in pairs


def test_own_programs_registered_and_on_the_desktop(tmp_path, monkeypatch):
    from ultron import fairy

    vault = tmp_path / "FairyVault"
    (vault / ".fairy").mkdir(parents=True)
    app = tmp_path / "AnimeBrain"
    app.mkdir()
    (app / "start.bat").write_text("@echo off")
    (vault / ".fairy" / "apps.json").write_text(
        json.dumps({"Anime Brain": {"cmd": str(app / "start.bat"), "folder": str(app), "window": "AnimeBrain Studio", "desc": "영상 분석"}}),
        encoding="utf-8",
    )
    desk = tmp_path / "Desktop"
    desk.mkdir()
    (desk / "Password Manager.lnk").write_text("x")
    (desk / "Blender 4.2.lnk").write_text("x")
    tool = desk / "MyTool"
    tool.mkdir()
    (tool / "run.py").write_text("print(1)")
    p = fairy.FairyPaths(vault=vault, knowledge=tmp_path / "k", office=tmp_path / "o")

    assert fairy.find_program("animebrain", p, [desk])[0] == "Anime Brain"
    assert fairy.find_program("애니메이션 영상 분석", p, [desk]) is None
    assert fairy.find_program("영상 분석", p, [desk])[0] == "Anime Brain"
    assert fairy.find_program("blender", p, [desk])[0] == "Blender 4.2"
    assert fairy.find_program("word", p, [desk]) is None  # never "Password Manager"
    name, info = fairy.find_program("MyTool", p, [desk])
    assert name == "MyTool" and info["cmd"].endswith("run.py")

    monkeypatch.setattr(fairy, "locate", lambda *a, **k: p)
    monkeypatch.setattr(fairy, "desktop_dirs", lambda: [desk])
    assert fairy.window_names("animebrain")[:2] == ["animebrain studio", "anime brain"]


def test_open_app_launches_the_users_own_program(tmp_path, monkeypatch):
    from ultron import fairy
    from ultron.server import pc_control

    ran = []
    monkeypatch.setattr(pc_control, "_running", lambda key: None)
    monkeypatch.setattr(fairy, "find_program", lambda key, *a: ("Anime Brain", {"cmd": "x"}) if key == "animebrain" else None)
    monkeypatch.setattr(fairy, "launch_program", lambda info, args=None: ran.append((info, args)))
    out = pc_control.run("open_app", {"name": "AnimeBrain", "args": "--url https://youtu.be/x"}, "animebrain 켜 줘")
    assert out.startswith("Opened Anime Brain")
    assert ran == [({"cmd": "x"}, ["--url", "https://youtu.be/x"])]


def test_own_program_and_link_go_straight_in(monkeypatch):
    import json as _json

    from ultron import fairy
    from ultron.server import pc_control, ultron_brain

    calls = []
    monkeypatch.setattr(fairy, "programs", lambda *a, **k: {"AnimeBrain": {"cmd": "x"}, "사진": {"cmd": "y"}})
    monkeypatch.setattr(pc_control, "_running", lambda key: 1)
    monkeypatch.setattr(ultron_brain.time, "sleep", lambda s: None)

    def tool(conv, name, args, said=""):
        calls.append((name, args))
        if name == "open_app":
            return "Opened AnimeBrain."
        if name == "desktop_elements":
            return _json.dumps({"window": "AnimeBrain", "elements": ["#1 Text 유튜브 링크", "#2 Edit 주소", "#3 Button 분석 시작"]})
        return "ok"

    monkeypatch.setattr(ultron_brain, "_run_tool", tool)
    said = "AnimeBrain 켜서 https://www.youtube.com/watch?v=smSmgJdttfI 분석해 줘"
    out = ultron_brain._own_app("c", said)
    assert "분석 시작" in out
    assert calls[0] == ("open_app", {"name": "AnimeBrain"})
    assert ("desktop_type", {"app": "AnimeBrain", "id": 2, "text": "https://www.youtube.com/watch?v=smSmgJdttfI"}) in calls
    assert ("desktop_click", {"app": "AnimeBrain", "id": 3}) in calls
    calls.clear()
    assert ultron_brain._own_app("c", "애니브레인 꺼 줘") is None
    assert ultron_brain._own_app("c", "오늘 날씨 알려줘") is None
    assert ultron_brain._own_app("c", "animebrain 켜") == "AnimeBrain을(를) 켰습니다."


def test_program_names_allow_slips_and_korean():
    from ultron import fairy

    for said in ("animebrain 켜서 분석해 줘", "애니브레인 켜", "AnimBrain 실행"):
        assert fairy.name_in("AnimBrain", fairy._pnorm(fairy.ko_names(said)))
    assert not fairy.name_in("AnimBrain", fairy._pnorm("오늘 브레인스토밍 하자"))


def test_persona_ends_with_korean_only(monkeypatch):
    from ultron import fairy

    monkeypatch.setattr(fairy, "persona_text", lambda: "Fairy")
    out = fairy.apply_persona([{"role": "system", "content": "Reply in English."}, {"role": "user", "content": "hi"}])
    assert out[-1] == {"role": "user", "content": "hi"}  # the request stays last
    assert "Korean" in out[-2]["content"] and out[-2]["role"] == "system"


def test_claude_gets_room_to_think_and_no_temperature(monkeypatch):
    """Current Claude models refuse a temperature and think inside max_tokens."""
    import contextlib

    import httpx

    from ultron.server import pilot_mode, ultron_brain

    assert fairy.brain_keys("claude")["ULTRON_BRAIN_MODEL"] == "claude-opus-5-6"
    monkeypatch.setenv("ULTRON_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.delenv("ULTRON_API_BASE", raising=False)
    sent = []

    class R:
        def raise_for_status(self): ...

        def iter_lines(self):
            return iter(['data: {"choices":[{"delta":{"content":"ok"}}]}', "data: [DONE]"])

    @contextlib.contextmanager
    def stream(method, url, json=None, **kw):
        sent.append((url, json))
        yield R()

    monkeypatch.setattr(httpx, "stream", stream)
    msgs = [{"role": "user", "content": "hi"}]
    list(ultron_brain._chat_stream(msgs, model="claude-opus-5-6"))
    list(pilot_mode._stream(msgs))
    assert len(sent) == 2
    for url, body in sent:
        assert url == "https://api.anthropic.com/v1/chat/completions"
        assert "temperature" not in body and "reasoning_effort" not in body
        assert body["max_tokens"] >= 4000


def test_built_exe_in_dist_beats_the_source(tmp_path):
    from ultron import fairy

    app = tmp_path / "AnimBrain"
    (app / "dist" / "AnimBrain" / "_internal").mkdir(parents=True)
    (app / "main.py").write_text("print(1)")
    (app / "dist" / "AnimBrain" / "AnimeBrain.exe").write_text("x")
    assert fairy.guess_launch(str(app)).endswith("AnimeBrain.exe")
