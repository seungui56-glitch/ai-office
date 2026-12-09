"""경로·설정. 모든 데이터는 Obsidian으로 바로 열 수 있는 마크다운 볼트 안에 저장된다."""
from __future__ import annotations

import json
import os
import secrets
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
VAULT = Path(os.environ.get("FAIRY_VAULT", Path.home() / "FairyVault")).expanduser()
STATE = VAULT / ".fairy"  # 점(.) 폴더라 Obsidian에는 보이지 않는다

LOCK = threading.RLock()

DEFAULT_SETTINGS = {
    "user_title": "마스터",
    "model": os.environ.get("FAIRY_MODEL", "claude-opus-5-5"),    # API 키 경로의 주 모델
    "api_fallback": "",                                            # API 키 경로: 주 모델이 한도·과부하일 때 넘어갈 모델 (비우면 안 넘어감)
    "backend": "auto",              # auto(앱 로그인 우선 → API 키) | app | api
    "app_model": "opus",            # 앱 로그인 경로의 주 모델. 별칭(opus·fable·sonnet)은 늘 그 계열의 최신 버전
    "fallback_model": "",           # 주 모델 한도를 다 쓰면 자동으로 넘어갈 모델. 비우면 넘어가지 않음
    "effort": os.environ.get("FAIRY_EFFORT", "medium"),
    "daily_token_budget": 300_000,  # 하루 Claude 토큰 상한 (입력+출력). 0이면 무제한
    "work_start": "10:00",          # 이 시각까지 업무를 시작 안 하면 재촉
    "work_days": [0, 1, 2, 3, 4],   # 월=0
    "break_after_min": 90,
    "remind_before_min": 10,
    "auto_reflect": True,           # 하루 1회 자동 회고 (Claude 1회 호출)
    "reflect_time": "23:00",
    "nudges": True,
    "stt_model": "small",           # faster-whisper 모델: tiny / base / small / medium / large-v3 (클수록 정확, 느림)
    "stt_gpu": False,               # NVIDIA GPU가 있으면 True
    "tts": True,
    "tts_voice": "ko-KR-SunHiNeural",
    "tts_rate": 6,                  # 말 속도 (%)
    "tts_pitch": 12,                # 음높이 (Hz)
    "wake": False,                  # 항상 듣기 ("페어리" 호출)
    "mic_device": "",               # 마이크 이름 (빈칸 = Windows 기본 마이크)
    "mic_sens": 5,                  # 마이크 감도 1~10 (높을수록 작은 목소리도 말로 알아듣는다)
    "mic_pause": 12,                # 말이 끝났다고 볼 침묵 길이 (0.1초 단위, 5~25) — 짧으면 말하다 잠깐 쉴 때 끊긴다
    "mini": False,                  # 창 없이 눈만 띄운 채 시작
    "telegram_token": "", "telegram_chat": "", "telegram_verbose": False,   # 텔레그램 봇 (토큰은 이 PC에만 저장)
    "link": True, "link_port": 8765,    # 다른 기기(다른 PC·휴대폰)가 이 본체에 명령할 수 있게 서버를 켜 둔다
    "remote_screen": True,              # 연결된 기기에서 본체 화면 보기 허용
    "role": "main", "main_url": "", "main_key": "",   # main=본체(여기서 실행) | satellite=보조 기기(본체로 보냄)
    "keep_awake": True,                 # 본체: 켜져 있는 동안 PC가 저절로 잠들지 않게 (휴대폰 원격 명령이 언제든 닿도록)
    "remote": False, "remote_id": "",   # 인터넷 연동(터널) 켜기, 연동 아이디(6~30자)
    "git_mode": "merge",                # 직원이 git 저장소에서 일할 때: merge | branch | off
    "update_repo": "seungui56-glitch/ai-office", "update_branch": "fairy", "auto_update": True,     # 자동 업데이트를 받아올 GitHub 저장소 (owner/repo)
    "knowledge_dir": "",            # 오피스 누적 지식 폴더 (비우면 ~/FairyKnowledge). 다음 실행부터 적용
    "office_engine": "claude",      # claude(실제 작업) | demo(화면 시험용 가짜 작업)
    "office_perm": "full",          # 오피스 직원 권한: full(명령 실행·인터넷·설치까지 묻지 않고) | edit(작업 폴더 파일 수정만)
    "float": True,                  # 바탕화면 모드: Fairy 창이 앞에 없으면 눈만 화면 구석에 떠 있는다
}


def ensure_dirs() -> None:
    for d in (VAULT, STATE, VAULT / "Notes", VAULT / "Daily", VAULT / "Fairy" / "Log",
              VAULT / "Fairy" / "Reflections"):
        d.mkdir(parents=True, exist_ok=True)


def load_json(name: str, default):
    p = STATE / name
    with LOCK:
        if not p.exists():
            return default
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return default


def save_json(name: str, data) -> None:
    ensure_dirs()
    p = STATE / name
    with LOCK:
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(p)


LOCAL_ONLY = {"link", "link_port", "remote_screen", "role", "main_url", "main_key", "telegram_token", "telegram_chat", "telegram_verbose", "remote", "remote_id", "git_mode", "update_repo", "update_branch",
              "auto_update", "knowledge_dir", "office_engine", "office_perm", "backend",
              "model", "api_fallback", "app_model", "fallback_model",
              "mic_device", "mic_sens", "mic_pause"}        # 다른 기기(웹·터널)에서는 바꿀 수 없는 설정


def settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update(load_json("settings.json", {}))
    return s


def update_settings(patch: dict) -> dict:
    cur = load_json("settings.json", {})
    for k, v in patch.items():
        if k == "backend" and v not in ("auto", "app", "api"):
            continue
        if k == "role" and v not in ("main", "satellite"):
            continue
        if k == "git_mode" and v not in ("merge", "branch", "off"):
            continue
        if k == "office_engine" and v not in ("claude", "demo"):
            continue
        if k == "office_perm" and v not in ("full", "edit"):
            continue
        if k == "stt_model" and v not in ("tiny", "base", "small", "medium", "large-v3"):
            continue
        if k == "mic_sens" and isinstance(v, int):
            v = max(1, min(10, v))
        if k == "mic_pause" and isinstance(v, int):
            v = max(5, min(25, v))
        if k in DEFAULT_SETTINGS and isinstance(v, type(DEFAULT_SETTINGS[k])):
            cur[k] = v
    save_json("settings.json", cur)
    return settings()


def access_key() -> str:
    """다른 기기(휴대폰)에서 접속할 때 필요한 키. 최초 실행 시 생성."""
    sec = load_json("secret.json", {})
    if not sec.get("key"):
        sec["key"] = secrets.token_urlsafe(9)
        save_json("secret.json", sec)
    return sec["key"]
