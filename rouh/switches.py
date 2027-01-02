"""Feature switches: one on/off switch per feature, the organisation's.

Petar, 6 October 2026, setting up the nightly feature run (`rouh/nightly_feature.py`):
every feature it builds is built behind an on/off switch of its own, and his Reject and
undo turns that switch off at once, before anything is reverted, so the feature stops the
moment he says so rather than when a run has finished undoing it.

**Using one.** A feature asks whether it is on where it starts doing anything, by its
name, and does nothing when it is off::

    from rouh import switches

    if not switches.on("calendar_digest"):
        return

A name is lowercase letters, digits and underscores. A switch nobody has written is on,
so a feature works the moment it is deployed; it registers itself with a title for the
Settings page by `register`. The nightly run registers its genes' switches off (its
`nightly_switch` and `nightly_gene` tools): since 13 October 2026 a gene it builds is a
candidate until Petar keeps it in Mutations (`rouh/evolution.py`, EVOLUTION.md).

**Where it is seen.** A gene's switch is its row's in Evolution, Mutations (`rouh/evolution.py`),
where Keep, Turn off and Turn on again turn it. Every other switch, Rouh's own and a shared
gene's, is listed with its state under Other switches, in Mutations' In your Rouh
(`evolution.other_switches`), and turned there. Until 14 October 2026 they were all on
Settings, Services; Services is now what is paid for (`rouh/services.py`) and has no switches.
Any switch is also turned with
``python manage.py feature_switch <name> on|off``.

**The Creator Rouh's own.** Petar, 11 December 2026, of the build-Rouh-faster genes and their
"says so, with Fix it" notices: "whatever I like should stay only for me and my creator Rouh, not
for the Rouh instances of other people." So the switches of those genes (`GENES` in every
`rouh/build_*.py`, `creator_only`) are off wherever nobody wrote them, on every Rouh but the
Creator Rouh (the preset Creator Rouh, `lean.preset`), a fresh install included: the first read
there writes the switch off, with its title, so its owner finds it under Other switches and can
turn it on. A switch already written is never changed, on any Rouh, so the Creator Rouh's stay as
Petar left them. While the preset cannot be told yet, such a switch reads off and nothing is written.

**Genes on trial.** Petar, 13 December 2026 (task 232, W4), of the 62 genes still on trial ("lab"):
"Yes, that should be just for me. Fix it." So the switch of every gene on trial
(`genes.trial_switches`; a gene with no switch of its own is shown by `trial_<id>`) is creator-only
the same way, and two things more: on a Rouh that is surely not the Creator Rouh, a trial switch
that Rouh itself wrote on (`changed_by` "registered", as a feature does the first time it runs) is
turned off once, since no person chose it; one a person turned is left as they left it. And while
the preset cannot be told (a first start, before the protected core answers), a creator-only switch
nobody wrote reads off and nothing is written; the Creator Rouh's preset is stored from its first
answer on, so it never loses them (until 15 December 2026 a trial switch read on then). A gene every Rouh works through stays on everywhere (`genes.EVERY_ROUH`).

**Asked for, or its trial ended.** Petar, 16 December 2026 (task 232, W4): "people get immediately the
features I requested and wait for trials to time out, which should make them automatically accepted."
So only a gene still on trial is the Creator Rouh's alone (`genes.on_trial`): a gene the owner asked for
(`"origin": "requested"`) never is, and a self-evolved one is accepted by itself `genes.TRIAL_TIMEOUT_DAYS`
after its `trial_since`. A switch Rouh wrote off while its gene was the Creator Rouh's alone
(`CREATOR_ONLY_BY`) is turned on once when it no longer is (`ACCEPTED_BY`); one a person turned is left.

**Whose.** A feature is the install's, so a switch is keyed by `org_id`, and every query
here names it (`AGENTS.md`, "Whose data is it"). A call that names no organisation means
the one the speaker belongs to, else the install's own (`tenancy.org_now`).

Reading one is a database read, kept for a few seconds so a feature asked about in a loop
does not ask the database every time; turning one off clears that at once in this process.
"""
from __future__ import annotations

