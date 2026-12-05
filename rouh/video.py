"""Video clips Rouh makes: asked for in words, made on fal, kept in the chat.

‹owner›, 5 December 2026: "Video: Kling for cheap clips, Veo for premium ones with dialogue."

So there are two kinds of clip, and the model asking picks between them by what the person wants:

- **Quick** (the default): Kling, Kuaishou's video model, at its Standard tier. A few seconds of
  video from a description for well under a dollar. It can make sound, which costs half again;
  it is off unless the person asks for sound.
- **Premium**: Veo, Google's video model. Better motion and light, and sound made with the picture:
  people speaking the lines they are given, the noise of the place, music. That is what it is for:
  a clip with dialogue, or one that has to look its best. It costs several times a quick one.

Both are asked through fal (`rouh/fal.py`), one key for every media model, which writes each clip
down with its price and holds it to the spending limit before it is paid for. Which model is
"quick" and which is "premium" is the Models page's when it has media models on it
(`rouh/media.py`, `pick`); until then it is the defaults below, and `ROUH_VIDEO_QUICK` and
`ROUH_VIDEO_PREMIUM` may name another of `MODELS` for an installation.

What a clip is, once it is made
-------------------------------

An MP4 file in the chat's own attachment folder (`rouh/attachments.py`), stored the way a video the
person dropped in is, with `made` saying how it came about (`kind: "clip"`, the words, the model,
the seconds, the shape, whether it has sound, what it cost). The chat keeps one message of Rouh's
carrying its marker, the same way as a picture's (`imaging.SHOWN`), so the page draws it as a
player wherever the conversation is read back, and the model reads it as a line of words
(`attachments._made_block`). While it is made the page shows a frame of the clip's shape saying
where it is (`clip` messages, PROTOCOL.md).
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import uuid
from dataclasses import dataclass, field

from . import costs, fal

log = logging.getLogger("rouh.video")

QUICK, PREMIUM = "quick", "premium"
#: The two roles on the Models page, by tier (`rouh/media.py`).
ROLES = {QUICK: "video_quick", PREMIUM: "video_premium"}

#: The shapes a clip can be asked for in, as the page and the model say them, and the aspect ratio
#: each is on fal.
SHAPES = {"wide": ("Wide 16:9", "16:9"), "tall": ("Tall 9:16", "9:16"), "square": ("Square", "1:1")}

#: The longest description a clip is asked with.
PROMPT_MAX = 4000


class ClipFailed(Exception):
    """A clip could not be made, and `said` is the sentence the person reads."""

    def __init__(self, said: str, *, retry: bool = False) -> None:
        super().__init__(said)
        self.said = said
        self.retry = retry


@dataclass
class ClipModel:
    """One video model on fal, and what it can do. Its arguments are fal's own, per its API page."""

    id: str
    endpoint: str
    label: str
    note: str
    tier: str
    seconds: tuple
    default_seconds: int
    shapes: tuple = ("wide", "tall", "square")
    #: Whether it can make sound with the picture, and whether it does unless told not to.
    sound: bool = True
    sound_default: bool = False
    resolutions: tuple = ()
    default_resolution: str = ""
    #: How the length is said to fal: "5" (Kling 3), 5 (Kling 4) or "8s" (Veo).
    seconds_as: str = "str"

    def nearest(self, wanted) -> int:
        try:
            wanted = float(wanted)
        except (TypeError, ValueError):
            return self.default_seconds
        return int(min(self.seconds, key=lambda s: (abs(s - wanted), s)))

    def arguments(self, ask: "ClipAsk") -> dict:
        out: dict = {"prompt": ask.prompt, "aspect_ratio": SHAPES[ask.shape][1]}
        out["duration"] = (f"{ask.seconds}s" if self.seconds_as == "s" else
                           ask.seconds if self.seconds_as == "int" else str(ask.seconds))
        if self.sound:
            out["generate_audio"] = bool(ask.sound)
        if self.resolutions:
            out["resolution"] = ask.resolution
        return out

    def cost(self, ask: "ClipAsk") -> float | None:
        return costs.video_cost(self.endpoint, ask.seconds, sound=ask.sound and self.sound,
                                resolution=ask.resolution)

    def said(self) -> dict:
        return {"id": self.id, "label": self.label, "note": self.note, "tier": self.tier,
                "endpoint": self.endpoint, "seconds": list(self.seconds),
                "default_seconds": self.default_seconds, "shapes": list(self.shapes),
                "sound": self.sound, "resolutions": list(self.resolutions)}


