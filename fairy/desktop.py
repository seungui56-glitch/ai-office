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
from PySide6.QtGui import (QAction, QBrush, QColor, QFont, QGuiApplication, QIcon, QPainter, QPalette, QPixmap, QRadialGradient)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QSpinBox,
                               QSystemTrayIcon, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

from . import actions, brain, config, core, nudge, store, timeparse, vault, voice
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
    SIZE = 132

    def __init__(self, win):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.win = win
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.base = None            # 붙어 있는 자리. 실제 위치는 여기서 살짝 떠다닌다
        self.t0 = time.perf_counter()
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(self.SIZE, self.SIZE)
        self.eye = EyeWidget(self)
        self.eye.setGeometry(0, 0, self.SIZE, self.SIZE)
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
        self.eye = EyeWidget(self); self.eye.clicked.connect(self.toggle_mic)
        self.panel = QWidget(self); self.panel.setObjectName("panel")
        self.mini = Mini(self)
        self._build_panel()
        self._build_tray()


        self.listener = voice.Listener(on_text=self.b.heard.emit, on_level=self.b.level.emit, on_state=self.b.vstate.emit,
                                       on_error=self.b.error.emit)
        self.player = QMediaPlayer(self); self.audio_out = QAudioOutput(self); self.player.setAudioOutput(self.audio_out)
        self.player.playbackStateChanged.connect(self._play_state)
        self._playing = ""

        self.b.reply.connect(self._on_reply); self.b.heard.connect(self._on_heard)
        self.b.level.connect(lambda v: (self.eye.pulse(v), self.mini.eye.pulse(v)))
        self.b.vstate.connect(self.set_status); self.b.error.connect(lambda m: self.add_msg("fairy", m, "안내"))
        self.b.nudges.connect(self._on_nudges); self.b.audio.connect(self._on_audio); self.b.spoken.connect(self._done_speaking)
        self.b.refreshed.connect(self._render)

        self.clock_timer = QTimer(self); self.clock_timer.timeout.connect(self._tick_clock); self.clock_timer.start(1000)
        self.nudge_timer = QTimer(self); self.nudge_timer.timeout.connect(lambda: run_bg(self._nudge_job)); self.nudge_timer.start(60_000)
        self._tick_clock(); self.refresh(); self._layout()
        QTimer.singleShot(600, self._startup)

    # ── 화면 구성 ──
    def _build_panel(self):
        v = QVBoxLayout(self.panel); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        head = QHBoxLayout()
        self.brand = QLabel("FAIRY"); self.brand.setObjectName("brand")
        self.status = QLabel("대기 중"); self.status.setObjectName("dim")
        self.clock = QLabel(""); self.clock.setObjectName("dim")
        mini_btn = QPushButton("눈만 남기기"); mini_btn.setObjectName("chip"); mini_btn.setToolTip("창을 숨기고 화면 구석에 떠 있는 눈만 남깁니다")
        mini_btn.clicked.connect(lambda: self.set_mini(True))
        head.addWidget(self.brand); head.addWidget(self.status); head.addStretch(); head.addWidget(self.clock); head.addWidget(mini_btn)
        v.addLayout(head)

        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.currentChanged.connect(lambda _: self._retarget())
        v.addWidget(self.tabs, 1)

        # 대화
        chat = QWidget(); cv = QVBoxLayout(chat); cv.setContentsMargins(0, 8, 0, 0)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget(); self.log = QVBoxLayout(inner); self.log.setContentsMargins(0, 0, 6, 0); self.log.setSpacing(8); self.log.addStretch()
        self.scroll.setWidget(inner); cv.addWidget(self.scroll, 1)
        chips = QHBoxLayout()
        for t in ("뭐 해야 하지", "일 시작", "오늘 일정 뭐야", "할 일 뭐 있어"):
            c = QPushButton(t); c.setObjectName("chip"); c.clicked.connect(lambda _, x=t: self.send(x)); chips.addWidget(c)
        chips.addStretch(); cv.addLayout(chips)
        bar = QHBoxLayout()
        self.mic = QPushButton("●"); self.mic.setObjectName("round"); self.mic.setToolTip("말하기 (눈을 눌러도 됩니다)"); self.mic.clicked.connect(self.toggle_mic)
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
        l = QLabel("프로그램 등록 — 여기 등록한 것만 실행됩니다  (더블클릭: 삭제)"); l.setObjectName("dim"); form.addRow(l)
        self.apps = QListWidget(); self.apps.setMaximumHeight(130); self.apps.itemDoubleClicked.connect(lambda it: self._act("remove_app", {"name": it.data(Qt.UserRole)})); form.addRow(self.apps)
        row = QHBoxLayout(); self.app_name = QLineEdit(); self.app_name.setPlaceholderText("부를 이름"); self.app_cmd = QLineEdit(); self.app_cmd.setPlaceholderText("실행 파일 경로 또는 명령")
        br = QPushButton("찾아보기"); br.clicked.connect(self._browse); ad = QPushButton("등록"); ad.clicked.connect(self._add_app)
        row.addWidget(self.app_name, 2); row.addWidget(self.app_cmd, 4); row.addWidget(br); row.addWidget(ad); form.addRow(row)
        self.s_info = QLabel(""); self.s_info.setObjectName("dim"); self.s_info.setWordWrap(True); self.s_info.setTextInteractionFlags(Qt.TextSelectableByMouse); form.addRow(self.s_info)
        sc.setWidget(sw); self.tabs.addTab(sc, "설정")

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
        for text, fn in (("Fairy 열기", lambda: self.set_mini(False)), ("눈만 남기기", lambda: self.set_mini(True)), ("말하기", self.toggle_mic)):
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
        return tab == 2 if self._wide() else (tab != 0 or self.msg_count >= 3)

    def _retarget(self):
        target = 1.0 if self._want_dock() else 0.0
        if abs(target - self.dock_t) < .001 and self.anim.state() != QVariantAnimation.Running:
            return
        self.anim.stop(); self.anim.setStartValue(self.dock_t); self.anim.setEndValue(target); self.anim.start()

    def _set_dock(self, t):
        self.dock_t = float(t); self._layout()

    def _layout(self):
        w, h, t, m = self.width(), self.height(), self.dock_t, 18
        if self._wide():
            side = min(h * .62, w * .40)
            hero_eye = QRectF(w * .26 - side / 2, h * .52 - side / 2, side, side)
            dock_eye = QRectF(m + 6, h - 138 - m, 138, 138)
            hero_pan = QRectF(w * .52, m, w * .48 - m - 6, h - 2 * m)
            dock_pan = QRectF(190, m, w - 190 - m - 6, h - 2 * m)
        else:
            side = min(w * .62, h * .34, 300)
            hero_eye = QRectF((w - side) / 2, 44, side, side)
            dock_eye = QRectF(w - 54 - m, 62, 54, 54)
            hero_pan = QRectF(m, 0, w - 2 * m, h - m)     # 패널의 탭 영역이 눈 아래로 내려가도록 위 여백을 준다
            dock_pan = QRectF(m, 0, w - 2 * m, h - m)
        lerp = lambda a, b: QRect(*(round(getattr(a, f)() + (getattr(b, f)() - getattr(a, f)()) * t) for f in ("x", "y", "width", "height")))
        self.eye.setGeometry(lerp(hero_eye, dock_eye))
        self.panel.setGeometry(lerp(hero_pan, dock_pan))
        top = m if self._wide() else m
        gap = 0 if self._wide() else round((hero_eye.bottom() - 26) * (1 - t))
        self.panel.layout().setContentsMargins(0, top, 0, 0)
        self.panel.layout().setSpacing(8)
        self.tabs.setContentsMargins(0, gap, 0, 0)
        self.eye.raise_()
        self.update()

    def resizeEvent(self, _):
        self.dock_t = 1.0 if self._want_dock() else 0.0
        self._layout()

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
        maxw = max(240, int(self.panel.width() * .78))
        widest = max(lab.fontMetrics().horizontalAdvance(line) for line in (text.split("\n") + [meta]))
        lab.setFixedWidth(min(maxw, widest + 34))
        row = QHBoxLayout(); row.setContentsMargins(0, 0, 0, 0)
        (row.addStretch(), row.addWidget(lab)) if who == "me" else (row.addWidget(lab), row.addStretch())
        self.log.addLayout(row); self.msg_count += 1
        QTimer.singleShot(40, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))
        self._retarget()

    def send(self, text):
        text = text.strip()
        if not text or self.busy:
            return
        self.busy = True; self.input.clear(); self.stop_speaking()
        self.add_msg("me", text); self.set_eye("thinking"); self.set_status("생각 중")
        run_bg(lambda: self.b.reply.emit(self._safe_handle(text)))

    @staticmethod
    def _safe_handle(text):
        try:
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
        if path:
            self._playing = path
            self.player.setSource(QUrl.fromLocalFile(path)); self.player.play()
        else:                                     # 온라인 음성 실패 → OS 기본 음성
            self._playing = "offline"
            run_bg(lambda: (voice.speak_offline(text), self.b.spoken.emit()))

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
        path = {"app": "Claude 앱 로그인 연동", "api": "API 키 · " + s["model"]}.get(c["active"], "Claude 미연결")
        self.usage.setText(f"{path} · 호출 {u['calls']}회 · {used:,}" + (f" / {s['daily_token_budget']:,}" if s["daily_token_budget"] else "") + f" 토큰 · 로컬 처리 {u.get('local', 0)}회")
        app = "로그인됨" if c["app"] else ("로그아웃 상태 — 터미널에서 claude auth login" if c["app_installed"] else "Claude Code 미설치")
        self.s_conn.setText(f"앱 로그인: {app} · API 키: {'있음' if c['api'] else '없음'} · 현재 사용: {({'app': '앱 로그인', 'api': 'API 키'}).get(c['active'], '없음')}")
        self.apps.clear()
        for name, a in st["apps"].items():
            it = QListWidgetItem(f"{name}   →   {a['cmd']}"); it.setData(Qt.UserRole, name); self.apps.addItem(it)
        sc = ", ".join(f"{x['phrase']}({x['uses']}회)" for x in st["shortcuts"]) or "아직 없음 — 반복되는 요청을 Claude가 발견하면 학습됩니다"
        self.s_info.setText(f"기본 제공 프로그램: {', '.join(list(store.BUILTIN) + list(store.SITES))}\n학습한 단축 명령: {sc}\n볼트 위치 (Obsidian에서 폴더 열기): {config.VAULT}")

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
        body = re.sub(r"^---\n.*?\n---\n", "", n["content"], flags=re.S)
        body = re.sub(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]", lambda m: f"[{m.group(1).strip()}](note:{QUrl.toPercentEncoding(m.group(1).strip()).data().decode()})", body)
        if n["backlinks"]:
            body += "\n\n---\n이 노트를 가리키는 노트: " + ", ".join(f"[{t}](note:{QUrl.toPercentEncoding(t).data().decode()})" for t in n["backlinks"])
        self.note_view.setMarkdown(body); self._show_note_list(False)
        if switch:
            self.tabs.setCurrentIndex(2)

    def _note_link(self, url: QUrl):
        if url.scheme() == "note":
            self.open_note(QUrl.fromPercentEncoding(url.toString(QUrl.RemoveScheme).encode()), switch=False)
        elif url.scheme() in ("http", "https"):
            store.open_url(url.toString())

    # ── 먼저 말 걸기 ──
    def _nudge_job(self):
        try:
            ns = nudge.tick()
        except Exception as e:
            print("[nudge]", e); ns = []
        self.b.nudges.emit(ns)

    def _on_nudges(self, ns):
        self.refresh()
        for n in ns:
            self.add_msg("fairy", n["say"], "알림", "nudge"); self.mini.say(n["say"])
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

    def quit(self):
        self.quitting = True; self.stop_speaking(); self.listener.stop(); self.tray.hide()
        QApplication.instance().quit()


def main(argv=None, start_hidden=False):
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

    sock = QLocalSocket(); sock.connectToServer(APP_ID)      # 이미 실행 중이면 그 창을 앞으로 가져오고 끝낸다
    if sock.waitForConnected(300):
        sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(APP_ID)
    server = QLocalServer(); server.listen(APP_ID)

    win = Main()
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.set_mini(False)))
    if config.settings()["mini"]:
        win.set_mini(True)
    elif not (start_hidden and win.tray.isVisible()):   # PC 시작 시 자동 실행: 트레이에만 떠 있는다
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
