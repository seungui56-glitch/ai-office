"""Fairy blue: move Ultron's red/orange theme colours to blue.

Re-runnable after pulling a newer OpenUltron: it only touches theme colours (red to
amber hues) in the files listed below, and leaves greys, greens and other hues alone.
Semantic colours in the HUD (errors, warnings) are not in these files, so they stay.

    python scripts/fairy_recolor.py            # rewrite in place
    python scripts/fairy_recolor.py --check    # list what would change
"""

from __future__ import annotations

import colorsys
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TEXT_FILES = [
    "frontend/public/sentinel/index.html",
    "frontend/public/vision-tracker/index.html",
    "frontend/index.html",
    "frontend/src/components/PhoneHud.tsx",
    "frontend/src/components/PhoneLink.tsx",
    "frontend/src/components/PhoneSettings.tsx",
    "frontend/src/components/PhoneSetup.tsx",
    "frontend/src/components/PhoneUpdate.tsx",
    "frontend/src/components/PhoneVision.tsx",
    "frontend/src/components/VisionMode.tsx",
    "frontend/src/lib/neuralSphere.ts",
]
# By hand, because they also hold error/warning colours that must stay: the theme tokens
# in frontend/src/pages/UltronPage.tsx (ACCENTS 'fairy' is the default), the orb colours in
# src/ultron/ultron_desktop.py, cursor_render.py (RED) and pilot_pill.py ("busy").
IMAGES = [
    "src/ultron/widget_orb/*.webp",
    "frontend/public/*.png",
    "frontend/public/favicon.ico",
    "android/src-tauri/icons/**/*.png",
    "android/src-tauri/gen/android/app/src/main/res/**/*.png",
    "desktop/src-tauri/icons/**/*.png",
    "assets/*.ico",
]


def is_theme(h: float, s: float, v: float) -> bool:
    """Red through amber, coloured enough to be a theme colour (hue in degrees)."""
    return s >= 0.25 and v >= 0.04 and (h >= 330 or h <= 50)


def to_blue(h: float) -> float:
    """330..360 and 0..50 degrees -> 195..235: red becomes Fairy blue, amber turns cyan."""
    signed = h - 360 if h >= 330 else h  # -30..50
    return (215 - signed * 0.4) % 360


def shift_rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if not is_theme(h * 360, s, v):
        return r, g, b
    nr, ng, nb = colorsys.hsv_to_rgb(to_blue(h * 360) / 360, s, v)
    return round(nr * 255), round(ng * 255), round(nb * 255)


_HEX = re.compile(r"(?<![\w&])#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_TUPLE = re.compile(r"\((\s*\d{1,3}\s*),(\s*\d{1,3}\s*),(\s*\d{1,3}\s*)\)")


def recolor_text(text: str) -> str:
    def hex_sub(m: re.Match) -> str:
        code = m.group(1)
        full = "".join(c * 2 for c in code) if len(code) == 3 else code
        r, g, b = (int(full[i : i + 2], 16) for i in (0, 2, 4))
        nr, ng, nb = shift_rgb(r, g, b)
        if (nr, ng, nb) == (r, g, b):
            return m.group(0)
        out = f"{nr:02x}{ng:02x}{nb:02x}"
        return "#" + (out.upper() if code.isupper() else out)

    def tuple_sub(m: re.Match) -> str:
        vals = [int(x) for x in m.groups()]
        if max(vals) > 255 or max(vals) < 60:  # not a colour, or too dark to matter
            return m.group(0)
        nr, ng, nb = shift_rgb(*vals)
        if (nr, ng, nb) == tuple(vals):
            return m.group(0)
        return f"({nr}, {ng}, {nb})"

    return _TUPLE.sub(tuple_sub, _HEX.sub(hex_sub, text))


def _shift_frame(rgba):
    """One RGBA frame (PIL image) -> (recoloured RGBA image, whether anything changed)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(rgba).astype(np.float32) / 255
    rgb, alpha = a[..., :3], a[..., 3:]
    mx, mn = rgb.max(-1), rgb.min(-1)
    v, d = mx, mx - mn
    s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.zeros_like(mx)
    nz = d > 1e-6
    rm = nz & (mx == r)
    gm = nz & (mx == g) & ~rm
    bm = nz & ~rm & ~gm
    h[rm] = ((g - b)[rm] / d[rm]) % 6
    h[gm] = (b - r)[gm] / d[gm] + 2
    h[bm] = (r - g)[bm] / d[bm] + 4
    h = h * 60
    theme = (s >= 0.25) & (v >= 0.04) & ((h >= 330) | (h <= 50))
    if not theme.any():
        return rgba, False
    signed = np.where(h >= 330, h - 360, h)
    nh = np.where(theme, (215 - signed * 0.4) % 360, h) / 60
    c = v * s
    x = c * (1 - np.abs(nh % 2 - 1))
    m = v - c
    z = np.zeros_like(c)
    i = np.floor(nh).astype(int) % 6
    out = np.select(
        [i[..., None] == k for k in range(6)],
        [
            np.stack(t, -1)
            for t in ((c, x, z), (x, c, z), (z, c, x), (z, x, c), (x, z, c), (c, z, x))
        ],
    ) + m[..., None]
    out = np.where(theme[..., None], out, rgb)
    res = np.concatenate([out, alpha], -1) * 255
    return Image.fromarray(res.round().astype("uint8"), "RGBA"), True


def recolor_image(path: Path) -> bool:
    from PIL import Image, ImageSequence

    img = Image.open(path)
    fmt = img.format
    frames, durations, changed = [], [], False
    for fr in ImageSequence.Iterator(img):
        out, did = _shift_frame(fr.convert("RGBA"))
        frames.append(out)
        durations.append(fr.info.get("duration", img.info.get("duration", 40)))
        changed |= did
    if not changed:
        return False
    first = frames[0]
    if len(frames) == 1 and img.mode in ("RGB", "L"):
        first = first.convert(img.mode)
    save: dict = {"format": fmt}
    if fmt == "ICO":
        save["sizes"] = sorted(img.info.get("sizes") or {img.size})
    if fmt == "WEBP":
        save.update(quality=90, method=6)  # lossless doubles the orb animations
    if len(frames) > 1:
        save.update(save_all=True, append_images=frames[1:], duration=durations, loop=img.info.get("loop", 0))
    first.save(path, **save)
    return True


def main(argv: list[str]) -> int:
    check = "--check" in argv
    changed = []
    for rel in TEXT_FILES:
        p = ROOT / rel
        if not p.exists():
            continue
        old = p.read_text(encoding="utf-8")
        new = recolor_text(old)
        if new != old:
            changed.append(rel)
            if not check:
                p.write_text(new, encoding="utf-8")
    for pattern in IMAGES:
        for p in sorted(ROOT.glob(pattern)):
            if check:
                changed.append(str(p.relative_to(ROOT)) + " (image)")
            elif recolor_image(p):
                changed.append(str(p.relative_to(ROOT)))
    print("\n".join(changed) or "nothing to change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
