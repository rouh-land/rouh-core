"""Who somebody in Slack is: their name there, and the contact they are in Synapse Master.

`person` is a member as kept, or asked of Slack again once a day, tied (`tie`) to the contact who already
carries them, whose address theirs is, or whose name theirs surely is. `linked_senders_of` goes the other way,
from people's addresses to their Slack accounts, and `on_slack` says whether a case came on Slack.

Every member tied at once (`tie_all`) stays in `rouh/slack.py`.

Used as `slack.<name>`, by Rouh's other Slack modules, its tools and its pages.

What a function here needs of Rouh's Slack, its neighbours in this file included, it asks `slack` for as it
runs. So a name put in place of one on `slack` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import re
import threading
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .slack_client import Client

_PEOPLE_LOCK = threading.Lock()
#: How long a person's name and address are trusted before Slack is asked again.
PERSON_FRESH = 86400.0


def person(conn, slack_id: str, client: Client | None = None, *, fresh: bool = False):
    """Somebody in the workspace, from what is kept or from Slack's `users.info`, with the contact
    their Slack address is in Synapse Master. None for no id."""
    from .models import SlackPerson
    from .slack import (
        bot, _contact_by_name, _contact_carrying, _contact_of, log, NotSetUp, _PEOPLE_LOCK, PERSON_FRESH,
        SlackError, tie)

    slack_id = str(slack_id or "").strip()
    if not slack_id or conn is None:
        return None
    row = SlackPerson.objects.filter(org_id=conn.org_id, team_id=conn.team_id, slack_id=slack_id).first()
    if row is not None and not fresh and time.time() - row.updated_at < PERSON_FRESH:
        return row
    try:
        got = (client or bot(conn)).call("users.info", user=slack_id).get("user") or {}
    except (SlackError, NotSetUp) as exc:
        log.info("slack: who %s is could not be read: %s", slack_id, exc)
        return row
    profile = got.get("profile") or {}
    name = str(profile.get("display_name") or got.get("real_name") or got.get("name") or slack_id)
    real = str(got.get("real_name") or profile.get("real_name") or name)
    email = str(profile.get("email") or "").strip().lower()
    # The person already carrying the member comes first: one the owner linked them to by hand
    # (`synapse.aka`), whatever address their Slack profile gives.
    contact_id, contact_name = _contact_carrying(conn, slack_id)
    if not contact_id:
        contact_id, contact_name = _contact_of(conn, email) if email else ("", "")
    if not contact_id and not got.get("is_bot") and not got.get("deleted"):
        contact_id, contact_name = _contact_by_name(conn, slack_id, real)
    fields = {"name": name[:200], "real_name": real[:200], "email": email[:254],
              "is_bot": bool(got.get("is_bot")), "deleted": bool(got.get("deleted")),
              "contact_id": contact_id, "contact_name": contact_name, "updated_at": time.time()}
    with _PEOPLE_LOCK:
        SlackPerson.objects.update_or_create(org_id=conn.org_id, team_id=conn.team_id, slack_id=slack_id,
                                             defaults=fields)
    row = SlackPerson.objects.filter(org_id=conn.org_id, team_id=conn.team_id, slack_id=slack_id).first()
    tie(conn, row)
    return row


def _master(conn):
    from .synapse import db, master

    if not db.ready():
        return None
    return master.of(str(conn.org_id), str(conn.user_id))


def tie(conn, one) -> str:
    """The member put on their contact in Synapse Master as one of its identifiers: their Slack id, shown as
    @Tomek, and the names they go by in Slack, so the contact is one person in Slack, the mail and the
    meetings. What it did: 'added', 'had', '' when there is nobody to tie them to, or the id of another
    contact the member is already on (then nothing moves: two contacts with one member are his to merge)."""
    from .slack import log, _master

    if one is None or not one.contact_id or one.is_bot:
        return ""
    try:
        from .synapse import people

        ds = _master(conn)
        if ds is None:
            return ""
        return people.carry_slack(people.home_id(ds), one.contact_id, team=conn.team_id, slack_id=one.slack_id,
                                  display=one.name, real=one.real_name)
    except Exception:  # noqa: BLE001 - a member not tied is still a member
        log.exception("slack: a member could not be put on their contact")
        return ""


def _contact_carrying(conn, slack_id: str) -> tuple[str, str]:
    """The person in Synapse Master who carries this member as one of their identifiers, or ("", "")."""
    from .slack import log, _master

    try:
        from .synapse import people

        ds = _master(conn)
        if ds is None:
            return "", ""
        scope = people.home_id(ds)
        pid = people.find(scope, "slack", people.slack_value(conn.team_id, slack_id))
        return (str(pid), str((people.get(scope, pid) or {}).get("title") or "")) if pid else ("", "")
    except Exception:  # noqa: BLE001 - no Master yet
        log.exception("slack: the person carrying a member could not be looked for")
        return "", ""


def _contact_by_name(conn, slack_id: str, real: str) -> tuple[str, str]:
    """For a member Slack gives no address for: the contact already carrying their Slack id, else the one
    contact their full name surely is (`people.sure_by_name`: one person by that name, Tomek being Tomasz,
    with an address at the company of a channel they write in). Anybody less sure is never tied: they are
    flagged as likely the same on the contacts (`people.flag_same_name`), for his pick in Synapse."""
    from .slack import _companies_of, log, _master

    try:
        from .synapse import people

        ds = _master(conn)
        if ds is None:
            return "", ""
        scope = people.home_id(ds)
        pid = people.find(scope, "slack", people.slack_value(conn.team_id, slack_id))
        if not pid:
            pid, _maybe = people.sure_by_name(scope, real, _companies_of(conn, slack_id))
        if not pid:
            return "", ""
        return str(pid), str((people.get(scope, pid) or {}).get("title") or "")
    except Exception:  # noqa: BLE001 - no Master yet: no contact, never no message
        log.exception("slack: a member's contact could not be looked for by name")
        return "", ""


def _companies_of(conn, slack_id: str) -> list[str]:
    """The company words of the channels a member writes in: "brightfield" for #brightfield-northwind."""
    from .models import SlackConversation, SlackMessage

    cids = set(SlackMessage.objects.filter(org_id=conn.org_id, team_id=conn.team_id, author_id=slack_id)
               .values_list("channel_id", flat=True).distinct()[:50])
    words: list[str] = []
    # bounded: `cids` is at most 50 channels, read with [:50] above
    for c in SlackConversation.objects.filter(org_id=conn.org_id, team_id=conn.team_id, channel_id__in=cids):
        for w in re.split(r"[^a-z0-9]+", str(c.name or "").lower()):
            if len(w) >= 3 and w not in words:
                words.append(w)
    return words


