"""Builds public/bg/impressions.svg: the pressed-in handwriting left on a bill-book page by the copy above it.

Text is converted to outlines from Kalam (Indian Type Foundry, SIL Open Font License), so no font loads at runtime.
Run: python scripts/render-impressions.py path/to/Kalam-Regular.ttf path/to/Kalam-Bold.ttf   (needs fonttools)
"""

import re
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

W, H = 1600, 1000
regular, bold = (TTFont(p) for p in sys.argv[1:3])

# (text, x, y baseline, size px, rotation deg, bold)
LINES = [
    ("No. 2417", 1310, 96, 44, 0, False),
    ("Keyboard replacement", 96, 190, 62, -3, False),
    ("₹1,500/-", 960, 270, 150, -6, True),
    ("Service charge   300", 132, 312, 54, -2, False),
    ("30/12/26", 84, 560, 52, -1, False),
    ("3 months warranty", 560, 640, 50, -3, False),
    ("Total 1800/-", 1020, 830, 118, -5, True),
    ("Recd. with thanks", 132, 880, 56, -4, False),
    ("Ravi K.", 640, 950, 92, -8, False),
]


def text_path(font: TTFont, text: str, size: float) -> tuple[str, float]:
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    scale = size / font["head"].unitsPerEm
    pen = SVGPathPen(glyphs)
    x = 0.0
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            continue
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, 0)))
        x += glyphs[name].width * scale
    return pen.getCommands(), x


parts = []
for text, x, y, size, rot, heavy in LINES:
    d, _ = text_path(bold if heavy else regular, text, size)
    parts.append(f'<path transform="translate({x} {y}) rotate({rot})" d="{d}"/>')

# A ghost of the PAKKA stamp: double ring and the word, slightly tilted.
stamp_d, stamp_w = text_path(bold, "PAKKA", 64)
parts.append(
    '<g transform="translate(760 430) rotate(-11)" fill="none" stroke="#000">'
    '<ellipse rx="150" ry="74" stroke-width="7"/><ellipse rx="134" ry="60" stroke-width="3"/></g>'
)
parts.append(f'<path transform="translate(760 430) rotate(-11) translate({-stamp_w / 2:.1f} 22)" d="{stamp_d}"/>')
# The pen stroke under the total.
parts.append('<path d="M1010 862 C1150 846 1330 850 1480 832" fill="none" stroke="#000" stroke-width="5" stroke-linecap="round"/>')

svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" fill="#000">{"".join(parts)}</svg>'
svg = re.sub(r"(\d+\.\d)\d+", r"\1", svg)  # one decimal is plenty at this scale
out = Path(__file__).resolve().parent.parent / "public" / "bg" / "impressions.svg"
out.write_text(svg)
print(f"wrote {out} ({len(svg)} bytes)")
