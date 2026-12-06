#!/usr/bin/env python3
"""Rouh's checkout relay: one approved Shopify agent, completing UCP checkouts for every Rouh.

Petar, 5 December 2026 ("option 1"): Rouh is not one universal agent - every person's Rouh is its
own install - while Shopify approves one agent per key and published profile. So Rouh, the project,
registers once with Shopify as a single agent platform, and this small service is that agent. It
holds the one approved Shopify key, publishes the one agent profile, and completes checkouts on
behalf of each Rouh that asks. Who holds it is a setting (``SHOP_RELAY_HOLDER``...): TwoGears EOOD now,
the foundation (task 129) later, with nothing in the code to change.

What it promises every Rouh, and Shopify:

- **Every install is known and signed.** A Rouh registers with its birth key (Ed25519, the key its
  name is worked out from, `rouh/birth.py`) and signs every request with it, the way rouh.land's
  other services are asked (`X-Rouh-Key`, `X-Rouh-Time`, `X-Rouh-Nonce`, `X-Rouh-Signature` over the
  method, the path, the time, the nonce and the body's sha256). A request is a minute or five old at
  most and its nonce is used once.
- **Each install has its own limits**, and **one install can be cut off alone** (``cut-off``), with
  the reason kept and said back to it on every request; every other install goes on as before. An
  install whose payments keep failing is cut off by itself (``SHOP_RELAY_AUTO_CUTOFF_FAILS``) until
  the holder looks.
- **Everything it does is written down**, an action a row (``log``): which install, which shop,
  the checkout, the amount and currency, and what came of it. Never a card, never an address,
  never a buyer's name, email or phone.
- **A card is held only for the checkout it pays.** It arrives in the body of ``complete``, goes to
  the shop's card handler's tokenizer in the same request (`ucp.pay`), and is dropped when the
  request ends: never written, logged or kept. Only the token pays the checkout.
- **Nothing completes before Shopify allows it.** ``SHOP_RELAY_APPROVED=1`` is set by the holder
  only once Shopify has granted the key the checkout-completion permission; until then ``complete``
  answers ``waiting_for_approval`` and every Rouh buys on the shop's own checkout in its live
  browser, as before. Making and reading a checkout needs no approval.

The Rouh side is `rouh/shop_checkout.py`; the wire between the two is in this folder's README.

    python3 shop_relay.py serve                  # the service, on SHOP_RELAY_LISTEN
    python3 shop_relay.py profile                # the agent profile it publishes
    python3 shop_relay.py new-key                # a P-256 key for signed requests, PEM
    python3 shop_relay.py installs               # every install and its state
    python3 shop_relay.py cut-off <install> --why "..."
    python3 shop_relay.py restore <install>
    python3 shop_relay.py log [--install ID] [--last N]

Standard library and `cryptography` only, with `ucp.py` (Rouh's `rouh/ucp.py`) beside it.
"""
from __future__ import annotations

