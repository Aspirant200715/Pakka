"""Builds public/bg/impressions.svg: the pressed-in handwriting left on a bill-book page by the copy above it.

Text is converted to outlines, so no font loads at runtime. Fonts (all SIL Open Font License): Kalam for Latin and
Devanagari, Galada for Bengali, Mallanna for Telugu, Mogra for Gujarati. Indian scripts are shaped with HarfBuzz so
vowel signs and conjuncts sit where they should.
Run: python scripts/render-impressions.py Kalam-Regular.ttf Kalam-Bold.ttf Galada-Regular.ttf Mallanna-Regular.ttf \
     Mogra-Regular.ttf   (needs fonttools and uharfbuzz)
"""

import re
import sys
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
import uharfbuzz as hb

W, H = 1600, 1000
regular, bold = (TTFont(p) for p in sys.argv[1:3])
SCRIPT_FONTS = dict(zip(("kalam", "galada", "mallanna", "mogra"), (sys.argv[1], *sys.argv[3:6])))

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

# The same bill book, written in other languages: (text, x, y, size, rotation, font).
INDIC = [
    ("वारंटी 3 महीने", 640, 84, 48, -2, "kalam"),
    ("कुल 1800", 110, 462, 60, -3, "kalam"),
    ("ধন্যবাদ", 1190, 560, 76, -4, "galada"),
    ("మొత్తం 1800", 150, 760, 64, -2, "mallanna"),
    ("આભાર", 1250, 985, 64, -6, "mogra"),
]


def shaped_path(path: str, text: str, size: float) -> str:
    """Outlines for text shaped by HarfBuzz (glyph order, vowel signs and conjuncts as a reader expects)."""
    font = TTFont(path)
    glyphs = font.getGlyphSet()
    hb_font = hb.Font(hb.Face(hb.Blob.from_file_path(path)))
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(hb_font, buf, {})
    scale = size / font["head"].unitsPerEm
    pen = SVGPathPen(glyphs)
    x = 0.0
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions, strict=True):
        name = font.getGlyphName(info.codepoint)
        dx, dy = (x + pos.x_offset * scale), -pos.y_offset * scale
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, dx, dy)))
        x += pos.x_advance * scale
    return pen.getCommands()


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

for text, x, y, size, rot, key in INDIC:
    parts.append(f'<path transform="translate({x} {y}) rotate({rot})" d="{shaped_path(SCRIPT_FONTS[key], text, size)}"/>')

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
