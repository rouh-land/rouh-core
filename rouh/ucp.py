"""UCP, the Universal Commerce Protocol, as a shopping agent speaks it to one Shopify shop.

One client for a shop's checkout, used in two places: Rouh's checkout relay
(`deploy/shop-relay/shop_relay.py`), which holds the one approved Shopify key for every Rouh that
sends its checkouts through it, and a Rouh that uses its own Shopify key and agent profile instead
(`rouh/shop_checkout.py`, the second way). Standard library and `cryptography` only, and nothing of
Rouh's own: the relay runs it on a server of its own, copied beside it.

**The wire** (shopify.dev, "Checkout MCP", checked against a real shop on 5 December 2026). Each shop
has its own endpoint, named in its ``/.well-known/ucp`` (``services["dev.ucp.shopping"]``, the one
whose transport is mcp), such as ``https://<shop>.myshopify.com/api/ucp/mcp``. It is JSON-RPC 2.0,
``tools/call``, with the tools ``create_checkout``, ``get_checkout``, ``update_checkout``,
``complete_checkout`` and ``cancel_checkout``. Every call names the agent's profile
(``meta["ucp-agent"].profile``); complete and cancel also carry an idempotency key, the same one
again on a retry. A checkout comes back with its ``id``, ``status`` (``incomplete``,
``requires_escalation``, ``ready_for_complete``, ``complete_in_progress``, ``completed``,
``canceled``), ``currency``, ``totals`` in minor units, the delivery Shopify picked, ``messages``
(one of them, ``checkout_summary``, the words the buyer is to be shown before paying),
``continue_url`` (the shop's own checkout page with everything filled in) and, once paid, ``order``.

**Who may pay.** Shopify has three tiers: none (anonymous), a request signed with a key the agent's
profile publishes (RFC 9421, ES256), and a bearer token for a Dev Dashboard key. All three may make
and fill a checkout; only the token tier may complete one, and only once Shopify has granted that
key the checkout-completion permission. Without it ``complete_checkout`` answers
``requires_escalation`` with ``checkout_completion_ineligible``, and the buyer finishes on
``continue_url``. A token-tier call carries the buyer's own address (``Shopify-Buyer-IP``).

**The card.** It is never sent to the checkout itself (UCP's ``pan_credential``: "MUST NOT be used
for checkout"). A card payment handler the shop lists (``ucp.payment_handlers``) takes it at its
tokenizer and gives back a token bound to this checkout, and the token is what
``complete_checkout`` is paid with (`tokenize`, `instrument`). Where a handler's tokenizer is not
in its config (Shopify's own ``dev.shopify.card`` is given out through Shopify's developer support),
the caller names it (`pay`'s ``tokenizers``). No handler that takes a card here is `Problem`
``no_card_handler``, and the buyer finishes on the shop's page.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import urlsplit

VERSION = "2026-08-25"
TIMEOUT = 25.0
#: How long a checkout whose completion is under way is looked at again, at most.
SETTLE_SECONDS = 20.0
#: Currencies with no minor unit, and those with three (ISO 4217).
_DECIMALS = {**{c: 0 for c in ("BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF",
                               "UGX", "VND", "VUV", "XAF", "XOF", "XPF")},
             **{c: 3 for c in ("BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND")}}
_HOST = re.compile(r"^(?=.{1,253}$)(?!-)[a-z0-9-]{1,63}(?<!-)(?:\.(?!-)[a-z0-9-]{1,63}(?<!-))+$")


class Problem(Exception):
    """A shop, Shopify or the protocol said no, or could not be asked: `code` for code to read,
    the message for a person, and the shop's own checkout page when there is one to finish on."""

    def __init__(self, code: str, said: str, *, status: int = 0, continue_url: str = "",
                 checkout: dict | None = None):
        super().__init__(said)
        self.code, self.said, self.status = code, said, status
        self.continue_url, self.checkout = continue_url, checkout


# --- money --------------------------------------------------------------------------------------

def decimals(currency: str) -> int:
    return _DECIMALS.get(str(currency or "").upper(), 2)