import argparse
import base64
import collections
import hashlib
import json
import os
import sqlite3
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import ucp  # beside it, where it is deployed
except ImportError:  # in Rouh's repository
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from rouh import ucp  # type: ignore[no-redef]


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def number(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


class Settings:
    """Everything that names the holder, Shopify's key or a limit: the environment's."""

    def __init__(self):
        self.prefix = "/" + env("SHOP_RELAY_PREFIX", "/shop/").strip("/") + "/"
        self.public_url = env("SHOP_RELAY_PUBLIC_URL", "http://127.0.0.1:8741/shop").rstrip("/")
        self.listen = env("SHOP_RELAY_LISTEN", "127.0.0.1:8741")
        self.db = env("SHOP_RELAY_DB", os.path.join(os.getcwd(), "shop-relay.db"))
        self.holder = env("SHOP_RELAY_HOLDER", "")
        self.holder_url = env("SHOP_RELAY_HOLDER_URL", "")
        self.contact = env("SHOP_RELAY_CONTACT", "")
        self.agent = env("SHOP_RELAY_AGENT_NAME", "Rouh")
        self.terms = env("SHOP_RELAY_TERMS_URL", "")
        self.client_id = env("SHOPIFY_CLIENT_ID")
        self.client_secret = env("SHOPIFY_CLIENT_SECRET")
        self.token_url = env("SHOPIFY_TOKEN_URL", "https://api.shopify.com/auth/access_token")
        self.approved = env("SHOP_RELAY_APPROVED", "0") == "1"
        self.key_file = env("SHOP_RELAY_SIGNING_KEY", "")
        self.kid = env("SHOP_RELAY_KEY_ID", "rouh-relay-1")
        #: A stand-in shop for a test: "http://127.0.0.1:PORT/shops/{shop}/api/ucp/mcp".
        self.shop_endpoint = env("SHOP_RELAY_SHOP_ENDPOINT", "")
        #: Card handlers' tokenizers Shopify told the holder of, {"dev.shopify.card": "https://..."}.
        try:
            self.tokenizers = json.loads(env("SHOP_RELAY_TOKENIZERS", "{}") or "{}")
        except ValueError:
            self.tokenizers = {}
        self.registration = env("SHOP_RELAY_REGISTRATION", "open")  # open | review
        self.per_minute = number("SHOP_RELAY_PER_MINUTE", 30)
        #: Every install shares the one Shopify key: Shopify holds an API client to about 5
        #: requests a second, so the relay holds all installs together under it.
        self.all_per_second = number("SHOP_RELAY_ALL_PER_SECOND", 4)
        self.checkouts_per_hour = number("SHOP_RELAY_CHECKOUTS_PER_HOUR", 20)
        self.completes_per_day = number("SHOP_RELAY_COMPLETES_PER_DAY", 10)
        self.registrations_per_hour = number("SHOP_RELAY_REGISTRATIONS_PER_HOUR", 10)
        self.auto_cutoff_fails = number("SHOP_RELAY_AUTO_CUTOFF_FAILS", 5)
        self.max_age = number("SHOP_RELAY_MAX_AGE", 300)
        #: Sign in with Shop (Shop MCP, `https://mcp.shop.com/`): the one Shop OAuth client every
        #: Rouh signs its person in through, registered by the holder in Shopify's Dev Dashboard
        #: (Shop App scopes). Its secret stays here; each person's tokens go to their own Rouh and
        #: are never kept here.
        self.shop_client_id = env("SHOP_APP_CLIENT_ID")
        self.shop_client_secret = env("SHOP_APP_CLIENT_SECRET")
        self.shop_accounts = env("SHOP_ACCOUNTS_URL", "https://accounts.shop.app").rstrip("/")
        self.shop_resource = env("SHOP_MCP_RESOURCE", "https://mcp.shop.com").rstrip("/")
        self.shop_scopes = env("SHOP_APP_SCOPES", "openid personal_agent")
        self.shop_redirect = env("SHOP_APP_REDIRECT_URL", "https://rouh.land/shopify/callback")
        self.signins_per_hour = number("SHOP_RELAY_SIGNINS_PER_HOUR", 12)
        self.refreshes_per_hour = number("SHOP_RELAY_REFRESHES_PER_HOUR", 60)
        self.signin_life = number("SHOP_RELAY_SIGNIN_LIFE", 900)

    @property
    def callback_path(self) -> str:
        from urllib.parse import urlsplit

        return urlsplit(self.shop_redirect).path or "/shopify/callback"

    def signin_open(self) -> tuple[bool, str]:
        """Whether people may sign in with Shop through this relay now, and why not."""
        if not (self.shop_client_id and self.shop_client_secret):
            return False, ("Sign in with Shop is not set up yet: the relay's holder has not "
                           "installed the Shop OAuth client from Shopify's Dev Dashboard.")
        return True, ""

    @property
    def profile_url(self) -> str:
        return self.public_url + "/ucp-agent.json"

    def signer(self):
        if not self.key_file or not os.path.exists(self.key_file):
            return None
        with open(self.key_file, "rb") as f:
            return ucp.Signer(f.read(), self.kid)

    def has_key(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def checkout_open(self) -> tuple[bool, str]:
        """Whether checkouts may be completed here now, and why not."""
        if not self.has_key():
            return False, ("The relay has no Shopify key yet: its holder is still being set up "
                           "with Shopify.")
        if not self.approved:
            return False, ("Shopify has not granted the relay's agent the right to complete "
                           "checkouts yet; it is waiting for Shopify's approval.")
        return True, ""


S: Settings
_token = None
_agent = None


def agent():
    global _token, _agent
    if _agent is None:
        _token = ucp.Token(S.client_id, S.client_secret, S.token_url) if S.has_key() else None
        template = S.shop_endpoint
        _agent = ucp.Agent(S.profile_url, token=_token, signer=S.signer(),
                           endpoint_for=(lambda host: template.replace("{shop}", host))
                           if template else None)
    return _agent


# --- the record ----------------------------------------------------------------------------------

_db_lock = threading.Lock()


def db() -> sqlite3.Connection:
    con = sqlite3.connect(S.db, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def setup() -> None:
    with _db_lock, db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS installs (
            id TEXT PRIMARY KEY, public_key TEXT UNIQUE NOT NULL, name TEXT, address TEXT,
            version TEXT, state TEXT NOT NULL, why TEXT DEFAULT '', created_at REAL, seen_at REAL,
            changed_at REAL);
        CREATE TABLE IF NOT EXISTS actions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, install TEXT, action TEXT,
            shop TEXT, checkout TEXT, amount INTEGER, currency TEXT, outcome TEXT, detail TEXT);
        CREATE INDEX IF NOT EXISTS actions_install_at ON actions (install, at);
        CREATE TABLE IF NOT EXISTS nonces (nonce TEXT PRIMARY KEY, at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS signins (
            state TEXT PRIMARY KEY, install TEXT NOT NULL, back TEXT NOT NULL, back_state TEXT,
            challenge TEXT NOT NULL, made_at REAL NOT NULL, code_hash TEXT, came_at REAL,
            done_at REAL);
        CREATE INDEX IF NOT EXISTS signins_code ON signins (code_hash);
        """)
    try:
        os.chmod(S.db, 0o600)
    except OSError:
        pass


def write(install: str, action: str, outcome: str, *, shop: str = "", checkout: str = "",
          amount=None, currency: str = "", detail: str = "") -> None:
    with _db_lock, db() as con:
        con.execute("INSERT INTO actions (at, install, action, shop, checkout, amount, currency, "
                    "outcome, detail) VALUES (?,?,?,?,?,?,?,?,?)",
                    (time.time(), install, action, shop[:200], checkout[:300],
                     amount if isinstance(amount, int) else None, currency[:3], outcome[:40],
                     detail[:300]))


def count(install: str, action: str, since: float, outcome: str | None = None) -> int:
    sql = "SELECT COUNT(*) FROM actions WHERE install=? AND action=? AND at>=?"
    args: list = [install, action, since]
    if outcome is not None:
        sql += " AND outcome=?"
        args.append(outcome)
    with db() as con:
        return int(con.execute(sql, args).fetchone()[0])


def install_of(key_b64: str):
    with db() as con:
        return con.execute("SELECT * FROM installs WHERE public_key=?", (key_b64,)).fetchone()


def install_by_id(iid: str):
    with db() as con:
        return con.execute("SELECT * FROM installs WHERE id=?", (iid,)).fetchone()


def install_id(key_b64: str) -> str:
    return "ri_" + hashlib.sha256(key_b64.encode()).hexdigest()[:16]


def set_state(iid: str, state: str, why: str = "") -> bool:
    with _db_lock, db() as con:
        done = con.execute("UPDATE installs SET state=?, why=?, changed_at=? WHERE id=?",
                           (state, why[:300], time.time(), iid)).rowcount
    if done:
        write(iid, "state", state, detail=why)
    return bool(done)


# --- signatures, limits ---------------------------------------------------------------------------

class Answer(Exception):
    def __init__(self, status: int, code: str, said: str, **extra):
        super().__init__(said)
        self.status, self.body = status, {"error": code, "said": said, **extra}


def verified(method: str, path: str, headers, body: bytes) -> str:
    """The signing install's public key, once its signature, its time and its nonce hold."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    key, at, nonce = (headers.get("X-Rouh-Key") or "", headers.get("X-Rouh-Time") or "",
                      headers.get("X-Rouh-Nonce") or "")
    sig = headers.get("X-Rouh-Signature") or ""
    if not (key and at and nonce and sig) or len(nonce) > 64:
        raise Answer(401, "unsigned", "Sign the request with this Rouh's birth key.")
    try:
        when = int(at)
    except ValueError:
        raise Answer(401, "bad_time", "The signature's time is not a number.") from None
    if abs(time.time() - when) > S.max_age:
        raise Answer(401, "stale", "The signature is too old, or this Rouh's clock is wrong.")
    msg = f"{method.upper()}\n{path}\n{at}\n{nonce}\n{hashlib.sha256(body).hexdigest()}".encode()
    try:
        raw = base64.b64decode(key)
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(sig), msg)
    except (InvalidSignature, ValueError):
        raise Answer(401, "bad_signature", "The signature does not hold.") from None
    with _db_lock, db() as con:
        con.execute("DELETE FROM nonces WHERE at < ?", (time.time() - 2 * S.max_age,))
        try:
            con.execute("INSERT INTO nonces (nonce, at) VALUES (?, ?)", (key[:16] + nonce, time.time()))
        except sqlite3.IntegrityError:
            raise Answer(401, "replayed", "That request was already made.") from None
    return key


_recent: dict = collections.defaultdict(collections.deque)
_recent_lock = threading.Lock()


def paced(bucket: str, most: int, seconds: float) -> bool:
    """Whether one more in `bucket` keeps it within `most` a `seconds`; counted if so."""
    now = time.time()
    with _recent_lock:
        q = _recent[bucket]
        while q and q[0] < now - seconds:
            q.popleft()
        if len(q) >= most:
            return False
        q.append(now)
        return True


def active(key: str):
    """The install this key is, if it may act now; Answer if it is unknown, waiting or cut off."""
    row = install_of(key)
    if row is None:
        raise Answer(404, "unknown_install", "This Rouh is not registered with the relay; "
                     "register first.")
    if row["state"] == "cut_off":
        raise Answer(403, "cut_off", "This Rouh is cut off from the relay: "
                     + (row["why"] or "its holder stopped it") + ". "
                     + (f"Ask {S.contact} to look at it." if S.contact else ""), install=row["id"])
    if row["state"] != "active":
        raise Answer(403, "pending", "This Rouh's registration waits for the relay's holder to "
                     "let it in.", install=row["id"])
    if not paced("min:" + row["id"], S.per_minute, 60):
        raise Answer(429, "rate_limited", f"At most {S.per_minute} requests a minute from one Rouh.")
    if not paced("all", S.all_per_second, 1):
        raise Answer(429, "rate_limited", "The relay is at Shopify's limit for all Rouhs together; "
                     "try again in a second.")
    with _db_lock, db() as con:
        con.execute("UPDATE installs SET seen_at=? WHERE id=?", (time.time(), row["id"]))
    return row


# --- what each address does ----------------------------------------------------------------------

def status_public() -> dict:
    open_, why = S.checkout_open()
    return {"service": "Rouh checkout relay", "agent": S.agent, "holder": S.holder,
            "holder_url": S.holder_url, "contact": S.contact, "terms": S.terms,
            "profile": S.profile_url, "endpoint": S.public_url + "/v1/",
            "checkout": "open" if open_ else "waiting", "why": why,
            "stand_in": bool(S.shop_endpoint), "ucp_version": ucp.VERSION,
            **signin_public(),
            "limits": {"per_minute": S.per_minute, "checkouts_per_hour": S.checkouts_per_hour,
                       "completes_per_day": S.completes_per_day}}


def register(key: str, body: dict, ip: str) -> dict:
    row = install_of(key)
    if row is None:
        if not paced("reg:" + ip, S.registrations_per_hour, 3600):
            raise Answer(429, "rate_limited", "Too many new Rouhs from this address in an hour.")
        iid, now = install_id(key), time.time()
        state = "active" if S.registration == "open" else "pending"
        with _db_lock, db() as con:
            con.execute("INSERT INTO installs (id, public_key, name, address, version, state, "
                        "created_at, seen_at, changed_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (iid, key, str(body.get("name") or "")[:80],
                         str(body.get("address") or "")[:200], str(body.get("version") or "")[:40],
                         state, now, now, now))
        write(iid, "register", state, detail=str(body.get("name") or "")[:80])
        row = install_by_id(iid)
    else:
        with _db_lock, db() as con:
            con.execute("UPDATE installs SET name=?, address=?, version=?, seen_at=? WHERE id=?",
                        (str(body.get("name") or row["name"] or "")[:80],
                         str(body.get("address") or row["address"] or "")[:200],
                         str(body.get("version") or "")[:40], time.time(), row["id"]))
    return {"install": row["id"], "state": row["state"], "why": row["why"] or "",
            **{k: v for k, v in status_public().items()
               if k in ("checkout", "profile", "limits", "shop_signin", "shop_signin_why")}}


