"""A sign-in never takes an address offline, and an address is never switched off silently.

10 December 2026: Maria's Rouh's address (thor.rouh.is) died at 15:21 UTC with ``"on": false`` in its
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
  and Rouh for Mac read (`status()["off"]`, the setup API's ``off_said``);
- a name just chosen stays chosen, however coarse the machine's file times are (23 December 2026: a
  Mac's name was given by rouh.land and lost here, two writes having got the same file time).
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


HELD = {"on": True, "on_by": "birth", "hostname": "still-heron.rouh.is", "chosen": "maria-home.rouh.is",
        "cert_for": "still-heron.rouh.is,maria-home.rouh.is", "user": "still-heron", "server_addr": "relay.example",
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
            expect(got["link"].startswith("https://maria-home.rouh.is/phone/in?code="),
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


@check("relay_switch", "a chosen name is never lost to two quick writes",
       "with every write of the relay's state carrying the same file time, as on Rouh for Mac's Linux, a name "
       "just chosen is still held, by this process and in the file")
def chosen_name_is_kept() -> None:
    import json
    import os

    with _own_relay_state({**HELD, "chosen": "", "cert_for": "still-heron.rouh.is"}) as relay:
        replace = os.replace

        def same_time(src, dst):
            os.utime(src, ns=(10**18, 10**18))
            replace(src, dst)

        os.replace = same_time
        try:
            relay._change(checked_at=1.0)
            relay.read()
            relay._change(land_changes=[])
            relay._change(chosen="maria-home.rouh.is", chosen_at=2.0)
            expect(relay.read().get("chosen") == "maria-home.rouh.is", "a name just chosen is not read back")
            relay._change(checked_at=3.0)
            with open(relay._state_file(), encoding="utf-8") as fh:
                kept = json.load(fh)
            expect(kept.get("chosen") == "maria-home.rouh.is", "the write after a chosen name put the older state back")
            # Another process writing the file at the very same time is seen too.
            other = relay._state_file() + ".other"
            with open(other, "w", encoding="utf-8") as fh:
                json.dump({**kept, "chosen": "thor.rouh.is"}, fh)
            os.replace(other, relay._state_file())
            expect(relay.read().get("chosen") == "thor.rouh.is", "a write of another process is not seen")
        finally:
            os.replace = replace


@check("relay_switch", "a Rouh still on the relay's old domain moves off it",
       "a Rouh whose address is on rouh.page, where nothing answers, asks rouh.land again, keeps its first part and "
       "its chosen name on the relay's domain, and is told so once; when rouh.land cannot be reached it keeps what it has")
def old_domain_moves() -> None:
    import httpx

    old = {**HELD, "hostname": "still-heron.rouh.page", "chosen": "maria-home.rouh.page",
           "cert_for": "still-heron.rouh.page,maria-home.rouh.page"}
    new = {"state": "granted", "hostname": f"still-heron.{_domain()}", "chosen": f"maria-home.{_domain()}",
           "aliases": [f"maria-home.{_domain()}"],
           "relay": {"server_addr": "relay.example", "server_port": 7000, "user": "still-heron", "token": "pass"}}
    answers, told = [httpx.ConnectError("away"), httpx.Response(200, json=new)], []

    def post(*a, **kw):
        got = answers.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    with _own_relay_state(old) as relay:
        was = {n: getattr(relay, n) for n in ("_identity", "_signed", "_repoint_peers", "_tell_owner", "open_by_itself", "chose_connected")}
        was_post = httpx.post
        try:
            httpx.post = post
            relay._identity = lambda user: ({"public": "p", "seed": b"", "name": "Still Heron", "tag": "test"},
                                            SimpleNamespace(birth_statement={}, key_changes=[]))
            relay._signed = lambda *a: {}
            relay._repoint_peers = lambda: 0
            relay._tell_owner = lambda title, body, **kw: told.append(body)
            relay.open_by_itself = lambda user=None: False
            relay.chose_connected = lambda user=None: True
            owner = SimpleNamespace(pk=1, org_id="org-check", email="")
            expect(relay.on_old_domain(), "an address on rouh.page is not seen as one on the old domain")
            expect(relay.move_over(owner) is False, "it says it moved while rouh.land was away")
            expect(relay.read()["hostname"] == old["hostname"], "its address was lost while rouh.land was away")
            expect(relay.move_over(owner) is True, f"it did not move: {relay.read().get('claim_error')}")
            expect(relay.hostnames() == [new["hostname"], new["chosen"]], f"after the move it is at {relay.hostnames()}")
            expect(not relay.on_old_domain(), "it still counts as on the old domain")
            expect(len(told) == 1 and new["chosen"] in told[0], f"its owner was told {told}")
            expect(relay.move_over(owner) is False, "it moves again")
        finally:
            httpx.post = was_post
            for n, fn in was.items():
                setattr(relay, n, fn)


def _domain() -> str:
    from rouh import relay

    return relay.domain()
