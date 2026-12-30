"""Buying in the live browser (`rouh/browsing.py`): the purchases the owner authorized.

The part of `Desk` that keeps each purchase for its site, follows the shop to its payment pages,
lets the checkout's own steps go, presses the button that places the order once the page has been
read and checked (`place_order`), watches what became of the payment, and tells the owner of an
order left unpaid. What a purchase is, and what a page says of one, is `rouh/purchases.py`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

from . import protected, purchases, signups, untrusted
from .browsing_errand import Errand
from .browsing_page import _REF, _named, _page_url, _settle
from .browsing_words import STOPPED, CannotBrowse, _bare, _first_line
from .checkout_fields import CARD_FIELDS, scrub_card

log = logging.getLogger("rouh.browsing")

#: What a page says when the bank wants its own approval after the order button: 3-D
#: Secure, a code sent to the phone, or the bank's app. That step is the person's.
_BANK = purchases.BANK
_BANK_URL = purchases.BANK_URL


class Buying:
    """The part of `Desk` that carries an authorized purchase to its end."""

    # --- purchases the owner authorized (`rouh/purchases.py`) -------------------

    def authorize_purchase(self, who, purchase: purchases.Purchase) -> str:
        """Keep one purchase the owner authorized, for its site, in place of any before it there;
        or why not: an order already submitted on that site and waiting to be paid, which a
        second one would order again."""
        held = self._purchases.setdefault((who.org_id, who.user_id), {})
        before = held.get(purchase.site)
        if before is not None and before.live and before.awaiting:
            return (f"an order for {before.what} was already submitted at {before.site} and "
                    "waits to be paid. Finish paying it on its payment page with fill_card and "
                    "place_order, or tell ‹owner› plainly that it is unpaid; a second one would "
                    "order it twice.")
        if before is not None and before.live and before.confirming:
            return (f"the payment for {before.what} at {before.site} was pressed and is "
                    "awaiting confirmation" + (", waiting for ‹owner›'s bank approval"
                                               if before.outcome == "bank" else "")
                    + ". A second one could pay it twice: wait for the page to confirm it, or "
                      "for ‹owner›.")
        held[purchase.site] = purchase
        return ""

    def purchase_for(self, who, site: str):
        """The live purchase the owner authorized on `site`, whatever page is open: a product
        bought through Shopify's checkout protocol has no page (`rouh/shop_checkout.py`)."""
        found = self._purchases.get((who.org_id, who.user_id), {}).get(site)
        return found if found is not None and found.live else None

    def _purchase_on(self, key: tuple[str, str], url: str):
        """The live purchase whose page this is: its shop's, or a payment page the shop sent
        the browser to."""
        site = signups.site_of(url) if url else ""
        if not site:
            return None
        held = self._purchases.get(key, {})
        found = held.get(site)
        if found is None or not found.live:
            found = next((p for p in held.values() if p.live and p.covers(site)), None)
        return found if found is not None and found.live else None

    def purchase_here(self, who):
        """The live purchase the owner authorized on the site the browser is on, or None."""
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        if errand is None or errand.page is None:
            return None
        return self._purchase_on(errand.key, _page_url(errand.page))

    def _handed(self, key: tuple[str, str]) -> None:
        """The person has the browser while an order of theirs waits to be paid."""
        for purchase in self._purchases.get(key, {}).values():
            if purchase.awaiting:
                purchase.handed = True

    def _follow(self, errand: Errand, frame) -> None:
        """A page the shop of a purchase sent the browser to, on another site, is that
        purchase's payment page (`purchases.Purchase.providers`).

        Only while Rouh drives it, only in the moments after a press on the shop's or its
        payment pages (`Purchase.follow`), and only from one of those pages: an address Rouh
        or the person opened, a page reached from anywhere else, and anything later are not.
        """
        try:
            url = frame.url or ""
        except Exception:  # noqa: BLE001 - a frame already gone
            return
        site = signups.site_of(url) if url.startswith(("http://", "https://")) else ""
        if not site:
            return
        before, errand.last_site = errand.last_site, site
        now = time.time()
        if errand.control != "rouh" or before == site or (
                site == errand.opened_site and now - errand.opened_at < 30):
            return
        for purchase in self._purchases.get(errand.key, {}).values():
            if (purchase.live and now <= purchase.follow_until and purchase.covers(before)
                    and not purchase.covers(site)):
                purchase.providers.append(site)
                purchase.follow(now)
                log.info("the browser was sent from %s to %s, the payment page of the purchase "
                         "on %s", before, site, purchase.site)

    async def _left_unpaid(self, key: tuple[str, str], purchase, why: str) -> None:
        """An order submitted at a shop and not paid: the owner told plainly, once
        (`payments.left_unpaid`), and nothing more is filled or pressed for it."""
        if purchase.told_unpaid or not purchase.awaiting:
            return
        purchase.told_unpaid = True
        purchase.expires_at = min(purchase.expires_at, time.time())
        from types import SimpleNamespace

        from . import payments

        with contextlib.suppress(Exception):
            await payments.left_unpaid(SimpleNamespace(org_id=key[0], user_id=key[1]),
                                       purchase, why)

    async def _unpaid_sweep(self, now: float) -> None:
        """Orders submitted and then left: nothing done on them for
        `purchases.UNPAID_MINUTES` while Rouh had the browser, or their authorization run out."""
        for key, held in list(self._purchases.items()):
            errand = self._errands.get(key)
            for purchase in list(held.values()):
                if not purchase.awaiting or purchase.told_unpaid:
                    continue
                if purchase.expires_at <= now:
                    await self._left_unpaid(key, purchase, "its authorization ran out first")
                elif (errand is not None and errand.control == "rouh"
                      and now - purchase.touched_at > purchases.UNPAID_MINUTES * 60):
                    await self._left_unpaid(
                        key, purchase, f"nothing was done on it for {purchases.UNPAID_MINUTES} "
                                       "minutes")

    def _touch(self, errand: Errand, *, pressing: bool = False) -> None:
        """Rouh is working on the page of a purchase: it is not left. A press there may send
        the browser on to its payment page."""
        url = _page_url(errand.page)
        site = signups.site_of(url) if url else ""
        for purchase in self._purchases.get(errand.key, {}).values():
            if purchase.live and purchase.covers(site):
                purchase.touched_at = time.time()
                if pressing:
                    purchase.follow()

    async def _checkout_step(self, errand: Errand, target, what: str, *,
                             enter: bool = False) -> str:
        """A press in the checkout of a purchase authorized by the owner's stored words, while
        nobody is watching: the checkout's own steps go (`purchases.checkout_step`)."""
        seen = await self._read(errand, target, protected.COMMIT_SCRIPT)
        if isinstance(seen, dict) and seen.get("field") and not enter:
            return ""
        why = purchases.checkout_step(seen)
        if not why:
            return ""
        log.info("the browser held back %s in an authorized checkout on %s: %s", what,
                 _bare(_page_url(errand.page)), why)
        return untrusted.ours(
            f"{STOPPED} The next step, to {what}, is refused: {why}, and that step is "
            f"{protected.GROUPS[protected.MONEY]}, which is the person's own while nobody "
            "is watching.")

    async def _page_text(self, errand: Errand) -> str:
        """What every frame of the page shows and has typed into its ordinary fields, for the
        code to read the total and the delivery address from. Never said to anybody."""
        parts = []
        for frame in list(errand.page.frames):
            try:
                parts.append(str(await asyncio.wait_for(
                    frame.evaluate(purchases.PAGE_TEXT_SCRIPT), timeout=5) or ""))
            except Exception:  # noqa: BLE001 - a frame that cannot be read adds nothing
                continue
        text = "\n".join(parts)
        if errand.card_values:
            text = scrub_card(text, errand.card_values, errand.card_last4)
        if errand.secret_values:
            text = signups.scrub(text, errand.secret_values)
        return text

    async def _seen(self, errand: Errand) -> list[tuple[str, list[str], str]]:
        """Every tab of the browser as the code reads it for what became of a payment: its
        address, the addresses of its frames after it, and what all of them show, card and
        secrets scrubbed. Never said to anybody."""
        out = []
        pages = [p for p in list(errand.context.pages) if not p.is_closed()][:8]
        if errand.page is not None and errand.page in pages:
            pages.remove(errand.page)
            pages.insert(0, errand.page)
        for page in pages:
            frames = list(page.frames)[:30]
            urls = [_page_url(page)] + [f.url for f in frames[1:] if f.url]
            parts = []
            for frame in frames:
                try:
                    parts.append(str(await asyncio.wait_for(
                        frame.evaluate(purchases.PAGE_TEXT_SCRIPT), timeout=5) or ""))
                except Exception:  # noqa: BLE001 - a frame that cannot be read adds nothing
                    continue
            text = "\n".join(parts)
            if errand.card_values:
                text = scrub_card(text, errand.card_values, errand.card_last4)
            if errand.secret_values:
                text = signups.scrub(text, errand.secret_values)
            out.append((urls[0], urls, text))
        return out

    async def _outcome(self, errand: Errand, purchase) -> tuple[str, str]:
        """What the tabs show became of the purchase's payment since its press
        (`purchases.outcome_of`): a decline on any of them first, then the bank's step,
        then a confirmation on the shop's own pages or its payment pages."""
        found: dict[str, str] = {}
        for url, urls, text in await self._seen(errand):
            kind, words = purchases.outcome_of(
                text, urls, before=purchase.before_text, before_urls=purchase.before_urls,
                ours=purchase.covers(signups.site_of(url) if url else ""))
            if kind and kind not in found:
                found[kind] = words
        for kind in ("failed", "bank", "paid"):
            if kind in found:
                return kind, found[kind]
        return "", ""

    def watch(self, who, purchase) -> None:
        """Watch a purchase whose Pay was pressed until its pages say what became of it, and
        have it written down and told (`payments.settle`)."""
        key = (who.org_id, who.user_id)
        if purchase.watching is not None and not purchase.watching.done():
            return
        purchase.watching = asyncio.create_task(self._watch(key, purchase),
                                                name=f"payment {purchase.site}")

    async def _watch(self, key: tuple[str, str], purchase) -> None:
        from types import SimpleNamespace

        from . import payments

        who = SimpleNamespace(org_id=key[0], user_id=key[1])
        try:
            while purchase.confirming:
                errand = self._errands.get(key)
                now = time.time()
                if errand is None or purchase.expires_at <= now:
                    if purchase.outcome != "bank":
                        await payments.settle(who, purchase, "unconfirmed",
                                              "the browser was closed" if errand is None
                                              else "its authorization ran out")
                    return
                kind, words = await self._outcome(errand, purchase)
                if kind in ("paid", "failed"):
                    await payments.settle(who, purchase, kind, words)
                    return
                if kind == "bank" and purchase.outcome != "bank":
                    await payments.settle(who, purchase, "bank", words)
                elif (purchase.outcome == "bank" and not purchase.reminded
                      and purchase.bank_at is not None
                      and now - purchase.bank_at >= purchases.REMIND_MINUTES * 60):
                    purchase.reminded = True
                    await payments.settle(who, purchase, "remind")
                await asyncio.sleep(purchases.WATCH_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("a payment on %s could not be watched", purchase.site)

    async def place_order(self, who, chat: str, ref: str, check) -> dict:
        """Press the button that places the order of the purchase authorized on this page,
        once `check(text)`, given what the page shows, finds nothing wrong.

        Called only by `payments.place_order`. The element must read as an order button, and
        the page is read, checked and pressed under the browser's one lock, so nothing moves
        in between. Answers {"pressed", "said", "page", "bank"}: whether it was pressed, the
        refusal when not, the page afterwards, and whether the page then asks for the
        bank's approval or a code. A press is never a payment: "outcome" and "words" are
        what the pages showed in the moments after it (`purchases.outcome_of`), "" for
        nothing yet, and the purchase keeps what they showed before it, for `watch`.
        """
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        if errand is None or errand.page is None:
            raise CannotBrowse("the browser is not open")
        if errand.control == "person":
            raise CannotBrowse("the person has the browser now")
        if chat:
            errand.chat = chat
        ref = str(ref or "").strip()
        if not _REF.match(ref):
            return {"pressed": False, "said": "place_order needs the ref of the button that "
                                              "places the order, such as e12, from the latest page."}
        async with errand.lock:
            errand.used_at = errand.rouh_used_at = time.time()
            page = errand.page
            target = page.locator(f"aria-ref={ref}")
            name = _named(errand.outline, ref) or ref
            try:
                await target.scroll_into_view_if_needed(timeout=4000)
                box = await target.bounding_box(timeout=4000)
            except Exception:
                return {"pressed": False, "said": f"There is no {ref} on the page any more. Use "
                                                  "look to read it again and take the ref from that."}
            seen = await self._read(errand, target, protected.COMMIT_SCRIPT)
            words = " ".join(str(seen.get("words") or "").split()) if isinstance(seen, dict) else ""
            if not (purchases.final_press(words) or protected.COMMIT.search(words)
                    or (isinstance(seen, dict) and seen.get("submits"))):
                return {"pressed": False,
                        "said": f"{name} does not read as the button that places the order "
                                f"(it says {words[:60]!r}). Press the checkout's other buttons "
                                "with click; place_order is for the last one only."}
            why = await check(await self._page_text(errand), await self._payment(errand))
            if why:
                return {"pressed": False, "said": why}
            # The shop may send the browser on to its payment page with this press.
            pressing = self._purchase_on(errand.key, _page_url(page))
            for purchase in self._purchases.get(errand.key, {}).values():
                if purchase.live and purchase.covers(signups.site_of(_page_url(page))):
                    purchase.touched_at = time.time()
                    purchase.follow()
            if pressing is not None:
                # What every tab shows before the press, so only what it brings counts.
                seen = await self._seen(errand)
                pressing.before_text = "\n".join(t for _u, _us, t in seen)
                pressing.before_urls = [u for _u, us, _t in seen for u in us]
            errand.mark = ({k: round(float(box[k]), 1) for k in ("x", "y", "width", "height")}
                           if box else None)
            errand.doing = f"Placing the order: {name}"
            try:
                await self._say(errand)
                await asyncio.sleep(0.35)
                try:
                    await target.click(timeout=8000)
                except Exception as exc:
                    return {"pressed": False,
                            "said": f"That could not be clicked: {_first_line(exc)}."}
                await _settle(page)
                with contextlib.suppress(Exception):
                    await page.wait_for_load_state("networkidle", timeout=5000)
                page = errand.page
                outcome, words = (await self._outcome(errand, pressing)
                                  if pressing is not None else ("", ""))
                bank = outcome == "bank"
                said = await self._report(errand)
                now_at = _page_url(page)
            finally:
                errand.doing, errand.mark = "", None
                await self._say(errand)
        log.info("the browser placed the order on %s with %s", _bare(_page_url(page)), name)
        return {"pressed": True, "said": "", "page": said, "name": name, "bank": bank,
                "outcome": outcome, "words": words,
                "site": signups.site_of(now_at) if now_at else ""}

    async def _payment(self, errand: Errand) -> dict:
        """How the page says it will be paid, from every frame (`purchases.PAYMENT_SCRIPT`):
        the options picked, whether a card field is showing, and what is typed into its
        billing address fields (`purchases.BILLED_SCRIPT`). Read by the code only."""
        fields = ", ".join(sel for kind, _words, sels in CARD_FIELDS
                           if kind in ("number", "cvc") for sel in sels)
        picked: list[str] = []
        billed: list[str] = []
        card = False
        for frame in list(errand.page.frames):
            try:
                got = await asyncio.wait_for(
                    frame.evaluate(purchases.PAYMENT_SCRIPT, fields), timeout=5) or {}
            except Exception:  # noqa: BLE001 - a frame that cannot be read adds nothing
                continue
            picked += [str(x) for x in (got.get("picked") or [])][:40]
            card = card or bool(got.get("card_fields"))
            with contextlib.suppress(Exception):
                billed.append(str(await asyncio.wait_for(
                    frame.evaluate(purchases.BILLED_SCRIPT), timeout=5) or ""))
        return {"picked": picked, "card_fields": card,
                "billed": "\n".join(x for x in billed if x)}