def install_status(row) -> dict:
    open_, why = S.checkout_open()
    return {"install": row["id"], "state": row["state"], "checkout": "open" if open_ else "waiting",
            "why": why, "holder": S.holder, **signin_public(), "profile": S.profile_url, "stand_in": bool(S.shop_endpoint),
            "completes_left_today": max(0, S.completes_per_day
                                        - count(row["id"], "complete", time.time() - 86400))}


def make_checkout(row, body: dict, ip: str) -> dict:
    iid = row["id"]
    shop = ucp.shop_host(body.get("shop"))
    if not shop:
        raise Answer(400, "bad_shop", "Name the shop's site, such as example.com.")
    if count(iid, "checkout", time.time() - 3600) >= S.checkouts_per_hour:
        raise Answer(429, "rate_limited", f"At most {S.checkouts_per_hour} checkouts an hour from "
                     "one Rouh.")
    try:
        made = ucp.new_checkout(items=list(body.get("items") or []),
                                currency=str(body.get("currency") or ""),
                                destination=ucp.address(body.get("address") or {}),
                                buyer=body.get("buyer") or {})
        c = agent().create(shop, made, buyer_ip=buyer_ip(body, ip))
    except ucp.Problem as exc:
        write(iid, "checkout", "refused", shop=shop, detail=exc.code)
        raise Answer(502 if exc.code in ("unreachable", "bad_answer") else 422, exc.code,
                     exc.said) from None
    out = ucp.summary(c)
    write(iid, "checkout", out["status"] or "made", shop=shop, checkout=out["id"],
          amount=out["total"], currency=out["currency"])
    open_, why = S.checkout_open()
    return {**out, "shop": shop, "can_complete": open_ and out["status"] == "ready_for_complete",
            "why": why}


