"""Buying a product picked off Shopify's catalog through Shopify's own checkout, with no browser.

Petar, 5 December 2026, in "Shopify Catalog Shopping", choosing "option 1": every person's Rouh is
its own install, while Shopify approves one agent per key and published agent profile. So Rouh, the
project, registers once with Shopify as one agent platform, and every Rouh sends the checkouts it is
asked to make through that agent: Rouh's checkout relay (`deploy/shop-relay/`), held by whoever
holds Rouh's agreement with Shopify (TwoGears EOOD now, the foundation of task 129 later; the relay's
settings, never this code). Option 2 stays a setting: a Rouh may use a Shopify key and an agent
profile of its own instead (Anatomy, Connections, Keys, "Shopify checkout with your own agent").

**Which way** (`way`): its own key and profile when the owner gave them; else the relay, when this
Rouh is born (its birth key is how the relay knows it, `rouh/birth.py`), has not been set to ask
nobody for anything (the first run's "On its own"), and the relay says checkouts are open
(``POST <relay>/v1/status``, kept ten minutes); else the shop's own checkout in the live browser, as
it always was (`shop_catalog.hand_off`), with the reason said: the relay waiting for Shopify's
approval, not reachable, or this Rouh cut off from it.

**What still applies, exactly as in the browser** (`rouh/purchases.py`, `rouh/payments.py`). Nothing
is bought without ``authorize_purchase`` on the owner's own words for that shop's site. The card is
the vault's, picked as fill_card picks it (by the chat's silo, else the default), and must have a
billing entity with an address. The delivery is the owner's first door address among their
shipping options (a locker or an office cannot be a Shopify shipping address). The checkout's total,
read from Shopify's answer and never from the model, must be in the authorized currency, within 10%
of the authorized amount, and inside the card's own caps. The charge is written before the card
leaves the vault, "confirming" from that moment, and "paid" only when Shopify says the checkout is
completed and names the order (`payments.settle`, which sends the owner's one notice); a decline is
"failed", and an answer that never came is "unconfirmed", told to the owner at once.

**The card** is opened from the vault for this one call (`payments._open_card`) and goes, inside the
relay's request or in this process for the second way, to the shop's card handler's tokenizer and
nowhere else (`rouh/ucp.py`, `tokenize`): never to a model, a log line, a tool result or a card.

**When Shopify will not let it finish** - the agent not granted complete_checkout yet, a handler that
does not take this agent's cards, the bank's own step - nothing is paid, the charge is taken off the
caps, and Rouh finishes on ``continue_url``, the shop's own checkout page with the basket and the
address already filled in, in the live browser, through the usual purchase steps.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urljoin, urlsplit

from . import site as _site
from . import ucp

log = logging.getLogger("rouh.shop_checkout")

#: Rouh's checkout relay: whoever holds Rouh's agreement with Shopify runs it here.
DEFAULT_RELAY = _site.url("/shop/")
#: The second way's settings (`rouh/service_keys.py`, "Shopify checkout with your own agent").
OWN_PROFILE, OWN_ID, OWN_SECRET = ("SHOPIFY_AGENT_PROFILE", "SHOPIFY_AGENT_CLIENT_ID",
                                   "SHOPIFY_AGENT_CLIENT_SECRET")
TIMEOUT = 45.0
#: How long the relay's word on whether checkouts are open is kept, and a failure to ask it.
STATUS_SECONDS, STATUS_FAILED_SECONDS = 600.0, 60.0


class Unavailable(Exception):
    """The protocol could not do it; `code` for code to read, words for a person, and the shop's own
    checkout page when there is one. `paid_maybe` when a payment may have gone through."""

    def __init__(self, code: str, said: str, *, continue_url: str = "", paid_maybe: bool = False):
        super().__init__(said)
        self.code, self.said, self.continue_url, self.paid_maybe = code, said, continue_url, paid_maybe


@dataclass
class Way:
    kind: str            # "shop", "own", "relay" or "browser"
    why: str = ""        # why not the protocol, for "browser"
    holder: str = ""     # whose agent pays: the relay's holder, or "your own Shopify key"
    #: Sign in with Shop is offered and this person has not signed in yet (`rouh/shop_mcp.py`).
    signin: bool = False

    @property
    def protocol(self) -> bool:
        return self.kind in ("own", "relay")

    @property
    def shop(self) -> bool:
        """Through Shop MCP, with the person's own Shop account, paid with Shop Pay."""
        return self.kind == "shop"


