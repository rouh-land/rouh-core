"""The stand-in for OpenAI's pictures.

Enough of the Images API, `POST /v1/images/generations` and
`POST /v1/images/edits`, to be the far end of `rouh/imaging_openai.py`:

- A picture is a mosaic of coloured squares whose colours come from the words
  it was asked for, so two prompts give two pictures, at exactly the size
  asked for. Streamed, each rough preview is the same mosaic in bigger
  squares, so the page is seen sharpening.
- An edit with a mask repaints only where the mask is transparent, in a colour
  of the prompt's own, and leaves every other pixel of the picture it was
  handed as it was: a screenshot shows whether the area painted in the editor
  is the area that arrived. With no mask the whole picture is tinted. Sunburst
  with a mask gives the area back black and tints the rest, which is what the
  real `gpt-image-2.5-sunburst` did every time it was asked on 26 September
  2026 (`rouh/imaging_openai.py`).
- It refuses what the real API refuses: an unknown model, a size the model
  cannot draw, a quality it does not have, a transparent JPEG, `n` out of
  range, and a mask that is not a PNG the size of the picture.
- `background: transparent` is drawn as a round cut-out on nothing, and
  `OPAQUEPICTURE` in the prompt draws it on a flat dark backdrop instead, as a
  model that ignores the setting does.
- `REFUSEPICTURE` in the prompt is refused as the safety system refuses one,
  `SLOWPICTURE` takes a second and a half between previews, so the picture
  can be watched arriving, and `BROKENPICTURE` breaks the stream before the
  finished picture.
- Every request is written to the record directory as `image-...json`: the
  JSON body, or an edit's form fields with each file's size and dimensions.

`fake_openai.build_app` adds both routes (`_add_pictures`); what they refuse is in `fake_openai_rules.py`.
"""
from __future__ import annotations

import base64
import hashlib
import itertools
import json
import os
import re
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from .fake_openai_events import _sse
from .fake_openai_rules import _error, _picture_refuses


def _size_of(fields: dict, handed=None) -> tuple[int, int]:
    size = str(fields.get("size") or "auto")
    found = re.fullmatch(r"(\d+)x(\d+)", size)
    if found:
        return int(found.group(1)), int(found.group(2))
    if handed is not None:
        return handed.size
    return 1024, 1024


def _hue_of(words: str) -> float:
    return int(hashlib.sha256(words.encode()).hexdigest()[:6], 16) / 0xFFFFFF


#: Each request draws its own picture from the same words, as the real model
#: does, so a set of four is four pictures to pick from.
_drawings = itertools.count()


