"""3D 뇌 화면. 지식(노트·교훈·직원·업무)이 뉴런처럼 얽혀 떠 있고, 질문과 작업이 실제로 지나가는 자리에 불이 켜진다.

- 밝고 이름이 붙는 점 = 실제 지식 노드, 선 = 실제 연결([[링크]]·담당·연관).
- 희미한 겉껍질 그물 = 뇌 모양을 보여 주는 배경 뉴런(장식). 활동량에 따라 깜빡임만 달라진다.
"""
from __future__ import annotations

import math
import random
import threading
import time
import zlib
from collections import deque

import numpy as np
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import graph, office, pilot, pulse

RAD = np.array([1.0, 0.80, 1.22])            # 뇌 타원체 반지름 (좌우, 상하, 앞뒤)
KIND_COL = {"core": "#ffffff", "note": "#9cc2ff", "daily": "#5f86d8", "self": "#e8f0ff", "lesson": "#ffd166",
            "staff": "#2fb7c9", "job": "#ff8fb1", "app": "#7dffb0", "ask": "#7dffd9", "act": "#c9a6ff"}
KIND_KO = {"note": "노트", "daily": "하루 기록", "self": "Fairy의 기억", "lesson": "배운 것", "staff": "직원", "job": "업무", "core": "CEO", "app": "연결된 앱"}


def _rng(key: str) -> random.Random:
    return random.Random(zlib.crc32(key.encode()))


def _shell(n=230):
    """뇌 겉모양: 주름과 가운데 고랑이 있는 타원체 표면의 점들과, 가까운 점끼리의 그물."""
    r = random.Random(7)
    pts = []
    for i in range(n):
        y = 1 - 2 * (i + .5) / n
        rad = math.sqrt(1 - y * y); th = i * 2.399963
        v = np.array([math.cos(th) * rad, y, math.sin(th) * rad])
        fold = 1 + .07 * math.sin(7 * v[2] + 3 * v[1]) * math.cos(6 * v[0] + 2 * v[2])
        if abs(v[0]) < .16:
            fold *= .80 + 1.25 * abs(v[0])                       # 좌우 반구 사이 고랑
        if v[1] < -.45:
            fold *= .86                                          # 아래쪽은 평평하게
        pts.append(v * RAD * fold * 1.10 + np.array([r.uniform(-.02, .02) for _ in range(3)]))
    P = np.array(pts)
    d = ((P[:, None, :] - P[None, :, :]) ** 2).sum(-1)
    es = set()
    for i in range(n):
        for j in np.argsort(d[i])[1:4]:
            es.add((min(i, int(j)), max(i, int(j))))
    return P, np.array(sorted(es))