def relay_url() -> str:
    url = (os.environ.get("ROUH_SHOP_RELAY_URL") or "").strip() or DEFAULT_RELAY
    return url if url.endswith("/") else url + "/"


def relay_on() -> bool:
    return (os.environ.get("ROUH_SHOP_RELAY") or "").strip().lower() not in ("0", "false", "no", "off")


def own_settings() -> tuple[str, str, str]:
    return tuple(os.environ.get(n, "").strip() for n in (OWN_PROFILE, OWN_ID, OWN_SECRET))  # type: ignore[return-value]


def own_set() -> bool:
    return all(own_settings())


# --- the relay ---------------------------------------------------------------------------------------

def _identity(org: str) -> tuple[str, bytes, str]:
    """This Rouh's birth key (public, private) and its name, or Unavailable."""
    from . import birth

    me = birth.identity(str(org))
    if me is None:
        raise Unavailable("not_born", "this Rouh has no birth key yet, which is how the checkout "
                          "relay knows it")
    if me.get("dead"):
        raise Unavailable("dead_key", "this Rouh's birth key is no longer valid")
    return me["public"], me["seed"], f"{me.get('name') or ''}".strip()


def _relay_post(org: str, rest: str, body: dict, *, timeout: float = TIMEOUT) -> dict:
    """One request to the relay, signed with this Rouh's birth key; registered first if the relay
    does not know it yet. Unavailable for anything but an answer."""
    import httpx

    from . import genepool

    public, seed, name = _identity(org)
    url = urljoin(relay_url(), "v1/" + rest)
    path = urlsplit(url).path

    def send(where: str, path_: str, payload: dict):
        raw = json.dumps(payload, separators=(",", ":")).encode()
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "Rouh checkout", "X-Rouh-Key": public,
                   **genepool._sign(seed, "POST", path_, raw)}
        try:
            return httpx.post(where, content=raw, headers=headers, timeout=timeout)
        except httpx.HTTPError as exc:
            raise Unavailable("unreachable", f"Rouh's checkout relay could not be reached "
                              f"({type(exc).__name__})", paid_maybe=(rest == "complete")) from None
        finally:
            raw = b""

    r = send(url, path, body)
    if r.status_code == 404 and _said(r)[0] == "unknown_install":
        reg = urljoin(relay_url(), "v1/register")
        from .link import me as link_me

        got = send(reg, urlsplit(reg).path, {"name": name, "address": link_me.own_address(),
                                             "version": _version()})
        if got.status_code >= 400:
            code, said = _said(got)
            raise Unavailable(code or "register_refused", said or "the relay would not register "
                              "this Rouh")
        r = send(url, path, body)
    if r.status_code >= 400:
        code, said = _said(r)
        try:
            cont = str((r.json() or {}).get("continue_url") or "")
        except ValueError:
            cont = ""
        raise Unavailable(code or f"http_{r.status_code}", said or f"the relay answered "
                          f"{r.status_code}", continue_url=cont,
                          paid_maybe=(rest == "complete" and r.status_code >= 500))
    try:
        return r.json() or {}
    except ValueError:
        raise Unavailable("bad_answer", "the relay answered with something that is not an answer",
                          paid_maybe=(rest == "complete")) from None


def _said(r) -> tuple[str, str]:
    try:
        got = r.json() or {}
    except ValueError:
        return "", ""
    return str(got.get("error") or ""), " ".join(str(got.get("said") or "").split())[:300]


