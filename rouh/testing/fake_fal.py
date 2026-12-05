"""A stand-in for fal's picture models, so a picture drawn from the person's own is driven for real.

The same idea as `fake_openai.py`'s pictures: `rouh/imaging_fal.py` asks fal by plain HTTP, and
a test that patched the client would prove only that Rouh meant to send something. So this is
a real HTTP server that answers `POST /<model>` and `POST /<model>/edit` the way
fal's own synchronous endpoint does: `images`, each a link to a picture this server keeps, with
its size. Point `ROUH_FAL_BASE_URL` at it and give Rouh a `test-...` key as `FAL_KEY`; every
request lands in the record directory as `fal-...json`, with each picture handed in kept as its
type, its length and its size, never its bytes.

How it draws, so a screen shows what was handed in:

- A new picture is squares of colour out of the words, the shape asked for.
- One drawn from pictures has the first picture handed in under the colour, and every one
  after it laid in a row along the bottom, each in a white frame, so the person sees their
  logo or their photo kept in it.
- `REFUSEPICTURE` in the words is refused with 422, as fal's safety checker does. An `/edit`
  with no `image_urls` is refused as fal refuses it. A key that is not `test-...` is 401.

    python -m rouh.testing.fake_fal --port 8098 --record /tmp/requests
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import io
import itertools
import json
import os
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

#: Each shape fal is asked for, as the size this draws.
RATIOS = {"1:1": (1024, 1024), "3:2": (1248, 832), "2:3": (832, 1248), "16:9": (1344, 768),
          "9:16": (768, 1344)}
SIZES = {"square_hd": (1024, 1024), "square": (512, 512), "landscape_4_3": (1024, 768),
         "portrait_4_3": (768, 1024), "landscape_16_9": (1024, 576),
         "portrait_16_9": (576, 1024)}
#: The most pictures each takes to draw from, as fal and the models' makers say: the three of
#: references, and the ones the Models page's choice added (GPT Image 2.6, Nano Banana 2.1,
#: FLUX 3.1 and its Fast, FLUX 3 Klein), which fal serves at `.../text-to-image` and
#: `.../edit` or `.../edit-image` (`imaging_fal.PATHS`).
MOST_HANDED = {"fal-ai/nano-banana": 3, "fal-ai/nano-banana-pro": 14, "fal-ai/flux-2-pro": 8,
               "openai/gpt-image-2.6/flare": 16, "openai/gpt-image-2.6/sunburst": 16,
               "google/nano-banana-2.1": 14, "blackforestlabs/flux-3.1": 10,
               "blackforestlabs/flux-3.1/fast": 10, "blackforestlabs/flux-3/klein": 10}
KNOWN = tuple(MOST_HANDED)
#: The models that draw one picture a request.
ONE_A_REQUEST = ("fal-ai/flux-2-pro", "blackforestlabs/flux-3.1", "blackforestlabs/flux-3.1/fast")

_drawings = itertools.count()


def _picture(url: str):
    from PIL import Image

    if not url.startswith("data:"):
        return None
    try:
        data = base64.b64decode(url.split(",", 1)[1])
        picture = Image.open(io.BytesIO(data))
        picture.load()
        return picture
    except Exception:                                  # noqa: BLE001 - not a picture
        return None


def _hue(words: str) -> float:
    return (sum(map(ord, words)) % 360) / 360.0


def _draw(words: str, size: tuple[int, int], handed: list):
    import colorsys

    from PIL import Image, ImageOps

    w, h = size
    cols, rows = max(1, w // 32), max(1, h // 32)
    small = Image.new("RGB", (cols, rows))
    hue = _hue(words)
    pixels = []
    for y in range(rows):
        for x in range(cols):
            t = (x / max(1, cols - 1) + y / max(1, rows - 1)) / 2
            r, g, b = colorsys.hsv_to_rgb((hue + 0.35 * t) % 1.0, 0.55 + 0.35 * t, 0.95 - 0.4 * t)
            pixels.append((int(r * 255), int(g * 255), int(b * 255)))
    small.putdata(pixels)
    out = small.resize((w, h), Image.NEAREST)
    if not handed:
        return out
    base = ImageOps.fit(handed[0].convert("RGB"), (w, h))
    out = Image.blend(base, out, 0.35)
    rest = handed[1:]
    if rest:
        side = min(h // 3, (w - 24) // len(rest) - 16)
        x = 16
        for one in rest:
            thumb = ImageOps.contain(one.convert("RGBA"), (side, side))
            frame = Image.new("RGBA", (thumb.width + 12, thumb.height + 12), (255, 255, 255, 255))
            frame.alpha_composite(thumb, (6, 6))
            out.paste(frame.convert("RGB"), (x, h - frame.height - 16))
            x += frame.width + 12
    return out


def build(record_dir: str) -> FastAPI:
    app = FastAPI()
    kept: dict[str, bytes] = {}

    def record(said: dict) -> None:
        name = f"fal-{time.time():.6f}-{len(os.listdir(record_dir)):03d}.json"
        with open(os.path.join(record_dir, name), "w") as fh:
            json.dump(said, fh, indent=1)

    @app.get("/files/{name}")
    async def file(name: str):
        data = kept.get(name)
        if data is None:
            return Response(status_code=404)
        return Response(data, media_type="image/png")

    @app.get("/openapi-ready")
    async def ready():
        return {"ok": True}

    @app.post("/{path:path}")
    async def draw(path: str, request: Request):
        try:
            body = json.loads(await request.body())
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        urls = body.get("image_urls") if isinstance(body.get("image_urls"), list) else []
        handed = [_picture(str(u)) for u in urls]
        said = dict(body, path=path, image_urls=[
            {"bytes": len(str(u)) * 3 // 4, "type": str(u).split(";", 1)[0].removeprefix("data:"),
             "size": list(p.size) if p else None} for u, p in zip(urls, handed)])
        record(said)
        if not request.headers.get("authorization", "").startswith("Key test-"):
            return JSONResponse({"detail": "Invalid key"}, status_code=401)
        editing = path.endswith(("/edit", "/edit-image"))
        model = path.removesuffix("/edit").removesuffix("/edit-image").removesuffix("/text-to-image")
        if model not in KNOWN:
            return JSONResponse({"detail": "Application not found"}, status_code=404)
        words = str(body.get("prompt") or "")
        if not words:
            return JSONResponse({"detail": [{"msg": "field required", "loc": ["body", "prompt"]}]},
                                status_code=422)
        if editing and not urls:
            return JSONResponse({"detail": [{"msg": "field required",
                                             "loc": ["body", "image_urls"]}]}, status_code=422)
        if any(p is None for p in handed):
            return JSONResponse({"detail": "Could not read one of the images"}, status_code=422)
        if len(urls) > MOST_HANDED[model]:
            return JSONResponse({"detail": f"At most {MOST_HANDED[model]} images"},
                                status_code=422)
        if "REFUSEPICTURE" in words:
            return JSONResponse({"detail": "The content could not be processed because it "
                                           "contained material flagged by a content checker."},
                                status_code=422)
        if isinstance(body.get("image_size"), dict):
            size = (int(body["image_size"].get("width") or 1024),
                    int(body["image_size"].get("height") or 1024))
        elif "image_size" in body:
            size = SIZES.get(str(body.get("image_size") or ""), None)
        else:
            size = RATIOS.get(str(body.get("aspect_ratio") or ""), None)
        if size is None:
            size = handed[0].size if handed else (1024, 1024)
            scale = min(1.0, 1024 / max(size))
            size = (max(64, int(size[0] * scale)), max(64, int(size[1] * scale)))
        count = 1 if model in ONE_A_REQUEST else max(1, min(4, int(body.get("num_images") or 1)))
        base = str(request.base_url).rstrip("/")
        images = []
        for _ in range(count):
            out = io.BytesIO()
            _draw(f"{words} #{next(_drawings)}", size, [p for p in handed if p]).save(out, "PNG")
            name = uuid.uuid4().hex + ".png"
            kept[name] = out.getvalue()
            images.append({"url": f"{base}/files/{name}", "width": size[0], "height": size[1],
                           "content_type": "image/png", "file_name": name})
        await asyncio.sleep(0.3)
        return {"images": images, "description": ""}

    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--record", required=True)
    args = parser.parse_args()
    os.makedirs(args.record, exist_ok=True)
    uvicorn.run(build(args.record), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