def money(minor, currency: str) -> str:
    """Minor units as a person reads them: 33711 MYR -> "337.11 MYR"."""
    try:
        minor = int(minor)
    except (TypeError, ValueError):
        return ""
    d = decimals(currency)
    whole = f"{minor / 10 ** d:,.{d}f}" if d else f"{minor:,}"
    return f"{whole} {str(currency or '').upper()}".strip()


def totals(checkout: dict) -> dict:
    """A checkout's totals by type: {"subtotal": 8211, "fulfillment": 25500, "total": 33711}."""
    out: dict = {}
    for t in (checkout or {}).get("totals") or []:
        if isinstance(t, dict) and t.get("type") and isinstance(t.get("amount"), int):
            out.setdefault(str(t["type"]), 0)
            out[str(t["type"])] += t["amount"]
    return out


# --- the shop's address --------------------------------------------------------------------------

def shop_host(shop: str) -> str:
    """A shop's site as a bare hostname, or "" when it is not one (an address, a port, a path)."""
    text = str(shop or "").strip().lower()
    host = (urlsplit(text if "//" in text else "https://" + text).hostname or "").strip(".")
    if not host or ":" in text.split("//")[-1].split("/")[0] or not _HOST.match(host):
        return ""
    try:
        ipaddress.ip_address(host)
        return ""
    except ValueError:
        return host


def public(host: str) -> bool:
    """Whether every address `host` names is on the public internet, so a relay never fetches a
    machine of its own network for a caller."""
    try:
        found = {a[4][0] for a in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)}
    except OSError:
        return False
    try:
        return bool(found) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found)
    except ValueError:
        return False


_found: dict = {}
_found_lock = threading.Lock()


def discover(shop: str, *, timeout: float = TIMEOUT) -> str:
    """The shop's checkout endpoint, from its ``/.well-known/ucp``, kept an hour."""
    host = shop_host(shop)
    if not host:
        raise Problem("bad_shop", f"{shop!r} is not a shop's site.")
    with _found_lock:
        held = _found.get(host)
        if held and held[1] > time.time():
            return held[0]
    if not public(host):
        raise Problem("bad_shop", f"{host} is not on the public internet.")
    try:
        with urllib.request.urlopen(urllib.request.Request(
                f"https://{host}/.well-known/ucp", headers={"Accept": "application/json",
                                                            "User-Agent": "Rouh UCP"}),
                timeout=timeout) as r:
            doc = json.loads(r.read(512_000) or b"{}")
    except (urllib.error.URLError, OSError, ValueError):
        raise Problem("no_ucp", f"{host} does not say where its checkout is (no /.well-known/ucp)."
                      ) from None
    services = ((doc.get("ucp") or {}).get("services") or {}).get("dev.ucp.shopping") or []
    endpoint = next((s.get("endpoint") for s in services if isinstance(s, dict)
                     and s.get("transport") == "mcp" and str(s.get("endpoint") or "")
                     .startswith("https://")), "")
    if not endpoint or not public(urlsplit(endpoint).hostname or ""):
        raise Problem("no_ucp", f"{host} has no checkout an agent can reach.")
    with _found_lock:
        _found[host] = (endpoint, time.time() + 3600)
    return endpoint


# --- who is asking: a token, a signature ---------------------------------------------------------

