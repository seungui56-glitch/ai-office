import os, sys, tempfile
os.environ["FAIRY_VAULT"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from datetime import datetime
from fairy import timeparse, router, store, vault, actions, server, nudge, config, brain
config.update_settings({"backend": "api"})  # 테스트 중에는 실제 Claude를 부르지 않는다

NOW = datetime(2026, 12, 7, 10, 0)  # 월요일


def p(s):
    return timeparse.parse(s, NOW)


def test_time():
    assert p("내일 오후 3시 치과")[0] == datetime(2026, 12, 8, 15, 0)
    assert p("내일 오후 3시 치과")[2] == "치과"
    assert p("30분 뒤에 알려줘")[0] == datetime(2026, 12, 7, 10, 30)
    assert p("금요일 2시 반 회의")[0] == datetime(2026, 12, 11, 14, 30)
    assert p("다음주 월요일 오전 9시")[0] == datetime(2026, 12, 14, 9, 0)
    assert p("12월 25일 저녁 7시 파티")[0] == datetime(2026, 12, 25, 19, 0)
    assert p("9시 운동")[0] == datetime(2026, 12, 8, 9, 0)  # 이미 지난 시각 → 내일
    assert p("14:30 미팅")[0] == datetime(2026, 12, 7, 14, 30)
    assert p("그냥 문장")[0] is None


def act(s):
    r = router.route(s)
    return None if r is None else r[0]["action"]


def test_router():
    assert act("페어리, 일 시작") == "work_start"
    assert act("퇴근") == "work_stop"
    assert act("오늘 얼마나 일했어?") == "work_report"
    assert act("내일 오후 3시 치과 일정 추가해줘") == "add_event"
    assert router.route("내일 오후 3시 치과 일정 추가해줘")[0]["args"]["title"] == "치과"
    assert act("오늘 일정 뭐야") == "list_events"
    assert act("할 일 추가 보고서 쓰기") == "add_task"
    assert act("할 일 뭐 있어?") == "list_tasks"
    assert act("메모: 우유 사기") == "memo"
    assert act("30분 뒤에 빨래 알려줘") == "add_event"
    assert act("유튜브 켜줘") == "launch_app"
    assert act("뭐 해야 하지") == "next_action"
    assert act("지금 몇 시야") == "_say"
    assert act("양자컴퓨터 최신 동향 조사해줘") is None
    assert act("이 프로젝트 방향 어떻게 생각해?") is None


def test_flow():
    out = server.handle("할 일 추가 보고서 쓰기")
    assert out["source"] == "local" and "보고서 쓰기" in out["say"]
    assert server.handle("보고서 쓰기 끝냈어")["executed"][0]["action"] == "complete_task"
    assert not store.tasks()
    server.handle("일 시작"); assert store.work_state()["working"]
    server.handle("일 끝"); assert not store.work_state()["working"]
    vault.save_note("라벨 스캐너", "OCR 프로젝트")
    r = vault.save_note("아이디어", "라벨 스캐너 에 바코드 추가")
    n = vault.read_note("라벨 스캐너")
    assert "아이디어" in n["backlinks"]
    assert vault.search("바코드")[0]["title"] == "아이디어"
    store.learn_shortcut("출근 루틴", [{"action": "work_start", "args": {}}, {"action": "list_events", "args": {}}])
    out = server.handle("출근 루틴")
    assert out["source"] == "learned" and store.work_state()["working"]
    assert actions.execute("register_app", {"name": "x", "cmd": "y"}, from_ai=True)["ok"] is False
    assert "Claude" in server.handle("양자컴퓨터 조사해줘")["say"]  # 키 없음 → 안내
    assert isinstance(nudge.tick(), list) and nudge.greeting()


def test_app_protocol():
    d = brain._parse_app('설명 {"say": "네", "commands": [{"action": "list_tasks", "args": {}}], "need_results": false} 끝')
    assert d["say"] == "네" and d["commands"][0]["action"] == "list_tasks"
    assert brain._parse_app("그냥 문장")["say"] == "그냥 문장"
    assert "add_event(title, when, remind_min?)" in brain._action_spec()
    assert config.update_settings({"backend": "이상한값"})["backend"] == "api"


def test_listener_segments_speech():
    """마이크 블록 흐름에서 '말 한 덩어리'를 잘라 인식기로 넘기는지 (모델은 가짜로 대체)."""
    import time, types
    import numpy as np
    from fairy import voice
    got = []
    L = voice.Listener(on_text=lambda t, one: got.append((t, one)))
    seg = types.SimpleNamespace(text="내일 일정 알려줘", no_speech_prob=0.1)
    L.load = lambda: types.SimpleNamespace(transcribe=lambda audio, **k: ([seg], None))
    L.running = L.oneshot = True
    th = __import__("threading").Thread(target=L._loop, daemon=True); th.start()
    quiet = (np.random.randn(voice.BLOCK) * 0.002).astype("float32")
    loud = (np.sin(np.arange(voice.BLOCK) / 6) * 0.3).astype("float32")
    for b in [quiet] * 15 + [loud] * 40 + [quiet] * 40:
        L.q.put(b)
    for _ in range(50):
        if got: break
        time.sleep(0.05)
    L.running = False
    assert got == [("내일 일정 알려줘", True)]
    assert voice.WAKE.split("페어리, 일 시작", 1)[-1].strip(" ,") == "일 시작"
    assert voice.clean_for_speech("**결과** https://a.b/c") == "결과 링크"
