"""Generate Partitur logo SVGs (wordmark outlined from Space Grotesk 600)."""
import sys
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

font_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)

INK, PAPER, ACCENT = "#15171C", "#F5F6F8", "#E8833A"

# --- mark geometry (viewBox units 200x100) ---
LINES_Y = [20, 35, 50, 65, 80]
# (cx, cy, rotation)
KEYS = [
    (18, 57.5, 0), (34, 35, 0), (50, 27.5, 0), (66, 42.5, 0), (82, 50, 0),
    (70, 72.5, 20), (86, 80, 20),
    (118, 50, 0), (134, 42.5, 0), (150, 27.5, 0), (166, 35, 0), (182, 57.5, 0),
    (114, 80, -20), (130, 72.5, -20),
]
ACCENT_INDEX = 2  # left middle finger, highest note
K, R = 13, 3.5


def key_rect(cx, cy, rot, extra=""):
    t = f' transform="rotate({rot} {cx} {cy})"' if rot else ""
    return (f'<rect x="{cx - K / 2}" y="{cy - K / 2}" width="{K}" height="{K}" '
            f'rx="{R}"{t}{extra}/>')


def mark(ink, uid, dx=0.0, dy=0.0, scale=1.0, line_w=2.4):
    mask_keys = "".join(key_rect(cx, cy, r, ' fill="#000" stroke="#000" stroke-width="5"')
                        for cx, cy, r in KEYS)
    lines = "".join(f'<line x1="6" y1="{y}" x2="194" y2="{y}"/>' for y in LINES_Y)
    keys = "".join(key_rect(cx, cy, r, f' fill="{ACCENT}"' if i == ACCENT_INDEX else "")
                   for i, (cx, cy, r) in enumerate(KEYS))
    return (
        f'<g transform="translate({dx} {dy}) scale({scale})">'
        f'<defs><mask id="m-{uid}" maskUnits="userSpaceOnUse" x="0" y="0" width="200" height="100">'
        f'<rect width="200" height="100" fill="#fff"/>{mask_keys}</mask></defs>'
        f'<g mask="url(#m-{uid})" stroke="{ink}" stroke-opacity="0.35" stroke-width="{line_w}" '
        f'stroke-linecap="round">{lines}</g>'
        f'<g fill="{ink}">{keys}</g></g>'
    )


# --- wordmark outlines ---
vf = TTFont(font_path)
font = instancer.instantiateVariableFont(vf, {"wght": 600})
upm = font["head"].unitsPerEm
gs = font.getGlyphSet()
cmap = font.getBestCmap()
hmtx = font["hmtx"]
xh = font["OS/2"].sxHeight


def wordmark(text, size, x, baseline, fill, tracking=-0.035):
    s = size / upm
    pen = SVGPathPen(gs)
    cur = 0.0
    for ch in text:
        g = cmap[ord(ch)]
        tp = TransformPen(pen, (s, 0, 0, -s, x + cur * s, baseline))
        gs[g].draw(tp)
        cur += hmtx[g][0] + tracking * upm
    width = (cur - tracking * upm) * s
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>', width


def svg(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.1f} {h:.1f}" '
            f'width="{w:.0f}" height="{h:.0f}" role="img" aria-label="{title}">'
            f'<title>{title}</title>{body}</svg>\n')


# 1/2: mark only (transparent background)
for name, ink in (("partitur-mark.svg", INK), ("partitur-mark-dark.svg", PAPER)):
    (out_dir / name).write_text(svg(200, 100, mark(ink, "a"), "Partitur"))

# 3/4: lockup (mark + wordmark); proportions as on the design canvas
SIZE = 66.0           # wordmark font-size in mark units
GAP = 28.0
pad = 4.0
baseline = 52 + (xh / upm) * SIZE / 2
for name, ink in (("partitur-logo.svg", INK), ("partitur-logo-dark.svg", PAPER)):
    wm, wm_w = wordmark("partitur", SIZE, 200 + GAP, baseline, ink)
    body = mark(ink, "b") + wm
    (out_dir / name).write_text(svg(200 + GAP + wm_w + pad, 100, body, "Partitur"))

# 5: app icon 512x512
icon_mark = mark(PAPER, "c", dx=36, dy=138, scale=2.2, line_w=3.0)
icon = (f'<rect width="512" height="512" rx="116" fill="{INK}"/>{icon_mark}')
(out_dir / "partitur-icon.svg").write_text(svg(512, 512, icon, "Partitur"))

print("ok", sorted(p.name for p in out_dir.iterdir()))
