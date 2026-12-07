"""Obsidian 호환 마크다운 볼트. [[위키링크]]로 노트끼리 유기적으로 연결한다."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from . import config, pulse

LINK = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
_BAD = re.compile(r'[\\/:*?"<>|#^\[\]\r\n\t]')


def safe_title(title: str) -> str:
    t = _BAD.sub(" ", str(title)).strip().strip(".")
    t = re.sub(r"\s+", " ", t)[:80]
    return t or "제목 없음"


def _all_files() -> list[Path]:
    config.ensure_dirs()
    return [p for p in config.VAULT.rglob("*.md") if ".fairy" not in p.parts and ".obsidian" not in p.parts]


def find(title: str) -> Path | None:
    t = safe_title(title).lower()
    for p in _all_files():
        if p.stem.lower() == t:
            return p
    return None


def titles() -> list[str]:
    return sorted({p.stem for p in _all_files()})


def _autolink(body: str, self_title: str) -> str:
    """본문에 기존 노트 제목이 나오면 자동으로 [[링크]]를 건다."""
    names = [t for t in titles() if len(t) >= 2 and t != self_title and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", t)]
    for name in sorted(names, key=len, reverse=True)[:400]:
        if name not in body:
            continue
        pat = re.compile(r"(?<!\[\[)(?<![\w가-힣])" + re.escape(name) + r"(?!\]\])")
        parts = re.split(r"(\[\[[^\]]*\]\]|`[^`]*`)", body)
        done = False
        for i in range(0, len(parts), 2):
            if not done and pat.search(parts[i]):
                parts[i] = pat.sub(f"[[{name}]]", parts[i], count=1)
                done = True
        body = "".join(parts)
    return body


def save_note(title: str, content: str, tags: list[str] | None = None, links: list[str] | None = None,
              append: bool = True, folder: str = "Notes") -> dict:
    title = safe_title(title)
    now = datetime.now()
    with config.LOCK:
        body = _autolink(str(content).strip(), title)
        extra = [f"[[{safe_title(l)}]]" for l in (links or []) if f"[[{safe_title(l)}]]" not in body]
        if extra:
            body += "\n\n관련: " + " ".join(extra)
        p = find(title)
        if p and append:
            text = p.read_text(encoding="utf-8").rstrip()
            text += f"\n\n## {now:%Y-%m-%d %H:%M}\n{body}\n"
            created = False
        else:
            p = p or (config.VAULT / folder / f"{title}.md")
            p.parent.mkdir(parents=True, exist_ok=True)
            tg = [re.sub(r"[^\w가-힣/-]", "", str(t)) for t in (tags or [])]
            fm = f"---\ncreated: {now:%Y-%m-%d %H:%M}\ntags: [{', '.join(t for t in tg if t)}]\n---\n\n"
            text = fm + f"# {title}\n\n{body}\n"
            created = True
        p.write_text(text, encoding="utf-8")
    if folder == "Notes":
        daily_append(f"- {now:%H:%M} 노트 {'생성' if created else '추가'}: [[{title}]]")
    pulse.emit("note", title=title, created=created)
    return {"title": title, "created": created, "path": str(p.relative_to(config.VAULT))}


def daily_path(d: datetime | None = None) -> Path:
    d = d or datetime.now()
    return config.VAULT / "Daily" / f"{d:%Y-%m-%d}.md"


def daily_append(line: str, d: datetime | None = None) -> None:
    config.ensure_dirs()
    p = daily_path(d)
    with config.LOCK:
        if not p.exists():
            p.write_text(f"---\ntags: [daily]\n---\n\n# {p.stem}\n\n", encoding="utf-8")
        with p.open("a", encoding="utf-8") as f:
            f.write(line.rstrip() + "\n")


def memo(text: str) -> None:
    daily_append(f"- {datetime.now():%H:%M} {_autolink(text.strip(), '')}")


def log_exchange(user: str, fairy: str, source: str) -> None:
    p = config.VAULT / "Fairy" / "Log" / f"{datetime.now():%Y-%m-%d}.md"
    config.ensure_dirs()
    with config.LOCK, p.open("a", encoding="utf-8") as f:
        f.write(f"- {datetime.now():%H:%M} **나**: {user}\n  - **Fairy**({source}): {fairy[:600]}\n")


def read_note(title: str) -> dict | None:
    p = find(title)
    if not p:
        return None
    text = p.read_text(encoding="utf-8")
    me = p.stem
    back = []
    for q in _all_files():
        if q == p:
            continue
        try:
            if any(l.strip().lower() == me.lower() for l in LINK.findall(q.read_text(encoding="utf-8"))):
                back.append(q.stem)
        except OSError:
            pass
    return {"title": me, "content": text, "links": sorted(set(l.strip() for l in LINK.findall(text))),
            "backlinks": sorted(back), "path": str(p.relative_to(config.VAULT))}


def search(query: str, limit: int = 8) -> list[dict]:
    words = [w.lower() for w in re.split(r"\s+", query.strip()) if w]
    out = []
    for p in _all_files():
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        low = text.lower()
        score = sum(low.count(w) + 5 * (w in p.stem.lower()) for w in words) if words else 1
        if score <= 0:
            continue
        snippet = ""
        for w in words:
            i = low.find(w)
            if i >= 0:
                snippet = text[max(0, i - 40): i + 100].replace("\n", " ")
                break
        out.append({"title": p.stem, "folder": p.parent.name, "score": score, "snippet": snippet,
                    "mtime": p.stat().st_mtime})
    out.sort(key=(lambda x: (-x["score"], -x["mtime"])) if words else (lambda x: -x["mtime"]))
    return out[:limit]


_STOP = set("오늘 내일 모레 어제 지금 이번 다음 그리고 그래서 뭐야 뭐지 어때 해줘 해주세요 알려줘 알려 정리 관련 대해 대한 페어리 좀 것 수 거 저장 메모 노트".split())
_JOSA = re.compile(r"(으로|에서|에게|한테|까지|부터|이랑|하고|은|는|이|가|을|를|에|의|로|와|과|도|만|랑)$")


def related(text: str, limit: int = 5) -> list[str]:
    """말한 내용과 이어지는 기존 노트를 찾는다 (조사 제거 후 제목·본문 대조). 대화 기록(Log)은 제외."""
    words = set()
    for w in re.findall(r"[0-9A-Za-z가-힣]{2,}", text.lower()):
        w2 = _JOSA.sub("", w)
        for x in (w, w2):
            if len(x) >= 2 and x not in _STOP and not x.isdigit():
                words.add(x)
    if not words:
        return []
    out = []
    for p in _all_files():
        if "Log" in p.parts:
            continue
        try:
            low = p.read_text(encoding="utf-8").lower()
        except OSError:
            continue
        stem = p.stem.lower()
        score = sum(6 * (w in stem) + min(3, low.count(w)) for w in words)
        if score >= 3:
            out.append((score, p.stat().st_mtime, p.stem))
    return [t for _, _, t in sorted(out, reverse=True)[:limit]]


def read_special(name: str) -> str:
    p = config.VAULT / "Fairy" / f"{name}.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def remember(fact: str, name: str = "Profile") -> None:
    """사용자에 대해 배운 사실 → Fairy/Profile.md (Fairy가 진화하는 기억)."""
    config.ensure_dirs()
    p = config.VAULT / "Fairy" / f"{name}.md"
    with config.LOCK:
        if not p.exists():
            head = {"Profile": "Fairy가 마스터에 대해 배운 것", "Goals": "마스터의 목표와 방향"}.get(name, name)
            p.write_text(f"# {head}\n\n", encoding="utf-8")
        with p.open("a", encoding="utf-8") as f:
            f.write(f"- ({datetime.now():%Y-%m-%d}) {fact.strip()}\n")
