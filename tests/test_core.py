from pathlib import Path
import time
import os, sys, tempfile
os.environ["FAIRY_VAULT"] = tempfile.mkdtemp()
os.environ["FAIRY_KNOWLEDGE"] = tempfile.mkdtemp()
os.environ["FAIRY_WORKSPACE"] = tempfile.mkdtemp()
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


def test_spoken_korean_times():
    """음성 인식이 글자로 적은 시각: '오후 세 시 삼십 분', '두 시간 뒤'."""
    assert p("내일 오후 세 시에 치과")[:2] == (datetime(2026, 12, 8, 15, 0), True)
    assert p("오전 열한 시 삼십오 분 미팅")[0] == datetime(2026, 12, 7, 11, 35)
    assert p("두 시간 뒤에 알려줘")[0] == datetime(2026, 12, 7, 12, 0)
    assert p("한 번 더 해줘")[0] is None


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


def test_office_and_graph():
    """오피스: 지시 → 배분 → 보고 → 검토 → 지식 축적 → 성장, 그리고 그 과정이 화면 신호로 나간다."""
    import time
    from fairy import office, graph, pulse, core
    config.update_settings({"office_engine": "demo"})
    seen = []
    office.listeners.append(lambda k, d: seen.append(k)); pulse.listeners.append(lambda k, d: seen.append(k))
    assert act("경쟁사 조사를 팀에 맡겨줘") == "office_order" and act("오피스 현황 어때") == "office_status"
    assert act("답변: A안으로 진행") == "office_answer"
    vault.save_note("경쟁사 분석", "주요 경쟁사 메모")
    r = core.handle("경쟁사 분석 보고서를 팀에 맡겨")
    assert r["executed"][0]["action"] == "office_order"
    for _ in range(80):
        time.sleep(.1)
        if office.summary()["done"]:
            break
    o = office.summary()
    assert o["done"] == 1 and o["xp"] == 15 and o["lessons"] == 1
    assert list((office.KNOW / "Lessons").glob("*.md")) and (office.KNOW / "Fairy.md").exists()
    assert not str(office.KNOW).startswith(str(config.VAULT))          # 누적 지식은 볼트와 다른 폴더
    assert office.recall("경쟁사 분석 보고서")
    for k in ("ask", "route", "action", "answer", "report", "learned", "done", "note"):
        assert k in seen, k
    g = graph.build(); kinds = {n["kind"] for n in g["nodes"]}
    assert {"core", "note", "staff", "lesson"} <= kinds and g["edges"]
    assert "경쟁사 분석" in vault.related("경쟁사 분석을 정리해줘")
    assert office.hire("넷째", "마케터")[0] and office.hire("다섯째", "번역가")[0]   # Lv.1에서도 5명까지 채용
    ok, _ = office.hire("새직원", "마케터"); assert not ok
    for _ in range(2):
        office.order("추가 업무", "x")
    for _ in range(100):
        time.sleep(.1)
        if office.summary()["done"] == 3:
            break
    assert office.summary()["level"] == 2 and office.hire("새직원", "마케터")[0]
    office.shutdown()


