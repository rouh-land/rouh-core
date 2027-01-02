"""What another Rouh may do here, and in which silos. Checked in code, never by a model.

Petar, 11 December 2026 (task 189): "this section is still very confusing. I feel like I need to
have two columns with things 1. what this person is allowed to do (watch, comment, status,
proposes, edit, decide etc) 2. which silos (multiselect)". So a connection, a connect link and an
ask to connect carry two things the person ticks:

**What it may do** (`ABILITIES`), each a plain ability; one that needs another ticks it too
(`NEEDS`, `closed`):

    watch     always: introduces itself, hands over a brief or a quote in a fixed form, and in a
              live space it is asked into it watches.
    comment   leaves comments in a live space (a commenter).
    status    sees when this Rouh's person is free or busy (never what or with whom), to find a
              meeting time, and who is in a live space with it.
    propose   asks this Rouh's person into its own live spaces, offers a watch list
              (`rouh/watch_link.py`), hands work over; the person says yes to each.
    edit      edits live spaces with them (an editor); and its person's live cursor (`cursors.py`).
    decide    agrees things for this Rouh's person, only inside a written grant (`grants.py`)
              that is withdrawn in one press. Never money: no Rouh decides money, whatever it may do.

**Which silos** (`silos`): any of the person's own silos (Settings, Silos). A connection only ever
sees a live space in a silo it was given; a space in no silo, any connection may be asked into.

The five named levels this replaced (Stranger, Known, Colleague, Family, Delegate) are kept only as
the name a set of abilities is told to the other Rouh by (`level_of`, `trust.told`, a hello's
``trust_offered``), which an older Rouh reads, and as what a row made before the abilities means
(`FROM_LEVEL`, `can_of`, `silos_of`). A Rouh nobody connected (a stranger that introduced itself,
only while the owner's switch is on) can do what `FROM_LEVEL["stranger"]` says and no more.
Migration 0311 wrote every existing connection and link out as the abilities and silos its level
and silo gave, so nothing anybody could do changed.
"""
from __future__ import annotations

LEVELS = ("stranger", "known", "colleague", "family", "delegate")
WORDS = {
    "stranger": "Stranger",
    "known": "Known",
    "colleague": "Colleague",
    "family": "Family",
    "delegate": "Delegate",
}

#: The abilities, weakest first, as the page ticks them.
ABILITIES = ("watch", "comment", "status", "propose", "edit", "decide")
#: Each ability's name and one plain line, as the page shows them.
ABILITY = {
    "watch": ("Watch", "Watches live spaces you ask it into, and hands you a brief."),
    "comment": ("Comment", "Comments in your live spaces."),
    "status": ("See free or busy", "Sees when you are free or busy, never what or with whom."),
    "propose": ("Propose", "Asks you into its live spaces. You say yes to each."),
    "edit": ("Edit", "Edits live spaces with you."),
    "decide": ("Decide for you", "Agrees meetings inside a grant you can withdraw. Never money."),
}
#: What each ability needs: ticking it ticks these too; unticking one of these unticks it.
NEEDS = {
    "comment": ("watch",),
    "status": ("watch",),
    "propose": ("status",),
    "edit": ("comment", "status"),
    "decide": ("edit", "propose"),
}
#: What a row made before the abilities (or a level an older Rouh names) means.
FROM_LEVEL = {
    "stranger": ("watch", "comment"),
    "known": ("watch", "comment", "status", "propose"),
    "colleague": ("watch", "comment", "status", "propose", "edit"),
    "family": ("watch", "comment", "status", "propose", "edit"),
    "delegate": ABILITIES,
}

#: Message kinds each ability lets the other Rouh send here. A kind no ability of its gives is
#: refused before it is read.
_BASE = {"hello", "ping", "card", "bye", "log.ask", "log.share", "cut", "trust.told"}
KINDS = {
    "watch": _BASE | {"handoff.brief", "handoff.quote", "money.proposal", "space.join", "room.poll",
                      "room.ops", "space.left", "a2a.note", "space.keep_ask", "room.cursor"},
    "comment": set(),
    "status": {"meeting.ask", "meeting.busy", "meeting.yes", "room.presence"},
    "propose": {"space.invite", "space.ended", "grant.shown", "grant.withdrawn", "group.welcome", "standin.hold",
                "standin.handback",
                # A shared watch list, arriving in the other person's own Rouh (`rouh/watch_link.py`).
                "watch.offer", "watch.move", "watch.call", "watch.changed", "watch.ended", "watch.left",
                # And a shared trip (`rouh/travel_link.py`).
                "travel.offer", "travel.move", "travel.call", "travel.ended", "travel.left"},
    "edit": set(),
    "decide": {"grant.decide"},
}

