"""Trust levels, and what each lets another Rouh do here. Checked in code, never by a model.

    stranger   may ask: introduce itself, hand over a brief or a quote in a fixed form, and in a
               shared space only watch or comment. Off by a setting until its owner turns it on.
    known      also free and busy times, meeting proposals, invitations to a space, hand-offs, and a
               watch list shared with this Rouh's person (`watch.*`, `rouh/watch_link.py`). In a
               live space it comments, never edits (11 December 2026: `most_role` gave Known
               editor on any silo, more than Colleague or Family, against what this said).
    colleague  also edits live spaces and sees who is there (and its person's live cursor; a
               stranger's Rouh only sees the others' cursors, `cursors.py`); never in the Personal silo.
    family     the same, never in the Work silo.
    delegate   also decides for this Rouh's person inside a written grant (`grants.py`).

A connection is in one of its person's silos (Settings, Silos), or in none, which may be asked into
a space of any silo; a connection in one silo never sees a space of another (`silo_ok`). Rouh Link
called the silo its "side" until 11 December 2026 (Petar: "I know I have silos but what is
side?"); the keys were always the silos' own, `work` and `personal`. A person lowers or cuts a
connection in one press (`peers.set_trust`, `peers.cut`).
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
#: What its Rouh may do, in one plain line, as the page shows it under the level and side by side.
SAYS = {
    "stranger": "Only introduces itself and hands you a brief. In a live space it can only watch or comment.",
    "known": "Also sees when you are free or busy, proposes meetings and asks you into live spaces, where it can comment.",
    "colleague": "Also edits live spaces with you and sees who is there.",
    "family": "Also edits live spaces with you and sees who is there.",
    "delegate": "Also agrees things for you, only inside a written grant you can withdraw at once.",
}
#: Which silos it reaches, beyond the one the connection is in.
REACHES = {
    "stranger": "Any silo you give it",
    "known": "Any silo you give it",
    "colleague": "Never your Personal silo",
    "family": "Never your Work silo",
    "delegate": "Any silo you give it",
}

#: Message kinds each level may send here. A kind not listed for a level is refused before it is read.
_BASE = {"hello", "ping", "card", "bye", "log.ask", "log.share", "cut", "trust.told"}
_STRANGER = _BASE | {"handoff.brief", "handoff.quote", "money.proposal", "space.join", "room.poll",
                     "room.ops", "space.left", "a2a.note", "space.keep_ask", "room.cursor"}
_KNOWN = _STRANGER | {"meeting.ask", "meeting.busy", "meeting.yes", "space.invite", "space.ended",
                      "room.presence", "grant.shown", "grant.withdrawn", "group.welcome", "standin.hold",
                      "standin.handback",
                      # A shared watch list, arriving in the other person's own Rouh (`rouh/watch_link.py`).
                      "watch.offer", "watch.call", "watch.changed", "watch.ended", "watch.left"}
ALLOWED = {
    "stranger": _STRANGER,
    "known": _KNOWN,
    "colleague": _KNOWN,
    "family": _KNOWN,
    "delegate": _KNOWN | {"grant.decide"},
}

#: Roles in a live space, weakest first.
ROLES = ("viewer", "commenter", "editor", "owner")


def rank(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


def valid(level: str) -> str:
    return level if level in LEVELS else "known"


def may_send(level: str, kind: str) -> bool:
    return kind in ALLOWED.get(valid(level), _BASE)


def most_role(level: str, space_silo: str, peer_silo: str) -> str:
    """The most a Rouh at this level may be in a space of this silo; "" for not at all. Editing comes
    only with Colleague (never in the Personal silo), Family (never in the Work silo) or Delegate;
    Stranger and Known comment."""
    level = valid(level)
    if not silo_ok(space_silo, peer_silo):
        return ""
    if level in ("stranger", "known"):
        return "commenter"
    if level == "colleague" and space_silo == "personal":
        return ""
    if level == "family" and space_silo == "work":
        return ""
    return "editor"


def silo_ok(space_silo: str, peer_silo: str) -> bool:
    """Silos stay apart: a connection in one silo never sees a space of another."""
    if not space_silo or not peer_silo:
        return True
    return space_silo == peer_silo


def role_at_most(role: str, cap: str) -> str:
    """The weaker of the two; "" when the cap is none at all."""
    if cap not in ROLES:
        return ""
    r = ROLES.index(role) if role in ROLES else 0
    c = ROLES.index(cap) if cap in ROLES else 0
    return ROLES[min(r, c)]