class Token:
    """A Dev Dashboard key's hour-long access token, got when needed and kept until near its end."""

    def __init__(self, client_id: str, secret: str,
                 url: str = "https://api.shopify.com/auth/access_token", timeout: float = TIMEOUT):
        self.client_id, self._secret, self.url, self.timeout = client_id, secret, url, timeout
        self._held: tuple[str, float] | None = None
        self._lock = threading.Lock()

    def __call__(self) -> str:
        with self._lock:
            if self._held and self._held[1] > time.time() + 60:
                return self._held[0]
        body = json.dumps({"client_id": self.client_id, "client_secret": self._secret,
                           "grant_type": "client_credentials"}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    self.url, body, {"Content-Type": "application/json"}), timeout=self.timeout) as r:
                got = json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as exc:
            raise Problem("token_refused", f"Shopify did not give a token for the key ({exc.code})."
                          ) from None
        except (urllib.error.URLError, OSError, ValueError):
            raise Problem("token_unreachable", "Shopify's token service could not be reached."
                          ) from None
        token = str(got.get("access_token") or "")
        if not token:
            raise Problem("token_refused", "Shopify did not give a token for the key.")
        life = float(got.get("expires_in") or 3600)
        with self._lock:
            self._held = (token, time.time() + min(life, 3600) - 300)
        return token


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Signer:
    """RFC 9421 signatures with an ES256 (P-256) key whose public half the agent's profile
    publishes under `kid`: Shopify's signed tier."""

    def __init__(self, pem: bytes, kid: str):
        from cryptography.hazmat.primitives.serialization import load_pem_private_key

        self.key, self.kid = load_pem_private_key(pem, password=None), kid

    @staticmethod
    def new_pem() -> bytes:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec

        return ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption())

    def jwk(self) -> dict:
        nums = self.key.public_key().public_numbers()
        return {"kid": self.kid, "kty": "EC", "crv": "P-256", "use": "sig", "alg": "ES256",
                "x": _b64u(nums.x.to_bytes(32, "big")), "y": _b64u(nums.y.to_bytes(32, "big"))}

    def headers(self, method: str, url: str, headers: dict, body: bytes) -> dict:
        """The Content-Digest, Signature-Input and Signature headers for this request."""
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

        parts = urlsplit(url)
        digest = "sha-256=:" + base64.b64encode(hashlib.sha256(body).digest()).decode() + ":"
        have = {k.lower(): v for k, v in headers.items()}
        have["content-digest"] = digest
        names = ["@method", "@authority", "@path", "content-digest", "content-type", "ucp-agent"]
        if "idempotency-key" in have:
            names.append("idempotency-key")
        values = {"@method": method.upper(), "@authority": parts.netloc.lower(),
                  "@path": parts.path or "/"}
        params = ("(" + " ".join(f'"{n}"' for n in names) + ")"
                  + f';created={int(time.time())};keyid="{self.kid}"')
        lines = [f'"{n}": {values[n] if n.startswith("@") else have.get(n, "")}' for n in names]
        lines.append(f'"@signature-params": {params}')
        der = self.key.sign("\n".join(lines).encode(), ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der)
        raw = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return {"Content-Digest": digest, "Signature-Input": f"sig1={params}",
                "Signature": "sig1=:" + base64.b64encode(raw).decode() + ":"}


def profile(*, signer: Signer | None = None) -> dict:
    """The agent profile a platform publishes for Shopify to read: what it does in UCP, and the
    key its signed requests are made with. UCP's profile has no field for a name or a contact;
    those go to Shopify with the application, not here."""
    spec = f"https://ucp.dev/{VERSION}/specification"
    on = ["dev.ucp.shopping.checkout", "dev.ucp.shopping.cart"]
    doc = {"ucp": {
        "version": VERSION,
        "services": {
            "dev.ucp.shopping": [{"version": VERSION, "spec": f"{spec}/overview", "transport": "mcp",
                                  "schema": f"https://ucp.dev/{VERSION}/services/shopping/mcp.openrpc.json"}],
            "dev.ucp.common": [{"version": VERSION, "spec": f"{spec}/overview", "transport": "mcp",
                                "schema": f"https://ucp.dev/{VERSION}/services/common/mcp.openrpc.json"}],
        },
        "capabilities": {
            "dev.ucp.shopping.checkout": [{"version": VERSION}],
            "dev.ucp.shopping.fulfillment": [{"version": VERSION, "extends": on}],
            "dev.ucp.shopping.buyer_consent": [{"version": VERSION, "extends": on}],
            "dev.ucp.shopping.cart": [{"version": VERSION, "spec": f"{spec}/cart",
                                       "schema": f"https://ucp.dev/{VERSION}/schemas/shopping/cart.json"}],
            "dev.ucp.shopping.order": [{"version": VERSION, "spec": f"{spec}/order",
                                        "schema": f"https://ucp.dev/{VERSION}/schemas/shopping/order.json"}],
            "dev.ucp.shopping.catalog.search": [{"version": VERSION}],
            "dev.ucp.shopping.catalog.lookup": [{"version": VERSION}],
            "dev.shopify.catalog": [{"version": VERSION, "extends": ["dev.ucp.shopping.catalog.search",
                                                                     "dev.ucp.shopping.catalog.lookup"]}],
            "dev.shopify.catalog.global": [{"version": VERSION}],
        },
        "payment_handlers": {},
    }}
    if signer is not None:
        doc["keys"] = [signer.jwk()]
    return doc


