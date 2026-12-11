"""The person's addresses for shares: several email addresses on their rouh.land account, each proven
once, each in one of their silos.

‹owner›, 11 December 2026: "when I want people to share something with me, which email do I give them?
the one for rouh.land registration? but this email is 1, can't be both work and personal." Agreed that
day:

- ‹his› rouh.land account holds several addresses. The one ‹he› signs in with stays the sign-in, and
  ‹he› adds the others beside it. Each added address is verified once, by a link rouh.land emails to it;
  an unverified address never receives shares. Nothing reads its mailbox and nothing connects Google:
  the address only has to point to ‹him›.
- Anything shared with any verified address reaches the same person on the same Rouh: when ‹he› opens
  a share, rouh.land tells the Rouh that shared it the very address it shared with, when that address is
  one of ‹his› (rouh-land `birth/vouch.py`), and ‹his› sign-in there works with any of them.
- Each address is in one silo, and several addresses can be in the same one: a Work address, and
  three personal ones all in Personal. Something shared to an address lands in that address's silo, as
  mail to it does: the silo is the rule on that one address (`person_addresses.set_silo`, kind
  "sender", which labels mail from it and to it), kept on this Rouh and never on rouh.land.
- ‹He› manages all of it in one place, Anatomy, You, in the list of ‹his› email addresses: add one
  (with its silo, and the link goes), send the link again, stop one receiving shares, pick its silo.
  The proof lives on rouh.land, because other people's Rouhs look an address up there; the silo lives
  here; the page shows both, so ‹he› never visits rouh.land for it.

**This Rouh never says an address is verified.** ‹owner›, 11 December 2026: "verification can't depend
on the rouh code, because anyone can change their own code and make it so they gain access without
verification." Only rouh.land sends the link, records the press, and signs who owns an address: the
Rouh that shared something lets a person in only on rouh.land's signed note (`landshare.check`), never
on anything this Rouh says of itself. What is kept here, the checkmark and the Verify button only
show what rouh.land last said; changing them changes nobody's access (rouh-land
`OtherEmailsTests.test_a_rouh_that_calls_its_own_address_verified_gets_no_access`).

rouh.land is asked with this Rouh's signed requests (`birth._call`, ``api/emails``), only for a
Connected Rouh in an account and only by an administrator of this Rouh, whose account it is. What it
last said is kept (`UserSetting` "land_emails") so the list draws at once; the page asks afresh as it
opens.
"""
from __future__ import annotations

import json
import logging
import time

log = logging.getLogger("rouh.landemails")

#: The person's own setting that keeps what rouh.land last said.
KEPT = "land_emails"
#: An address's state, as rouh.land says it.
VERIFIED, WAITING, EXPIRED = "verified", "waiting", "expired"
STATES = (VERIFIED, WAITING, EXPIRED)
#: How the page says each.
SAID = {VERIFIED: "Receives shares", WAITING: "Receives shares once you press the link emailed to it",
        EXPIRED: "The link ran out: send it again to receive shares", "": "Not set up for shares"}


class Refused(ValueError):
    """Not done, in words."""


def _addr(value) -> str:
    return str(value or "").strip().lower()[:254]


def _row(org: str):
    from . import birth

    return birth.current(str(org))


def ready(who) -> str:
    """Why this person cannot manage their addresses for shares here, or "" when they can."""
    from . import birth

    if who is None:
        return "Sign in first."
    row = _row(who.org_id)
    if row is None or not row.registry_id:
        return ("This Rouh is not connected to rouh.land, so people cannot share with you through it. "
                "Connect it in Anatomy, Your Rouh.")
    if not birth.in_account(row):
        return ("This Rouh is not in a rouh.land account yet. Confirm your email for it in Anatomy, You, "
                "Your account, then add your other addresses here.")
    if not getattr(who, "is_admin", False):
        return "Only the person whose rouh.land account this Rouh is in manages its addresses."
    return ""


def _clean(got) -> list[dict]:
    out = []
    for one in got if isinstance(got, list) else []:
        if not isinstance(one, dict):
            continue
        email = _addr(one.get("email"))
        if "@" not in email:
            continue
        state = str(one.get("state") or "")
        out.append({"email": email, "state": state if state in STATES else "",
                    "sign_in": bool(one.get("sign_in")), "since": str(one.get("since") or "")[:40]})
    return out[:40]


def _keep(who, emails: list[dict], most: int) -> None:
    from .models import UserSetting

    UserSetting.objects.update_or_create(
        user_id=str(who.user_id), name=KEPT,
        defaults={"org_id": str(who.org_id or ""), "value": json.dumps({"emails": emails, "most": most,
                                                                         "at": time.time()}),
                  "updated_at": time.time()})


