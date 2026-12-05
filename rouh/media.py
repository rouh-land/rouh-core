"""Which model makes Rouh's pictures and videos: the media roles on the Models page.

Petar, 5 December 2026: "Model choice for media, like it already has for text. Rouh's Models
page already routes text across providers. Extending it to images and video is the natural
step. A single aggregator API (fal is the usual one) would give it GPT Image, Nano Banana,
FLUX, Kling and Veo through one key."

So text keeps its tiers and uses (`rouh/modeldefaults.py`), and media has **roles** beside
them, each a choice of one model from a catalogue across providers:

- **Roles** (`ROLES`): making a picture, changing a picture, a quick video clip, and a
  premium video with dialogue. Each has an ordered list of defaults; with nothing picked a
  role asks the first default whose provider can be asked here, and a pick whose provider has
  no key here falls back the same way, so an install with only OpenAI's key or only fal's
  works end to end.
- **Providers** (`PROVIDERS`): OpenAI, asked directly with this installation's own key
  (`rouh/imaging_openai.py`), and fal, an aggregator that serves many companies' models with
  one key (`rouh/imaging_fal.py` for pictures, the video job's `rouh/fal.py` for video). fal's key is
  typed on the Models page and kept sealed like Google's and xAI's (`providerkeys.TYPED`), or
  set in the environment as `FAL_KEY`. Another provider - a model run on this machine, say -
  is one more entry in `PROVIDERS` and its models in `CATALOGUE`.
- **The catalogue** (`CATALOGUE`): every media model there is to pick, with its fal endpoints
  (one that draws from words, one that starts from pictures handed in) and what it can do.
  The ids of the picture models are what the picture editor sends and what a picture's
  record keeps (`imaging._made`), so they are never renamed, only added to.

**Where it is kept.** In the organisation's row of `model_defaults`, under `manual["media"]`,
`{role: model id}`, beside the tiers and uses (`modeldefaults._write_manual` keeps it whatever
else is written). A role with no entry follows its defaults. Only an administrator may change
it, from the Models page (`rouh/web/defaults.py`, `{"which": "media", "role", "model"}`).

**How the rest of Rouh asks.** `pick(role)` is the model a role asks now, or None when no
provider of any of its models can be asked here; `why_none(role)` says why in words. The
picture code (`rouh/imaging.py`) asks for "picture" and "picture_edit", and the video code
for "video_quick" and "video_premium".
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

log = logging.getLogger("rouh.media")

IMAGE = "image"
VIDEO = "video"

OPENAI = "openai"
FAL = "fal"

PROVIDER_NAMES = {OPENAI: "OpenAI", FAL: "fal"}

#: What each provider is, for the page.
PROVIDER_SAID = {
    OPENAI: "OpenAI's own picture models, with this server's OpenAI key.",
    FAL: "One key for many companies' picture and video models: GPT Image, Nano Banana, FLUX, "
         "Kling and Veo. You pay fal per picture or per second of video.",
}

#: Where fal's keys are made.
FAL_KEYS_URL = "https://fal.ai/dashboard/keys"


@dataclass(frozen=True)
class MediaModel:
    """One model that makes pictures or videos, and where it is asked."""

    id: str
    kind: str
    provider: str
    label: str
    note: str = ""
    #: fal's endpoint that makes it from words, and the one that starts from pictures handed in.
    endpoint: str = ""
    edit_endpoint: str = ""
    #: Whether it can start from a picture (change one, or keep a face or a logo), and be
    #: told the one area to change.
    edits: bool = True
    masks: bool = False
    #: Whether it speaks: a video with dialogue and sound.
    sound: bool = False

    @property
    def provider_name(self) -> str:
        return PROVIDER_NAMES.get(self.provider, self.provider)

    def said(self) -> dict:
        return {"id": self.id, "kind": self.kind, "provider": self.provider,
                "provider_name": self.provider_name, "label": self.label, "note": self.note,
                "edits": self.edits, "masks": self.masks, "sound": self.sound}


def _openai_pictures() -> list[MediaModel]:
    """OpenAI's own picture models, as `imaging_openai` lists them."""
    from . import imaging_openai

    return [MediaModel(m.id, IMAGE, OPENAI, m.label, m.note, edits=m.edits, masks=m.masks)
            for m in imaging_openai.MODELS]


def _fal_pictures() -> list[MediaModel]:
    """fal's picture models, as `imaging_fal` lists them."""
    from . import imaging_fal

    return [MediaModel(m.id, IMAGE, FAL, m.label, m.note, edits=m.edits, masks=m.masks)
            for m in imaging_fal.MODELS]


