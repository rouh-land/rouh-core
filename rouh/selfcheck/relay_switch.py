"""A sign-in never takes an address offline, and an address is never switched off silently.

10 December 2026: Maria's Rouh's address (thor.rouh.page) died at 15:21 UTC with ``"on": false`` in its
relay state, around the time she pressed "Show sign-in code" and scanned the QR code, and nothing
anywhere said it was off (`docs/relay-outage-2026-12-10.md`). The sign-in code's whole flow touches no
address: the code is kept only in the memory of the Rouh that made it (`relay.signin_link`), the QR code
holds a link to that Rouh's own address, and scanning it only signs the phone in there
(`relay.take_signin`, `web.relay.phone_in`); rouh.land and the relay are never asked. The only thing in
Rouh that writes ``"on": false`` is the Turn off button beside it on the same card (`relay.turn_off`).

These hold it, on a relay state in a folder of the check's own:

- making a sign-in code, of either kind, and using it, leaves the address on, its names, its pass and
  its certificate's names exactly as they were;
- turning the address off keeps who did it, when and from where, and says so in what Your Rouh's card
  and Rouh for Mac read (`status()["off"]`, the setup API's ``off_said``).
"""
from __future__ import annotations

import asyncio
import contextlib
import tempfile
from types import SimpleNamespace

from . import check, expect


@contextlib.contextmanager
def _own_relay_state(held: dict):
    from rouh import relay

    was = relay.folder
    with tempfile.TemporaryDirectory() as d:
        relay.folder = lambda: d
        relay._READ.update(at=None, held={})
        try:
            relay._write(dict(held))
            yield relay
        finally:
            relay.folder = was
            relay._READ.update(at=None, held={})


HELD = {"on": True, "on_by": "birth", "hostname": "still-heron.rouh.page", "chosen": "maria-home.rouh.page",
        "cert_for": "still-heron.rouh.page,maria-home.rouh.page", "user": "still-heron", "server_addr": "relay.example",
        "server_port": 7000, "auth_token": "sealed-token", "secret": "sealed-pass", "mark": "mark-1"}
KEPT = ("on", "on_by", "hostname", "chosen", "cert_for", "user", "auth_token", "secret", "mark")


@check("relay_switch", "a sign-in code never takes an address offline",
       "making and using a phone sign-in code, or Rouh for Mac's Open Rouh code, leaves the address on, with "
       "its names, its pass and its certificate exactly as they were", needs_db=True)
def signin_keeps_address() -> None:
    with _own_relay_state(HELD) as relay:
        owner = SimpleNamespace(pk=1, org_id="org-check")
        for purpose in ("phone", "open"):
            got = relay.signin_link(owner, purpose)
            expect(got["link"].startswith("https://maria-home.rouh.page/phone/in?code="),
                   f"the {purpose} code does not go to this Rouh's own address: {got['link'][:60]}")
            code = got["link"].split("code=", 1)[1]
            expect(relay.take_signin(code) == "1", f"the {purpose} code does not sign its owner in")
            expect(relay.take_signin(code) == "", f"the {purpose} code works twice")
        now = relay.read()
        changed = [k for k in KEPT if now.get(k) != HELD.get(k)]
        expect(not changed, f"a sign-in changed the address's {', '.join(changed)}")


@check("relay_switch", "an address is never switched off silently",
       "turning the address off keeps who, when and from where, and Your Rouh's card and Rouh for Mac say it",
       needs_db=True)
def turn_off_is_said() -> None:
    with _own_relay_state(HELD) as relay:
        from rouh.web import setup_api

        got = asyncio.run(relay.turn_off(by="Maria", where="from 192.0.2.7"))
        held = relay.read()
        expect(held.get("on") is False, "Turn off did not turn the address off")
        expect(held.get("off_by") == "Maria" and held.get("off_at") and held.get("off_from") == "from 192.0.2.7",
               f"who, when or where it was turned off was not kept: {held.get('off_by')!r} {held.get('off_from')!r}")
        said = (got.get("off") or {}).get("said") or ""
        expect("turned off by Maria" in said, f"Your Rouh's card does not say who turned it off: {said!r}")
        part = setup_api._relay_part()
        expect("turned off by Maria" in (part.get("off_said") or ""),
               f"Rouh for Mac is not told the address is off: {part.get('off_said')!r}")
        expect(not part.get("reachable"), "an address that is off is said to be reachable")