import logging
import re
import threading
import time

log = logging.getLogger("rouh.switches")

#: What a switch may be called.
NAME = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
#: How long a switch's state is kept before it is read again, in seconds.
FRESH = 5.0

_seen: dict[tuple[str, str], tuple[float, bool]] = {}
_lock = threading.Lock()


class Refused(ValueError):
    """A switch that cannot be named or changed, with the reason."""


def _org(org_id) -> str:
    if org_id:
        return str(org_id)
    from .modeldefaults import org_now

    return str(org_now())


def clean(name) -> str:
    """The switch's name as it is kept, or Refused."""
    text = str(name or "").strip().lower().replace("-", "_").replace(" ", "_")
    if not NAME.match(text):
        raise Refused(f"{name!r} is not a switch's name: lowercase letters, digits and "
                      "underscores, starting with a letter, such as calendar_digest.")
    return text


def _model():
    from .models import FeatureSwitch

    return FeatureSwitch


def on(name: str, org_id: str | None = None) -> bool:
    """Whether the feature is on. Never raises: a switch that cannot be read is on, the
    way it was before it had a switch, and the reason is logged."""
    try:
        key = (_org(org_id), clean(name))
    except Exception:
        log.exception("the switch %r could not be named; treating it as on", name)
        return True
    now = time.monotonic()
    with _lock:
        got = _seen.get(key)
        if got is not None and now - got[0] < FRESH:
            return got[1]
    try:
        row = _model().objects.filter(org_id=key[0], name=key[1]).values_list(
            "on", "changed_by").first()
    except Exception:
        log.exception("the switch %s could not be read; treating it as on", key[1])
        return True
    state, by = (row if row is not None else (None, ""))
    value = True if state is None else bool(state)
    if key[1] in OFF_UNTIL_CHOSEN:
        # Rouh's own hand put it on, or nobody did: off until a person turns it on.
        value = bool(state) and not str(by or "").startswith(ROUHS_OWN)
    elif state is None and key[1] in creator_only():
        value = _creator_default(key[0], key[1])
    elif state and by == "registered" and key[1] in _trial():
        value = _trial_written_on(key[0], key[1])
    elif state is False and by == CREATOR_ONLY_BY and key[1] not in creator_only():
        value = _no_longer_creator_only(key[0], key[1])
    with _lock:
        _seen[key] = (now, value)
    return value


#: Switches that are off until a person turns them on, whatever Rouh itself wrote: Petar, 22 December 2026, of
#: the line under a chat's earlier messages: "Remove the 'everything above is from earlier' line. If that's a
#: gene toggle it off without deleting."
OFF_UNTIL_CHOSEN = frozenset({"earlier_when", "midnight_yellow"})
#: How `changed_by` begins when Rouh, and no person, wrote a switch.
ROUHS_OWN = ("night ", "registered", "Mutations: on by default", "on by itself", "off by itself", "on again:")

#: What a switch of the Creator Rouh's own says it was made by, on any other Rouh.
CREATOR_ONLY_BY = "off by itself: only the Creator Rouh has this on"
_creator_only: dict[str, str] = {}


def creator_only() -> dict[str, str]:
    """Every build-Rouh-faster gene's switch, with its title: the `GENES` of each `rouh/build_*.py`.
    Read once a process; a new `build_*.py` with `GENES` joins by itself."""
    if _creator_only:
        return _creator_only
    import importlib
    import pkgutil

    from . import __path__ as here

    got: dict[str, str] = {}
    for found in pkgutil.iter_modules(here):
        if not found.name.startswith("build_"):
            continue
        try:
            genes = getattr(importlib.import_module(f"{__package__}.{found.name}"), "GENES", None) or {}
        except Exception:  # noqa: BLE001 - one module that will not load hides only its own
            log.exception("the switches of %s could not be read", found.name)
            continue
        for name, about in genes.items():
            title = about[0] if isinstance(about, (tuple, list)) and about else str(about or "")
            got[str(name)] = str(title)
    try:
        from . import genes

        trial = genes.trial_switches()
        mine = {**CREATOR_OWN, **genes.creator_switches()}
    except Exception:  # noqa: BLE001 - the genes that will not load hide only their own
        log.exception("the switches of the genes on trial could not be read")
        trial, mine = {}, {}
    with _lock:
        if not _creator_only:
            _trial_names.update(set(trial) - set(got))
            _owner_only.update(mine)
            _creator_only.update({**trial, **mine, **got})
    return _creator_only