#: fal's video models, as its own list named them on 5 December 2026 (api.fal.ai/v1/models):
#: the video job's `rouh/video.py` asks them through `rouh/fal.py`.
FAL_MODELS = [
    MediaModel("fal/kling-4-flash", VIDEO, FAL, "Kling 4.0 Flash",
               "Quick, cheap clips", endpoint="kling/v4/flash/text-to-video",
               edit_endpoint="kling/v4/flash/image-to-video"),
    MediaModel("fal/kling-4", VIDEO, FAL, "Kling 4.0",
               "Kling's full model, for smoother motion", endpoint="kling/v4/text-to-video",
               edit_endpoint="kling/v4/image-to-video"),
    MediaModel("fal/veo-3.1-fast", VIDEO, FAL, "Veo 3.1 Fast",
               "Google's video with sound and dialogue, quicker and cheaper",
               endpoint="fal-ai/veo3.1/fast", edit_endpoint="fal-ai/veo3.1/fast/image-to-video",
               sound=True),
    MediaModel("fal/veo-3.1", VIDEO, FAL, "Veo 3.1",
               "Google's best video, with sound and dialogue", endpoint="fal-ai/veo3.1",
               edit_endpoint="fal-ai/veo3.1/image-to-video", sound=True),
]


def catalogue() -> list[MediaModel]:
    """Every media model there is to pick, OpenAI's own first."""
    return _openai_pictures() + _fal_pictures() + list(FAL_MODELS)


def model(model_id: str) -> MediaModel | None:
    return next((m for m in catalogue() if m.id == model_id), None)


@dataclass(frozen=True)
class Role:
    """One thing Rouh makes, as the Models page lists it."""

    id: str
    kind: str
    name: str
    said: str
    #: Asked first to last when nothing is picked, or the pick cannot be asked here.
    defaults: tuple = field(default_factory=tuple)
    #: Whether it starts from pictures handed in, so only a model that edits fits.
    edits: bool = False


ROLES = (
    Role("picture", IMAGE, "Making pictures",
         "A new picture from your words, asked in the chat or with the picture button.",
         ("gpt-image-2.5-flare", "openai/gpt-image-2.6/flare", "google/nano-banana-2.1")),
    Role("picture_edit", IMAGE, "Changing pictures",
         "A picture changed by your words or in a painted area, More like this, and new "
         "pictures that keep something from yours, such as a face or a logo.",
         ("gpt-image-2.5-flare", "google/nano-banana-2.1", "openai/gpt-image-2.6/flare"),
         edits=True),
    Role("video_quick", VIDEO, "Quick video clips",
         "A short clip from words or a picture, when it does not need to talk.",
         ("fal/kling-4-flash", "fal/kling-4")),
    Role("video_premium", VIDEO, "Premium video",
         "A video with sound and people speaking, for when it has to be good.",
         ("fal/veo-3.1", "fal/veo-3.1-fast")),
)
BY_ID = {r.id: r for r in ROLES}


class Refused(ValueError):
    """A change that was not made, with why in words a person can read."""


def ready(provider: str, org_id: str | None = None, cfg=None) -> bool:
    """Whether this provider can be asked here: its key is set."""
    from . import providerkeys

    try:
        return providerkeys.has(provider, org_id, cfg)
    except Exception:                      # noqa: BLE001 - no key read is no key
        log.debug("whether %s can be asked could not be read", provider, exc_info=True)
        return False


def fal_there() -> bool:
    """Whether this Rouh has the code that asks fal (`rouh/fal.py`, which came with video)."""
    import importlib.util
    import sys

    if sys.modules.get("rouh.fal") is not None:
        return True
    try:
        return importlib.util.find_spec("rouh.fal") is not None
    except Exception:                      # noqa: BLE001
        return False


def why_not(provider: str) -> str:
    if provider == OPENAI:
        return "This server has no OpenAI key."
    if provider == FAL:
        return "There is no fal key: add one under Pictures and video on the Models page."
    return f"{PROVIDER_NAMES.get(provider, provider)} is not set up here."


def askable(m: MediaModel, org_id=None, cfg=None, readies: dict | None = None) -> bool:
    """Whether this model can be asked here: its provider's key is set, and for a video
    through fal, this Rouh has the code that asks fal's queue (`rouh/fal.py`)."""
    readies = {} if readies is None else readies
    if m.provider not in readies:
        readies[m.provider] = ready(m.provider, org_id, cfg)
    if not readies[m.provider]:
        return False
    return not (m.kind == VIDEO and m.provider == FAL and not fal_there())


def fits(role: Role, m: MediaModel) -> bool:
    return m.kind == role.kind and (m.edits or not role.edits)


def options(role_id: str) -> list[MediaModel]:
    role = BY_ID[role_id]
    return [m for m in catalogue() if fits(role, m)]


