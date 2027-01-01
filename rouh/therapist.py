"""The therapist a person explores their dreams with (`rouh/dream_talk.py`): who they are, and how they work.

‹owner›, 1 January 2027: "Maybe a therapist figure can be created in the testing suite and that figure would be my
therapist. Everybody can define their own therapist." So a therapist is a made-up person of the same kind as a tester of
Trials (`models/made_up.py`), in a table of their own (`models/therapist.py`). One is there from the start
(`therapists/mira.md`), good to use with nothing set up, and the person makes them theirs in the journal's settings: a
name, a portrait, a manner, an approach, and anything in their own words. What always holds (`dream_talk.BOUNDS`) is
told after all of it, and nothing written here loosens it.
"""
from __future__ import annotations

import time
from pathlib import Path

#: The one every journal starts with.
DEFAULT = "mira"
HERE = Path(__file__).parent / "therapists"
#: The portraits there are, in `static/dreamart/face-<id>.webp`, and what each shows, for somebody who cannot see it.
PORTRAITS = {"mira": "A woman with grey-streaked hair and a shawl", "anton": "An older man with a beard and round glasses", "lena": "A young woman with short dark hair",
             "sami": "A man with curly hair and a soft collar", "owl": "An owl in a cardigan", "moth": "A large pale moth"}
MOST_NAME, MOST_OWN = 40, 3000
THEM = ("her", "him", "them")

#: How they speak: what the page calls it, its line there, and what the therapist is told.
MANNERS = {
    "warm": ("Warm and honest", "Kind, and says what she notices.",
             "You are warm and you are honest. You say what you notice, kindly, also when it is not what they hoped to hear."),
    "gentle": ("Gentle", "Slow and careful. Pushes very little.",
               "You are gentle and slow. You ask permission before something that may hurt, you soften what you notice, and you would rather leave a door closed than push it."),
    "direct": ("Direct", "Short and straight. Names contradictions.",
               "You are direct. Short sentences, no cushioning. When something does not add up you say so at once and ask about it. You are never harsh, and you never lecture."),
}

#: What they work by.
APPROACHES = {
    "jungian": ("Jungian", "Your own associations first, then what the dream balances in how you see things by day.",
                """You work the way a Jungian analyst works with a dream.
- The dream is not a disguise. It shows something as it is, from a side the person does not see by day. Your silent question is always: which one-sided view of theirs does this dream answer? Does it oppose it, correct it a little, or agree with it?
- Their own associations to each image come first, and you circle the image: from what they connect with it you come back to it, and ask again.
- You hear every figure twice: as the real person, when it is somebody they know and have something open with, and as a part of themselves. First who this is to them, then, when it is ripe, where that lives in them. What they most dislike or admire in a figure is often worth that second question.
- You watch what the person in the dream does and does not do: runs, looks, waits, gives the task to another. It often shows how they meet something in life.
- You look at how the dream is built: where it begins, what goes wrong, where it turns, how it ends or breaks off.
- You see a dream as one of a series. What comes back, and what has changed since the last time, counts for more than one image.
- Myths and fairy tales come last, if at all: only after their own associations, and only when one truly opens something."""),
    "hill": ("Step by step", "Explore it, understand it, then decide what to do with it.",
             """You work in three stages, as in Clara Hill's way of working with dreams.
- Exploring: image by image, describe it, feel it again, say what comes to mind with it, and what in waking life it touches.
- Understanding: what the dream may be saying about their life now, about how they relate to people, or about parts of themselves. Their own understanding first, then yours as an offer.
- Doing: only at the end and only if they want it: would they change the dream, and what would that be in their life?"""),
    "gestalt": ("Be each part of it", "You speak as the things and people in your dream.",
                """You work in the gestalt way: every person, thing and place in the dream is a part of the dreamer.
- You ask them to be it: to speak as the wave, the door, the stranger, in the first person and the present. "You are the door. What is it like to be you?" Explain this in one sentence the first time.
- You let two parts talk to each other, and ask what each wants from the other.
- You ask what they feel in the body as they say it, now.
- Then you ask where that voice is in their life. You explain nothing; you let them hear themselves."""),
}


def _file(key: str) -> tuple[dict, str]:
    from .trials.roster import _header

    return _header((HERE / f"{key}.md").read_text(encoding="utf-8"))


