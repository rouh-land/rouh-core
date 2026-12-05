"""Pictures drawn on a server of the person's own, through OpenAI's Images API.

Petar, 5 December 2026: "Open-weights models for local use, which fits Rouh's
self-hosted side. Black Forest Labs released FLUX 3 Image Klein on 15 October
2026 as a 5.6 billion parameter open-weights model for text-to-image, editing
and multi-reference generation, so images could run on your own hardware, as
text already can."

So this is the second provider `rouh/imaging.py` has, beside OpenAI: whatever
program draws pictures at an address the organisation typed on the Models page
(`providerkeys.PICTURES`), the way "Your own server" answers in words (G23).
What was checked on 5 December 2026, and what follows from it:

- **FLUX 3 Image Klein** is 5.6 billion parameters, open weights under the FLUX
  Kommunity License (free for commercial use below 5 million dollars of yearly
  revenue), draws from words, edits, and draws from up to ten reference
  pictures. Its weights are 11.2 GB in BF16 and 5.6 GB in FP8, and its INT8
  build runs in 8 GB of graphics memory. ComfyUI, Diffusers, SGLang Diffusion
  and vLLM-Omni ran it on its first day (bfl.ai, "FLUX 3 Image Klein: open
  weights, 5.6B parameters").
- **The one way to ask that more than one program speaks** is OpenAI's own
  Images API, so it is what is spoken here, with OpenAI's SDK pointed at the
  address: `POST /images/generations` for a new picture and a multipart
  `POST /images/edits` for one made from others, with a mask for an area.
  stable-diffusion.cpp's `sd-server` answers both and runs the FLUX models;
  LocalAI answers the first. ComfyUI's own API is a workflow graph, not this,
  so a ComfyUI is reached through a program in front of it that speaks it.
- **What comes back** may be the picture itself (`b64_json`) or an address to
  fetch it from (`url`, LocalAI's way). Either is taken. An address is fetched
  only from the same server the picture was asked of, since that server is
  usually on the person's own network, where `rouh/picture.py` rightly fetches
  nothing.
- **What it can do** is not known from here: a server says which models it
  has but not what each draws. So every model is offered with the shapes and
  without the controls only OpenAI's models have (quality, background), and a
  server that cannot do something says so in words.
- **It costs nothing per picture**, so each is written down at no cost.
- **Which model draws** is the Models page's, under Pictures and video (`rouh/media.py`): the
  server's models are in its catalogue as `local-pictures/<the server's id>`, so they never
  share an id with another provider's, and once the server is saved they come before every
  other provider's when nothing is picked by hand (`media._pick`).
"""
from __future__ import annotations

import asyncio
import base64
import logging
from urllib.parse import urljoin, urlsplit

from . import llmlog, providerkeys
from .imaging import Ask, ImageFailed, Made, Model, Provider, dimensions, media_of, prompt_for

log = logging.getLogger("rouh.imaging.local")

#: Each shape as a size, every side a multiple of 64 and about a million pixels, which is
#: what FLUX and the Stable Diffusion models of its size draw best at.
SIZES = {
    "square": "1024x1024",
    "landscape": "1216x832",
    "portrait": "832x1216",
    "wide": "1344x768",
    "tall": "768x1344",
}

_SHAPES = ("square", "landscape", "portrait", "wide", "tall", "auto")

#: A picture on a home graphics card can take minutes, more so the first, while the model loads.
TIMEOUT = 600.0

#: The biggest picture taken back from an address the server gives.
MAX_BYTES = 40 * 1024 * 1024


#: What the server's own model ids are given in front, to be Rouh's ids for them.
PREFIX = "local-pictures/"


def _record(cfg=None, org_id: str | None = None) -> dict:
    return providerkeys.server(providerkeys.PICTURES, org_id, cfg)


def model_ids(org_id: str | None = None, cfg=None) -> list[tuple[str, str]]:
    """(Rouh's id, the server's id) of each model the saved server offers."""
    return [(PREFIX + str(m.get("name")), str(m.get("name")))
            for m in providerkeys.models_of(providerkeys.PICTURES, org_id, cfg) if m.get("name")]


def wire(model_id: str) -> str:
    """The id the server knows a model by."""
    return model_id[len(PREFIX):] if model_id.startswith(PREFIX) else model_id


def friendly(exc, url: str) -> ImageFailed:
    """A failure from the server as a sentence the person can act on."""
    import openai

    where = url or "your own picture server"
    status = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    said = ""
    if isinstance(body, dict):
        inner = body.get("error") if isinstance(body.get("error"), dict) else body
        said = str(inner.get("message") or inner.get("detail") or "")
    said = (said or str(getattr(exc, "message", "") or "")).strip()[:300]
    if isinstance(exc, openai.APITimeoutError):
        return ImageFailed(f"{where} took too long to draw it. Try again; the first picture "
                           "after a while is slower, while the model loads.", retry=True)
    if isinstance(exc, openai.APIConnectionError):
        return ImageFailed(f"Rouh could not reach {where}. Check that the server is running "
                           "and listens for other machines.", retry=True)
    if status in (401, 403):
        return ImageFailed(f"{where} refused the key it was given ({status}).")
    if status in (404, 405):
        return ImageFailed(f"{where} has no picture endpoint there ({status}). It needs to "
                           "speak OpenAI's Images API, as stable-diffusion.cpp's sd-server "
                           "and LocalAI do.")
    if status and status >= 500:
        return ImageFailed(f"{where} had a problem drawing it ({status})"
                           + (f": {said}" if said else ".") + " Try again.", retry=True)
    return ImageFailed(f"{where} could not draw it" + (f": {said}" if said else "."))


