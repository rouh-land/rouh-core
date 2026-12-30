"""The mark of a link that leaves Rouh, drawn as a font of one letter, and written into the three sheets that use it.

    python -m venv /tmp/f && /tmp/f/bin/pip install fonttools brotli skia-pathops
    /tmp/f/bin/python tools/design/out_mark.py

The mark is the box with an arrow leaving it that Rouh's Guide and Apps draw. It is a letter, not a picture, because
a letter takes the colour and size of the link, is drawn by every browser, and a word joiner before it keeps it on
the line of the word it follows. A picture in a mask was not drawn at all by Safari's engine when it followed the
words like that, and one standing in the line by itself was pushed alone onto the next (30 December 2026).
Run it again only to change the drawing. `python -m rouh.link_guard` holds the three sheets together.
"""
from __future__ import annotations

import base64
import io
import re
from pathlib import Path

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen

SHEETS = ("rouh/static/app.css", "rouh/static/taskbrowser.css", "rouh/static/askai/askai.css")
#: The drawing, in the 24 by 24 box Rouh's icons are drawn in, and how thick its line is.
LINE = 2.4
BEFORE, SCALE, BASE = 230, 38, -15


def drawing() -> pathops.Path:
    path = pathops.Path()
    pen = path.getPen()
    for points in ([(14, 4), (20, 4), (20, 10)], [(20, 4), (11.5, 12.5)]):
        pen.moveTo(points[0])
        for point in points[1:]:
            pen.lineTo(point)
        pen.endPath()
    pen.moveTo((18, 14))
    pen.lineTo((18, 18.5))
    pen.curveTo((18, 19.33), (17.33, 20), (16.5, 20))
    pen.lineTo((5.5, 20))
    pen.curveTo((4.67, 20), (4, 19.33), (4, 18.5))
    pen.lineTo((4, 7.5))
    pen.curveTo((4, 6.67), (4.67, 6), (5.5, 6))
    pen.lineTo((10, 6))
    pen.endPath()
    path.stroke(LINE, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
    path.convertConicsToQuads()
    path.simplify(fix_winding=True)
    return path


def font() -> str:
    glyph = TTGlyphPen(None)
    from fontTools.pens.transformPen import TransformPen
    # Down the screen is up in a font; its foot stands just over the line the words stand on, clear of the underline.
    drawing().draw(TransformPen(Cu2QuPen(glyph, 1.5, reverse_direction=True),
                                (SCALE, 0, 0, -SCALE, BEFORE - 2.8 * SCALE, 21.2 * SCALE - BASE)))
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "joiner", "out"])
    fb.setupCharacterMap({0x2060: "joiner", 0xE000: "out"})
    empty = TTGlyphPen(None).glyph()
    fb.setupGlyf({".notdef": empty, "joiner": empty, "out": glyph.glyph()})
    left = fb.font["glyf"]["out"].xMin
    fb.setupHorizontalMetrics({".notdef": (0, 0), "joiner": (0, 0), "out": (round(BEFORE + 18.4 * SCALE + 30), left)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "Rouh out", "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200, usWinAscent=800, usWinDescent=200)
    fb.setupPost(keepGlyphNames=False)
    fb.font.flavor = "woff2"
    out = io.BytesIO()
    fb.save(out)
    return base64.b64encode(out.getvalue()).decode()


if __name__ == "__main__":
    made = f'src: url("data:font/woff2;base64,{font()}") format("woff2")'
    for sheet in SHEETS:
        at = Path(__file__).resolve().parents[2] / sheet
        text, n = re.subn(r'src: url\("data:font/woff2;base64,[^"]*"\) format\("woff2"\)', made, at.read_text())
        assert n == 1, f"{sheet} has no place for the mark"
        at.write_text(text)
    print(len(made), "characters, in", ", ".join(SHEETS))
