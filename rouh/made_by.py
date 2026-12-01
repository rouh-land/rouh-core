"""A quiet "Made by Rouh" line on what other people see from a Rouh, off unless its owner turns it on.

Workspace task 197, item 18 of step 197-09 (built in step 197-22): the owner's clients,
colleagues and friends meet Rouh without choosing to, in the pages it shares and the email it
sends, and nothing says where those come from. "Who made this page? I want one." is the woah;
a line that looks like an advert in somebody else's name is the fail. So it is one short line,
the same everywhere, and two switches of the owner's own, both off until they turn one on:

- `PAGES`: at the foot of a task or a page they share (`rouh/taskshare.py`, `reader.html`).
- `MAIL`: under the signature of every email Rouh sends for them (`google_api.Gmail._compose`,
  through `rouh/signatures.py`'s `for_mail`).

Kept in `user_settings` under `NAME`, with both ids in every query (`tenancy.py`). A person who
never chose has no row, and has neither.
"""
from __future__ import annotations

import json
import time

#: Where the two switches are kept, in `user_settings`.
NAME = "made_by_rouh"

#: The two switches, by the key they are kept and sent under.
PAGES, MAIL = "pages", "mail"

#: The line itself, the same on a page and in an email.
LINE = "Made by Rouh, my own AI. rouh.land"
#: Where its last word leads.
HREF = "https://rouh.land/"


def get(who) -> dict:
    """This person's two switches; both off for somebody who never chose."""
    from .models import UserSetting

    out = {PAGES: False, MAIL: False}
    if who is None:
        return out
    value = (UserSetting.objects
             .filter(user_id=str(who.user_id), org_id=who.org_id or "", name=NAME)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    if isinstance(held, dict):
        for key in out:
            out[key] = held.get(key) is True
    return out


def of_user(user_id: str, org_id: str) -> dict:
    """The same, for an owner known only by their ids (a page read by somebody else)."""
    from types import SimpleNamespace

    if not user_id:
        return {PAGES: False, MAIL: False}
    return get(SimpleNamespace(user_id=str(user_id), org_id=org_id or ""))


def put(who, **changes) -> dict:
    """Change one switch or both. What is kept now."""
    from .models import UserSetting

    kept = get(who)
    for key in (PAGES, MAIL):
        if key in changes:
            kept[key] = bool(changes[key])
    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=who.org_id or "", name=NAME,
                     value=json.dumps(kept), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"],
        update_fields=["org_id", "value", "updated_at"])
    return kept


def under_signature(signature: str, who) -> str:
    """The signature an email goes out with, with the line under it when the owner chose it."""
    if not get(who)[MAIL]:
        return signature
    return (signature.rstrip("\n") + "\n\n" + LINE) if signature.strip() else LINE


def footer_html(on: bool) -> str:
    """The line at the foot of a shared page, or nothing. Quiet: small, dim, centred."""
    if not on:
        return ""
    words, link = LINE.rsplit(" ", 1)
    return ('<p class="made-by-rouh" style="margin:40px auto 24px;text-align:center;'
            'font-size:12px;line-height:1.5;font-family:inherit;color:#8d9aac">'
            f'{words} <a href="{HREF}" target="_blank" rel="noopener" '
            f'style="color:inherit;text-decoration:underline">{link}</a></p>')


def add_footer(body, on: bool):
    """A shared page's bytes (or text) with the line put just before its last </body>."""
    if not on:
        return body
    import re

    raw = body.encode("utf-8") if isinstance(body, str) else body
    line = footer_html(True).encode("utf-8")
    ends = [m.start() for m in re.finditer(rb"</body\s*>", raw, flags=re.I)]
    out = (raw[:ends[-1]] + line + raw[ends[-1]:]) if ends else raw + line
    return out.decode("utf-8") if isinstance(body, str) else out


def pages_on(owner_id: str, org_id: str) -> bool:
    """Whether the owner of a shared page chose the line for their pages. Never fails a page."""
    try:
        return of_user(owner_id, org_id)[PAGES]
    except Exception:  # noqa: BLE001 - a footer is never worth a page that does not open
        return False