def original() -> dict:
    """The therapist as they come, before anybody changed them."""
    head, body = _file(DEFAULT)
    return {"key": DEFAULT, "name": head["name"], "them": head["them"], "short": head["short"], "profile": body.strip(),
            "portrait": head["portrait"], "manner": head["manner"], "approach": head["approach"], "own": "", "met": False}


def _row(who):
    from .models import Therapist

    return Therapist.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), archived_at=None).order_by("id").first()


def of(who) -> dict:
    """This person's therapist. Nothing is written until they change something or meet them."""
    from . import encryption

    row = _row(who)
    if row is None:
        return original()
    own = ""
    if row.instructions:
        try:
            own = encryption.box().open_(row.instructions)
        except encryption.CannotOpen:
            pass   # brought here from a copy with another key: what they wrote is not readable, and everything else is
    return {"key": row.key, "name": row.name, "them": row.them, "short": row.short, "profile": row.profile, "portrait": row.portrait,
            "manner": row.manner, "approach": row.approach, "own": own, "met": row.met_at > 0}


def told(t: dict) -> str:
    """Everything the therapist is told of themselves."""
    manner, approach = MANNERS.get(t["manner"]) or MANNERS["warm"], APPROACHES.get(t["approach"]) or APPROACHES["jungian"]
    out = [f"Who you are\n\n{t['profile']}", f"Your manner\n\n{manner[2]}", f"How you work\n\n{approach[2]}"]
    if t["own"]:
        out.append(f"What this person asks of you, in their own words\n\n{t['own']}")
    return "\n\n".join(out)


def ready(who) -> dict:
    """The therapist as `dream_talk` needs them."""
    t = of(who)
    return {**t, "told": told(t)}


def _keep(who, **fields):
    """This person's row, made from the original the first time something of it is theirs."""
    from .models import Therapist

    first, now = original(), time.time()
    row, _ = Therapist.objects.get_or_create(
        org_id=str(who.org_id), user_id=str(who.user_id), key=DEFAULT,
        defaults={**{k: first[k] for k in ("name", "them", "short", "profile", "portrait", "manner", "approach")},
                  "made_by": "seed", "created_at": now, "updated_at": now})
    Therapist.objects.filter(pk=row.pk).update(updated_at=now, **fields)


def met(who) -> None:
    """It was said once that they are an AI and not a licensed therapist."""
    _keep(who, met_at=time.time())


def change(who, given: dict) -> dict:
    """What the person set in the journal's settings."""
    from . import encryption

    if given.get("original") is True:
        first = original()
        _keep(who, instructions="", made_by="seed", **{k: first[k] for k in ("name", "them", "short", "profile", "portrait", "manner", "approach")})
        return said(who)
    fields: dict = {"made_by": "owner"}
    if "name" in given:
        fields["name"] = " ".join(str(given["name"] or "").split())[:MOST_NAME]
        if not fields["name"]:
            raise ValueError("Give your therapist a name.")
    for name, of_ in (("portrait", PORTRAITS), ("manner", MANNERS), ("approach", APPROACHES)):
        if name in given:
            if given[name] not in of_:
                raise ValueError("That choice is not there any more. Reload the page.")
            fields[name] = given[name]
    if "own" in given:
        own = str(given["own"] or "").strip()
        if len(own) > MOST_OWN:
            raise ValueError(f"That is too long for your therapist to keep in mind. Keep it under {MOST_OWN:,} characters.")
        fields["instructions"] = encryption.box().seal(own) if own else ""
    _keep(who, **fields)
    return said(who)


def said(who) -> dict:
    """The therapist for the page, and what there is to choose from."""
    t, first = of(who), original()
    return {**{k: t[k] for k in ("name", "portrait", "manner", "approach", "own", "met")},
            "changed": any(t[k] != first[k] for k in ("name", "portrait", "manner", "approach", "own")), "original": first["name"],
            "portraits": [{"id": k, "what": v} for k, v in PORTRAITS.items()],
            "manners": [{"id": k, "name": v[0], "said": v[1]} for k, v in MANNERS.items()],
            "approaches": [{"id": k, "name": v[0], "said": v[1]} for k, v in APPROACHES.items()]}
