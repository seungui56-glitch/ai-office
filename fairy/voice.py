"""음성: 브라우저 없이 PC에서 직접 듣고 말한다.

- 듣기: sounddevice(마이크) → 음량 기반 구간 검출 → faster-whisper(오픈소스 Whisper, 이 PC에서 실행)
- 말하기: edge-tts(한국어 신경망 음성) → 실패하면 pyttsx3(Windows 기본 음성, 오프라인)
"""
from __future__ import annotations

import asyncio
import os
import queue
import re
import tempfile
import threading
import time

import numpy as np

from . import config

RATE = 16000
BLOCK = 480  # 30ms
WAKE = re.compile(r"(페어리|패어리|페어 리|페오리|베어리|fairy)", re.I)


def speech_threshold(noise: float, sens: int) -> float:
    """이 소리를 '말'로 볼 기준. 감도 5가 예전 기본값(0.012, 소음×3.2)이고, 높일수록 작은 목소리도 잡는다."""
    k = 1.25 ** (5 - max(1, min(10, int(sens))))
    return max(0.012 * k, noise * (1.6 + 1.6 * k))


def input_devices() -> list[str]:
    """고를 수 있는 마이크 이름들 (기본 마이크와 같은 방식(호스트 API)의 장치만 — Windows는 같은 마이크가 여러 번 나온다)."""
    import sounddevice as sd
    try:
        default = sd.query_devices(kind="input")
        api = default["hostapi"]
    except Exception:
        api = None
    out = []
    for d in sd.query_devices():
        if d["max_input_channels"] > 0 and (api is None or d["hostapi"] == api) and d["name"] not in out:
            out.append(d["name"])
    return out


def _device_index(name: str):
    if not name:
        return None
    import sounddevice as sd
    try:
        api = sd.query_devices(kind="input")["hostapi"]
    except Exception:
        api = None
    best = None
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and d["name"] == name:
            if d["hostapi"] == api:
                return i
            best = i if best is None else best
    return best                                  # 못 찾으면 None = 기본 마이크


def open_mic(name: str, put):
    """마이크를 16kHz 모노 30ms 블록으로 연다. 16kHz를 못 받는 마이크는 원래 속도로 열고 맞춰 바꾼다."""
    import sounddevice as sd
    dev = _device_index(name)
    try:
        st = sd.InputStream(device=dev, samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK,
                            callback=lambda d, f, t, s: put(d[:, 0].copy()))
    except Exception:
        sr = int(sd.query_devices(dev if dev is not None else sd.default.device[0])["default_samplerate"])
        n = max(1, round(BLOCK * sr / RATE))
        xs, xo = np.linspace(0, 1, BLOCK), np.linspace(0, 1, n)
        st = sd.InputStream(device=dev, samplerate=sr, channels=1, dtype="float32", blocksize=n,
                            callback=lambda d, f, t, s: put(np.interp(xs, xo, d[:, 0]).astype(np.float32)))
    st.start()
    return st