# --- the client ----------------------------------------------------------------------------------

class Agent:
    """One agent speaking to shops: its profile's address, and how it says who it is."""

    def __init__(self, profile_url: str, *, token=None, signer: Signer | None = None,
                 endpoint_for=None, timeout: float = TIMEOUT):
        self.profile_url, self.token, self.signer = profile_url, token, signer
        #: (shop) -> endpoint, in place of discovery: a stand-in shop in a test.
        self.endpoint_for = endpoint_for
        self.timeout = timeout

    def endpoint(self, shop: str) -> str:
        if self.endpoint_for is not None:
            host = shop_host(shop)
            if not host:
                raise Problem("bad_shop", f"{shop!r} is not a shop's site.")
            return self.endpoint_for(host)
        return discover(shop, timeout=self.timeout)

    def call(self, shop: str, tool: str, arguments: dict, *, idempotency_key: str = "",
             buyer_ip: str = "") -> dict:
        """One tool of the shop's checkout, the checkout it answers with, or `Problem`."""
        meta = {"ucp-agent": {"profile": self.profile_url}}
        if idempotency_key:
            meta["idempotency-key"] = idempotency_key
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": tool, "arguments": {"meta": meta, **arguments}}},
                          separators=(",", ":")).encode()
        url = self.endpoint(shop)
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "Rouh UCP", "UCP-Agent": f'profile="{self.profile_url}"'}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        token = self.token() if self.token is not None else ""
        if token:
            headers["Authorization"] = f"Bearer {token}"
            if buyer_ip:
                headers["Shopify-Buyer-IP"] = buyer_ip
        elif self.signer is not None:
            headers.update(self.signer.headers("POST", url, headers, body))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, headers),
                                        timeout=self.timeout) as r:
                status, raw = r.status, r.read(4_000_000)
        except urllib.error.HTTPError as exc:
            status, raw = exc.code, exc.read(200_000) if exc.fp else b""
        except (urllib.error.URLError, OSError) as exc:
            raise Problem("unreachable", f"{shop_host(shop) or shop}'s checkout could not be reached "
                          f"({type(exc).__name__}).") from None
        if status == 429:
            raise Problem("rate_limited", "Shopify is turning away too many requests just now.",
                          status=429)
        try:
            got = json.loads(raw or b"{}")
        except ValueError:
            raise Problem("bad_answer", f"The shop answered {status} with something that is not "
                          "an answer.", status=status) from None
        if got.get("error"):
            err = got["error"] if isinstance(got["error"], dict) else {"message": str(got["error"])}
            data = err.get("data") if isinstance(err.get("data"), dict) else {}
            raise Problem(str(data.get("code") or err.get("code") or "error"),
                          f"The shop refused it: {str(err.get('message') or '')[:200]}",
                          status=status)
        if status >= 400:
            raise Problem("http_" + str(status), f"The shop answered {status}.", status=status)
        result = got.get("result") or {}
        found = result.get("structuredContent")
        if found is None:
            text = " ".join(str(c.get("text") or "") for c in result.get("content") or []
                            if isinstance(c, dict))
            try:
                found = json.loads(text) if text.strip().startswith("{") else None
            except ValueError:
                found = None
            if found is None:
                raise Problem("tool_error" if result.get("isError") else "bad_answer",
                              f"The shop could not do that: {text[:200] or 'no reason given'}.")
        if result.get("isError") and not found.get("id"):
            raise Problem(str(found.get("code") or "tool_error"),
                          f"The shop could not do that: {_said(found) or 'no reason given'}.")
        return found

    def create(self, shop: str, checkout: dict, *, buyer_ip: str = "") -> dict:
        return self.call(shop, "create_checkout", {"checkout": checkout}, buyer_ip=buyer_ip)

    def get(self, shop: str, checkout_id: str, *, buyer_ip: str = "") -> dict:
        return self.call(shop, "get_checkout", {"id": checkout_id}, buyer_ip=buyer_ip)

    def complete(self, shop: str, checkout_id: str, payment: dict, key: str, *,
                 buyer_ip: str = "") -> dict:
        return self.call(shop, "complete_checkout", {"id": checkout_id,
                                                     "checkout": {"payment": payment}},
                         idempotency_key=key, buyer_ip=buyer_ip)

    def cancel(self, shop: str, checkout_id: str, *, key: str = "", buyer_ip: str = "") -> dict:
        return self.call(shop, "cancel_checkout", {"id": checkout_id},
                         idempotency_key=key or str(uuid.uuid4()), buyer_ip=buyer_ip)


