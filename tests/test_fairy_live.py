"""Fairy live: the sub PC and the phone watch the main PC and send it commands."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultron import fairy_live, phone_link


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(phone_link, "KEY", tmp_path / "phone.key")
    from ultron.server import ultron_brain

    fairy_live.reset()
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    return TestClient(phone_link.guard_middleware(app), base_url="http://127.0.0.1")


def test_events_and_busy_state():
    fairy_live.reset()
    fairy_live.publish("said", "animebrain 켜 줘", device="서브 PC")
    assert fairy_live.state()["busy"]["state"] == "thinking"
    fairy_live.publish("tool", '{"name": "animebrain"}', name="open_app")
    assert fairy_live.state()["busy"] == {**fairy_live.state()["busy"], "state": "working", "doing": "open_app"}
    fairy_live.publish("reply", "켰습니다, 마스터.")
    st = fairy_live.state()
    assert st["busy"]["state"] == "idle" and [e["kind"] for e in st["events"]] == ["said", "tool", "reply"]
    assert st["events"][0]["device"] == "서브 PC" and st["events"][1]["device"] == "메인 PC"
    assert [e["id"] for e in fairy_live.state(after=2)["events"]] == [3]


def test_device_names():
    assert fairy_live.device_of({}, True) == "메인 PC"
    assert fairy_live.device_of({}, False) == "휴대폰"
    assert fairy_live.device_of({"x-fairy-device": "sub"}, False) == "서브 PC"
    assert fairy_live.device_of({"x-fairy-device": "evil"}, False) == "휴대폰"


def test_remote_needs_the_key_but_the_page_does_not(client):
    remote = {"host": "main.tail1234.ts.net"}
    page = client.get("/fairy/remote", headers=remote)
    assert page.status_code == 200 and "fairy_key=" in page.text and "/ultron" in page.text
    assert client.get("/v1/fairy/live", headers=remote).status_code == 403
    key = phone_link.pair()
    ok = client.get("/v1/fairy/live", headers={**remote, "x-ultron-phone": key, "x-fairy-device": "sub"})
    assert ok.status_code == 200 and "busy" in ok.json()


def test_same_origin_post_from_the_remote_page_needs_the_key(client):
    key = phone_link.pair()
    h = {"host": "main.tail1234.ts.net", "origin": "https://main.tail1234.ts.net", "content-type": "application/json"}
    body = {"conversation_id": "subpc", "messages": [{"role": "user", "content": "hi"}]}
    from ultron.server import ultron_brain

    ultron_brain_reply = ultron_brain.reply
    try:
        ultron_brain.reply = lambda conv, msgs: ("네, 마스터.", False)
        assert client.post("/v1/ultron/reply", json=body, headers={**h, "x-ultron-phone": "wrong"}).status_code == 403
        r = client.post("/v1/ultron/reply", json=body, headers={**h, "x-ultron-phone": key, "x-fairy-device": "sub"})
    finally:
        ultron_brain.reply = ultron_brain_reply
    assert r.status_code == 200
    kinds = [(e["kind"], e["device"]) for e in fairy_live.state()["events"]]
    assert ("said", "서브 PC") in kinds and ("reply", "서브 PC") in kinds
    # a foreign site still can't, key or not
    bad = {**h, "origin": "https://evil.example", "x-ultron-phone": key}
    assert client.post("/v1/ultron/reply", json=body, headers=bad).status_code == 403


def test_remote_link_only_from_this_pc(client, monkeypatch):
    from ultron.server import ultron_brain

    monkeypatch.setattr(ultron_brain, "_tailnet_address", lambda: "https://main.tail1234.ts.net")
    monkeypatch.setattr(phone_link, "serve", lambda port: {"state": "ready"})
    d = client.get("/v1/fairy/remote-link").json()
    assert d["url"].startswith("https://main.tail1234.ts.net/fairy/remote#key=")
    key = phone_link.pair()
    far = client.get("/v1/fairy/remote-link", headers={"host": "main.tail1234.ts.net", "x-ultron-phone": key})
    assert far.status_code == 403


def test_screen_can_be_switched_off(client, monkeypatch):
    monkeypatch.setenv("FAIRY_SHARE_SCREEN", "0")
    assert client.get("/v1/fairy/live/screen.jpg").status_code == 403
    assert client.get("/v1/fairy/live").json()["screen"] is False


def test_sub_pc_cookie_is_the_key_and_names_the_device(client):
    key = phone_link.pair()
    remote = {"host": "main.tail1234.ts.net"}
    assert client.get("/v1/fairy/live", headers={**remote, "cookie": "fairy_key=wrong"}).status_code == 403
    ok = client.get("/v1/fairy/live", headers={**remote, "cookie": f"theme=x; fairy_key={key}"})
    assert ok.status_code == 200
    assert fairy_live.device_of({"cookie": f"fairy_key={key}"}, False) == "서브 PC"