class Listener:
    """마이크를 계속 읽으며 '말 한 덩어리'를 잘라 텍스트로 바꾼다."""

    def __init__(self, on_text, on_level=None, on_state=None, on_error=None):
        self.on_text, self.on_level, self.on_state, self.on_error = on_text, on_level, on_state, on_error
        self.q: queue.Queue = queue.Queue()
        self.model = None
        self.stream = None
        self.running = False
        self.oneshot = False      # 버튼을 눌러 한 번 듣는 중
        self.wake = False         # 항상 듣기("페어리" 호출)
        self.muted = False        # Fairy가 말하는 동안에는 듣지 않는다
        self._thread = None

    # ── 모델 ──
    def load(self):
        if self.model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                raise RuntimeError("음성 인식 부품(faster-whisper)이 설치되어 있지 않습니다. 글로 말씀해 주십시오. "
                                   "설치하려면 Fairy 폴더에서 install.bat 을 다시 실행하십시오.")
            s = config.settings()
            self._state("모델 준비 중")
            self.model = WhisperModel(s["stt_model"], device="auto" if s["stt_gpu"] else "cpu",
                                      compute_type="auto" if s["stt_gpu"] else "int8",
                                      download_root=str(config.STATE / "models"))
        return self.model

    def _state(self, s):
        if self.on_state:
            self.on_state(s)

    # ── 마이크 ──
    def start(self):
        if self.running:
            return
        try:
            self.stream = open_mic(config.settings()["mic_device"], self.q.put)
        except Exception as e:
            if self.on_error:
                self.on_error(f"마이크를 열 수 없습니다: {e}  (설정 → 마이크 설정에서 다른 마이크를 골라 보십시오)")
            return
        self.running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False
        if self.stream:
            try:
                self.stream.stop(); self.stream.close()
            except Exception:
                pass
            self.stream = None

    def listen_once(self):
        self.oneshot = True
        self.start()

    def set_wake(self, on: bool):
        self.wake = on
        if on:
            self.start()
        elif not self.oneshot:
            self.stop()

    def _loop(self):
        noise, voiced, silence, buf, pre = 0.01, 0, 0, [], []
        started_at = 0.0
        while self.running:
            try:
                block = self.q.get(timeout=0.3)
            except queue.Empty:
                continue
            if self.muted:
                buf, voiced, silence = [], 0, 0
                continue
            rms = float(np.sqrt(np.mean(block * block)))
            if self.on_level and (self.oneshot or buf):
                self.on_level(min(1.0, rms * 12))
            thresh = speech_threshold(noise, config.settings()["mic_sens"])
            speech = rms > thresh
            if not buf:
                if not speech:
                    noise = noise * 0.97 + rms * 0.03   # 주변 소음에 맞춰 기준을 조정
                pre = (pre + [block])[-10:]             # 말 시작 직전 0.3초를 보존
                if speech:
                    voiced += 1
                    if voiced >= 3:
                        buf, started_at, silence = list(pre), time.time(), 0
                else:
                    voiced = 0
                    if self.oneshot and started_at == 0:
                        started_at = -time.time()
                    if self.oneshot and started_at < 0 and time.time() + started_at > 7:  # 7초간 말이 없으면 취소
                        self._finish(None)
                        started_at = 0
                continue
            buf.append(block)
            silence = 0 if speech else silence + 1
            if silence >= config.settings()["mic_pause"] * 100 // 30 or time.time() - started_at > 25:   # 정해 둔 침묵 = 말 끝
                audio = np.concatenate(buf)
                buf, voiced, silence, started_at = [], 0, 0, 0
                if len(audio) > RATE * 0.4:
                    self._finish(audio)

    def _finish(self, audio):
        one = self.oneshot
        if audio is None:
            self.oneshot = False
            if not self.wake:
                self.stop()
            self.on_text("", one)
            return
        if not (one or self.wake):
            return
        try:
            if one:
                self._state("인식 중")
            segs, _ = self.load().transcribe(audio, language="ko", beam_size=3, vad_filter=True,
                                             condition_on_previous_text=False,
                                             initial_prompt="페어리, 일정 추가해 줘. 할 일 뭐 있어? 일 시작.")
            text = " ".join(s.text.strip() for s in segs if s.no_speech_prob < 0.6).strip()
        except Exception as e:
            text = ""
            if self.on_error:
                self.on_error(f"음성 인식 실패: {e}")
        if one:
            self.oneshot = False
            if not self.wake:
                self.stop()
            self.on_text(text, True)
        elif text and WAKE.search(text):      # 항상 듣기: 이름이 불렸을 때만 반응
            cmd = WAKE.split(text, 1)[-1].strip(" ,.!?야아")
            if len(cmd) < 2:
                self.oneshot = True           # 이름만 불렀으면 이어서 듣는다
                self.on_text("", False)
            else:
                self.on_text(cmd, False)


def clean_for_speech(text: str) -> str:
    return re.sub(r"[*_#`\[\]]", "", re.sub(r"https?://\S+", "링크", text)).strip()


def synthesize(text: str) -> str | None:
    """텍스트 → mp3 파일 경로 (edge-tts). 실패하면 None."""
    try:
        import edge_tts
        s = config.settings()
        fd, path = tempfile.mkstemp(suffix=".mp3", prefix="fairy-")
        os.close(fd)
        com = edge_tts.Communicate(clean_for_speech(text), s["tts_voice"], rate=f"{s['tts_rate']:+d}%",
                                   pitch=f"{s['tts_pitch']:+d}Hz")
        asyncio.run(com.save(path))
        return path if os.path.getsize(path) > 0 else None
    except Exception:
        return None


def speak_offline(text: str) -> bool:
    """인터넷이 없을 때: OS 기본 음성으로 읽는다(끝날 때까지 블록)."""
    try:
        import pyttsx3
        eng = pyttsx3.init()
        for v in eng.getProperty("voices"):
            if "ko" in str(getattr(v, "languages", "")).lower() or "korean" in v.name.lower() or "heami" in v.name.lower():
                eng.setProperty("voice", v.id)
                break
        eng.setProperty("rate", 185)
        eng.say(clean_for_speech(text))
        eng.runAndWait()
        return True
    except Exception:
        return False