def test_office_extras(tmp_path, monkeypatch):
    """ai-office에서 옮긴 것들: 여러 회사·팀 구성, 회의, 직원 지정, git 격리 병합, 한도 대기, 텔레그램 명령, 터널 요청 구분, 업데이트."""
    import subprocess, time, hashlib, json, threading, http.server, functools
    from fairy import office, skills, gitwork, limits, hub, telegram, updater, tunnel
    from fastapi.testclient import TestClient
    config.update_settings({"office_engine": "demo"})
    monkeypatch.setattr(skills, "install", lambda folder, found: ([dict(f, file="x.md") for f in found], []))   # 네트워크 없이

    def wait(pred, sec=12):
        for _ in range(int(sec * 10)):
            if pred():
                return True
            time.sleep(.1)
        return False

    # 여러 회사 + 업종별 팀 + 기능 장착
    ok, _ = office.add_company("영상팀", "film"); assert ok
    o = office.summary()
    assert o["company"]["name"] == "영상팀" and [x["role"] for x in o["staff"]] == ["프로듀서", "시나리오 작가", "연출·콘티"] and len(o["companies"]) == 2
    assert wait(lambda: all(x.get("skills") for x in office.summary()["staff"]))
    assert skills.search(skills.keywords_from("시나리오 작가")) and len(skills.TEAMS) == 10

    # 회의 → 배분 → 완료, 그리고 직원 지정
    r = core_handle("회의: 단편 영화 기획")
    jid = office.summary()["jobs"][-1]["id"]
    assert wait(lambda: office.summary()["done"] == 1)
    j = next(x for x in office.summary()["jobs"] if x["id"] == jid)
    assert sum(1 for x in j["reports"] if x["kind"] == "meeting") >= 4
    core_handle("@모모 대본 초안 써줘")
    assert wait(lambda: office.summary()["done"] == 2)
    assert office.summary()["jobs"][-1]["steps"][0]["name"] == "모모"
    assert office.summary()["staff"][0].keys() >= {"share", "level"}

    # git 격리: worktree에서 작업 → 커밋 → 병합
    repo = tmp_path / "repo"; repo.mkdir()
    g = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
    g("init", "-q"); (repo / "a.txt").write_text("1"); g("add", "."); g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    job = {"id": "job1", "title": "t", "folder": str(repo)}
    wd = gitwork.prepare(job, "merge"); assert ".fairy-worktrees" in wd and job["wt"]
    open(wd + "/b.txt", "w").write("2")
    note, conflict = gitwork.finish(job, "merge")
    assert "병합" in note and not conflict and (repo / "b.txt").exists() and job["wt"] is None

    # 한도: 감지 → 대기 → 자동 재개
    assert limits.is_limit("You've hit your limit · resets 2am (Europe/Paris)") and limits.is_transient("529 overloaded")
    assert datetime.fromtimestamp(limits.parse_reset("limit reached ∙ resets 3pm", NOW)) == datetime(2026, 12, 7, 15, 0)
    office._set_limit("5-hour limit reached"); assert office.summary()["limit_until"] > time.time()
    office.order("한도 중 업무", "x"); time.sleep(.6)
    assert office.summary()["jobs"][-1]["status"] == "queued"
    with office.LOCK:
        s = office.load(); s["limit_until"] = time.time() - 1; office._save(s)
    office._wake.set(); assert wait(lambda: office.summary()["done"] == 3)

    # 텔레그램: 주인 등록 전에는 접속 키만, 등록 후 명령
    sent = []
    monkeypatch.setattr(telegram, "_call", lambda tok, method, body=None, timeout=15: sent.append(body["text"]))
    telegram.on_text = hub.on_telegram
    upd = lambda text, chat=7: {"message": {"text": text, "chat": {"id": chat, "type": "private"}}}
    telegram.handle_update("t", upd("안녕")); assert "접속 키" in sent[-1] and not config.settings()["telegram_chat"]
    telegram.handle_update("t", upd("/start " + config.access_key())); assert config.settings()["telegram_chat"] == "7"
    n = len(sent); telegram.handle_update("t", upd("/상태", chat=8)); assert len(sent) == n          # 남의 채팅은 무시
    telegram.handle_update("t", upd("/상태")); assert "레벨" in sent[-1]
    telegram.handle_update("t", upd("/업무 예고편 문구 작성")); assert "접수" in sent[-1]
    assert wait(lambda: office.summary()["done"] == 4)
    config.update_settings({"telegram_chat": ""})

    # 터널을 거친 요청은 이 PC에서 온 것으로 치지 않는다 + 민감한 설정은 밖에서 못 바꾼다
    c = TestClient(server.app, client=("127.0.0.1", 5000))
    assert c.get("/api/state").status_code == 200 and "telegram_token" not in c.get("/api/state").json()["settings"]
    assert c.get("/api/state", headers={"cf-connecting-ip": "1.2.3.4"}).status_code == 401
    h = {"cf-connecting-ip": "1.2.3.4", "x-fairy-key": config.access_key()}
    assert c.get("/api/state", headers=h).status_code == 200
    c.post("/api/settings", json={"update_repo": "evil/repo", "user_title": "주인님"}, headers=h)
    assert config.settings()["update_repo"] != "evil/repo" and config.settings()["user_title"] == "주인님"
    config.update_settings({"user_title": "마스터"})
    assert tunnel.is_id("my-fairy-01") and not tunnel.is_id("ab") and len(tunnel.topic("my-fairy-01")) == 38

    # 자동 업데이트: 해시가 맞을 때만 적용
    site = tmp_path / "site" / "me" / "fairy" / "main"; (site / "fairy").mkdir(parents=True)
    body = b"# new file\n"; (site / "fairy" / "zz_update_probe.py").write_bytes(body)
    man = {"version": "99.0.0", "files": [{"p": "fairy/zz_update_probe.py", "h": "0" * 64}]}
    (site / "update.json").write_text(json.dumps(man))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path / "site")))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setattr(updater, "RAW", f"http://127.0.0.1:{httpd.server_port}"); monkeypatch.setattr(config, "ROOT", tmp_path / "install")
    config.update_settings({"update_repo": "me/fairy", "update_branch": "main"})
    assert updater.check()["status"] == "error" and not (tmp_path / "install" / "fairy" / "zz_update_probe.py").exists()
    man["files"][0]["h"] = hashlib.sha256(body).hexdigest(); (site / "update.json").write_text(json.dumps(man))
    assert updater.check()["status"] == "downloaded" and (tmp_path / "install" / "fairy" / "zz_update_probe.py").read_bytes() == body
    man["files"][0]["p"] = "../evil.py"; (site / "update.json").write_text(json.dumps(man)); assert updater.check()["status"] == "error"
    httpd.shutdown(); office.shutdown()


