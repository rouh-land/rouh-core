"""fal drawing Rouh's pictures: one key for Google's Nano Banana and Black Forest Labs' FLUX.

Petar, 5 December 2026: "Editing with references: 'use this photo of me', 'keep
the logo'." OpenAI's GPT Image models take pictures to draw from
(`imaging_openai.py`), and the models that are best at keeping what is handed
to them - a face, a logo, a product - are Google's Nano Banana and Black
Forest Labs' FLUX.2. fal (fal.ai) serves both behind one key, so this is the
second provider `rouh/imaging.py` has, beside OpenAI.

How fal is asked, as its model pages and their OpenAPI said on 5 December 2026:

- **One POST a picture, at the model's own path**, on `https://fal.run`, with
  `Authorization: Key <key>`, answered when the picture is drawn. A new
  picture is the model's path (`fal-ai/nano-banana`), and one drawn from
  pictures its `/edit` (`fal-ai/nano-banana/edit`), which takes them as
  `image_urls`. They go up as `data:` addresses, which fal takes in place of
  a link, so nothing of the person's is put anywhere public first.
- **The answer** is `images`, each with a `url` on fal's own storage (or a
  `data:` address) and its size, which is fetched once and kept where every
  picture is kept, in the chat's files.
- **Nano Banana** (Gemini 2.5 Flash Image) and **Nano Banana Pro** (Gemini 3
  Pro Image) take an `aspect_ratio` and `num_images` up to four; the Pro takes
  a `resolution` too, 1K, 2K or 4K, which is offered as the quality. Google
  says the first draws best from up to three pictures, and the Pro keeps up to
  fourteen, five of them people, the same from picture to picture.
- **FLUX.2 Pro** takes an `image_size` by name, and up to eight pictures to
  draw from; it draws one picture a request, so a set of several is asked for
  at the same time, a request each, the way OpenAI's are.
- **No area.** None of them takes a mask, so each says `masks=False`, and the
  editor offers only the whole-picture change for them (`imaging.area_model`).
- **Every request is written down** like every other call to a model
  (`llmlog.fal_client`), without the pictures, and priced by the picture
  (`costs.fal_image_cost`).

The key is read through `providerkeys.key("fal")` like every provider's: the one an
organisation typed on the Models page, under Pictures and video, or this installation's
own, `FAL_KEY` in its environment. Which model draws by default is the Models page's
choice (`rouh/media.py`); the newer models there (GPT Image 2.6 through fal, Nano Banana
2.1, FLUX 3.1 and its Fast, FLUX 3 Klein) are asked at the paths `PATHS` names, with the
arguments their schemas name (`body_for`), and only GPT Image 2.6 Flare is told an area.
"""
from __future__ import annotations

import asyncio
import base64
import logging

from . import costs, llmlog
from .imaging import Ask, ImageFailed, Made, Model, Provider, dimensions, media_of, prompt_for

log = logging.getLogger("rouh.imaging.fal")

NANO = "fal-ai/nano-banana"
NANO_PRO = "fal-ai/nano-banana-pro"
FLUX2 = "fal-ai/flux-2-pro"
#: Added for the Models page's choice (Petar, 5 December 2026: "GPT Image, Nano Banana, FLUX,
#: Kling and Veo through one key"), as fal listed them that day (api.fal.ai/v1/models).
GPT_FLARE = "openai/gpt-image-2.6/flare"
GPT_SUNBURST = "openai/gpt-image-2.6/sunburst"
NANO_21 = "google/nano-banana-2.1"
FLUX3 = "blackforestlabs/flux-3.1"
FLUX3_FAST = "blackforestlabs/flux-3.1/fast"
KLEIN = "blackforestlabs/flux-3/klein"

_EVERY = ("square", "landscape", "portrait", "wide", "tall", "auto")