def complete(row, body: dict, ip: str) -> dict:
    """Pay one checkout. The card is in `body` for this request only."""
    iid = row["id"]
    shop = ucp.shop_host(body.get("shop"))
    checkout_id = str(body.get("checkout") or "")[:300]
    open_, why = S.checkout_open()
    if not open_:
        write(iid, "complete", "waiting", shop=shop, checkout=checkout_id)
        raise Answer(409, "waiting_for_approval", why)
    if count(iid, "complete", time.time() - 86400) >= S.completes_per_day:
        raise Answer(429, "rate_limited", f"At most {S.completes_per_day} payments a day from one Rouh.")
    card = body.pop("card", None)
    if not shop or not checkout_id or not isinstance(card, dict):
        raise Answer(400, "bad_request", "Name the shop, the checkout and the card.")
    try:
        expected = int(body.get("total"))
    except (TypeError, ValueError):
        raise Answer(400, "bad_request", "Say the total agreed, in minor units.") from None
    currency = str(body.get("currency") or "").upper()[:3]
    key = str(body.get("idempotency_key") or "")[:80] or str(uuid.uuid4())
    try:
        done = ucp.pay(agent(), shop, checkout_id, card, billing=ucp.address(body.get("billing") or {}),
                       expected_total=expected, currency=currency, key=key,
                       identity=S.client_id or S.profile_url, tokenizers=S.tokenizers,
                       buyer_ip=buyer_ip(body, ip))
    except ucp.Problem as exc:
        write(iid, "complete", "refused", shop=shop, checkout=checkout_id, amount=expected,
              currency=currency, detail=exc.code)
        failed(iid)
        raise Answer(422, exc.code, exc.said, continue_url=exc.continue_url) from None
    finally:
        card = None
        body.clear()
    result, said = ucp.outcome(done)
    out = ucp.summary(done)
    write(iid, "complete", result, shop=shop, checkout=checkout_id, amount=out["total"],
          currency=out["currency"], detail=(said if result != "paid" else "order " + said)[:300])
    if result == "declined":
        failed(iid)
    return {**out, "shop": shop, "outcome": result, "said": said}


