# SPDX-License-Identifier: Apache-2.0
"""How Rouh reaches the person's paired phones: through the push relay (rouh-land/rouh-push-relay).

Apple and Google deliver a notification only for the app maker's own keys, so every Rouh, hosted or
self-hosted, sends its pushes through one small relay (PROTOCOL.md, section 7). The relay sees a push
token and a sealed envelope (`rouh/mobile.py`, `seal`), never the words.

- **The relay's address** is ``ROUH_PUSH_RELAY`` in the settings file, else `DEFAULT`. A self-hoster can
  run their own relay and point here; it needs that relay's own Apple and Google keys.
- **This Rouh's relay token** is asked for once (``POST /v1/rouhs``) and kept sealed in ``mobile:relay``;
  a new relay address asks again.
- **A phone's push token is tied to this Rouh** when it is paired or sends a new one (``POST /v1/devices``),
  and untied when it is removed. Both happen beside the request that caused them, so a slow relay never
  holds up the Devices page.
- **`push_owner`** sends one notification to each of the person's paired phones and says how many it
  reached. Nought means the caller goes on to the person's other channel (Telegram), as before.
"""
from __future__ import annotations

import asyncio
import logging
import os
import threading
import time

log = logging.getLogger("rouh.mobile_relay")

#: The Rouh team's relay. It does not answer until it is deployed with Apple's and Google's keys
#: (task 218); until then every push falls back to Telegram, which is what happened before.
DEFAULT = "https://push.rouh.land"
STATE = "mobile:relay"
TIMEOUT_S = 8.0


def relay_url() -> str:
    return (os.environ.get("ROUH_PUSH_RELAY") or DEFAULT).rstrip("/")


def _get():
    from .mobile import _get as get

    got = get(STATE)
    return got if isinstance(got, dict) else {}


def _put(value: dict) -> None:
    from .mobile import _put as put

    put(STATE, value)


def state() -> dict:
    """What the Devices page says of the relay: its address and how the last try went."""
    got = _get()
    return {"url": relay_url(), "joined": bool(got.get("token")) and got.get("url") == relay_url(),
            "last_ok_at": got.get("last_ok_at"), "last_error": got.get("last_error") or "",
            "last_error_at": got.get("last_error_at")}


def _note(ok: bool, error: str = "") -> None:
    got = _get()
    if ok:
        got["last_ok_at"] = time.time()
        got["last_error"] = ""
    else:
        got["last_error"] = error[:300]
        got["last_error_at"] = time.time()
    _put(got)


def _token() -> str:
    """This Rouh's token at the relay, asked for once per relay address."""
    import httpx

    from .mobile import _opened, _rouh_name, _sealed

    got = _get()
    url = relay_url()
    if got.get("token") and got.get("url") == url:
        return _opened(got["token"])
    r = httpx.post(f"{url}/v1/rouhs", json={"name": _rouh_name()[:60]}, timeout=TIMEOUT_S)
    if r.status_code != 201:
        raise RuntimeError(f"the relay would not take this Rouh: {r.status_code} {r.text[:200]}")
    data = r.json()
    got.update({"url": url, "rouh_id": data["rouh_id"], "token": _sealed(data["token"]),
                "joined_at": time.time()})
    _put(got)
    log.info("joined the push relay at %s as %s", url, data["rouh_id"])
    return data["token"]


def _call(method: str, path: str, body: dict):
    import httpx

    token = _token()
    r = httpx.request(method, f"{relay_url()}{path}", json=body, timeout=TIMEOUT_S,
                      headers={"Authorization": f"Bearer {token}"})
    if r.status_code == 401:
        # The relay forgot this Rouh (a new relay, or its store was reset): join again, once.
        got = _get()
        got.pop("token", None)
        _put(got)
        token = _token()
        r = httpx.request(method, f"{relay_url()}{path}", json=body, timeout=TIMEOUT_S,
                          headers={"Authorization": f"Bearer {token}"})
    return r


def tie(rec: dict) -> bool:
    from .mobile import push_token_of

    token = push_token_of(rec)
    if not token:
        return False
    try:
        r = _call("POST", "/v1/devices", {"platform": rec.get("platform"), "push_token": token})
        ok = r.status_code == 200
        _note(ok, "" if ok else f"tie {r.status_code}: {r.text[:200]}")
        return ok
    except Exception as exc:  # noqa: BLE001 - the relay may be away; the next push tries again
        _note(False, f"{type(exc).__name__}: {exc}")
        log.warning("could not tie phone %s at the relay: %s", rec.get("id"), exc)
        return False


def untie(platform: str, token: str) -> None:
    try:
        _call("DELETE", "/v1/devices", {"platform": platform, "push_token": token})
    except Exception as exc:  # noqa: BLE001
        log.warning("could not untie a phone at the relay: %s", exc)


def _later(fn, *args) -> None:
    if os.environ.get("ROUH_MOBILE_RELAY_INLINE"):
        fn(*args)
        return
    threading.Thread(target=_closing(fn), args=args, daemon=True, name="mobile-relay").start()