#: The video models there are to pick from, as fal's pages said them on 5 December 2026; their
#: prices are in `costs.FAL_VIDEO_PRICES`.
MODELS = [
    ClipModel("kling-4-flash", "kling/v4/flash/text-to-video", "Kling 4 Flash",
              "Kling's newest at its quickest, 720p, no sound: about 9 cents a second", QUICK,
              seconds=tuple(range(3, 21)), default_seconds=5, sound=False, resolutions=("720p",),
              default_resolution="720p", seconds_as="int"),
    ClipModel("kling-3-standard", "fal-ai/kling-video/v3/standard/text-to-video", "Kling 3 Standard",
              "Quick and cheap: about 8 cents a second, 13 with sound", QUICK,
              seconds=tuple(range(3, 16)), default_seconds=5),
    ClipModel("kling-3-pro", "fal-ai/kling-video/v3/pro/text-to-video", "Kling 3 Pro",
              "Kling's finer tier: about 11 cents a second, 17 with sound", QUICK,
              seconds=tuple(range(3, 16)), default_seconds=5),
    ClipModel("kling-4", "kling/v4/text-to-video", "Kling 4",
              "Kling's newest, up to 30 seconds and 4K, no sound: from 16 cents a second", QUICK,
              seconds=tuple(range(3, 31)), default_seconds=5, shapes=("wide", "tall", "square"),
              sound=False, resolutions=("720p", "1080p", "4k"), default_resolution="1080p",
              seconds_as="int"),
    ClipModel("veo-3.1", "fal-ai/veo3.1", "Veo 3.1",
              "Premium, with people speaking their lines and the sound of the scene: 40 cents a second "
              "with sound", PREMIUM, seconds=(4, 6, 8), default_seconds=8, shapes=("wide", "tall"),
              sound=True, sound_default=True, resolutions=("720p", "1080p", "4k"),
              default_resolution="1080p", seconds_as="s"),
    ClipModel("veo-3.1-fast", "fal-ai/veo3.1/fast", "Veo 3.1 Fast",
              "Veo for less, with sound: 15 cents a second", PREMIUM, seconds=(4, 6, 8),
              default_seconds=8, shapes=("wide", "tall"), sound=True, sound_default=True,
              resolutions=("720p", "1080p", "4k"), default_resolution="1080p", seconds_as="s"),
]

#: What each tier is made with unless the Models page or the installation says otherwise.
DEFAULTS = {QUICK: "kling-3-standard", PREMIUM: "veo-3.1"}


def by_id(model_id: str) -> ClipModel | None:
    wanted = str(model_id or "").strip()
    return next((m for m in MODELS if wanted in (m.id, m.endpoint)), None)


def model_for(tier: str, *, org_id: str | None = None, cfg=None) -> ClipModel:
    """The model a tier is made with: the Models page's pick, the installation's, or the default."""
    tier = PREMIUM if tier == PREMIUM else QUICK
    try:
        from . import media                       # the Models page's media roles, when it has them

        picked = media.pick(ROLES[tier], org_id=org_id, cfg=cfg)
        found = by_id(getattr(picked, "endpoint", "") or getattr(picked, "id", "")) if picked else None
        if found is not None:
            return found
    except ImportError:
        pass
    except Exception:                             # noqa: BLE001 - the default still makes the clip
        log.warning("the Models page's pick for %s could not be read", tier, exc_info=True)
    named = by_id(os.environ.get("ROUH_VIDEO_PREMIUM" if tier == PREMIUM else "ROUH_VIDEO_QUICK", ""))
    return named or by_id(DEFAULTS[tier])


def ready(cfg=None, org_id: str | None = None) -> bool:
    return fal.ready(cfg, org_id)


@dataclass
class ClipAsk:
    """One request for a clip, held to what its model can do."""

    prompt: str
    model: ClipModel
    seconds: int
    shape: str = "wide"
    sound: bool = False
    resolution: str = ""
    #: The person's own words when the prompt was written from them; "" when it is their words.
    asked: str = ""
    extra: dict = field(default_factory=dict)


def ask_from(said: dict, *, cfg=None, org_id: str | None = None) -> ClipAsk:
    """A ClipAsk from a tool call or the page. What the model cannot do is put back to what it can:
    a length it does not make becomes the nearest it does, a shape it does not draw becomes wide."""
    said = said if isinstance(said, dict) else {}
    prompt = str(said.get("prompt") or "").strip()
    if not prompt:
        raise ClipFailed("Say what the clip should show.")
    if len(prompt) > PROMPT_MAX:
        raise ClipFailed(f"That description is {len(prompt):,} characters; the most a clip takes is "
                         f"{PROMPT_MAX:,}.")
    model = by_id(str(said.get("model") or "")) or model_for(
        PREMIUM if str(said.get("tier") or "") == PREMIUM else QUICK, org_id=org_id, cfg=cfg)
    seconds = model.nearest(said.get("seconds") if said.get("seconds") not in (None, "") else
                            model.default_seconds)
    shape = str(said.get("shape") or "wide")
    if shape not in model.shapes:
        shape = "wide"
    sound_said = said.get("sound")
    sound = model.sound and (model.sound_default if sound_said in (None, "") else bool(sound_said))
    resolution = str(said.get("resolution") or "")
    if model.resolutions and resolution not in model.resolutions:
        resolution = model.default_resolution
    if not model.resolutions:
        resolution = ""
    return ClipAsk(prompt=prompt, model=model, seconds=seconds, shape=shape, sound=sound,
                   resolution=resolution)