def failed(iid: str) -> None:
    """An install whose payments keep failing is cut off until the holder looks."""
    if S.auto_cutoff_fails <= 0:
        return
    fails = (count(iid, "complete", time.time() - 86400, "refused")
             + count(iid, "complete", time.time() - 86400, "declined"))
    if fails >= S.auto_cutoff_fails:
        set_state(iid, "cut_off", f"{fails} payments failed or were refused in a day; the holder "
                  "looks before it goes on")


def cancel(row, body: dict, ip: str) -> dict:
    shop = ucp.shop_host(body.get("shop"))
    checkout_id = str(body.get("checkout") or "")[:300]
    try:
        c = agent().cancel(shop, checkout_id, buyer_ip=buyer_ip(body, ip))
    except ucp.Problem as exc:
        write(row["id"], "cancel", "refused", shop=shop, checkout=checkout_id, detail=exc.code)
        raise Answer(422, exc.code, exc.said) from None
    write(row["id"], "cancel", str(c.get("status") or ""), shop=shop, checkout=checkout_id)
    return ucp.summary(c)


def buyer_ip(body: dict, ip: str) -> str:
    """The buyer's address for Shopify: the one the Rouh says its person is at, else the Rouh's
    own, which for a Rouh at home is theirs."""
    said = str(body.get("buyer_ip") or "").strip()
    try:
        import ipaddress

        if said and ipaddress.ip_address(said).is_global:
            return said
    except ValueError:
        pass
    return ip


# --- Sign in with Shop ---------------------------------------------------------------------------
#
# Shop MCP (`https://mcp.shop.com/`, Shopify's hosted MCP server) lets a person who signed in with
# their Shop account complete a checkout inside their agent, paid with Shop Pay. A distributed app
# registers one OAuth client (Dev Dashboard, Shop App scopes), with one fully-qualified https
# redirect URL. Every Rouh is its own install, so the relay holds that one client and its secret,
# and routes each sign-in back to the Rouh that started it:
#
# 1. A Rouh asks ``v1/shop-signin`` (signed) with where its person's browser goes back to (its own
#    address), its own state and the PKCE challenge of a verifier only it holds. The relay keeps a
#    state of its own for the sign-in, bound to that install, and answers Shop's authorize URL.
# 2. Shop sends the browser to ``/shopify/callback`` with a code and the relay's state. The relay
#    keeps only the code's hash, spends the state, and sends the browser on to the Rouh's own
#    address with the code and the Rouh's state.
# 3. That Rouh asks ``v1/shop-token`` (signed) with the code and its verifier. Only the install the
#    sign-in was started by, only once, only in the next minutes. The relay changes the code for
#    tokens with the client secret and answers them to that Rouh, keeping none of them.
# 4. ``v1/shop-refresh`` and ``v1/shop-revoke`` do the same for a refresh token the Rouh holds.

SHOP_CODE_LIFE = 600