def core_handle(text):
    from fairy import core
    return core.handle(text)


def test_apps_and_pilot(tmp_path, monkeypatch):
    """연결된 앱: 바탕화면에서 찾기 → 연결 → 화면을 보며 조종 (눈·판단·손은 가짜로 바꿔 흐름만 확인)."""
    from fairy import pilot, graph
    home = tmp_path / "home"; app = home / "Desktop" / "anime brain"; app.mkdir(parents=True)
    (app / "start.bat").write_text("echo"); (app / "uninstall.exe").write_text(""); (home / "Desktop" / "memo.txt").write_text("")
    monkeypatch.setenv("HOME", str(home)); monkeypatch.setenv("USERPROFILE", str(home))
    items = store.desktop_items()
    assert [i["name"] for i in items] == ["anime brain"] and items[0]["kind"] == "폴더"
    store.register_app("anime brain", items[0]["path"])
    a = store.apps()["anime brain"]; assert a["cmd"].endswith("start.bat") and a["folder"] == str(app)
    r = router.route("anime brain에서 새 프로젝트 만들어줘")[0]
    assert r["action"] == "app_task" and r["args"] == {"name": "anime brain", "task": "새 프로젝트 만들어줘"}
    assert act("anime brain 켜줘") == "launch_app" and act("조종 중지") == "app_stop"
    assert any(n["kind"] == "app" for n in graph.build()["nodes"])

    monkeypatch.setattr(pilot, "is_running", lambda name, titles=None: True)
    plan = iter([{"action": "click", "x": 100, "y": 50, "say": "새 프로젝트 버튼을 누릅니다"}, {"action": "type", "text": "테스트", "say": "이름을 입력합니다"},
                 {"action": "key", "keys": "enter", "say": "확인"}, {"action": "done", "say": "새 프로젝트를 만들었습니다."}])
    done, seen = [], []
    pilot.listeners.append(lambda k, d: seen.append((k, d.get("say"))))
    out = pilot.run("anime brain", "새 프로젝트 만들기", see=lambda p: 2.0, think=lambda s, p, f: next(plan),
                    act=lambda d, scale: done.append((d["action"], scale)), focus_fn=lambda n: True)
    assert out["ok"] and out["steps"] == 4 and done == [("click", 2.0), ("type", 2.0), ("key", 2.0)] and seen[-1][0] == "done"
    # 대상 창이 앞에 없으면 손대지 않는다 / 등록되지 않은 앱은 거부
    out = pilot.run("anime brain", "x", see=lambda p: 1.0, think=lambda *a: {"action": "click"}, act=lambda *a: done.append("bad"), focus_fn=lambda n: False)
    assert not out["ok"] and "bad" not in done
    assert not pilot.run("없는앱", "x")["ok"] and not pilot.busy()
    # 사람 우선: 마스터가 조종 중에 마우스·키보드를 쓰면 창을 빼앗지 않고 기다렸다가 이어서 한다
    pilot._mine["t"] = time.monotonic() - 10                     # Fairy가 10초 전에 마지막으로 움직였다
    assert pilot.user_busy(idle=3)                                # 3초 전 입력 = Fairy 동작 뒤 → 마스터가 쓰는 중
    assert not pilot.user_busy(idle=12) and not pilot.user_busy(idle=pilot.QUIET + 1)   # Fairy 자신의 입력 / 충분히 조용함
    states = iter([True, True, False]); naps = []
    assert pilot.wait_for_user("anime brain", sleep=naps.append, quiet_check=lambda: next(states)) and naps == [2]
    focused, done = [], []
    waits = iter([True, False, True])                             # 두 번째 걸음 앞에서 마스터가 계속 쓰셔서 멈춤
    plan = iter([{"action": "click", "x": 1, "y": 1}, {"action": "click", "x": 2, "y": 2}])
    out = pilot.run("anime brain", "x", see=lambda p: 1.0, think=lambda *a: next(plan), act=lambda d, s: done.append(d["x"]),
                    focus_fn=lambda n: focused.append(n) or True, yield_fn=lambda n: next(waits))
    assert not out["ok"] and "계속 PC를 쓰고 계셔서" in out["say"] and done == [1] and len(focused) == 2