def _version() -> str:
    try:
        from .version import BUILD

        return str(BUILD)[:40]
    except Exception:  # noqa: BLE001 - only a label
        return ""


_status: dict = {}
_status_lock = threading.Lock()


def relay_status(org: str, *, fresh: bool = False) -> dict:
    """What the relay says of this Rouh: {"checkout": "open" | "waiting", "state", "why",
    "holder"}, kept a while; {"checkout": "unavailable", "why"} when it cannot be asked."""
    with _status_lock:
        held = _status.get(org)
        if held and not fresh and held[0] > time.time():
            return held[1]
    try:
        got = _relay_post(org, "status", {}, timeout=15.0)
        keep = STATUS_SECONDS
    except Unavailable as exc:
        got = {"checkout": "cut_off" if exc.code == "cut_off" else "unavailable", "why": exc.said,
               "code": exc.code}
        keep = STATUS_FAILED_SECONDS
    with _status_lock:
        _status[org] = (time.time() + keep, got)
    return got


def forget_status() -> None:
    with _status_lock:
        _status.clear()


def way(who) -> Way:
    """How this Rouh would pay for a product from Shopify's catalog now: through Shop MCP with the
    person's own Shop account when they signed in with Shop (`rouh/shop_mcp.py`), else as before,
    saying when Sign in with Shop is offered."""
    w = _way(who)
    if w.kind == "own" or not relay_on():
        return w
    try:
        from . import relay, shop_mcp

        if relay.chose_connected() is False:
            return w
        org = str(getattr(who, "org_id", "") or "")
        _identity(org)
        if not shop_mcp.signin_open(org)[0]:
            return w
        if shop_mcp.signed_in(who):
            return Way("shop", holder="your Shop account")
        w.signin = w.kind == "browser"
    except Exception:  # noqa: BLE001 - Sign in with Shop is an extra, never a reason to stop
        log.debug("shop: whether Sign in with Shop is offered could not be read", exc_info=True)
    return w


def _way(who) -> Way:
    if own_set():
        return Way("own", holder="your own Shopify key")
    if not relay_on():
        return Way("browser", "this Rouh is set not to use Rouh's checkout relay")
    from . import relay

    try:
        if relay.chose_connected() is False:
            return Way("browser", "this Rouh is on its own and asks no outside service for anything")
    except Exception:  # noqa: BLE001 - an unread choice is no choice
        pass
    org = str(getattr(who, "org_id", "") or "")
    try:
        _identity(org)
    except Unavailable as exc:
        return Way("browser", exc.said)
    got = relay_status(org)
    if got.get("checkout") == "open" and got.get("state", "active") == "active":
        return Way("relay", holder=str(got.get("holder") or "Rouh's checkout relay"))
    if got.get("checkout") == "cut_off":
        return Way("browser", "this Rouh is cut off from Rouh's checkout relay: " + str(got.get("why")))
    if got.get("checkout") == "waiting":
        return Way("browser", "Rouh's checkout relay is waiting for Shopify's approval to complete "
                   "checkouts")
    return Way("browser", "Rouh's checkout relay " + (str(got.get("why") or "could not be asked")))


# --- the second way: this Rouh's own key ------------------------------------------------------------

_own_agent: dict = {}


def _own() -> ucp.Agent:
    from . import shop_catalog

    profile, cid, secret = own_settings()
    held = _own_agent.get((profile, cid, secret))
    if held is None:
        template = (os.environ.get("ROUH_UCP_SHOP_ENDPOINT") or "").strip()
        held = ucp.Agent(profile, token=ucp.Token(cid, secret, shop_catalog.TOKEN_URL),
                         endpoint_for=(lambda host: template.replace("{shop}", host)) if template else None)
        _own_agent.clear()
        _own_agent[(profile, cid, secret)] = held
    return held


