"""Ideas, at /ideas: things Rouh can do for the person, each one press from a chat that does it.

The owner, 19 December 2026 (task 239): "Make the same feature in Rouh. Obviously, Rouh can do a lot
more, so we will be adding to this feature list, or ideas list." It is a list of first-person offers
grouped by part of life, each opening a sheet with one button that starts it.

- **The words are a data file**, `rouh/ideas.json`, so ideas are added without touching code: its
  groups in order, and every idea's offer (Rouh speaking, one line), its second line (how, and what it
  needs), the exact words a chat is started with (`say`), its glyph, the connections it needs, the
  Guide tip that teaches it (`lesson`, one source for how: `rouh/handholding.json`) and the gene it uses.
- **Whether an idea is ready** is what the Guide's badges say of its connections
  (`handholding.status`): Connected, Needs attention, Not connected, or Status unknown, never a false
  Not connected. An idea whose gene is not on in this organisation is not offered at all
  (`genes.here`).
- **The words are Rouh's own.** The owner, 19 December 2026: "I wouldn't want to be called on for
  copy-pasting the text itself". Every offer, line, say and "makes" is checked against the lines of other
  assistants' idea pages (`LOOKALIKE`), kept as word fingerprints so their text is never in this repository:
  `problems` refuses a line within `TOO_CLOSE` of one (difflib's ratio over the words, normalised, whole line
  and sentence by sentence) or one that shares `RUN` words in a row with one. The owner asked the same day
  that no other assistant be named in what ships, so a data file holding one of the names fingerprinted
  under `names` there is refused too (whole words, so longer words that start the same are fine).
- **"Not for me"** is kept per person, in `user_settings` under `NAME`, as {idea id: when}; both ids are
  in every query (AGENTS.md, "Whose data is it"). An id the data file no longer has is dropped on read.

Nothing here asks a model: an idea is started in an ordinary chat, by the page (`ideaspage.js`).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import logging
import os
import re
import time

log = logging.getLogger("rouh.ideas")

#: Where each person's hidden ideas are kept, in `user_settings`.
NAME = "ideas_hidden"
#: The data file: every word on the page.
FILE = os.path.join(os.path.dirname(__file__), "ideas.json")
#: The connections an idea may name in `needs`: the Guide's badges (`handholding.status`).
NEEDS = ("google", "apple_contacts", "slack", "hue", "dreame", "telegram", "cloudflare", "mcp", "payments",
         "meetings")
#: What each of them is called on the page.
NEED_NAMES = {"google": "Google", "apple_contacts": "iCloud contacts", "slack": "Slack", "hue": "Philips Hue",
              "dreame": "the robot vacuum", "telegram": "Telegram", "cloudflare": "Cloudflare",
              "mcp": "an MCP server", "payments": "payments", "meetings": "the meeting library"}
#: The Guide's tip that connects each of them, for an idea's "How to connect".
NEED_LESSONS = {"google": "google", "apple_contacts": "icloud-contacts", "slack": "slack", "hue": "lights",
                "dreame": "vacuum", "telegram": "telegram", "cloudflare": "cloudflare", "mcp": "mcp",
                "payments": "payments", "meetings": "meetings"}

#: Word fingerprints of other assistants' idea pages (task 239), never their text.
LOOKALIKE = os.path.join(os.path.dirname(__file__), "ideas_lookalike.json")
#: How alike a line may be to one of theirs, as difflib's ratio over normalised words.
TOO_CLOSE = 0.6
#: How many words in a row a line may never share with one of theirs.
RUN = 6
#: The fewest words a sentence needs to be compared on its own (shorter ones are too alike by chance).
SENTENCE = 5

_HELD: dict = {}


def _words(text: str) -> list[str]:
    """Lower case words, with curly quotes made straight and every other mark dropped."""
    return re.sub(r"[^a-z0-9' ]+", " ", str(text).lower().replace("\u2019", "'")).split()


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?;:])\s+", str(text)) if len(_words(s)) >= SENTENCE]


def fingerprint(text: str) -> list[str]:
    """A line as one short hash per word: enough to measure likeness, never enough to print it."""
    return [hashlib.sha256(w.encode()).hexdigest()[:8] for w in _words(text)]


def _lookalike_file() -> dict:
    try:
        with open(LOOKALIKE, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def lookalike() -> list[list[str]]:
    """The fingerprinted lines to keep away from, each line whole and each of its sentences."""
    return [str(x).split() for x in _lookalike_file().get("lines", [])]


def learn(texts: list[str]) -> int:
    """Add other assistants' lines to `LOOKALIKE`, as fingerprints, whole and sentence by sentence."""
    try:
        with open(LOOKALIKE, encoding="utf-8") as fh:
            held = json.load(fh)
    except (OSError, ValueError):
        held = {}
    lines = set(held.get("lines", []))
    before = len(lines)
    for t in texts:
        for part in [t] + _sentences(t):
            if len(_words(part)) >= 2:
                lines.add(" ".join(fingerprint(part)))
    held["about"] = held.get("about") or (
        "Word fingerprints (the first 8 hex of each normalised word's SHA-256) of the lines on other assistants' "
        "idea pages, so `python -m rouh.ideas` can refuse a line of ours that copies one. Never their text.")
    held["lines"] = sorted(lines)
    with open(LOOKALIKE, "w", encoding="utf-8") as fh:
        json.dump(held, fh, indent=0)
        fh.write("\n")
    return len(lines) - before


