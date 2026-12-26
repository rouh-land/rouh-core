"""Said once: a notice, hint or explainer put away is put away on every device.

The owner, 10 December 2026, about the side chat's line ("This is a side chat of General Chat ...
Got it"): "for the third time I am receiving this message ... I expect that once I click got it, it
will no longer appear on any of my devices. same for all other such messages."

Those notices kept that they had been read in one browser only (its localStorage), so a phone, a
second browser, Chrome's side panel or a cleared cache said each of them again. So what is put away
is kept here, per person, on the server (`user_settings`, `NAME`): `{key: when}`.

- **The page is told** the keys in `#rouhSeenOnce` as it is drawn (`for_page`), and
  `rouh/static/seen_once.js`, which runs before any of the page's other scripts, writes each into
  this browser's own keeping the way the notice itself would have, so every notice that asks its
  browser finds it already read. The notices are named in `ONCE` there, with the browser key each
  one keeps and the value that means "read".
- **The page tells it back** (`POST /api/seen-once {keys}`): a notice put away in this browser, or
  read here before this was built (what was already in localStorage), is sent once and kept for every
  device. `GET /api/seen-once` is asked again when a tab comes back to the front, so a notice put away
  on the phone goes from a desk's tab left open too.

Notices that already kept themselves on the server are left as they are: the help icons
(`rouh/help_spots.py`), a navigation group's plain line (`rouh/newcomer.py`) and the Unrestricted
ask, Ask first or Unrestricted (`rouh/mode_intro.py`). Both ids are in every query (AGENTS.md, "Whose data is it").
No model is asked.
"""
from __future__ import annotations

import json
import re
import time

#: Where each person's keys are kept, in `user_settings`.
NAME = "seen_once"
#: A key: a notice's name. (`first:<button>`, still in what older pages kept, was a first-use tip's.)
KEY = re.compile(r"^[a-z][a-z0-9_]{0,40}(:[A-Za-z0-9_.-]{1,60})?$")
#: The most kept for one person; past it the oldest go first.
MOST = 500


def _held(who) -> dict[str, float]:
    from .models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME)
             .values_list("value", flat=True).first())
    try:
        got = json.loads(value) if value else {}
    except (TypeError, ValueError):
        got = {}
    if not isinstance(got, dict):
        return {}
    out: dict[str, float] = {}
    for k, v in got.items():
        try:
            out[str(k)] = float(v)
        except (TypeError, ValueError):
            out[str(k)] = 0.0
    return out


def seen(who) -> list[str]:
    """Every key this person has put away, on any device."""
    if who is None or not getattr(who, "user_id", None):
        return []
    return sorted(_held(who))


def keep(who, keys) -> list[str]:
    """Keep these keys as put away for this person, for every device. Every key kept afterwards.
    A key that is not a key (`KEY`) is passed over."""
    from .models import UserSetting

    if who is None or not getattr(who, "user_id", None):
        return []
    held = _held(who)
    fresh = [str(k) for k in (keys or []) if isinstance(k, str) and KEY.match(k) and k not in held]
    if not fresh:
        return sorted(held)
    now = time.time()
    for k in fresh[:MOST]:
        held[k] = now
    if len(held) > MOST:
        held = dict(sorted(held.items(), key=lambda kv: kv[1])[-MOST:])
    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(who.user_id), org_id=str(who.org_id or ""), name=NAME,
                     value=json.dumps(held), updated_at=now)],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
    return sorted(held)


def for_page(who) -> dict:
    """What `#rouhSeenOnce` tells the page: {seen: [keys]}."""
    return {"seen": seen(who)}


__all__ = ["KEY", "MOST", "NAME", "for_page", "keep", "seen"]