MODELS = [
    Model(GPT_FLARE, "GPT Image 2.6 Flare", "OpenAI's fast picture model, through fal: words "
          "in pictures, changing an area, from up to 16 of your pictures", shapes=_EVERY,
          qualities=("auto", "low", "medium", "high", "xhigh", "max"), references=16),
    Model(GPT_SUNBURST, "GPT Image 2.6 Sunburst", "OpenAI's larger picture model, through fal, "
          "for the finest detail; changes whole pictures only", shapes=_EVERY,
          qualities=("auto", "low", "medium", "high", "xhigh", "max"), masks=False,
          references=16),
    Model(NANO_21, "Nano Banana 2.1", "Google's newest, through fal: photos, keeping a face or a "
          "logo from your pictures", shapes=_EVERY, qualities=("auto", "high", "max"),
          backgrounds=("auto",), masks=False, references=14),
    Model(NANO, "Nano Banana", "Google's, through fal: quick, keeps a face or a logo from "
          "up to 3 of your pictures", shapes=_EVERY, qualities=("auto",),
          backgrounds=("auto",), masks=False, references=3),
    Model(NANO_PRO, "Nano Banana Pro", "Google's best, through fal: keeps faces, logos and "
          "words exactly, from up to 14 of your pictures", shapes=_EVERY,
          qualities=("auto", "high", "max"), backgrounds=("auto",), masks=False,
          references=14),
    Model(FLUX3, "FLUX 3.1", "Black Forest Labs' newest, through fal: photographic, from up to "
          "10 of your pictures", shapes=_EVERY, qualities=("auto", "high", "max"),
          backgrounds=("auto",), masks=False, references=10),
    Model(FLUX3_FAST, "FLUX 3.1 Fast", "Black Forest Labs' quick one, through fal, for drafts",
          shapes=_EVERY, qualities=("auto", "high", "max"), backgrounds=("auto",),
          masks=False, references=10),
    Model(KLEIN, "FLUX 3 Klein", "Black Forest Labs' small open-weights model, through fal: "
          "the cheapest", shapes=_EVERY, qualities=("auto",), backgrounds=("auto",),
          masks=False, references=10),
    Model(FLUX2, "FLUX.2 Pro", "Black Forest Labs', through fal: photographic, from up to 8 "
          "of your pictures", shapes=_EVERY, qualities=("auto",), backgrounds=("auto",),
          masks=False, references=8),
]

#: How each model's arguments are written, as fal's schema for it says.
FAMILY = {GPT_FLARE: "gpt", GPT_SUNBURST: "gpt", NANO_21: "nano", NANO: "nano",
          NANO_PRO: "nano", FLUX3: "flux3", FLUX3_FAST: "flux3", KLEIN: "klein", FLUX2: "flux2"}
#: The models whose paths are not `<id>` and `<id>/edit`: (a new picture, one from pictures).
PATHS = {GPT_FLARE: (GPT_FLARE + "/text-to-image", GPT_FLARE + "/edit"),
         GPT_SUNBURST: (GPT_SUNBURST + "/text-to-image", GPT_SUNBURST + "/edit"),
         FLUX3: (FLUX3 + "/text-to-image", FLUX3 + "/edit-image"),
         FLUX3_FAST: (FLUX3_FAST + "/text-to-image", FLUX3_FAST + "/edit-image"),
         KLEIN: (KLEIN + "/text-to-image", KLEIN + "/edit-image")}
#: The families that draw one picture a request, so a set is asked for a request each.
ONE_A_REQUEST = ("flux2", "flux3")

#: Each shape as Nano Banana's aspect ratio. `auto` is left out of the request.
RATIOS = {"square": "1:1", "landscape": "3:2", "portrait": "2:3", "wide": "16:9",
          "tall": "9:16"}
#: Each shape as FLUX's size by name.
SIZES = {"square": "square_hd", "landscape": "landscape_4_3", "portrait": "portrait_4_3",
         "wide": "landscape_16_9", "tall": "portrait_16_9"}
#: Each shape as a size of its own, for GPT Image.
GPT_SIZES = {"square": {"width": 1024, "height": 1024},
             "landscape": {"width": 1536, "height": 1024},
             "portrait": {"width": 1024, "height": 1536},
             "wide": {"width": 1536, "height": 864},
             "tall": {"width": 864, "height": 1536}}