def copied(text: str, theirs: list[list[str]] | None = None) -> str:
    """Why a line of ours reads like one of theirs, or "" when it does not."""
    theirs = lookalike() if theirs is None else theirs
    if not theirs:
        return ""
    runs = {tuple(t[k:k + RUN]) for t in theirs for k in range(len(t) - RUN + 1)}
    ours = [fingerprint(text)] + [fingerprint(s) for s in _sentences(text)]
    whole = ours[0]
    for k in range(len(whole) - RUN + 1):
        if tuple(whole[k:k + RUN]) in runs:
            return f"it shares {RUN} words in a row with another assistant's idea"
    for mine in ours:
        if len(mine) < 3:
            continue
        for t in theirs:
            sm = difflib.SequenceMatcher(None, mine, t, autojunk=False)
            if sm.real_quick_ratio() >= TOO_CLOSE and sm.quick_ratio() >= TOO_CLOSE and sm.ratio() >= TOO_CLOSE:
                return f"it reads too like another assistant's idea ({sm.ratio():.2f}, the most is {TOO_CLOSE})"
    return ""


def content() -> dict:
    """The data file, read again whenever it changes on disk, in the words this Rouh's screen uses."""
    from .wording import ours

    got = _content()
    return ours("ideas", got, id(got))


def _content() -> dict:
    try:
        at = os.path.getmtime(FILE)
    except OSError:
        return {}
    held = _HELD.get("content")
    if held and held[0] == at:
        return held[1]
    with open(FILE, encoding="utf-8") as fh:
        got = json.load(fh)
    _HELD["content"] = (at, got)
    return got


def ideas(data: dict | None = None) -> list[dict]:
    data = content() if data is None else data
    return [i for i in data.get("ideas", []) if i.get("id")]


def ids(data: dict | None = None) -> set[str]:
    return {i["id"] for i in ideas(data)}


def problems(data: dict | None = None) -> list[str]:
    """What is wrong with the data file, in words: run as `python -m rouh.ideas`."""
    data = content() if data is None else data
    out: list[str] = []
    groups = [g.get("id") for g in data.get("groups", [])]
    if len(groups) != len(set(groups)):
        out.append("two groups share an id")
    seen: set[str] = set()
    try:
        from . import handholding

        # Every lesson in the file, those only some Rouhs are shown included.
        lessons = handholding.step_ids(handholding.content())
    except Exception:  # noqa: BLE001 - checked without the Guide when it cannot be read
        lessons = None
    if lessons is not None:
        out += [f"what connects {k} is a tip the Guide does not have: {v}" for k, v in NEED_LESSONS.items()
                if v not in lessons]
    out += [f"{k} has no name or no tip in NEED_NAMES / NEED_LESSONS" for k in NEEDS
            if k not in NEED_NAMES or k not in NEED_LESSONS]
    try:
        from . import genes

        known_genes = set(genes.BY_ID)
    except Exception:  # noqa: BLE001
        known_genes = None
    theirs = lookalike()
    names = set(_lookalike_file().get("names", []))
    named = sorted({w for w in _words(json.dumps(data, ensure_ascii=False)) if fingerprint(w)[0] in names})
    if named:
        out.append(f"the ideas name another assistant ({', '.join(named)}): what ships is Rouh's alone, "
                   "with no other product named")
    for i in data.get("ideas", []):
        iid = str(i.get("id") or "")
        if not iid or not iid.replace("-", "").isalnum() or iid != iid.lower():
            out.append(f"an idea has no id, or one that is not lower case letters, digits and dashes: {iid!r}")
            continue
        if iid in seen:
            out.append(f"{iid}: the id is used twice")
        seen.add(iid)
        if i.get("group") not in groups:
            out.append(f"{iid}: its group {i.get('group')!r} is not one of the groups")
        for key, most in (("offer", 120), ("line", 220), ("say", 600)):
            text = str(i.get(key) or "")
            if not text.strip():
                out.append(f"{iid}: it has no {key}")
            elif len(text) > most:
                out.append(f"{iid}: its {key} is longer than {most} characters")
            if "—" in text:
                out.append(f"{iid}: its {key} has an em dash; use a plain dash")
            why = copied(text, theirs)
            if why:
                out.append(f"{iid}: its {key} is not our own words: {why}")
        for made in i.get("makes") or []:
            why = copied(made, theirs)
            if why:
                out.append(f"{iid}: what it makes ({made!r}) is not our own words: {why}")
        for need in i.get("needs", []):
            if need not in NEEDS:
                out.append(f"{iid}: it needs {need!r}, which is not a connection the page can read")
        if lessons is not None and i.get("lesson") and i["lesson"] not in lessons:
            out.append(f"{iid}: its lesson {i['lesson']!r} is not a tip in the Guide")
        if known_genes is not None and i.get("gene") and i["gene"] not in known_genes:
            out.append(f"{iid}: its gene {i['gene']!r} is not a gene")
        if i.get("glyph") and i["glyph"] not in (data.get("glyphs") or {}):
            out.append(f"{iid}: its glyph {i['glyph']!r} is not drawn in glyphs")
    return out


