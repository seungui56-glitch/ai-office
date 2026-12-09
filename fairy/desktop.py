"""Fairy 데스크톱 프로그램 (PySide6). 브라우저 엔진 없이 PC에서 직접 도는 창."""
from __future__ import annotations

import math
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QRect, QRectF, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QGuiApplication, QIcon, QKeySequence, QPainter, QPalette, QPixmap, QRadialGradient,
                           QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox,
                               QSystemTrayIcon, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import __version__, mirror, tailnet, actions, applogin, brain, config, core, hub, nudge, office, pilot, remote, skills, store, telegram, timeparse, tunnel, updater, vault, voice
from .brainwidget import BrainWidget
from .eyewidget import EyeWidget

APP_ID = "fairy-desktop"
QSS = """
* { color: #eaf1ff; font-size: 14px; }
QWidget#panel, QScrollArea, QScrollArea > QWidget > QWidget, QTabWidget::pane { background: transparent; border: 0; }
QTabBar { qproperty-drawBase: 0; }
QTabBar::tab { background: transparent; color: #9db4ea; padding: 9px 22px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #ffffff; border-bottom: 2px solid #4d8dff; }
QLineEdit, QComboBox, QSpinBox { background: rgba(3,14,56,170); border: 1px solid rgba(160,195,255,50); border-radius: 10px; padding: 8px 12px; selection-background-color: #4d8dff; }
QLineEdit:focus { border-color: #4d8dff; }
QLineEdit#input { border-radius: 20px; padding: 0 18px; min-height: 40px; max-height: 40px; background: rgba(8,26,92,150); }
QPushButton { background: rgba(77,141,255,60); border: 1px solid rgba(160,195,255,50); border-radius: 10px; padding: 8px 16px; }
QPushButton:hover { background: rgba(77,141,255,110); }
QPushButton#primary { background: #4d8dff; border: 0; font-weight: 600; }
QPushButton#round { border-radius: 21px; min-width: 42px; max-width: 42px; min-height: 42px; max-height: 42px; padding: 0; font-size: 17px; }
QPushButton#round[on="true"] { background: #4d8dff; border: 2px solid #cfe0ff; }
QPushButton#chip { border-radius: 13px; padding: 0 12px; min-height: 26px; max-height: 26px; color: #9db4ea; background: transparent; font-size: 13px; }
QPushButton#chip:hover { color: #fff; border-color: #4d8dff; }
QListWidget, QTextBrowser, QFrame#card { background: rgba(8,26,92,140); border: 1px solid rgba(160,195,255,46); border-radius: 14px; padding: 6px; }
QListWidget::item { padding: 7px 6px; border-bottom: 1px solid rgba(160,195,255,30); }
QListWidget::item:selected { background: rgba(77,141,255,60); }
QProgressBar { background: rgba(3,14,56,170); border: 1px solid rgba(160,195,255,50); border-radius: 5px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { background: #ffd166; border-radius: 4px; }
QLabel#dim, QCheckBox#dim { color: #9db4ea; font-size: 12px; }
QLabel#brand { font-weight: 700; letter-spacing: 5px; font-size: 13px; }
QLabel#big { font-size: 26px; font-weight: 700; }
QLabel#me { background: rgba(77,141,255,72); border-radius: 13px; padding: 9px 13px; }
QLabel#fairy { background: rgba(8,26,92,150); border: 1px solid rgba(160,195,255,46); border-radius: 13px; padding: 9px 13px; }
QLabel#nudge { background: rgba(8,26,92,150); border: 1px solid rgba(255,209,102,140); border-radius: 13px; padding: 9px 13px; }
QLabel#bubble { background: rgba(6,20,70,235); border: 1px solid rgba(160,195,255,90); border-radius: 12px; padding: 10px 14px; }
QScrollBar:vertical { background: transparent; width: 8px; } QScrollBar::handle:vertical { background: rgba(160,195,255,60); border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QMenu { background: #081a5c; border: 1px solid rgba(160,195,255,60); } QMenu::item { padding: 6px 22px; } QMenu::item:selected { background: #4d8dff; }
QToolTip { background: #081a5c; color: #eaf1ff; border: 1px solid rgba(160,195,255,90); }
"""
SRC = {"local": "로컬 처리 · API 0", "learned": "학습한 명령 · API 0", "claude": "Claude"}


class Bridge(QObject):
    """작업 스레드 → 화면 스레드로 결과를 넘기는 신호들."""
    reply = Signal(dict)
    heard = Signal(str, bool)
    level = Signal(float)
    vstate = Signal(str)
    error = Signal(str)
    nudges = Signal(list)
    audio = Signal(str, str)      # (mp3 경로 또는 "", 원문)
    spoken = Signal()
    refreshed = Signal(dict)
    office = Signal(str, object)
    pilot = Signal(str, object)
    apps = Signal(list)
    update_ready = Signal(str)                 # 새 버전을 받아 적용 준비가 됐다
    remote_cmd = Signal(str, str, object)      # 다른 기기에서 본체로 온 명령 (기기, 말, 답)
    remote_msg = Signal(object)                # 보조 기기일 때 본체가 보내는 알림
    history = Signal(list)                     # 보조 기기: 본체에 쌓인 지난 대화


def staff_icon(tint: str, busy: bool, size=44) -> QIcon:
    """직원 = 작은 눈. 색으로 구분하고, 일하는 중이면 테두리가 밝아진다."""
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.translate(size / 2, size / 2); p.scale(size / 200, size / 200)
    c = QColor(tint); p.setPen(Qt.NoPen)
    for r, col in ((96, QColor("#7dffd9") if busy else c.darker(160)), (84, c.darker(210)), (58, QColor("#ecf1ff")), (38, c.lighter(130)), (27, c), (16, c.darker(180))):
        p.setBrush(col); p.drawEllipse(QPoint(0, 0), r, r)
    p.setBrush(QColor("#f3f6ff")); p.drawEllipse(QPoint(17, 17), 11, 11); p.end()
    return QIcon(pm)


JOB_KO = {"waiting": ("확인 필요", "#ffd166"), "running": ("진행 중", "#7dffd9"), "review": ("CEO 검토", "#c9a6ff"), "queued": ("대기", "#9db4ea"),
          "paused": ("한도 대기", "#ffd166"), "failed": ("실패", "#ff8f8f"), "stopped": ("중단", "#ff8f8f"), "done": ("완료", "#6f86c4")}