def _own_checkout(body: dict) -> dict:
    try:
        made = ucp.new_checkout(items=body["items"], currency=body["currency"],
                                destination=ucp.address(body["address"]), buyer=body["buyer"])
        c = _own().create(body["shop"], made)
    except ucp.Problem as exc:
        raise Unavailable(exc.code, exc.said) from None
    out = ucp.summary(c)
    return {**out, "shop": ucp.shop_host(body["shop"]),
            "can_complete": out["status"] == "ready_for_complete"}


def _own_complete(body: dict) -> dict:
    card = body.pop("card")
    try:
        done = ucp.pay(_own(), body["shop"], body["checkout"], card,
                       billing=ucp.address(body.get("billing") or {}), expected_total=body["total"],
                       currency=body["currency"], key=body["idempotency_key"],
                       identity=own_settings()[1])
    except ucp.Problem as exc:
        raise Unavailable(exc.code, exc.said, continue_url=exc.continue_url,
                          paid_maybe=exc.code in ("unreachable", "bad_answer")) from None
    finally:
        card = None
    result, said = ucp.outcome(done)
    return {**ucp.summary(done), "outcome": result, "said": said}


def _checkout(w: Way, org: str, body: dict) -> dict:
    return _own_checkout(body) if w.kind == "own" else _relay_post(org, "checkout", body)


def _complete(w: Way, org: str, body: dict) -> dict:
    try:
        return _own_complete(body) if w.kind == "own" else _relay_post(org, "complete", body)
    finally:
        body.clear()


# --- buying ----------------------------------------------------------------------------------------

def door_address(who):
    """The owner's first door address among their shipping options, as `shipping.view` has it."""
    from . import shipping, silos

    for row in shipping.option_rows(who, silos.limit_now()):
        o = shipping.view(row)
        if o["active"] and o["kind"] == "address" and o["address"].get("line1") \
                and o["address"].get("country"):
            return o
    return None


def _email(who) -> str:
    said = str(getattr(who, "email", "") or "")
    if said:
        return said
    from .models import User

    return str(User.objects.filter(pk=who.user_id).values_list("email", flat=True).first() or "")


def browser_text(p: dict, why: str, link: str = "") -> str:
    """The hand-off to the shop's own checkout in the live browser, with why."""
    return (f"Not paid through Shopify's checkout protocol: {why}. Nothing was paid. Buy it on the "
            f"shop's own checkout in the live browser instead: with the authorization already made "
            f"for {p['site']}, browser open "
            + (f"this checkout, which has the basket and the delivery address filled in already: {link}"
               if link else f"this checkout link: {p.get('checkout') or p.get('url')}")
            + " - then fill_shipping if it asks, fill_card, the shop's required boxes and "
              "place_order, and say only what its result says.")