def money(usd: float | None) -> str:
    if usd is None:
        return "an unknown amount"
    return f"${usd:,.2f}"


def caption(ask: ClipAsk) -> str:
    """The line under a clip: which model, how long, what shape, sound or not."""
    parts = [ask.model.label, f"{ask.seconds} s", SHAPES[ask.shape][0]]
    if ask.resolution:
        parts.append(ask.resolution.upper() if ask.resolution == "4k" else ask.resolution)
    parts.append("with sound" if ask.sound else "no sound")
    return " · ".join(parts)


def file_name(prompt: str) -> str:
    words = re.sub(r"[^A-Za-z0-9 ]+", " ", prompt).split()
    stem = "-".join(words[:6]).lower() or "clip"
    return f"{stem[:60]}.mp4"


def _video_url(result: dict) -> str:
    video = result.get("video") if isinstance(result, dict) else None
    if isinstance(video, dict) and video.get("url"):
        return str(video["url"])
    videos = result.get("videos") if isinstance(result, dict) else None
    if isinstance(videos, list) and videos and isinstance(videos[0], dict):
        return str(videos[0].get("url") or "")
    return ""


async def make(ask: ClipAsk, cfg, *, store, chat: str, send, org_id: str = "") -> dict:
    """Make one clip, say where it is on the screen on the way, keep it, and return its marker.

    `send` puts a `clip` message on the chat's screens: `working` as it starts and as fal takes it
    up, then `done` with the clip, or `failed` with the sentence saying why. The clip is kept in the
    chat's own files before the page is told it is done, so a clip on the screen is one that is
    there after a reload. Raises ClipFailed, having said so on the screen.
    """
    clip_id = uuid.uuid4().hex[:12]
    line = caption(ask)
    cost = ask.model.cost(ask)
    base = {"type": "clip", "clip": clip_id, "caption": line, "shape": ask.shape,
            "seconds": ask.seconds, "prompt": ask.prompt, "cost": cost}
    await send({**base, "state": "working", "stage": "asking"})

    async def on_status(stage: str, position) -> None:
        await send({**base, "state": "working", "stage": stage,
                    "position": position if isinstance(position, int) else None})

    try:
        result = await fal.run(ask.model.endpoint, ask.model.arguments(ask), cfg=cfg, purpose="video",
                               cost_usd=cost, on_status=on_status, org_id=org_id)
        url = _video_url(result)
        if not url:
            raise ClipFailed("fal answered with no clip. Try again.", retry=True)
        data, media_type = await fal.download(url)
        made = {"kind": "clip", "by": "fal", "model": ask.model.id, "label": ask.model.label,
                "endpoint": ask.model.endpoint, "tier": ask.model.tier, "prompt": ask.prompt,
                "seconds": ask.seconds, "shape": ask.shape, "sound": ask.sound,
                "resolution": ask.resolution, "caption": line}
        if cost is not None:
            made["cost"] = round(cost, 4)
        if ask.asked:
            made["asked"] = ask.asked
        record = await asyncio.to_thread(store.save, chat, file_name(ask.prompt), data,
                                         media_type if media_type.startswith("video/") else "video/mp4",
                                         made=made)
    except fal.Failed as exc:
        await send({**base, "state": "failed", "said": exc.said, "retry": exc.retry})
        raise ClipFailed(exc.said, retry=exc.retry) from exc
    except ClipFailed as exc:
        await send({**base, "state": "failed", "said": exc.said, "retry": exc.retry})
        raise
    except Exception as exc:                       # noqa: BLE001 - said, not raised as it is
        log.exception("making or keeping a clip failed")
        failed = ClipFailed(f"The clip could not be kept: {exc}")
        await send({**base, "state": "failed", "said": failed.said})
        raise failed from exc
    from .attachments import marker

    mark = marker(record)
    await send({**base, "state": "done", "file": {k: v for k, v in mark.items() if k != "type"}})
    return mark


def said_for_tool(mark: dict, ask: ClipAsk) -> str:
    """What the model is told when its tool made a clip."""
    cost = ask.model.cost(ask)
    return (f"The clip is on the person's screen now, in the chat: {mark['name']} (id {mark['id']}), "
            f"{ask.seconds} seconds, {SHAPES[ask.shape][0].lower()}, "
            f"{'with sound' if ask.sound else 'without sound'}, made with {ask.model.label}, "
            f"costing about {money(cost)}. Say in a few words that it is there and what it cost; do not "
            "describe it, because they can watch it.")


def options(cfg=None, org_id: str | None = None) -> dict:
    """What can be made here, for the page and the tool's description."""
    return {"ready": ready(cfg, org_id), "why_not": "" if ready(cfg, org_id) else fal.why_not(),
            "models": [m.said() for m in MODELS],
            "quick": model_for(QUICK, org_id=org_id, cfg=cfg).id,
            "premium": model_for(PREMIUM, org_id=org_id, cfg=cfg).id}
