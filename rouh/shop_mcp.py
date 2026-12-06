"""Buying through Shopify inside Rouh: Sign in with Shop, then checkout through Shop MCP.

Petar, 6 December 2026: "every Rouh should be able to buy through Shopify inside Rouh, not only on the
shop's page". Shopify's support (the same day) said that with Shop MCP - Shopify's hosted MCP server,
``https://mcp.shop.com/`` - no special approval is needed: the buyer signs in with their Shop account
and ``complete_checkout`` then works in the agent, paid with Shop Pay. A distributed app registers one
OAuth client of its own in Shopify's Dev Dashboard; Rouh's checkout relay on rouh.land holds it.

**The sign-in** (`start`, `finish`). OAuth 2.0's authorization code with PKCE S256, against
``https://accounts.shop.app``, scopes ``openid personal_agent``, resource ``https://mcp.shop.com``.
The one redirect URL is the relay's, ``https://rouh.land/shopify/callback``: this Rouh asks the relay
(signed with its birth key, `shop_checkout._relay_post`) to start a sign-in with the PKCE challenge of
a verifier only this Rouh holds, and where to send the browser back (its own ``/auth/shop/callback``,
`rouh/web/shop.py`). Shop sends the browser to the relay, the relay sends it on here with the code,
and this Rouh asks the relay to change the code for tokens with the client secret. The tokens are this
person's, sealed in this Rouh's own database (`models.ShopConnection`), and the relay keeps none.
Renewing them goes through the relay the same way (`refresh`), since only it holds the secret.

**Off until it is set up.** Until the relay's holder installs the client ID and secret, the relay says
``shop_signin: waiting``, nothing offers Sign in with Shop, and Rouh buys on the shop's own checkout
page in the live browser, as before (`shop_checkout.way`).

**Search stays as it was** (Petar's decision, 129-11): each Rouh searches the catalog on its own
(`rouh/shop_catalog.py`). The relay is for buying only, and Shop MCP is called from here, with this
person's own token, only to make and pay a checkout.

**Checkout** (`prepare`, `pay`). `prepare` makes the checkout at the product's shop with the person's
Shop account, fills the delivery from their Shop addresses when the shop asks for one, and draws it:
the shop, every line, the exact total and how it is made up, the delivery, the Shop Pay method
offered, the shop's terms and policies, and Shopify's own summary word for word. Nothing is paid until
the person approves *that* total in their own words, after it was shown: authorize_purchase with the
exact total and currency, made after the card was drawn (`pay` refuses anything else), then the
existing checks before any payment - the card vault's caps for the card Shop Pay pays with (matched by
its last four digits, else the card this chat pays with), a scheduled run's limits, a quest's cap
(`payments.check_purchase`) - and a fresh read of the checkout, whose total must still be the one
approved. Payment is Shop Pay's: the instrument the checkout offers is sent back exactly as it came,
and Rouh never sees or handles a card. Only ``completed`` with an order is paid; a refusal
(``requires_escalation``) is nothing paid, and the purchase goes on on the shop's own checkout page,
``continue_url``, in the live browser, as before.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from .encryption import box as _box

log = logging.getLogger("rouh.shop_mcp")

#: Shopify's hosted MCP server. A stand-in is named with ``ROUH_SHOP_MCP_URL``.
MCP_URL = os.environ.get("ROUH_SHOP_MCP_URL", "https://mcp.shop.com/")
PROTOCOL = "2026-07-28"
CALLBACK = "/auth/shop/callback"
START = "/auth/shop/start"
STATE_LIFE = 900.0
RENEW_BEFORE = 120.0
TIMEOUT = 40.0
#: How long a checkout drawn for the person may be paid from its card.
CHECKOUT_LIFE = 3 * 3600.0


class ShopError(Exception):
    """Shop MCP or the sign-in could not do it, in words a person can read."""

    def __init__(self, said: str, *, code: str = "", continue_url: str = "", unknown: bool = False):
        super().__init__(said)
        self.said, self.code, self.continue_url, self.unknown = said, code, continue_url, unknown


class NotSignedIn(ShopError):
    """No usable Shop sign-in for this person."""


# --- whether it is on --------------------------------------------------------------------------------

def signin_open(org: str) -> tuple[bool, str]:
    """Whether Sign in with Shop is offered by Rouh's relay now, and why not."""
    from . import shop_checkout

    got = shop_checkout.relay_status(str(org))
    if got.get("shop_signin") == "open" and got.get("state", "active") == "active":
        return True, ""
    if got.get("checkout") in ("unavailable", "cut_off"):
        return False, "Rouh's checkout relay " + str(got.get("why") or "could not be asked")
    return False, str(got.get("shop_signin_why") or "Sign in with Shop is not set up on Rouh's relay yet")


