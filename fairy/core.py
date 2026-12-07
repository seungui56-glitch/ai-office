"""말 한마디 처리의 중심: 학습된 단축 → 로컬 규칙 → (필요할 때만) Claude."""
from __future__ import annotations

import json

from . import actions, brain, router, store, vault


def to_json(o):
    return json.loads(json.dumps(o, ensure_ascii=False, default=str))


def handle(text: str) -> dict:
    text = text.strip()[:2000]
    cmds = router.route(text)
    if cmds is not None:
        results, source = [], "local"
        for c in cmds:
            if c.get("learned"):
                source = "learned"
            if c["action"] == "_say":
                results.append({"ok": True, "say": c["args"]["text"], "action": "_say"})
            else:
                results.append(actions.execute(c["action"], c.get("args")))
        store.add_usage(local=1)
        out = {"say": " ".join(r["say"] for r in results), "source": source,
               "executed": [{"action": r["action"], "ok": r["ok"]} for r in results if r["action"] != "_say"]}
        for r in results:
            out.update({k: r[k] for k in ("show_note", "show_search") if k in r})
    else:
        out = brain.think(router.strip_wake(text))
        out["source"] = "claude"
    vault.log_exchange(text, out["say"], out["source"])
    return to_json(out)