def _said(checkout: dict, severity: tuple = ()) -> str:
    return " ".join(str(m.get("content") or "")[:200] for m in (checkout or {}).get("messages") or []
                    if isinstance(m, dict) and m.get("content")
                    and (not severity or m.get("severity") in severity))[:400]


def codes(checkout: dict) -> list[str]:
    return [str(m.get("code") or "") for m in (checkout or {}).get("messages") or []
            if isinstance(m, dict) and m.get("code")]


# --- what to make a checkout with, and what it says back -----------------------------------------

def address(a: dict) -> dict:
    """An address as UCP names its parts, from Rouh's: line1, line2, city, postal_code, state,
    country, and the name and phone of who receives it."""
    first, _, last = str(a.get("name") or "").strip().partition(" ")
    out = {"first_name": a.get("first_name") or first, "last_name": a.get("last_name") or last,
           "street_address": a.get("line1") or a.get("street_address") or "",
           "extended_address": a.get("line2") or a.get("extended_address") or "",
           "address_locality": a.get("city") or a.get("address_locality") or "",
           "address_region": a.get("state") or a.get("address_region") or "",
           "postal_code": a.get("postal_code") or "",
           "address_country": str(a.get("country") or a.get("address_country") or "").upper()[:2],
           "phone_number": a.get("phone") or a.get("phone_number") or ""}
    return {k: str(v)[:200] for k, v in out.items() if v}


def new_checkout(*, items: list, currency: str, destination: dict, buyer: dict) -> dict:
    """The body of create_checkout: the variants and how many, delivered to `destination`."""
    lines = [{"quantity": max(1, min(int(i.get("quantity") or 1), 20)),
              "item": {"id": str(i["id"])[:200]}} for i in items if i.get("id")]
    if not lines:
        raise Problem("no_items", "Nothing to buy was named.")
    country = destination.get("address_country", "")
    return {"currency": str(currency or "").upper()[:3],
            "context": {"address_country": country, "currency": str(currency or "").upper()[:3]},
            "buyer": {k: v for k, v in (buyer or {}).items() if k in ("email", "phone_number") and v},
            "line_items": lines,
            "fulfillment": {"methods": [{"type": "shipping", "destinations": [destination]}]}}


