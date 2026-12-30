"""Stripe: the restricted key kept sealed, the calls made with it, and the `stripe` tool's actions.

`Stripe` is the one client, whose key never leaves it. `stripe_act` makes products, prices and payment
links, each written down against the quest it is for, and reads the balance and the payments; a refund
goes to the approval queue and runs only on the owner's yes (`queue_refund`). Stripe's own events come
in at `rouh/payments_hooks.py`.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time

from . import clock, quests
from .encryption import box as _box
from .payments_limits import Refused, _models, _save, _whose, settings_of
from .payments_public import public, status_line

log = logging.getLogger("rouh.payments")

#: Where Stripe's API is; a stand-in's address in a test world (`rouh/testing/fake_stripe.py`).
STRIPE_API = os.environ.get("ROUH_STRIPE_API_BASE", "https://api.stripe.com").rstrip("/")
NO_KEY = ("No Stripe key is set. ‹owner› adds a restricted key on the Payments page in "
          "Settings, /settings/payments.")
#: Currencies Stripe counts in whole units.
ZERO_DECIMAL = frozenset({"bif", "clp", "djf", "gnf", "jpy", "kmf", "krw", "mga", "pyg", "rwf",
                          "ugx", "vnd", "vuv", "xaf", "xof", "xpf"})


# --- the key --------------------------------------------------------------------------------


def _hint(key: str) -> str:
    head = "rk_live_" if key.startswith("rk_live_") else "rk_test_" if key.startswith("rk_test_") \
        else key[:8]
    return f"{head}…{key[-4:]}"


def save_stripe_key(who, key: str) -> dict:
    key = str(key or "").strip()
    if not re.fullmatch(r"(rk|sk)_(test|live)_[A-Za-z0-9]{10,200}", key):
        raise Refused(fields={"key": "That is not a Stripe key. A restricted key starts rk_test_ "
                                     "or rk_live_."})
    if key.startswith("sk_"):
        raise Refused(fields={"key": "That is a secret key, which can do everything. Make a "
                                     "restricted key with only the permissions listed here, and "
                                     "give that instead."})
    row = settings_of(who)
    mode = "live" if "_live_" in key else "test"
    # A new key is checked again before a card is made with it (`purchase_cards.switch`); the
    # cardholders made in the other mode are not this one's.
    _save(row, stripe_sealed=_box().seal(key), stripe_hint=_hint(key),
          stripe_mode=mode, stripe_saved_at=time.time(), issuing="", issuing_said="",
          **({} if mode == row.stripe_mode else {"issuing_holders": ""}))
    log.info("a Stripe key was saved for user %s (%s)", who.user_id, row.stripe_mode)
    return public(who)


def delete_stripe_key(who) -> dict:
    row = settings_of(who)
    _save(row, stripe_sealed="", stripe_hint="", stripe_mode="", stripe_saved_at=0,
          hook_id="", hook_url="", hook_sealed="", hook_saved_at=0, issuing="", issuing_said="")
    return public(who)


# --- the calls ------------------------------------------------------------------------------


class Stripe:
    """Stripe's API with one person's restricted key, which never leaves this object."""

    def __init__(self, key: str) -> None:
        self._key = key

    async def call(self, method: str, path: str, data: dict | None = None) -> dict:
        import httpx

        flat = _form(data or {})
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.request(
                    method, f"{STRIPE_API}/v1/{path.lstrip('/')}", auth=(self._key, ""),
                    data=flat if method == "POST" else None,
                    params=flat if method == "GET" else None)
        except httpx.HTTPError as exc:
            raise Refused(f"Stripe could not be reached: {type(exc).__name__}.") from None
        try:
            body = r.json()
        except ValueError:
            body = {}
        if r.status_code >= 400:
            err = (body.get("error") or {}) if isinstance(body, dict) else {}
            said = str(err.get("message") or f"it answered {r.status_code}")
            raise Refused("Stripe said: " + said.replace(self._key, "[key]")[:400])
        return body if isinstance(body, dict) else {}


def _form(data: dict, prefix: str = "") -> dict:
    """Stripe's form encoding: metadata[work]=3, line_items[0][price]=..."""
    out = {}
    for key, value in data.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if isinstance(value, dict):
            out.update(_form(value, name))
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, dict):
                    out.update(_form(item, f"{name}[{i}]"))
                else:
                    out[f"{name}[{i}]"] = str(item)
        elif isinstance(value, bool):
            out[name] = "true" if value else "false"
        elif value is not None:
            out[name] = str(value)
    return out


def stripe_for(who) -> Stripe:
    row = settings_of(who)
    if not row.stripe_sealed:
        raise Refused(NO_KEY)
    return Stripe(_box().open_(row.stripe_sealed))


def _link(who, work, kind: str, stripe_id: str, name: str = "", url: str = "") -> None:
    _models().StripeLink.objects.create(**_whose(who), work_id=work.id if work else None,
                                        kind=kind, stripe_id=stripe_id, name=name[:200],
                                        url=url[:500], at=time.time())


def _cents(amount, currency: str) -> int:
    """The amount in the currency's smallest unit, as Stripe counts it."""
    value = quests.money_of(amount, "amount", least="0.01")
    if currency.lower() in ZERO_DECIMAL:
        return int(value.to_integral_value())
    return int((value * 100).to_integral_value())


# --- the tool -------------------------------------------------------------------------------