#: Roles in a live space, weakest first.
ROLES = ("viewer", "commenter", "editor", "owner")


def rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


def valid(level: str) -> str:
    return level if level in LEVELS else "known"


def closed(can) -> list[str]:
    """The abilities asked for, with every one they need, in order; watch always."""
    got = {"watch"}
    todo = [str(c) for c in (can or []) if str(c) in ABILITIES]
    while todo:
        c = todo.pop()
        if c not in got:
            got.add(c)
            todo.extend(NEEDS.get(c, ()))
    return [a for a in ABILITIES if a in got]


def can_of(row) -> list[str]:
    """A connection's or a link's abilities: its own, or what its level meant before there were any."""
    own = getattr(row, "can", None)
    if own:
        return closed(own)
    return list(FROM_LEVEL[valid(getattr(row, "trust", "") or "known")])


def silos_of(row) -> list[str] | None:
    """The silos a connection or a link reaches; None for a row made before, in no silo, which reaches
    every silo its level reached (`_legacy_reach`)."""
    own = getattr(row, "silos", None)
    if own:
        return [str(s) for s in own]
    one = str(getattr(row, "silo", "") or "")
    return [one] if one else None


def level_of(can, silos=None) -> str:
    """The nearest of the five names, for an older Rouh and for the rate of messages."""
    can = set(closed(can))
    if "decide" in can:
        return "delegate"
    if "edit" in can:
        silos = set(silos or ())
        return "family" if silos and "work" not in silos and "personal" in silos else "colleague"
    if "status" in can or "propose" in can:
        return "known"
    return "stranger"


def access(can=None, silos=None, *, level: str = "", silo: str = "") -> dict:
    """The row's fields for these abilities and silos: ``can``, ``silos``, the level an older Rouh is
    told, and ``silo``, the one silo when there is exactly one (a space it brings in a silo this Rouh
    does not know goes there). A level and a silo alone, as an older caller gives them, mean what
    they meant (`FROM_LEVEL`)."""
    # A level given keeps its name: a Family link in no silo is still Family (it reaches every silo but
    # Work, `_legacy_reach`), never the Colleague its abilities alone would be called.
    told = valid(level or "known") if can is None else ""
    if can is None:
        can = FROM_LEVEL[told]
    can = closed(can)
    if silos is None:
        silos = [silo] if silo else []
    silos = list(dict.fromkeys(str(s)[:40] for s in silos if str(s or "").strip()))[:20]
    return {"can": can, "silos": silos, "trust": told or level_of(can, silos), "silo": silos[0] if len(silos) == 1 else ""}


def says(can, silo_names: list[str] | None = None) -> str:
    """The abilities in one plain sentence, for a log line, a toast and an emailed invite."""
    can = closed(can)
    words = {"watch": "watch live spaces", "comment": "comment", "status": "see free or busy times",
             "propose": "propose meetings and live spaces", "edit": "edit live spaces together",
             "decide": "agree meetings inside a written grant"}
    parts = [words[c] for c in can]
    said = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    if silo_names:
        names = " and ".join(silo_names) if len(silo_names) < 3 else ", ".join(silo_names[:-1]) + " and " + silo_names[-1]
        said += f", in the {names} silo" + ("s" if len(silo_names) > 1 else "")
    return said


def may_send(can, kind: str) -> bool:
    """May a Rouh with these abilities send this kind of message here. ``can`` may also be a level."""
    if isinstance(can, str):
        can = FROM_LEVEL[valid(can)]
    return any(kind in KINDS[c] for c in closed(can))


def _legacy_reach(level: str, space_silo: str) -> bool:
    """A row made before the abilities, in no silo: Colleague never reached Personal, Family never Work."""
    level = valid(level)
    return not ((level == "colleague" and space_silo == "personal") or (level == "family" and space_silo == "work"))


def reaches(row, space_silo: str) -> bool:
    """May this connection be in a space of this silo: only a silo it was given; a space in no silo, yes."""
    if not space_silo:
        return True
    silos = silos_of(row)
    if silos is None:
        return _legacy_reach(getattr(row, "trust", ""), space_silo)
    return space_silo in silos


def most_role(row, space_silo: str) -> str:
    """The most this connection may be in a space of this silo; "" for not at all. Edit makes it an
    editor, Comment a commenter, Watch alone a viewer."""
    if not reaches(row, space_silo):
        return ""
    can = can_of(row)
    if "edit" in can:
        return "editor"
    if "comment" in can:
        return "commenter"
    return "viewer"


def role_at_most(role: str, cap: str) -> str:
    """The weaker of the two; "" when the cap is none at all."""
    if cap not in ROLES:
        return ""
    r = ROLES.index(role) if role in ROLES else 0
    c = ROLES.index(cap) if cap in ROLES else 0
    return ROLES[min(r, c)]
