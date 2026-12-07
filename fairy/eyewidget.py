"""Fairy의 눈 — Qt로 직접 그린다(브라우저 없음). 상태에 따라 목표값을 정하고 매 프레임 부드럽게 따라간다."""
from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

MODES = {
    "idle":      dict(open=1.0,  scale=1.0,  arrows=0.0, dash=0.0, glow=.55),
    "listening": dict(open=1.18, scale=1.07, arrows=1.0, dash=0.0, glow=.9),
    "thinking":  dict(open=.62,  scale=.97,  arrows=0.0, dash=1.0, glow=.7),
    "speaking":  dict(open=1.0,  scale=1.02, arrows=0.0, dash=0.0, glow=.8),
    "alert":     dict(open=1.25, scale=1.1,  arrows=1.0, dash=0.0, glow=1.0),
    "sleep":     dict(open=0.0,  scale=.94,  arrows=0.0, dash=0.0, glow=.3),
}


class EyeWidget(QWidget):
    clicked = Signal()

    def __init__(self, parent=None, follow_cursor=True):
        super().__init__(parent)
        self.mode = "idle"
        self.cur = dict(open=0.0, scale=.9, arrows=0.0, dash=0.0, glow=.6, lx=0.0, ly=0.0, dot_a=45.0, dot_r=1.0, flash=0.0)
        self.tgt = dict(self.cur, open=1.0, scale=1.0)
        self.t0 = time.perf_counter()
        self.blink_at = self.t0 + 2.5
        self.blink_end = 0.0
        self.level = 0.0          # 마이크 음량 (0..1) — 들을 때 눈이 소리에 맞춰 커진다
        self.spin = 0.0
        self.wander = 45.0
        self.follow = follow_cursor
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)

    def set_mode(self, m: str):
        if m in MODES and m != self.mode:
            if m == "thinking":
                self.spin = self.cur["dot_a"]
            self.mode = m

    def pulse(self, v: float):
        self.level = max(self.level, min(1.0, v))

    def blink(self):
        self.blink_end = time.perf_counter() + .16

    # ── 애니메이션 ──
    def _tick(self):
        now = time.perf_counter()
        dt = min(.05, now - self.t0)
        self.t0 = now
        c, t, s = self.cur, self.tgt, now
        t.update(MODES[self.mode])
        t["flash"] = 0.0
        self.level = max(0.0, self.level - dt * 2.5)
        if self.mode == "idle":
            t["scale"] = 1 + math.sin(s * 1.1) * .012                     # 숨쉬기
            if now > self.blink_at:
                self.blink_end = now + .15
                self.blink_at = now + 2.6 + random.random() * 4.2
            self.wander += (math.sin(s * .23) * 22 + 45 - self.wander) * dt  # 하이라이트 점이 천천히 떠돈다
            t["dot_a"], t["dot_r"] = self.wander, 1.0
        elif self.mode == "listening":
            t["scale"] = 1.07 + self.level * .09 + math.sin(s * 5) * .008
            t["arrows"] = .8 + math.sin(s * 4) * .2
            t["dot_a"], t["dot_r"] = 45.0, .82
        elif self.mode == "thinking":
            self.spin += dt * 300                                          # 점이 궤도를 돈다
            t["dot_a"], t["dot_r"] = self.spin, 1.0
            t["open"] = .62 + math.sin(s * 3) * .06
        elif self.mode == "speaking":
            v = abs(math.sin(s * 9.3) * math.sin(s * 3.1 + 1))             # 말하는 리듬
            t["open"], t["scale"] = .82 + v * .38, 1.02 + v * .03
            t["dot_a"], t["dot_r"] = 45.0, 1.0
        elif self.mode == "alert":
            f = abs(math.sin(s * 6))
            t["arrows"], t["flash"] = .6 + f * .4, f
            t["dot_a"], t["dot_r"] = 45.0, 1.0
        if now < self.blink_end:
            t["open"] = 0.0                                                # 깜빡임 = 렌즈가 닫혔다 열린다

        # 마우스 커서를 눈동자가 따라간다 (창 밖에 있어도)
        t["lx"] = t["ly"] = 0.0
        if self.follow and self.mode != "thinking" and self.isVisible():
            p = self.mapFromGlobal(QCursor.pos())
            dx, dy = p.x() - self.width() / 2, p.y() - self.height() / 2
            d = math.hypot(dx, dy)
            if d > 1:
                k = min(1.0, d / max(200.0, self.width())) * 5.5 / d
                t["lx"], t["ly"] = dx * k, dy * k

        k = 1 - math.exp(-dt * 11)
        ko = 1 - math.exp(-dt * (30 if t["open"] < c["open"] else 13))
        for key in ("scale", "arrows", "dash", "glow", "lx", "ly", "dot_r", "flash"):
            c[key] += (t[key] - c[key]) * k
        c["open"] += (t["open"] - c["open"]) * ko
        da = ((t["dot_a"] - c["dot_a"] + 540) % 360) - 180
        c["dot_a"] += da if self.mode == "thinking" else da * k
        self.update()

    # ── 그리기 ──
    def paintEvent(self, _):
        c = self.cur
        side = min(self.width(), self.height())
        if side < 8:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        u = side / 200.0
        p.scale(u, u)                                   # 이제 좌표계는 -100..100

        g = QRadialGradient(0, 0, 99)
        a = int(255 * min(1.0, .55 * (c["glow"] + c["flash"] * .3) / .55 * .55))
        g.setColorAt(.6, QColor(63, 139, 255, a)); g.setColorAt(1, QColor(63, 139, 255, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(0, 0), 99, 99)

        p.scale(c["scale"], c["scale"])
        disc = QRadialGradient(0, 0, 88)
        disc.setColorAt(0, QColor("#2f55e6")); disc.setColorAt(1, QColor("#2440cf"))
        p.setBrush(QBrush(disc))
        p.setPen(QPen(QColor("#dfe9ff"), 1.4 + c["arrows"] * 1.2 + c["flash"] * 2))
        p.drawEllipse(QPointF(0, 0), 88, 88)

        if c["dash"] > .02:                               # 생각 중: 점선 고리가 돈다
            p.save()
            p.rotate((time.perf_counter() * 70) % 360)
            pen = QPen(QColor(207, 224, 255, int(255 * c["dash"])), 1.6)
            pen.setDashPattern([2, 5.6])
            p.setPen(pen); p.setBrush(Qt.NoBrush); p.drawEllipse(QPointF(0, 0), 81, 81)
            p.restore()

        # 몸통: 원 + 대각선 네 곳의 화살촉 (arrows 값만큼 테두리 쪽으로 자란다)
        k = max(0.0, c["arrows"])
        R, tip, half = 71.0, 75 + 12 * k, math.radians(9 + 7 * k)
        body = QPainterPath(); body.addEllipse(QPointF(0, 0), R, R)
        for i in range(4):
            ang = math.radians(45 + 90 * i)
            tri = QPainterPath()
            tri.moveTo(math.cos(ang - half) * (R - 2), math.sin(ang - half) * (R - 2))
            tri.lineTo(math.cos(ang) * tip, math.sin(ang) * tip)
            tri.lineTo(math.cos(ang + half) * (R - 2), math.sin(ang + half) * (R - 2))
            tri.closeSubpath()
            body = body.united(tri)
        p.setPen(Qt.NoPen); p.setBrush(QColor("#1a2fa6")); p.drawPath(body)

        o = max(0.0, c["open"])
        p.save()
        p.translate(c["lx"], c["ly"])
        p.setBrush(QColor("#ecf1ff")); p.drawEllipse(QPointF(0, 0), 54, 54)
        p.setBrush(QColor("#9fb1ea")); p.drawEllipse(QPointF(0, 0), 35 * o, 35 * o)
        p.setBrush(QColor("#2d74e4")); p.drawEllipse(QPointF(0, 0), 27 * o, 27 * o)
        pr = 18 * o * (1.12 if self.mode == "listening" else 1)
        p.setBrush(QColor("#2a4fc0")); p.drawEllipse(QPointF(0, 0), pr, pr)
        ang = math.radians(c["dot_a"]); dr = 27 * c["dot_r"] * max(o, .25)
        r = 11.5 * min(1.0, .35 + o * .65)
        p.setBrush(QColor("#f3f6ff"))
        p.drawEllipse(QPointF(math.cos(ang) * dr + c["lx"] * .5, math.sin(ang) * dr + c["ly"] * .5), r, r)
        p.restore()

        if side >= 90:                                   # 주사선 (작게 그릴 때는 생략)
            clip = QPainterPath(); clip.addEllipse(QPointF(0, 0), 89, 89)
            p.setClipPath(clip)
            p.setBrush(QColor(0, 26, 102, 36))
            y = -89.0
            while y < 89:
                p.drawRect(QRectF(-89, y, 178, .55))
                y += 1.7
        p.end()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
