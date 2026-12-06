"""Shopping from Shopify's Catalog: products found as data first, bought on the shop's real checkout.

Petar, 5 December 2026, in "a chat", about Shopify's pipeline for shopping agents: "can you
implement that". The first step it described is this gene: Rouh searches Shopify Catalog, the
structured database of products every Shopify shop syndicates (titles, prices, stock, shipping,
pictures), before it ever opens a shop's site, and hands the product picked to the checkout flow
Rouh already has (`rouh/purchases.py`, `rouh/payments.py`), which still buys it on the shop's own
checkout in the live browser, with the card vault, its caps and every check before the press.

**Where it asks.** Shopify's Global Catalog speaks UCP (the Universal Commerce Protocol, the
Shopify and Google open standard for agents that shop) over MCP, as JSON-RPC: ``POST
https://catalog.shopify.com/api/ucp/mcp``, the tool ``search_catalog`` (`search`). Every call names
an agent profile, a public JSON document that says which UCP abilities the agent has
(``meta.ucp-agent.profile``); until this Rouh publishes its own, it names the example profile
Shopify publishes for the purpose (`PROFILE`, ``ROUH_UCP_PROFILE`` to change it).

**No key needed, a key optional.** Search works with no credentials at all, at Shopify's lowest
rate limits, shared per address (the Anonymous tier). The owner may give Rouh a Catalog API key
(Anatomy, Connections, Keys, "Shopify Catalog": made in Shopify's Dev Dashboard, Catalogs, Get an
API key): Rouh then trades its client id and secret for an hour's access token at
``https://api.shopify.com/auth/access_token`` and sends it with every call (the Token tier, higher
limits). The token lives in this process only, never in an answer or a log line. The gene is on
from the start and is turned off in Evolution, Mutations, like any switch (``shop_catalog``).

**What comes back.** Each product with its picture, its price in the buyer's market, whether it is
in stock, the shop that sells it, the cheapest delivery Shopify estimates to the owner's country
(their first shipping option's, `rouh/shipping.py`), its page and its checkout link. The search is
drawn as a card of products with their pictures (`card`, the ``products`` block, which only this
module draws: `strip`), and the model is told the same list, numbered as the card numbers it,
boxed as the shops' own words (`rouh/untrusted.py`).

**Buying one.** `chosen` reads the product back off the card as the server drew it, never from
the model's words, and says the hand-off: the shop's site for ``authorize_purchase``, the total to
expect, and the checkout link to open in the live browser. That link (Shopify's ``/buy/`` link,
which puts the item in a cart and opens the shop's real checkout) is where the browser goes; from
there everything is the existing purchase flow, unchanged.

**Checkout by protocol** (5 December 2026, Petar's "option 1", `rouh/shop_checkout.py`). UCP also
has a checkout an agent completes itself, without a browser, which Shopify gives only to an agent
whose key it has granted that permission. Rouh, the project, is that one agent for every Rouh,
through Rouh's checkout relay (`deploy/shop-relay/`); a Rouh may use a key of its own instead.
`choose` asks which way this Rouh pays (`shop_checkout.way`) and says it (`checkout_by_protocol`):
through Shopify's checkout with ``buy``, or, while the relay waits for Shopify's approval or cannot
be reached, on the shop's own checkout in the live browser as before.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

log = logging.getLogger("rouh.shop_catalog")

#: Shopify's Global Catalog over MCP (UCP). A stand-in is named with ``ROUH_SHOP_CATALOG_API``.
ENDPOINT = os.environ.get("ROUH_SHOP_CATALOG_API", "https://catalog.shopify.com/api/ucp/mcp")
#: Where a Catalog API key is traded for an hour's access token.
TOKEN_URL = os.environ.get("ROUH_SHOP_TOKEN_URL", "https://api.shopify.com/auth/access_token")
#: The agent profile every call names. Shopify's own example until this Rouh publishes one.
PROFILE = os.environ.get(
    "ROUH_UCP_PROFILE",
    "https://shopify.dev/ucp/agent-profiles/examples/2026-08-25/valid-with-capabilities.json")
#: The settings' names for a Catalog API key (`rouh/service_keys.py`).
CLIENT_ID, CLIENT_SECRET = "SHOPIFY_CATALOG_CLIENT_ID", "SHOPIFY_CATALOG_CLIENT_SECRET"
#: The feature's switch (`rouh/switches.py`).
SWITCH = "shop_catalog"
#: The card block only this module draws.
BLOCK = "products"
TOOL_NAME = "shop_catalog"
TIMEOUT = 25.0
DEFAULT, MOST = 8, 20

#: Where Shopify's access to agent checkout stands, said as it is (`checkout_by_protocol`).
CHECKOUT_ACCESS = (
    "Checking out by protocol (UCP's cart and checkout, without a browser) is not open to this "
    "Rouh. Shopify gives complete_checkout only to an agent on its Token tier that Shopify has "
    "granted that permission, after it has verified the agent's published profile; the tiers below "
    "it (signed requests, or none) may build carts and checkouts but never complete one. So the "
    "product is bought on the shop's own checkout in the live browser, as every purchase is.")


class Trouble(RuntimeError):
    """The catalog could not be asked, or refused, said in words a person can read."""


# --- the access token, when the owner gave a key ----------------------------------------------

_token: dict = {}
_token_lock = threading.Lock()


def _key() -> tuple[str, str]:
    return os.environ.get(CLIENT_ID, "").strip(), os.environ.get(CLIENT_SECRET, "").strip()


def has_key() -> bool:
    cid, secret = _key()
    return bool(cid and secret)


async def _access_token(client: httpx.AsyncClient) -> str:
    """An hour's token for the owner's Catalog API key, kept in this process; "" for none."""
    cid, secret = _key()
    if not (cid and secret):
        return ""
    with _token_lock:
        held = _token.get(cid)
        if held and held[1] > time.time() + 60:
            return held[0]
    r = await client.post(TOKEN_URL, json={"client_id": cid, "client_secret": secret,
                                           "grant_type": "client_credentials"})
    try:
        token = str((r.json() or {}).get("access_token") or "") if r.status_code == 200 else ""
    except ValueError:
        token = ""
    if not token:
        # Searched without it rather than not at all: the key is a higher limit, not a door.
        log.warning("Shopify did not give a token for the Catalog API key (it answered %s); "
                    "searching without one", r.status_code)
        return ""
    with _token_lock:
        _token[cid] = (token, time.time() + 55 * 60)
    return token


def check_key(cid: str, secret: str) -> bool:
    """Whether Shopify trades this client id and secret for a token (`service_keys`)."""
    try:
        r = httpx.post(TOKEN_URL, json={"client_id": cid, "client_secret": secret,
                                        "grant_type": "client_credentials"}, timeout=TIMEOUT)
        return r.status_code == 200 and bool((r.json() or {}).get("access_token"))
    except (httpx.HTTPError, ValueError):
        return False


# --- asking the catalog ----------------------------------------------------------------------

async def call(tool: str, arguments: dict, *, client: httpx.AsyncClient | None = None) -> dict:
    """One MCP tool of the catalog, its ``structuredContent`` back, or `Trouble`."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": {"meta": {"ucp-agent": {"profile": PROFILE}},
                                                   **arguments}}}
    own = client is None
    client = client or httpx.AsyncClient(timeout=TIMEOUT)
    try:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        token = await _access_token(client)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            r = await client.post(ENDPOINT, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise Trouble(f"Shopify's catalog could not be reached ({type(exc).__name__}).") from None
    finally:
        if own:
            await client.aclose()
    if r.status_code == 429:
        wait = r.headers.get("Retry-After") or "a little while"
        raise Trouble(f"Shopify's catalog is turning away too many searches just now; try again in "
                      f"{wait} seconds." if wait.isdigit() else
                      "Shopify's catalog is turning away too many searches just now; try again soon.")
    try:
        got = r.json()
    except ValueError:
        raise Trouble(f"Shopify's catalog answered {r.status_code} with something that is not an "
                      "answer.") from None
    if r.status_code != 200 or got.get("error"):
        err = got.get("error") or {}
        raise Trouble(f"Shopify's catalog refused the search ({r.status_code}"
                      + (f": {str(err.get('message') or '')[:160]}" if err else "") + ").")
    result = got.get("result") or {}
    if result.get("isError"):
        said = " ".join(str(c.get("text") or "") for c in result.get("content") or []
                        if isinstance(c, dict))[:200]
        raise Trouble(f"Shopify's catalog could not do that search: {said or 'no reason given'}.")
    return result.get("structuredContent") or {}


@dataclass
class Found:
    query: str
    country: str = ""
    products: list = field(default_factory=list)
    total: int = 0
    notes: list = field(default_factory=list)


def money(price: dict | None) -> str:
    """Minor units as a person reads them: 5999 USD -> "59.99 USD"."""
    if not isinstance(price, dict) or price.get("amount") is None:
        return ""
    try:
        amount = int(price["amount"])
    except (TypeError, ValueError):
        return ""
    cur = str(price.get("currency") or "").upper()[:3]
    whole = f"{amount // 100:,}" if amount % 100 == 0 else f"{amount / 100:,.2f}"
    return f"{whole} {cur}".strip()


def _site(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _host(name) -> str:
    """A bare hostname as Shopify says a seller's domain, or ""."""
    name = str(name or "").strip().lower()
    return name if re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+", name) \
        and len(name) <= 200 else ""


def _plain(text, most: int = 240) -> str:
    text = re.sub(r"<[^>]+>", " ", str(text or ""))
    text = " ".join(text.split())
    return text if len(text) <= most else text[: most - 1].rsplit(" ", 1)[0] + "…"


def _https(url) -> str:
    url = str(url or "").strip()
    return url if url.startswith("https://") else ""


def product_of(p: dict) -> dict | None:
    """One catalog product as the card draws it and the model reads it: its first variant that
    is in stock (else its first), the cheapest delivery estimate, and nothing that is not https."""
    if not isinstance(p, dict):
        return None
    variants = [v for v in p.get("variants") or [] if isinstance(v, dict)]
    if not variants:
        return None
    v = next((v for v in variants if (v.get("availability") or {}).get("available")), variants[0])
    media = [m for m in (v.get("media") or []) + (p.get("media") or [])
             if isinstance(m, dict) and (m.get("type") or "image") == "image" and _https(m.get("url"))]
    seller = v.get("seller") or {}
    url = _https(v.get("url"))
    shop_url = _https(seller.get("url")) or url
    options = [o for m in ((v.get("fulfillment") or {}).get("methods") or []) if isinstance(m, dict)
               for o in (m.get("options") or []) if isinstance(o, dict)]
    cheapest = min(options, key=lambda o: int((o.get("total") or {}).get("amount") or 0),
                   default=None)
    shipping = ""
    if cheapest is not None:
        cost = (cheapest.get("total") or {})
        shipping = (("free" if int(cost.get("amount") or 0) == 0 else money(cost))
                    + (f", {_plain(cheapest.get('title'), 60)}" if cheapest.get("title") else ""))
    rating = p.get("rating") or v.get("rating") or {}
    title = _plain(p.get("title"), 140) or "A product"
    variant = _plain(v.get("title"), 80)
    return {
        "title": title,
        "variant": "" if variant == title or variant.lower() == "default title" else variant,
        "image": _https(media[0].get("url")) if media else "",
        "alt": _plain(media[0].get("alt_text"), 120) if media else "",
        "price": money(v.get("price")),
        "amount": (v.get("price") or {}).get("amount"),
        "currency": str((v.get("price") or {}).get("currency") or "").upper()[:3],
        "was": money(v.get("list_price")),
        "available": bool((v.get("availability") or {}).get("available")),
        "shop": _plain(seller.get("name"), 80) or _site(shop_url),
        "site": _site(shop_url),
        #: The shop's Shopify hostname, which Shop MCP's checkout is made at (`rouh/shop_mcp.py`).
        "domain": _host(seller.get("domain")),
        "url": url,
        "checkout": _https(v.get("checkout_url")),
        "shipping": shipping,
        "shipping_amount": (cheapest.get("total") or {}).get("amount") if cheapest else None,
        "rating": (f"{float(rating['value']):.1f} of {int(rating.get('scale_max') or 5)}"
                   f" ({int(rating.get('count') or 0)})") if rating.get("value") else "",
        "about": _plain((p.get("description") or {}).get("plain")
                        or (p.get("description") or {}).get("html"), 220),
        "id": str(v.get("id") or p.get("id") or "")[:120],
    }


async def search(query: str, *, country: str = "", postal_code: str = "", currency: str = "",
                 max_price: float | None = None, shop: str = "", in_stock: bool = True,
                 limit: int = DEFAULT, client: httpx.AsyncClient | None = None) -> Found:
    """Products in Shopify's catalog matching `query`, for a buyer in `country`."""
    query = " ".join(str(query or "").split())[:200]
    if not query:
        raise Trouble("Say what to look for.")
    limit = max(1, min(int(limit or DEFAULT), MOST))
    country = (country or "").strip().upper()[:2]
    catalog: dict = {"query": query, "view": "compact", "pagination": {"limit": limit}}
    context: dict = {"language": "en"}
    filters: dict = {"available": bool(in_stock)}
    if country:
        context["address_country"] = country
        ships = {"country": country}
        if postal_code:
            ships["postal_code"] = str(postal_code)[:12]
        filters["ships_to"] = ships
    if currency:
        context["currency"] = currency.strip().upper()[:3]
    if max_price:
        filters["price"] = {"max": int(round(float(max_price) * 100))}
    if shop:
        filters["shops"] = [_site(shop if "//" in shop else "https://" + shop) or shop][:1]
    catalog["context"], catalog["filters"] = context, filters
    got = await call("search_catalog", {"catalog": catalog}, client=client)
    products = [x for x in (product_of(p) for p in got.get("products") or []) if x]
    if max_price:
        # Shopify filters on a dollar basis; a price it gives in the very currency asked for is
        # held to the limit here too, so "under 80 euro" never shows one at 90 euro.
        top, cur = int(round(float(max_price) * 100)), (currency or "").strip().upper()[:3]
        products = [x for x in products if not (cur and x["currency"] == cur
                                                 and isinstance(x["amount"], int) and x["amount"] > top)]
    # Shopify's own order, with what is in stock first: the filter does not hold every shop to it.
    products.sort(key=lambda x: not x["available"])
    notes = [_plain(m.get("content"), 200) for m in got.get("messages") or []
             if isinstance(m, dict) and m.get("content")]
    total = int((got.get("pagination") or {}).get("total_count") or len(products))
    return Found(query=query, country=country, products=products, total=total, notes=notes)


# --- the card, and the words the model reads ------------------------------------------------

def card(found: Found, who) -> dict:
    count = len(found.products)
    where = f" that ship to {found.country}" if found.country else ""
    return {
        "title": f"{found.query[:60]}",
        "description": (f"{count} product{'s' if count != 1 else ''} from Shopify shops{where}, "
                        "found in Shopify's catalog, to pick one to buy"),
        "blocks": [{"block": BLOCK, "source": "shopify", "query": found.query,
                    "country": found.country, "total": found.total,
                    "u": str(getattr(who, "user_id", "") or ""),
                    "o": str(getattr(who, "org_id", "") or ""),
                    "products": found.products}],
    }


def text(found: Found) -> str:
    """The products as the model is told them, numbered as the card numbers them."""
    lines = []
    for n, p in enumerate(found.products, 1):
        bits = [p["title"] + (f" ({p['variant']})" if p.get("variant") else ""),
                p["price"] + (f", was {p['was']}" if p.get("was") else ""),
                f"from {p['shop']} ({p['site']})",
                "in stock" if p["available"] else "out of stock"]
        if p.get("shipping"):
            bits.append(f"delivery estimate {p['shipping']}")
        if p.get("rating"):
            bits.append(f"rated {p['rating']}")
        lines.append(f"{n}. " + " - ".join(b for b in bits if b))
        if p.get("about"):
            lines.append(f"   {p['about']}")
    if found.notes:
        lines.append("Shopify noted: " + " ".join(found.notes))
    return "\n".join(lines)


def strip(blocks) -> list:
    """Blocks the model wrote, without a products block, which only this module draws: its
    checkout links are what the browser is sent to."""
    return [b for b in (blocks or [])
            if not (isinstance(b, dict) and str(b.get("block") or "").lower() == BLOCK)]


def products_on(spec: dict | None) -> dict | None:
    for b in (spec or {}).get("blocks") or []:
        if isinstance(b, dict) and b.get("block") == BLOCK:
            return b
    return None


#: The products drawn in this process, by card number, for a Rouh whose cards are not kept as
#: artifacts (`tools._keep`'s other path).
_drawn: dict[int, dict] = {}


def remember(number, block: dict) -> None:
    try:
        _drawn[int(number)] = block
    except (TypeError, ValueError):
        pass
    while len(_drawn) > 200:
        _drawn.pop(next(iter(_drawn)))


def chosen(spec: dict | None, number: int, index: int, who) -> tuple[dict | None, str]:
    """The product at `index` (from 0) on card `number`, as the server drew it, or why not."""
    block = products_on(spec) or _drawn.get(int(number))
    if block is None:
        return None, f"Card {number} is not a list of products from Shopify's catalog."
    if (str(getattr(who, "user_id", "") or ""), str(getattr(who, "org_id", "") or "")) != \
            (str(block.get("u") or ""), str(block.get("o") or "")):
        return None, f"Card {number} is not this person's."
    products = list(block.get("products") or [])
    if not 0 <= index < len(products):
        return None, f"There is no number {index + 1} on card {number}; it has {len(products)}."
    return products[index], ""


def hand_off(p: dict, number: int, index: int, quantity: int = 1, way=None) -> str:
    """What the model does next to buy `p`: through Shopify's own checkout when this Rouh may
    (`rouh/shop_checkout.py`, `way`), else the existing purchase flow, from the checkout link."""
    quantity = max(1, min(int(quantity or 1), 20))
    link = p.get("checkout") or p.get("url")
    if quantity > 1 and p.get("checkout"):
        link = re.sub(r"(/buy/\d+):\d+", rf"\1:{quantity}", link, count=1)
    each = p.get("amount")
    total = ""
    if isinstance(each, int):
        ship = p.get("shipping_amount") if isinstance(p.get("shipping_amount"), int) else 0
        total = money({"amount": each * quantity + ship, "currency": p.get("currency")})
    if not p.get("available"):
        return (f"Number {index + 1} on card {number}, {p['title']} from {p['shop']}, is out of "
                "stock in Shopify's catalog. Say so, and offer another from the card.")
    picked = (
        f"Picked: number {index + 1} on card {number}, {p['title']}"
        + (f" ({p['variant']})" if p.get("variant") else "")
        + f", {quantity} x {p['price']} from {p['shop']}, site {p['site']}"
        + (f", delivery estimate {p['shipping']}" if p.get("shipping") else "")
        + (f"; about {total} in all before taxes" if total else "") + ".\n")
    authorize = (
        "To buy it: only when the owner has asked in their own words to buy, order or pay for it, "
        f"call browser authorize_purchase with site {p['site']}, what \"{p['title'][:80]}\", amount "
        f"the total you expect{f' (about {total}, delivery estimated)' if total else ''}, its "
        "currency and their words quoted exactly. ")
    ask = ("If the owner has not said to buy it yet, say what it costs with delivery and ask "
           "whether to buy it; do not authorize or buy until they do.")
    if way is not None and getattr(way, "shop", False):
        return (picked + checkout_by_protocol(way) + "\n"
                + f"To buy it: call shop_catalog checkout with card {number}, number {index + 1}"
                + (f" and quantity {quantity}" if quantity > 1 else "")
                + ". It makes Shopify's checkout with ‹owner›'s Shop account and draws it as a card: the "
                  "exact total, the shop, the delivery and the shop's terms. Nothing is paid by it. " + ask)
    if way is not None and getattr(way, "signin", False):
        signin = ("\nThere is a quicker way too: if ‹owner› signs in with their Shop account once, Rouh can "
                  "buy it here, paid with Shop Pay, after they approve the exact total. If they want "
                  "that, call shop_catalog signin (it draws the Sign in with Shop button), else go on "
                  "below.\n")
    else:
        signin = ""
    if way is not None and getattr(way, "protocol", False):
        return (picked + checkout_by_protocol(way) + "\n" + authorize
                + f"Then call shop_catalog buy with card {number}, number {index + 1}"
                + (f" and quantity {quantity}" if quantity > 1 else "")
                + ": it makes Shopify's checkout with the owner's door address, checks the total "
                  "against what was authorized and the card's caps, and pays with the vault's card, "
                  "with no browser. Say only what its result says. " + ask)
    return (
        picked + checkout_by_protocol(way) + signin + "\n" + authorize
        + "Then browser open this checkout link, which puts "
        f"it in a cart on the shop's own checkout: {link}\n"
        "From there it is the usual purchase: fill_shipping, fill_card, the shop's required boxes, "
        "place_order, and say only what its result says. The delivery and the total on the "
        "checkout are the shop's; Shopify's figure is an estimate. " + ask)


def checkout_by_protocol(way=None) -> str:
    """How the product is paid for: through Shopify's own checkout (UCP) when this Rouh may, by
    Rouh's checkout relay or its own key (`rouh/shop_checkout.py`), else why not."""
    if way is not None and getattr(way, "shop", False):
        return ("It is bought inside Rouh through Shop (Shopify's Shop MCP) with ‹owner›'s own Shop "
                "account, paid with Shop Pay, only after ‹owner› approves the exact total.")
    if way is not None and getattr(way, "protocol", False):
        return ("It is paid through Shopify's own checkout (UCP), with no browser, by "
                + ("this Rouh's own Shopify key." if way.kind == "own" else
                   f"Rouh's checkout relay ({way.holder}), Rouh's one agent approved by Shopify."))
    why = getattr(way, "why", "") if way is not None else ""
    return (CHECKOUT_ACCESS if not why else
            f"Checking out by protocol, without a browser, is not open to this Rouh now: {why}. So "
            "the product is bought on the shop's own checkout in the live browser, as every "
            "purchase is.")


# --- the tool ---------------------------------------------------------------------------------

DESCRIPTION = (
    "Find products to buy in Shopify's catalog: hundreds of millions of products from Shopify "
    "shops, as data - title, picture, price in the owner's market, stock, the shop and a delivery "
    "estimate to the owner's country - drawn on the screen as a card of products with their "
    "pictures. Use it first whenever the owner wants to find, compare or buy a product, before "
    "browsing shop sites; browse shops in the live browser only when this finds no good match "
    "(it covers Shopify shops only).\n"
    "- search {query, max_price?, currency?, country?, shop?, limit?}: products matching query, "
    "in stock and shipping to country (by default the country of the owner's first shipping "
    "option). max_price in whole units of the currency. The card is numbered; do not read it out, "
    "say how many and what stands out.\n"
    "- choose {card, number, quantity?}: the product the owner picked off a search card, read back "
    "as the card shows it, with what to do to buy it: through Shopify's own checkout with no "
    "browser when this Rouh may, else the shop's own checkout in the live browser, both after "
    "authorize_purchase on the owner's own words. Choosing buys nothing.\n"
    "- buy {card, number, quantity?}: after authorize_purchase, pay for the product picked through "
    "Shopify's own checkout (UCP), only when choose said this Rouh may: the owner's door address, the "
    "vault's card and its caps, the total checked against the authorization.\n"
    "- signin {}: draws the Sign in with Shop button, when choose said it is offered and the owner "
    "wants to buy inside Rouh with their Shop account.\n"
    "- checkout {card, number, quantity?}: when choose said the owner is signed in with Shop: makes "
    "Shopify's checkout for the product with their Shop account and draws it (exact total, shop, "
    "delivery, Shop Pay, the shop's terms). Pays nothing.\n"
    "- pay {card}: the checkout card's number. Only after the owner approved that card's exact total in "
    "their own words and authorize_purchase was called with that exact amount: pays it with Shop Pay.")

SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["search", "choose", "buy", "signin", "checkout", "pay"]},
        "query": {"type": "string", "description": "search: what to look for, in plain words."},
        "max_price": {"type": "number", "description": "search: the most one may cost, in whole "
                                                       "units, such as 80."},
        "currency": {"type": "string", "description": "search: prices in this currency, such as EUR."},
        "country": {"type": "string", "description": "search: ships to this country, its two "
                                                     "letters; default the owner's."},
        "shop": {"type": "string", "description": "search: only this shop's site, such as "
                                                  "beanshipper.com."},
        "limit": {"type": "integer", "description": f"search: how many, default {DEFAULT}, at most "
                                                    f"{MOST}."},
        "card": {"type": "integer", "description": "choose, buy, checkout: the search card's number; "
                                                   "pay: the checkout card's number."},
        "number": {"type": "integer", "description": "choose, buy, checkout: the product's number on "
                                                     "it, from 1."},
        "quantity": {"type": "integer", "description": "choose, buy, checkout: how many, default 1."},
    },
    "required": ["action"],
}
