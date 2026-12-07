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
    "model": os.environ.get("FAIRY_MODEL", "claude-opus-5-5"),
    "backend": "auto",              # auto(앱 로그인 우선 → API 키) | app | api
    "app_model": "",                # 앱 로그인 경로의 모델. 비우면 계정 기본값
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
    "mini": False,                  # 창 없이 눈만 띄운 채 시작
    "telegram_token": "", "telegram_chat": "", "telegram_verbose": False,   # 텔레그램 봇 (토큰은 이 PC에만 저장)
    "remote": False, "remote_id": "",   # 인터넷 연동(터널) 켜기, 연동 아이디(6~30자)
    "git_mode": "merge",                # 직원이 git 저장소에서 일할 때: merge | branch | off
    "update_repo": "seungui56-glitch/ai-office", "update_branch": "fairy", "auto_update": True,     # 자동 업데이트를 받아올 GitHub 저장소 (owner/repo)
    "knowledge_dir": "",            # 오피스 누적 지식 폴더 (비우면 ~/FairyKnowledge). 다음 실행부터 적용
    "office_engine": "claude",      # claude(실제 작업) | demo(화면 시험용 가짜 작업)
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


LOCAL_ONLY = {"telegram_token", "telegram_chat", "telegram_verbose", "remote", "remote_id", "git_mode", "update_repo", "update_branch",
              "auto_update", "knowledge_dir", "office_engine", "backend"}        # 다른 기기(웹·터널)에서는 바꿀 수 없는 설정


def settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update(load_json("settings.json", {}))
    return s


def update_settings(patch: dict) -> dict:
    cur = load_json("settings.json", {})
    for k, v in patch.items():
        if k == "backend" and v not in ("auto", "app", "api"):
            continue
        if k == "git_mode" and v not in ("merge", "branch", "off"):
            continue
        if k == "office_engine" and v not in ("claude", "demo"):
            continue
        if k == "stt_model" and v not in ("tiny", "base", "small", "medium", "large-v3"):
            continue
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