class BrainWidget(QWidget):
    ev = Signal(str, object)            # 다른 스레드의 활동 신호를 화면 스레드로
    open_node = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True); self.setAttribute(Qt.WA_TranslucentBackground); self.setMinimumSize(200, 200)
        self.core_px = 0                  # 그 눈의 화면 반지름: 그 뒤에 가린 노드는 이름을 붙이지 않는다
        self.hide_core = False            # 창의 큰 눈이 중심에 겹쳐 있을 때는 중심 노드를 그리지 않는다
        self.compact = False              # 좁은 창의 눈 주변: 처리 기록·통계 글자 없이 뇌만
        self.yaw, self.pitch, self.zoom = .5, -.12, 1.0
        self.ids: list[str] = []; self.idx: dict[str, int] = {}; self.meta: list[dict] = []
        self.pos = np.zeros((0, 3)); self.vel = np.zeros((0, 3)); self.heat = np.zeros(0); self.deg = np.zeros(0)
        self.edges = np.zeros((0, 2), int); self.weak = np.zeros(0, bool); self.nbr: dict[int, list[int]] = {}
        self.by_label: dict[str, str] = {}
        self.alpha = 1.0                  # 배치 계산의 남은 열기
        self.hold: dict[str, str] = {}    # 계속 활성인 노드 → 지금 하는 일
        self.tmp: dict[str, dict] = {}    # 잠깐 나타나는 노드(질문·명령)
        self.links: list[dict] = []       # 잠깐 나타나는 연결
        self.pulses: list[dict] = []      # 연결을 따라 달리는 신호
        self.flash: list[str] = []        # 그래프를 다시 읽은 뒤 번쩍일 노드 이름
        self.lines: deque = deque(maxlen=7)
        self.thinking = False
        self.amb, self.amb_e = _shell()
        self.amb_p: list[list] = []
        self._scr = None; self._hover = -1; self._drag = None; self._moved = 0; self._tick_n = 0; self._last_live = {}
        self.ev.connect(self.on_event)
        pulse.listeners.append(self.ev.emit); office.listeners.append(self.ev.emit)
        self.reload_timer = QTimer(self); self.reload_timer.setSingleShot(True); self.reload_timer.setInterval(350)
        self.reload_timer.timeout.connect(self.reload)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(33)
        self.reload()

    # ── 그래프 ──
    def reload(self):
        def job():
            try:
                self.ev.emit("_graph", graph.build())
            except Exception as e:
                print("[brain]", e)
        threading.Thread(target=job, daemon=True).start()

    def _apply(self, g: dict):
        old = {i: self.pos[k] for i, k in self.idx.items()}
        oldheat = {i: self.heat[k] for i, k in self.idx.items()}
        self.meta = g["nodes"]; self.ids = [n["id"] for n in self.meta]; self.idx = {i: k for k, i in enumerate(self.ids)}
        self.by_label = {n["label"].lower(): n["id"] for n in self.meta}
        for n in self.meta:
            if n["path"]:
                self.by_label[n["path"].replace("\\", "/").rsplit("/", 1)[-1][:-3].lower()] = n["id"]
        es = [(self.idx[a], self.idx[b], w) for a, b, w in g["edges"] if a in self.idx and b in self.idx]
        self.edges = np.array([(a, b) for a, b, _ in es], int).reshape(-1, 2); self.weak = np.array([w for *_, w in es], bool)
        self.nbr = {}
        for a, b, _ in es:
            self.nbr.setdefault(a, []).append(b); self.nbr.setdefault(b, []).append(a)
        n = len(self.ids)
        self.deg = np.array([len(self.nbr.get(k, ())) for k in range(n)], float)
        P = np.zeros((n, 3)); new = 0
        for k, i in enumerate(self.ids):
            if i in old:
                P[k] = old[i]
            elif i != "fairy":
                r = _rng(i); new += 1
                near = next((old[self.ids[j]] for j in self.nbr.get(k, ()) if self.ids[j] in old and self.ids[j] != "fairy"), None)
                v = np.array([r.gauss(0, 1) for _ in range(3)]); v /= np.linalg.norm(v) + 1e-9
                P[k] = near + v * .12 if near is not None else v * RAD * r.uniform(.5, .95)
        self.pos = P; self.vel = np.zeros((n, 3)); self.heat = np.array([oldheat.get(i, 0.) for i in self.ids])
        self.alpha = 1.0 if not old else max(self.alpha, .5 if new else .15)
        for name in self.flash:
            nid = self.find(name)
            if nid:
                self.fire("fairy", nid, heat=1.6); self.heat[self.idx[nid]] = 1.6
        self.flash = []

    def find(self, name: str) -> str | None:
        if not name:
            return None
        if name in self.idx or name in self.tmp:
            return name
        return self.by_label.get(str(name).strip().lower())

    def _p3(self, nid):
        if nid in self.idx:
            return self.pos[self.idx[nid]]
        t = self.tmp.get(nid)
        return t["pos"] if t else None

    # ── 활동 ──
    def say(self, text: str, col: str = "#cfe0ff"):
        self.lines.append((time.time(), text.replace("\n", " ")[:64], col))

    def fire(self, a, b, heat=.9, col="#bfe3ff", speed=.045, link=True):
        """a → b로 신호를 보낸다. 실제 연결이 없으면 잠깐 보이는 연결을 만든다."""
        a, b = self.find(a), self.find(b)
        if not a or not b or a == b:
            return
        self.pulses.append({"a": a, "b": b, "t": 0., "sp": speed * random.uniform(.8, 1.25), "col": col, "heat": heat})
        if link and not (a in self.idx and b in self.idx and self.idx[b] in self.nbr.get(self.idx[a], ())):
            self.links.append({"a": a, "b": b, "ttl": 5.0})
        if a in self.idx:
            self.heat[self.idx[a]] = max(self.heat[self.idx[a]], .7)

    def spawn(self, nid, label, kind, ttl=7.0):
        r = random.Random()
        v = np.array([r.gauss(0, 1), abs(r.gauss(0, 1)) * .6 + .2, r.gauss(0, 1)]); v /= np.linalg.norm(v)
        self.tmp[nid] = {"pos": v * RAD * .5, "label": label, "kind": kind, "ttl": ttl, "born": time.time()}
        return nid

    def on_event(self, kind: str, d):
        if kind == "_graph":
            return self._apply(d)
        if kind == "ask":
            self.thinking = True; self.hold["fairy"] = "질문 해석 중"
            self.spawn("ask", "질문: " + d["text"][:26], "ask", ttl=600)
            self.fire("ask", "fairy", col="#7dffd9"); self.say("▶ " + d["text"], "#7dffd9")
            hit = [t for t in d.get("related", []) if self.find(t)]
            for i, t in enumerate(hit):
                QTimer.singleShot(260 + 170 * i, lambda t=t: self.fire("fairy", t, heat=1.2))
            if hit:
                self.say("연관 지식 활성화: " + ", ".join(hit[:4]))
        elif kind == "route":
            local = d["source"] == "local"
            self.hold["fairy"] = "로컬 규칙으로 처리" if local else "Claude와 추론 중"
            self.say("로컬 규칙으로 처리 (Claude 호출 없음)" if local else "Claude에게 명령 생성을 요청")
        elif kind == "think":
            self.hold["fairy"] = f"Claude와 추론 중 ({d['round']}회차)"
            for j in random.sample(list(self.nbr.get(self.idx.get("fairy", -1), [])), k=min(4, len(self.nbr.get(self.idx.get("fairy", -1), [])))):
                self.fire("fairy", self.ids[j], heat=.5, link=False)
        elif kind == "action":
            nid = self.spawn(f"act{time.time()}", pulse.ACTION_KO.get(d["action"], d["action"]), "act")
            self.fire("fairy", nid, col="#c9a6ff")
            self.say(("명령 실행: " if d["ok"] else "명령 실패: ") + pulse.ACTION_KO.get(d["action"], d["action"])
                     + (" → " + ", ".join(d["titles"][:2]) if d["titles"] else ""), "#c9a6ff" if d["ok"] else "#ff8f8f")
            for t in d["titles"]:
                if self.find(t):
                    QTimer.singleShot(420, lambda t=t, n=nid: self.fire(n, t, heat=1.3, col="#c9a6ff"))
        elif kind == "note":
            self.flash.append(d["title"]); self.reload_timer.start()
            self.say(("새 지식 생성: " if d["created"] else "지식 보강: ") + d["title"], "#ffd166")
        elif kind == "pilot":
            self.fire("fairy", "a:" + d["app"].lower(), heat=1.2, col="#7dffb0"); self.say(f"{d['app']} 조종 {d['n']}: {d['say']}", "#7dffb0")
        elif kind == "pilot_done":
            self.fire("a:" + d["app"].lower(), "fairy", col="#ffffff"); self.say(d["say"], "#ffffff")
        elif kind == "answer":
            self.thinking = False; self.hold.pop("fairy", None)
            self.fire("fairy", "ask", col="#ffffff"); self.say("◀ 응답 완료", "#ffffff")
            if "ask" in self.tmp:
                self.tmp["ask"]["ttl"] = 4.0
        # ── 오피스 ──
        elif kind == "state":
            self.reload_timer.start()
        elif kind == "model":
            self.say(f"모델 복귀: 한도가 풀려 {d['now']} 최신 버전으로 돌아왔습니다" if d.get("back") else
                     f"모델 전환: {d['main']} 한도 → {d['now']} 최신 버전으로 계속합니다", "#ffd166")
        elif kind == "report":
            who = self.find(d["who"]) or "fairy"
            job = "j:" + d["job"]
            self.fire(who, job if self.find(job) else "fairy", col="#ffd166" if d["report_kind"] in ("final", "done") else "#bfe3ff")
            if who != "fairy":
                self.fire(who, "fairy", heat=.6, link=False)
            self.say(f"[{d['who']}] {d['text']}", "#ffd166" if d["report_kind"] == "final" else "#cfe0ff")
        elif kind == "recall":
            for i, l in enumerate(d["lessons"]):
                QTimer.singleShot(200 * i, lambda l=l: self.fire(l, "s:" + d["staff"], heat=1.2, col="#ffd166"))
            self.say(f"과거에 배운 것 {len(d['lessons'])}건을 참고", "#ffd166")
        elif kind == "learned":
            self.flash.append(d["title"]); self.reload_timer.start(); self.say("새 교훈 축적: " + d["title"][11:], "#ffd166")
        elif kind in ("done", "ask") and "text" in d and "job" in d:
            self.reload_timer.start()

    def _tick(self):
        if not self.isVisible():
            return
        self._tick_n += 1
        if self._drag is None:
            self.yaw += .0022
        self._simulate()
        # 직원이 지금 하는 일 (오피스가 알려 주는 실제 상태)
        live = dict(office.live)
        for k in [k for k in self.hold if k.startswith(("s:", "a:"))]:
            self.hold.pop(k)
        for app, what in dict(pilot.live).items():
            self.hold["a:" + app.lower()] = what
        for sid, what in live.items():
            if sid == "ceo":
                self.hold["fairy"] = what
            else:
                self.hold["s:" + sid] = what
        if "ceo" not in live and not self.thinking:
            self.hold.pop("fairy", None)
        if live != self._last_live:
            for sid, what in live.items():
                if self._last_live.get(sid) != what and sid != "ceo":
                    nm = next((m["label"] for m in self.meta if m["id"] == "s:" + sid), "직원")
                    self.say(f"{nm}: {what}", "#9be8f2"); self.fire("fairy" if sid not in self._last_live else "s:" + sid, "s:" + sid if sid not in self._last_live else self._job_of(sid), heat=.8, link=False)
            self._last_live = live
        self.heat *= .975
        for nid in self.hold:
            if nid in self.idx:
                self.heat[self.idx[nid]] = max(self.heat[self.idx[nid]], .8 + .2 * math.sin(self._tick_n * .25))
        # 활성 노드에서 이웃으로 번지는 신호 (실제 연결을 따라)
        if self.hold and self._tick_n % 5 == 0 and len(self.ids):
            hot = [k for k in np.nonzero(self.heat > .45)[0] if self.nbr.get(int(k))]
            if hot:
                a = int(random.choice(hot)); b = random.choice(self.nbr[a])
                self.pulses.append({"a": self.ids[a], "b": self.ids[b], "t": 0., "sp": .05, "col": "#bfe3ff", "heat": self.heat[a] * .55})
        for p in self.pulses:
            p["t"] += p["sp"]
            if p["t"] >= 1 and p["b"] in self.idx:
                k = self.idx[p["b"]]; self.heat[k] = max(self.heat[k], p["heat"])
        self.pulses = [p for p in self.pulses if p["t"] < 1]
        for l in self.links:
            l["ttl"] -= .033
        self.links = [l for l in self.links if l["ttl"] > 0 and self._p3(l["a"]) is not None and self._p3(l["b"]) is not None]
        for k in list(self.tmp):
            self.tmp[k]["ttl"] -= .033
            if self.tmp[k]["ttl"] <= 0:
                self.tmp.pop(k)
        # 배경 뉴런의 깜빡임: 한가할 때는 드물게, 일할 때는 활발하게
        rate = 1.3 if self.hold else .12
        while random.random() < rate:
            rate -= 1
            self.amb_p.append([random.randrange(len(self.amb_e)), 0., random.random() < .5])
        for a in self.amb_p:
            a[1] += .06
        self.amb_p = [a for a in self.amb_p if a[1] < 1]
        self.update()

    def _job_of(self, sid):
        for m in self.meta:
            if m["kind"] == "job" and m.get("sub") in ("running", "review"):
                return m["id"]
        return "fairy"

    def _simulate(self):
        n = len(self.ids)
        if self.alpha < .02 or n < 2:
            return
        P = self.pos
        d = P[:, None, :] - P[None, :, :]
        F = (d / ((d ** 2).sum(-1) + .004)[..., None]).sum(1) * .009
        if len(self.edges):
            a, b = self.edges[:, 0], self.edges[:, 1]
            dv = P[b] - P[a]; L = np.linalg.norm(dv, axis=1) + 1e-6
            f = ((L - np.where(self.weak, .55, .40)) * np.where(self.weak, .012, .05))[:, None] * dv / L[:, None]
            np.add.at(F, a, f); np.add.at(F, b, -f)
        F -= P * .004
        self.vel = (self.vel + F) * .82
        sp = np.linalg.norm(self.vel, axis=1, keepdims=True)
        self.vel *= np.minimum(1, .06 / (sp + 1e-9))
        P += self.vel * self.alpha
        r = np.linalg.norm(P / RAD, axis=1, keepdims=True) + 1e-9
        P[:] = np.where(r > 1, P / r, P)                       # 뇌 모양 안에 가둔다
        P[:] = np.where(r < .46, P / r * .46, P)               # 중심(Fairy) 주변은 비워 둔다
        if "fairy" in self.idx:
            P[self.idx["fairy"]] = 0
        self.alpha *= .992

    # ── 그리기 ──
    def _project(self, P):
        cy, sy, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(self.pitch), math.sin(self.pitch)
        x = P[:, 0] * cy + P[:, 2] * sy; z = -P[:, 0] * sy + P[:, 2] * cy
        y = P[:, 1] * cp - z * sp; z = P[:, 1] * sp + z * cp
        s = 3.4 / (3.4 + z)
        R = min(self.width(), self.height()) * .33 * self.zoom
        return self.width() / 2 + x * s * R, self.height() / 2 - y * s * R, s, z

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        active = bool(self.hold)
        # 배경 뉴런 그물
        ax, ay, _, az = self._project(self.amb)
        ez = (az[self.amb_e[:, 0]] + az[self.amb_e[:, 1]]) / 2
        for lo, hi, al in ((.35, 9, 16), (-.35, .35, 30), (-9, -.35, 48)):
            sel = np.nonzero((ez >= lo) & (ez < hi))[0]
            p.setPen(QPen(QColor(130, 180, 255, al + 8 + (14 if active else 0)), 1))
            p.drawLines([QLineF(ax[i], ay[i], ax[j], ay[j]) for i, j in self.amb_e[sel]])
            pts = np.nonzero((az >= lo) & (az < hi))[0]
            p.setPen(QPen(QColor(170, 205, 255, al * 2 + 20), 2.2, Qt.SolidLine, Qt.RoundCap))
            p.drawPoints([QPointF(ax[i], ay[i]) for i in pts])
        for e, t, rev in self.amb_p:
            i, j = self.amb_e[e][::-1] if rev else self.amb_e[e]
            x, y = ax[i] + (ax[j] - ax[i]) * t, ay[i] + (ay[j] - ay[i]) * t
            p.setPen(QPen(QColor(200, 230, 255, int(150 * math.sin(math.pi * t))), 3, Qt.SolidLine, Qt.RoundCap)); p.drawPoint(QPointF(x, y))

        n = len(self.ids)
        if n:
            sx, sy, ss, sz = self._project(self.pos)
        else:
            sx = sy = ss = sz = np.zeros(0)
        self._scr = (sx, sy, ss)
        # 실제 연결
        if len(self.edges):
            a, b = self.edges[:, 0], self.edges[:, 1]
            eh = np.minimum(self.heat[a], self.heat[b])
            cold = eh < .12
            for sel, col in ((cold & self.weak, QColor(140, 180, 255, 34)), (cold & ~self.weak, QColor(160, 200, 255, 88))):
                p.setPen(QPen(col, 1))
                p.drawLines([QLineF(sx[i], sy[i], sx[j], sy[j]) for i, j in self.edges[sel]])
            for k in np.nonzero(~cold)[0]:
                i, j = self.edges[k]; h = min(1., eh[k])
                p.setPen(QPen(QColor(190, 235, 255, int(90 + 165 * h)), 1 + 1.6 * h)); p.drawLine(QLineF(sx[i], sy[i], sx[j], sy[j]))

        def scr(nid):
            if nid in self.idx:
                k = self.idx[nid]; return sx[k], sy[k], ss[k]
            t = self.tmp.get(nid)
            if not t:
                return None
            x, y, s, _ = self._project(t["pos"][None, :]); return x[0], y[0], s[0]

        for l in self.links:
            A, B = scr(l["a"]), scr(l["b"])
            if A and B:
                p.setPen(QPen(QColor(190, 235, 255, int(150 * min(1, l["ttl"] / 2))), 1.2, Qt.DashLine)); p.drawLine(QLineF(A[0], A[1], B[0], B[1]))
        for pu in self.pulses:
            A, B = scr(pu["a"]), scr(pu["b"])
            if not A or not B:
                continue
            c = QColor(pu["col"])
            for back, al, wd in ((.10, 70, 3), (.05, 140, 4.5), (0, 255, 6)):
                t = max(0., pu["t"] - back)
                c.setAlpha(al); p.setPen(QPen(c, wd * (A[2] + B[2]) / 2, Qt.SolidLine, Qt.RoundCap))
                p.drawPoint(QPointF(A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t))

        # 노드 (먼 것부터)
        f = QFont(self.font()); f.setPointSizeF(max(8., f.pointSizeF() * .82)); p.setFont(f)
        labels = []
        top = set(np.argsort(-self.deg)[:8].tolist()) if n else set()
        for k in np.argsort(-sz) if n else []:
            m = self.meta[k]; h = min(1.6, float(self.heat[k])); s = float(ss[k])
            if m["kind"] == "core":
                if self.hide_core:
                    continue
                r = 13 * s
            else:
                r = ({"staff": 6.5, "job": 6, "app": 7, "lesson": 4.2, "self": 4.6}.get(m["kind"], 3.2) + 1.1 * math.sqrt(self.deg[k])) * s * (.8 + .2 * self.zoom)
            col = QColor(m["tint"] or KIND_COL.get(m["kind"], "#9cc2ff"))
            x, y = float(sx[k]), float(sy[k])
            if h > .08:
                g = QRadialGradient(QPointF(x, y), r * (2.6 + 2.2 * h))
                c0 = QColor(col); c0.setAlpha(int(min(255, 190 * h))); c1 = QColor(col); c1.setAlpha(0)
                g.setColorAt(0, c0); g.setColorAt(1, c1); p.setPen(Qt.NoPen); p.setBrush(g)
                p.drawEllipse(QPointF(x, y), r * (2.6 + 2.2 * h), r * (2.6 + 2.2 * h))
            near = max(0., min(1., (1.2 - float(sz[k])) / 2.4))
            body = QColor(col).lighter(100 + int(70 * min(1, h))); body.setAlpha(int(90 + 165 * near))
            p.setPen(QPen(QColor(255, 255, 255, int(60 + 150 * min(1, h))), 1) if h > .3 or k == self._hover else Qt.NoPen)
            p.setBrush(body); p.drawEllipse(QPointF(x, y), r, r)
            if self.hide_core and (x - W / 2) ** 2 + (y - H / 2) ** 2 < (self.core_px + 6) ** 2:
                continue
            if k == self._hover or h > .35 or m["id"] in self.hold or (k in top and near > .45) or m["kind"] in ("staff", "job", "app"):
                labels.append((h + (2 if k == self._hover else 0), x, y, r, m, near))
        for nid, t in self.tmp.items():
            x, y, s = scr(nid); col = QColor(KIND_COL[t["kind"]])
            age = time.time() - t["born"]; a = min(1., age * 3) * min(1., t["ttl"] / 1.5)
            col.setAlpha(int(230 * a)); p.setPen(QPen(col, 1.6)); p.setBrush(QColor(col.red(), col.green(), col.blue(), int(70 * a)))
            r = 8 * s + 1.5 * math.sin(age * 5)
            p.drawEllipse(QPointF(x, y), r, r); p.setBrush(col); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(x, y), 2.5, 2.5)
            p.setPen(col); p.drawText(QPointF(x + r + 5, y + 4), t["label"])
        fm = p.fontMetrics()
        for h, x, y, r, m, near in sorted(labels, key=lambda z: -z[0])[:16]:
            sub = self.hold.get(m["id"], "")
            p.setPen(QColor(255, 255, 255, int(120 + 135 * max(near, min(1, h)))))
            p.drawText(QPointF(x + r + 5, y + 4), m["label"][:22])
            if sub:
                p.setPen(QColor("#7dffd9")); p.drawText(QPointF(x + r + 5, y + 4 + fm.height()), "▸ " + sub[:30])
        # 지금 일어나는 일 (실제 처리 기록)
        if self.compact:
            return
        now = time.time(); y = H - 14
        for t, text, col in reversed(self.lines):
            c = QColor(col); c.setAlpha(int(255 * max(.28, min(1., 1.25 - (now - t) / 40)))); p.setPen(c)
            p.drawText(QPointF(14, y), fm.elidedText(text, Qt.ElideRight, W - 28)); y -= fm.height() + 3
        c = sum(1 for m in self.meta if m["kind"] in ("note", "daily", "self")); l = sum(1 for m in self.meta if m["kind"] == "lesson")
        p.setPen(QColor(157, 180, 234, 200))
        p.drawText(QPointF(14, 22), f"지식 {c} · 배운 것 {l} · 연결 {len(self.edges)}" + ("   ● 작업 중" if active else ""))
        if 0 <= self._hover < n:
            m = self.meta[self._hover]
            p.drawText(QPointF(14, 22 + fm.height() + 2), f"{KIND_KO.get(m['kind'], '')} · {m['label']}" + ("  (클릭: 열기)" if m["path"] else ""))

    # ── 조작: 끌어서 돌리기, 휠로 확대, 클릭으로 열기 ──
    def _hit(self, pos):
        if self._scr is None or not len(self.ids):
            return -1
        sx, sy, _ = self._scr
        d = (sx - pos.x()) ** 2 + (sy - pos.y()) ** 2
        k = int(np.argmin(d))
        return k if d[k] < 14 ** 2 and not (self.hide_core and self.meta[k]["kind"] == "core") else -1

    def mousePressEvent(self, e):
        self._drag = e.position(); self._moved = 0

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            d = e.position() - self._drag; self._drag = e.position(); self._moved += abs(d.x()) + abs(d.y())
            self.yaw += d.x() * .008; self.pitch = max(-1.2, min(1.2, self.pitch - d.y() * .008))
        else:
            h = self._hit(e.position())
            if h != self._hover:
                self._hover = h; self.setCursor(Qt.PointingHandCursor if h >= 0 else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if self._moved < 5:
            k = self._hit(e.position())
            if k >= 0:
                self.heat[k] = 1.2; self.open_node.emit(dict(self.meta[k]))
        self._drag = None

    def wheelEvent(self, e):
        self.zoom = max(.55, min(2.6, self.zoom * (1.1 if e.angleDelta().y() > 0 else .9)))