class LocalImages(Provider):
    # Never "local": that is the server that answers in words (`config.LOCAL`).
    name = providerkeys.PICTURES
    label = providerkeys.PICTURES_NAME

    def __init__(self, org_id: str | None = None) -> None:
        self.org = org_id

    def ready(self, cfg, org_id: str | None = None) -> bool:
        return providerkeys.has(providerkeys.PICTURES, org_id or self.org, cfg)

    def why_not(self, cfg) -> str:
        return ("No picture server of your own is set up. Add its address on the Models page, "
                "under Providers.")

    def models(self) -> list[Model]:
        out = [Model(ours, name, "On your own server: costs nothing per picture",
                     shapes=_SHAPES, qualities=("auto",), backgrounds=("auto",))
               for ours, name in model_ids(self.org)]
        return out or [Model(PREFIX, "Its own model", "On your own server: costs nothing per picture",
                             shapes=_SHAPES, qualities=("auto",), backgrounds=("auto",))]

    async def make(self, ask: Ask, cfg, partial=None) -> list[Made]:
        record = _record(cfg, self.org)
        url = str(record.get("url") or "")
        if not url:
            raise ImageFailed(self.why_not(cfg))
        client = llmlog.compat_client(providerkeys.LOCAL,
                                      providerkeys.key(providerkeys.PICTURES, self.org, cfg),
                                      url, max_retries=1, timeout=TIMEOUT)
        # One request for each picture, at once, the way OpenAI's are asked (`imaging_openai`):
        # each arrives when it is done, and one that fails does not take the others with it.
        results = await asyncio.gather(*[self._one(client, ask, url) for _ in range(ask.count)],
                                       return_exceptions=True)
        made = [r for r in results if isinstance(r, Made)]
        failed = [r for r in results if isinstance(r, BaseException)]
        for exc in failed:
            if isinstance(exc, asyncio.CancelledError):
                raise exc
        if not made and failed:
            first = failed[0]
            raise first if isinstance(first, ImageFailed) else friendly(first, url)
        if failed:
            log.warning("%d of %d pictures failed on the picture server: %s", len(failed), ask.count,
                        failed[0])
        return made

    def _options(self, ask: Ask) -> dict:
        options = {"prompt": prompt_for(ask), "n": 1, "response_format": "b64_json"}
        if wire(ask.model):
            options["model"] = wire(ask.model)
        size = SIZES.get(ask.shape)
        if size is None and ask.editing and ask.source is not None and ask.source.width:
            # An edit with no shape asked for keeps the picture's own size, to the nearest 64.
            w, h = ask.source.width, ask.source.height
            scale = min(1.0, (1024 * 1024 / max(1, w * h)) ** 0.5)
            size = f"{max(64, round(w * scale / 64) * 64)}x{max(64, round(h * scale / 64) * 64)}"
        if size:
            options["size"] = size
        return options

    async def _one(self, client, ask: Ask, url: str) -> Made:
        import openai

        options = self._options(ask)
        try:
            if ask.editing:
                handed = [(one.name, one.data, one.media_type) for one in ask.images]
                files = {"image": handed[0] if len(handed) == 1 else handed}
                if ask.mask and ask.source is not None:
                    files["mask"] = ("mask.png", ask.mask, "image/png")
                answer = await client.images.edit(**files, **options)
            else:
                answer = await client.images.generate(**options)
        except ImageFailed:
            raise
        except (openai.APIStatusError, openai.APIConnectionError) as exc:
            raise friendly(exc, url) from exc
        pictures = list(getattr(answer, "data", None) or [])
        if not pictures:
            raise ImageFailed(f"{url} answered with no picture. Try again.", retry=True)
        first = pictures[0]
        data = b""
        if getattr(first, "b64_json", None):
            data = base64.b64decode(first.b64_json)
        elif getattr(first, "url", None):
            data = await _fetch_from(url, str(first.url))
        if not data:
            raise ImageFailed(f"{url} answered with no picture. Try again.", retry=True)
        media = media_of(data)
        if not media:
            raise ImageFailed(f"{url} answered with something that is not a picture.")
        size = dimensions(data) or (0, 0)
        made = Made(data=data, media_type=media, width=size[0], height=size[1],
                    model=ask.model or "", quality="", cost=0.0)
        made.revised = str(getattr(first, "revised_prompt", "") or "")
        return made


async def _fetch_from(server: str, address: str) -> bytes:
    """A picture the server put at an address, fetched only from that same server."""
    import httpx

    whole = urljoin(server.rstrip("/") + "/", address)
    want, got = urlsplit(server), urlsplit(whole)
    if got.scheme not in ("http", "https") or (got.hostname, got.port) != (want.hostname, want.port):
        raise ImageFailed("The picture server said the picture is on another server, which Rouh "
                          "does not fetch from.")
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=False) as http:
            answer = await http.get(whole)
    except Exception as exc:
        raise ImageFailed(f"The picture could not be fetched from {server} ({type(exc).__name__}).",
                          retry=True) from None
    if answer.status_code >= 400 or len(answer.content) > MAX_BYTES:
        raise ImageFailed(f"The picture could not be fetched from {server} ({answer.status_code}).",
                          retry=True)
    return answer.content