# --- the connection ---------------------------------------------------------------------------------

def _model():
    from .models import ShopConnection

    return ShopConnection


def connection(who):
    """This person's Shop connection, or None. Both ids, always."""
    uid, oid = str(getattr(who, "user_id", "") or ""), str(getattr(who, "org_id", "") or "")
    if not (uid and oid):
        return None
    return _model().objects.filter(user_id=uid, org_id=oid).first()


def signed_in(who) -> bool:
    conn = connection(who)
    return bool(conn and conn.refresh_sealed and not conn.lapsed_at) or bool(
        conn and conn.access_sealed and not conn.lapsed_at and conn.access_expires_at > time.time())


def _set(conn, **fields) -> None:
    fields["updated_at"] = time.time()
    _model().objects.filter(id=conn.id, user_id=conn.user_id, org_id=conn.org_id).update(**fields)
    for k, v in fields.items():
        setattr(conn, k, v)


def _token_fields(got: dict, now: float) -> dict:
    try:
        life = float(got.get("expires_in") or 3600)
    except (TypeError, ValueError):
        life = 3600.0
    out = {"access_sealed": _box().seal(str(got["access_token"])), "access_expires_at": now + life,
           "refreshed_at": now}
    if got.get("refresh_token"):
        out["refresh_sealed"] = _box().seal(str(got["refresh_token"]))
    if got.get("scope"):
        out["scopes"] = str(got["scope"])[:2000]
    return out


# --- the sign-in -------------------------------------------------------------------------------------

def new_state() -> str:
    return secrets.token_urlsafe(24)


def new_verifier() -> str:
    return secrets.token_urlsafe(64)[:96]