#: Switches only the Creator Rouh's owner has that belong to no gene's manifest, with their titles.
#: The open orb's music as Cornfield Chase (`rouh/web/views.py`, ORB_CORNFIELD): its rights are not
#: Rouh's, so on any other Rouh it stays off even if its owner turns it on (185-06; done in 185-09,
#: 15 December 2026).
CREATOR_OWN = {"orb_cornfield": "The open orb's music as Cornfield Chase, Hans Zimmer's piece, whose rights are not Rouh's",
               # Petar, 24 December 2026. Before other Rouhs have it: the Rouh Mail Terms and privacy text that say so,
               # a switch of their owner's in Settings, Connections, Rmail, and new mail handled without a Google inbox.
               "rouhmail_handling": "Rouh works through mail to its own rouhmail.com address by itself, as it does at its "
                                    "Google inbox",
               # The owner, 31 December 2026: on their own Rouh first; on other people's only once they have used it and are
               # happy with it. Then this line goes, and every Rouh has it.
               "active_clear": "Active in its clearer look: a bar for every job under its picture, and room for the name",
               # The owner, 1 January 2027 (task 259): theirs first, other people's once they have used it.
               "midnight_look": "Rouh at midnight: the midnight blue look on every general screen (off is the black one)",
               # The owner asked about it on 2 January 2027 and has not said yes: off until they turn it on (`OFF_UNTIL_CHOSEN`).
               "midnight_yellow": "The Chats button in yellow, as the main button, while Chats is not the screen you are on",
               # The owner, 2 January 2027: the method has met few real Notions and still misses private pages, so it is theirs
               # until they say otherwise. Then this line goes, and every Rouh has it (`rouh/notion_read.py`).
               # The owner, 2 January 2027: "okay we go with this. this is our plan. do it". Theirs first; other people's Rouhs, the
               # launch site and its texts stay as they are until they say otherwise (`rouh/content.py`).
               "content_items": "Content, items and subitems, each item opening on its main page, and every page typed in",
               "notion_understands": "Import from Notion finds out what your Notion is, thing by thing, for you to check"}

_trial_names: set[str] = set()
_owner_only: dict[str, str] = {}


def owner_only() -> dict[str, str]:
    """The switches of the genes only the Creator Rouh's owner has (`creator_only` in a manifest)."""
    if not _creator_only:
        creator_only()
    return _owner_only


def on_for(name: str, who) -> bool:
    """Whether the feature is on for this person: `on` for their organisation, and for a gene only the
    Creator Rouh's owner has (`owner_only`), only on the Creator Rouh and only for its owner, whatever
    its switch says (an instance's owner who turned it on in Other switches still has nothing).
    Never raises: when that cannot be told, it is off for such a gene."""
    org = getattr(who, "org_id", None) or None if who is not None else None
    if not on(name, org):
        return False
    try:
        key = clean(name)
    except Refused:
        return True
    if key not in owner_only():
        return True
    try:
        from . import creator_marks, rouhmail

        return who is not None and creator_marks.here(org) and rouhmail.is_owner(who)
    except Exception:  # noqa: BLE001 - not told: off for the owner-only gene alone
        log.exception("whether %s is the Creator Rouh's owner could not be told; %s is off", who, key)
        return False


def _trial() -> set[str]:
    """The switches of the genes on trial (`genes.trial_switches`)."""
    if not _trial_names:
        creator_only()
    return _trial_names