#: Nano Banana's and FLUX 3.1's resolution, by the quality asked for; their own choice is 1K.
RESOLUTIONS = {"high": "2K", "max": "4K"}


def path_for(model: str, editing: bool) -> str:
    """Where at fal this model draws a new picture, or one from pictures handed in."""
    pair = PATHS.get(model) or (model, model + "/edit")
    return pair[1] if editing else pair[0]


#: How long one picture may take: Nano Banana Pro at 4K takes a minute or more.
TIMEOUT = 360.0
#: The biggest picture fetched back: a 4K PNG is a few tens of megabytes at most.
FETCH_MAX = 80 * 1024 * 1024

_client = None


def _client_for():
    global _client
    if _client is None:
        _client = llmlog.fal_client(timeout=TIMEOUT)
    return _client


def _key(cfg, org_id: str | None = None) -> str:
    from . import providerkeys

    return providerkeys.key("fal", org_id, cfg)


def _base(cfg) -> str:
    return (str(getattr(cfg, "fal_base_url", "") or "") or llmlog.FAL_DEFAULT).rstrip("/")


def _data_url(data: bytes, media_type: str) -> str:
    return f"data:{media_type};base64," + base64.b64encode(data).decode("ascii")


def body_for(ask: Ask, model: str, count: int) -> dict:
    """What one request to fal says: the words, the pictures handed in, the shape."""
    family = FAMILY.get(model, "nano")
    body: dict = {"prompt": prompt_for(ask), "output_format": "png"}
    if ask.images:
        body["image_urls"] = [_data_url(one.data, one.media_type) for one in ask.images]
    if family == "flux2":
        if ask.shape in SIZES:
            body["image_size"] = SIZES[ask.shape]
        elif ask.editing:
            body["image_size"] = "auto"
        return body
    if family == "flux3":
        if ask.shape in RATIOS:
            body["aspect_ratio"] = RATIOS[ask.shape]
        if ask.quality in RESOLUTIONS:
            body["resolution"] = RESOLUTIONS[ask.quality].lower()
        return body
    body["num_images"] = count
    if family == "klein":
        body["image_size"] = SIZES.get(ask.shape, "square_hd")
        return body
    if family == "gpt":
        body["image_size"] = GPT_SIZES.get(ask.shape, "auto")
        body["quality"] = ask.quality or "auto"
        body["background"] = ask.background or "auto"
        if ask.mask and ask.source is not None and model == GPT_FLARE:
            body["mask_url"] = _data_url(ask.mask, "image/png")
        return body
    if ask.shape in RATIOS:
        body["aspect_ratio"] = RATIOS[ask.shape]
    if model in (NANO_PRO, NANO_21) and ask.quality in RESOLUTIONS:
        body["resolution"] = RESOLUTIONS[ask.quality]
    return body


def _said_of(response) -> str:
    try:
        body = response.json()
    except Exception:                              # noqa: BLE001 - said as text instead
        return (response.text or "").strip()[:400]
    detail = body.get("detail") if isinstance(body, dict) else body
    if isinstance(detail, list):
        detail = "; ".join(str(d.get("msg") if isinstance(d, dict) else d) for d in detail)
    return str(detail or "").strip()[:400]


def friendly(status: int, said: str) -> ImageFailed:
    """A refusal from fal as a sentence the person can act on."""
    low = said.lower()
    if status in (401, 403):
        if "balance" in low or "credit" in low or "locked" in low:
            return ImageFailed("The fal account is out of credit, so nothing was drawn.")
        return ImageFailed("fal refused the key this server has.")
    if status == 429:
        return ImageFailed("fal is being asked for too many pictures at once. Try again in "
                           "a minute.", retry=True)
    if status in (400, 422) and ("safety" in low or "nsfw" in low or "content" in low
                                 or "policy" in low):
        return ImageFailed(f"fal would not draw that: {said}")
    if status >= 500:
        return ImageFailed(f"fal had a problem drawing it ({status}). Try again.", retry=True)
    return ImageFailed(f"fal could not draw it: {said}" if said else
                       f"fal could not draw it ({status}).")