def _contact_of(conn, email: str) -> tuple[str, str]:
    """The person's contact this address belongs to, by its id and name, or ("", "")."""
    try:
        from .people import People

        found = People().by_address(str(conn.user_id), str(conn.org_id), email)
    except Exception:  # noqa: BLE001 - no Master yet: no contact, never no message
        return "", ""
    return (found[0].id, found[0].name) if found else ("", "")


def name_of(conn, slack_id: str) -> str:
    from .slack import person

    one = person(conn, slack_id)
    return (one.real_name or one.name) if one is not None else str(slack_id or "")


def linked_senders(user_id: str, org_id: str, addresses) -> list[str]:
    """The Slack accounts in the connected workspace whose confirmed address is one of these, as a
    case names a sender who wrote on Slack: "slack:<id>" (`trusted.Trusted.slack`)."""
    from .slack import linked_senders_of

    return linked_senders_of(user_id, org_id, {0: addresses}).get(0, [])


def linked_senders_of(user_id: str, org_id: str, addresses: dict) -> dict:
    """`linked_senders` for several people at once, {whoever: their addresses} answered as
    {whoever: their Slack accounts}: the connection read once, and one query for everybody."""
    from .models import SlackPerson
    from .slack import connection, SENDER

    want = {k: {str(a).strip().lower() for a in some or () if str(a).strip()}
            for k, some in addresses.items()}
    every = sorted(set().union(*want.values())) if want else []
    conn = connection(org_id) if every else None
    if conn is None or not conn.team_id or str(conn.user_id) != str(user_id):
        return {}
    out: dict = {}
    for ident, email in (SlackPerson.objects  # bounded: the members with these addresses
                         .filter(org_id=org_id, team_id=conn.team_id, email__in=every,
                                 is_bot=False, deleted=False).values_list("slack_id", "email")):
        for k, some in want.items():
            if email in some:
                out.setdefault(k, []).append(SENDER + ident)
    return out


#: How a case names a sender who wrote on Slack, and how its message id starts.
SENDER = "slack:"
CASE_PREFIX = "slack:"


def on_slack(case_or_message_id) -> bool:
    """Whether a case (or its message id) came on Slack."""
    from .slack import CASE_PREFIX

    mid = case_or_message_id if isinstance(case_or_message_id, str) else \
        str(getattr(case_or_message_id, "message_id", "") or "")
    return mid.startswith(CASE_PREFIX)