def hidden(who) -> dict:
    """{idea id: when it was hidden}, for the ideas the data file still has."""
    from .models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    if not isinstance(held, dict):
        return {}
    known = ids()
    return {k: v for k, v in held.items() if k in known}


def hide(who, idea: str, gone: bool) -> dict:
    """Hide an idea for this person ("Not for me"), or show it again. ValueError for an idea the page does
    not have."""
    from django.db import transaction

    from .models import UserSetting

    if idea not in ids():
        raise ValueError("There is no such idea.")
    with transaction.atomic():
        row = (UserSetting.objects.select_for_update()
               .filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME).first())
        try:
            held = json.loads(row.value) if row and row.value else {}
        except (TypeError, ValueError):
            held = {}
        if not isinstance(held, dict):
            held = {}
        if gone:
            held[idea] = held.get(idea) or time.time()
        else:
            held.pop(idea, None)
        UserSetting.objects.bulk_create(
            [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME,
                         value=json.dumps(held), updated_at=time.time())],
            update_conflicts=True, unique_fields=["user_id", "name"],
            update_fields=["org_id", "value", "updated_at"])
    return hidden(who)


def _offered(who) -> list[dict]:
    """The ideas whose gene is on in this organisation (`genes.here`); one with no gene always is."""
    from . import genes

    org = getattr(who, "org_id", None) or None
    out = []
    for i in ideas():
        g = i.get("gene")
        try:
            if g and not genes.here(g, org):
                continue
        except Exception:  # noqa: BLE001 - an idea whose gene cannot be read is still offered
            log.exception("ideas: whether gene %s is here could not be read", g)
        out.append(i)
    return out


def page(who) -> dict:
    """Everything the page draws: the groups, the ideas on offer, what each needs and its state, and what
    this person hid."""
    from . import handholding

    try:
        conns = handholding.status(who)
    except Exception:  # noqa: BLE001 - the page says "status unknown" instead
        log.exception("ideas: the connections could not be read")
        conns = None
    data = content()
    lessons = {}
    try:
        lessons = {les["id"]: les.get("title") or "" for les in handholding.lessons()}
    except Exception:  # noqa: BLE001 - an idea is drawn without its tip's title
        log.exception("ideas: the Guide's tips could not be read")
    out = []
    for i in _offered(who):
        needs = []
        for key in i.get("needs", []):
            s = (conns or {}).get(key) or {"kind": "unknown", "words": "Status unknown"}
            needs.append({"key": key, "name": NEED_NAMES.get(key, key), "kind": s.get("kind") or "unknown",
                          "words": s.get("words") or "", "said": s.get("said") or "",
                          "lesson": NEED_LESSONS.get(key, "")})
        idea = {k: i.get(k) for k in ("id", "group", "offer", "line", "say", "glyph", "lesson", "gene", "origin", "makes")}
        idea["needs"] = needs
        idea["ready"] = all(n["kind"] == "live" for n in needs)
        idea["lesson_title"] = lessons.get(i.get("lesson") or "", "")
        out.append(idea)
    return {"title": data.get("title") or "Ideas", "intro": data.get("intro") or "",
            "more": data.get("more") or "", "groups": data.get("groups", []), "glyphs": data.get("glyphs", {}),
            "ideas": out, "hidden": hidden(who)}


if __name__ == "__main__":  # pragma: no cover - the data file's check, run by hand
    import sys

    if sys.argv[1:2] == ["--learn"]:
        # python -m rouh.ideas --learn theirs.json ...: each file a JSON list of another assistant's lines
        texts = []
        for path in sys.argv[2:]:
            with open(path, encoding="utf-8") as fh:
                texts += [str(t) for t in json.load(fh) if str(t).strip()]
        print(f"{learn(texts)} new fingerprints, from {len(texts)} lines")
    found = problems()
    for p in found:
        print(p)
    print(f"{len(ideas())} ideas, {len(content().get('groups', []))} groups, checked against "
          f"{len(lookalike())} lines of other assistants, {len(found)} problems")
    raise SystemExit(1 if found else 0)