def run_bg(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


def eye_icon(size=64) -> QIcon:
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.translate(size / 2, size / 2); p.scale(size / 200, size / 200)
    p.setPen(Qt.NoPen)
    for r, col in ((96, "#2a48d8"), (74, "#1a2fa6"), (56, "#ecf1ff"), (36, "#9fb1ea"), (27, "#2d74e4"), (18, "#2a4fc0")):
        p.setBrush(QColor(col)); p.drawEllipse(QPoint(0, 0), r, r)
    p.setBrush(QColor("#f3f6ff")); p.drawEllipse(QPoint(19, 19), 12, 12); p.end()
    return QIcon(pm)


class Mini(QWidget):
    """미니 모드: 화면 구석에 붙어 떠 있는 눈. 끌어서 옮기면 가까운 모서리·가장자리에 달라붙는다."""
    SIZE = 176                      # 눈 132px + 둘레 음파 자리

    def __init__(self, win):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.win = win
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.base = None            # 붙어 있는 자리. 실제 위치는 여기서 살짝 떠다닌다
        self.t0 = time.perf_counter()
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(self.SIZE, self.SIZE)
        self.eye = EyeWidget(self)
        self.eye.setGeometry(0, 0, self.SIZE, self.SIZE); self.eye.pad = self.SIZE / 132 - 1
        self.eye.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.bubble = QLabel("", None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.bubble.setObjectName("bubble"); self.bubble.setWordWrap(True); self.bubble.setAttribute(Qt.WA_TranslucentBackground)
        self.bubble.setAttribute(Qt.WA_ShowWithoutActivating)
        self.hide_timer = QTimer(self); self.hide_timer.setSingleShot(True); self.hide_timer.timeout.connect(self.bubble.hide)
        self.anim = QVariantAnimation(self); self.anim.setDuration(380); self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_base)
        self.bob = QTimer(self); self.bob.timeout.connect(self._bob); self.bob.start(33)
        self._press = self._origin = None
        self._moved = False
        self.setToolTip("클릭: 말하기 · 더블클릭: 창 열기 · 끌기: 이동")

    def _set_base(self, v):
        self.base = QPoint(v); self.move(v); self._place_bubble()

    def _bob(self):
        """둥둥 떠다니기: 붙은 자리를 중심으로 천천히 오르내린다."""
        if not self.isVisible() or self.base is None or self._press is not None or self.anim.state() == QVariantAnimation.Running:
            return
        t = time.perf_counter() - self.t0
        amp = 3 if self.eye.mode in ("listening", "thinking") else 7
        self.move(self.base + QPoint(round(math.sin(t * .7) * 3), round(math.sin(t * 1.3) * amp)))

    def appear(self):
        if self.isVisible():
            return
        self.show()
        if self.base is None:
            self.dock(corner=True)
        else:
            self.move(self.base); self.dock(corner=False)

    def dock(self, corner=True):
        """현재 위치에서 가장 가까운 화면 가장자리(또는 처음엔 오른쪽 아래)에 붙는다."""
        scr = (QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()).availableGeometry()
        m = 14
        if corner:
            target = QPoint(scr.right() - self.width() - m, scr.bottom() - self.height() - m)
        else:
            x = min(max(self.x(), scr.left() + m), scr.right() - self.width() - m)
            y = min(max(self.y(), scr.top() + m), scr.bottom() - self.height() - m)
            if self.base is not None and not self._moved:      # 끌지 않았으면 제자리 유지
                x, y = self.base.x(), self.base.y()
            d = {"l": x - scr.left(), "r": scr.right() - self.width() - x, "t": y - scr.top(), "b": scr.bottom() - self.height() - y}
            side = min(d, key=d.get)
            if side == "l": x = scr.left() + m
            if side == "r": x = scr.right() - self.width() - m
            if side == "t": y = scr.top() + m
            if side == "b": y = scr.bottom() - self.height() - m
            target = QPoint(x, y)
        self.anim.stop(); self.anim.setStartValue(self.pos()); self.anim.setEndValue(target); self.anim.start()

    def say(self, text: str, ms: int = 0):
        if not self.isVisible() or not text:
            return
        self.bubble.setText(text); self.bubble.setFixedWidth(300); self.bubble.adjustSize()
        self._place_bubble(); self.bubble.show()
        self.hide_timer.start(ms or min(15000, 3500 + len(text) * 120))

    def _place_bubble(self):
        scr = (QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()).availableGeometry()
        b = self.bubble
        x = self.x() - b.width() - 8 if self.geometry().center().x() > scr.center().x() else self.x() + self.width() + 8
        x = min(max(x, scr.left() + 8), scr.right() - b.width() - 8)
        y = min(max(self.y() + (self.height() - b.height()) // 2, scr.top() + 8), scr.bottom() - b.height() - 8)
        b.move(x, y)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press, self._origin, self._moved = e.globalPosition().toPoint(), self.pos(), False

    def mouseMoveEvent(self, e):
        if self._press is not None:
            d = e.globalPosition().toPoint() - self._press
            if d.manhattanLength() > 6:
                self._moved = True
            if self._moved:
                self.move(self._origin + d); self._place_bubble()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._press is not None:
            self._press = None
            if self._moved:
                self.dock(corner=False); self._moved = False
            else:
                self.win.toggle_mic()

    def mouseDoubleClickEvent(self, _):
        self.win.listener.oneshot and self.win.cancel_listen()
        self.win.set_mini(False)

    def contextMenuEvent(self, e):
        self.win.menu.exec(e.globalPos())

    def hideEvent(self, _):
        self.bubble.hide()


class LevelMeter(QWidget):
    """마이크 소리 크기 막대 + '말로 알아듣는 기준선'."""
    def __init__(self):
        super().__init__(); self.setMinimumHeight(34); self.level = 0.0; self.thresh = 0.0; self.speech = False

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 8, -1, -8)
        p.setPen(QColor(160, 195, 255, 60)); p.setBrush(QColor(3, 14, 56, 170)); p.drawRoundedRect(r, 6, 6)
        f = lambda v: min(1.0, (max(v, 1e-4) / 0.3) ** .5)        # 작은 소리도 보이도록 제곱근 눈금
        lv = QRectF(r.x(), r.y(), r.width() * f(self.level), r.height())
        p.setPen(Qt.NoPen); p.setBrush(QColor("#7cf3c8") if self.speech else QColor("#4a8cff")); p.drawRoundedRect(lv, 6, 6)
        x = r.x() + r.width() * f(self.thresh)
        p.setPen(QColor("#ffd166")); p.drawLine(QPoint(round(x), round(r.top()) - 6), QPoint(round(x), round(r.bottom()) + 6))


class MicDialog(QDialog):
    """마이크 설정: 장치 고르기, 감도, 말 끝 판단 시간, 실시간 소리 크기 확인."""
    def __init__(self, win):
        super().__init__(win); self.win = win
        self.setWindowTitle("마이크 설정"); self.setMinimumWidth(460); self.setStyleSheet(win.styleSheet())
        self.setAutoFillBackground(True); pal = self.palette(); pal.setColor(QPalette.Window, QColor("#06164a")); self.setPalette(pal)
        s = config.settings()
        v = QVBoxLayout(self); v.setSpacing(10)
        v.addWidget(QLabel("마이크"))
        row = QHBoxLayout(); self.dev = QComboBox(); rb = QPushButton("새로고침"); rb.clicked.connect(self._fill)
        row.addWidget(self.dev, 1); row.addWidget(rb); v.addLayout(row)
        v.addWidget(QLabel("소리 크기  (노란 선을 넘으면 말로 알아듣습니다)"))
        self.meter = LevelMeter(); v.addWidget(self.meter)
        self.hint = QLabel(""); self.hint.setObjectName("dim"); v.addWidget(self.hint)
        self.sens = QSlider(Qt.Horizontal); self.sens.setRange(1, 10); self.sens.setValue(s["mic_sens"])
        self.sens_l = QLabel(""); v.addWidget(self.sens_l); v.addWidget(self.sens)
        self.pause = QSlider(Qt.Horizontal); self.pause.setRange(5, 25); self.pause.setValue(s["mic_pause"])
        self.pause_l = QLabel(""); v.addWidget(self.pause_l); v.addWidget(self.pause)
        self.sens.valueChanged.connect(lambda x: (config.update_settings({"mic_sens": x}), self._labels()))
        self.pause.valueChanged.connect(lambda x: (config.update_settings({"mic_pause": x}), self._labels()))
        row = QHBoxLayout(); t = QPushButton("말해서 확인하기"); t.setToolTip("창을 닫고 한 번 들어 봅니다. 알아들은 말이 대화에 나옵니다")
        t.clicked.connect(self._try); c = QPushButton("닫기"); c.clicked.connect(self.accept)
        row.addWidget(t); row.addStretch(); row.addWidget(c); v.addLayout(row)
        self.q: "queue.Queue" = __import__("queue").Queue(); self.stream = None; self.noise = 0.01; self.peak = 0.0
        self.timer = QTimer(self); self.timer.setInterval(40); self.timer.timeout.connect(self._tick)
        self.dev.currentIndexChanged.connect(self._dev_changed)
        self._resume = win.listener.running                    # 듣는 중이었으면 잠시 멈췄다가 닫을 때 다시
        win.listener.stop()
        self._labels(); self._fill()

    def _labels(self):
        self.sens_l.setText(f"감도  {self.sens.value()} / 10   (높을수록 작은 목소리도, 낮을수록 잡음에 덜 반응)")
        self.pause_l.setText(f"말이 끝났다고 볼 침묵  {self.pause.value() / 10:.1f}초")

    def _fill(self):
        cur = config.settings()["mic_device"]
        self.dev.blockSignals(True); self.dev.clear(); self.dev.addItem("Windows 기본 마이크", "")
        try:
            for n in voice.input_devices():
                self.dev.addItem(n, n)
        except Exception as e:
            self.hint.setText(f"마이크 목록을 읽지 못했습니다: {e}")
        if cur and self.dev.findData(cur) < 0:
            self.dev.addItem(cur + "  (지금 연결되어 있지 않음)", cur)
        self.dev.setCurrentIndex(max(0, self.dev.findData(cur))); self.dev.blockSignals(False)
        self._open()

    def _dev_changed(self):
        config.update_settings({"mic_device": self.dev.currentData() or ""}); self._open()

    def _open(self):
        self._close_stream(); self.noise = 0.01
        try:
            self.stream = voice.open_mic(config.settings()["mic_device"], self.q.put)
            self.hint.setText("말씀해 보십시오. 막대가 초록색이 되면 말로 알아듣는 것입니다."); self.timer.start()
        except Exception as e:
            self.hint.setText(f"이 마이크를 열 수 없습니다: {e}")

    def _close_stream(self):
        self.timer.stop()
        if self.stream:
            try:
                self.stream.stop(); self.stream.close()
            except Exception:
                pass
            self.stream = None

    def _tick(self):
        import numpy as np
        lv = None
        while not self.q.empty():
            b = self.q.get_nowait(); rms = float(np.sqrt(np.mean(b * b)))
            th = voice.speech_threshold(self.noise, self.sens.value())
            if rms <= th:
                self.noise = self.noise * 0.97 + rms * 0.03
            lv = rms if lv is None else max(lv, rms)
        if lv is None:
            return
        self.peak = max(lv, self.peak * .8)
        self.meter.level = self.peak; self.meter.thresh = voice.speech_threshold(self.noise, self.sens.value())
        self.meter.speech = lv > self.meter.thresh; self.meter.update()

    def _try(self):
        self.accept(); QTimer.singleShot(200, self.win.toggle_mic)

    def done(self, r):
        self._close_stream()
        if self._resume and self.win.listener.wake:
            self.win.listener.start()
        super().done(r)


class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Fairy"); self.setWindowIcon(eye_icon()); self.resize(1240, 800); self.setMinimumSize(380, 560)
        self.b = Bridge()
        self.busy = False
        self.msg_count = 0
        self.dock_t = 0.0
        self.quitting = False
        self.queue: list[str] = []
        self.state: dict = {}
        self.sync_timer = QTimer(self); self.sync_timer.setSingleShot(True); self.sync_timer.setInterval(180)
        self.sync_timer.timeout.connect(self._sync_float)

        self.anim = QVariantAnimation(self); self.anim.setDuration(650); self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._set_dock)
        self.brain = BrainWidget(self); self.brain.open_node.connect(self._open_node)
        self.eye = EyeWidget(self); self.eye.clicked.connect(self.toggle_mic)
        self.panel = QWidget(self); self.panel.setObjectName("panel")
        self.mini = Mini(self)
        self._build_panel()
        self._build_tray()
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence("Esc"), self, activated=self._esc)
        self._mic_label()


        self.listener = voice.Listener(on_text=self.b.heard.emit, on_level=self.b.level.emit, on_state=self.b.vstate.emit,
                                       on_error=self.b.error.emit)
        self.player = QMediaPlayer(self); self.audio_out = QAudioOutput(self); self.player.setAudioOutput(self.audio_out)
        self.player.playbackStateChanged.connect(self._play_state)
        self._playing = ""

        self.b.reply.connect(self._on_reply); self.b.heard.connect(self._on_heard)
        self.b.level.connect(lambda v: (self.eye.pulse(v), self.mini.eye.pulse(v)))
        self.b.vstate.connect(self.set_status); self.b.error.connect(lambda m: self.add_msg("fairy", m, "안내"))
        self.b.nudges.connect(self._on_nudges); self.b.audio.connect(self._on_audio); self.b.spoken.connect(self._done_speaking)
        self._env: list[float] = []; self._voice_t0 = 0.0; self._decoder = None
        self._new_ver = ""
        self.update_timer = QTimer(self); self.update_timer.setInterval(60_000); self.update_timer.timeout.connect(self._try_update_restart)
        self.voice_timer = QTimer(self); self.voice_timer.setInterval(30); self.voice_timer.timeout.connect(self._voice_tick)
        self.b.refreshed.connect(self._render)
        self.b.office.connect(self._on_office); office.listeners.append(self.b.office.emit)
        self.office_timer = QTimer(self); self.office_timer.setSingleShot(True); self.office_timer.setInterval(150)
        self.office_timer.timeout.connect(self._render_office); self._render_office()

        self.clock_timer = QTimer(self); self.clock_timer.timeout.connect(self._tick_clock); self.clock_timer.start(1000)
        self.nudge_timer = QTimer(self); self.nudge_timer.timeout.connect(lambda: run_bg(self._nudge_job)); self.nudge_timer.start(60_000)
        self._tick_clock(); self.refresh(); self._layout()
        QTimer.singleShot(600, self._startup)

    # ── 화면 구성 ──
    def _build_panel(self):
        v = QVBoxLayout(self.panel); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.head = head = QHBoxLayout()
        self.brand = QLabel("FAIRY"); self.brand.setObjectName("brand")
        self.status = QLabel("대기 중"); self.status.setObjectName("dim")
        self.clock = QLabel(""); self.clock.setObjectName("dim")
        self.mini_btn = mini_btn = QPushButton("눈만 남기기"); mini_btn.setObjectName("chip"); mini_btn.setToolTip("창을 숨기고 화면 구석에 떠 있는 눈만 남깁니다")
        mini_btn.clicked.connect(lambda: self.set_mini(True))
        self.fs_btn = QPushButton("전체화면"); self.fs_btn.setObjectName("chip"); self.fs_btn.setToolTip("화면을 꽉 채웁니다 (F11, 나가기: Esc)")
        self.fs_btn.clicked.connect(self.toggle_fullscreen)
        head.addWidget(self.brand); head.addWidget(self.status); head.addStretch(); head.addWidget(self.clock); head.addWidget(self.fs_btn); head.addWidget(mini_btn)
        v.addLayout(head)
        self.eye_gap = QWidget(); self.eye_gap.setFixedHeight(0); v.addWidget(self.eye_gap)   # 좁은 창: 큰 눈 아래로 탭을 내리는 자리

        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.currentChanged.connect(lambda _: (self._retarget(), self._layout()))
        v.addWidget(self.tabs, 1)

        # 대화
        chat = QWidget(); cv = QVBoxLayout(chat); cv.setContentsMargins(0, 8, 0, 0)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget(); self.log = QVBoxLayout(inner); self.log.setContentsMargins(0, 0, 6, 0); self.log.setSpacing(8); self.log.addStretch()
        self.scroll.setWidget(inner); cv.addWidget(self.scroll, 1)
        chips = QHBoxLayout()
        for t in ("뭐 해야 하지", "일 시작", "오늘 일정 뭐야", "할 일 뭐 있어"):
            c = QPushButton(t); c.setObjectName("chip"); c.clicked.connect(lambda _, x=t: self.send(x)); chips.addWidget(c)
        chips.addStretch(); cv.addLayout(chips)
        bar = QHBoxLayout()
        self.mic = QPushButton("●"); self.mic.setObjectName("round"); self.mic.setToolTip("말하기 (눈을 눌러도 됩니다) · 우클릭: 마이크 설정"); self.mic.clicked.connect(self.toggle_mic)
        self.mic.setContextMenuPolicy(Qt.CustomContextMenu); self.mic.customContextMenuRequested.connect(lambda _: self.open_mic_settings())
        self.input = QLineEdit(); self.input.setObjectName("input"); self.input.setPlaceholderText("Fairy에게 말하기…")
        self.input.returnPressed.connect(lambda: self.send(self.input.text()))
        go = QPushButton("➤"); go.setObjectName("round"); go.clicked.connect(lambda: self.send(self.input.text()))
        bar.addWidget(self.mic); bar.addWidget(self.input, 1); bar.addWidget(go); cv.addLayout(bar)
        self.tabs.addTab(chat, "대화")

        # 오늘
        today = QWidget(); tv = QVBoxLayout(today); tv.setContentsMargins(0, 10, 0, 0); tv.setSpacing(10)
        card = QFrame(); card.setObjectName("card"); ch = QHBoxLayout(card); ch.setContentsMargins(14, 10, 14, 10)
        wl = QVBoxLayout(); l = QLabel("오늘 근무"); l.setObjectName("dim"); self.work_time = QLabel("0분"); self.work_time.setObjectName("big")
        self.work_sub = QLabel(""); self.work_sub.setObjectName("dim"); wl.addWidget(l); wl.addWidget(self.work_time); wl.addWidget(self.work_sub)
        self.work_btn = QPushButton("업무 시작"); self.work_btn.setObjectName("primary"); self.work_btn.clicked.connect(self._toggle_work)
        ch.addLayout(wl, 1); ch.addWidget(self.work_btn); tv.addWidget(card)
        l = QLabel("다가오는 일정  (더블클릭: 삭제)"); l.setObjectName("dim"); tv.addWidget(l)
        self.events = QListWidget(); self.events.itemDoubleClicked.connect(lambda it: self._act("delete_event", {"query": it.data(Qt.UserRole)}))
        tv.addWidget(self.events, 2)
        l = QLabel("할 일"); l.setObjectName("dim"); tv.addWidget(l)
        self.tasks = QListWidget(); self.tasks.itemChanged.connect(self._task_changed); tv.addWidget(self.tasks, 3)
        self.task_input = QLineEdit(); self.task_input.setPlaceholderText("할 일 추가 (예: 내일까지 보고서) — Enter")
        self.task_input.returnPressed.connect(self._add_task); tv.addWidget(self.task_input)
        self.usage = QLabel(""); self.usage.setObjectName("dim"); self.usage.setWordWrap(True); tv.addWidget(self.usage)
        self.tabs.addTab(today, "오늘")

        # 노트
        notes = QWidget(); nv = QVBoxLayout(notes); nv.setContentsMargins(0, 10, 0, 0)
        row = QHBoxLayout(); self.note_q = QLineEdit(); self.note_q.setPlaceholderText("노트 검색"); self.note_q.textChanged.connect(self._load_notes)
        self.note_back = QPushButton("목록"); self.note_back.clicked.connect(lambda: self._show_note_list(True)); self.note_back.hide()
        row.addWidget(self.note_q, 1); row.addWidget(self.note_back); nv.addLayout(row)
        self.note_list = QListWidget(); self.note_list.itemClicked.connect(lambda it: self.open_note(it.data(Qt.UserRole)))
        self.note_view = QTextBrowser(); self.note_view.setOpenLinks(False); self.note_view.anchorClicked.connect(self._note_link); self.note_view.hide()
        nv.addWidget(self.note_list, 1); nv.addWidget(self.note_view, 1)
        self.tabs.addTab(notes, "노트")

        self._build_office()
        self.brain_tab = QWidget(); self.tabs.addTab(self.brain_tab, "뇌")     # 좁은 창에서만: 넓은 창은 왼쪽 무대가 뇌
        self._build_apps()

        # 설정
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sw = QWidget(); form = QFormLayout(sw); form.setContentsMargins(0, 12, 12, 0); form.setVerticalSpacing(10)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows); form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        s = config.settings()
        self.s_conn = QLabel(""); self.s_conn.setObjectName("dim"); self.s_conn.setWordWrap(True)
        self.s_backend = QComboBox(); [self.s_backend.addItem(t, k) for k, t in (("auto", "자동 (앱 로그인 우선)"), ("app", "앱 로그인만"), ("api", "API 키만"))]
        self.s_backend.setCurrentIndex(max(0, self.s_backend.findData(s["backend"])))
        self.s_backend.currentIndexChanged.connect(lambda: self._set("backend", self.s_backend.currentData()))
        form.addRow("Claude 호출 경로", self.s_backend); form.addRow("", self.s_conn)
        MODELS = (("opus", "Opus 최신"), ("fable", "Fable 최신"), ("sonnet", "Sonnet 최신"))
        row = QHBoxLayout(); self.s_m1 = QComboBox(); self.s_m2 = QComboBox()
        [self.s_m1.addItem(t, k) for k, t in MODELS]; [self.s_m2.addItem(t, k) for k, t in (("", "넘어가지 않음"),) + MODELS]
        self.s_m1.setCurrentIndex(max(0, self.s_m1.findData(s["app_model"] or "opus"))); self.s_m2.setCurrentIndex(max(0, self.s_m2.findData(s["fallback_model"])))
        self.s_m1.currentIndexChanged.connect(lambda: self._set("app_model", self.s_m1.currentData()))
        self.s_m2.currentIndexChanged.connect(lambda: self._set("fallback_model", self.s_m2.currentData()))
        row.addWidget(self.s_m1); row.addWidget(QLabel("→ 한도를 다 쓰면")); row.addWidget(self.s_m2); row.addStretch(1)
        form.addRow("모델", row)
        row = QHBoxLayout(); self.s_mic = QLabel(""); self.s_mic.setObjectName("dim"); mb = QPushButton("마이크 설정…"); mb.clicked.connect(self.open_mic_settings)
        row.addWidget(mb); row.addWidget(self.s_mic, 1); form.addRow("마이크", row)
        self.s_wake = self._check("wake", s, lambda on: self.listener.set_wake(on)); form.addRow('항상 듣기 ("페어리" 호출)', self.s_wake)
        self.s_tts = self._check("tts", s); form.addRow("음성으로 대답", self.s_tts)
        self.s_float = self._check("float", s, lambda on: self.sync_timer.start()); form.addRow("바탕화면 모드 (다른 화면에서는 눈만 떠 있기)", self.s_float)
        self.s_stt = QComboBox(); [self.s_stt.addItem(t, k) for k, t in (("tiny", "tiny — 가장 빠름"), ("base", "base"), ("small", "small — 권장"), ("medium", "medium — 정확"), ("large-v3", "large-v3 — 가장 정확, 느림"))]
        self.s_stt.setCurrentIndex(max(0, self.s_stt.findData(s["stt_model"])))
        self.s_stt.currentIndexChanged.connect(lambda: (self._set("stt_model", self.s_stt.currentData()), setattr(self.listener, "model", None)))
        form.addRow("음성 인식 모델", self.s_stt)
        self.s_rate = self._spin("tts_rate", s, -40, 60, "%"); form.addRow("말 속도", self.s_rate)
        self.s_pitch = self._spin("tts_pitch", s, -40, 60, "Hz"); form.addRow("음높이", self.s_pitch)
        t = QPushButton("목소리 테스트"); t.clicked.connect(lambda: self.speak(f"음성 출력을 확인합니다. 지시를 기다리겠습니다, {config.settings()['user_title']}.")); form.addRow("", t)
        self.s_nudges = self._check("nudges", s); form.addRow("먼저 말 걸기", self.s_nudges)
        self.s_reflect = self._check("auto_reflect", s); form.addRow("하루 자동 회고 (Claude 1회)", self.s_reflect)
        self.s_work = QLineEdit(s["work_start"]); self.s_work.setInputMask("99:99"); self.s_work.editingFinished.connect(lambda: self._set("work_start", self.s_work.text())); form.addRow("업무 시작 시각", self.s_work)
        self.s_title = QLineEdit(s["user_title"]); self.s_title.setMaxLength(12); self.s_title.editingFinished.connect(lambda: self._set("user_title", self.s_title.text().strip() or "마스터")); form.addRow("호칭", self.s_title)
        self.s_budget = QSpinBox(); self.s_budget.setRange(0, 50_000_000); self.s_budget.setSingleStep(50_000); self.s_budget.setValue(s["daily_token_budget"])
        self.s_budget.editingFinished.connect(lambda: self._set("daily_token_budget", self.s_budget.value())); form.addRow("하루 토큰 한도 (0=무제한)", self.s_budget)
        r = QPushButton("지금 회고하기"); r.clicked.connect(self._reflect); form.addRow("", r)
        self.s_engine = QComboBox(); [self.s_engine.addItem(t, k) for k, t in (("claude", "Claude Code — 직원이 실제로 작업"), ("demo", "데모 — 화면 시험용 가짜 작업"))]
        self.s_engine.setCurrentIndex(max(0, self.s_engine.findData(s["office_engine"])))
        self.s_engine.currentIndexChanged.connect(lambda: self._set("office_engine", self.s_engine.currentData())); form.addRow("오피스 작업 엔진", self.s_engine)
        self.s_perm = QComboBox()
        for v, label in (("full", "전체 권한 — 명령 실행·인터넷·설치까지 묻지 않고 (권장)"), ("edit", "제한 — 작업 폴더 파일 수정만")):
            self.s_perm.addItem(label, v)
        self.s_perm.setCurrentIndex(max(0, self.s_perm.findData(s.get("office_perm", "full"))))
        self.s_perm.setToolTip("전체 권한이어도 다른 폴더 파일 삭제·결제·전송처럼 되돌리기 어려운 일은 직원이 먼저 묻도록 지시합니다")
        self.s_perm.currentIndexChanged.connect(lambda: self._set("office_perm", self.s_perm.currentData())); form.addRow("오피스 직원 권한", self.s_perm)
        self.s_git = QComboBox(); [self.s_git.addItem(t, k) for k, t in (("merge", "별도 브랜치에서 작업 → 검토 통과 시 자동 병합"), ("branch", "별도 브랜치에 남기기만"), ("off", "폴더에서 직접 작업"))]
        self.s_git.setCurrentIndex(max(0, self.s_git.findData(s["git_mode"]))); self.s_git.currentIndexChanged.connect(lambda: self._set("git_mode", self.s_git.currentData()))
        form.addRow("git 저장소에서 일할 때", self.s_git)
        l = QLabel("기기 연결 — 본체는 이 노트북, 다른 PC·휴대폰은 명령만 보냅니다"); l.setObjectName("dim"); form.addRow(l)
        self.s_role = QComboBox(); [self.s_role.addItem(t, k) for k, t in (("main", "본체 — 모든 실행이 이 PC에서 일어납니다"), ("satellite", "보조 기기 — 말은 여기서, 실행은 본체에서"))]
        self.s_role.setCurrentIndex(max(0, self.s_role.findData(s["role"]))); self.s_role.currentIndexChanged.connect(self._role_changed); form.addRow("이 PC의 역할", self.s_role)
        row = QHBoxLayout(); self.s_main = QLineEdit(s["main_url"]); self.s_main.setPlaceholderText("본체 주소 또는 연동 아이디"); self.s_mkey = QLineEdit(s["main_key"]); self.s_mkey.setPlaceholderText("본체 접속 키")
        mt = QPushButton("연결 확인"); mt.clicked.connect(self._main_test)
        row.addWidget(self.s_main, 3); row.addWidget(self.s_mkey, 2); row.addWidget(mt); form.addRow("본체 (보조 기기일 때)", row)
        self.s_link = self._check("link", s, lambda on: run_bg(hub.apply_remote)); form.addRow("다른 기기의 명령 받기 (본체일 때)", self.s_link)
        self.s_screen = self._check("remote_screen", s); form.addRow("연결된 기기에 이 화면 보여 주기", self.s_screen)
        row = QHBoxLayout(); self.s_awake = self._check("keep_awake", s, lambda on: self._keep_awake())
        fw = QPushButton("방화벽 열기 (Tailscale)"); fw.setToolTip("Tailscale 기기(100.x.x.x)에서 오는 연결만 8765 포트로 받도록 Windows 방화벽 규칙을 만듭니다 (관리자 확인 창이 뜹니다)")
        fw.clicked.connect(self._firewall); row.addWidget(self.s_awake); row.addWidget(QLabel("켜져 있는 동안 PC가 저절로 잠들지 않게")); row.addStretch(); row.addWidget(fw)
        form.addRow("어디서든 명령 받기", row)
        self.s_link_info = QLabel(""); self.s_link_info.setObjectName("dim"); self.s_link_info.setWordWrap(True); self.s_link_info.setTextInteractionFlags(Qt.TextSelectableByMouse); form.addRow("", self.s_link_info)
        row = QHBoxLayout(); self.s_tg = QLineEdit(); self.s_tg.setEchoMode(QLineEdit.Password); self.s_tg.setPlaceholderText("저장됨 — 바꾸려면 새 토큰 입력" if s["telegram_token"] else "BotFather에서 받은 봇 토큰")
        tb = QPushButton("연결"); tb.clicked.connect(self._tg_save); tx = QPushButton("해제"); tx.clicked.connect(self._tg_clear)
        row.addWidget(self.s_tg, 1); row.addWidget(tb); row.addWidget(tx); form.addRow("텔레그램 봇", row)
        self.s_tgv = self._check("telegram_verbose", s); form.addRow("텔레그램으로 중간 보고도 받기", self.s_tgv)
        self.s_tg_info = QLabel(""); self.s_tg_info.setObjectName("dim"); self.s_tg_info.setWordWrap(True); self.s_tg_info.setTextInteractionFlags(Qt.TextSelectableByMouse); form.addRow("", self.s_tg_info)
        row = QHBoxLayout(); self.s_remote = QCheckBox("켜기"); self.s_remote.setChecked(s["remote"]); self.s_rid = QLineEdit(s["remote_id"]); self.s_rid.setPlaceholderText("연동 아이디 (6~30자, 선택)")
        self.s_remote.toggled.connect(self._remote_apply); self.s_rid.editingFinished.connect(self._remote_apply)
        row.addWidget(self.s_remote); row.addWidget(self.s_rid, 1); form.addRow("인터넷 연동 (밖에서 접속)", row)
        self.s_remote_info = QLabel(""); self.s_remote_info.setObjectName("dim"); self.s_remote_info.setWordWrap(True); self.s_remote_info.setTextInteractionFlags(Qt.TextSelectableByMouse); form.addRow("", self.s_remote_info)
        l = QLabel("자동 업데이트"); l.setObjectName("dim"); form.addRow(l)
        row = QHBoxLayout(); self.s_repo = QLineEdit(s["update_repo"]); self.s_repo.setPlaceholderText("GitHub 저장소 (예: 내아이디/fairy)")
        self.s_repo.editingFinished.connect(lambda: self._set("update_repo", self.s_repo.text().strip()))
        ub = QPushButton("지금 확인"); ub.clicked.connect(lambda: run_bg(lambda: (updater.check(), self.b.refreshed.emit(self._collect()))))
        row.addWidget(self.s_repo, 1); row.addWidget(ub); form.addRow(f"업데이트 저장소 (현재 v{__version__})", row)
        self.s_auto = self._check("auto_update", s); form.addRow("새 버전 자동으로 받기", self.s_auto)
        self.s_upd_info = QLabel(""); self.s_upd_info.setObjectName("dim"); self.s_upd_info.setWordWrap(True); form.addRow("", self.s_upd_info)
        row = QHBoxLayout(); self.s_know = QLineEdit(str(office.KNOW)); self.s_know.setReadOnly(True)
        kb = QPushButton("변경"); kb.clicked.connect(self._pick_know); ko = QPushButton("열기"); ko.clicked.connect(lambda: store.open_url(QUrl.fromLocalFile(str(office.KNOW)).toString()))
        row.addWidget(self.s_know, 1); row.addWidget(kb); row.addWidget(ko); form.addRow("누적 지식 폴더", row)
        l = QLabel("프로그램 등록 — 여기 등록한 것만 실행됩니다  (더블클릭: 삭제)"); l.setObjectName("dim"); form.addRow(l)
        self.apps = QListWidget(); self.apps.setMaximumHeight(130); self.apps.itemDoubleClicked.connect(lambda it: self._act("remove_app", {"name": it.data(Qt.UserRole)})); form.addRow(self.apps)
        row = QHBoxLayout(); self.app_name = QLineEdit(); self.app_name.setPlaceholderText("부를 이름"); self.app_cmd = QLineEdit(); self.app_cmd.setPlaceholderText("실행 파일 경로 또는 명령")
        br = QPushButton("찾아보기"); br.clicked.connect(self._browse); ad = QPushButton("등록"); ad.clicked.connect(self._add_app)
        row.addWidget(self.app_name, 2); row.addWidget(self.app_cmd, 4); row.addWidget(br); row.addWidget(ad); form.addRow(row)
        self.s_info = QLabel(""); self.s_info.setObjectName("dim"); self.s_info.setWordWrap(True); self.s_info.setTextInteractionFlags(Qt.TextSelectableByMouse); form.addRow(self.s_info)
        sc.setWidget(sw); self.tabs.addTab(sc, "설정")

    def _build_office(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 10, 0, 0); v.setSpacing(8)
        crow = QHBoxLayout(); self.o_company = QComboBox(); self.o_company.activated.connect(lambda: office.switch(self.o_company.currentData()))
        nc = QPushButton("새 회사"); nc.setObjectName("chip"); nc.clicked.connect(self._new_company)
        dc = QPushButton("회사 닫기"); dc.setObjectName("chip"); dc.clicked.connect(self._close_company)
        crow.addWidget(self.o_company, 1); crow.addWidget(nc); crow.addWidget(dc); v.addLayout(crow)
        card = QFrame(); card.setObjectName("card"); cv = QVBoxLayout(card); cv.setContentsMargins(14, 10, 14, 10); cv.setSpacing(6)
        top = QHBoxLayout(); self.o_title = QLabel(""); self.o_title.setObjectName("big"); self.o_sub = QLabel(""); self.o_sub.setObjectName("dim")
        top.addWidget(self.o_title); top.addStretch(); top.addWidget(self.o_sub); cv.addLayout(top)
        self.o_bar = QProgressBar(); self.o_bar.setTextVisible(False); self.o_bar.setRange(0, 1000); cv.addWidget(self.o_bar)
        self.o_ceo = QLabel(""); self.o_ceo.setObjectName("dim"); cv.addWidget(self.o_ceo); v.addWidget(card)
        self.o_staff = QListWidget(); self.o_staff.setFlow(QListWidget.LeftToRight); self.o_staff.setWrapping(True); self.o_staff.setResizeMode(QListWidget.Adjust)
        self.o_staff.setIconSize(QPixmap(40, 40).size()); self.o_staff.setMaximumHeight(124); self.o_staff.setContextMenuPolicy(Qt.CustomContextMenu)
        self.o_staff.customContextMenuRequested.connect(self._staff_menu); v.addWidget(self.o_staff)
        row = QHBoxLayout(); self.o_input = QLineEdit(); self.o_input.setPlaceholderText("업무 지시 (예: 경쟁 서비스 3곳 조사해서 비교표 만들어) — Enter")
        self.o_input.returnPressed.connect(self._order); self.o_folder = QPushButton("작업 폴더"); self.o_folder.setToolTip("비우면 FairyOffice 폴더 안에 업무별 폴더를 만듭니다")
        self.o_folder.clicked.connect(self._pick_folder); self.o_dir = ""; self.o_folder.setVisible(not remote.is_satellite())   # 이 PC의 폴더는 본체에서 의미가 없다
        go = QPushButton("지시"); go.setObjectName("primary"); go.clicked.connect(self._order)
        self.o_meet = QCheckBox("회의"); self.o_meet.setToolTip("직원들이 먼저 회의로 의견을 낸 뒤 CEO가 나눠 맡깁니다")
        self.o_who = QComboBox(); self.o_who.setToolTip("담당 직원 (자동 = CEO가 배분)")
        row.addWidget(self.o_input, 1); row.addWidget(self.o_who); row.addWidget(self.o_meet); row.addWidget(self.o_folder); row.addWidget(go); v.addLayout(row)
        self.o_jobs = QListWidget(); self.o_jobs.currentItemChanged.connect(lambda *_: self._show_job()); v.addWidget(self.o_jobs, 2)
        self.o_detail = QTextBrowser(); self.o_detail.setOpenLinks(False); v.addWidget(self.o_detail, 3)
        row = QHBoxLayout(); self.o_answer = QLineEdit(); self.o_answer.setPlaceholderText("확인 요청에 대한 답변 — Enter"); self.o_answer.returnPressed.connect(self._answer)
        self.o_stop = QPushButton("중단"); self.o_stop.clicked.connect(lambda: self._job_do(office.cancel))
        self.o_retry = QPushButton("다시 시도"); self.o_retry.clicked.connect(lambda: self._job_do(office.retry))
        hire = QPushButton("직원 채용"); hire.clicked.connect(self._hire)
        row.addWidget(self.o_answer, 1); row.addWidget(self.o_stop); row.addWidget(self.o_retry); row.addWidget(hire); v.addLayout(row)
        self.tabs.addTab(w, "오피스")

    # ── 연결된 앱: 켜고, 화면을 보며 직접 조종 ──
    def _build_apps(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 10, 0, 0); v.setSpacing(8)
        l = QLabel("연결된 앱 — Fairy가 켜고, 화면을 보면서 마우스·키보드로 직접 작업합니다"); l.setObjectName("dim"); l.setWordWrap(True); v.addWidget(l)
        self.a_list = QListWidget(); self.a_list.currentItemChanged.connect(lambda *_: self._app_sel()); v.addWidget(self.a_list, 3)
        row = QHBoxLayout()
        for text, fn in (("바탕화면에서 찾기", self._app_desktop), ("파일로 연결", lambda: self._app_pick(False)), ("폴더로 연결", lambda: self._app_pick(True))):
            b = QPushButton(text); b.clicked.connect(fn); row.addWidget(b); b.setVisible(not remote.is_satellite())   # 앱 연결은 본체에서만
        if remote.is_satellite():
            l2 = QLabel("본체(노트북)에 연결된 앱입니다. 여기서 시키면 본체가 켜고 조종합니다. 새 앱 연결은 본체에서 해 주십시오.")
            l2.setObjectName("dim"); l2.setWordWrap(True); row.addWidget(l2)
        v.addLayout(row)
        row = QHBoxLayout(); self.a_run = QPushButton("켜기"); self.a_run.clicked.connect(lambda: self._app_do("launch_app"))
        self.a_win = QLineEdit(); self.a_win.setPlaceholderText("창 제목에 들어가는 말 (비우면 앱 이름)"); self.a_win.editingFinished.connect(self._app_window)
        self.a_del = QPushButton("연결 해제"); self.a_del.clicked.connect(lambda: self._app_do("remove_app"))
        row.addWidget(self.a_run); row.addWidget(self.a_win, 1); row.addWidget(self.a_del); v.addLayout(row)
        row = QHBoxLayout(); self.a_task = QLineEdit(); self.a_task.setPlaceholderText("이 앱에서 시킬 작업 — Enter (예: 새 프로젝트를 만들고 이름을 test로 저장)")
        self.a_task.returnPressed.connect(self._app_task); go = QPushButton("조종 시작"); go.setObjectName("primary"); go.clicked.connect(self._app_task)
        self.a_stop = QPushButton("조종 중지"); self.a_stop.clicked.connect(pilot.stop)
        row.addWidget(self.a_task, 1); row.addWidget(go); row.addWidget(self.a_stop); v.addLayout(row)
        self.a_log = QListWidget(); v.addWidget(self.a_log, 3)
        l = QLabel("멈추기: '조종 중지' 버튼 · \"조종 중지\"라고 말하기 · 마우스를 화면 왼쪽 위 구석으로 밀기. 대상 앱 창이 맨 앞일 때만 움직입니다."); l.setObjectName("dim"); l.setWordWrap(True); v.addWidget(l)
        self.tabs.addTab(w, "앱")
        self.b.pilot.connect(self._on_pilot); pilot.listeners.append(self.b.pilot.emit)
        self.b.apps.connect(self._render_apps)
        self.app_timer = QTimer(self); self.app_timer.timeout.connect(self._poll_apps); self.app_timer.start(3000); self._poll_apps()

    def _poll_apps(self):
        run_bg(lambda: self.b.apps.emit([(n, a, pilot.is_running(n, t)) for t in [pilot.windows()] for n, a in store.apps().items()]))

    def _render_apps(self, rows):
        cur = self.a_list.currentItem().data(Qt.UserRole) if self.a_list.currentItem() else None
        self.a_list.blockSignals(True); self.a_list.clear()
        for name, a, on in rows:
            doing = pilot.live.get(name)
            it = QListWidgetItem(f"{'●' if on else '○'}  {name}   ·   {'조종 중 — ' + doing if doing else '실행 중' if on else '꺼짐'}\n     {a['cmd']}")
            it.setForeground(QColor("#7dffb0" if doing else "#eaf1ff" if on else "#9db4ea")); it.setData(Qt.UserRole, name); self.a_list.addItem(it)
            if name == cur:
                self.a_list.setCurrentItem(it)
        if not rows:
            self.a_list.addItem("아직 연결된 앱이 없습니다. '바탕화면에서 찾기'로 직접 만든 프로그램을 연결해 보세요")
        elif not self.a_list.currentItem():
            self.a_list.setCurrentRow(0)
        self.a_list.blockSignals(False)
        if not self.a_win.hasFocus():
            self._app_sel()

    def _app_name(self):
        it = self.a_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _app_sel(self):
        n = self._app_name()
        self.a_win.setText(store.apps().get(n, {}).get("window", "") if n else "")

    def _app_window(self):
        n = self._app_name()
        if n:
            with config.LOCK:
                a = store.apps(); a[n]["window"] = self.a_win.text().strip(); config.save_json("apps.json", a)

    def _app_connect(self, name, path):
        store.register_app(name, path); self.brain.reload_timer.start(); self._poll_apps(); self.refresh()
        self.add_msg("fairy", f"'{name}'을(를) 연결했습니다. \"{name}에서 ○○ 해줘\"라고 하시면 직접 열어 작업하겠습니다.", "앱")

    def _app_desktop(self):
        from PySide6.QtWidgets import QInputDialog
        items = store.desktop_items()
        if not items:
            return self.a_log.addItem("바탕화면에서 연결할 프로그램을 찾지 못했습니다. '파일로 연결'을 써 주세요")
        labels = [f"{i['name']}   ({i['kind']})" for i in items]
        pick, ok = QInputDialog.getItem(self, "바탕화면에서 찾기", "연결할 프로그램:", labels, 0, False)
        if ok:
            i = items[labels.index(pick)]; self._app_connect(i["name"], i["path"])

    def _app_pick(self, folder):
        p = QFileDialog.getExistingDirectory(self, "프로그램 폴더") if folder else QFileDialog.getOpenFileName(self, "실행 파일 또는 바로가기")[0]
        if p:
            self._app_connect(os.path.splitext(os.path.basename(p.rstrip("/\\")))[0], os.path.normpath(p))

    def _app_do(self, action):
        n = self._app_name()
        if n:
            run_bg(lambda: (actions.execute(action, {"name": n}), self._poll_apps(), self.refresh(), self.brain.reload_timer.start()))

    def _app_task(self):
        n, t = self._app_name(), self.a_task.text().strip()
        if n and t:
            self.a_task.clear(); r = actions.execute("app_task", {"name": n, "task": t}); self.a_log.addItem(r["say"]); self.a_log.scrollToBottom()

    def _on_pilot(self, kind, d):
        if kind == "step":
            self.a_log.addItem(f"{d['n']}.  {d['say']}"); self.a_log.scrollToBottom(); self.set_status(f"{d['app']} 조종 중")
        else:
            self.a_log.addItem(("✓ " if d["ok"] else "■ ") + d["say"]); self.a_log.scrollToBottom()
            self.add_msg("fairy", d["say"], "앱 조종"); self.mini.say(d["say"]); hub.notify(d["say"])
            if not self.busy:
                self.speak(d["say"])
        self._poll_apps()

    def _render_office(self):
        try:
            o = office.summary()
        except Exception as e:                            # 보조 PC에서 본체가 꺼져 있으면: 화면은 그대로 두고 다음 신호 때 다시
            self.o_sub.setText(f"본체에 연결하지 못했습니다 — {str(e)[:60]}") if hasattr(self, "o_sub") else None
            if not hasattr(self, "o_state"):
                self.o_state = {"staff": [], "jobs": [], "companies": []}
            QTimer.singleShot(5000, self.office_timer.start)
            return
        self.o_state = o
        self.o_title.setText(f"Lv.{o['level']}  {o['title']}")
        self.o_sub.setText(f"완수 {o['done']}건 · 누적 지식 {o['lessons']}건 · 직원 {len(o['staff'])}/{o['slots']}명")
        self.o_company.blockSignals(True); self.o_company.clear()
        for c in o["companies"]:
            self.o_company.addItem(f"{c['name']}  ·  Lv.{c['level']}" + (f"  ·  {c['project']}" if c["project"] else "") + (f"  ·  남은 업무 {c['open']}" if c["open"] else ""), c["id"])
        self.o_company.setCurrentIndex(max(0, self.o_company.findData(o["company"]["id"]))); self.o_company.blockSignals(False)
        who = self.o_who.currentData(); self.o_who.clear(); self.o_who.addItem("자동", "")
        for x in o["staff"]:
            self.o_who.addItem(x["name"], x["name"])
        self.o_who.setCurrentIndex(max(0, self.o_who.findData(who)))
        self.o_bar.setValue(round(o["progress"] * 1000))
        ceo = office.live.get("ceo", "")
        lim = f"   ·   ⏳ Claude 한도 대기 — {datetime.fromtimestamp(o['limit_until']):%H:%M}에 자동 재개" if o["limit_until"] else ""
        self.o_ceo.setText(f"CEO Fairy (Lv.{o['ceo_level']}) — {ceo or '대기 중'}" + (f"   ·   다음 레벨까지 경험치 {o['next'] - o['xp']}" if o["next"] else "   ·   최고 레벨") + lim)
        self.o_staff.clear()
        for x in o["staff"]:
            doing = x["live"] or f"대기 중 · 완수 {x['done']}건" + (f" · 사용 {x['share']}%" if x["share"] else "")
            it = QListWidgetItem(staff_icon(x["tint"], bool(x["live"])), f"{x['name']} · {x['role']} Lv.{x['level']}\n{doing[:30]}")
            it.setData(Qt.UserRole, x["id"])
            it.setToolTip(x["desc"] + ("\n장착한 기능: " + ", ".join(m["name"] for m in x["skills"]) if x.get("skills") else "\n장착한 기능 없음 (우클릭 → 기능 다시 찾기)"))
            self.o_staff.addItem(it)
        cur = self.o_jobs.currentItem().data(Qt.UserRole) if self.o_jobs.currentItem() else None
        self.o_jobs.blockSignals(True); self.o_jobs.clear()
        order = list(JOB_KO)
        for j in sorted(o["jobs"], key=lambda j: (order.index(j["status"]), j["created"]), reverse=False):
            name, col = JOB_KO[j["status"]]
            who = " → ".join(dict.fromkeys(st["name"] for st in j["steps"]))
            it = QListWidgetItem(f"[{name}]  {j['title']}" + (f"   · {who}" if who else "")); it.setForeground(QColor(col)); it.setData(Qt.UserRole, j["id"])
            self.o_jobs.addItem(it)
            if j["id"] == cur:
                self.o_jobs.setCurrentItem(it)
        if not o["jobs"]:
            self.o_jobs.addItem('아직 업무가 없습니다. 위에 지시를 적거나 "○○를 팀에 맡겨"라고 말해 보세요')
        elif not self.o_jobs.currentItem():
            self.o_jobs.setCurrentRow(0)
        self.o_jobs.blockSignals(False); self._show_job()

    def _cur_job(self):
        it = self.o_jobs.currentItem(); jid = it.data(Qt.UserRole) if it else None
        return next((j for j in self.o_state["jobs"] if j["id"] == jid), None)

    def _show_job(self):
        j = self._cur_job()
        self.o_answer.setVisible(bool(j and j["status"] == "waiting"))
        self.o_stop.setVisible(bool(j and j["status"] in ("queued", "running", "waiting", "review")))
        self.o_retry.setVisible(bool(j and j["status"] in ("failed", "stopped")))
        if not j:
            return self.o_detail.setMarkdown("")
        esc = lambda t: str(t).replace("<", "&lt;")
        md = f"### {esc(j['title'])}\n"
        if j["question"]:
            md += f"\n**확인 필요** — {esc(j['question'])}\n"
        if j["result"]:
            md += f"\n**종합 보고** — {esc(j['result'])}\n"
        if j["steps"]:
            md += "\n" + "\n".join(f"{i + 1}. **{st['name']}** — {esc(st['title'])} {'✓' if st['status'] == 'done' else ''}" for i, st in enumerate(j["steps"])) + "\n"
        md += "\n---\n" + "\n\n".join(f"`{r['at']}` **{r['who']}**  {esc(r['text'])}" for r in reversed(j["reports"]))
        pos = self.o_detail.verticalScrollBar().value(); self.o_detail.setMarkdown(md); self.o_detail.verticalScrollBar().setValue(pos)

    def _on_office(self, kind, d):
        self.office_timer.start()
        if kind == "skill":
            self.brain.say("기능 장착: " + ", ".join(d["names"]), "#c9a6ff")
        if kind in ("done", "ask") and d.get("text"):
            self.add_msg("fairy", d["text"], "오피스", "nudge" if kind == "ask" else ""); self.mini.say(d["text"])
            if not self.busy:
                self.set_eye("alert" if kind == "ask" else "speaking"); self.speak(d["text"])

    def _order(self):
        t = self.o_input.text().strip()
        if t:
            self.o_input.clear(); office.order(t, t, self.o_dir, meeting=self.o_meet.isChecked(), staff=self.o_who.currentData() or "")
            self.o_meet.setChecked(False)

    def _answer(self):
        j = self._cur_job(); t = self.o_answer.text().strip()
        if j and t:
            self.o_answer.clear(); office.answer(j["id"], t)

    def _job_do(self, fn):
        j = self._cur_job()
        if j:
            fn(j["id"]); self.office_timer.start()

    def _pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, "직원이 작업할 폴더")
        self.o_dir = d; self.o_folder.setText("폴더: " + os.path.basename(d) if d else "작업 폴더")

    def _pick_know(self):
        d = QFileDialog.getExistingDirectory(self, "누적 지식을 저장할 폴더")
        if d:
            config.update_settings({"knowledge_dir": d}); self.s_know.setText(d + "   (다음 실행부터 적용)")

    def _hire(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "직원 채용", "이름:")
        if not ok or not name.strip():
            return
        role, ok = QInputDialog.getText(self, "직원 채용", "역할 (예: 마케터, 번역가, 데이터 분석가):")
        if not ok:
            return
        desc, _ = QInputDialog.getText(self, "직원 채용", "맡길 분야를 한 줄로:")
        ok, msg = office.hire(name, role or "담당자", desc)
        from PySide6.QtWidgets import QMessageBox
        (QMessageBox.information if ok else QMessageBox.warning)(self, "직원 채용", msg)        # 결과를 오피스 화면에서 바로 알린다
        self.add_msg("fairy", msg, "오피스"); self._render_office()

    def _new_company(self):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "새 회사", "회사 이름:")
        if not ok or not name.strip():
            return
        items = ["직접 구성 (기본 3인)"] + [f"{t['emoji']} {t['title']} — {t['desc']}" for t in skills.TEAMS]
        pick, ok = QInputDialog.getItem(self, "새 회사", "어떤 일을 하는 회사입니까? (팀이 그에 맞게 꾸려집니다)", items, 0, False)
        if not ok:
            return
        i = items.index(pick)
        ok, msg = office.add_company(name, skills.TEAMS[i - 1]["id"] if i else "")
        self.add_msg("fairy", msg, "오피스"); self.office_timer.start()

    def _close_company(self):
        from PySide6.QtWidgets import QMessageBox
        c = self.o_state["company"]
        if QMessageBox.question(self, "회사 닫기", f"'{c['name']}' 회사와 그 직원·업무 목록을 지웁니다. 쌓인 지식 폴더는 남습니다. 계속할까요?") == QMessageBox.Yes:
            ok, msg = office.remove_company(c["id"]); self.add_msg("fairy", msg, "오피스"); self.office_timer.start()

    def _staff_menu(self, pos):
        it = self.o_staff.itemAt(pos)
        if not it:
            return
        m = QMenu(self); e = m.addAction("기능 다시 찾기"); a = m.addAction("내보내기 (해고)")
        got = m.exec(self.o_staff.mapToGlobal(pos))
        if got == e:
            office.equip(it.data(Qt.UserRole))
        elif got == a:
            if not office.fire(it.data(Qt.UserRole)):
                self.add_msg("fairy", "작업 중인 직원은 내보낼 수 없습니다.", "오피스")

    def _open_node(self, m: dict):
        """뇌 화면에서 노드를 누르면 그 지식을 연다."""
        if m["kind"] == "job":
            return self.tabs.setCurrentIndex(3)
        if not m["path"]:
            return
        try:
            text = open(m["path"], encoding="utf-8").read()
        except OSError:
            return
        if m["id"].startswith("n:"):
            return self.open_note(m["label"])
        self._show_md(text); self.tabs.setCurrentIndex(2)

    def _role_changed(self):
        config.update_settings({"role": self.s_role.currentData(), "main_url": self.s_main.text().strip(), "main_key": self.s_mkey.text().strip()})
        self.s_link_info.setText("역할을 바꿨습니다. Fairy를 다시 켜면 적용됩니다.")

    def _main_test(self):
        config.update_settings({"main_url": self.s_main.text().strip(), "main_key": self.s_mkey.text().strip()})

        def job():
            try:
                st = remote.call("/api/state", timeout=15); msg = f"본체에 연결됐습니다 ({remote.base(True)}). 역할을 '보조 기기'로 두고 Fairy를 다시 켜면 됩니다."
            except RuntimeError as e:
                msg = str(e)
            self.b.error.emit(msg)
        run_bg(job)

    def _tg_save(self):
        t = self.s_tg.text().strip()
        if re.fullmatch(r"\d+:[\w-]{20,}", t):
            config.update_settings({"telegram_token": t, "telegram_chat": ""}); self.s_tg.clear(); self.s_tg.setPlaceholderText("저장됨 — 바꾸려면 새 토큰 입력")
            telegram.start(); QTimer.singleShot(2500, self.refresh)
        else:
            self.s_tg_info.setText("토큰 형식이 올바르지 않습니다 (예: 123456:ABC-…)")

    def _tg_clear(self):
        config.update_settings({"telegram_token": "", "telegram_chat": ""}); telegram.stop(); self.s_tg.setPlaceholderText("BotFather에서 받은 봇 토큰"); self.refresh()

    def _remote_apply(self, *_):
        rid = self.s_rid.text().strip()
        cur = config.settings()
        if (self.s_remote.isChecked(), rid) == (cur["remote"], cur["remote_id"]):
            return
        config.update_settings({"remote": self.s_remote.isChecked(), "remote_id": rid})
        run_bg(hub.apply_remote); self.refresh()

    def _check(self, key, s, extra=None):
        c = QCheckBox(); c.setChecked(bool(s[key]))
        c.toggled.connect(lambda on: (self._set(key, on), extra(on) if extra else None))
        return c

    def _spin(self, key, s, lo, hi, suffix):
        sp = QSpinBox(); sp.setRange(lo, hi); sp.setSuffix(" " + suffix); sp.setValue(int(s[key]))
        sp.editingFinished.connect(lambda: self._set(key, sp.value()))
        return sp

    def _set(self, key, value):
        config.update_settings({key: value}); self.refresh()

    def _build_tray(self):
        self.menu = QMenu()
        for text, fn in (("Fairy 열기", lambda: self.set_mini(False)), ("눈만 남기기", lambda: self.set_mini(True)), ("전체화면", lambda: (self.set_mini(False), self.toggle_fullscreen(True))),
                         ("말하기", self.toggle_mic), ("마이크 설정", lambda: (self.set_mini(False), self.open_mic_settings()))):
            a = QAction(text, self); a.triggered.connect(fn); self.menu.addAction(a)
        self.menu.addSeparator()
        q = QAction("종료", self); q.triggered.connect(self.quit); self.menu.addAction(q)
        self.tray = QSystemTrayIcon(eye_icon(), self); self.tray.setToolTip("Fairy"); self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.set_mini(False) if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    # ── 레이아웃: 창 비율과 상황에 따라 눈이 무대(hero) ↔ 구석(dock)으로 움직인다 ──
    def _wide(self):
        return self.width() >= 860 and self.width() > self.height() * 1.05

    def _want_dock(self):
        tab = self.tabs.currentIndex()
        return False if self._wide() else (tab != 0 or self.msg_count >= 3)

    def _retarget(self):
        target = 1.0 if self._want_dock() else 0.0
        if abs(target - self.dock_t) < .001 and self.anim.state() != QVariantAnimation.Running:
            return
        self.anim.stop(); self.anim.setStartValue(self.dock_t); self.anim.setEndValue(target); self.anim.start()

    def _set_dock(self, t):
        self.dock_t = float(t); self._layout()

    def _layout(self):
        w, h, t, m = self.width(), self.height(), self.dock_t, 18
        wide = self._wide()
        if self.tabs.isTabVisible(4) == wide:                # 넓은 창에서는 왼쪽 무대가 곧 뇌 화면이라 '뇌' 탭이 필요 없다
            if wide and self.tabs.currentIndex() == 4:
                self.tabs.setCurrentIndex(0)
            self.tabs.setTabVisible(4, not wide); self.mini_btn.setVisible(wide); self.fs_btn.setVisible(wide);   # 좁은 창은 F11 self.head.setContentsMargins(0, 0, 0 if wide else 48, 0)
            self.tabs.tabBar().setStyleSheet("" if wide else "QTabBar::tab { padding: 9px 10px; }")
        if wide:
            side = min(h * .20, w * .12)                      # 눈은 뇌의 중심(=CEO Fairy)에 자리 잡는다
            self.eye.pad = .55; self.eye.place(QRectF(w * .26 - side / 2, h * .5 - side / 2, side, side))
            self.panel.setGeometry(QRectF(w * .52, m, w * .48 - m - 6, h - 2 * m).toRect())
            self.brain.setGeometry(0, 0, round(w * .52), h); self.brain.hide_core = True; self.brain.core_px = side / 2; self.brain.compact = False
            self.brain.show(); self.brain.lower()
            gap = 0
        else:
            side = min(w * .62, h * .34, 300)
            hero_eye = QRectF((w - side) / 2, 44, side, side)
            dock_eye = QRectF(w - 40 - m, 8, 40, 40)             # 접히면 머리줄 오른쪽 끝으로
            lerp = lambda a, b: QRect(*(round(getattr(a, f)() + (getattr(b, f)() - getattr(a, f)()) * t) for f in ("x", "y", "width", "height")))
            self.eye.pad = .3 * (1 - t); self.eye.place(lerp(hero_eye, dock_eye))
            self.panel.setGeometry(m, 0, w - 2 * m, h - m)
            gap = round((hero_eye.bottom() - 26) * (1 - t))     # 패널의 탭 영역이 눈 아래로 내려가도록 위 여백을 준다
            if self.tabs.currentIndex() == 4:
                top = 96 + gap
                self.brain.setGeometry(0, top, w, h - top); self.brain.hide_core = False; self.brain.compact = False; self.brain.show(); self.brain.raise_()
            elif t < .98:                                         # 눈이 크게 떠 있으면 그 주변에 뇌 지도 (휴대폰 화면과 같게)
                c = hero_eye.center(); bs = round(min(w * 1.15, side * 2.5))
                self.brain.setGeometry(round(c.x() - bs / 2), round(c.y() - bs / 2), bs, bs)
                self.brain.hide_core = True; self.brain.core_px = side / 2; self.brain.compact = True
                self.brain.show(); self.brain.lower()
            else:
                self.brain.hide()
        self.panel.layout().setContentsMargins(0, m, 0, 0)
        self.panel.layout().setSpacing(8)
        self.eye_gap.setFixedHeight(max(0, gap))
        self.eye.raise_()
        self.update()

    def resizeEvent(self, _):
        self.dock_t = 1.0 if self._want_dock() else 0.0
        self._layout()
        for lab in self.scroll.widget().findChildren(QLabel):
            if lab.property("natural"):
                self._fit_msg(lab)

    def paintEvent(self, _):
        p = QPainter(self)
        c = self.eye.geometry().center()
        g = QRadialGradient(c, max(self.width(), self.height()) * .75)
        g.setColorAt(0, QColor("#1c5fe0")); g.setColorAt(.45, QColor("#0a2a86")); g.setColorAt(1, QColor("#040f33"))
        p.fillRect(self.rect(), QBrush(g))
        p.setPen(QColor(0, 12, 60, 48))
        for y in range(0, self.height(), 3):
            p.drawLine(0, y, self.width(), y)

    # ── 대화 ──
    def set_status(self, text):
        self.status.setText(text)

    def set_eye(self, mode):
        self.eye.set_mode(mode); self.mini.eye.set_mode(mode)

    def add_msg(self, who, text, meta="", kind=""):
        lab = QLabel(); lab.setObjectName(kind or who); lab.setWordWrap(True); lab.setTextFormat(Qt.RichText)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
        lab.setText(esc + (f'<br><span style="color:#9db4ea;font-size:11px">{meta}</span>' if meta else ""))
        widest = max(lab.fontMetrics().horizontalAdvance(line) for line in (text.split("\n") + [meta]))
        lab.setProperty("natural", widest + 34); self._fit_msg(lab)
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        (row.addStretch(), row.addWidget(lab)) if who == "me" else (row.addWidget(lab), row.addStretch())
        self.log.addLayout(row); self.msg_count += 1
        QTimer.singleShot(40, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))
        self._retarget()

    def _fit_msg(self, lab):
        """말풍선 폭: 창 폭에 맞춘다 (창을 줄이면 같이 줄어 옆으로 넘치지 않는다)."""
        maxw = max(200, int(self.panel.width() * .78))
        lab.setFixedWidth(min(maxw, int(lab.property("natural") or maxw)))

    def send(self, text):
        text = text.strip()
        if not text or self.busy:
            return
        self.busy = True; self.input.clear(); self.stop_speaking()
        self.add_msg("me", text); self.set_eye("thinking"); self.set_status("생각 중")
        run_bg(lambda: self.b.reply.emit(self._handle_logged(text)))

    def _handle_logged(self, text):
        r = self._safe_handle(text)
        if not remote.is_satellite():                  # 본체에서 한 대화도 휴대폰·보조 PC에 바로 보인다
            try:
                from . import server
                server.record_chat("본체", text, r)
            except Exception as e:
                print("[chat]", e)
        return r

    @staticmethod
    def _safe_handle(text):
        try:
            if remote.is_satellite():                  # 보조 기기: 말은 여기서 듣고, 실행은 본체에서
                return remote.command(text)
            return core.handle(text)
        except Exception as e:
            return {"say": f"처리 중 오류가 발생했습니다: {e}", "source": "local", "executed": []}

    def _on_reply(self, r):
        self.busy = False
        acts = ", ".join(x["action"] for x in r.get("executed", []))
        self.add_msg("fairy", r["say"], SRC.get(r.get("source"), "") + (" · " + acts if acts else ""))
        self.mini.say(r["say"])
        if r.get("show_note"):
            self.open_note(r["show_note"], switch=self._wide() and not self.mini.isVisible())
        self.refresh(); self.speak(r["say"])

    def idle(self):
        if self.busy or self._playing or self.listener.oneshot:
            return
        self.set_eye("idle"); self.set_status('"페어리"라고 불러 주세요' if self.listener.wake else "대기 중")
        self.mic.setProperty("on", False); self.mic.style().polish(self.mic)

    # ── 음성 ──
    def toggle_mic(self):
        if self._playing:
            self.stop_speaking()
        if self.listener.oneshot:
            return
        self.listener.muted = False
        self.set_eye("listening"); self.set_status("듣는 중")
        self.mic.setProperty("on", True); self.mic.style().polish(self.mic)
        self.listener.listen_once()

    def _on_heard(self, text, oneshot):
        self.mic.setProperty("on", False); self.mic.style().polish(self.mic)
        if text:
            self.send(text)
        elif self.listener.oneshot:              # 이름만 불렸다 → 이어서 듣는 중
            self.set_eye("listening"); self.set_status("듣는 중")
        else:
            self.idle()

    def speak(self, text):
        if not config.settings()["tts"] or not text:
            self.idle(); return
        if self._playing:
            self.queue.append(text); return
        self._playing = "…"; self.listener.muted = True
        run_bg(lambda: self.b.audio.emit(voice.synthesize(text) or "", text))

    def _on_audio(self, path, text):
        if self._playing != "…":                 # 그 사이에 중단됨
            self._cleanup(path); return
        self.set_eye("speaking"); self.set_status("말하는 중")
        self._env, self._voice_t0 = [], time.perf_counter(); self.voice_timer.start()
        if path:
            self._playing = path
            self._read_envelope(path)
            self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()
        else:                                     # 온라인 음성 실패 → OS 기본 음성
            self._playing = "offline"
            run_bg(lambda: (voice.speak_offline(text), self.b.spoken.emit()))

    ENV_MS = 25

    def _read_envelope(self, path):
        """음성 파일을 풀어 25ms마다의 소리 크기를 미리 구한다 → 재생 위치에 맞춰 음파가 실제 목소리대로 출렁인다."""
        try:
            from PySide6.QtMultimedia import QAudioDecoder, QAudioFormat
        except ImportError:
            return
        dec = QAudioDecoder(self); fmt = QAudioFormat(); fmt.setSampleRate(16000); fmt.setChannelCount(1); fmt.setSampleFormat(QAudioFormat.Int16)
        dec.setAudioFormat(fmt); dec.setSource(QUrl.fromLocalFile(path))
        raw = bytearray(); env = self._env

        def take():
            while dec.bufferAvailable():
                b = dec.read()
                raw.extend(bytes(b.constData()) if hasattr(b, "constData") else b.data())
                step = 16000 * self.ENV_MS // 1000 * 2
                while len(raw) >= step:
                    chunk = memoryview(bytes(raw[:step])).cast("h"); del raw[:step]
                    rms = math.sqrt(sum(x * x for x in chunk[::4]) / max(1, len(chunk) // 4)) / 32768
                    env.append(min(1.0, rms / .16))         # 보통 말소리(rms≈0.05~0.2)가 고리를 넉넉히 흔들도록
        dec.bufferReady.connect(take)
        dec.start(); self._decoder = dec

    def _voice_tick(self):
        if not self._playing or self.eye.mode != "speaking":
            self.voice_timer.stop(); v = 0.0
        elif self._playing not in ("…", "offline") and self._env and self.player.position() > 0:
            i = self.player.position() // self.ENV_MS
            v = self._env[i] if i < len(self._env) else 0.0
        else:                                                                  # OS 기본 음성 등: 말 리듬을 흉내
            s = time.perf_counter() - self._voice_t0
            v = abs(math.sin(s * 9.3) * math.sin(s * 3.1 + 1)) * (.6 + .4 * abs(math.sin(s * 1.7)))
        self.eye.speak_level(v); self.mini.eye.speak_level(v)

    def _play_state(self, st):
        if st == QMediaPlayer.StoppedState and self._playing not in ("", "…", "offline"):
            self._done_speaking()

    def _done_speaking(self):
        path, self._playing = self._playing, ""
        self.player.setSource(QUrl()); self._cleanup(path)
        QTimer.singleShot(350, lambda: setattr(self.listener, "muted", bool(self._playing)))
        if self.queue:
            self.speak(self.queue.pop(0))
        else:
            self.idle()

    def stop_speaking(self):
        self.queue.clear()
        if self._playing:
            path, self._playing = self._playing, ""
            self.player.stop(); self.player.setSource(QUrl()); self._cleanup(path)
        self.listener.muted = False

    @staticmethod
    def _cleanup(path):
        if path and os.path.sep in path:
            try:
                os.remove(path)
            except OSError:
                pass

    # ── 오늘 / 설정 ──
    def refresh(self):
        run_bg(lambda: self.b.refreshed.emit(self._collect()))

    @staticmethod
    def _collect():
        now = datetime.now(); day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return {"events": store.events_between(now - timedelta(hours=1), day0 + timedelta(days=7)),
                "tasks": store.tasks() + store.done_today(), "work": store.work_state(), "usage": store.usage_today(),
                "claude": brain.backend_info(), "apps": store.apps(), "shortcuts": store.shortcuts(), "settings": config.settings()}

    def _render(self, st):
        self.state = st; w = st["work"]; now = datetime.now()
        self.work_time.setText(store.fmt_min(w["today_min"]))
        self.work_sub.setText(f"진행 중 · 이번 세션 {store.fmt_min(w['current_min'])}" if w["working"] else "쉬는 중")
        self.work_btn.setText("업무 종료" if w["working"] else "업무 시작")
        self.events.clear()
        for e in st["events"][:12]:
            it = QListWidgetItem(f"{timeparse.speak_time(store.dt(e['start']))}   {e['title']}"); it.setData(Qt.UserRole, e["id"]); self.events.addItem(it)
        if not st["events"]:
            self.events.addItem("등록된 일정이 없습니다")
        self.tasks.blockSignals(True); self.tasks.clear()
        for t in st["tasks"]:
            over = t["due"] and not t["done"] and store.dt(t["due"]) < now
            it = QListWidgetItem(t["title"] + (f"   · {timeparse.speak_time(store.dt(t['due']))}" if t["due"] else "") + ("  (기한 지남)" if over else ""))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(Qt.Checked if t["done"] else Qt.Unchecked); it.setData(Qt.UserRole, t["id"])
            if over: it.setForeground(QColor("#ffd166"))
            if t["done"]: it.setForeground(QColor("#9db4ea"))
            self.tasks.addItem(it)
        if not st["tasks"]:
            self.tasks.addItem("할 일이 없습니다")
        self.tasks.blockSignals(False)
        u, c, s = st["usage"], st["claude"], st["settings"]
        used = u["input"] + u["output"]
        mi = applogin.model_info()
        now = mi["now"] + (f" (예비, {datetime.fromtimestamp(mi['until']).strftime('%H:%M')}까지)" if mi["until"] else "")
        path = {"app": "Claude 앱 로그인 · " + now, "api": "API 키 · " + s["model"]}.get(c["active"], "Claude 미연결")
        self.usage.setText(f"{path} · 호출 {u['calls']}회 · {used:,}" + (f" / {s['daily_token_budget']:,}" if s["daily_token_budget"] else "") + f" 토큰 · 로컬 처리 {u.get('local', 0)}회")
        app = "로그인됨" if c["app"] else ("로그아웃 상태 — 터미널에서 claude auth login" if c["app_installed"] else "Claude Code 미설치")
        self.s_conn.setText(f"앱 로그인: {app} · API 키: {'있음' if c['api'] else '없음'} · 현재 사용: {({'app': '앱 로그인', 'api': 'API 키'}).get(c['active'], '없음')}")
        self.apps.clear()
        for name, a in st["apps"].items():
            it = QListWidgetItem(f"{name}   →   {a['cmd']}"); it.setData(Qt.UserRole, name); self.apps.addItem(it)
        sc = ", ".join(f"{x['phrase']}({x['uses']}회)" for x in st["shortcuts"]) or "아직 없음 — 반복되는 요청을 Claude가 발견하면 학습됩니다"
        tg = telegram.status
        self.s_tg_info.setText(("오류: " + tg["error"]) if tg["error"] else
                               (f"@{tg['bot']} 연결됨 · " + ("이 채팅과 연결되어 있습니다" if s["telegram_chat"] else f"봇에게 이렇게 보내 등록하십시오:  /start {config.access_key()}")) if s["telegram_token"]
                               else "텔레그램에서 @BotFather에게 /newbot 으로 봇을 만들고 받은 토큰을 붙여 넣으십시오")
        ts = tailnet.refresh()
        port = hub.web["port"] or s["link_port"]
        ts_text = (f"■ 어디서든 (Tailscale): 휴대폰 앱의 '본체 주소'에  {ts['ip']}:{port}" + (f"  (또는 {ts['name']}:{port})" if ts["name"] else "")
                   + f"  ·  접속 키  {config.access_key()}\n   휴대폰도 Tailscale을 켜 두면 데이터·와이파이 어디서든 이 PC에 명령할 수 있습니다.\n\n"
                   if ts["ip"] else ("■ Tailscale이 꺼져 있습니다 — 이 PC에서 Tailscale을 켜면 어디서든 접속할 주소가 여기에 나옵니다.\n\n" if tailnet.installed()
                   else "■ 어디서든 명령하려면: 이 PC와 휴대폰에 Tailscale을 설치하고 같은 계정으로 로그인하십시오 (tailscale.com).\n\n"))
        self.s_link_info.setText("보조 기기 모드 — 본체: " + (s["main_url"] or "미지정") if s["role"] == "satellite" else
                                 ts_text + (f"같은 와이파이의 다른 PC·휴대폰에서 열 주소 (접속 키 포함):\n{hub.lan_url()}\n다른 PC에 Fairy를 설치했다면 역할을 '보조 기기'로 하고 본체 주소에 {hub.lan_url(False)} , 접속 키에 {config.access_key()} 를 넣으십시오.\n안드로이드 앱: 휴대폰 브라우저에서 {hub.lan_url(False)}/fairy.apk 를 열어 설치하십시오."
                                  if hub.web["port"] else "꺼짐 — 켜면 다른 PC·휴대폰이 이 노트북에 명령할 수 있습니다"))
        t = tunnel.st
        self.s_remote_info.setText({"off": "꺼짐 — 켜면 같은 와이파이가 아니어도 휴대폰에서 접속할 수 있습니다", "starting": "연결 중… " + t["error"], "error": "오류: " + t["error"],
                                    "on": f"접속 주소 (접속 키 포함 — 남에게 보여 주지 마십시오):\n{hub.remote_url()}" + (f"\n{t['error']}" if t["error"] else "")}[t["status"]])
        u2 = updater.state
        self.s_upd_info.setText({"": "30분마다 새 버전을 확인해, 받으면 하던 일이 없을 때 스스로 다시 켜서 적용합니다", "off": u2["error"], "latest": f"최신 버전입니다 (v{__version__})",
                                 "downloaded": f"v{u2['latest']}을 받았습니다 — 하던 일이 끝나면 스스로 다시 켜서 적용합니다", "installing": "새 버전에 필요한 부품을 설치하는 중입니다…", "error": "업데이트 실패: " + u2["error"]}.get(u2["status"], ""))
        self.s_info.setText(f"다른 기기 접속 키: {config.access_key()}\n기본 제공 프로그램: {', '.join(list(store.BUILTIN) + list(store.SITES))}\n학습한 단축 명령: {sc}\n볼트 위치 (Obsidian에서 폴더 열기): {config.VAULT}")

    def _act(self, action, args):
        run_bg(lambda: (actions.execute(action, args), self.refresh()))

    def _task_changed(self, it):
        if it.data(Qt.UserRole):
            self._act("complete_task", {"query": it.data(Qt.UserRole), "done": it.checkState() == Qt.Checked})

    def _add_task(self):
        v = self.task_input.text().strip(); self.task_input.clear()
        if v:
            run_bg(lambda: (core.handle("할 일 추가 " + v), self.refresh()))

    def _toggle_work(self):
        self.send("일 끝" if self.state.get("work", {}).get("working") else "일 시작")

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "실행할 프로그램 선택")
        if path:
            self.app_cmd.setText(os.path.normpath(path))
            if not self.app_name.text():
                self.app_name.setText(os.path.splitext(os.path.basename(path))[0])

    def _add_app(self):
        if self.app_name.text().strip() and self.app_cmd.text().strip():
            self._act("register_app", {"name": self.app_name.text(), "cmd": self.app_cmd.text()})
            self.app_name.clear(); self.app_cmd.clear()

    def _reflect(self):
        if self.busy:
            return
        self.busy = True; self.set_eye("thinking"); self.set_status("회고 중")
        run_bg(lambda: self.b.reply.emit({**brain.reflect(), "source": "claude", "executed": []}))

    # ── 노트 ──
    def _show_note_list(self, on):
        self.note_list.setVisible(on); self.note_view.setVisible(not on); self.note_back.setVisible(not on)

    def _load_notes(self, q=""):
        self._show_note_list(True); self.note_list.clear()
        for n in vault.search(q or "", 60):
            it = QListWidgetItem(f"{n['title']}\n{(n['folder'] + ' · ' + n['snippet'])[:110]}"); it.setData(Qt.UserRole, n["title"]); self.note_list.addItem(it)
        if not self.note_list.count():
            self.note_list.addItem("검색 결과가 없습니다" if q else '아직 노트가 없습니다. "메모: …" 라고 말해 보세요')

    def open_note(self, title, switch=True):
        if not title:
            return
        n = vault.read_note(title)
        if not n:
            return
        self._show_md(n["content"], n["backlinks"])
        if switch:
            self.tabs.setCurrentIndex(2)

    def _show_md(self, text, backlinks=()):
        body = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.S)
        body = re.sub(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]", lambda m: f"[{m.group(1).strip()}](note:{QUrl.toPercentEncoding(m.group(1).strip()).data().decode()})", body)
        if backlinks:
            body += "\n\n---\n이 노트를 가리키는 노트: " + ", ".join(f"[{t}](note:{QUrl.toPercentEncoding(t).data().decode()})" for t in backlinks)
        self.note_view.setMarkdown(body); self._show_note_list(False)

    def _note_link(self, url: QUrl):
        if url.scheme() == "note":
            self.open_note(QUrl.fromPercentEncoding(url.toString(QUrl.RemoveScheme).encode()), switch=False)
        elif url.scheme() in ("http", "https"):
            store.open_url(url.toString())

    # ── 먼저 말 걸기 ──
    def _show_chat(self, m, meta=""):
        self.add_msg("me", m.get("me", ""), meta or f"📡 {m.get('dev', '')}에서 · {m.get('at', '')}")
        self.add_msg("fairy", m.get("say", ""), SRC.get(m.get("src"), ""))

    def _load_history(self):
        try:
            log = remote.call("/api/history")
        except Exception:
            return
        self.b.history.emit(log[-8:] if isinstance(log, list) else [])

    def _on_history(self, log):
        for m in log:
            self._show_chat(m, f"이전 대화 · {m.get('dev', '')} · {m.get('at', '')}")

    def _on_remote_cmd(self, device, text, r):
        """다른 PC·휴대폰에서 온 명령이 이 본체에서 실행됐다."""
        self.add_msg("me", text, f"📡 {device}에서"); self.add_msg("fairy", r.get("say", ""), SRC.get(r.get("source"), "")); self.refresh()

    def _on_remote_msg(self, m):
        """보조 PC: 본체 신호 → 뇌·오피스·앱 화면을 실시간으로 같이 움직이고, 알림은 여기서 말한다."""
        t = mirror.dispatch(m)
        if t == "ver":                              # 본체가 더 새 버전이면 바로 본체에서 받아 맞춘다
            v = str(m.get("v") or "")
            if (re.fullmatch(r"\d+\.\d+\.\d+", v) and updater.cmp(v, updater.disk_version()) > 0
                    and config.settings()["auto_update"] and not updater.state.get("busy")):
                run_bg(remote.update_from_main)
            return
        if t == "chat":                             # 다른 기기(본체·휴대폰)에서 나눈 대화도 여기에 그대로
            if m.get("cid") != remote.CLIENT_ID:
                self._show_chat(m)
            return
        if t == "nudge":
            self._on_nudges([m])
        elif t == "state":
            self.refresh()

    def _nudge_job(self):
        if remote.is_satellite():
            return self.b.nudges.emit([])
        try:
            ns = nudge.tick()
        except Exception as e:
            print("[nudge]", e); ns = []
        self.b.nudges.emit(ns)

    def _on_nudges(self, ns):
        self.refresh()
        for n in ns:
            self.add_msg("fairy", n["say"], "알림", "nudge"); self.mini.say(n["say"]); hub.notify(n["say"])
            if not self.isActiveWindow() and not self.mini.isVisible() and self.tray.isVisible() and self.tray.supportsMessages():
                self.tray.showMessage("Fairy", n["say"], eye_icon(), 8000)
            if not self.busy:
                self.set_eye("alert"); self.set_status("알림")
                QTimer.singleShot(900, lambda s=n["say"]: self.speak(s))

    def _tick_clock(self):
        n = datetime.now()
        self.clock.setText(f"{n.month}월 {n.day}일 ({timeparse.WEEKDAYS[n.weekday()]})  {n:%H:%M}")

    def _startup(self):
        self._load_notes("")
        s = config.settings()
        hello = nudge.hello()
        if hello:
            self.add_msg("fairy", hello, "브리핑"); self.mini.say(hello); self.speak(hello)
        if s["wake"]:
            self.listener.set_wake(True); self.idle()
        run_bg(self._nudge_job)
        self.b.remote_cmd.connect(self._on_remote_cmd); self.b.remote_msg.connect(self._on_remote_msg)
        self.b.update_ready.connect(self._on_update_ready); updater.on_ready = self.b.update_ready.emit
        hub.start_updates()                         # 본체·보조 기기 모두 자동 업데이트
        self._keep_awake(); tailnet.refresh()
        run_bg(lambda: (lambda m: m and print("[부품]", m))(updater.heal()))
        if remote.is_satellite():                   # 보조 기기: 서버·오피스는 본체 몫. 여기서는 본체의 알림만 받는다
            self.add_msg("fairy", "이 PC는 보조 기기입니다. 모든 화면이 본체(노트북)의 내용이고, 여기서 하신 말·지시는 본체에서 실행되어 진행 과정이 실시간으로 보입니다.", "연결")
            self.office_timer.start(); self._poll_apps()
            self.b.history.connect(self._on_history); run_bg(self._load_history)
            run_bg(lambda: remote.listen(self.b.remote_msg.emit, lambda: not self.quitting))
            return
        from . import server
        server.on_remote = self.b.remote_cmd.emit
        hub.start(); tunnel.on_change = self.refresh
        if any(j["status"] in ("queued", "running") for j in office.load()["jobs"]):
            office.start(); office._wake.set()             # 꺼지기 전에 하던 업무를 이어서

    # ── 창 / 바탕화면 모드 / 종료 ──
    def _sync_float(self):
        """바탕화면 모드: Fairy 창을 보고 있을 때는 창 안의 눈만, 다른 화면으로 가면 눈만 구석에 떠 있는다."""
        if self.quitting:
            return
        in_front = self.isVisible() and not self.isMinimized() and self.isActiveWindow()
        want = not in_front and (config.settings()["float"] or not self.isVisible())
        if want:
            self.mini.appear()
        elif in_front:
            self.mini.hide()

    def changeEvent(self, e):
        if e.type() in (QEvent.ActivationChange, QEvent.WindowStateChange):
            self.sync_timer.start()
        super().changeEvent(e)

    def showEvent(self, e):
        self.sync_timer.start(); super().showEvent(e)

    def hideEvent(self, e):
        self.sync_timer.start(); super().hideEvent(e)

    def cancel_listen(self):
        self.listener.oneshot = False
        if not self.listener.wake:
            self.listener.stop()
        self.idle()

    def _keep_awake(self):
        """본체가 켜져 있는 동안 Windows가 저절로 절전에 들어가지 않게 한다 (화면은 꺼져도 된다). 노트북 덮개를 닫았을 때는 전원 설정을 따른다."""
        if sys.platform != "win32":
            return
        import ctypes
        on = config.settings()["keep_awake"] and not remote.is_satellite()
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 if on else 0))   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED

    def _firewall(self):
        bat = config.ROOT / "scripts" / "firewall_tailscale.bat"
        if sys.platform != "win32" or not bat.exists():
            return self.add_msg("fairy", "방화벽 설정은 Windows 본체에서만 할 수 있습니다.", "안내")
        try:
            os.startfile(str(bat))                  # 스크립트가 스스로 관리자 확인 창을 띄운다
            self.add_msg("fairy", "관리자 확인 창에서 '예'를 누르시면 Tailscale 기기만 들어올 수 있는 방화벽 규칙을 만듭니다.", "안내")
        except OSError as e:
            self.add_msg("fairy", f"방화벽 설정을 열지 못했습니다: {e}", "오류")

    def toggle_fullscreen(self, on=None):
        on = not self.isFullScreen() if on is None else on
        if on:
            self.showFullScreen()
        else:
            self.showNormal()
        self.fs_btn.setText("창 모드" if on else "전체화면")

    def _esc(self):
        if self.isFullScreen():
            self.toggle_fullscreen(False)
        elif self.listener.oneshot:
            self.cancel_listen()

    def open_mic_settings(self):
        MicDialog(self).exec(); self._mic_label()

    def _mic_label(self):
        s = config.settings()
        self.s_mic.setText(f"{s['mic_device'] or 'Windows 기본 마이크'} · 감도 {s['mic_sens']} · 침묵 {s['mic_pause'] / 10:.1f}초")

    def set_mini(self, on):
        config.update_settings({"mini": bool(on)})
        if on:
            self.hide(); self.mini.appear()
        else:
            self.show(); self.showNormal(); self.raise_(); self.activateWindow(); self.mini.hide()

    def closeEvent(self, e):
        if self.quitting or not self.tray.isVisible():
            self.listener.stop(); self.mini.close(); e.accept()
        else:                                        # 창을 닫아도 꺼지지 않고 트레이에 남아 알림을 계속 준다
            e.ignore(); self.hide()                 # 눈은 화면 구석에 남는다. 완전히 끄려면 눈 또는 트레이 아이콘 우클릭 → 종료

    # ── 자동 업데이트: 새 버전을 받으면 하던 일이 없을 때 스스로 다시 켜서 적용한다 ──
    def _on_update_ready(self, ver):
        self._new_ver = ver
        if not remote.is_satellite():               # 본체: 연결된 보조 PC에도 새 버전을 알려 같이 업데이트하게
            try:
                from . import server
                server.announce_version()
            except Exception:
                pass
        if not self.update_timer.isActive():
            self.update_timer.start()

    def _idle_now(self) -> bool:
        if self.busy or self._playing or self.input.text().strip() or pilot.busy() or getattr(self.listener, "oneshot", False):
            return False
        if not remote.is_satellite():
            if any(j.get("status") in ("queued", "running", "review") for j in office.load().get("jobs", [])):
                return False
        return True

    def _try_update_restart(self):
        if not self._idle_now():
            return                                   # 1분 뒤 다시 본다
        self.update_timer.stop()
        self.add_msg("fairy", f"새 버전 v{self._new_ver}을 적용하기 위해 잠시 다시 시작합니다.", "업데이트")
        QTimer.singleShot(1500, self.restart)

    def restart(self):
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        args = [sys.executable, os.path.join(root, "run.py"), "--restart"] + ([] if self.isVisible() else ["--no-browser"])
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        try:
            subprocess.Popen(args, cwd=root, creationflags=flags, close_fds=True)
        except OSError as e:
            self.add_msg("fairy", f"다시 시작하지 못했습니다: {e}. Fairy를 직접 다시 켜 주십시오.", "업데이트"); return
        self.quit()

    def quit(self):
        self.quitting = True; office.shutdown(); hub.stop(); self.stop_speaking(); self.listener.stop(); self.tray.hide()
        QApplication.instance().quit()


