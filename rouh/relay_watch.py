"""The relay (rouh.is, rouh.page before 11 December 2026), watched from outside every minute the way a visitor comes, and its operator told.

On 10 December 2026 every rouh.page address looked down: the relay turned connections away with
the TLS alert "unrecognized name" (frps has no route for a name whose Rouh has no line open to it),
nobody was told, and the owner found out only because one person's Rouh looked down. The watch that
had existed (rouh-land/rouh-relay, ``relay/watch.py``) ran on the old server's systemd, which went
away with the move to containers on 31 October 2026, and even then it only knocked on port 443 and
never opened an address. ``docs/relay-outage-2026-12-10.md`` has the whole story.

So now, every ``EVERY`` seconds:

1. **The canary.** ``https://mailbox.<domain>/v1/health`` is opened over TLS with a certificate a
   phone trusts, through the relay, from outside. ``mailbox`` is the relay's own service, run beside
   frps on the relay itself with its own frpc, so it never depends on anybody's computer being on:
   when it does not answer, the relay is broken for everyone. Its answer also carries what the
   relay's own watchdog healed (``relay/heal.py`` on the relay, every minute), so each heal is told.
2. **This Rouh's own address**, the one its links are sent on, the same way.

Every Rouh with the relay on reads the canary (`relay_down_for_everyone`, at most once a minute), so
its own "can't be reached" can say plainly when the fault is the relay's and not its owner's. Only the
relay's operator is *told* about the relay: the Rouh where `on` is true, switched on by
``python manage.py relay_watch on`` (a file in the relay's folder, ``relay-watch.json``) or by the
setting ``ROUH_RELAY_WATCH=1``. That Rouh's owner gets one notice, on the screen and at once on the
phone (Telegram), after ``TELL_AFTER`` misses in a row (about two minutes), saying what broke; one
when it works again; and one for each thing the relay healed by itself.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time

log = logging.getLogger("rouh.relay_watch")

#: How often the relay is opened from outside.
EVERY = 60.0
#: Misses in a row before the operator is told: two, about two minutes, so one lost packet never is.
TELL_AFTER = 2
#: And for how long: its watchdog heals it by itself every minute, so its operator is told only when that has
#: not worked (‹owner›, 31 December 2026).
TELL_FOR = 900.0
#: The relay's own service, beside frps on the relay, whose address never depends on a person's computer.
CANARY_LABEL = "mailbox"
#: The mailbox's health, which carries the relay watchdog's last look and its heals (rouh-relay heal.py).
HEALS_PATH = "/v1/health"
TIMEOUT = 15.0
LINK = "/anatomy/connections/phone"

_CANARY_LOCK = threading.Lock()
_CANARY: dict = {}


def _folder() -> str:
    from . import relay

    return relay.folder()


def _switch_file() -> str:
    return os.path.join(_folder(), "relay-watch.json")


def _state_file() -> str:
    return os.path.join(_folder(), "relay-watch-state.json")


def on() -> bool:
    """Whether this Rouh is the relay's operator, told when the relay breaks."""
    if os.environ.get("ROUH_RELAY_WATCH", "").strip() in ("1", "true", "yes", "on"):
        return True
    try:
        with open(_switch_file(), encoding="utf-8") as fh:
            return bool(json.load(fh).get("on"))
    except (OSError, ValueError, AttributeError):
        return False


def switch(want: bool) -> bool:
    os.makedirs(_folder(), exist_ok=True)
    with open(_switch_file(), "w", encoding="utf-8") as fh:
        json.dump({"on": bool(want), "at": time.time()}, fh)
    return on()


def canary_host() -> str:
    from . import relay

    return f"{CANARY_LABEL}.{relay.domain()}"


def _verify():
    return os.environ.get("ROUH_RELAY_CHECK_CA", "").strip() or True


def explain(exc: BaseException) -> tuple[str, str]:
    """(kind, words) for a failed open, in what a person can act on."""
    text = f"{type(exc).__name__}: {exc}"
    low = text.lower()
    if "unrecognized name" in low or "unrecognized_name" in low:
        return ("no_route", "the relay turned the connection away with \"unrecognized name\": it has no route for that "
                            "name, so the line from that name's Rouh to the relay is not open")
    if "certificate" in low or "verify failed" in low:
        return ("certificate", f"the certificate was not one a phone trusts ({text[:160]})")
    if "name or service not known" in low or "nodename nor servname" in low or "getaddrinfo" in low \
            or "name resolution" in low:
        return ("dns", f"the name does not resolve ({text[:120]})")
    if "timed out" in low or "timeout" in low:
        return ("timeout", "the relay did not answer in time")
    if "refused" in low:
        return ("refused", "the relay refused the connection: frps may not be running")
    return ("error", text[:200])


def open_address(url: str) -> dict:
    """One open of ``url`` as a visitor would: {"ok", "kind", "said", "status", "body"}."""
    import httpx

    try:
        got = httpx.get(url, timeout=TIMEOUT, verify=_verify(), follow_redirects=False)
    except Exception as exc:  # noqa: BLE001 - every failure is a result here
        kind, said = explain(exc)
        return {"ok": False, "kind": kind, "said": said, "status": 0, "body": b""}
    if got.status_code >= 500:
        return {"ok": False, "kind": "answer", "said": f"it answered {got.status_code}",
                "status": got.status_code, "body": got.content[:4000]}
    return {"ok": True, "kind": "", "said": "", "status": got.status_code, "body": got.content[:20000]}


