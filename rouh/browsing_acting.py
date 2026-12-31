"""Rouh's side of the live browser (`rouh/browsing.py`): one `browser` tool call at a time.

The part of `Desk` that opens, reads, clicks, types, picks and presses, and says the page back;
that holds a press which is the person's to make, by what stands on the page (`_guard`, `_held`)
and by the sign-up they authorized (`_signup_step`); and that hands the browser over.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
from urllib.parse import urlsplit

from . import protected, purchases, rouhlinks, signups, untrusted
from .browsing_errand import Errand
from .browsing_gatekeeper import _not_reached
from .browsing_page import (_KEYS, _REF, SECRET_KINDS, _field_kind, _named, _page_url, _settle,
                            _shown_url)
from .browsing_words import (_OWN_REFUSED, STOPPED, CannotBrowse, _address, _bare, _first_line,
                             _masked, _short)
from .checkout_fields import scrub_card

log = logging.getLogger("rouh.browsing")

#: How much of a page's outline goes back to the model. A long page is cut
#: here rather than filling the window.
OUTLINE_CHARS = 24000

#: What the model may ask for, and nothing else.
ACTIONS = ("open", "look", "click", "type", "select", "press", "back",
           "hand_over", "close", "fill_password", "upload")


class Acting:
    """The part of `Desk` Rouh drives, and what it holds back from pressing."""

    # --- Rouh's side -------------------------------------------------------

    async def act(self, who, chat: str, args: dict, *, picked=None) -> str:
        """One `browser` tool call. Returns the page, boxed as somebody
        else's words, or a sentence of Rouh's own (`untrusted.ours`).

        `picked` is what an upload puts into the page, already judged Rouh's own
        (`rouh/browser_files.py`); nothing else is ever uploaded."""
        if picked is not None:
            args = {**(args or {}), "_picked": picked}
        if who is None:
            return untrusted.ours(
                "There is nobody signed in on this turn, so there is no browser to use.")
        action = str(args.get("action") or "").strip().lower()
        if action not in ACTIONS:
            return untrusted.ours(
                f"There is no browser action called {action!r}. It is one of: "
                + ", ".join(ACTIONS) + ".")
        key = (who.org_id, who.user_id)
        errand = self._errands.get(key)
        if action == "close":
            if errand is None:
                return untrusted.ours("The browser was not open.")
            await self.close(key)
            return untrusted.ours("The browser is closed. The logins in it are kept "
                                  "for next time.")
        if errand is None:
            if action != "open":
                return untrusted.ours("The browser is not open. Use open with an "
                                      "address first.")
            stopped = self._stopped.pop(key, 0.0)
            if time.time() - stopped < 60:
                return untrusted.ours(
                    "The person pressed Stop on the browser a moment ago. Do not open "
                    "it again unless they have asked you to since then; if they have, "
                    "call open again.")
            try:
                errand = await self._open(who, chat)
            except CannotBrowse as exc:
                return untrusted.ours(f"The browser cannot be used here: {exc}.")
            fresh = True
        else:
            # A browser Rouh has not touched for a couple of minutes is a new
            # errand, and is shown to the person the way a new browser is.
            fresh = time.time() - errand.rouh_used_at > 120
        if chat:
            errand.chat = chat
        if errand.control == "person":
            return untrusted.ours(
                "The person has the browser now"
                + (f", for what you asked: {errand.why}" if errand.why else "")
                + ". Do not use it until they hand it back: end your turn, and you "
                  "will be told when they do.")
        async with errand.lock:
            errand.used_at = errand.rouh_used_at = time.time()
            self._touch(errand, pressing=action in ("click", "press", "select", "upload")
                        or (action == "type" and bool(args.get("submit"))))
            try:
                return await self._do(errand, action, args, fresh)
            finally:
                errand.doing, errand.mark = "", None
                if self._errands.get(key) is errand:
                    self._touch(errand)
                    await self._say(errand)

    async def _do(self, errand: Errand, action: str, args: dict, fresh: bool) -> str:
        page = errand.page
        if action == "open":
            url = _address(str(args.get("url") or ""))
            if not url:
                return untrusted.ours("That is not a web address. Give one starting "
                                      "with https:// or a site's name, such as "
                                      "booking.com.")
            if rouhlinks.own(url, self.cfg):
                return untrusted.ours(_OWN_REFUSED.format(url=url))
            errand.doing = f"Opening {_short(url)}"
            errand.tried = url
            errand.opened_site, errand.opened_at = signups.site_of(url), time.time()
            await self._say(errand, show=fresh)
            since = time.time()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception as exc:
                why = _not_reached(self.gate, (urlsplit(url).hostname or "").lower(), since, exc)
                if why:
                    return untrusted.ours(why[:1].upper() + why[1:] + ".")
                return untrusted.ours(f"The page would not load: {_first_line(exc)}.")
            await _settle(page)
            return await self._report(errand)
        if action == "look":
            if fresh:
                await self._say(errand, show=True)
            return await self._report(errand)
        if action == "back":
            errand.doing = "Going back"
            await self._say(errand)
            await self._back(errand)
            await _settle(errand.page)
            return await self._report(errand)
        if action == "press":
            key = str(args.get("key") or "").strip()
            if key not in _KEYS and not re.fullmatch(r"\S", key):
                return untrusted.ours(
                    "Press takes one key: " + ", ".join(sorted(_KEYS))
                    + ", or a single character.")
            if key in ("Enter", "Space", " "):
                # Enter sends the form its field is in, and Space presses the
                # button that has the focus: the commitment, from the keyboard.
                held = await self._held(errand, None, f"press {key} there",
                                        enter=key == "Enter")
                if held:
                    return held
            errand.doing = f"Pressing {key}"
            await self._say(errand)
            await page.keyboard.press("Shift+Tab" if key == "Shift+Tab" else key)
            await _settle(page)
            return await self._report(errand)
        if action == "hand_over":
            why = " ".join(str(args.get("why") or "").split())[:300]
            already = errand.control == "person"
            errand.control, errand.asked, errand.why = "person", True, why
            errand.clicks = errand.typed = 0
            self._handed(errand.key)
            await self._say(errand, show=True)
            if not already:
                await self._phone_step(errand, why)
            return untrusted.ours(
                "The browser is the person's now, and their screen shows it with your "
                "reason. End your turn: tell them in one short sentence what to do in "
                "it and to press Hand back when they are done. Do not use the browser "
                "until then; you will be told when they hand it back.")
        # What is left acts on one element, named by its ref.
        ref = str(args.get("ref") or "").strip()
        if not _REF.match(ref):
            return untrusted.ours(
                "That needs the ref of the thing on the page, such as e12, from the "
                "last page you were given. Use look to read the page again.")
        target = page.locator(f"aria-ref={ref}")
        name = _named(errand.outline, ref)
        try:
            await target.scroll_into_view_if_needed(timeout=4000)
            box = await target.bounding_box(timeout=4000)
        except Exception:
            return untrusted.ours(
                f"There is no {ref} on the page any more. Use look to read it again "
                "and take the ref from that.")
        errand.mark = ({k: round(float(box[k]), 1) for k in ("x", "y", "width", "height")}
                       if box else None)
        if action == "click":
            held = (await self._guard(errand, target, name or ref)
                    or await self._held(errand, target, f"press {name or ref}"))
            if held:
                return held
            errand.doing = f"Clicking {name}" if name else "Clicking"
            await self._say(errand)
            await asyncio.sleep(0.35)          # long enough to see the ring
            try:
                await target.click(timeout=8000)
            except Exception as exc:
                return untrusted.ours(f"That could not be clicked: {_first_line(exc)}.")
            await _settle(page)
            return await self._report(errand)
        if action == "select":
            option = str(args.get("text") or args.get("option") or "").strip()
            if not option:
                return untrusted.ours("Select needs text: the words of the option to pick.")
            errand.doing = f"Picking {json.dumps(option)}" + (f" in {name}" if name else "")
            await self._say(errand)
            try:
                await target.select_option(label=option, timeout=8000)
            except Exception:
                try:
                    await target.select_option(value=option, timeout=4000)
                except Exception as exc:
                    return untrusted.ours(
                        f"That option could not be picked: {_first_line(exc)}.")
            await _settle(page)
            return await self._report(errand)
        if action == "fill_password":
            return await self._fill_password(errand, target, name or ref)
        if action == "upload":
            return await self._upload(errand, target, name or ref, args)
        # type
        text = str(args.get("text") if args.get("text") is not None else "")
        kind = await _field_kind(target)
        grant = await self._grant(errand) if kind in ("password", "email") else None
        if kind in SECRET_KINDS:
            if kind == "password" and grant is not None:
                return untrusted.ours(
                    "That field is the new account's password, and you never type it. Use "
                    "fill_password with this ref: it fills in the password sealed for this "
                    "sign-up, the one the person set or gave for it, without you passing it.")
            return untrusted.ours(
                "That field is for a password, a code or a card, and you never type "
                "those. Hand the browser over to the person with hand_over and say "
                "what is left for them to fill in.")
        if kind == "email" and grant is not None and grant.email and "@" in text \
                and "".join(text.split()).lower() != grant.email:
            return untrusted.ours(
                f"The sign-up the person authorized on {grant.site} is for {grant.email}, "
                "and only that account. Type that address, or ask them.")
        if args.get("submit"):
            held = await self._held(errand, target, f"press Enter in {name or ref}",
                                    enter=True)
            if held:
                return held
        errand.doing = "Typing" + (f" into {name}" if name else "")
        await self._say(errand)
        try:
            await target.fill(text, timeout=8000)
        except Exception:
            try:
                await target.click(timeout=4000)
                await page.keyboard.press("Control+A")
                await page.keyboard.type(text)
            except Exception as exc:
                return untrusted.ours(f"That could not be typed into: {_first_line(exc)}.")
        if args.get("submit"):
            await target.press("Enter")
        await _settle(page)
        return await self._report(errand)

    async def _grant(self, errand: Errand):
        """The sign-up the person authorized that covers the page open now, or None.

        Asked of the database each time, so one withdrawn on the Sign-ups page stops
        at the next press. Anything that goes wrong asking is no sign-up at all.
        """
        url = _page_url(errand.page)
        if not url:
            return None
        try:
            return await asyncio.to_thread(signups.grant_here, errand.user_id,
                                           errand.org_id, url)
        except Exception:  # noqa: BLE001 - no grant is the safe answer
            log.warning("the sign-ups could not be read", exc_info=True)
            return None

    async def _held(self, errand: Errand, target, what: str, *, enter: bool = False) -> str:
        """The refusal for a press that is the person's, or "" when it may go.

        On a site with a sign-up the person authorized, every press is judged by
        what that sign-up covers (`_signup_step`), with nobody watching or not.
        Anywhere else, only a turn nobody is watching is held to the person's
        steps (`_commitment`), as it always was.
        """
        url = _page_url(errand.page)
        if (target is None or enter) and errand.card_site and signups.covers(errand.card_site, url):
            # On a checkout with the card in it, a key that sends the form could be the
            # order itself, which is pressed only with place_order.
            seen = await self._read(errand, target, protected.COMMIT_SCRIPT)
            why = protected.commit_step(seen, enter=enter)
            if why:
                return untrusted.ours(
                    f"The next step, to {what}, is refused: {why}, on a checkout with the card "
                    "in it, where it could place the order. Press the page's own buttons with "
                    "click, and the button that places the order only with place_order.")
        if protected.away() and self._purchase_on(errand.key, url) is not None:
            return await self._checkout_step(errand, target, what, enter=enter)
        grant = await self._grant(errand)
        if grant is not None:
            return await self._signup_step(errand, grant, target, what, enter=enter)
        if protected.away():
            return await self._commitment(errand, target, what, enter=enter)
        return ""

    @staticmethod
    async def _read(errand: Errand, target, script: str):
        """What `script` says of the element about to be pressed (or the one with the focus),
        or None when it could not be read."""
        try:
            if target is None:
                return await errand.page.evaluate(f"({script})(document.activeElement)")
            return await target.evaluate(script, timeout=4000)
        except Exception:
            return None

    async def _guard(self, errand: Errand, target, thing: str) -> str:
        """The refusal for a click that is never Rouh's to make as a click, or "".

        Watched or not, on every site: an optional tick box - a newsletter, marketing,
        offers, making an account, saving the card - is never ticked (unticking is fine),
        and the button that places an order is pressed only with place_order, whose checks
        are the point (`rouh/purchases.py`). A shop's required terms, privacy and
        withdrawal boxes are ticked like anything else.
        """
        box = await self._read(errand, target, purchases.BOX_SCRIPT)
        if isinstance(box, dict) and box.get("box"):
            if box.get("checked"):
                return ""
            kind = purchases.box_kind(box.get("label") or "")
            if kind == "optional" or (kind == "account" and await self._grant(errand) is None):
                log.info("the browser left an optional box unticked on %s",
                         _bare(_page_url(errand.page)))
                return untrusted.ours(
                    f"Not ticked: {thing} is an optional box ("
                    + ("a newsletter, marketing or offers" if kind == "optional" else
                       "making an account, or saving the card or the details")
                    + "), and those are left as they are. Only the shop's own required "
                      "terms, privacy and withdrawal boxes are yours to tick. If the person "
                      "asked for this one in their own words, hand it over.")
            return ""
        seen = await self._read(errand, target, protected.COMMIT_SCRIPT)
        words = " ".join(str(seen.get("words") or "").split()) if isinstance(seen, dict) else ""
        if not purchases.final_press(words):
            return ""
        log.info("the browser held back a click on an order button on %s",
                 _bare(_page_url(errand.page)))
        if self._purchase_on(errand.key, _page_url(errand.page)) is not None:
            return untrusted.ours(
                f"Not pressed: {thing} places the order, and that button is pressed only "
                "with place_order, which reads the page's total and delivery address and "
                "checks them first. Call place_order with this ref.")
        return untrusted.ours(
            f"{STOPPED} The next step, to press {thing}, is refused: it places the order, and no "
            "purchase ‹owner› asked for ‹himself› covers this site. If ‹he› asked for it in ‹his› own "
            "words, call authorize_purchase with them, then fill_card, then place_order; if "
            "not, hand the browser over.")

    async def _signup_step(self, errand: Errand, grant, target, what: str, *,
                           enter: bool = False) -> str:
        """A press on the site of an authorized sign-up: the registration step goes,
        anything past it stops (`signups.judge`)."""
        try:
            if target is None:
                seen = await errand.page.evaluate(
                    f"({signups.SIGNUP_SCRIPT})(document.activeElement)")
            else:
                seen = await target.evaluate(signups.SIGNUP_SCRIPT, timeout=4000)
        except Exception:
            seen = None
        why = signups.judge(seen, enter=enter)
        if not why:
            if protected.commit_step(seen, enter=enter):
                log.info("the browser pressed the authorized sign-up's step on %s (grant %s)",
                         grant.site, grant.id)
                with contextlib.suppress(Exception):
                    await asyncio.to_thread(signups.note, grant, "submitted")
            return ""
        log.info("the browser held back %s on %s, past the authorized sign-up: %s",
                 what, _bare(_page_url(errand.page)), why)
        return untrusted.ours(
            f"{STOPPED} The next step, to {what}, is refused: {why}. The sign-up the "
            f"person authorized on {grant.site} covers filling in its form and pressing "
            "its registration button, and nothing past that. Stop here: hand the browser "
            "over, or ask them, and say exactly what this step is.")

    async def _commitment(self, errand: Errand, target, what: str, *, enter: bool = False) -> str:
        """The refusal for a press that pays, buys, books, submits or signs up, or "".

        Only in a turn nobody is watching (`protected.away`): that step is the
        person's. Read from the element itself - its words, and whether it
        sends a form that is not a search (`protected.commit_step`) - and
        refused when it cannot be read.
        """
        try:
            if target is None:
                seen = await errand.page.evaluate(
                    f"({protected.COMMIT_SCRIPT})(document.activeElement)")
            else:
                seen = await target.evaluate(protected.COMMIT_SCRIPT, timeout=4000)
        except Exception:
            seen = None
        why = protected.commit_step(seen, enter=enter)
        if not why:
            return ""
        log.info("the browser held back %s on %s: %s", what, _bare(_page_url(errand.page)), why)
        return untrusted.ours(
            f"{STOPPED} The next step, to {what}, is refused: {why}, and that step is "
            f"{protected.GROUPS[protected.MONEY]}, which is the person's own while nobody "
            "is watching.")

    async def _phone_step(self, errand: Errand, why: str) -> None:
        """The step the browser was handed over for, sent to the owner's phone on Telegram at
        once as well as on their screen (17 October 2026: "I should be notified on telegram
        for timely stuff like that"): what is waiting, where, for how much if an order of his
        is waiting on it, and the link to the live browser. Not a second message for a step
        he was just sent: his bank's for the purchase on this page, or a job's hand-off on
        the same site (`notices.step_told_lately`)."""
        from types import SimpleNamespace

        from . import notices

        who = SimpleNamespace(org_id=errand.org_id, user_id=errand.user_id)
        url = _page_url(errand.page) if errand.page is not None else ""
        site = signups.site_of(url) if url else ""
        purchase = self._purchase_on(errand.key, url)
        if notices.step_told_lately(who, site):
            return
        if purchase is not None and purchase.confirming and purchase.outcome == "bank":
            return
        base = str(notices.hooks.public_url or "").rstrip("/")
        owed = ""
        if purchase is not None and purchase.placed_at is None and (
                purchase.submitted_at or purchase.pressed_at or purchase.charge_id):
            total = purchase.submitted_total or purchase.amount
            owed = (f"\nThe order for {purchase.what[:120]} ({total} {purchase.currency}) is "
                    "unpaid until you do.")
        text = (f"\U0001f590 Rouh needs you in the live browser: {why or 'a step only you can do'}"
                f"\nOn {urlsplit(url).hostname or site or 'the page it is on'}.{owed}"
                + (f"\n\n{base}/browser" if base else ""))
        try:
            await notices.phone(text[:1500], kind="browser", who=who, link="/browser",
                                at_once=True)
            notices.step_told(who, site)
        except Exception:  # noqa: BLE001 - the screen already shows the hand-over
            log.exception("a hand-over could not be sent to the phone")

    def waits_on(self, who) -> bool:
        """Whether this person has the browser now because Rouh asked them to do a step in it."""
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        return errand is not None and errand.page is not None and errand.control == "person" and errand.asked

    def page_site(self, who) -> str:
        """The registrable domain of the page the browser is on, or ""."""
        url = self.where(who)[0]
        return signups.site_of(url) if url else ""

    def where(self, who) -> tuple[str, str]:
        """The address and title of the page the person's browser is on, or two blanks."""
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        if errand is None or errand.page is None:
            return "", ""
        return _bare(_page_url(errand.page)), errand.page_title or ""

    async def _report(self, errand: Errand) -> str:
        page = errand.page
        try:
            outline = await page._impl_obj._channel.send(
                "snapshotForAI", None, {"timeout": 10000})
        except Exception:
            try:
                outline = await page.locator("body").aria_snapshot(timeout=10000)
            except Exception as exc:
                return untrusted.ours(f"The page could not be read: {_first_line(exc)}.")
        errand.outline = str(outline or "")
        if errand.card_values:
            errand.outline = scrub_card(errand.outline, errand.card_values, errand.card_last4)
        if errand.secret_values:
            errand.outline = signups.scrub(errand.outline, errand.secret_values)
        with contextlib.suppress(Exception):
            errand.page_title = await page.title()
        lines = [f"Page: {errand.page_title or '(no title)'}",
                 f"Address: {_masked(_shown_url(errand))}"]
        while errand.dialogs:
            lines.append(f"The page showed a dialog, answered for you ({errand.dialogs.pop(0)})")
        while errand.notes:
            lines.append(errand.notes.pop(0))
        body = errand.outline
        if len(body) > OUTLINE_CHARS:
            body = (body[:OUTLINE_CHARS]
                    + "\n... the rest of the page is cut off here.")
        lines.append(body)
        said = "\n".join(lines)
        if errand.secret_values:
            said = signups.scrub(said, errand.secret_values)
        grant = await self._grant(errand)
        if grant is None:
            return said
        if not grant.has_password:
            # So the model is told the truth: a password the person gave for it in their
            # own words is sealed now, before it reaches the field (`signups.adopt_password`).
            with contextlib.suppress(Exception):
                await asyncio.to_thread(signups.adopt_password, grant,
                                        signups.chats_for(grant, errand.chat))
        # Rouh's own words about the site, outside the page's box: a sentence inside
        # it is the page's, and the page is never the one to say what was authorized.
        return untrusted.ours(untrusted.wrap(said, untrusted.SOURCES["browser"])
                              + f"\n\nA sign-up covers this site: {signups.described(grant)}.")