def main(argv=None, start_hidden=False, restarted=False):
    config.ensure_dirs()
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(config.STATE / "fairy.log", "a", encoding="utf-8", buffering=1)
    app = QApplication(argv or sys.argv)
    app.setApplicationName("Fairy"); app.setQuitOnLastWindowClosed(False); app.setStyleSheet(QSS)
    pal = app.palette(); pal.setColor(QPalette.Link, QColor("#9cc2ff")); pal.setColor(QPalette.LinkVisited, QColor("#9cc2ff")); app.setPalette(pal)
    for fam in ("Pretendard", "Malgun Gothic", "Apple SD Gothic Neo", "NanumGothic", "Noto Sans CJK KR"):
        f = QFont(fam)
        if f.exactMatch():
            app.setFont(f); break

    if restarted:                                            # 업데이트 재시작: 이전 Fairy가 완전히 꺼질 때까지 기다린다
        for _ in range(40):
            s = QLocalSocket(); s.connectToServer(APP_ID)
            if not s.waitForConnected(200):
                break
            s.abort(); time.sleep(.5)
    sock = QLocalSocket(); sock.connectToServer(APP_ID)      # 이미 실행 중이면 그 창을 앞으로 가져오고 끝낸다
    if sock.waitForConnected(300):
        sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(APP_ID)
    server = QLocalServer(); server.listen(APP_ID)

    if remote.fix_self_loop():
        print("[역할] 이 PC가 자기 자신을 본체로 가리키고 있어 본체로 되돌렸습니다")
    if remote.is_satellite():                                # 보조 PC: 화면의 모든 기능을 본체 데이터·실행으로
        mirror.install()
    win = Main()
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.set_mini(False)))
    if config.settings()["mini"]:
        win.set_mini(True)
    elif not (start_hidden and win.tray.isVisible()):   # PC 시작 시 자동 실행: 트레이에만 떠 있는다
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