def _heals(body: bytes) -> list[dict]:
    try:
        doc = json.loads(body or b"{}")
    except ValueError:
        return []
    relay = doc.get("relay") if isinstance(doc, dict) else None
    rows = relay.get("heals") if isinstance(relay, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and r.get("at")]


def canary(now: float | None = None, *, fresh: bool = False) -> dict:
    """The relay's own address opened from outside, kept for a minute: {"ok", "kind", "said", "at", "heals"}."""
    now = time.time() if now is None else now
    with _CANARY_LOCK:
        if not fresh and _CANARY and now - _CANARY.get("at", 0) < EVERY - 1:
            return dict(_CANARY)
    got = open_address(f"https://{canary_host()}{HEALS_PATH}")
    out = {"ok": got["ok"], "kind": got["kind"], "said": got["said"], "at": now,
           "heals": _heals(got["body"]) if got["ok"] else []}
    with _CANARY_LOCK:
        _CANARY.clear()
        _CANARY.update(out)
    return dict(out)


def relay_down_for_everyone() -> str:
    """"" while the relay's own address answers, else what is wrong with the relay itself."""
    try:
        got = canary()
    except Exception:  # noqa: BLE001 - only a better sentence
        return ""
    return "" if got["ok"] else got["said"]


def _load() -> dict:
    try:
        with open(_state_file(), encoding="utf-8") as fh:
            doc = json.load(fh)
            return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(st: dict) -> None:
    os.makedirs(_folder(), exist_ok=True)
    tmp = _state_file() + ".new"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh)
    os.replace(tmp, _state_file())


def _mins(seconds: float) -> str:
    m = max(1, int(round(seconds / 60)))
    return f"{m} minute{'s' if m != 1 else ''}"


def decide(st: dict, got: dict, now: float) -> tuple[dict, list[dict]]:
    """The next state and the notices to give, from the state kept and the canary just opened.
    Pure, so its arithmetic is checked without a network."""
    from . import relay

    st = dict(st)
    tell: list[dict] = []
    host = canary_host()
    if got["ok"]:
        if st.get("told"):
            tell.append({
                "key": f"relay-back-{int(st['told'])}", "over": True,
                "title": f"{relay.domain()} works again",
                "body": f"The relay passes visitors through again, after about {_mins(now - float(st.get('since') or now))}. "
                        f"Every check from outside passes.",
            })
        st.update(fails=0, since=None, told=None, said=None)
    else:
        st["fails"] = int(st.get("fails") or 0) + 1
        st["since"] = st.get("since") or now
        st["said"] = got["said"]
        if st["fails"] >= TELL_AFTER and now - float(st["since"]) >= TELL_FOR and not st.get("told"):
            st["told"] = st["since"]
            if got.get("kind") == "answer":
                title = "The relay's own mailbox is failing"
                what = (f"The relay routes it, so people's {relay.domain()} addresses may still open, but messages left "
                        "for a Rouh that is off are not taken in.")
            else:
                title = f"{relay.domain()} is down"
                what = ("That address is the relay's own and never depends on anybody's computer, so every "
                        f"{relay.domain()} address is failing for its visitors, not one person's.")
            tell.append({
                "key": f"relay-down-{int(st['since'])}",
                "title": title,
                "body": f"Opening https://{host} from outside failed {st['fails']} times in a row: {got['said']}. "
                        f"{what} The relay's watchdog tries to heal it by itself every minute; "
                        f"this notification clears when it works again.",
            })
    seen = float(st.get("heal_seen") or 0)
    if not st.get("heal_seen"):
        # The first look only learns where the list stands, so old heals are not told again.
        st["heal_seen"] = max([float(h["at"]) for h in got.get("heals") or []] + [now])
    else:
        for h in sorted(got.get("heals") or [], key=lambda h: float(h["at"])):
            if float(h["at"]) <= seen:
                continue
            did, why = str(h.get("did") or "something"), str(h.get("why") or "")
            ok = h.get("ok")
            tell.append({
                "key": f"relay-heal-{int(float(h['at']))}-{did[:40]}", "over": ok is not False,
                "title": "The relay healed itself" if ok is not False else "The relay tried to heal itself",
                "body": f"{did}" + (f", because {why}" if why else "") + "."
                        + ("" if ok is not False else " It still fails after that, so it needs a look."),
            })
            st["heal_seen"] = max(float(st["heal_seen"]), float(h["at"]))
    st["at"] = now
    st["ok"] = got["ok"]
    return st, tell


async def tick(who, now: float | None = None) -> dict:
    """One look: the canary opened, the operator told of what changed."""
    import asyncio

    from . import notice_weight, notices

    now = time.time() if now is None else now
    got = await asyncio.to_thread(canary, now, fresh=True)
    st, tell = decide(await asyncio.to_thread(_load), got, now)
    await asyncio.to_thread(_save, st)
    for t in tell:
        log.warning("relay watch: %s: %s", t["title"], t["body"][:300])
        if t["key"].startswith("relay-back-"):
            await asyncio.to_thread(notice_weight.settle_keys, who, "relay-down-")
        await notices.notify(who=who, title=t["title"], body=t["body"], link=LINK, link_label="Open Phone",
                             kind="rouh", key=t["key"], phone_text=f"{t['title']}. {t['body']}", at_once=True,
                             weight=notice_weight.ACTIVITY if t.get("over") else notice_weight.LOUD)
    return {"ok": got["ok"], "said": got["said"], "told": [t["title"] for t in tell]}


def status() -> dict:
    st = _load()
    return {"on": on(), "canary": canary_host(), "ok": st.get("ok"), "at": st.get("at"),
            "fails": st.get("fails") or 0, "said": st.get("said") or "", "told": st.get("told")}