def summary(c: dict) -> dict:
    """A checkout as the relay hands it back and Rouh reads it: no buyer, no card."""
    t = totals(c)
    delivery, where = [], {}
    for m in ((c.get("fulfillment") or {}).get("methods") or []):
        if not isinstance(m, dict):
            continue
        chosen = m.get("selected_destination_id")
        for d in m.get("destinations") or []:
            if isinstance(d, dict) and (not chosen or d.get("id") == chosen):
                where = {k: d.get(k, "") for k in ("postal_code", "address_country")}
        for g in m.get("groups") or []:
            pick = next((o for o in (g or {}).get("options") or []
                         if isinstance(o, dict) and o.get("id") == (g or {}).get("selected_option_id")),
                        None)
            if pick:
                delivery.append(str(pick.get("title") or "")[:120])
    disclosure = next((str(m.get("content") or "")[:600] for m in c.get("messages") or []
                       if isinstance(m, dict) and m.get("code") == "checkout_summary"), "")
    lines = [{"title": str(((li.get("item") or {}).get("title")) or "")[:140],
              "quantity": li.get("quantity"),
              "id": str((li.get("item") or {}).get("id") or "")[:200]}
             for li in c.get("line_items") or [] if isinstance(li, dict)]
    order = c.get("order") if isinstance(c.get("order"), dict) else {}
    return {"id": str(c.get("id") or ""), "status": str(c.get("status") or ""),
            "currency": str(c.get("currency") or "").upper(), "totals": t,
            "total": t.get("total"), "lines": lines, "delivery": ", ".join(d for d in delivery if d),
            "destination": where, "disclosure": disclosure,
            "messages": [{k: str(m.get(k) or "")[:300] for k in ("type", "code", "severity", "content")}
                         for m in c.get("messages") or [] if isinstance(m, dict)][:12],
            "continue_url": str(c.get("continue_url") or "")
            if str(c.get("continue_url") or "").startswith("https://") else "",
            "card_handler": bool(card_handlers(c)),
            "order": {"id": str(order.get("id") or ""), "url": str(order.get("permalink_url") or "")}
            if order else {}}


def card_handlers(c: dict) -> list[tuple[str, dict]]:
    """The shop's payment handlers that take a card: (its name, the handler)."""
    found = []
    for name, many in (((c.get("ucp") or {}).get("payment_handlers")) or {}).items():
        for h in many if isinstance(many, list) else [many]:
            if not isinstance(h, dict):
                continue
            kinds = {str(x.get("type") or "").lower() for x in
                     (h.get("available_instruments") or []) + ((h.get("config") or {}).get("payment_methods") or [])
                     if isinstance(x, dict)}
            if "card" in kinds:
                found.append((str(name), h))
    return found


def tokenizer_of(name: str, handler: dict, tokenizers: dict | None = None) -> str:
    """Where a card handler takes a card: the caller's own word for it first, then its config."""
    said = (tokenizers or {}).get(name) or (tokenizers or {}).get(str(handler.get("id") or ""))
    config = handler.get("config") or {}
    url = said or config.get("endpoint") or config.get("tokenize_url") or (
        (config.get("tokenizer") or {}).get("url") if isinstance(config.get("tokenizer"), dict) else "")
    return str(url or "")


def tokenize(url: str, card: dict, checkout_id: str, identity: str, *,
             timeout: float = TIMEOUT) -> str:
    """The card, at the handler's tokenizer, traded for a token bound to this checkout. The card is
    in this one request and nowhere else: never logged, never kept."""
    if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
        raise Problem("bad_tokenizer", "The card handler's tokenizer is not on https.")
    body = json.dumps({
        "credential": {"type": "pan", "number": str(card.get("number") or ""),
                       "expiry_month": int(card.get("exp_month") or 0),
                       "expiry_year": int(card.get("exp_year") or 0),
                       "cvc": str(card.get("cvc") or ""), "name": str(card.get("name") or "")},
        "binding": {"type": "dev.ucp.shopping.checkout", "id": checkout_id},
        "identity": {"access_token": identity}}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(
                url, body, {"Content-Type": "application/json", "Accept": "application/json"}),
                timeout=timeout) as r:
            got = json.loads(r.read(64_000) or b"{}")
    except urllib.error.HTTPError as exc:
        raise Problem("card_refused", f"The card handler would not take the card ({exc.code})."
                      ) from None
    except (urllib.error.URLError, OSError, ValueError):
        raise Problem("tokenizer_unreachable", "The card handler could not be reached.") from None
    finally:
        body = b""
    token = str(got.get("token") or "")
    if not token:
        raise Problem("card_refused", "The card handler gave no token for the card.")
    return token