class FalImages(Provider):
    name = "fal"
    label = "fal"

    def __init__(self, org_id: str | None = None) -> None:
        #: Whose key: an organisation's own, typed on the Models page, wins over FAL_KEY.
        self.org = org_id

    def ready(self, cfg) -> bool:
        return bool(_key(cfg, self.org))

    def why_not(self, cfg) -> str:
        return ("GPT Image, Nano Banana and FLUX are drawn through fal, and there is no fal "
                "key here. Add one under Pictures and video on the Models page.")

    def models(self) -> list[Model]:
        return list(MODELS)

    def default_model(self, editing: bool) -> str:
        return NANO

    async def make(self, ask: Ask, cfg, partial=None) -> list[Made]:
        model = ask.model or self.default_model(ask.editing)
        path = path_for(model, ask.editing)
        if FAMILY.get(model) in ONE_A_REQUEST:
            asks = [self._ask(cfg, path, body_for(ask, model, 1), model, ask)
                    for _ in range(ask.count)]
        else:
            asks = [self._ask(cfg, path, body_for(ask, model, ask.count), model, ask)]
        results = await asyncio.gather(*asks, return_exceptions=True)
        made = [one for r in results if isinstance(r, list) for one in r]
        failed = [r for r in results if isinstance(r, BaseException)]
        for exc in failed:
            if isinstance(exc, asyncio.CancelledError):
                raise exc
        if not made and failed:
            first = failed[0]
            raise first if isinstance(first, ImageFailed) else ImageFailed(
                f"fal could not draw it: {first}")
        if failed:
            log.warning("%d of %d requests to fal failed: %s", len(failed), len(asks), failed[0])
        return made[:ask.count]

    async def _ask(self, cfg, path: str, body: dict, model: str, ask: Ask) -> list[Made]:
        import httpx

        client = _client_for()
        try:
            response = await client.post(f"{_base(cfg)}/{path}", json=body,
                                         headers={"Authorization": f"Key {_key(cfg, self.org)}"})
        except httpx.TimeoutException as exc:
            raise ImageFailed("fal took too long to draw it. Try again.", retry=True) from exc
        except httpx.HTTPError as exc:
            raise ImageFailed("fal could not be reached. Try again in a moment.",
                              retry=True) from exc
        if response.status_code >= 400:
            raise friendly(response.status_code, _said_of(response))
        try:
            answer = response.json()
        except ValueError as exc:
            raise ImageFailed("fal answered with something that is not a picture. Try again.",
                              retry=True) from exc
        pictures = [p for p in (answer.get("images") or []) if isinstance(p, dict) and p.get("url")]
        if not pictures:
            raise ImageFailed("fal answered with no picture. Try again.", retry=True)
        resolution = str(body.get("resolution") or "")
        out = []
        for one in pictures:
            data = await self._fetch(client, str(one["url"]))
            media = media_of(data) or str(one.get("content_type") or "image/png")
            size = dimensions(data) or (int(one.get("width") or 0), int(one.get("height") or 0))
            out.append(Made(data=data, media_type=media, width=size[0], height=size[1],
                            model=model, quality=resolution,
                            usage={"images": 1, "resolution": resolution},
                            cost=costs.fal_image_cost({"images": 1, "resolution": resolution},
                                                      model)))
        return out

    async def _fetch(self, client, url: str) -> bytes:
        """A picture fal drew, from where it put it."""
        if url.startswith("data:"):
            return base64.b64decode(url.split(",", 1)[1])
        try:
            response = await client.get(url)
        except Exception as exc:                   # noqa: BLE001 - said in words
            raise ImageFailed("The picture was drawn and could not be fetched from fal. "
                              "Try again.", retry=True) from exc
        if response.status_code >= 400 or not response.content:
            raise ImageFailed("The picture was drawn and could not be fetched from fal. "
                              "Try again.", retry=True)
        if len(response.content) > FETCH_MAX:
            raise ImageFailed("fal drew a picture too big to keep.")
        return response.content
