"""지식 그래프: 볼트 노트 + 오피스 누적 지식 + 직원 + 진행 중 업무를 노드와 연결로 묶는다 (3D 뇌 화면의 재료)."""
from __future__ import annotations

import re

from . import config, store, vault

MAX_NODES = 420
_TAGS = re.compile(r"^tags:\s*\[([^\]]*)\]", re.M)
_TOK = re.compile(r"[0-9A-Za-z가-힣]{2,}")


def build() -> dict:
    from . import office
    nodes: dict[str, dict] = {"fairy": {"id": "fairy", "label": "Fairy", "kind": "core", "path": "", "tint": ""}}
    index = {"fairy": "fairy", "페어리": "fairy"}
    texts: dict[str, str] = {}
    edges: dict[tuple, bool] = {}          # (a, b) → 약한 연결인가

    def link(a, b, weak=False):
        if a != b and a in nodes and b in nodes:
            k = (a, b) if a < b else (b, a)
            edges[k] = edges.get(k, True) and weak

    files = sorted((p for p in vault._all_files() if "Log" not in p.relative_to(config.VAULT).parts),
                   key=lambda p: -p.stat().st_mtime)[:MAX_NODES - 60]
    for p in files:
        top = p.relative_to(config.VAULT).parts[0]
        kind = "daily" if top == "Daily" else "self" if top == "Fairy" else "note"
        nid = "n:" + p.stem.lower()
        nodes[nid] = {"id": nid, "label": p.stem, "kind": kind, "path": str(p), "tint": ""}
        index.setdefault(p.stem.lower(), nid)
        try:
            texts[nid] = p.read_text(encoding="utf-8")
        except OSError:
            texts[nid] = ""
    st = office.load()
    for x in st["staff"]:
        nid = "s:" + x["id"]
        sp = office.KNOW / "Staff" / f"{vault.safe_title(x['name'])}.md"
        nodes[nid] = {"id": nid, "label": x["name"], "kind": "staff", "path": str(sp) if sp.exists() else "", "tint": x["tint"],
                      "sub": x["role"]}
        index[x["name"].lower()] = nid
    for p in sorted((office.KNOW / "Lessons").glob("*.md"), key=lambda p: -p.stat().st_mtime)[:160]:
        nid = "k:" + p.stem.lower()
        nodes[nid] = {"id": nid, "label": re.sub(r"^\d{4}-\d{2}-\d{2} ", "", p.stem), "kind": "lesson", "path": str(p), "tint": ""}
        index.setdefault(p.stem.lower(), nid)
        try:
            texts[nid] = p.read_text(encoding="utf-8")
        except OSError:
            texts[nid] = ""
    for name, a in store.apps().items():                 # 연결된 앱
        nodes["a:" + name.lower()] = {"id": "a:" + name.lower(), "label": name, "kind": "app", "path": "", "tint": "", "sub": a.get("desc", "")}
        index.setdefault(name.lower(), "a:" + name.lower())
    for j in st["jobs"]:
        if j["status"] in ("queued", "running", "waiting", "review"):
            nid = "j:" + j["id"]
            nodes[nid] = {"id": nid, "label": j["title"], "kind": "job", "path": "", "tint": "", "sub": j["status"]}

    for nid, text in texts.items():                      # [[위키링크]] = 강한 연결
        for l in vault.LINK.findall(text):
            link(nid, index.get(l.strip().lower(), ""))
    for nid, n in nodes.items():
        if n["kind"] in ("self", "staff", "job", "app"):
            link(nid, "fairy")
    for j in st["jobs"]:
        for stp in j["steps"]:
            link("j:" + j["id"], "s:" + stp["staff_id"])
    days = sorted(n for n, m in nodes.items() if m["kind"] == "daily")
    for a, b in zip(days, days[1:]):                     # 하루하루는 시간순으로 이어진다
        link(a, b, weak=True)

    deg: dict[str, int] = {}
    for a, b in edges:
        deg[a] = deg.get(a, 0) + 1; deg[b] = deg.get(b, 0) + 1
    toks = {}
    for nid, text in texts.items():                      # 덜 연결된 노트는 제목·태그가 겹치는 노트와 약하게 잇는다
        m = _TAGS.search(text)
        tags = {t.strip().lower() for t in m.group(1).split(",") if t.strip()} if m else set()
        toks[nid] = {t.lower() for t in _TOK.findall(nodes[nid]["label"]) if not t.isdigit()} | (tags - {"lesson", "daily"})
    ids = list(toks)
    for a in ids:
        if deg.get(a, 0) >= 3 or not toks[a]:
            continue
        best = sorted(((len(toks[a] & toks[b]), b) for b in ids if b != a and toks[a] & toks[b]), reverse=True)[:2]
        for _, b in best:
            link(a, b, weak=True)
    return {"nodes": list(nodes.values()), "edges": [(a, b, w) for (a, b), w in edges.items()]}