def _closing(fn):
    def run(*args):
        from django.db import close_old_connections

        try:
            fn(*args)
        finally:
            close_old_connections()
    return run


def tie_later(rec: dict) -> None:
    _later(tie, dict(rec))


def untie_later(platform: str, token: str) -> None:
    _later(untie, platform, token)


def send(rec: dict, plain: dict, *, wake: bool = False) -> bool:
    """`deliver`, for the callers that only need to know whether it went."""
    return deliver(rec, plain, wake=wake)[0]


def deliver(rec: dict, plain: dict, *, wake: bool = False) -> tuple[bool, str]:
    """One sealed notification to one phone: whether the relay says Apple or Google took it, and in
    plain words why not when they did not. Taken is not shown: neither says what the phone did with it.

    `wake` sends it silently, to wake the app in the background for a device command
    (`rouh/mobile_commands.py`): Apple's background push, which iPhone may hold back."""
    from . import mobile

    try:
        envelope = mobile.envelope_for(rec, plain)
        body = {"platform": rec.get("platform"), "push_token": mobile.push_token_of(rec),
                "id": plain["id"], "envelope": envelope}
        if wake:
            body["wake"] = True
        r = _call("POST", "/v1/push", body)
        if r.status_code == 404:
            # Not tied yet (the relay was away at pairing): tie it and try once more.
            if tie(rec):
                r = _call("POST", "/v1/push", body)
    except Exception as exc:  # noqa: BLE001 - the relay is away: the caller goes on to Telegram
        _note(False, f"{type(exc).__name__}: {exc}")
        mobile.pushed(rec["id"], False)
        log.warning("push to phone %s did not go: %s", rec.get("id"), exc)
        return False, "the push relay could not be reached"
    ok = r.status_code == 200
    _note(ok or r.status_code == 410, "" if ok else f"push {r.status_code}: {r.text[:200]}")
    mobile.pushed(rec["id"], ok, gone=r.status_code == 410)
    if not ok:
        log.warning("push to phone %s refused by the relay: %s", rec.get("id"), r.status_code)
    return ok, "" if ok else _why_not(r.status_code, rec)


def _why_not(status: int, rec: dict) -> str:
    maker = "Google" if rec.get("platform") == "android" else "Apple"
    return {410: f"{maker} says this phone's push address ran out: opening the Rouh app on it renews it",
            404: "the push relay does not know this phone: opening the Rouh app on it ties it again",
            429: "too many pushes in a minute",
            502: f"{maker} did not take it"}.get(status, f"the push relay refused it ({status})")


def push_owner_sync(who, *, kind: str, title: str, body: str = "", path: str = "/",
                    decision: dict | None = None, device_id: str = "") -> int:
    """One notification to each of this person's paired phones, or to the one named; how many took it."""
    from . import mobile

    phones = [r for r in mobile.paired_phones(str(who.user_id), str(who.org_id))
              if not device_id or r["id"] == device_id]
    if not phones:
        return 0
    plain = mobile.plain_of(kind, title, body, path, decision=decision)
    if decision:
        plain["level"] = "time_sensitive"   # work stops on it, so it comes through a Focus
    return sum(1 for rec in phones if send(rec, plain))


async def push_owner(who, **kw) -> int:
    try:
        return await asyncio.to_thread(push_owner_sync, who, **kw)
    except Exception:  # noqa: BLE001 - never in the way of the other channel
        log.exception("a push to the phones failed")
        return 0


def push_decision_sync(who, ident, device_id: str = "") -> int:
    """A decision waiting on the person, to their phones (or the one named), with its answers as the
    notification's actions."""
    from . import decisions, mobile

    d = decisions.get(who, ident)
    if d is None or d.get("status") != decisions.OPEN:
        return 0
    title, body = mobile.decision_words(d)
    return push_owner_sync(who, kind="approval", title=title, body=body,
                           path=mobile._decision_path(d), decision=d, device_id=device_id)


async def push_decision(who, ident) -> int:
    """`push_decision_sync`, off the event loop, never in the way of the other channel."""
    try:
        return await asyncio.to_thread(push_decision_sync, who, ident)
    except Exception:  # noqa: BLE001
        log.exception("a decision could not be pushed to the phones")
        return 0


def test_push(user_id: str, org_id: str, device_id: str) -> bool:
    """The Devices page's Send a test: one notification to one phone, now."""
    from . import mobile

    rec = mobile._mine(user_id, org_id, device_id)
    if rec.get("state") != mobile.PAIRED:
        raise mobile.Refused("Only a phone that is signed in can be sent a test.", 409)
    if not rec.get("push_token"):
        raise mobile.Refused("This phone has not turned notifications on yet. Open Rouh on it and allow them.", 409)
    plain = mobile.plain_of("needs_you", "Test from Rouh", "If you can read this, your phone gets Rouh's "
                            "notifications, sealed end to end.", "/devices")
    return send(rec, plain)