def instrument(handler_id: str, token: str, card: dict, billing: dict) -> dict:
    """The payment instrument complete_checkout is paid with: the token, never the card."""
    digits = re.sub(r"\D", "", str(card.get("number") or ""))
    out = {"id": "instr_" + uuid.uuid4().hex[:12], "handler_id": handler_id, "type": "card",
           "selected": True, "credential": {"type": "token", "token": token},
           "display": {"brand": str(card.get("brand") or "").lower(), "last_digits": digits[-4:],
                       "expiry_month": int(card.get("exp_month") or 0),
                       "expiry_year": int(card.get("exp_year") or 0)}}
    if billing:
        out["billing_address"] = billing
    return out


def pay(agent: Agent, shop: str, checkout_id: str, card: dict, *, billing: dict,
        expected_total: int, currency: str, key: str, identity: str, tokenizers: dict | None = None,
        buyer_ip: str = "", settle_seconds: float = SETTLE_SECONDS) -> dict:
    """Pay one checkout with one card, only as it was agreed: the checkout is read again first, and
    paid only if it is ready, in `currency`, at exactly `expected_total`. The checkout after, or
    `Problem`. The card goes to the shop's card handler's tokenizer and nowhere else."""
    c = agent.get(shop, checkout_id, buyer_ip=buyer_ip)
    if str(c.get("status")) == "completed":
        return c
    if str(c.get("status")) != "ready_for_complete":
        raise Problem("not_ready", "The checkout is not ready to pay: "
                      + (_said(c) or str(c.get("status") or "no status")) + ".",
                      continue_url=str(c.get("continue_url") or ""), checkout=c)
    if str(c.get("currency") or "").upper() != str(currency).upper() \
            or totals(c).get("total") != int(expected_total):
        raise Problem("total_changed", "The checkout's total is no longer the one agreed ("
                      f"{money(totals(c).get('total'), c.get('currency'))} now, "
                      f"{money(expected_total, currency)} agreed). Nothing was paid.",
                      continue_url=str(c.get("continue_url") or ""), checkout=c)
    handlers = [(n, h) for n, h in card_handlers(c) if tokenizer_of(n, h, tokenizers)]
    if not handlers:
        raise Problem("no_card_handler", "The shop offers no card handler this agent may pay with "
                      "yet, so the card goes in on the shop's own checkout page.",
                      continue_url=str(c.get("continue_url") or ""), checkout=c)
    name, handler = handlers[0]
    token = tokenize(tokenizer_of(name, handler, tokenizers), card, checkout_id, identity)
    done = agent.complete(shop, checkout_id,
                          {"instruments": [instrument(str(handler.get("id") or name), token, card,
                                                      billing)]}, key, buyer_ip=buyer_ip)
    until = time.time() + settle_seconds
    while str(done.get("status")) == "complete_in_progress" and time.time() < until:
        time.sleep(1.5)
        done = agent.get(shop, checkout_id, buyer_ip=buyer_ip)
    return done


def outcome(c: dict) -> tuple[str, str]:
    """What became of a checkout after complete: ("paid", order id), ("escalate", why) for the
    buyer to finish on the shop's page, ("declined", why), or ("unknown", why)."""
    status = str((c or {}).get("status") or "")
    if status == "completed":
        return "paid", str(((c.get("order") or {}).get("id")) or "")
    found = codes(c)
    if status == "requires_escalation" or "checkout_completion_ineligible" in found \
            or "redirect_to_checkout_required" in found:
        why = ("Shopify has not granted this agent the right to complete checkouts yet"
               if "checkout_completion_ineligible" in found else
               (_said(c) or "the shop wants the buyer on its own checkout page"))
        return "escalate", why
    if any("declin" in x or "payment" in x for x in found):
        return "declined", _said(c) or "the payment was declined"
    if status in ("incomplete", "ready_for_complete"):
        return "declined", _said(c) or "the shop did not take the payment"
    return "unknown", _said(c) or f"the checkout is {status or 'in no state it said'}"
