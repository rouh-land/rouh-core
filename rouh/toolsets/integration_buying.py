"""What the Live browser does at a checkout or a sign-up: the vault's card, the owner's own yes to one order and the
button that places it, the delivery and billing addresses, and the person's own yes to one new account.

`BuyingTools` is one of the parts `IntegrationTools` (`integrations.py`) is made of, and so of `ToolRegistry`
(`rouh/tools.py`). It declares no tool: these are actions of the `browser` tool, declared and handed
on by `_browser` in `integration_browser.py`. What each may do, and everything it refuses, is `rouh/payments.py`,
`rouh/purchases.py`, `rouh/shipping.py` and `rouh/signups.py`; here is who may ask for it in which turn, and what is
said back. The Shop checkout in `rouh/tools.py` asks `_no_purchase_here` the same question.
"""
from __future__ import annotations

import asyncio
import logging
import time

from .. import browsing, heartbeat, mail_turn, protected, reminders, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class BuyingTools:
    """The actions of the Live browser that buy, fill in an address or make an account."""

    async def _fill_card(self, who, chat: str, args: dict) -> str:
        """The vault's card into the checkout open in the live browser (`payments.fill_card`).

        In a turn nobody watches, only in a beat on a quest, for that quest
        (`heartbeat.check` has already said so); never in anything else scheduled.
        """
        from .. import payments

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        work_id = heartbeat.current_work()
        if protected.away() and work_id is None and not self._bought_on_stored_words(who):
            return untrusted.ours("The card is filled only for the plan of a quest, in a beat "
                                  "on it, for a purchase the words stored with this scheduled "
                                  "work ask for (authorize_purchase), or when ‹owner› asks in a "
                                  "conversation. This turn is none of those.")
        return await payments.fill_card(who, self.browsing, chat, args, work_id=work_id,
                                        phone=self.telegram,
                                        public_url=getattr(self.cfg, "public_url", "") or "")

    def _bought_on_stored_words(self, who) -> bool:
        """Whether the page open is the checkout of a purchase authorized by the words stored
        with something scheduled (`rouh/purchases.py`)."""
        found = self.browsing.purchase_here(who) if self.browsing is not None else None
        return found is not None and found.source == "clockwork"

    def _no_purchase_here(self) -> str:
        """Why no purchase may be authorized or placed in this turn, or ""."""
        if mail_turn.now() is not None:
            return ("A turn about mail never buys anything: only ‹owner›'s own words in a "
                    "conversation, or stored with something scheduled, do.")
        if heartbeat.held():
            return ("A heartbeat beat never places an order itself. Queue it with heartbeat_ask "
                    "or hand the browser over.")
        return ""

    async def _authorize_purchase(self, who, chat: str, args: dict) -> str:
        """The owner's own yes to one order, checked against their words and kept by the browser
        until it is placed (`rouh/purchases.py`)."""
        from .. import purchases, quests, signups

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        why = self._no_purchase_here()
        if why:
            return untrusted.ours(f"Not authorized: {why}")
        words = " ".join(str(args.get("words") or "").split())[:1000]
        scheduled = protected.away()
        if scheduled:
            # Something scheduled, nobody watching: the owner's words are the ones stored with it
            # when they asked for it (`reminders.asked_of`), and nothing else.
            handling = reminders.HANDLING.get()
            said = list(handling.asked) if handling is not None else []
        else:
            since = time.time() - purchases.WORDS_HOURS * 3600
            said = [text for at, text in await asyncio.to_thread(signups.said_in, chat)
                    if at >= since]
        why = purchases.words_refused(words, said, scheduled=scheduled)
        if why:
            return untrusted.ours(f"Not authorized: {why}")
        site = signups.site_of(str(args.get("site") or args.get("url") or "")) or \
            self.browsing.page_site(who)
        if not site:
            return untrusted.ours("Not authorized: give the shop's site, such as berrybase.de.")
        what = " ".join(str(args.get("what") or "").split())[:300]
        if len(what) < 3:
            return untrusted.ours("Not authorized: say what is bought, in a few words.")
        try:
            amount = quests.money_of(args.get("amount"), "amount", least="0.01")
        except ValueError as exc:
            return untrusted.ours(f"Not authorized: {exc} Give the total you expect for the "
                                  "basket, delivery included.")
        currency = (str(args.get("currency") or "USD").strip().upper() or "USD")[:8]
        purchase = purchases.new(site=site, what=what, amount=amount, currency=currency,
                                 words=words, source="clockwork" if scheduled else "conversation",
                                 chat=chat)
        why = self.browsing.authorize_purchase(who, purchase)
        if why:
            return untrusted.ours(f"Not authorized: {why}")
        log.info("a purchase was authorized on %s for about %s %s, on the person's words %r",
                 site, amount, currency, words[:200])
        if scheduled and reminders.HANDLING.get() is not None:
            reminders.HANDLING.get().did.append(f"authorized a purchase: {purchase.said()}"[:300])
        from .. import shop_mcp

        shop_card = shop_mcp.drawn_at(who, site)
        if shop_card is not None:
            return untrusted.ours(
                f"Authorized: {purchase.what} on {site}, exactly {purchase.amount} {purchase.currency}, on "
                f"‹owner›'s words “{purchase.words[:200]}”. A Shop checkout is drawn for {site} on card {shop_card}: "
                f"pay it with shop_catalog pay with card {shop_card}, not in the browser.")
        return untrusted.ours(
            f"Authorized: {purchase.said()}. On {site} only, for {purchases.HOURS} hours or until "
            "the order is placed. Go through its checkout without asking again: fill_shipping, "
            "fill_card, tick its required terms, privacy and withdrawal boxes, leave optional "
            "ones as they are, and press the order button with place_order once the page shows "
            "the total and the delivery address.")

    async def _place_order(self, who, chat: str, args: dict) -> str:
        """The order button, for the purchase the owner authorized on this page
        (`payments.place_order`)."""
        from .. import payments

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        why = self._no_purchase_here()
        if why:
            return untrusted.ours(f"Nothing was pressed: {why}")
        if protected.away() and not self._bought_on_stored_words(who):
            return untrusted.ours(
                f"{browsing.STOPPED} The next step, to place the order, is refused: in something "
                "scheduled only a purchase the words stored with it ask for is placed, "
                "authorized in it with authorize_purchase.")
        return await payments.place_order(who, self.browsing, chat, args, phone=self.telegram,
                                          public_url=getattr(self.cfg, "public_url", "") or "")

    async def _fill_shipping(self, who, chat: str, args: dict) -> str:
        """One of the owner's shipping options into the delivery fields of the checkout open in the
        live browser, and, where the page asks for its billing address too, the billing entity
        of the card that will pay into that (`shipping.fill_values`, `payments.billing_values`,
        `browsing.Desk.fill_shipping`). Nothing is pressed."""
        from .. import payments, shipping, silos

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        values = await asyncio.to_thread(shipping.fill_values, who, args.get("option") or args.get("id"),
                                         silos.limit_now())
        if values is None:
            return untrusted.ours("There is no shipping option with that id. Call shipping choose first.")
        billing, no_billing = await asyncio.to_thread(payments.billing_values, who, args.get("card"), chat)
        try:
            got = await self.browsing.fill_shipping(who, chat, values, billing)
        except browsing.CannotBrowse as exc:
            return untrusted.ours(f"Nothing was filled: {exc}.")
        o = values["option"]
        said = []
        if got["billed"]:
            said.append(f"This page asks for the billing address, so it was filled from "
                        f"{billing['billed_to']}, {billing['address']}, the billing entity of the "
                        f"{billing['card']}: {', '.join(got['billed'])}.")
            if not got["apart"] and not got["no_shipping_form"] and not got["filled"]:
                said.append(f"{o['label']} is that same address, so it is delivered there too.")
        elif got["no_billing"]:
            said.append(f"This page's address form is the billing address, and {no_billing}, so "
                        "it was left empty. Ask ‹owner› for the billing address, or to put the card "
                        "under its billing entity on the Payments page, before going on; never put "
                        "the delivery address there.")
        if got["apart"]:
            said.append("The billing address is not where it is delivered, so the page's box for a "
                        "separate delivery address was ticked.")
        if got["no_shipping_form"]:
            said.append(f"The page shows only its billing address form, and no box for a separate "
                        f"delivery address was found, so {o['label']} was filled in nowhere: as it "
                        "is, the order would go to the billing address. Find the shop's own way to "
                        "give a different delivery address and fill_shipping again, or tell ‹owner› "
                        "and hand the browser over.")
        elif got["filled"]:
            said.append(f"Filled {', '.join(got['filled'])} from {o['label']}.")
        elif not got["billed"]:
            said.append(f"No delivery fields were found on this page for {o['label']}; fill them with "
                        "type, or open the delivery step first.")
        place = ""
        if o["kind"] in ("locker", "office") and not got["no_shipping_form"]:
            place = (f" Now pick the {o['company'] if not o['any'] else 'courier'} {o['kind']} "
                     + " ".join(x for x in (o["place_code"], f"\u201c{o['place_name']}\u201d" if o["place_name"]
                                            else "") if x)
                     + " in the page's own list or map yourself.")
        page = await self.browsing.act(who, chat, {"action": "look"})
        # The page as it is now, in its own box: only the sentences before it are Rouh's.
        if not isinstance(page, untrusted.Ours):
            page = untrusted.wrap(page, untrusted.SOURCES["browser"])
        return untrusted.ours(" ".join(said) + place + " Nothing was pressed: the order button is "
                                             "pressed only with place_order, for a purchase ‹owner› "
                                             "asked for, and is ‹his› otherwise. Tell ‹him› in one short "
                                             "line which option you picked and why, and who it is "
                                             "billed to.\n\n" + page)

    async def _fill_billing(self, who, chat: str, args: dict) -> str:
        """The billing entity of the card that will pay into the billing address form open in
        the live browser (`payments.billing_values`, `browsing.Desk.fill_billing`). Nothing is
        pressed."""
        from .. import payments

        if who is None:
            return untrusted.ours("There is nobody signed in on this turn.")
        billing, no_billing = await asyncio.to_thread(payments.billing_values, who, args.get("card"), chat)
        if billing is None:
            return untrusted.ours(f"Nothing was filled: {no_billing}. Ask ‹owner› for the billing "
                                  "address, or to put the card under its billing entity on the "
                                  "Payments page; never use the delivery address in its place.")
        try:
            filled = await self.browsing.fill_billing(who, chat, billing)
        except browsing.CannotBrowse as exc:
            return untrusted.ours(f"Nothing was filled: {exc}.")
        said = (f"Filled {', '.join(filled)} from {billing['billed_to']}, {billing['address']}, the "
                f"billing entity of the {billing['card']}." if filled else
                "No billing address fields were found on this page; open the shop's billing "
                "address first, such as its Change billing address.")
        page = await self.browsing.act(who, chat, {"action": "look"})
        if not isinstance(page, untrusted.Ours):
            page = untrusted.wrap(page, untrusted.SOURCES["browser"])
        return untrusted.ours(said + " Nothing was pressed.\n\n" + page)

    async def _authorize_signup(self, who, chat: str, args: dict) -> str:
        """The person's own yes to one sign-up, checked and written down (`rouh/signups.py`)."""
        from .. import signups

        try:
            grant = await asyncio.to_thread(
                signups.authorize, who, chat, service=args.get("service"),
                site=args.get("site") or args.get("url"), email=args.get("email") or "",
                words=args.get("words") or "")
        except signups.Refused as exc:
            return untrusted.ours(f"Not authorized: {exc}")
        return untrusted.ours(
            f"Authorized: {signups.described(grant)}. It lasts {signups.HOURS} hours and is "
            f"listed on the Sign-ups page ({signups.PAGE}), where they can withdraw it. Go "
            "ahead on that site without asking again, and stop at anything past the "
            "registration itself.")
