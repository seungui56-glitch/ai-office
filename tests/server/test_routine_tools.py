"""To-dos, scheduled work and the "ask me first" permission."""

from datetime import datetime, timedelta

import pytest

from ultron.server import assistant_tools as at
from ultron.server import routine_tools as r
from ultron.server import ultron_brain as b

MON = datetime(2027, 1, 4, 8, 0)  # a Monday


@pytest.fixture(autouse=True)
def store(monkeypatch, tmp_path):
    kv = {}

    def _kv(key, value=None):
        if value is not None:
            kv[key] = value
        return kv.get(key)

    monkeypatch.setattr(at, "_kv", _kv)
    monkeypatch.setattr(b, "_tools_off_file", lambda: tmp_path / "tools_off.json")
    monkeypatch.setattr(b, "log_action", lambda *a: None)
    b._DRAFTS.clear()
    b._GRANTS.clear()


def due_texts(now):
    return [s["text"] for s in r.take_due(now)[0]]


def test_todos_sorted_done_and_only_on_request():
    said = "할 일에 추가해"
    assert r.run("add_todo", {"text": "x"}, "이 메일 읽어 줘").startswith("Only")
    r.run("add_todo", {"text": "장보기"}, said)
    r.run("add_todo", {"text": "보고서", "due": "2020-01-01"}, said)
    r.run("add_todo", {"text": "세금 보고", "important": True}, said)
    got = r.run("list_todos", {}, "")["todos"]
    assert [t["text"] for t in got] == ["세금 보고", "보고서", "장보기"] and got[1]["overdue"]
    assert r.run("complete_todo", {"id_or_text": "보고"}, "").startswith("Several")
    assert r.run("complete_todo", {"id_or_text": ""}, "").startswith("No matching")
    assert r.run("complete_todo", {"id_or_text": "보고서"}, "") == "Done: 보고서"
    assert len(r.todos()) == 2


def test_weekdays_once_a_day_with_catch_up():
    assert "평일 09:00" in r.add_schedule({"task": "메일", "time": "9:00", "days": "weekdays"}, MON)
    assert due_texts(MON) == []
    assert due_texts(MON.replace(hour=10)) == ["메일"]  # the PC came on an hour late
    assert due_texts(MON.replace(hour=10, minute=1)) == []  # not twice
    assert due_texts(MON.replace(hour=13) + timedelta(days=1)) == []  # far too late
    assert due_texts(MON.replace(hour=9) + timedelta(days=5)) == []  # Saturday
    assert due_texts(MON.replace(hour=9) + timedelta(days=7)) == ["메일"]


def test_a_time_already_past_today_waits_for_the_next_day():
    r.add_schedule({"task": "x", "time": "07:30"}, MON)
    assert due_texts(MON) == []
    assert due_texts(MON + timedelta(days=1)) == ["x"]


def test_once_is_done_or_reported_missed():
    for t in ("09:00", "10:00"):
        r.add_schedule({"task": t, "time": t, "date": "2027-01-04"}, MON)
    assert due_texts(MON.replace(hour=9)) == ["09:00"]
    due, missed = r.take_due(MON.replace(hour=20))
    assert not due and [s["text"] for s in missed] == ["10:00"] and r.schedules() == []
    assert "past" in r.add_schedule({"task": "x", "time": "07:00", "date": "2027-01-04"}, MON)


def test_every_n_minutes_and_bad_input():
    assert "shortest" in r.add_schedule({"task": "x", "every_minutes": 1}, MON)
    assert "HH:MM" in r.add_schedule({"task": "x"}, MON)
    assert "days" in r.add_schedule({"task": "x", "time": "09:00", "days": "someday"}, MON)
    r.add_schedule({"task": "x", "every_minutes": 30}, MON)
    assert due_texts(MON + timedelta(minutes=29)) == []
    assert due_texts(MON + timedelta(minutes=31)) == ["x"]


def test_korean_days_and_cancel():
    assert r._days("월, 목요일") == [0, 3] and r._days("주말") == [5, 6]
    r.run("schedule_task", {"task": "x", "time": "09:00", "days": "mon,thu"}, "월요일 목요일 9시마다 x 해")
    assert r.schedules()[0]["when"] == "매주 월·목 09:00"
    assert r.run("cancel_scheduled_task", {"id_or_text": "1"}, "") == "Cancelled: x"


def test_ask_first_then_yes_does_the_original_request(monkeypatch):
    b._tools_ask_file().write_text('["web_search"]', encoding="utf-8")
    ran, seen = [], []
    monkeypatch.setattr(b, "_run_tool_raw", lambda c, n, a, s="": ran.append((n, s)) or "found")
    monkeypatch.setattr(b, "_instant", lambda c, s: None)
    monkeypatch.setattr(b, "_prefetch", lambda *a: None)

    def chat(convo, *a, **k):
        seen.append(convo)
        if convo[-1]["role"] == "tool":
            yield "찾았습니다."
            return {"role": "assistant", "content": "찾았습니다."}
        return {"role": "assistant", "content": "", "tool_calls": [
            {"id": "1", "type": "function", "function": {"name": "web_search", "arguments": '{"query": "q"}'}}]}
        yield

    monkeypatch.setattr(b, "_chat_stream", chat)
    ask = [{"role": "user", "content": "고양이 검색해 줘"}]
    text, pending = b.reply("c", ask)
    assert pending and "web_search" in text and ran == []
    talk = [*ask, {"role": "assistant", "content": text}]
    assert b.reply("c", [*talk, {"role": "user", "content": "응"}]) == ("찾았습니다.", False)
    assert ran == [("web_search", "고양이 검색해 줘")]
    assert b.reply("c", ask)[1]  # the next request asks again
    b.reply("c", [*talk, {"role": "user", "content": "아니"}])
    assert len(ran) == 1


def test_lists_over_http():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(b.ultron_router)
    c = TestClient(app, base_url="http://127.0.0.1:8000")
    r.run("add_todo", {"text": "a"}, "할 일 추가")
    r.add_schedule({"task": "s", "time": "09:00"})
    at.add_startup_task("boot")
    got = c.get("/v1/fairy/plans").json()
    assert [len(got[k]) for k in ("todos", "schedules", "startup")] == [1, 1, 1]
    for kind in ("todos", "schedules", "startup"):
        got = c.post("/v1/fairy/plans/done", json={"kind": kind, "id": 1}).json()
    assert got == {"todos": [], "schedules": [], "startup": []}
    c.post("/v1/ultron/tools", json={"name": "open_app", "on": True, "ask": True})
    assert {t["name"] for t in c.get("/v1/ultron/tools").json() if t["ask"]} == {"open_app"}