async def buy(who, chat: str, desk, p: dict, *, quantity: int = 1) -> str:
    """Pay for product `p` (as the products card drew it) through Shopify's checkout protocol, for the
    purchase the owner authorized on its site. The words Rouh is told, whatever happens."""
    from . import payments, purchases, shipping, untrusted

    site = p.get("site") or ""
    purchase = desk.purchase_for(who, site) if desk is not None else None
    if purchase is None:
        return untrusted.ours(
            f"Not bought: no purchase ‹owner› authorized covers {site}. Only if ‹he› asked in ‹his› "
            "own words to buy it, call browser authorize_purchase with site "
            f"{site}, what, the total you expect with delivery, its currency and ‹his› words; then "
            "shop_catalog buy again.")
    if purchase.charge_id is not None or purchase.pressed_at is not None:
        return untrusted.ours(f"Not bought again: the purchase on {site} already has a payment "
                              f"(charge #{purchase.charge_id}). Say what became of it.")
    w = await asyncio.to_thread(way, who)
    if w.shop:
        return untrusted.ours("Not bought this way: ‹owner› is signed in with Shop, so it is bought with "
                              "their Shop account. Call shop_catalog checkout for it, show the total, and "
                              "pay with shop_catalog pay only after their yes to that exact total.")
    if not w.protocol:
        return untrusted.ours(browser_text(p, w.why))
    org = str(who.org_id)
    try:
        in_silos = await asyncio.to_thread(payments.silos_for, who, chat=chat)
        card_row = await asyncio.to_thread(payments.card_in_use, who, None, in_silos)
    except payments.Refused as exc:
        return untrusted.ours(f"Not bought: {exc}")
    entity = await asyncio.to_thread(payments.entity_for, who, card_row)
    named = await asyncio.to_thread(payments.card_said, who, card_row)
    if entity is None or not entity.line1:
        return untrusted.ours(f"Not bought: the {named} " + payments.NO_BILLING)
    option = await asyncio.to_thread(door_address, who)
    if option is None:
        return untrusted.ours(browser_text(p, "none of ‹owner›'s shipping options is a door "
                                              "address, and Shopify delivers only to one"))
    rec = await asyncio.to_thread(shipping.recipient, who)
    receiver = {**option["address"], "name": option["recipient_name"] or rec["name"],
                "phone": option["recipient_phone"] or rec["phone"]}
    email = await asyncio.to_thread(_email, who)
    body = {"shop": site, "currency": purchase.currency,
            "items": [{"id": p.get("id"), "quantity": max(1, min(int(quantity or 1), 20))}],
            "address": receiver,
            "buyer": {k: v for k, v in (("email", email), ("phone_number", receiver["phone"])) if v}}
    try:
        c = await asyncio.to_thread(_checkout, w, org, body)
    except Unavailable as exc:
        return untrusted.ours(browser_text(p, exc.said))
    total_minor, currency = c.get("total"), str(c.get("currency") or "")
    link = c.get("continue_url") or ""
    if c.get("status") != "ready_for_complete" or not isinstance(total_minor, int):
        return untrusted.ours(browser_text(
            p, "Shopify's checkout is not ready to pay ("
            + ("; ".join(m["content"] for m in c.get("messages") or [] if m.get("content")) or
               str(c.get("status") or "no status")) + ")", link))
    total = Decimal(total_minor) / (10 ** ucp.decimals(currency))
    if currency != purchase.currency:
        return untrusted.ours(
            f"Not bought: the shop charges {ucp.money(total_minor, currency)}, in {currency}, and the "
            f"purchase ‹owner› authorized is in {purchase.currency}. Nothing was paid. Tell ‹owner› "
            "the price in the shop's currency and ask; if ‹he› agrees, authorize_purchase again in "
            f"{currency} and buy again.")
    if not purchases.close_enough(total, purchase.amount):
        return untrusted.ours(
            f"Not bought: Shopify's checkout comes to {ucp.money(total_minor, currency)} with "
            f"delivery ({c.get('delivery') or 'delivery as the shop picked'}), not about "
            f"{purchase.amount} {purchase.currency} as authorized. Nothing was paid. Tell ‹owner› "
            "the total and ask; if ‹he› agrees, authorize_purchase again with it and buy again.")
    where = c.get("destination") or {}
    if (str(where.get("address_country") or "").upper() != option["address"]["country"].upper()
            or (where.get("postal_code") or "") != (option["address"].get("postal_code") or "")):
        return untrusted.ours("Not bought: Shopify's checkout does not deliver to ‹owner›'s address "
                              "as it was sent. Nothing was paid.")
    try:
        await asyncio.to_thread(payments.check_purchase, who, amount=total, work=None, card=card_row)
    except payments.Refused as exc:
        return untrusted.ours(f"Not bought: {exc}")
    charge = await asyncio.to_thread(_record, who, card_row, entity, purchase, option, site,
                                     total, currency)
    now = time.time()
    purchase.charge_id, purchase.last4, purchase.pressed_at = charge.id, card_row.last4, now
    purchase.touched_at, purchase.delivered_to = now, shipping.place_line(option)
    log.info("paying %s %s at %s through Shopify's checkout (%s, charge %s)", total, currency, site,
             w.kind, charge.id)
    try:
        card, _own = await payments.purchase_cards.card_for_charge(
            who, charge, card_row, entity, amount=total, currency=currency)
    except (payments.Refused, ValueError) as exc:
        await _undo(who, purchase, charge)
        return untrusted.ours(f"Not bought: no card could be made for this purchase ({exc}). "
                              "Nothing was paid, and the charge is off the caps.")
    try:
        billing = {**(card.get("address") or {}), "name": card.get("name") or receiver["name"]}
        pay = {"shop": site, "checkout": c["id"], "card": card, "total": total_minor,
               "currency": currency, "billing": billing,
               "idempotency_key": f"rouh-{org[:12]}-charge-{charge.id}"}
        card = None
        done = await asyncio.to_thread(_complete, w, org, pay)
    except Unavailable as exc:
        if exc.paid_maybe:
            await payments.settle(who, purchase, "unconfirmed",
                                  f"Shopify's checkout gave no answer ({exc.said})")
            return untrusted.ours(
                f"Pressed pay through Shopify's checkout for charge #{charge.id}, but no answer came "
                f"back ({exc.said}), so whether it was paid is not known; ‹owner› was told to check "
                "the shop's order mail or the bank. Do not buy it again.")
        await _undo(who, purchase, charge)
        return untrusted.ours(browser_text(p, exc.said, exc.continue_url or link))
    finally:
        pay = {}
    result, said = str(done.get("outcome") or ""), str(done.get("said") or "")
    if result == "paid":
        order = (done.get("order") or {}).get("id") or said
        await payments.settle(who, purchase, "paid", f"Shopify order {order}")
        return untrusted.ours(
            f"Bought and paid through Shopify's checkout ({w.holder}): {purchase.what} from "
            f"{site}, {ucp.money(total_minor, currency)} with delivery "
            f"({c.get('delivery') or 'as the shop picked'}), on the {named}, to "
            f"{shipping.place_line(option)}. Shopify's order is {order}; charge #{charge.id}. "
            "‹owner› was sent the one notice for it. Say it in a sentence; nothing else is to do.")
    if result == "declined":
        await payments.settle(who, purchase, "failed", said)
        return untrusted.ours(f"Not paid: Shopify's checkout says {said}. Charge #{charge.id} is "
                              "failed and off the caps, and ‹owner› was told. Say so plainly.")
    if result == "escalate":
        await _undo(who, purchase, charge)
        return untrusted.ours(browser_text(p, said, done.get("continue_url") or link))
    await payments.settle(who, purchase, "unconfirmed", said or "Shopify gave no clear answer")
    return untrusted.ours(f"Pressed pay through Shopify's checkout, but it did not say it was paid "
                          f"({said}); ‹owner› was told to check. Charge #{charge.id}. Do not buy it "
                          "again.")


def _record(who, card_row, entity, purchase, option, site: str, total: Decimal, currency: str):
    """The charge, written before the card leaves the vault, as pressed and awaiting the answer."""
    from . import payments, shipping

    now = time.time()
    return payments._models().CardCharge.objects.create(
        **payments._whose(who), work_id=None, merchant=site, amount=total, currency=currency,
        reason=purchase.what[:400], brand=card_row.brand, last4=card_row.last4, state="confirming",
        at=now, pressed_at=now, billed_to=payments.billed_to(entity), card_id=card_row.id,
        bought=purchase.what[:400], words=purchase.words[:1000],
        billing_address=payments.address_line(entity)[:400],
        delivered_to=shipping.place_line(option)[:400])


async def _undo(who, purchase, charge) -> None:
    """Nothing was paid: the charge off the caps, and the purchase free to finish in the browser."""
    from . import payments

    await asyncio.to_thread(payments.void_charge, who, charge.id)
    purchase.charge_id, purchase.pressed_at, purchase.last4 = None, None, ""
