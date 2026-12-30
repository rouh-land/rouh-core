"""The person's side of the live browser (`rouh/browsing.py`): who is looking, the live picture,
and taking it over and handing it back.

The part of `Desk` that tells the person's tabs where the browser is and who has it, sends its
screen to the ones watching, does what they click and type while they have it, and tells Rouh
when they hand it back - never what they typed.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import re
import time

from . import signups
from .browsing_errand import HEIGHTS, VIEWPORT, Errand
from .browsing_page import _KEYS, _page_url, _shown_url
from .browsing_words import _address, _bare, _times

log = logging.getLogger("rouh.browsing")

#: How good each frame of the live picture is, and how often one may be sent.
#: A frame is only sent when the page has changed, so a page standing still
#: costs nothing; this is the ceiling while it moves.
FRAME_QUALITY = 60
FRAME_GAP = 0.15

#: How long an errand that Rouh was in the middle of counts as still going,
#: for whether handing the browser back should tell Rouh so.
ERRAND_FRESH = 10 * 60


class Watching:
    """The part of `Desk` the person sees and drives."""

    # --- who is looking ----------------------------------------------------

    @staticmethod
    def _theirs(tab, key: tuple[str, str]) -> bool:
        me = getattr(tab, "me", None)
        return (me is not None and not getattr(tab, "closed", False)
                and (me.org_id, me.user_id) == key)

    def _watchers(self, key: tuple[str, str]) -> list:
        return [t for t in list(self._tabs())
                if self._theirs(t, key) and getattr(t, "web_watching", False)]

    async def _tell(self, key: tuple[str, str], message: dict) -> None:
        for tab in list(self._tabs()):
            if self._theirs(tab, key):
                with contextlib.suppress(Exception):
                    await tab.send(message)

    def picture(self, who) -> dict:
        """What a tab is told about this person's browser: open or not, and
        everything it needs to draw the Live browser's head."""
        if who is None:
            return {"type": "browser", "open": False}
        return self._picture(self._errands.get((who.org_id, who.user_id)))

    @staticmethod
    def _picture(errand: Errand | None) -> dict:
        if errand is None:
            return {"type": "browser", "open": False}
        return {
            "type": "browser", "open": True,
            "url": _shown_url(errand), "title": errand.page_title,
            "control": errand.control, "why": errand.why, "asked": errand.asked,
            "doing": errand.doing, "mark": errand.mark, "from_chat": errand.chat,
            "width": errand.width, "height": errand.height,
        }

    async def _say(self, errand: Errand, *, show: bool = False) -> None:
        """Every tab of theirs, told where the browser is and who has it.

        `show` asks a tab standing in the errand's chat to open the Live
        browser, which is what Rouh starting an errand, or handing the browser
        over, should do for somebody who is looking.
        """
        with contextlib.suppress(Exception):
            errand.page_title = await errand.page.title()
        said = self._picture(errand)
        if show:
            said["show"] = True
        await self._tell(errand.key, said)

    # --- the live picture --------------------------------------------------

    async def _cast(self, errand: Errand, on: bool) -> None:
        if on == errand.casting:
            return
        if not on:
            errand.casting = False
            cdp, errand.cdp = errand.cdp, None
            if cdp is not None:
                with contextlib.suppress(Exception):
                    await cdp.send("Page.stopScreencast")
                with contextlib.suppress(Exception):
                    await cdp.detach()
            return
        try:
            cdp = await errand.context.new_cdp_session(errand.page)
            cdp.on("Page.screencastFrame",
                   lambda event: asyncio.ensure_future(self._frame(errand, cdp, event)))
            await cdp.send("Page.startScreencast", {
                "format": "jpeg", "quality": FRAME_QUALITY,
                "maxWidth": 2 * VIEWPORT["width"], "maxHeight": HEIGHTS[1],
                # Every one: a page that has finished loading paints once, and
                # asking for every second frame skips exactly that one.
                "everyNthFrame": 1})
        except Exception:
            log.warning("the browser's screen could not be streamed", exc_info=True)
            return
        errand.cdp, errand.casting = cdp, True
        # The screencast only sends a frame when something changes, so a page
        # standing still would be a black box to whoever just opened it.
        await self._still(errand)

    async def _still(self, errand: Errand) -> None:
        try:
            shot = await errand.page.screenshot(type="jpeg", quality=FRAME_QUALITY,
                                                timeout=10000)
        except Exception:
            return
        await self._send_frame(errand, base64.b64encode(shot).decode(),
                               errand.width, errand.height)

    async def _frame(self, errand: Errand, cdp, event: dict) -> None:
        """One picture from the screencast.

        Acknowledged at once, every time. Chromium sends nothing more until a
        picture is acknowledged and does not go back for one it skipped, so a
        page that changed while an acknowledgement was held back - to pace the
        stream - stayed on the screen as it was before, with a title saying it
        had moved on. The pacing is in the sending instead: the newest picture
        is kept, and goes out at most every `FRAME_GAP`.
        """
        if cdp is not errand.cdp:
            return
        with contextlib.suppress(Exception):
            await cdp.send("Page.screencastFrameAck", {"sessionId": event.get("sessionId")})
        if not self._watchers(errand.key):
            await self._cast(errand, False)
            return
        meta = event.get("metadata") or {}
        errand.latest = (event.get("data") or "",
                         meta.get("deviceWidth") or errand.width,
                         meta.get("deviceHeight") or errand.height)
        if errand.sending is None or errand.sending.done():
            errand.sending = asyncio.create_task(self._send_latest(errand))

    async def _send_latest(self, errand: Errand) -> None:
        while errand.latest is not None:
            wait = FRAME_GAP - (time.monotonic() - errand.sent_at)
            if wait > 0:
                await asyncio.sleep(wait)
            latest, errand.latest = errand.latest, None
            if latest is None:
                break
            errand.sent_at = time.monotonic()
            await self._send_frame(errand, *latest)

    async def _send_frame(self, errand: Errand, data: str, width, height) -> None:
        if not data:
            return
        message = {"type": "browser_frame", "data": data,
                   "width": width, "height": height}
        for tab in self._watchers(errand.key):
            with contextlib.suppress(Exception):
                await tab.send(message)

    # --- the person's side -------------------------------------------------

    async def from_tab(self, tab, message: dict) -> None:
        """One of the `browser_*` messages from a page, from the person."""
        who = getattr(tab, "me", None)
        if who is None:
            return
        key = (who.org_id, who.user_id)
        kind = message.get("type")
        errand = self._errands.get(key)
        if kind == "browser_watch":
            tab.web_watching = bool(message.get("on"))
            if tab.web_watching:
                tab.web_shape = (message.get("w"), message.get("h"), bool(message.get("phone")))
            if errand is not None:
                # The newest screen watching decides the shape: this one, or
                # the one still watching after this one stopped.
                left = [t for t in self._watchers(key)]
                if tab.web_watching:
                    await self._fit(errand, *tab.web_shape)
                elif left:
                    await self._fit(errand, *getattr(left[-1], "web_shape", (0, 0, False)))
            await tab.send(self.picture(who))
            if errand is not None:
                if tab.web_watching and errand.casting:
                    await self._still(errand)
                await self._cast(errand, bool(self._watchers(key)))
            return
        if kind == "browser_forget":
            if errand is not None:
                await self.close(key, save=False)
            forgot = False
            if self.logins is not None:
                forgot = await asyncio.to_thread(self.logins.forget, who.user_id, who.org_id)
            await tab.send({"type": "browser_forgot", "had": forgot})
            return
        if errand is None:
            await tab.send({"type": "browser", "open": False})
            return
        if kind == "browser_stop":
            self._stopped[key] = time.time()
            await self.close(key)
            return
        if kind == "browser_take":
            if errand.control != "person":
                errand.control, errand.asked, errand.why = "person", False, ""
                errand.clicks = errand.typed = 0
                self._handed(key)
            errand.doing, errand.mark = "", None
            errand.used_at = time.time()
            await self._say(errand)
            return
        if kind == "browser_give":
            await self._give(errand)
            return
        if kind == "browser_input":
            if errand.control != "person":
                return
            errand.used_at = time.time()
            with contextlib.suppress(Exception):
                await self._person_input(errand, message)

    async def _person_input(self, errand: Errand, message: dict) -> None:
        page = errand.page
        what = message.get("kind")
        if what in ("click", "wheel", "move"):
            try:
                x = max(0.0, min(float(message.get("x")), errand.width))
                y = max(0.0, min(float(message.get("y")), errand.height))
            except (TypeError, ValueError):
                return
            if what == "click":
                await page.mouse.click(x, y)
                errand.clicks += 1
            elif what == "wheel":
                await page.mouse.move(x, y)
                await page.mouse.wheel(float(message.get("dx") or 0),
                                       float(message.get("dy") or 0))
            else:
                await page.mouse.move(x, y)
        elif what == "text":
            text = str(message.get("text") or "")[:2000]
            if text:
                # Typed as keys, the way a site that suggests as you type
                # expects to hear them; a long paste goes in whole.
                if len(text) <= 200:
                    await page.keyboard.type(text)
                else:
                    await page.keyboard.insert_text(text)
                errand.typed += 1
        elif what == "key":
            key = str(message.get("key") or "")
            if key in _KEYS or re.fullmatch(r"(?:(?:Control|Meta|Alt|Shift)\+)*[A-Za-z0-9]", key):
                await page.keyboard.press(key)
                errand.typed += 1
        elif what == "go":
            url = _address(str(message.get("url") or ""))
            if url:
                errand.tried = url
                errand.opened_site, errand.opened_at = signups.site_of(url), time.time()
                with contextlib.suppress(Exception):
                    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        elif what == "back":
            await self._back(errand)
        elif what == "forward":
            with contextlib.suppress(Exception):
                await page.go_forward(wait_until="domcontentloaded", timeout=15000)

    async def _give(self, errand: Errand) -> None:
        """The person hands the browser back to Rouh."""
        was_person = errand.control == "person"
        asked = errand.asked
        clicks, typed = errand.clicks, errand.typed
        errand.control, errand.asked, errand.why = "rouh", False, ""
        errand.used_at = time.time()
        await self._save(errand)
        await self._say(errand)
        if not was_person:
            return
        # Rouh hears about it when it asked for it, or when it was in the
        # middle of something: a person who took the browser to look at a
        # page on their own has not asked Rouh to do anything.
        if not asked and time.time() - errand.rouh_used_at > ERRAND_FRESH:
            return
        opening = ("The person did what you handed the browser over for, and has handed "
                   "it back to you." if asked else
                   "The person took the browser over while you were using it, and has "
                   "handed it back to you.")
        # The address without its query: a form that sent what they typed in
        # the address is still not going to hand it to Rouh this way.
        note = (f"[{opening} It is at {_bare(_page_url(errand.page))}, on a page titled "
                f"{json.dumps(errand.page_title or 'untitled')}. While they had it they "
                + (f"clicked {_times(clicks)} and " if clicks else "clicked nothing and ")
                + ("typed on the page; what they typed is not shown to you. " if typed
                   else "typed nothing. ")
                + "Carry on with the errand from here, starting with "
                "look, or say in a sentence that it is done if it is.]")
        with contextlib.suppress(Exception):
            await self._announce(note, errand.chat)