def signin_public() -> dict:
    open_, why = S.signin_open()
    return {"shop_signin": "open" if open_ else "waiting", "shop_signin_why": why,
            "shop_redirect": S.shop_redirect}


def _back_ok(url: str) -> bool:
    """Where a browser may be sent back to: a Rouh's https address, or this machine's own for a test."""
    from urllib.parse import urlsplit

    try:
        u = urlsplit(url)
    except ValueError:
        return False
    if u.username or u.password or not u.hostname or u.fragment:
        return False
    if u.scheme == "https":
        return True
    return u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1")


def _b64url_ok(text: str, least: int, most: int) -> bool:
    import re

    return bool(re.fullmatch(r"[A-Za-z0-9_\-.~]{%d,%d}" % (least, most), text or ""))


def shop_signin(row, body: dict) -> dict:
    """Shop's authorize URL for one sign-in this install starts."""
    from urllib.parse import urlencode

    open_, why = S.signin_open()
    if not open_:
        raise Answer(409, "shop_signin_waiting", why)
    back = str(body.get("back") or "").strip()[:500]
    back_state = str(body.get("state") or "").strip()[:200]
    challenge = str(body.get("code_challenge") or "").strip()
    if not _back_ok(back):
        raise Answer(400, "bad_back", "Say this Rouh's own https address to send the browser back to.")
    if not _b64url_ok(back_state, 16, 200) or not _b64url_ok(challenge, 43, 128):
        raise Answer(400, "bad_request", "Give a state and a PKCE S256 code challenge.")
    if count(row["id"], "shop-signin", time.time() - 3600) >= S.signins_per_hour:
        raise Answer(429, "rate_limited", f"At most {S.signins_per_hour} Shop sign-ins an hour from one Rouh.")
    import secrets

    state = secrets.token_urlsafe(32)
    now = time.time()
    with _db_lock, db() as con:
        con.execute("DELETE FROM signins WHERE made_at < ?", (now - 86400,))
        con.execute("INSERT INTO signins (state, install, back, back_state, challenge, made_at) "
                    "VALUES (?,?,?,?,?,?)", (state, row["id"], back, back_state, challenge, now))
    write(row["id"], "shop-signin", "started")
    q = {"response_type": "code", "client_id": S.shop_client_id, "redirect_uri": S.shop_redirect,
         "scope": S.shop_scopes, "resource": S.shop_resource, "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256"}
    return {"url": f"{S.shop_accounts}/oauth/authorize?" + urlencode(q), "expires_in": S.signin_life}


def shop_callback(query: str) -> tuple[int, str, str]:
    """Shop's way back: (status, the address to send the browser on to, or "", words if not)."""
    from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

    q = {k: v[0] for k, v in parse_qs(query or "", keep_blank_values=True).items() if v}
    state = (q.get("state") or "")[:200]
    with _db_lock, db() as con:
        row = con.execute("SELECT * FROM signins WHERE state=?", (state,)).fetchone() if state else None
        if row is None or row["came_at"] or time.time() - row["made_at"] > S.signin_life:
            return 400, "", ("This Shop sign-in link is unknown, already used or too old. Go back to "
                             "Rouh and press Sign in with Shop again.")
        code = (q.get("code") or "")[:2000]
        con.execute("UPDATE signins SET came_at=?, code_hash=? WHERE state=?",
                    (time.time(), hashlib.sha256(code.encode()).hexdigest() if code else "", state))
    back = {"state": row["back_state"] or ""}
    if code:
        back["code"] = code
    else:
        back["error"] = (q.get("error") or "no_code")[:80]
        if q.get("error_description"):
            back["error_description"] = q["error_description"][:300]
    write(row["install"], "shop-callback", "code" if code else back["error"])
    u = urlsplit(row["back"])
    joined = (u.query + "&" if u.query else "") + urlencode(back)
    return 303, urlunsplit((u.scheme, u.netloc, u.path, joined, "")), ""


