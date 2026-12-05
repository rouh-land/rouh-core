"""A stand-in for fal: its picture models and its queue, so a picture drawn from the person's own
and a video clip are both driven for real, with nothing real asked and nothing paid.

The same idea as `fake_openai.py`'s pictures and `fake_stripe.py`: Rouh asks fal by plain HTTP
(`rouh/imaging_fal.py` for pictures, `rouh/fal.py` for the queue), and a test that patched the
client would prove only that Rouh meant to send something. So this is a real HTTP server in front
of the real clients, and what a check proves is what went over the wire. fal itself answers at two
addresses (`fal.run` at once, `queue.fal.run` through its queue); Rouh has one setting for a
stand-in (`ROUH_FAL_BASE_URL`), so this one server is both, told apart by the model asked: a
picture model (`KNOWN`) is answered at once, and every other path is a submit to the queue.

A key is taken when it starts `test-` or `fal-test-` (`KEY`); any other is fal's own 401.

Pictures: `POST /fal-ai/<model>` and `POST /fal-ai/<model>/edit`, answered the way fal's own
synchronous endpoint does: `images`, each a link to a picture this server keeps, with its size.
With `--record`, every such request lands in the record directory as `fal-...json`, with each
picture handed in kept as its type, its length and its size, never its bytes.

How it draws, so a screen shows what was handed in:

- A new picture is squares of colour out of the words, the shape asked for.
- One drawn from pictures has the first picture handed in under the colour, and every one
  after it laid in a row along the bottom, each in a white frame, so the person sees their
  logo or their photo kept in it.
- `REFUSEPICTURE` in the words is refused with 422, as fal's safety checker does. An `/edit`
  with no `image_urls` is refused as fal refuses it.

The queue (fal.ai/docs, "Queue"), enough of it for what Rouh does:

- ``POST /<endpoint>`` with the model's arguments: refused with a 422 when there is no prompt,
  and otherwise answered with the request's id and the addresses of its status, result and
  cancel, as fal answers.
- ``GET .../requests/<id>/status``: ``IN_QUEUE`` (place 0) first, then ``IN_PROGRESS`` for
  ``--seconds`` seconds (or as many as a ``SLOW <n>`` in the prompt says), then ``COMPLETED``. A
  prompt with ``FAIL`` in it completes with an error, as a model fal could not run does.
- ``GET .../requests/<id>``: ``{"video": {"url": ..., "content_type": "video/mp4"}}``.
- ``GET /_files/<id>.mp4``: a real two-second MP4 (192x108, colour bars), which a browser plays.

``GET /_calls`` lists every submit to the queue, oldest first, with its endpoint and arguments.

Point ``ROUH_FAL_BASE_URL`` at it and give ``FAL_KEY`` a key starting ``test-`` or ``fal-test-``.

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
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

#: The key a world gives Rouh for the queue; a picture's test key starts `test-`. Either is taken.
KEY_PREFIX = "fal-test-"
KEY = KEY_PREFIX + "0123456789abcdef"
KEY_PREFIXES = ("test-", KEY_PREFIX)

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


def picture_model(path: str) -> str:
    """The picture model a path asks, with what it does taken off."""
    return path.removesuffix("/edit").removesuffix("/edit-image").removesuffix("/text-to-image")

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


def _keyed(request: Request) -> bool:
    auth = request.headers.get("authorization", "")
    return any(auth.startswith("Key " + prefix) for prefix in KEY_PREFIXES)


def build(record_dir: str = "", seconds: float = 4.0) -> FastAPI:
    app = FastAPI()
    kept: dict[str, bytes] = {}

    def record(said: dict) -> None:
        if not record_dir:
            return
        name =f"fal-{time.time():.6f}-{len(os.listdir(record_dir)):03d}.json"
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

    # The queue's own addresses, after the pictures' so `/files/...` is never read as a request's.
    submit = _queue(app, seconds)

    async def draw(path: str, request: Request):
        """A picture, answered at once, as `fal.run` answers."""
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
        if not _keyed(request):
            return JSONResponse({"detail": "Invalid key"}, status_code=401)
        editing = path.endswith(("/edit", "/edit-image"))
        model = picture_model(path)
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

    @app.post("/{path:path}")
    async def post(path: str, request: Request):
        # A picture model is answered at once; anything else is put in the queue.
        path = path.strip("/")
        if picture_model(path) in KNOWN:
            return await draw(path, request)
        return await submit(path, request)

    return app


#: A two-second clip of colour bars, made with ffmpeg's testsrc2 at 192x108.
CLIP = base64.b64decode(
    "AAAAIGZ0eXBpc29tAAACAGlzb21pc28yYXZjMW1wNDEAAAOEbW9vdgAAAGxtdmhkAAAAAAAAAAAAAAAAAAAD6AAAB9AAAQAA"
    "AQAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAgAAAq90cmFrAAAAXHRraGQAAAADAAAAAAAAAAAAAAABAAAAAAAAB9AAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAA"
    "AAAAAAABAAAAAAAAAAAAAAAAAABAAAAAAMAAAABsAAAAAAAkZWR0cwAAABxlbHN0AAAAAAAAAAEAAAfQAAAAAAABAAAAAAIn"
    "bWRpYQAAACBtZGhkAAAAAAAAAAAAAAAAAAAwAAAAYABVxAAAAAAALWhkbHIAAAAAAAAAAHZpZGUAAAAAAAAAAAAAAABWaWRl"
    "b0hhbmRsZXIAAAAB0m1pbmYAAAAUdm1oZAAAAAEAAAAAAAAAAAAAACRkaW5mAAAAHGRyZWYAAAAAAAAAAQAAAAx1cmwgAAAA"
    "AQAAAZJzdGJsAAAAunN0c2QAAAAAAAAAAQAAAKphdmMxAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAAMAAbABIAAAASAAAAAAA"
    "AAABFExhdmM2My4xLjEwMiBsaWJ4MjY0AAAAAAAAAAAAAAAAGP//AAAAMGF2Y0MBQsAK/+EAGGdCwArZAw/7wEQAAAMABAAA"
    "AwBgPEiZIAEABWjLgMSyAAAAEHBhc3AAAAABAAAAAQAAABRidHJ0AAAAAAAAhiwAAAAAAAAAGHN0dHMAAAAAAAAAAQAAABgA"
    "AAQAAAAAFHN0c3MAAAAAAAAAAQAAAAEAAAAcc3RzYwAAAAAAAAABAAAAAQAAABgAAAABAAAAdHN0c3oAAAAAAAAAAAAAABgA"
    "AAdwAAABJAAAASkAAAFMAAABSwAAAUAAAAFAAAABCwAAAPsAAAEAAAABfAAAATAAAAFhAAAA5AAAARIAAAD5AAABQQAAAOwA"
    "AAENAAABNgAAAP4AAAEeAAABJQAAAQQAAAAUc3RjbwAAAAAAAAABAAADtAAAAGF1ZHRhAAAAWW1ldGEAAAAAAAAAIWhkbHIA"
    "AAAAAAAAAG1kaXJhcHBsAAAAAAAAAAAAAAAALGlsc3QAAAAkqXRvbwAAABxkYXRhAAAAAQAAAABMYXZmNjMuMS4xMDIAAAAI"
    "ZnJlZQAAIZNtZGF0AAACYwYF//9f3EXpvebZSLeWLNgg2SPu73gyNjQgLSBjb3JlIDE2NSAtIEguMjY0L01QRUctNCBBVkMg"
    "Y29kZWMgLSBDb3B5bGVmdCAyMDAzLTIwMjUgLSBodHRwOi8vd3d3LnZpZGVvbGFuLm9yZy94MjY0Lmh0bWwgLSBvcHRpb25z"
    "OiBjYWJhYz0wIHJlZj0zIGRlYmxvY2s9MTowOjAgYW5hbHlzZT0weDE6MHgxMTEgbWU9aGV4IHN1Ym1lPTcgcHN5PTEgcHN5"
    "X3JkPTEuMDA6MC4wMCBtaXhlZF9yZWY9MSBtZV9yYW5nZT0xNiBjaHJvbWFfbWU9MSB0cmVsbGlzPTEgOHg4ZGN0PTAgY3Ft"
    "PTAgZGVhZHpvbmU9MjEsMTEgZmFzdF9wc2tpcD0xIGNocm9tYV9xcF9vZmZzZXQ9LTIgdGhyZWFkcz0zIGxvb2thaGVhZF90"
    "aHJlYWRzPTEgc2xpY2VkX3RocmVhZHM9MCBucj0wIGRlY2ltYXRlPTEgaW50ZXJsYWNlZD0wIGJsdXJheV9jb21wYXQ9MCBj"
    "b25zdHJhaW5lZF9pbnRyYT0wIGJmcmFtZXM9MCB3ZWlnaHRwPTAga2V5aW50PTI1MCBrZXlpbnRfbWluPTEyIHNjZW5lY3V0"
    "PTQwIGludHJhX3JlZnJlc2g9MCByY19sb29rYWhlYWQ9NDAgcmM9Y3JmIG1idHJlZT0xIGNyZj0zOC4wIHFjb21wPTAuNjAg"
    "cXBtaW49MCBxcG1heD02OSBxcHN0ZXA9NCBpcF9yYXRpbz0xLjQwIGFxPTE6MS4wMACAAAAFBWWIhPDGADlJ9h8B1g50cgDH"
    "rnz7C2Lbb9z6zd576wuStZZ4XbmykN9GveeeaWtZ5uc8dlkZyh2WBBER4S8AIAmziIcAUvbj88WiKyJIoSlhylcXgmiKuIjg"
    "wuOvmefiHwAx656vsd3v9kH3ZM7FJzH2VKTmN0QerM65jOUd69KirEJv7Ss2TotYIKv/ZEVARUbUcGHg2TLifX9QZvPX1u31"
    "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"
)


def _queue(app: FastAPI, seconds: float):
    """Put fal's queue on `app`: a request's status, its result, its cancel and the stand-in's own
    `/_calls` and `/_files`. Returns the submit, which `build` answers every POST that is not a
    picture's with."""
    ids = itertools.count(1)
    calls: list[dict] = []
    jobs: dict[str, dict] = {}

    def base(request: Request) -> str:
        return str(request.base_url).rstrip("/")

    @app.get("/_calls")
    async def _calls():
        return calls

    @app.get("/_files/{name}")
    async def _file(name: str):
        return Response(CLIP, media_type="video/mp4")

    @app.get("/{path:path}")
    async def read(path: str, request: Request):
        found = re.match(r"^(.+)/requests/([^/]+)(/status)?$", path)
        if not found or found.group(2) not in jobs:
            return JSONResponse({"detail": "Request not found"}, status_code=404)
        job = jobs[found.group(2)]
        took = time.monotonic() - job["at"]
        if found.group(3):
            if job["polls"] == 0:
                job["polls"] += 1
                return {"status": "IN_QUEUE", "queue_position": 0, "request_id": job["id"]}
            job["polls"] += 1
            if took < job["seconds"]:
                return {"status": "IN_PROGRESS", "request_id": job["id"]}
            if job["fail"]:
                return {"status": "COMPLETED", "request_id": job["id"],
                        "error": "The model could not make this clip.", "error_type": "runner_error"}
            return {"status": "COMPLETED", "request_id": job["id"]}
        if job["fail"]:
            return JSONResponse({"detail": "The model could not make this clip."}, status_code=500)
        return {"video": {"url": f"{base(request)}/_files/{job['id']}.mp4", "content_type": "video/mp4",
                          "file_name": "output.mp4", "file_size": len(CLIP)}}

    @app.put("/{path:path}")
    async def cancel(path: str):
        return {"status": "CANCELLATION_REQUESTED"}

    async def submit(endpoint: str, request: Request):
        if not _keyed(request):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        try:
            body = await request.json()
        except ValueError:
            body = {}
        body = body if isinstance(body, dict) else {}
        calls.append({"endpoint": endpoint, "arguments": body, "at": time.time()})
        prompt = str(body.get("prompt") or "")
        if not prompt:
            return JSONResponse({"detail": [{"loc": ["body", "prompt"], "msg": "field required"}]},
                                status_code=422)
        rid = f"req-{next(ids):04d}"
        slow = re.search(r"SLOW (\d+)", prompt)
        jobs[rid] = {"id": rid, "at": time.monotonic(), "polls": 0, "fail": "FAIL" in prompt,
                     "seconds": float(slow.group(1)) if slow else seconds}
        owner_app = "/".join(endpoint.split("/")[:2])
        at = f"{base(request)}/{owner_app}/requests/{rid}"
        return {"request_id": rid, "status_url": f"{at}/status", "response_url": at,
                "cancel_url": f"{at}/cancel"}

    return submit


def make_app(seconds: float = 4.0, record_dir: str = "") -> FastAPI:
    """The same server as `build`, under the name the queue's checks know it by."""
    return build(record_dir, seconds)


def _record_beside_log() -> str:
    """Where a test world keeps what its stand-ins were asked, when no `--record` said so.

    A world writes this server's output to `fal.log` in its own folder, beside the
    `model-requests` folder every stand-in records into (`rouh/testing/browser.py`): started there
    without `--record`, the pictures asked are still kept with the others. Anywhere else, nothing
    is recorded.
    """
    try:
        log = os.readlink("/proc/self/fd/1")
    except OSError:
        return ""
    folder = os.path.join(os.path.dirname(log), "model-requests")
    return folder if os.path.basename(log) == "fal.log" and os.path.isdir(folder) else ""


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--record", default="")
    parser.add_argument("--seconds", type=float, default=4.0)
    args = parser.parse_args()
    record_dir = args.record or _record_beside_log()
    if record_dir:
        os.makedirs(record_dir, exist_ok=True)
    uvicorn.run(build(record_dir, args.seconds), host="127.0.0.1", port=args.port,
                log_level="warning")


if __name__ == "__main__":
    main()
