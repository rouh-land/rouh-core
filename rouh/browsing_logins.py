"""The logins the live browser keeps for a person, sealed in the database (`rouh/browsing.py`).

`Logins` reads and writes the one row each person has; `loadable` and `cookies_only` are that
saved state as a browser can be given it.
"""
from __future__ import annotations

import json
import logging
import time
from urllib.parse import urlsplit

log = logging.getLogger("rouh.browsing")

#: Sites whose saved local storage is never put back into a browser: Chromium will not let
#: anything script the Chrome Web Store's own pages, and when Playwright puts storage into
#: one while a context starts, Chromium ends itself (SIGTRAP) and takes the browser with it.
#: Seen 6 December 2026: once the Chrome Web Store dashboard had been used, every open of the
#: live browser crashed it, and the fallback without the logins then asked the dead browser.
#: Only the storage is left out; the cookies, which are the sign-in, are kept.
_NO_STORAGE_HOSTS = ("chrome.google.com", "chromewebstore.google.com")


def loadable(state: dict | None) -> dict | None:
    """A saved state as a browser can be given it: the same, less the local storage of the
    sites Chromium will not take it for (`_NO_STORAGE_HOSTS`)."""
    if not isinstance(state, dict):
        return None
    origins = [o for o in state.get("origins") or []
               if isinstance(o, dict)
               and (urlsplit(str(o.get("origin") or "")).hostname or "") not in _NO_STORAGE_HOSTS]
    return {**state, "origins": origins}


def cookies_only(state: dict | None) -> dict | None:
    """The sign-ins of a saved state without any site's local storage."""
    if not isinstance(state, dict):
        return None
    return {"cookies": list(state.get("cookies") or []), "origins": []}


class Logins:
    """Each person's saved logins: the browser's storage state, sealed.

    One row per person, keyed by them and by their organisation and asked for
    by both (`AGENTS.md`, "Whose data is it"). The state is cookies and local
    storage, which is exactly what a login is to a website, so it is sealed
    like every other credential Rouh holds.
    """

    def __init__(self, box) -> None:
        self._box = box

    def load(self, user_id: str, org_id: str) -> dict | None:
        from .encryption import CannotOpen
        from .models import BrowserLogins

        row = BrowserLogins.objects.filter(user_id=user_id, org_id=org_id).first()
        if row is None or not row.state_sealed:
            return None
        try:
            state = json.loads(self._box.open_(row.state_sealed))
        except (CannotOpen, ValueError):
            # A key that changed, or a row edited by hand. The browser starts
            # signed out rather than not at all, and says so in the log.
            log.warning("the saved browser logins would not open; starting without them")
            return None
        return state if isinstance(state, dict) else None

    def save(self, user_id: str, org_id: str, state: dict) -> int:
        from .models import BrowserLogins

        cookies = state.get("cookies") or []
        sites = len({str(c.get("domain") or "").lstrip(".") for c in cookies
                     if c.get("domain")})
        BrowserLogins.objects.update_or_create(
            user_id=user_id, org_id=org_id,
            defaults={"state_sealed": self._box.seal(json.dumps(state)),
                      "sites": sites, "saved_at": time.time()})
        return sites

    def sites(self, user_id: str, org_id: str) -> int:
        from .models import BrowserLogins

        row = (BrowserLogins.objects.filter(user_id=user_id, org_id=org_id)
               .values("sites").first())
        return int(row["sites"]) if row else 0

    def forget(self, user_id: str, org_id: str) -> bool:
        from .models import BrowserLogins

        gone, _ = BrowserLogins.objects.filter(user_id=user_id, org_id=org_id).delete()
        return bool(gone)
