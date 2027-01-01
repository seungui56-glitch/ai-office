"""Claude through the signed-in Claude Code: a fake `claude` stands in for the real one."""

import json
import os
import stat
import sys

import pytest

from ultron import claude_app, fairy

TOOLS = [
    {"type": "function", "function": {"name": "open_app", "description": "d", "parameters": {}}}
]


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A `claude` that records its request and writes the given pieces."""
    if sys.platform == "win32":
        pytest.skip("the stand-in is a shell script")

    def make(pieces, error=""):
        exe, log = tmp_path / "claude", tmp_path / "log.json"
        exe.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys\n"
            "a = sys.argv\n"
            "if a[1] == 'auth': print(json.dumps({'loggedIn': True})); sys.exit()\n"
            "s = open(a[a.index('--system-prompt-file') + 1], encoding='utf-8').read()\n"
            f"json.dump({{'argv': a, 'system': s, 'stdin': sys.stdin.read(), 'key': os.environ.get('ANTHROPIC_API_KEY')}}, open({str(log)!r}, 'w'))\n"
            f"for t in {pieces!r}: print(json.dumps({{'type': 'stream_event', 'event': {{'delta': {{'type': 'text_delta', 'text': t}}}}}}))\n"
            f"print(json.dumps({{'type': 'result', 'is_error': {bool(error)}, 'result': {error!r}}}))\n"
        )
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setattr(claude_app, "cli", lambda: str(exe))
        monkeypatch.setitem(claude_app._status, "at", 0.0)
        return log

    return make


def drain(gen):
    out = []
    while True:
        try:
            out.append(next(gen))
        except StopIteration as stop:
            return "".join(out), stop.value


def test_a_tool_call_is_never_shown_and_comes_back_as_a_call(fake, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    log = fake(["켜겠습니다. <tool", '_call>{"name": "open_app", "argu', 'ments": {"name": "계산기"}}</tool_call>'])
    msgs = [
        {"role": "system", "content": "SYS"},
        {"role": "user", "content": "계산기 켜 줘"},
        {"role": "tool", "content": "RESULT"},
    ]
    shown, msg = drain(claude_app.stream(msgs, TOOLS))
    assert shown == "켜겠습니다. "
    fn = msg["tool_calls"][0]["function"]
    assert fn["name"] == "open_app" and json.loads(fn["arguments"]) == {"name": "계산기"}
    sent = json.loads(log.read_text())
    assert "SYS" in sent["system"] and "open_app" in sent["system"]
    assert "계산기 켜 줘" in sent["stdin"] and "<tool_result>\nRESULT" in sent["stdin"]
    assert sent["key"] is None  # else Claude Code bills the API, not the plan
    assert sent["argv"][sent["argv"].index("--tools") + 1] == ""  # none of its own tools


def test_when_it_is_the_brain(fake, monkeypatch):
    fake([])
    for k in ("ULTRON_PROVIDER", "ULTRON_CLAUDE_APP", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ULTRON_PERSONA", "fairy")
    assert claude_app.active()  # signed in and nothing else set up: by itself
    monkeypatch.setenv("ULTRON_CLAUDE_APP", fairy.brain_choice("local")["ULTRON_CLAUDE_APP"])
    assert not claude_app.active()  # the local model was chosen
    monkeypatch.delenv("ULTRON_CLAUDE_APP")
    monkeypatch.setenv("ULTRON_PROVIDER", "gemini")
    assert not claude_app.active()
    monkeypatch.setenv("ULTRON_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert not claude_app.active()  # an API key was set up on purpose


def test_a_limit_is_said_before_the_local_model_answers(fake, monkeypatch):
    from ultron.server import ultron_brain

    fake([], error="You've hit your session limit")
    monkeypatch.setenv("ULTRON_PROVIDER", "claude-app")

    def local(messages):
        yield "로컬 답"
        return {"role": "assistant", "content": "로컬 답"}

    monkeypatch.setattr(ultron_brain, "_local_stream", local)
    shown, _ = drain(ultron_brain._chat_stream([{"role": "user", "content": "안녕"}]))
    assert "한도" in shown and shown.endswith("로컬 답")


def test_pilot_uses_it_too(fake, monkeypatch):
    from ultron.server import pilot_mode

    log = fake(['open "Calculator"\n'])
    monkeypatch.setenv("ULTRON_PROVIDER", "claude-app")
    assert "".join(pilot_mode._stream([{"role": "user", "content": "x"}])) == 'open "Calculator"\n'
    assert "<tool_call>" not in json.loads(log.read_text())["system"]


def test_use_switches_at_once_and_only_from_this_pc(fake, monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron import first_run
    from ultron.server import ultron_brain

    fake([])
    before = dict(os.environ)
    try:
        monkeypatch.setattr(first_run, "keys_file", lambda: tmp_path / "keys.env")
        first_run.write_keys({"ULTRON_VOICE": "mine"})
        app = FastAPI()
        app.include_router(ultron_brain.ultron_router)
        c = TestClient(app, base_url="http://127.0.0.1:8000")
        got = c.post("/v1/fairy/claude/use", json={"on": True}).json()
        assert got["active"] and got["model"] == "claude-opus-5-6"
        keys = first_run.read_keys()
        assert keys["ULTRON_PROVIDER"] == "claude-app" and keys["ULTRON_VOICE"] == "mine"
        assert not c.post("/v1/fairy/claude/use", json={"on": False}).json()["active"]
        far = {"Tailscale-User-Login": "x", "X-Forwarded-For": "100.1.1.1"}
        assert c.post("/v1/fairy/claude/login", headers=far).status_code == 403
    finally:
        os.environ.clear()
        os.environ.update(before)


def test_claude_does_the_whole_request_itself(monkeypatch):
    """The open-and-paste shortcut is for the small local model only."""
    from ultron.server import ultron_brain

    monkeypatch.setattr(fairy, "programs", lambda *a, **k: {"AnimBrain": {"cmd": "x"}})
    monkeypatch.setattr(ultron_brain, "_run_tool", lambda *a, **k: "Opened AnimBrain.")
    said = "animebrain 켜 줘"
    assert ultron_brain._own_app("c", said)
    monkeypatch.setenv("ULTRON_PROVIDER", "claude-app")
    assert ultron_brain._own_app("c", said) is None


def test_point_scales_back_and_refuses_guesses(monkeypatch):
    Image = pytest.importorskip("PIL.Image")
    img = Image.new("RGB", (3000, 1500))
    asked = []
    said = ['```json\n{"x": 100, "y": 50, "label": "최신화"}\n```', '{"x": null}', "", '{"x": 9999, "y": 1}']
    monkeypatch.setattr(claude_app, "see", lambda b64, q: asked.append(q) or said.pop(0))
    assert claude_app.point(img, "최신화 버튼") == (200, 100, "최신화")
    assert "1500x750" in asked[0]
    assert [claude_app.point(img, "x") for _ in range(3)] == [None] * 3