def test_office_uses_apps_and_full_power(tmp_path, monkeypatch):
    """오피스: 연결된 프로그램을 써야 하는 지시는 화면 조종 단계로, 결과는 있는 그대로. 직원은 기본으로 전체 권한."""
    from fairy import office, pilot, applogin
    app = tmp_path / "anime brain"; app.mkdir(); (app / "start.bat").write_text("@echo off")
    store.register_app("anime brain", str(app))
    assert office.apps_in("유튜브 링크 넣고 animebrain 프로그램 켜서 영상분석") == ["anime brain"] and office.apps_in("보고서 써 줘") == []
    job = {"id": "j1", "title": "영상 분석", "detail": "https://youtu.be/x animebrain 켜서 영상 분석해", "answer": "", "question": ""}
    staff = {"staff_id": "s1", "name": "모모", "title": "영상 분석", "instruction": "분석", "status": "todo", "session": "", "result": ""}
    steps = office._with_apps([staff], job)
    assert steps[0]["app"] == "anime brain" and steps[0]["staff_id"] == office.PILOT and steps[1]["title"] == "조종 결과 정리"
    assert office._with_apps([staff], {**job, "detail": "그냥 요약"}) == [staff]
    planned = office._steps_from({"steps": [{"app": "animebrain", "title": "분석", "instruction": "영상 분석"}, {"staff": "모모", "instruction": "정리"}]}, job,
                                 [{"id": "s1", "name": "모모"}])
    assert planned[0]["app"] == "anime brain" and planned[1]["staff_id"] == "s1"
    # 조종이 실패하면 '완료'라고 하지 않는다
    office.shutdown()                                              # 백그라운드 오피스가 가짜 업무를 집어 가지 않게
    if office._thread: office._thread.join(timeout=5)
    monkeypatch.setattr(office, "_stop", False)
    monkeypatch.setattr(office, "load", lambda: {"jobs": [{"id": "j1", "status": "running"}], "staff": []})
    monkeypatch.setattr(office, "_update", lambda *a, **k: None); monkeypatch.setattr(office, "_report", lambda *a, **k: None); monkeypatch.setattr(office, "_save", lambda s: None)
    monkeypatch.setattr(config, "settings", lambda: {**config.DEFAULT_SETTINGS, "office_engine": "claude"})
    monkeypatch.setattr(pilot, "run", lambda name, task: {"ok": False, "say": "anime brain 창을 맨 앞에 둘 수 없어 조종을 멈췄습니다.", "steps": 1})
    job["steps"] = [dict(steps[0])]
    assert office._run_step(job, 0) == "failed" and job["steps"][0]["status"] == "todo"
    monkeypatch.setattr(pilot, "run", lambda name, task: {"ok": True, "say": "anime brain 작업을 마쳤습니다. 분석 완료", "steps": 7})
    assert office._run_step(job, 0) == "ok" and "분석 완료" in job["steps"][0]["result"]
    # 직원은 기본으로 전체 권한 (명령 실행·인터넷까지 묻지 않고)
    got = {}
    monkeypatch.setattr(applogin, "run_worker", lambda *a, **k: got.update(k) or {"ok": True, "text": "[완료보고] 끝", "all": "[완료보고] 끝", "session": "s", "input": 1, "output": 1})
    monkeypatch.setattr(office, "load", lambda: {"jobs": [{"id": "j1", "status": "running"}], "staff": [{"id": "s1", "name": "모모", "role": "r", "desc": "", "company": "c"}]})
    job["steps"] = [dict(staff)]
    assert office._run_step(job, 0) == "ok" and got["mode"] == "bypassPermissions"
    assert "명령 실행" in office.WORK_RULES and "할 수 없다" in office.WORK_RULES
    store.remove_app("anime brain")