def _mosaic(size: tuple[int, int], words: str, square: int):
    """The stand-in's picture: squares of colour out of the words, `square`
    pixels across, so a rough preview is the same picture in bigger squares."""
    import colorsys

    from PIL import Image

    w, h = size
    cols, rows = max(1, -(-w // square)), max(1, -(-h // square))
    small = Image.new("RGB", (cols, rows))
    hue = _hue_of(words)
    pixels = []
    for y in range(rows):
        for x in range(cols):
            t = (x / max(1, cols - 1) + y / max(1, rows - 1)) / 2
            r, g, b = colorsys.hsv_to_rgb((hue + 0.35 * t) % 1.0, 0.55 + 0.35 * t, 0.95 - 0.4 * t)
            pixels.append((int(r * 255), int(g * 255), int(b * 255)))
    small.putdata(pixels)
    return small.resize((cols * square, rows * square), Image.NEAREST).crop((0, 0, w, h))


def _png(picture) -> bytes:
    import io

    out = io.BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()


def _drawn(fields: dict, square: int, handed=None, mask=None):
    """One picture, finished or rough: new, tinted all over, or repainted where
    the mask lets it be."""
    from PIL import Image

    words = str(fields.get("prompt") or "")
    size = _size_of(fields, handed)
    fresh = _mosaic(size, words, square)
    if handed is None:
        return fresh
    base = handed.convert("RGBA").resize(size)
    fresh = fresh.convert("RGBA")
    if mask is not None:
        # Transparent in the mask is where the picture may change.
        alpha = mask.convert("RGBA").resize(size).getchannel("A")
        where = alpha.point(lambda a: 255 if a == 0 else 0)
        if str(fields.get("model") or "").startswith("gpt-image-2.5-sunburst"):
            base = Image.blend(base, fresh, 0.45)
            base.paste((0, 0, 0, 255), (0, 0) + size, where)
            return base
        base.paste(fresh, (0, 0), where)
        return base
    return Image.blend(base, fresh, 0.45)


def _clear(fields: dict, picture):
    """The picture on the background asked for.

    `background: transparent` gives the mosaic in a round shape with nothing
    around it, fully transparent, the way a model that heeds it draws a cut-out
    subject. `OPAQUEPICTURE` in the prompt is a model that does not heed it: the
    same round mosaic on a flat dark backdrop painted into every pixel, which is
    what the real Sunburst gave back on 8 November 2026 (`imaging.ensure_transparent`).
    """
    from PIL import Image, ImageDraw

    if fields.get("background") != "transparent":
        return picture
    w, h = picture.size
    shape = Image.new("L", (w, h), 0)
    ImageDraw.Draw(shape).ellipse((w * 0.2, h * 0.2, w * 0.8, h * 0.8), fill=255)
    if "OPAQUEPICTURE" in str(fields.get("prompt") or ""):
        out = Image.new("RGB", (w, h), (18, 30, 52))
        out.paste(picture.convert("RGB"), (0, 0), shape)
        return out
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(picture.convert("RGBA"), (0, 0), shape)
    return out


def _image_of(data: bytes):
    import io

    from PIL import Image

    try:
        picture = Image.open(io.BytesIO(data))
        picture.load()
        return picture
    except Exception:                                   # noqa: BLE001 - not a picture
        return None


def _add_pictures(app: FastAPI, record_dir: str) -> None:
    """`/v1/images/generations` and `/v1/images/edits` (see the top of the file)."""

    def record(kept: dict) -> None:
        name = f"image-{time.time():.6f}-{len(os.listdir(record_dir)):03d}.json"
        with open(os.path.join(record_dir, name), "w") as fh:
            json.dump(kept, fh, indent=1)

    def answer(fields: dict, kind: str, handed=None, mask=None):
        words = str(fields.get("prompt") or "")
        fields = dict(fields, prompt=f"{words} #{next(_drawings)}")
        if "REFUSEPICTURE" in words:
            return _error(400, "Your request was rejected as a result of our safety system. "
                               "Your request may contain content that is not allowed by our "
                               "safety system.", code="moderation_blocked")
        n = int(fields.get("n") or 1)
        size = "x".join(map(str, _size_of(fields, handed)))
        quality = str(fields.get("quality") or "auto")
        quality = "medium" if quality == "auto" else quality
        background = str(fields.get("background") or "auto")
        background = "opaque" if background == "auto" else background
        common = {"background": background, "output_format": str(fields.get("output_format")
                                                                  or "png"),
                  "quality": quality, "size": size}
        usage = {"input_tokens": 20 + len(words.split()) + (1500 if handed is not None else 0),
                 "input_tokens_details": {"text_tokens": 20 + len(words.split()),
                                          "image_tokens": 1500 if handed is not None else 0},
                 "output_tokens": 4160, "total_tokens": 0}
        usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
        stream = str(fields.get("stream")).lower() == "true"
        if not stream:
            data = [{"b64_json": base64.b64encode(_png(_clear(fields, _drawn(fields, 16, handed, mask))))
                     .decode()} for _ in range(n)]
            return JSONResponse({"created": int(time.time()), "data": data, "usage": usage,
                                 **common})
        partials = max(0, min(3, int(fields.get("partial_images") or 0)))
        slow = 1.5 if "SLOWPICTURE" in words else 0.2
        broken = "BROKENPICTURE" in words

        def events():
            for index in range(partials):
                time.sleep(slow)
                rough = _png(_clear(fields, _drawn(fields, (128, 48, 24)[index], handed, mask)))
                yield _sse({"type": f"{kind}.partial_image", "partial_image_index": index,
                            "b64_json": base64.b64encode(rough).decode(),
                            "created_at": int(time.time()), **common})
            time.sleep(slow)
            if broken:
                yield _sse({"type": "error", "error": {
                    "type": "server_error", "code": "server_error",
                    "message": "The server had an error while processing your request."}})
                return
            done = _png(_clear(fields, _drawn(fields, 16, handed, mask)))
            yield _sse({"type": f"{kind}.completed", "b64_json": base64.b64encode(done).decode(),
                        "created_at": int(time.time()), "usage": usage, **common})

        return StreamingResponse(events(), media_type="text/event-stream")

    @app.post("/v1/images/generations")
    async def generations(request: Request):
        raw = await request.body()
        try:
            fields = json.loads(raw)
        except ValueError:
            fields = {}
        record({"endpoint": "generations", **fields})
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return _error(401, "You didn't provide an API key.", code="invalid_api_key")
        why = _picture_refuses(fields)
        if why:
            return _error(400, why)
        return answer(fields, "image_generation")

    @app.post("/v1/images/edits")
    async def edits(request: Request):
        form = await request.form()
        fields: dict = {}
        files: dict = {}
        for key, value in form.multi_items():
            if hasattr(value, "read"):
                data = await value.read()
                picture = _image_of(data)
                files.setdefault(key.removesuffix("[]"), []).append((data, picture))
            else:
                fields[key] = value
        kept = dict(fields)
        for key, got in files.items():
            kept[key] = [{"bytes": len(d), "size": list(p.size) if p else None,
                          "format": p.format if p else None} for d, p in got]
        record({"endpoint": "edits", **kept})
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return _error(401, "You didn't provide an API key.", code="invalid_api_key")
        why = _picture_refuses(fields)
        handed = [p for _d, p in files.get("image", [])]
        if why is None and not handed:
            why = "Missing required parameter: 'image'."
        if why is None and any(p is None for p in handed):
            why = "Invalid image file or mode for image 1, please check your image file."
        if why is None and len(handed) > 16:
            why = "Too many images: at most 16 may be given."
        mask = None
        if why is None and files.get("mask"):
            mask = files["mask"][0][1]
            if mask is None or mask.format != "PNG":
                why = "Invalid mask image format - mask image must be a PNG."
            elif mask.size != handed[0].size:
                why = (f"Invalid mask image size - the mask ({mask.size[0]}x{mask.size[1]}) "
                       f"must be the same size as the image ({handed[0].size[0]}x"
                       f"{handed[0].size[1]}).")
        if why:
            return _error(400, why)
        return answer(fields, "image_edit", handed[0], mask)