def challenge_of(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def _relay(org: str, rest: str, body: dict) -> dict:
    from . import shop_checkout

    try:
        return shop_checkout._relay_post(str(org), rest, body, timeout=30.0)
    except shop_checkout.Unavailable as exc:
        raise ShopError(exc.said, code=exc.code) from None


def start(who, base: str, state: str, verifier: str) -> str:
    """Shop's sign-in page for this person, started through the relay; the browser comes back to `base`."""
    open_, why = signin_open(str(who.org_id))
    if not open_:
        raise ShopError(why, code="waiting")
    got = _relay(str(who.org_id), "shop-signin", {"back": base.rstrip("/") + CALLBACK, "state": state,
                                                   "code_challenge": challenge_of(verifier)})
    url = str(got.get("url") or "")
    if not (url.startswith("https://") or url.startswith(("http://127.0.0.1:", "http://localhost:"))):
        raise ShopError("Rouh's relay did not give a Shop sign-in address.")
    return url


def finish(who, code: str, verifier: str):
    """The code from Shop changed for this person's tokens, through the relay; the account read."""
    got = _relay(str(who.org_id), "shop-token", {"code": code, "code_verifier": verifier})
    if not got.get("access_token"):
        raise ShopError("Shop's sign-in came back without an access token.")
    now = time.time()
    fields = _token_fields(got, now)
    fields.update(connected_at=now, lapsed_at=0, lapsed_said="", updated_at=now)
    conn = connection(who)
    if conn is None:
        conn = _model().objects.create(org_id=str(who.org_id), user_id=str(who.user_id), made_at=now, **fields)
    else:
        _set(conn, **fields)
    try:
        acct = call(who, "get_account", {})
        buyer = acct.get("buyer") or acct.get("account") or {}
        name = " ".join(str(buyer.get(k) or "") for k in ("first_name", "last_name")).strip()
        _set(conn, account_name=(name or str(buyer.get("name") or ""))[:200],
             account_email=str(buyer.get("email") or "")[:200])
    except ShopError as exc:
        log.info("shop: signed in for user %s, account not read (%s)", who.user_id, exc.code or "error")
    log.info("shop: signed in for user %s", who.user_id)
    return conn


_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_LOCK = threading.Lock()


def _lock(conn_id: int) -> threading.Lock:
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(conn_id, threading.Lock())


def lapse(conn, why: str) -> None:
    _set(conn, lapsed_at=time.time(), lapsed_said=why[:300])
    log.info("shop: sign-in for user %s lapsed", conn.user_id)


def _access(who, *, force: bool = False) -> str:
    """This person's access token, renewed through the relay when it is near its end."""
    conn = connection(who)
    if conn is None or not (conn.access_sealed or conn.refresh_sealed):
        raise NotSignedIn("You have not signed in with Shop in Rouh yet.", code="not_signed_in")
    if conn.lapsed_at:
        raise NotSignedIn("Your Shop sign-in has to be done again: " + (conn.lapsed_said or "it ran out") + ".",
                          code="lapsed")
    if not force and conn.access_expires_at - time.time() > RENEW_BEFORE:
        return _box().open_(conn.access_sealed)
    with _lock(conn.id):
        fresh = connection(who)
        if fresh is None:
            raise NotSignedIn("You have not signed in with Shop in Rouh yet.", code="not_signed_in")
        if fresh.access_sealed != conn.access_sealed and fresh.access_expires_at - time.time() > RENEW_BEFORE:
            return _box().open_(fresh.access_sealed)
        if not fresh.refresh_sealed:
            lapse(fresh, "Shop gave no way to renew it")
            raise NotSignedIn("Your Shop sign-in ran out. Sign in with Shop again.", code="lapsed")
        try:
            got = _relay(str(fresh.org_id), "shop-refresh",
                         {"refresh_token": _box().open_(fresh.refresh_sealed)})
        except ShopError as exc:
            if exc.code in ("invalid_grant", "unauthorized_client", "invalid_client", "shop_refused"):
                lapse(fresh, "Shop did not renew it")
                raise NotSignedIn("Your Shop sign-in ran out. Sign in with Shop again.", code="lapsed") from None
            raise
        _set(fresh, **_token_fields(got, time.time()))
        return _box().open_(fresh.access_sealed)


def disconnect(who) -> bool:
    """Forget this person's Shop sign-in, and ask Shop to revoke it through the relay (best effort)."""
    conn = connection(who)
    if conn is None:
        return False
    if conn.refresh_sealed:
        try:
            _relay(str(who.org_id), "shop-revoke", {"token": _box().open_(conn.refresh_sealed)})
        except ShopError as exc:
            log.info("shop: revoking for user %s did not go through (%s)", who.user_id, exc.code or "error")
    n, _ = _model().objects.filter(user_id=str(who.user_id), org_id=str(who.org_id)).delete()
    return bool(n)


# --- Shop MCP ----------------------------------------------------------------------------------------

def _post(tool: str, arguments: dict, token: str):
    import httpx

    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments,
                       "_meta": {"io.modelcontextprotocol/protocolVersion": PROTOCOL,
                                 "io.modelcontextprotocol/clientInfo": {"name": "rouh", "version": "1"},
                                 "io.modelcontextprotocol/clientCapabilities": {}}}}
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": PROTOCOL, "Mcp-Method": "tools/call", "Mcp-Name": tool,
               "User-Agent": "Rouh"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        return httpx.post(MCP_URL, json=body, headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise ShopError(f"Shop could not be reached ({type(exc).__name__}).", code="unreachable",
                        unknown=True) from None


def _read(r) -> dict:
    """The JSON-RPC answer, sent as JSON or as one server-sent event."""
    kind = (r.headers.get("content-type") or "").lower()
    text = r.text
    if "event-stream" in kind:
        datas = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
        text = datas[-1] if datas else "{}"
    try:
        got = json.loads(text or "{}")
    except ValueError:
        raise ShopError("Shop answered with something that is not an answer.", code="bad_answer",
                        unknown=True) from None
    return got if isinstance(got, dict) else {}


def _words(doc: dict) -> str:
    said = [str(m.get("content") or "") for m in (doc.get("messages") or []) if isinstance(m, dict)]
    return " ".join(" ".join(s.split()) for s in said if s)[:400]


def call(who, tool: str, arguments: dict) -> dict:
    """One Shop MCP tool, as this person when they signed in; its document (``structuredContent``).
    ShopError when Shop says it failed, with its own words."""
    token = _access(who)
    r = _post(tool, arguments, token)
    if r.status_code == 401:
        token = _access(who, force=True)
        r = _post(tool, arguments, token)
        if r.status_code == 401:
            conn = connection(who)
            if conn is not None:
                lapse(conn, "Shop no longer takes it")
            raise NotSignedIn("Shop no longer takes your sign-in. Sign in with Shop again.", code="lapsed")
    if r.status_code >= 400:
        raise ShopError(f"Shop answered HTTP {r.status_code}.", code=f"http_{r.status_code}",
                        unknown=r.status_code >= 500)
    got = _read(r)
    if got.get("error"):
        err = got["error"] if isinstance(got["error"], dict) else {"message": str(got["error"])}
        raise ShopError("Shop refused it: " + str(err.get("message") or "no reason given")[:300],
                        code=str(err.get("code") or "rpc_error"))
    result = got.get("result") or {}
    doc = result.get("structuredContent")
    if not isinstance(doc, dict):
        try:
            doc = json.loads(((result.get("content") or [{}])[0] or {}).get("text") or "{}")
        except (ValueError, AttributeError, IndexError, TypeError):
            doc = {}
    doc = doc if isinstance(doc, dict) else {}
    conn = connection(who)
    if conn is not None:
        _set(conn, reached_at=time.time())
    if result.get("isError"):
        meta = (result.get("_meta") or {}).get("com.shopify/error") or {}
        code = str((meta.get("code") if isinstance(meta, dict) else "") or doc.get("code") or "tool_error")
        if code == "auth_required":
            raise NotSignedIn("Shop wants you to sign in again.", code="lapsed")
        raise ShopError("Shop said: " + (_words(doc) or str(doc.get("message") or "it could not do that")),
                        code=code, continue_url=str(doc.get("continue_url") or ""))
    return doc


# --- the checkout ------------------------------------------------------------------------------------

def money(amount, currency: str) -> str:
    from . import ucp

    return ucp.money(amount, currency) if isinstance(amount, int) else "?"


def total_of(doc: dict, kind: str = "total"):
    for t in doc.get("totals") or []:
        if isinstance(t, dict) and t.get("type") == kind and isinstance(t.get("amount"), int):
            return t["amount"]
    return None


def summary_of(doc: dict) -> str:
    """Shopify's own checkout summary for the buyer, word for word, when it gave one."""
    for m in doc.get("messages") or []:
        if isinstance(m, dict) and m.get("code") == "checkout_summary" and m.get("content"):
            return str(m["content"])[:3000]
    return ""


def instrument_of(doc: dict) -> dict | None:
    """The Shop Pay instrument the checkout offers, exactly as it came; else the first offered."""
    offered = [i for i in ((doc.get("payment") or {}).get("instruments") or []) if isinstance(i, dict)]
    shop_pay = [i for i in offered if i.get("handler_id") == "shop_pay" or i.get("type") == "shop_pay"]
    return (shop_pay or offered or [None])[0]


def instrument_said(inst: dict | None) -> str:
    if not inst:
        return ""
    d = inst.get("display") or {}
    brand = str(d.get("brand") or d.get("card_brand") or "").replace("_", " ").title()
    last = str(d.get("last_digits") or d.get("last4") or "")
    label = str(d.get("description") or d.get("label") or "")
    named = label or (f"{brand} ending {last}" if last else brand)
    return "Shop Pay" + (f" ({named})" if named else "")


def last4_of(inst: dict | None) -> str:
    d = (inst or {}).get("display") or {}
    digits = "".join(ch for ch in str(d.get("last_digits") or d.get("last4") or "") if ch.isdigit())
    return digits[-4:]


def delivery_of(doc: dict) -> tuple[str, str]:
    """(the delivery option picked, with its price; the address it goes to), as the checkout says."""
    option, place = "", ""
    for m in ((doc.get("fulfillment") or {}).get("methods") or []):
        if not isinstance(m, dict):
            continue
        dests = [d for d in (m.get("destinations") or []) if isinstance(d, dict)]
        chosen = next((d for d in dests if d.get("id") == m.get("selected_destination_id")), dests[0] if dests else None)
        if chosen:
            place = ", ".join(str(chosen.get(k)) for k in ("street_address", "extended_address", "postal_code",
                                                            "address_locality", "address_country") if chosen.get(k))
        for g in m.get("groups") or []:
            opts = [o for o in (g.get("options") or []) if isinstance(o, dict)]
            pick = next((o for o in opts if o.get("id") == g.get("selected_option_id")), None)
            if pick:
                cost = next((t.get("amount") for t in (pick.get("totals") or []) if isinstance(t, dict)
                             and t.get("type") == "total"), None)
                option = str(pick.get("title") or "delivery") + (
                    f", {money(cost, str(doc.get('currency') or ''))}" if isinstance(cost, int) else "")
    if not option:
        cost = total_of(doc, "fulfillment")
        if isinstance(cost, int):
            option = "delivery " + money(cost, str(doc.get("currency") or ""))
    return option, place


def _editable(doc: dict) -> dict:
    """The checkout as update_checkout takes it: the response-only parts taken off, nothing else changed."""
    out = json.loads(json.dumps(doc))
    for k in ("next", "signals", "attribution", "ucp", "messages", "continue_url", "expires_at", "status",
              "order", "links", "totals", "id"):
        out.pop(k, None)
    return out


def _needs_address(doc: dict) -> bool:
    codes = {str(m.get("code") or "") for m in doc.get("messages") or [] if isinstance(m, dict)}
    if "delivery_address_required" in codes:
        return True
    for m in ((doc.get("fulfillment") or {}).get("methods") or []):
        if isinstance(m, dict) and m.get("type") == "shipping" and not m.get("destinations"):
            return True
    return False


def _pick_address(acct: dict) -> dict | None:
    addresses = [a for a in (acct.get("addresses") or []) if isinstance(a, dict) and a.get("id")]
    want = acct.get("preferred_address_id")
    return next((a for a in addresses if a.get("id") == want), addresses[0] if addresses else None)


@dataclass
class Drawn:
    """A checkout drawn for the person on a card: what they approve, and what pay checks against."""

    user_id: str
    org_id: str
    shop: str
    site: str
    checkout_id: str
    total: int
    currency: str
    what: str
    instrument: dict | None
    continue_url: str
    shown_at: float = field(default_factory=time.time)
    paid: bool = False


_drawn: dict[int, Drawn] = {}
_drawn_lock = threading.Lock()


def drawn_at(who, site: str) -> int | None:
    """The newest checkout card drawn for this person at `site` and not paid yet, if there is one."""
    with _drawn_lock:
        for card, d in reversed(list(_drawn.items())):
            if d.site == site and not d.paid and (d.user_id, d.org_id) == (str(who.user_id), str(who.org_id)):
                return card
    return None


def keep(card: int, d: Drawn) -> None:
    with _drawn_lock:
        _drawn[int(card)] = d
        while len(_drawn) > 200:
            _drawn.pop(next(iter(_drawn)))


def drawn(card, who) -> Drawn | None:
    try:
        d = _drawn.get(int(card))
    except (TypeError, ValueError):
        return None
    if d is None or (d.user_id, d.org_id) != (str(who.user_id), str(who.org_id)):
        return None
    return d


def _intent(p: dict, quantity: int) -> str:
    what = f"{quantity} x {p.get('title')}" + (f" ({p['variant']})" if p.get("variant") else "")
    text = (f"Buy {what} from {p.get('shop')}, listed at {p.get('price')} each. The buyer picked it in Rouh, "
            "their assistant, and reviews and approves the final total before Rouh pays with Shop Pay.")
    return text[:500]


def prepare(who, p: dict, quantity: int = 1) -> dict:
    """Make the checkout for product `p` at its shop with this person's Shop account, with their Shop
    delivery address when the shop asks for one. The checkout's document."""
    shop = str(p.get("domain") or p.get("site") or "")
    if not shop or not p.get("id"):
        raise ShopError("This product does not say its shop or its item, so it cannot be checked out here.")
    q = max(1, min(int(quantity or 1), 20))
    context = {"reviewer": "human", "intent": _intent(p, q)}
    country = str(p.get("country") or "")
    if country:
        context["address_country"] = country
    key = str(uuid.uuid4())
    doc = call(who, "create_checkout", {
        "shop": shop, "meta": {"idempotency-key": key},
        "checkout": {"line_items": [{"item": {"id": p["id"]}, "quantity": q}], "context": context}})
    if doc.get("id") and _needs_address(doc):
        acct = call(who, "get_account", {})
        address = _pick_address(acct)
        if address is not None:
            edit = _editable(doc)
            methods = (edit.get("fulfillment") or {}).get("methods") or []
            for m in methods:
                if isinstance(m, dict) and m.get("type") == "shipping":
                    m["destinations"] = [address]
                    m["selected_destination_id"] = address.get("id")
            edit.setdefault("context", {}).update(context)
            doc = call(who, "update_checkout", {"shop": shop, "id": doc["id"], "checkout": edit,
                                                "meta": {"idempotency-key": str(uuid.uuid4())}})
    if doc.get("id") and doc.get("status") != "ready_for_complete":
        try:
            doc = call(who, "get_checkout", {"shop": shop, "id": doc["id"]})
        except ShopError:
            pass
    doc["_shop"] = shop
    return doc


def card_blocks(doc: dict, p: dict, quantity: int) -> list[dict]:
    """The checkout as the person reads it before approving: the shop, the lines, the exact total and
    how it is made up, the delivery, the payment method, the shop's terms, and Shopify's own summary."""
    cur = str(doc.get("currency") or "")
    total = total_of(doc)
    rows = []
    for li in doc.get("line_items") or []:
        if not isinstance(li, dict):
            continue
        item = li.get("item") or {}
        line_total = next((t.get("amount") for t in (li.get("totals") or []) if isinstance(t, dict)
                           and t.get("type") == "total"), None)
        rows.append([f"{li.get('quantity') or quantity} x {str(item.get('title') or p.get('title') or '')[:120]}",
                     money(line_total, cur)])
    sums = [[str(t.get("display_text") or t.get("type") or "").strip() or "-", money(t.get("amount"), cur)]
            for t in (doc.get("totals") or []) if isinstance(t, dict) and isinstance(t.get("amount"), int)]
    option, place = delivery_of(doc)
    inst = instrument_of(doc)
    blocks: list[dict] = [{"block": "stat", "label": f"Total at {p.get('shop') or doc.get('_shop')}",
                           "value": money(total, cur), "hint": "Exactly what Shop Pay would charge"}]
    if rows:
        blocks.append({"block": "table", "label": "What you buy", "columns": ["Item", "Price"], "rows": rows})
    if sums:
        blocks.append({"block": "table", "label": "How the total is made up", "columns": ["", "Amount"], "rows": sums})
    facts = [f"**Shop:** {p.get('shop') or doc.get('_shop')} ({doc.get('_shop')})",
             f"**Delivery:** {option or 'the shop has not said yet'}" + (f", to {place}" if place else ""),
             f"**Payment:** {instrument_said(inst) or 'no Shop Pay method offered yet'}"]
    links = [f"[{str(lk.get('title') or lk.get('type') or 'Terms')[:60]}]({lk['url']})"
             for lk in (doc.get("links") or []) if isinstance(lk, dict) and str(lk.get("url") or "").startswith("https://")]
    if links:
        facts.append("**The shop's terms:** " + " · ".join(links))
    blocks.append({"block": "text", "text": "\n\n".join(facts)})
    said = summary_of(doc)
    if said:
        blocks.append({"block": "text", "label": "Shopify's summary", "text": said})
    warn = [str(m.get("content")) for m in (doc.get("messages") or []) if isinstance(m, dict)
            and m.get("code") != "checkout_summary" and m.get("content")]
    if warn:
        blocks.append({"block": "list", "label": "What the shop says", "items": [" ".join(w.split())[:300] for w in warn[:6]]})
    cont = str(doc.get("continue_url") or "")
    tail = ("Nothing is paid until you say yes to this exact total." if doc.get("status") == "ready_for_complete"
            else "This checkout cannot be paid here yet.")
    if cont.startswith("https://"):
        tail += f" [Open it on the shop's own checkout]({cont})"
    blocks.append({"block": "text", "text": tail})
    return blocks


def complete(who, d: Drawn) -> dict:
    """Pay the drawn checkout with the Shop Pay instrument it offered, sent once; the checkout after.
    The caller has made every check; this one reads the checkout again and refuses any change."""
    fresh = call(who, "get_checkout", {"shop": d.shop, "id": d.checkout_id})
    if fresh.get("status") != "ready_for_complete":
        raise ShopError("Shopify's checkout is no longer ready to pay (" + (_words(fresh) or str(fresh.get("status")))
                        + ").", code="not_ready", continue_url=str(fresh.get("continue_url") or d.continue_url))
    if total_of(fresh) != d.total or str(fresh.get("currency") or "") != d.currency:
        raise ShopError(f"The checkout's total changed to {money(total_of(fresh), str(fresh.get('currency') or ''))} "
                        f"since {money(d.total, d.currency)} was approved.", code="total_changed")
    inst = instrument_of(fresh)
    if inst is None or (d.instrument and inst.get("id") != d.instrument.get("id")):
        raise ShopError("The Shop Pay method approved is no longer offered on this checkout.",
                        code="instrument_changed", continue_url=str(fresh.get("continue_url") or d.continue_url))
    chosen = {**inst, "selected": True}
    try:
        return call(who, "complete_checkout", {
            "shop": d.shop, "id": d.checkout_id, "meta": {"idempotency-key": str(uuid.uuid4())},
            "checkout": {"context": {"reviewer": "human"}, "payment": {"instruments": [chosen]}}})
    except ShopError as exc:
        if not exc.unknown:
            raise
    # The answer never came: read the checkout once; never complete again.
    try:
        return call(who, "get_checkout", {"shop": d.shop, "id": d.checkout_id})
    except ShopError as exc:
        raise ShopError("Shop gave no answer to the payment, and the checkout could not be read after it.",
                        code="unknown", unknown=True) from exc


def outcome(doc: dict) -> tuple[str, str]:
    """("paid", the order) only for completed with an order; ("escalate" | "pending" | "failed", words)."""
    status = str(doc.get("status") or "")
    order = doc.get("order") or {}
    if status == "completed" and order:
        return "paid", str(order.get("label") or order.get("name") or order.get("id") or "placed")
    if status == "requires_escalation":
        return "escalate", _words(doc) or "the shop wants its own checkout page for this one"
    if status in ("complete_in_progress", "completed"):
        return "pending", _words(doc) or "the payment is still being made"
    return "failed", _words(doc) or f"the checkout is {status or 'in an unknown state'}"


def as_decimal(amount: int, currency: str) -> Decimal:
    from . import ucp

    return Decimal(amount) / (10 ** ucp.decimals(currency))