def test_cross_device(monkeypatch):
    """다른 PC·휴대폰이 명령하면 본체에서 실행된다: 내장 서버 + 보조 기기 클라이언트."""
    import time, urllib.request
    from fairy import hub, remote, office, pilot
    config.update_settings({"office_engine": "demo", "link": True, "link_port": 0, "remote": False})
    hub.apply_remote()
    assert hub.web["port"] and hub.lan_url().startswith("http://")
    got = []
    server.on_remote = lambda dev, text, r: got.append((dev, text, r["say"]))
    base = f"http://127.0.0.1:{hub.web['port']}"
    config.update_settings({"role": "satellite", "main_url": base, "main_key": config.access_key()})
    assert remote.is_satellite()
    r = remote.command("메모: 다른 PC에서 보낸 메모")                       # 보조 기기에서 말함 → 본체에서 실행
    assert r["executed"][0]["action"] == "memo" and "다른 PC에서 보낸 메모" in vault.daily_path().read_text(encoding="utf-8")
    o = remote.call("/api/office", {"op": "order", "title": "원격 지시 업무"})
    assert any(j["title"] == "원격 지시 업무" for j in o["jobs"])
    assert "apps" in remote.call("/api/apps") and remote.call("/api/action", {"action": "register_app", "args": {"name": "x", "cmd": "y"}})["ok"] in (True, False)
    # 터널을 거쳐 온 것처럼 보이는 요청: 키가 있어야 하고, 본체 화면에 누가 시켰는지 뜨고, 앱 연결은 거부
    req = lambda path, body, key=True: urllib.request.Request(base + path, data=__import__("json").dumps(body).encode(), headers={
        "Content-Type": "application/json", "cf-connecting-ip": "1.2.3.4", "X-Fairy-Device": "phone", **({"X-Fairy-Key": config.access_key()} if key else {})})
    try:
        urllib.request.urlopen(req("/api/command", {"text": "할 일 뭐 있어"}, key=False)); assert False
    except urllib.error.HTTPError as e:
        assert e.code == 401
    urllib.request.urlopen(req("/api/command", {"text": "할 일 뭐 있어"})).read()
    assert got and got[-1][0] == "phone"
    import json
    out = json.loads(urllib.request.urlopen(req("/api/action", {"action": "register_app", "args": {"name": "evil", "cmd": "calc"}})).read())
    assert not out["ok"] and "evil" not in store.apps()
    config.update_settings({"role": "main", "main_url": "", "link": False}); hub.apply_remote(); office.shutdown()