def kept(who) -> dict:
    """What rouh.land last said, {emails, most, at}, or empty lists when it was never asked."""
    from .models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=KEPT)
             .values_list("value", flat=True).first())
    try:
        got = json.loads(value) if value else {}
    except (TypeError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    return {"emails": _clean(got.get("emails")), "most": int(got.get("most") or 10), "at": float(got.get("at") or 0)}


def _ask(who, method: str, body: dict | None) -> dict:
    from . import birth

    row = _row(who.org_id)
    try:
        got = birth._call(row.registry_url, row.registry_key, method, "api/emails", body, seed=birth._seed_of(row),
                          public=row.daily_public, rouh_id=row.registry_id)
    except birth.Refused as exc:
        raise Refused(str(exc).removeprefix("rouh.land said: ")) from None
    emails, most = _clean(got.get("emails")), int(got.get("most") or 10)
    _keep(who, emails, most)
    return {"emails": emails, "most": most, "said": str(got.get("said") or "")[:400]}


def fresh(who) -> dict:
    """Ask rouh.land how the addresses stand now, keep it, and say it."""
    why = ready(who)
    if why:
        raise Refused(why)
    return _ask(who, "GET", None)


def act(who, do: str, email, silo: str | None = None) -> dict:
    """Add an address (its link goes; with `silo`, it is put in that silo here), send its link again,
    or stop it receiving shares. Raises Refused, in words."""
    why = ready(who)
    if why:
        raise Refused(why)
    if do not in ("add", "again", "remove"):
        raise Refused("Add, send again or remove.")
    email = _addr(email)
    if "@" not in email:
        raise Refused("Type the whole email address, such as you@example.com.")
    from . import my_card

    if do == "add":
        bad = my_card.refused_because(email)
        if bad:
            raise Refused(bad)
    if do == "add" and silo:
        from . import person_addresses, silos

        if silo not in silos.keys(who.user_id, who.org_id):
            raise Refused("There is no such silo.")
    got = _ask(who, "POST", {"do": do, "email": email})
    if do == "add" and silo:
        from . import person_addresses

        person_addresses.set_silo(str(who.user_id), str(who.org_id), email, silo)
    return got


def by_address(who) -> dict[str, dict]:
    """address -> {state, sign_in}, from what rouh.land last said; empty when this person does not
    manage addresses here."""
    if who is None or ready(who):
        return {}
    return {e["email"]: e for e in kept(who)["emails"]}


def current(who, most_age: float = 10) -> dict | None:
    """`by_address`, asked of rouh.land again when what was kept is older than `most_age` seconds; None
    when this person does not manage addresses here, or rouh.land has never answered (no state is
    shown then, rather than one this Rouh made up)."""
    if who is None or ready(who):
        return None
    got = kept(who)
    if time.time() - got["at"] > most_age:
        try:
            fresh(who)
            got = kept(who)
        except Exception as exc:  # noqa: BLE001 - what was kept still stands
            log.info("landemails: rouh.land could not be asked: %s", exc)
    if not got["at"]:
        return None
    return {e["email"]: e for e in got["emails"]}


def for_account(user_id: str, org_id: str) -> dict | None:
    """`by_address` for an account by its ids (a contact card drawn with no request at hand), or None
    when that account does not manage addresses for shares here."""
    try:
        who = _identity(user_id)
    except Exception:  # noqa: BLE001 - the card still draws, without share states
        return None
    if who is None or str(who.org_id) != str(org_id) or ready(who):
        return None
    # A card drawn asks nothing: it shows what rouh.land last said, and the list asks again when it opens.
    got = kept(who)
    return {e["email"]: e for e in got["emails"]} if got["at"] else None


def _identity(user_id: str):
    from .models import User
    from .tenancy import Tenancy

    user = User.objects.filter(pk=int(str(user_id))).first() if str(user_id).isdigit() else None
    return Tenancy._identity(user) if user is not None else None


def view(who) -> dict:
    """What the page draws beside the addresses: whether it can be used and why not, and the limit."""
    why = ready(who)
    got = kept(who) if not why else {"emails": [], "most": 10, "at": 0}
    return {"on": not why, "why": why, "most": got["most"], "asked_at": got["at"],
            "count": sum(1 for e in got["emails"] if not e["sign_in"])}


__all__ = ["EXPIRED", "Refused", "SAID", "VERIFIED", "WAITING", "act", "by_address", "current", "for_account", "fresh", "kept",
           "ready",
           "view"]
