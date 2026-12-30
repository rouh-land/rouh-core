"""What Rouh's side puts into a page that the model never types (`rouh/browsing.py`).

The part of `Desk` that fills in the card from the vault, the delivery and the billing address, a
new account's sealed password, and an upload field with some of Rouh's own files. How a checkout's
fields are found is `rouh/checkout_fields.py`; which files may go is `rouh/browser_files.py`.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from urllib.parse import urlsplit

from . import signups, untrusted
from .browsing_errand import Errand
from .browsing_page import _field_kind, _page_url, _settle
from .browsing_words import CannotBrowse, _bare, _first_line, _size
from .checkout_fields import (_BILL_FORM, _BILL_LOOSE, _CARD_BILLING_KINDS, _SCRUBBED,
                              _SHIP_FORM, BILL_FIELDS, CARD_FIELDS, SHIP_LABELS, _bill_apart,
                              _card_values, _fill_delivery, _fill_first, _fill_set,
                              _number_forms, _open_apart, _showing)
#: What `upload` puts into one page at most: ten files, 50 MB in all (the most Playwright
#: hands a page from outside it), held in `rouh/browser_files.py`.
from .browser_files import MOST_BYTES as UPLOAD_BYTES, MOST_FILES as UPLOAD_FILES  # noqa: F401

log = logging.getLogger("rouh.browsing")


class FillingIn:
    """The part of `Desk` that fills in what is never the model's to type."""

    async def _upload(self, errand: Errand, target, name: str, args: dict) -> str:
        """Put some of Rouh's own files into a page's upload field.

        The browser runs in a box of its own with no files of the person's in it
        (`Jail`, or the browser container), so its own file picker has nothing to choose
        from, and a person who takes it over cannot pick one either. Petar, 6 December
        2026, publishing Rouh in Your Browser: the live browser registered the Chrome Web
        Store account and then could not give the store its zip; "you should be able to
        uplaod the extension. you run and build the files". So Rouh's side reads the
        files and hands their bytes to the page (Playwright's payloads, put into the
        field inside the page), and the box stays shut.

        Which files may go is `rouh/browser_files.py`'s alone: Rouh's files (the store,
        the person's own only), the tasks' folders, the old attachments and Drive, never
        a key or a secret, at most `UPLOAD_FILES` and `UPLOAD_BYTES`. The tool resolves
        them (Drive needs its Google connection) and hands them in as `_picked`. A button
        that opens the picker is pressed under the same guard as any click. Only the file
        is set: the button that then uploads, publishes or submits is a click of its own.
        Each upload is a line of What Rouh did, with the files and the site.
        """
        from . import browser_files

        got = args.get("_picked")
        if got is None:
            given = args.get("files") if args.get("files") is not None else args.get("file")
            try:
                got = await browser_files.pick_all(self.cfg, None, given,
                                                   (errand.org_id, errand.user_id))
            except browser_files.NotOurs as exc:
                return untrusted.ours(f"Not uploaded: {exc}.")
        if not got:
            return untrusted.ours("Upload needs file: the file to put into the page.")
        payloads = [f.payload() for f in got]
        one = payloads if len(payloads) > 1 else payloads[0]
        names = ", ".join(f.name for f in got)
        size = _size(sum(len(f.data) for f in got))
        page = errand.page
        site = (urlsplit(_page_url(page)).hostname or "").removeprefix("www.")
        errand.doing = f"Uploading {names}" + (f" to {site}" if site else "")
        await self._say(errand)
        await asyncio.sleep(0.35)          # long enough to see the ring
        try:
            field_itself = await target.evaluate(
                "e => e.tagName === 'INPUT' && e.type === 'file'", timeout=4000)
        except Exception:
            field_itself = False
        try:
            if field_itself:
                await target.set_input_files(one, timeout=15000)
                how = "into the page's upload box"
            else:
                held = (await self._guard(errand, target, name)
                        or await self._held(errand, target, f"press {name}"))
                if held:
                    return held
                try:
                    # A button or a drop area that opens the picker: the picker is caught
                    # before it is drawn, and the files go to the field it was opened for.
                    async with page.expect_file_chooser(timeout=8000) as chooser:
                        await target.click(timeout=8000)
                    await (await chooser.value).set_files(one, timeout=15000)
                    how = f"through the file picker {name} opened"
                except Exception as exc:
                    # A drop zone whose button opens nothing still has its field, hidden.
                    fields = page.locator("input[type=file]")
                    if await fields.count() != 1:
                        raise exc
                    await fields.first.set_input_files(one, timeout=15000)
                    how = "into the page's upload box"
        except Exception as exc:
            return untrusted.ours(
                f"The files could not be put there: {_first_line(exc)}. Give the ref of "
                "the upload field itself, or of the button that opens the file picker.")
        log.info("the browser uploaded %d file(s) (%s) to %s", len(got), size, site)
        await _settle(page)
        await asyncio.to_thread(self._uploaded, errand, got, size, site or "the page",
                                _bare(_page_url(page)), how)
        came = "; ".join(sorted({f.origin for f in got}))
        errand.notes.append(
            f"Rouh uploaded {names} ({size}, from {came}) {how}. Nothing is sent by that: "
            "the page's own button that uploads, publishes or submits it is a click of its "
            "own. It is written in What Rouh did.")
        return await self._report(errand)

    @staticmethod
    def _uploaded(errand: Errand, got, size: str, site: str, where: str, how: str) -> None:
        """The upload, in What Rouh did: which files went to which site. Never raises."""
        try:
            from . import unrestricted

            names = ", ".join(f.name for f in got)
            came = "; ".join(sorted({f.origin for f in got}))
            who = type("Who", (), {"org_id": errand.org_id, "user_id": errand.user_id})()
            unrestricted.record(
                who, via="chat", where=errand.chat or "browser",
                title=f"Uploaded {names} to {site}", tool="browser",
                args={"action": "upload", "files": [f.name for f in got], "from": came,
                      "page": where},
                what=f"Live browser: uploaded {names} ({size}) to {site}, {how}. "
                     f"Page: {where or site}. The file came from {came}.",
                why=errand.why or "", result="The file is in the page; sending it is the "
                                             "page's own button.", ok=True)
        except Exception:  # noqa: BLE001 - the upload happened either way
            log.exception("the upload could not be written into What Rouh did")

    async def _fill_password(self, errand: Errand, target, name: str) -> str:
        """The password the person set for an authorized sign-up, into a new-password field.

        Opened from its seal here and handed to the page, and to nothing else: not the
        model, not the log, not the answer. Kept in memory so every outline read back
        is scrubbed of it.
        """
        kind = await _field_kind(target)
        if kind != "password":
            return untrusted.ours(
                "fill_password is only for the password field of a new account; that field "
                + ("is a log-in's password, which is the person's: hand it over."
                   if kind == "login_password" else
                   "is not one. Use type for ordinary fields; a code or a card is the "
                   "person's."))
        grant = await self._grant(errand)
        if grant is None:
            return untrusted.ours(
                "No sign-up on this site is authorized by the person, so its password is "
                "theirs to type. Hand the browser over with hand_over, or ask them whether "
                "they want you to make this account.")
        password = await asyncio.to_thread(signups.password_for, grant)
        if not password:
            # One the person gave for it in their own words in the conversation, taken from
            # their message and sealed by `signups.adopt_password`, never by the model.
            why = await asyncio.to_thread(signups.adopt_password, grant,
                                          signups.chats_for(grant, errand.chat))
            if not why:
                password = await asyncio.to_thread(signups.password_for, grant)
        if not password:
            return untrusted.ours(
                f"There is no password for the {grant.service} sign-up: none is set on the "
                f"Sign-ups page, and {why or signups.NOT_SAID}. Hand over just this field "
                "with hand_over (why: Type the password for the new "
                f"{grant.service} account), or ask them to set it on the Sign-ups page "
                f"({signups.PAGE}). Never type one yourself, and never ask them to type it "
                "into the chat.")
        errand.doing = "Filling in the new account's password" + (f" in {name}" if name else "")
        await self._say(errand)
        if password not in errand.secret_values:
            errand.secret_values.append(password)
        try:
            await target.fill(password, timeout=8000)
        except Exception:
            # Never the error's own words: they could quote what was filled.
            return untrusted.ours("That field could not be filled. Use look and try the "
                                  "field again, or hand that one field over.")
        finally:
            password = ""
        log.info("the browser filled the authorized sign-up's password on %s (grant %s)",
                 grant.site, grant.id)
        with contextlib.suppress(Exception):
            await asyncio.to_thread(signups.note, grant, "filled")
        await _settle(errand.page)
        return await self._report(errand)

    async def fill_card(self, who, chat: str, card: dict) -> list[str]:
        """Fill the checkout's card fields on the open page with this card, in every frame.

        Called only by `payments.fill_card`, after every cap is checked and the purchase
        is written down. Answers which fields were filled, in words, never their values.
        """
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        if errand is None or errand.page is None:
            raise CannotBrowse("the browser is not open")
        if errand.control == "person":
            raise CannotBrowse("the person has the browser now")
        if chat:
            errand.chat = chat
        from . import purchases

        values = _card_values(card)
        filled: list[str] = []
        errand.bill_note = ""
        async with errand.lock:
            errand.used_at = errand.rouh_used_at = time.time()
            errand.doing = "Filling in the card from the vault"
            await self._say(errand)
            try:
                frames = list(errand.page.frames)
                # Only where the card itself goes: a page with no card number field gets no
                # billing address either, nor a charge for nothing.
                if not await _showing(frames, CARD_FIELDS[0][2]):
                    frames = []
                elif values.get("line1") and not purchases.same_place(values, errand.shipped):
                    # A billing address of its own, where the page would bill the delivery
                    # address by a box ticked for it.
                    errand.bill_note = await _bill_apart(frames)
                    if errand.bill_note:
                        with contextlib.suppress(Exception):
                            await _settle(errand.page)
                        frames = list(errand.page.frames)
                for frame in frames:
                    for kind, words, selectors in CARD_FIELDS:
                        value = values.get(kind)
                        if not value or words in filled:
                            continue
                        side = "billing" if kind in _CARD_BILLING_KINDS else ""
                        if await _fill_first(frame, selectors, value, side):
                            filled.append(words)
            finally:
                errand.doing, errand.mark = "", None
                await self._say(errand)
            if filled:
                errand.card_site = signups.site_of(_page_url(errand.page))
                errand.card_values = sorted(
                    {v for k, v in values.items() if k in _SCRUBBED and v}
                    | {values.get("exp", "").replace(" ", "")}
                    | set(_number_forms(values.get("number", ""))), key=len, reverse=True)
                errand.card_last4 = values.get("number", "")[-4:]
            with contextlib.suppress(Exception):
                await _settle(errand.page)
        values.clear()
        return filled

    async def fill_shipping(self, who, chat: str, values: dict, billing: dict | None = None
                            ) -> dict:
        """Fill the open checkout's delivery fields with one of the person's shipping options
        (`shipping.fill_values`), and its billing address form, when it shows one, with the
        billing entity of the card that will pay (`payments.billing_values`), in every frame.

        The two are never mixed: a field marked billing, Shopware's main billingAddress[...]
        form among them, is filled only from `billing`, and a delivery field never with it.
        When the page shows its billing form and the delivery address is another place, the
        page's own box for a separate delivery address is ticked (`_APART`) and the delivery
        goes there; with no such box, the delivery address is filled nowhere, so the order is
        never billed to it (fr_cd4ba48083df). With no billing address to give, the billing
        form is left empty. Nothing is pressed. A field found by no name is looked for by its
        label (`SHIP_LABELS`). Entrance, floor and apartment go into fields of their own where
        the page has them, else into the second address line, else after the street.

        Answers {"filled", "billed", "billing_form", "no_billing", "apart", "no_shipping_form"}:
        the delivery fields filled, the billing ones, whether the page has a billing form,
        whether it was left empty for want of an address, whether the separate delivery form
        was opened, and whether there was none to put the delivery address in.
        """
        from . import purchases

        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        if errand is None or errand.page is None:
            raise CannotBrowse("the browser is not open")
        if errand.control == "person":
            raise CannotBrowse("the person has the browser now")
        if chat:
            errand.chat = chat
        out = {"filled": [], "billed": [], "billing_form": False, "no_billing": False,
               "apart": False, "no_shipping_form": False}
        async with errand.lock:
            errand.used_at = errand.rouh_used_at = time.time()
            errand.doing = "Filling in where it is delivered"
            await self._say(errand)
            try:
                frames = list(errand.page.frames)
                if await _showing(frames, _BILL_FORM):
                    out["billing_form"] = True
                    if billing and billing.get("line1"):
                        errand.doing = "Filling in where it is billed"
                        await self._say(errand)
                        out["billed"] = await _fill_set(frames, BILL_FIELDS, billing, "billing")
                    else:
                        out["no_billing"] = True
                    same = bool(billing) and purchases.same_place(billing, values)
                    if not same and not await _showing(frames, _SHIP_FORM):
                        if await _open_apart(frames):
                            out["apart"] = True
                            with contextlib.suppress(Exception):
                                await _settle(errand.page)
                            frames = list(errand.page.frames)
                        if not await _showing(frames, _SHIP_FORM):
                            out["no_shipping_form"] = True
                    errand.doing = "Filling in where it is delivered"
                    await self._say(errand)
                if not out["no_shipping_form"]:
                    out["filled"] = await _fill_delivery(frames, values)
                    errand.shipped = {k: str(values.get(k) or "")
                                      for k in ("line1", "city", "postal_code", "country")}
            finally:
                errand.doing, errand.mark = "", None
                await self._say(errand)
            with contextlib.suppress(Exception):
                await _settle(errand.page)
        return out

    async def fill_billing(self, who, chat: str, billing: dict) -> list[str]:
        """Fill the open page's billing address with the billing entity of the card that will
        pay (`payments.billing_values`): its fields marked billing (`BILL_FIELDS`), else, on a
        page that marks none, such as the address editor a shop opens for "Change billing
        address", its plain address fields that are not the delivery address's
        (`CARD_FIELDS`' address part). Nothing is pressed. Answers what was filled."""
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        if errand is None or errand.page is None:
            raise CannotBrowse("the browser is not open")
        if errand.control == "person":
            raise CannotBrowse("the person has the browser now")
        if chat:
            errand.chat = chat
        async with errand.lock:
            errand.used_at = errand.rouh_used_at = time.time()
            errand.doing = "Filling in where it is billed"
            await self._say(errand)
            try:
                frames = list(errand.page.frames)
                if await _showing(frames, _BILL_FORM):
                    filled = await _fill_set(frames, BILL_FIELDS, billing, "billing")
                else:
                    filled = await _fill_set(frames, _BILL_LOOSE, billing, "billing", SHIP_LABELS)
            finally:
                errand.doing, errand.mark = "", None
                await self._say(errand)
            with contextlib.suppress(Exception):
                await _settle(errand.page)
        return filled

    def bill_note(self, who) -> str:
        """What the last card fill did so the order is not billed to the delivery address."""
        errand = self._errands.get((who.org_id, who.user_id)) if who is not None else None
        return errand.bill_note if errand is not None else ""