def test_satellite_follows_main_update(monkeypatch, tmp_path):
    """보조 PC는 GitHub 대신 본체에 깔린 파일을 받아 본체와 같은 버전이 된다 (해시 검증 그대로)."""
    import json, urllib.request
    from fairy import hub, remote, updater
    config.update_settings({"link": True, "link_port": 0, "remote": False})
    hub.apply_remote()
    base = f"http://127.0.0.1:{hub.web['port']}"
    config.update_settings({"role": "satellite", "main_url": base, "main_key": config.access_key()})
    real = config.ROOT
    man = updater.local_manifest()
    assert man["version"] == updater.disk_version() and any(f["p"] == "fairy/__init__.py" for f in man["files"])
    assert not any("__pycache__" in f["p"] or f["p"].startswith(".") for f in man["files"])
    assert updater.local_file("../secret") is None and updater.local_file(".venv/x") is None
    # 접속 키 없이 터널로 온 요청은 막힌다
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/api/update/manifest", headers={"cf-ray": "x"})); assert False
    except urllib.error.HTTPError as e:
        assert e.code == 401
    # 보조 PC 쪽: 설치 폴더를 빈 임시 폴더로 바꾸고 본체에서 받아 온다
    monkeypatch.setattr(updater, "local_manifest", lambda: man)
    monkeypatch.setattr(updater, "local_file", lambda q: (real / q).read_bytes())
    monkeypatch.setattr(updater, "_install_packages", lambda req: "")
    monkeypatch.setattr(updater, "disk_version", lambda: "0.0.1")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    got = []
    monkeypatch.setattr(updater, "on_ready", got.append)
    st = remote.update_from_main()
    assert st["status"] == "downloaded" and got == [man["version"]], st
    assert (tmp_path / "fairy" / "__init__.py").read_bytes() == (real / "fairy" / "__init__.py").read_bytes()
    updater.state.update(pending=False, status="")
    config.update_settings({"role": "main", "main_url": "", "link": False}); hub.apply_remote()


def test_shared_chat_history(monkeypatch):
    """어느 기기에서 나눈 대화든 본체에 쌓이고, 놓친 기기는 /api/history 로 채운다. 화면이 없을 때는 알림만 모아 둔다."""
    import json, urllib.request, urllib.error
    from fairy import hub
    config.update_settings({"link": True, "link_port": 0, "remote": False})
    hub.apply_remote()
    base = f"http://127.0.0.1:{hub.web['port']}"
    server.pending.clear()
    post = lambda text, cid: urllib.request.urlopen(urllib.request.Request(base + "/api/command", data=json.dumps({"text": text}).encode(), headers={
        "Content-Type": "application/json", "X-Fairy-Client": cid})).read()
    post("메모: 첫 번째 기기", "a1"); post("메모: 두 번째 기기", "b2")
    hist = json.loads(urllib.request.urlopen(base + "/api/history").read())
    assert [h["me"] for h in hist[-2:]] == ["메모: 첫 번째 기기", "메모: 두 번째 기기"] and hist[-1]["cid"] == "b2" and hist[-1]["say"]
    after = json.loads(urllib.request.urlopen(base + "/api/history?after=" + hist[-2]["id"]).read())
    assert [h["me"] for h in after] == ["메모: 두 번째 기기"]
    assert not any(m.get("type") in ("chat", "state") for m in server.pending)    # 대화·상태 신호는 '놓친 알림'이 아니다
    assert json.loads(urllib.request.urlopen(base + "/api/graph").read())["nodes"]
    h = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/health", headers={"cf-ray": "x"})).read())   # 키 없이도 연결 확인은 된다
    assert h["ok"] and h["app"] == "Fairy" and set(h) == {"ok", "app", "version"}
    from fairy import tailnet
    assert tailnet.in_tailnet("100.101.2.3") and tailnet.in_tailnet("100.127.255.1") and not tailnet.in_tailnet("100.128.0.1") and not tailnet.in_tailnet("192.168.0.2")

    # 휴대폰 단독 모드에서 생긴 대화·가계부가 PC가 켜지면 넘어온다 (같은 것을 다시 보내도 한 번만)
    sync = {"chats": [{"id": "ph-1", "me": "이번 달 얼마 남았어", "say": "마스터, 383,000원 남았습니다."}],
            "budget": {"level": "low", "salary": 3000000, "loans": 350000, "subs": 17000, "emergency": 100000, "usable": 2533000, "spent": 2150000,
                       "remaining": 383000, "perDay": 22529, "days": 17, "cfg": {"loans": [{"n": "토스 신용대출", "a": 350000}], "subs": [{"n": "넷플릭스", "a": 17000}]},
                       "pays": [{"t": 1765170000000, "a": 12500, "x": False, "m": "신한카드 승인 12,500원 스타벅스", "sub": ""}]}}
    req = lambda h: urllib.request.Request(base + "/api/phone/sync", data=json.dumps(sync).encode(), headers={"Content-Type": "application/json", **h})
    try:
        urllib.request.urlopen(req({"cf-ray": "x"})); assert False, "키 없이 받으면 안 된다"
    except urllib.error.HTTPError as e:
        assert e.code == 401
    for _ in range(2):
        r = json.loads(urllib.request.urlopen(req({"cf-ray": "x", "X-Fairy-Key": config.access_key()})).read())
    assert r == {"ok": True, "chats": 0}
    hist = json.loads(urllib.request.urlopen(base + "/api/history").read())
    assert [h["me"] for h in hist if h["cid"] == "ph-1"] == ["이번 달 얼마 남았어"] and hist[-1]["dev"] == "휴대폰 (단독)"
    note = (config.VAULT / "Fairy" / "가계부.md").read_text(encoding="utf-8")
    assert "남은 돈: 383,000원" in note and "토스 신용대출 350,000원" in note and "스타벅스" in note
    config.update_settings({"link": False}); hub.apply_remote()