def _shop_token_call(form: dict, path: str = "/oauth/token") -> dict:
    """One call to Shop's token or revoke endpoint with the client's own credentials."""
    import urllib.error
    import urllib.request
    from urllib.parse import urlencode

    raw = urlencode(form).encode()
    basic = base64.b64encode(f"{S.shop_client_id}:{S.shop_client_secret}".encode()).decode()
    req = urllib.request.Request(S.shop_accounts + path, data=raw, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
        "Authorization": "Basic " + basic, "User-Agent": "Rouh checkout relay"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read(200_000)
            status = r.status
    except urllib.error.HTTPError as exc:
        text, status = exc.read(20_000), exc.code
    except (urllib.error.URLError, OSError) as exc:
        raise Answer(502, "shop_unreachable", f"Shop's sign-in could not be reached ({type(exc).__name__}).") from None
    finally:
        raw = b""
    try:
        got = json.loads(text or b"{}")
    except ValueError:
        got = {}
    if status >= 400:
        said = str(got.get("error_description") or got.get("error") or f"HTTP {status}")[:200]
        raise Answer(422 if status < 500 else 502, str(got.get("error") or "shop_refused")[:60],
                     f"Shop refused it: {said}")
    return got if isinstance(got, dict) else {}


def _tokens(got: dict) -> dict:
    if not got.get("access_token"):
        raise Answer(502, "shop_bad_answer", "Shop's sign-in answered without an access token.")
    return {k: got[k] for k in ("access_token", "refresh_token", "expires_in", "scope", "token_type")
            if got.get(k) not in (None, "")}


def shop_token(row, body: dict) -> dict:
    """A code from this install's own sign-in, changed for tokens once; nothing of them kept."""
    open_, why = S.signin_open()
    if not open_:
        raise Answer(409, "shop_signin_waiting", why)
    code = str(body.get("code") or "")[:2000]
    verifier = str(body.get("code_verifier") or "")
    if not code or not _b64url_ok(verifier, 43, 128):
        raise Answer(400, "bad_request", "Give the code and its PKCE verifier.")
    digest = hashlib.sha256(code.encode()).hexdigest()
    with _db_lock, db() as con:
        found = con.execute("SELECT * FROM signins WHERE code_hash=? AND install=?",
                            (digest, row["id"])).fetchone()
        if found is None or found["done_at"] or time.time() - (found["came_at"] or 0) > SHOP_CODE_LIFE:
            raise Answer(403, "unknown_signin", "That Shop sign-in was not started by this Rouh, was "
                         "already used, or is too old. Sign in with Shop again.")
        expect = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if expect != found["challenge"]:
            raise Answer(403, "bad_verifier", "That verifier is not the one this sign-in started with.")
        con.execute("UPDATE signins SET done_at=? WHERE state=?", (time.time(), found["state"]))
    try:
        got = _shop_token_call({"grant_type": "authorization_code", "code": code,
                                "redirect_uri": S.shop_redirect, "code_verifier": verifier})
    except Answer as exc:
        write(row["id"], "shop-token", "refused", detail=exc.body.get("error", ""))
        raise
    finally:
        code = verifier = ""
    write(row["id"], "shop-token", "signed_in")
    return _tokens(got)


def shop_refresh(row, body: dict) -> dict:
    open_, why = S.signin_open()
    if not open_:
        raise Answer(409, "shop_signin_waiting", why)
    token = str(body.get("refresh_token") or "")[:4000]
    if not token:
        raise Answer(400, "bad_request", "Give the refresh token.")
    if count(row["id"], "shop-refresh", time.time() - 3600) >= S.refreshes_per_hour:
        raise Answer(429, "rate_limited", f"At most {S.refreshes_per_hour} Shop renewals an hour from one Rouh.")
    try:
        got = _shop_token_call({"grant_type": "refresh_token", "refresh_token": token})
    except Answer as exc:
        write(row["id"], "shop-refresh", "refused", detail=exc.body.get("error", ""))
        raise
    finally:
        token = ""
    write(row["id"], "shop-refresh", "renewed")
    return _tokens(got)


def shop_revoke(row, body: dict) -> dict:
    open_, why = S.signin_open()
    if not open_:
        raise Answer(409, "shop_signin_waiting", why)
    token = str(body.get("token") or "")[:4000]
    if not token:
        raise Answer(400, "bad_request", "Give the token to revoke.")
    try:
        _shop_token_call({"token": token, "token_type_hint": "refresh_token"}, "/oauth/revoke")
    finally:
        token = ""
    write(row["id"], "shop-revoke", "revoked")
    return {"revoked": True}


def _page(status_line: str, said: str) -> bytes:
    import html

    return (f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,"
            f"initial-scale=1'><title>Sign in with Shop</title><body style='font:16px/1.5 system-ui,"
            f"sans-serif;max-width:32rem;margin:3rem auto;padding:0 16px'><h1 style='font-size:1.3rem'>"
            f"{html.escape(status_line)}</h1><p>{html.escape(said)}</p></body>").encode()


class Handler(BaseHTTPRequestHandler):
    server_version = "RouhShopRelay/1"
    sys_version = ""

    def log_message(self, fmt, *args):  # the request line only, never a body
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    def ip(self) -> str:
        return (self.headers.get("X-Real-IP") or self.client_address[0] or "").strip()

    def send(self, status: int, body, *, kind: str = "application/json", cache: str = "no-store"):
        raw = body if isinstance(body, bytes) else json.dumps(body, indent=1).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == S.callback_path:
            try:
                status, to, said = shop_callback(query)
            except Exception as exc:  # noqa: BLE001 - said as a type, never the query
                sys.stderr.write(f"error on {path}: {type(exc).__name__}\n")
                status, to, said = 500, "", "The relay failed on this sign-in. Try again from Rouh."
            if to:
                self.send_response(303)
                self.send_header("Location", to)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None
            return self.send(status, _page("Sign in with Shop did not finish", said),
                             kind="text/html; charset=utf-8")
        if path in (S.prefix, S.prefix.rstrip("/")):
            return self.send(200, status_public())
        if path == S.prefix + "ucp-agent.json":
            return self.send(200, ucp.profile(signer=S.signer()), cache="public, max-age=300")
        return self.send(404, {"error": "not_found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        if not path.startswith(S.prefix + "v1/"):
            return self.send(404, {"error": "not_found"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if size < 0 or size > 64_000:
            return self.send(413, {"error": "too_large"})
        body = self.rfile.read(size) if size else b""
        what = path[len(S.prefix + "v1/"):]
        try:
            key = verified("POST", path, self.headers, body)
            try:
                form = json.loads(body or b"{}")
            except ValueError:
                raise Answer(400, "bad_json", "The body is not JSON.") from None
            body = b""
            if not isinstance(form, dict):
                raise Answer(400, "bad_json", "The body is not a JSON object.")
            if what == "register":
                return self.send(200, register(key, form, self.ip()))
            row = active(key)
            if what == "status":
                return self.send(200, install_status(row))
            if what == "checkout":
                return self.send(200, make_checkout(row, form, self.ip()))
            if what == "complete":
                return self.send(200, complete(row, form, self.ip()))
            if what == "cancel":
                return self.send(200, cancel(row, form, self.ip()))
            if what == "shop-signin":
                return self.send(200, shop_signin(row, form))
            if what == "shop-token":
                return self.send(200, shop_token(row, form))
            if what == "shop-refresh":
                return self.send(200, shop_refresh(row, form))
            if what == "shop-revoke":
                return self.send(200, shop_revoke(row, form))
            raise Answer(404, "not_found", "No such action.")
        except Answer as exc:
            return self.send(exc.status, exc.body)
        except Exception as exc:  # noqa: BLE001 - said as a type, never a body
            sys.stderr.write(f"error on {path}: {type(exc).__name__}\n")
            return self.send(500, {"error": "relay_error", "said": "The relay failed on this one."})
        finally:
            body = b""


# --- the holder's commands -----------------------------------------------------------------------

def main(argv=None) -> int:
    global S
    p = argparse.ArgumentParser(description="Rouh's checkout relay")
    sub = p.add_subparsers(dest="what", required=True)
    sub.add_parser("serve")
    sub.add_parser("profile")
    sub.add_parser("new-key")
    sub.add_parser("installs")
    c = sub.add_parser("cut-off")
    c.add_argument("install")
    c.add_argument("--why", required=True)
    r = sub.add_parser("restore")
    r.add_argument("install")
    lg = sub.add_parser("log")
    lg.add_argument("--install", default="")
    lg.add_argument("--last", type=int, default=50)
    a = p.parse_args(argv)
    S = Settings()
    if a.what == "new-key":
        sys.stdout.write(ucp.Signer.new_pem().decode())
        return 0
    if a.what == "profile":
        print(json.dumps(ucp.profile(signer=S.signer()), indent=1))
        return 0
    setup()
    if a.what == "serve":
        host, _, port = S.listen.rpartition(":")
        server = ThreadingHTTPServer((host or "127.0.0.1", int(port)), Handler)
        server.daemon_threads = True
        open_, why = S.checkout_open()
        sopen, swhy = S.signin_open()
        sys.stderr.write(f"Rouh checkout relay on {S.listen}{S.prefix}, profile {S.profile_url}, "
                         f"checkout {'open' if open_ else 'waiting: ' + why}, Sign in with Shop "
                         f"{'open at ' + S.shop_redirect if sopen else 'waiting: ' + swhy}\n")
        server.serve_forever()
        return 0
    if a.what == "installs":
        with db() as con:
            for row in con.execute("SELECT * FROM installs ORDER BY created_at"):
                print(f"{row['id']}  {row['state']:8}  {row['name'] or '-':24}  "
                      f"{row['address'] or '-':32}  {row['why'] or ''}")
        return 0
    if a.what == "cut-off":
        print("cut off" if set_state(a.install, "cut_off", a.why) else "no such install")
        return 0
    if a.what == "restore":
        print("active again" if set_state(a.install, "active", "") else "no such install")
        return 0
    if a.what == "log":
        sql, args = "SELECT * FROM actions", []
        if a.install:
            sql, args = sql + " WHERE install=?", [a.install]
        with db() as con:
            rows = con.execute(sql + " ORDER BY id DESC LIMIT ?", args + [a.last]).fetchall()
        for row in reversed(rows):
            print(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(row["at"])), row["install"],
                  row["action"], row["outcome"], row["shop"] or "-",
                  ucp.money(row["amount"], row["currency"] or "") if row["amount"] is not None else "-",
                  row["detail"] or "")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