def _trial_written_on(org: str, name: str) -> bool:
    """A trial switch Rouh itself wrote on: kept on the Creator Rouh and while that cannot be told,
    turned off once on any other. Never raises."""
    try:
        from . import lean

        preset = lean.preset(org)
    except Exception:  # noqa: BLE001 - as it was
        return True
    if preset in ("creator", None):
        return True
    try:
        set_on(name, False, by=CREATOR_ONLY_BY, org_id=org)
    except Exception:  # noqa: BLE001 - it still reads off
        log.exception("the switch %s could not be turned off", name)
    return False


#: What a switch says once Rouh turned it on again because its gene is no longer the Creator Rouh's alone.
ACCEPTED_BY = "on by itself: asked for by the owner, or its trial ended"


def _no_longer_creator_only(org: str, name: str) -> bool:
    """A switch Rouh itself wrote off because only the Creator Rouh had its gene (W4, 13 December 2026),
    whose gene is no longer on trial: the owner asked for it, or its trial timed out and it was accepted
    (Petar, 16 December 2026). It is turned on once; one a person turned is never touched. Never raises."""
    try:
        set_on(name, True, by=ACCEPTED_BY, org_id=org)
    except Exception:  # noqa: BLE001 - it still reads on
        log.exception("the switch %s could not be turned on again", name)
    return True


def _creator_default(org: str, name: str) -> bool:
    """A creator-only switch nobody wrote: on the Creator Rouh as before, else off, written off on a
    Rouh that is surely not the Creator Rouh. Never raises."""
    try:
        from . import lean

        preset = lean.preset(org)
    except Exception:  # noqa: BLE001 - cannot be told: off, nothing written
        log.exception("whether %s is the Creator Rouh could not be told; %s reads off", org, name)
        return False
    if preset == "creator":
        return True
    if preset is None:
        # Not told yet: off, nothing written (185-07, item 8: until 15 December 2026 a trial switch
        # read on then). The Creator Rouh's preset is stored from its first answer on.
        return False
    try:
        register(name, creator_only().get(name, ""), org_id=org, on=False, why=CREATOR_ONLY_BY)
    except Exception:  # noqa: BLE001 - it still reads off
        log.exception("the switch %s could not be written off", name)
    return False


def register(name: str, title: str = "", *, org_id: str | None = None,
             night_id: int | None = None, on: bool = True, why: str = "") -> dict:
    """Make the switch if it is not there, on unless `on` is False; give it a title. Never turns
    an existing one on or off. The nightly run makes its genes' switches off: a gene it builds
    is a candidate until Petar keeps it in Mutations (`rouh/evolution.py`)."""
    org, key = _org(org_id), clean(name)
    title = " ".join(str(title or "").split())[:160]
    row, made = _model().objects.get_or_create(
        org_id=org, name=key, defaults={"title": title, "on": bool(on), "night_id": night_id,
                                        "changed_by": why or ("registered" if on else "registered off, a candidate"),
                                        "updated_at": time.time()})
    if made:
        with _lock:
            _seen.pop((org, key), None)
    if not made and title and row.title != title:
        _model().objects.filter(id=row.id).update(title=title)
        row.title = title
    return view(row)


def set_on(name: str, value: bool, *, by: str, org_id: str | None = None,
           title: str = "") -> dict:
    """Turn the switch on or off, making it if it is not there."""
    org, key = _org(org_id), clean(name)
    fields = {"on": bool(value), "changed_by": str(by or "")[:80], "updated_at": time.time()}
    row, made = _model().objects.get_or_create(
        org_id=org, name=key, defaults={**fields, "title": " ".join(str(title or "").split())[:160]})
    if not made:
        _model().objects.filter(id=row.id).update(**fields)
        for k, v in fields.items():
            setattr(row, k, v)
    with _lock:
        _seen.pop((org, key), None)
    if key == "content_items":
        from . import content

        content.forget()
    log.info("feature switch %s is %s now (%s)", key, "on" if value else "off", by)
    return view(row)


def listing(org_id: str | None = None) -> list[dict]:
    return [view(r) for r in _model().objects.filter(org_id=_org(org_id)).order_by("name")]


def view(row) -> dict:
    return {"name": row.name, "title": row.title or "", "on": bool(row.on),
            "night": row.night_id, "changed_by": row.changed_by or "",
            "updated_at": row.updated_at}
