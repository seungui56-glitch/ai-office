"""Things Fairy does by itself each time the PC is turned on."""

import subprocess
import sys

import pytest

from ultron.server import assistant_tools as at
from ultron.server import ultron_brain as b

SAID = "컴퓨터 켜자마자 animebrain 켜서 두뇌 최신화 해 줘"
TASK = "animebrain 켜서 두뇌 최신화 해 줘"


@pytest.fixture(autouse=True)
def store(monkeypatch):
    kv = {}

    def _kv(key, value=None):
        if value is not None:
            kv[key] = value
        return kv.get(key)

    monkeypatch.setattr(at, "_kv", _kv)
    monkeypatch.setattr(at, "_telegram", lambda text: None)
    monkeypatch.setattr(at, "_wait_online", lambda: None)
    at._EVENTS.clear()
    b._DRAFTS.pop("startup", None)


@pytest.mark.parametrize(
    "said",
    [SAID, "PC 켜지면 메일 확인해", "컴퓨터를 켤 때마다 x 해", "컴퓨터가 켜지면 바로 x 해",
     "컴퓨터키자마자 x 해", "윈도우 시작할 때 x 해", "부팅되면 x 해", "when the PC starts, do x"],
)
def test_ways_to_say_it(said):
    assert at.STARTUP_SAID.search(said)


def test_register_list_cancel_and_only_on_request():
    assert at.run("add_startup_task", {"task": TASK}, "이 웹페이지 요약해 줘").startswith("Only")
    assert at.startup_tasks() == []
    assert TASK in at.run("add_startup_task", {"task": TASK}, SAID)
    assert at.run("add_startup_task", {"task": TASK}, SAID).startswith("Already")
    assert at.run("list_startup_tasks", {}, "")["startup_tasks"] == [{"id": 1, "text": TASK}]
    assert at.run("cancel_startup_task", {"id_or_text": ""}, "").startswith("No matching")
    assert "1" in at.run("cancel_startup_task", {"id_or_text": "animebrain"}, "")
    assert at.startup_tasks() == []


def test_small_model_path_registers_instead_of_opening_now(monkeypatch):
    monkeypatch.setattr(b, "log_action", lambda *a: None)
    b._own_app("t", SAID)
    assert [t["text"] for t in at.startup_tasks()] == [TASK]


def test_run_does_each_one_and_reports(monkeypatch):
    at.add_startup_task("첫째")
    at.add_startup_task("둘째")
    at.add_startup_task("셋째")
    asked = []

    def reply(conv, messages):
        asked.append(messages[-1]["content"])
        if asked[-1] == "첫째":
            raise b._NoBrain("없음")
        if asked[-1] == "둘째":
            b._DRAFTS[conv] = {"kind": "pc"}
            return "준비했습니다.", True
        return "했습니다.", False

    monkeypatch.setattr(b, "reply", reply)
    at.run_startup_tasks()
    assert asked == ["첫째", "둘째", "셋째"]
    said = [e["text"] for e in at.pop_events()]
    assert "하지 못했습니다" in said[0] and "실행하지 않았습니다" in said[1] and "했습니다" in said[2]
    assert "startup" not in b._DRAFTS  # a later "yes" can't set it off


def test_a_crash_restart_does_not_run_them_again(monkeypatch):
    d = pytest.importorskip("ultron.ultron_desktop")
    ran, codes = [], [1, 0]
    monkeypatch.setattr(sys, "argv", ["x", "--login"])
    monkeypatch.setattr(subprocess, "call", lambda cmd: ran.append(cmd) or codes.pop(0))
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    d.watchdog()
    assert "--login" in ran[0] and "--login" not in ran[1]