def chosen(org_id: str | None = None) -> dict:
    """`{role: model id}`, what the organisation picked, by hand."""
    from .modeldefaults import _row

    row = _row(org_id)
    manual = (getattr(row, "manual", None) or {}) if row is not None else {}
    got = manual.get("media") if isinstance(manual, dict) else None
    if not isinstance(got, dict):
        return {}
    return {str(k): str(v) for k, v in got.items() if k in BY_ID and isinstance(v, str) and v}


def _pick(role: Role, picked: str, org_id, cfg) -> tuple[MediaModel | None, bool]:
    """The model the role asks, and whether that is the pick (False: a default stood in)."""
    readies: dict = {}

    def can(m: MediaModel) -> bool:
        return askable(m, org_id, cfg, readies)

    first = model(picked) if picked else None
    if first is not None and fits(role, first) and can(first):
        return first, True
    for one in role.defaults:
        m = model(one)
        if m is not None and fits(role, m) and can(m):
            return m, False
    for m in options(role.id):
        if can(m):
            return m, False
    return None, False


def pick(role_id: str, org_id: str | None = None, cfg=None) -> MediaModel | None:
    """The model this role asks here and now, or None when none of its models can be asked."""
    role = BY_ID[role_id]
    return _pick(role, chosen(org_id).get(role_id, ""), org_id, cfg)[0]


def why_none(role_id: str, org_id: str | None = None, cfg=None) -> str:
    """Why a role has nothing to ask, in words, with what to do about it."""
    role = BY_ID[role_id]
    if role.kind == VIDEO and not fal_there() and ready(FAL, org_id, cfg):
        return "This Rouh cannot make video yet: that comes with Rouh's video update."
    providers = []
    for m in options(role_id):
        if m.provider not in providers:
            providers.append(m.provider)
    if providers == [FAL]:
        return (f"{role.name} needs a fal key, and there is none. Add one under Pictures and video on the "
                "Models page.")
    return (f"{role.name} needs an OpenAI or a fal key, and there is neither. Add a fal key "
            "under Pictures and video on the Models page.")


def put(org_id: str, role_id: str, model_id: str, *, by: str = "") -> None:
    """Keep a role's model, or follow its defaults again with an empty one."""
    from . import modeldefaults

    if role_id not in BY_ID:
        raise Refused(f"There is no media role called {role_id!r}: it is one of "
                      + ", ".join(BY_ID) + ".")
    role = BY_ID[role_id]
    model_id = str(model_id or "").strip()
    if model_id:
        m = model(model_id)
        if m is None or not fits(role, m):
            raise Refused(f"{model_id} is not a model for {role.name.lower()}.")
    row = modeldefaults._row(org_id)
    manual = dict((getattr(row, "manual", None) or {}) if row is not None else {})
    media = dict(manual.get("media") or {}) if isinstance(manual.get("media"), dict) else {}
    if model_id:
        media[role_id] = model_id
    else:
        media.pop(role_id, None)
    manual["media"] = media
    from .models import ModelDefaults

    import time

    ModelDefaults.objects.update_or_create(
        org_id=str(org_id), defaults={"manual": manual, "changed_by": str(by or "")[:120],
                                      "changed_at": time.time()})
    log.info("%s for %s is now %s, by %s", role_id, org_id, model_id or "its defaults",
             by or "somebody")


def shown(org_id: str | None = None, cfg=None) -> dict:
    """What the Models page draws under Media."""
    from . import providerkeys

    picked = chosen(org_id)
    readies = {p: ready(p, org_id, cfg) for p in PROVIDER_NAMES}
    providers = []
    for p in PROVIDER_NAMES:
        row = {"id": p, "name": PROVIDER_NAMES[p], "said": PROVIDER_SAID[p], "has": readies[p],
               "typed": p in providerkeys.TYPED}
        if p == FAL:
            row.update(providerkeys.typed_shown(p, org_id, cfg))
            row["where"] = FAL_KEYS_URL
        providers.append(row)
    roles = []
    for role in ROLES:
        now, own = _pick(role, picked.get(role.id, ""), org_id, cfg)
        default, _ = _pick(role, "", org_id, cfg)
        roles.append({
            "id": role.id, "kind": role.kind, "name": role.name, "said": role.said,
            "picked": picked.get(role.id, ""), "model": now.id if now else "",
            "model_name": now.label if now else "", "provider_name": now.provider_name if now else "",
            "default": default.id if default else "",
            "fell_back": bool(picked.get(role.id)) and not own,
            "none": now is None, "why_none": "" if now else why_none(role.id, org_id, cfg),
            "needs": [] if now else sorted({m.provider for m in options(role.id)
                                            if not readies.get(m.provider)}),
            "options": [{**m.said(), "ready": askable(m, org_id, cfg, dict(readies))}
                        for m in options(role.id)]})
    return {"providers": providers, "roles": roles}
