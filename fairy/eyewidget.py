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
        self.pad = 0.0            # 눈 둘레 여백(눈 반지름 대비). 음파를 그릴 자리
        self.voice = 0.0          # 지금 말소리 크기 (0..1) — 말할 때 눈 둘레에 음파가 퍼진다
        self.vl = 0.0             # 화면에 그리는, 부드럽게 따라가는 값
        self.ripples: list[list[float]] = []   # 퍼져 나가는 음파 고리 [반지름, 세기]
        self._last_ripple = 0.0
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

    def place(self, rect):
        """눈이 차지할 자리(rect)를 주면 음파 여백까지 넓혀 배치한다."""
        r = QRectF(rect); m = r.width() * self.pad / 2
        self.setGeometry(r.adjusted(-m, -m, m, m).toRect())

    def speak_level(self, v: float):
        self.voice = max(0.0, min(1.0, v))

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
        if self.mode != "speaking":
            self.voice = 0.0
        a = 1 - math.exp(-dt * (28 if self.voice > self.vl else 7))
        self.vl += (self.voice - self.vl) * a
        if self.mode == "speaking" and self.voice > .32 and now - self._last_ripple > .16 + (1 - self.voice) * .25:
            self.ripples.append([92.0, min(1.0, .45 + self.voice * .7)]); self._last_ripple = now
        lim = 100 * (1 + self.pad)
        for rp in self.ripples:
            rp[0] += dt * (70 + 60 * rp[1]); rp[1] -= dt * .9
        self.ripples = [rp for rp in self.ripples if rp[1] > 0 and rp[0] < lim][-14:]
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
        u = side / (200.0 * (1 + self.pad))
        p.scale(u, u)                                   # 이제 눈은 -100..100, 그 바깥은 음파 자리
        self._waves(p)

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

    def _waves(self, p: QPainter):
        """말할 때 눈 둘레에 퍼지는 음파: 소리 크기만큼 출렁이는 파형 고리 + 바깥으로 번지는 물결."""
        v = self.vl
        if v < .015 and not self.ripples:
            return
        lim = 100 * (1 + self.pad)
        room = max(6.0, lim - 96)
        p.save(); p.setBrush(Qt.NoBrush)
        for r, s in self.ripples:                                        # 번지는 물결
            k = 1 - (r - 92) / max(1.0, lim - 92)
            p.setPen(QPen(QColor(150, 210, 255, int(170 * s * k)), 1.2 + 1.6 * s * k))
            p.drawEllipse(QPointF(0, 0), r, r)
        if v >= .015:
            t = time.perf_counter()
            g = QRadialGradient(0, 0, 96 + room)                         # 소리 후광
            g.setColorAt(.85, QColor(90, 180, 255, int(90 * v))); g.setColorAt(1, QColor(90, 180, 255, 0))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(0, 0), 96 + room, 96 + room); p.setBrush(Qt.NoBrush)
            for layer, (col, w, sp, ph) in enumerate(((QColor(125, 255, 217), 1.8, 2.6, 0.0), (QColor(160, 205, 255), 1.3, -1.9, 1.7),
                                                      (QColor(235, 245, 255), 1.0, 3.7, 3.1))):
                path = QPainterPath(); n = 144
                for i in range(n + 1):
                    th = i / n * math.tau
                    wv = (math.sin(th * 6 + t * sp * 3 + ph) * .55 + math.sin(th * 11 - t * sp * 2.2 + ph * 2) * .3
                          + math.sin(th * 17 + t * 5.1 + ph) * .15)
                    rr = 95 + layer * 1.5 + v * room * .75 * (.5 + .5 * wv)
                    pt = QPointF(math.cos(th) * rr, math.sin(th) * rr)
                    path.moveTo(pt) if i == 0 else path.lineTo(pt)
                col.setAlpha(int(255 * min(1.0, .25 + v) * (1 - layer * .25)))
                p.setPen(QPen(col, w)); p.drawPath(path)
        p.restore()

    def mousePressEvent(self, e):
        if not self._on_eye(e):
            e.ignore()

    def _on_eye(self, e) -> bool:
        side = min(self.width(), self.height()) / (1 + self.pad)
        q = e.position()
        return math.hypot(q.x() - self.width() / 2, q.y() - self.height() / 2) <= side / 2

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._on_eye(e):
            self.clicked.emit()
        else:
            e.ignore()