async def stripe_act(who, args: dict, *, work_id=None, approved: bool = False,
                     queue=None) -> str:
    """One `stripe` tool call: status, list, create_product, create_price,
    create_payment_link, payments, balance, refund."""
    action = str(args.get("action") or "status").strip().lower()
    try:
        if action == "status":
            return await asyncio.to_thread(status_line, who)
        said_work = args.get("quest") or args.get("work")
        if said_work not in (None, ""):
            work = await asyncio.to_thread(quests.find, who, said_work)
        else:
            work = (await asyncio.to_thread(quests.get, who, work_id)
                    if work_id is not None else None)
        if (said_work not in (None, "") or work_id is not None) and work is None:
            raise Refused("There is no such quest. Name it by its number.")
        if action == "list":
            return await asyncio.to_thread(_list_links, who, work)
        stripe = await asyncio.to_thread(stripe_for, who)
        meta = {"rouh_work": str(work.id)} if work else {}
        if action == "create_product":
            name = " ".join(str(args.get("name") or "").split())[:200]
            if not name:
                raise Refused("Give the product a name.")
            got = await stripe.call("POST", "products", {
                "name": name, "description": str(args.get("description") or "")[:1000] or None,
                "metadata": meta})
            await asyncio.to_thread(_link, who, work, "product", got.get("id", ""), name)
            return (f"Made the product “{name}”, {got.get('id')}"
                    + (f", for “{work.title}”" if work else "") + ".")
        if action == "create_price":
            product = str(args.get("product") or "").strip()
            if not product.startswith("prod_"):
                raise Refused("product is the product's id, prod_...")
            currency = (str(args.get("currency") or "usd").strip().lower() or "usd")[:3]
            data = {"product": product, "currency": currency,
                    "unit_amount": _cents(args.get("amount"), currency), "metadata": meta}
            if args.get("recurring") in ("month", "year", "week", "day"):
                data["recurring"] = {"interval": args["recurring"]}
            got = await stripe.call("POST", "prices", data)
            await asyncio.to_thread(_link, who, work, "price", got.get("id", ""))
            return (f"Made the price {got.get('id')}: {args.get('amount')} "
                    f"{currency.upper()} for {product}.")
        if action == "create_payment_link":
            price = str(args.get("price") or "").strip()
            if not price.startswith("price_"):
                raise Refused("price is the price's id, price_...")
            quantity = max(1, min(100, int(args.get("quantity") or 1)))
            got = await stripe.call("POST", "payment_links", {
                "line_items": [{"price": price, "quantity": quantity}], "metadata": meta})
            await asyncio.to_thread(_link, who, work, "payment_link", got.get("id", ""),
                                    url=str(got.get("url") or ""))
            return (f"Made the payment link {got.get('url')} ({got.get('id')})"
                    + (f", for “{work.title}”: what is paid through it goes in its ledger"
                       if work else "") + ".")
        if action == "balance":
            got = await stripe.call("GET", "balance")
            parts = [f"{b.get('amount', 0) / 100:.2f} {str(b.get('currency', '')).upper()}"
                     for b in got.get("available") or []]
            pend = [f"{b.get('amount', 0) / 100:.2f} {str(b.get('currency', '')).upper()}"
                    for b in got.get("pending") or []]
            return ("Stripe balance: available " + (", ".join(parts) or "nothing")
                    + "; pending " + (", ".join(pend) or "nothing") + ".")
        if action == "payments":
            got = await stripe.call("GET", "payment_intents", {"limit": 20})
            lines = []
            for p in got.get("data") or []:
                lines.append(f"{p.get('id')}: {p.get('amount', 0) / 100:.2f} "
                             f"{str(p.get('currency', '')).upper()}, {p.get('status')}, "
                             f"{clock.clock(p.get('created'))}")
            return "Recent payments:\n" + ("\n".join(lines) or "none yet.")
        if action == "refund":
            target = str(args.get("payment") or "").strip()
            if not target.startswith(("pi_", "ch_")):
                raise Refused("payment is the payment's id, pi_... or ch_...")
            if not approved:
                return await queue_refund(who, args, target, work, queue)
            data = {"payment_intent" if target.startswith("pi_") else "charge": target}
            if args.get("amount") not in (None, ""):
                data["amount"] = _cents(args.get("amount"), "usd")
            got = await stripe.call("POST", "refunds", data)
            return f"Refunded: {got.get('id')}, {got.get('status')}."
        if action in ("payout", "payouts", "transfer", "account"):
            raise Refused("Payouts, transfers and account changes are ‹owner›'s, in Stripe "
                          "itself; the key has no access to them.")
        return ("action is status, list, create_product, create_price, create_payment_link, "
                "payments, balance or refund.")
    except Refused as exc:
        return str(exc)


async def queue_refund(who, args: dict, target: str, work, queue) -> str:
    """A refund goes to the approval queue and runs only on the owner's yes."""
    if queue is None:
        return "A refund waits for ‹owner›'s yes, and there is no approval queue here."
    ident = await queue(
        tool="stripe", args={**args, "action": "refund"},
        what=f"Refund Stripe payment {target}"
             + (f" ({args.get('amount')})" if args.get("amount") else " in full"),
        to_whom="the customer who paid", why=str(args.get("why") or args.get("reason") or "")[:500]
        or "Asked for in conversation.", cost="the refunded amount", work=work)
    return (f"A refund is never made without ‹owner›'s yes: it is queued as #{ident} on the "
            "Heartbeat page, and runs exactly as asked when ‹he› says yes.")


def _list_links(who, work) -> str:
    rows = _models().StripeLink.objects.filter(**_whose(who))
    if work is not None:
        rows = rows.filter(work_id=work.id)
    rows = list(rows.order_by("-at")[:40])
    if not rows:
        return "Rouh has made nothing in Stripe yet."
    return "\n".join(f"{r.kind} {r.stripe_id}" + (f" “{r.name}”" if r.name else "")
                     + (f" {r.url}" if r.url else "") + (f" (work #{r.work_id})" if r.work_id else "")
                     for r in rows)
