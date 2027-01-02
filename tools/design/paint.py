#!/usr/bin/env python3
"""One picture for a design, painted on this Rouh's own ChatGPT plan, at no cost for each picture.

    python3 tools/design/paint.py out.png < words.txt                     the first picture, which sets the style
    python3 tools/design/paint.py out.png --like first.png < words.txt    another of the same family
    python3 tools/design/paint.py out.png --change first.png < words.txt  the same picture with one thing changed
    python3 tools/design/paint.py --can                                   whether there is a plan to paint on

It asks nothing but the plan (`one/codex_draw.py`), never a paid key. With no plan it says so and exits 3: the
pictures are then drawn in code ("Pictures", in rouh/design/directions.md).
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from one import codex_draw, rules  # noqa: E402

ONCE = "Use your image generation tool exactly once to "
DONE = " Then answer only: done.\n\n"
NEW = ONCE + "draw one picture of what follows, keeping to every word of it and to the shape it asks for." + DONE
LIKE = (ONCE + "draw one NEW picture of what follows. The attached picture shows only the style: the same paints, paper, "
        "colours, edges and hand, as if from one series. Do not copy its content." + DONE)
CHANGE = ONCE + "change the attached picture, keeping its shape and everything that is not named." + DONE


CAN = "Pictures: this Rouh has a ChatGPT plan, so a World is painted, at no cost for each picture (tools/design/paint.py)."
CANNOT = "Pictures: no ChatGPT plan here, so a World is drawn in code, in a tradition that is flat by nature."


def can() -> bool:
    """Whether Codex is here and signed in with a ChatGPT plan."""
    binary = shutil.which("codex") or ""
    try:
        return bool(binary) and asyncio.run(codex_draw.signed_in_with_chatgpt(binary))
    except (OSError, RuntimeError):
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", nargs="?", default="")
    ap.add_argument("--can", action="store_true", help="only say whether there is a plan to paint on")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--like", default="", help="a picture whose style to keep")
    how.add_argument("--change", default="", help="a picture to change")
    a = ap.parse_args(argv)
    if a.can:
        print(CAN if can() else CANNOT)
        return 0
    if not a.out:
        ap.error("say where the picture goes")
    ref = a.like or a.change
    codex_draw.NEW, codex_draw.CHANGE = NEW, LIKE if a.like else CHANGE
    kind = {".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(Path(ref).suffix.lower(), "image/png")
    image = base64.b64encode(Path(ref).read_bytes()).decode() if ref else ""
    try:
        got = asyncio.run(codex_draw.draw(prompt=sys.stdin.read(), image=image, image_type=kind if ref else ""))
    except rules.Refused as exc:
        print(f"No picture: {exc}. Draw it in code instead (rouh/design/directions.md, Pictures).", file=sys.stderr)
        return 3
    Path(a.out).write_bytes(base64.b64decode(got["image"]))
    print(f"{a.out}, in {got['ms'] / 1000:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
