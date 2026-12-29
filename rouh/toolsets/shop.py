"""The registry's `shop_catalog` tool: products found in Shopify's catalog, and the one picked checked out and paid
(`rouh/shop_catalog.py`, `rouh/shop_mcp.py`, `rouh/shop_checkout.py`).

`ShopTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_shop_tool` declares the tool through
the registry's `_own`, called in the registry's own order (`ToolRegistry._build`). Nothing is paid but for a
purchase the person authorized (`_no_purchase_here`, in `integration_buying.py`), inside the card vault's caps.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from .. import artifacts, browsing, protected, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class ShopTools:
    """The tool that finds a product in Shopify's catalog and buys the one picked."""

    def _shop_tool(self) -> None:
        """Shopify's catalog: search, choose, sign in, check out, pay."""
        # Products found in Shopify's catalog as data, drawn with their pictures, before any shop's
        # site is browsed; the one picked is bought on the shop's own checkout (`rouh/shop_catalog.py`).
        from .. import shop_catalog

        self._own(shop_catalog.TOOL_NAME, shop_catalog.DESCRIPTION, shop_catalog.SCHEMA,
                  self._shop_catalog,
                  brief="Find products to buy in Shopify's catalog, with pictures")

    async def _shop_catalog(self, args, emit):
        """Products in Shopify's catalog drawn as a card, or the one picked off it and how to buy
        it (`rouh/shop_catalog.py`)."""
        from .. import evolution, shipping, shop_catalog, switches
        from ..tenancy import Tenancy, speaker

        args = args or {}
        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        org = str(getattr(who, "org_id", "") or "") or None
        with contextlib.suppress(Exception):
            await asyncio.to_thread(switches.register, shop_catalog.SWITCH,
                                    "Shopping from Shopify's catalog", org_id=org)
        if not await asyncio.to_thread(switches.on, shop_catalog.SWITCH, org):
            return untrusted.ours(
                "Shopping from Shopify's catalog is turned off (Evolution, Mutations, Other "
                "switches). Find the product by browsing shops in the live browser instead.")
        action = str(args.get("action") or "search").strip().lower()
        if action == "signin":
            return await self._shop_signin(who, emit)
        if action == "pay":
            return await self._shop_pay(who, args)
        if action in ("choose", "buy", "checkout"):
            try:
                number, index = int(args.get("card")), int(args.get("number")) - 1
            except (TypeError, ValueError):
                return untrusted.ours("Give the search card's number and the product's number on it.")
            spec = None
            if artifacts.enabled():
                with contextlib.suppress(Exception):
                    spec = await asyncio.to_thread(artifacts.read, number)
            picked, why = shop_catalog.chosen(spec, number, index, who)
            if picked is None:
                return untrusted.ours(why)
            try:
                quantity = int(args.get("quantity") or 1)
            except (TypeError, ValueError):
                quantity = 1
            if action == "buy":
                return await self._shop_buy(who, picked, quantity)
            if action == "checkout":
                return await self._shop_checkout(who, picked, quantity, emit)
            with contextlib.suppress(Exception):
                evolution.used(shop_catalog.SWITCH, "picked", who=who, detail=picked.get("site", ""))
            from .. import shop_checkout

            way = await asyncio.to_thread(shop_checkout.way, who)
            return untrusted.ours(shop_catalog.hand_off(picked, number, index, quantity, way))
        if action != "search":
            return untrusted.ours("The action is search, choose, signin, checkout, pay or buy.")
        country = str(args.get("country") or "").strip()
        postal = ""
        if not country and who is not None:
            with contextlib.suppress(Exception):
                rows = await asyncio.to_thread(shipping.option_rows, who)
                first = next((r for r in rows if getattr(r, "active", True)
                              and getattr(r, "country", "")), None)
                if first is not None:
                    country, postal = first.country, getattr(first, "postal_code", "") or ""
        try:
            limit = int(args.get("limit") or shop_catalog.DEFAULT)
        except (TypeError, ValueError):
            limit = shop_catalog.DEFAULT
        try:
            top = float(args["max_price"]) if args.get("max_price") not in (None, "") else None
        except (TypeError, ValueError):
            top = None
        try:
            found = await shop_catalog.search(
                str(args.get("query") or ""), country=country, postal_code=postal,
                currency=str(args.get("currency") or ""), max_price=top,
                shop=str(args.get("shop") or ""), limit=limit)
        except shop_catalog.Trouble as exc:
            return untrusted.ours(f"{exc} Nothing was drawn. Browse shops in the live browser "
                                  "instead if the owner wants it found now.")
        if not found.products:
            where = f" that ships to {found.country}" if found.country else ""
            return untrusted.ours(
                f"Shopify's catalog has nothing in stock for \"{found.query}\"{where}. Nothing was "
                "drawn. Try other words, or browse shops in the live browser: the catalog holds "
                "Shopify shops only.")
        card_id, spec = await asyncio.to_thread(self._keep, shop_catalog.card(found, who))
        shop_catalog.remember(card_id, shop_catalog.products_on(spec) or {})
        await emit({"type": "ui", "spec": spec})
        with contextlib.suppress(Exception):
            evolution.used(shop_catalog.SWITCH, "searched", who=who, detail=found.query[:80])
        count = len(found.products)
        return untrusted.ours(
            f"Card {card_id} shows {count} product{'s' if count != 1 else ''} from Shopify's "
            f"catalog for \"{found.query}\"" + (f", shipping to {found.country}" if found.country
                                                else "")
            + f" (about {found.total} match in all), each with its picture, price, shop and "
            "delivery estimate, numbered as below. Do not read the list out: say how many there "
            "are and what stands out (price range, the best rated, free delivery), and ask which one "
            "unless the owner already said. When they pick one, call shop_catalog choose with card "
            f"{card_id} and its number. If none fits, browse shops in the live browser.\n"
            + untrusted.wrap(shop_catalog.text(found), untrusted.SOURCES["shop_catalog"]))

    async def _shop_signin(self, who, emit) -> str:
        """The Sign in with Shop button, as a card, when Rouh's relay offers it (`rouh/shop_mcp.py`)."""
        from .. import shop_checkout, shop_mcp

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        way = await asyncio.to_thread(shop_checkout.way, who)
        if way.shop:
            return untrusted.ours("‹owner› is already signed in with Shop. Make the checkout with "
                                  "shop_catalog checkout.")
        if not way.signin:
            return untrusted.ours(
                "Sign in with Shop is not offered now"
                + (f": {way.why}" if way.why else "") + ". Buy on the shop's own checkout in the live "
                "browser, as shop_catalog choose says.")
        chat = self.memory.answering_chat() or ""
        from urllib.parse import urlencode

        href = shop_mcp.START + ("?" + urlencode({"chat": chat}) if chat else "")
        card_id, spec = await asyncio.to_thread(self._keep, {
            "title": "Sign in with Shop",
            "description": "Connect your Shop account so Rouh can buy from Shopify shops here, paid with Shop Pay",
            "blocks": [{"block": "text", "text": (
                "Sign in once with your Shop account. Then Rouh can make a Shopify checkout here and pay "
                "it with Shop Pay, each time only after you approve its exact total. Rouh never sees "
                f"your card.\n\n**[Sign in with Shop]({href})**")}]})
        await emit({"type": "ui", "spec": spec})
        return untrusted.ours(
            f"Card {card_id} has the Sign in with Shop button. Say in a sentence that ‹owner› presses it "
            "and signs in with their Shop account on Shop's own page, then comes back here and says to "
            "carry on; do not read the card out. Once they are back, call shop_catalog checkout for the "
            "product they picked.")

    async def _shop_checkout(self, who, picked: dict, quantity: int, emit) -> str:
        """Shopify's checkout for the product picked, made with the person's Shop account through
        Shop MCP and drawn for them to approve; nothing is paid (`rouh/shop_mcp.py`)."""
        from .. import evolution, shipping, shop_catalog, shop_checkout, shop_mcp

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        if not picked.get("available"):
            return untrusted.ours(f"No checkout: {picked.get('title')} is out of stock in Shopify's catalog.")
        way = await asyncio.to_thread(shop_checkout.way, who)
        if not way.shop:
            if way.signin:
                return untrusted.ours("‹owner› has not signed in with Shop yet. If they want to buy "
                                      "inside Rouh, call shop_catalog signin; else follow shop_catalog choose.")
            return untrusted.ours("Checking out with Shop is not open to this Rouh now"
                                  + (f": {way.why}" if way.why else "") + ". Follow shop_catalog choose.")
        p = dict(picked)
        with contextlib.suppress(Exception):
            rows = await asyncio.to_thread(shipping.option_rows, who)
            first = next((r for r in rows if getattr(r, "active", True) and getattr(r, "country", "")), None)
            if first is not None:
                p["country"] = str(first.country or "").upper()[:2]
        try:
            doc = await asyncio.to_thread(shop_mcp.prepare, who, p, quantity)
        except shop_mcp.NotSignedIn as exc:
            return untrusted.ours(f"No checkout: {exc.said} Call shop_catalog signin.")
        except shop_mcp.ShopError as exc:
            return untrusted.ours(f"No checkout: Shop could not make it ({exc.said}). Nothing was paid. Buy it "
                                  "on the shop's own checkout in the live browser instead, after "
                                  "authorize_purchase on ‹owner›'s own words, from this link: "
                                  f"{exc.continue_url or picked.get('checkout') or picked.get('url')}")
        total, currency = shop_mcp.total_of(doc), str(doc.get("currency") or "")
        blocks = shop_mcp.card_blocks(doc, p, quantity)
        card_id, spec = await asyncio.to_thread(self._keep, {
            "title": f"Checkout at {picked.get('shop')}"[:80],
            "description": f"{quantity} x {picked.get('title')}, for you to approve before anything is paid"[:200],
            "blocks": blocks})
        await emit({"type": "ui", "spec": spec})
        with contextlib.suppress(Exception):
            evolution.used(shop_catalog.SWITCH, "checkout", who=who, detail=picked.get("site", ""))
        cont = str(doc.get("continue_url") or "")
        if doc.get("status") != "ready_for_complete" or not isinstance(total, int) \
                or shop_mcp.instrument_of(doc) is None:
            words = shop_mcp._words(doc) or str(doc.get("status") or "")
            return untrusted.ours(
                f"Card {card_id} shows Shopify's checkout, but it cannot be paid here ({words}). Nothing was "
                "paid. Say what the shop needs in a sentence, and that ‹owner› can finish it on the shop's own "
                "checkout page: if they want, after authorize_purchase on their own words, browser open "
                f"{cont or picked.get('checkout') or picked.get('url')} and buy it there the usual way.")
        option, place = shop_mcp.delivery_of(doc)
        shop_mcp.keep(card_id, shop_mcp.Drawn(
            user_id=str(who.user_id), org_id=str(who.org_id), shop=str(doc.get("_shop") or ""),
            site=str(picked.get("site") or ""), checkout_id=str(doc.get("id") or ""), total=total,
            currency=currency, what=f"{quantity} x {picked.get('title')}"[:300],
            instrument=shop_mcp.instrument_of(doc), continue_url=cont))
        amount = shop_mcp.as_decimal(total, currency)
        return untrusted.ours(
            f"Card {card_id} shows Shopify's checkout at {picked.get('shop')} ({picked.get('site')}): "
            f"{quantity} x {picked.get('title')}, {shop_mcp.money(total, currency)} in all, delivery "
            f"{option or 'as the shop says'}" + (f" to {place}" if place else "")
            + f", paid with {shop_mcp.instrument_said(shop_mcp.instrument_of(doc))}. Nothing is paid yet.\n"
            "Say the exact total, the shop and the delivery in a sentence, point to the shop's terms on the "
            "card, and ask whether to pay exactly that. Only when ‹owner› says yes to it in their own words: "
            f"call browser authorize_purchase with site {picked.get('site')}, what \"{str(picked.get('title'))[:80]}\", "
            f"amount {amount}, currency {currency} and their words quoted exactly; then shop_catalog pay with "
            f"card {card_id}. Do not open the browser for it.")

    async def _shop_pay(self, who, args: dict) -> str:
        """Pay a checkout drawn by shop_catalog checkout, with Shop Pay, once the person approved its exact
        total after it was shown, inside the card vault's caps (`rouh/shop_mcp.py`)."""
        from decimal import Decimal

        from .. import evolution, payments, shop_catalog, shop_mcp

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        why = self._no_purchase_here()
        if why:
            return untrusted.ours(f"Not paid: {why}")
        d = shop_mcp.drawn(args.get("card"), who)
        if d is None:
            return untrusted.ours("Not paid: that is not a checkout card of ‹owner›'s that Rouh drew (or Rouh "
                                  "restarted since). Make the checkout again with shop_catalog checkout.")
        if d.paid:
            return untrusted.ours("Not paid again: this checkout was already paid. Say what became of it.")
        if time.time() - d.shown_at > shop_mcp.CHECKOUT_LIFE:
            return untrusted.ours("Not paid: this checkout card is too old. Make it again with shop_catalog "
                                  "checkout and ask ‹owner› about its total.")
        purchase = self.browsing.purchase_for(who, d.site) if self.browsing is not None else None
        exact = shop_mcp.as_decimal(d.total, d.currency)
        if purchase is None or purchase.at < d.shown_at:
            return untrusted.ours(
                f"Not paid: ‹owner› has not approved this checkout's total since it was shown. Ask whether to "
                f"pay exactly {shop_mcp.money(d.total, d.currency)} at {d.site}; only on their yes, "
                f"authorize_purchase with site {d.site}, amount {exact}, currency {d.currency} and their "
                "words, then pay again.")
        if protected.away() and purchase.source != "clockwork":
            return untrusted.ours(f"{browsing.STOPPED} Paying is refused in something scheduled unless the "
                                  "words stored with it asked for this purchase.")
        if purchase.charge_id is not None or purchase.pressed_at is not None:
            return untrusted.ours(f"Not paid again: the purchase on {d.site} already has a payment "
                                  f"(charge #{purchase.charge_id}). Say what became of it.")
        if purchase.currency != d.currency or Decimal(purchase.amount) != exact:
            return untrusted.ours(
                f"Not paid: ‹owner› approved {purchase.amount} {purchase.currency}, and the checkout is exactly "
                f"{shop_mcp.money(d.total, d.currency)}. Only that exact total can be paid: ask again, and on "
                f"their yes authorize_purchase with amount {exact} {d.currency}.")
        inst_last4 = shop_mcp.last4_of(d.instrument)
        try:
            in_silos = await asyncio.to_thread(payments.silos_for, who, chat=self.memory.answering_chat())
            card_row = None
            if inst_last4:
                with contextlib.suppress(payments.Refused):
                    card_row = await asyncio.to_thread(payments.card_in_use, who, inst_last4, in_silos)
            if card_row is None:
                card_row = await asyncio.to_thread(payments.card_in_use, who, None, in_silos)
            await asyncio.to_thread(payments.check_purchase, who, amount=exact, work=None, card=card_row)
        except payments.Refused as exc:
            return untrusted.ours(f"Not paid: {exc} Rouh pays with Shop Pay only inside the caps of a card in "
                                  "‹owner›'s card vault (the one Shop Pay uses, by its last four digits, else "
                                  "the one this chat pays with).")
        charge = await asyncio.to_thread(self._shop_charge, who, card_row, purchase, d, exact)
        now = time.time()
        purchase.charge_id, purchase.last4, purchase.pressed_at = charge.id, card_row.last4, now
        purchase.touched_at = now
        d.paid = True
        log.info("paying %s %s at %s with Shop Pay through Shop MCP (charge %s)", exact, d.currency, d.site,
                 charge.id)
        try:
            done = await asyncio.to_thread(shop_mcp.complete, who, d)
        except shop_mcp.ShopError as exc:
            if exc.unknown:
                await payments.settle(who, purchase, "unconfirmed", f"Shop gave no answer ({exc.said})")
                return untrusted.ours(
                    f"Pressed pay with Shop Pay for charge #{charge.id}, but no answer came back ({exc.said}), "
                    "so whether it was paid is not known; ‹owner› was told to check Shop or the shop's order "
                    "mail. Do not buy it again.")
            await asyncio.to_thread(payments.void_charge, who, charge.id)
            purchase.charge_id, purchase.pressed_at, purchase.last4 = None, None, ""
            d.paid = False
            link = exc.continue_url or d.continue_url
            return untrusted.ours(
                f"Not paid: {exc.said} Nothing was paid and it is off the caps. "
                + (f"‹owner› can finish it on the shop's own checkout page: browser open {link} and buy it "
                   "there the usual way (the authorization already made covers it)." if link else
                   "Say so plainly."))
        result, said = shop_mcp.outcome(done)
        if result == "paid":
            await payments.settle(who, purchase, "paid", f"Shop order {said}")
            with contextlib.suppress(Exception):
                evolution.used(shop_catalog.SWITCH, "bought", who=who, detail=d.site)
            return untrusted.ours(
                f"Bought and paid with Shop Pay: {d.what} from {d.site}, {shop_mcp.money(d.total, d.currency)}. "
                f"Shop's order is {said}; charge #{charge.id}. ‹owner› was sent the one notice for it. Say it "
                "in a sentence; nothing else is to do.")
        if result == "escalate":
            await asyncio.to_thread(payments.void_charge, who, charge.id)
            purchase.charge_id, purchase.pressed_at, purchase.last4 = None, None, ""
            link = str(done.get("continue_url") or d.continue_url)
            return untrusted.ours(
                f"Not paid: Shop wants the shop's own checkout page for this one ({said}). Nothing was paid and "
                "it is off the caps. With the authorization already made, browser open this checkout, which has "
                f"the basket filled in: {link} - then buy it there the usual way, and say only what its result says.")
        if result == "pending":
            await payments.settle(who, purchase, "unconfirmed", said)
            return untrusted.ours(f"Pressed pay with Shop Pay; Shop says the payment is still being made ({said}). "
                                  f"Charge #{charge.id}. ‹owner› was told to check. Do not buy it again.")
        await payments.settle(who, purchase, "failed", said)
        return untrusted.ours(f"Not paid: Shop says {said}. Charge #{charge.id} is failed and off the caps, "
                              "and ‹owner› was told. Say so plainly.")

    def _shop_charge(self, who, card_row, purchase, d, amount):
        """The charge for a Shop Pay payment, written before it is sent, so the vault's caps count it."""
        from .. import payments

        now = time.time()
        entity = payments.entity_for(who, card_row)
        return payments._models().CardCharge.objects.create(
            **payments._whose(who), work_id=None, merchant=d.site, amount=amount, currency=d.currency,
            reason=purchase.what[:400], brand=card_row.brand, last4=card_row.last4, state="confirming",
            at=now, pressed_at=now, billed_to=payments.billed_to(entity) if entity is not None else "",
            card_id=card_row.id, bought=d.what[:400], words=purchase.words[:1000],
            billing_address=payments.address_line(entity)[:400] if entity is not None else "",
            delivered_to="")

    async def _shop_buy(self, who, picked: dict, quantity: int) -> str:
        """The product picked, paid for through Shopify's own checkout for the purchase the owner
        authorized on its site (`rouh/shop_checkout.py`), under the same rules as place_order."""
        from .. import evolution, shop_catalog, shop_checkout

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        why = self._no_purchase_here()
        if why:
            return untrusted.ours(f"Not bought: {why}")
        if not picked.get("available"):
            return untrusted.ours(f"Not bought: {picked.get('title')} is out of stock in Shopify's "
                                  "catalog.")
        found = self.browsing.purchase_for(who, picked.get("site") or "") \
            if self.browsing is not None else None
        if protected.away() and (found is None or found.source != "clockwork"):
            return untrusted.ours(
                f"{browsing.STOPPED} The next step, to pay, is refused: in something scheduled only "
                "a purchase the words stored with it ask for is paid, authorized in it with "
                "authorize_purchase.")
        said = await shop_checkout.buy(who, self.memory.answering_chat(), self.browsing, picked,
                                       quantity=quantity)
        if "Bought and paid" in said:
            with contextlib.suppress(Exception):
                evolution.used(shop_catalog.SWITCH, "bought", who=who, detail=picked.get("site", ""))
        return said