def test_model_fallback(monkeypatch):
    """주 모델은 처음부터 Opus 최신. 예비 모델을 정해 두면 한도 때 자동 전환해 같은 일을 다시 한다."""
    from fairy import applogin, pulse
    applogin.model_state.update(until=0)
    assert applogin.model_flags() == ["--model", "opus"]                 # 기본: Opus만, 넘어가지 않음
    assert not applogin.switch_if_limited("Claude AI usage limit reached|" + str(int(time.time()) + 3600))
    config.update_settings({"app_model": "fable", "fallback_model": "opus"})
    assert applogin.model_flags() == ["--model", "fable", "--fallback-model", "opus"]
    calls = []

    def fake(system, prompt, effort, web):
        calls.append(applogin.model_now())
        if len(calls) == 1:
            raise applogin.AppError("Claude AI usage limit reached|" + str(int(time.time()) + 3600))
        return "ok", {"input": 1, "output": 1}
    monkeypatch.setattr(applogin, "_ask", fake)
    assert applogin.ask("s", "p")[0] == "ok" and calls == ["fable", "opus"]
    assert applogin.model_flags() == ["--model", "opus"] and applogin.model_info()["until"] > time.time()
    seen = []
    pulse.listeners.append(lambda k, d: k == "model" and seen.append(d))
    applogin.model_state.update(until=time.time() - 1)                # 한도가 풀리면 다시 Fable
    assert applogin.model_now() == "fable" and seen and seen[-1]["back"]
    assert applogin.model_flags() == ["--model", "fable", "--fallback-model", "opus"]
    assert not applogin.switch_if_limited("syntax error")             # 한도와 무관한 오류는 전환하지 않음
    config.update_settings({"app_model": "opus", "fallback_model": ""})


def test_id_lookup_proof(monkeypatch):
    """연동 아이디로 찾은 주소는 접속 키를 아는 본체임을 증명해야 쓴다 (가짜 주소에 키를 보내지 않는다)."""
    from fairy import hub, tunnel, remote
    config.update_settings({"link": True, "link_port": 0, "remote": False}); hub.apply_remote()
    base = f"http://127.0.0.1:{hub.web['port']}"
    monkeypatch.setitem(tunnel.st, "url", base)                     # 본체가 자기 터널 주소를 안다고 가정
    assert tunnel.verify(base, config.access_key())
    assert not tunnel.verify(base, "wrong-key")
    monkeypatch.setitem(tunnel.st, "url", "https://real-fairy.trycloudflare.com")   # 다른 주소에서 중계된 증명은 틀린다
    assert not tunnel.verify(base, config.access_key())
    monkeypatch.setattr(tunnel, "resolve", lambda c: base)
    config.update_settings({"role": "satellite", "main_url": "myfairy01", "main_key": config.access_key()})
    assert remote.base(True) == ""                                    # 증명 실패 → 이 주소를 쓰지 않는다
    monkeypatch.setitem(tunnel.st, "url", base)
    assert remote.base(True) == base
    config.update_settings({"role": "main", "main_url": "", "main_key": "", "link": False}); hub.apply_remote()


def test_windows_scripts_crlf():
    """배치 파일이 LF로 저장되면 Windows cmd가 줄을 잘못 읽어 설치가 깨진다."""
    root = Path(__file__).resolve().parent.parent
    for p in root.glob("*.bat"):
        b = p.read_bytes()
        assert b.count(b"\n") == b.count(b"\r\n"), p.name
