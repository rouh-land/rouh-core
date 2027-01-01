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
#: A picture server of the person's own, by its address (`rouh/imaging_local.py`): the same
#: string as `providerkeys.PICTURES`, never "local", which is the server that answers in words.
LOCAL_PICTURES = "local_pictures"

#: Pictures on the owner's own ChatGPT plan, drawn by Codex in the worker (`one/codex_draw.py`), for their dreams.
CHATGPT_PLAN = "chatgpt_plan"
PLAN_PICTURES = "chatgpt-plan/pictures"
PROVIDER_NAMES = {LOCAL_PICTURES: "Your own picture server", CHATGPT_PLAN: "Your ChatGPT plan", OPENAI: "OpenAI", FAL: "fal"}

#: What each provider is, for the page.
PROVIDER_SAID = {
    LOCAL_PICTURES: "Pictures drawn on your own hardware, such as FLUX 3 Image Klein, at no cost each. "
                    "Its address goes under Providers, above.",
    CHATGPT_PLAN: "ChatGPT's own pictures, on the plan Codex is signed in with, at no cost more.",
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
    #: The only roles it is offered for, when it is not for every one of its kind.
    only: tuple = ()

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


PLAN_MODELS = (
    MediaModel(PLAN_PICTURES, IMAGE, CHATGPT_PLAN, "ChatGPT", "On your ChatGPT plan: nothing more to pay", only=("dream_picture", "travel_poster")),
)


def _local_pictures(org_id: str | None = None) -> list[MediaModel]:
    """The models a picture server of the organisation's own offers, once its address is saved."""
    try:
        from . import imaging_local

        listed = imaging_local.model_ids(org_id)
    except Exception:                      # noqa: BLE001 - no record read is no server
        log.debug("the picture server's models could not be read", exc_info=True)
        return []
    return [MediaModel(ours, IMAGE, LOCAL_PICTURES, name,
                       "On your own server: costs nothing per picture", masks=True)
            for ours, name in listed]


def catalogue(org_id: str | None = None) -> list[MediaModel]:
    """Every media model there is to pick: your own picture server's, then OpenAI's own, then fal's."""
    return _local_pictures(org_id) + list(PLAN_MODELS) + _openai_pictures() + _fal_pictures() + list(FAL_MODELS)


def model(model_id: str, org_id: str | None = None) -> MediaModel | None:
    return next((m for m in catalogue(org_id) if m.id == model_id), None)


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
    #: Whether nothing is ever paid for it by itself: a plan the owner has already or a server of their own draws it,
    #: and another model only when it was picked by hand. And whether the one picked is the only one ever asked.
    free: bool = False


ROLES = (
    Role("picture", IMAGE, "Making pictures",
         "A new picture from your words, asked in the chat or with the picture button.",
         ("gpt-image-2.5-flare", "openai/gpt-image-2.6/flare", "google/nano-banana-2.1")),
    Role("picture_edit", IMAGE, "Changing pictures",
         "A picture changed by your words or in a painted area, More like this, and new "
         "pictures that keep something from yours, such as a face or a logo.",
         ("gpt-image-2.5-flare", "google/nano-banana-2.1", "openai/gpt-image-2.6/flare"),
         edits=True),
    # The dream journal (`rouh/dream_pictures.py`): a picture for every dream, so never a paid one by itself.
    Role("dream_picture", IMAGE, "Dream pictures",
         "The heading picture of each dream in the dream journal. Drawn on your ChatGPT plan or your own picture "
         "server, at no cost more; a paid model draws them only if you pick it. The one picked is the only one asked.",
         (PLAN_PICTURES,), edits=True, free=True),
    # Travel (`rouh/travel_posters.py`, `rouh/travel_things.py`): each trip's poster and each new thing's picture, never a
    # paid one by itself.
    Role("travel_poster", IMAGE, "Travel pictures",
         "The poster of each trip in Travel, with the real place behind the suitcase, and the picture of each thing you add that "
         "has none yet, each painted once. Drawn on your ChatGPT plan, at no cost more; a paid model draws them only if you pick "
         "it. Without it Rouh's own ready pictures stand there.",
         (PLAN_PICTURES,), edits=True, free=True),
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
        if provider == CHATGPT_PLAN:
            from . import codex_plan

            return codex_plan.on() is True and codex_plan.here(org_id)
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
    if provider == CHATGPT_PLAN:
        return "Codex is not signed in with a ChatGPT plan here: that is done under Connections."
    if provider == LOCAL_PICTURES:
        return "No picture server of your own is set up: add its address under Providers on the Models page."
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
    return m.kind == role.kind and (m.edits or not role.edits) and (not m.only or role.id in m.only)


def options(role_id: str, org_id: str | None = None) -> list[MediaModel]:
    role = BY_ID[role_id]
    return [m for m in catalogue(org_id) if fits(role, m)]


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

    first = model(picked, org_id) if picked else None
    if first is not None and fits(role, first) and can(first):
        return first, True
    if role.free:
        # A dream goes where its owner said and nowhere else: a pick that cannot be asked is said, never stood in for.
        first = None if picked else next((m for m in [model(i, org_id) for i in role.defaults] + _local_pictures(org_id)
                                          if m is not None and fits(role, m) and can(m)), None)
        return first, False
    # A picture server of the person's own comes before every default once it is saved: setting
    # it up is saying where pictures are to be drawn (Petar, 5 December 2026).
    for m in _local_pictures(org_id):
        if fits(role, m) and can(m):
            return m, False
    for one in role.defaults:
        m = model(one)
        if m is not None and fits(role, m) and can(m):
            return m, False
    for m in options(role.id, org_id):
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
    if role.free:
        return (f"{role.name} are drawn on your ChatGPT plan, once Codex is signed in with it, or on a picture server of your own. "
                "There is neither, or the one picked cannot be asked now. Pick another model here.")
    if role.kind == VIDEO and not fal_there() and ready(FAL, org_id, cfg):
        return "This Rouh cannot make video yet: that comes with Rouh's video update."
    providers = []
    for m in options(role_id):
        if m.provider not in providers:
            providers.append(m.provider)
    if providers == [FAL]:
        return (f"{role.name} needs a fal key, and there is none. Add one under Pictures and video on the "
                "Models page.")
    return (f"{role.name} needs an OpenAI or a fal key, or a picture server of your own, and there is "
            "none. Add a fal key under Pictures and video, or your server's address under Providers, "
            "on the Models page.")


def put(org_id: str, role_id: str, model_id: str, *, by: str = "") -> None:
    """Keep a role's model, or follow its defaults again with an empty one."""
    from . import modeldefaults

    if role_id not in BY_ID:
        raise Refused(f"There is no media role called {role_id!r}: it is one of "
                      + ", ".join(BY_ID) + ".")
    role = BY_ID[role_id]
    model_id = str(model_id or "").strip()
    if model_id:
        m = model(model_id, org_id)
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
            "needs": [] if now else sorted({m.provider for m in options(role.id, org_id)
                                            if not readies.get(m.provider)}),
            "options": [{**m.said(), "ready": askable(m, org_id, cfg, dict(readies))}
                        for m in options(role.id, org_id)]})
    return {"providers": providers, "roles": roles}
