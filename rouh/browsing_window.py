"""The browser's window: opening it, what happens in it, and closing it (`rouh/browsing.py`).

The part of `Desk` that starts a browser with the person's saved logins, keeps one page of it on
the screen whatever the site opens, answers a page's own dialogs, writes the logins down, and
closes what nobody is using. `read` is one page read once in a browser of its own.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import time

from . import clock, rouhlinks
from .browsing_errand import HEIGHTS, VIEWPORT, Errand
from .browsing_gatekeeper import chromium, remote
from .browsing_jail import Jail
from .browsing_logins import cookies_only, loadable
from .browsing_page import READ_SECONDS, Reading, _dismiss, _plain_agent, _read
from .browsing_words import CannotBrowse, _address, _first_line

log = logging.getLogger("rouh.browsing")

#: How long a browser nobody has used stays open, and how long one the person
#: has taken and walked away from does.
IDLE_SECONDS = 15 * 60
IDLE_TAKEN_SECONDS = 60 * 60

#: How often an open browser's logins are written down while it is open.
SAVE_EVERY = 5 * 60


class Window:
    """The part of `Desk` that opens, keeps and closes the browser itself."""

    # --- starting and stopping ---------------------------------------------

    async def _playwright(self):
        if self._driver is None:
            from playwright.async_api import async_playwright

            browsers = getattr(self.cfg, "playwright_browsers", "")
            if browsers:
                os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", browsers)
            self._driver = await async_playwright().start()
        return self._driver

    async def _launch(self, jail: Jail):
        """A headless Chromium, started in `jail` and sent out through the gatekeeper.

        Raises `CannotBrowse` with the reason, and leaves nothing of the jail
        behind when it does.
        """
        try:
            import playwright.async_api  # noqa: F401
        except ImportError:
            raise CannotBrowse("Playwright is not installed for Rouh here") from None
        driver = await self._playwright()
        if remote(self.cfg):
            # In the containers: the browser container's Chromium, which is its own jail and
            # goes out only through the key proxy (`chromium`).
            return await chromium(driver, self.cfg)
        port = await self.gate.start()
        launch, env = await asyncio.to_thread(jail.prepare, driver.chromium.executable_path)
        try:
            return await driver.chromium.launch(
                headless=True, executable_path=launch, env=env,
                handle_sigint=False, handle_sigterm=False, handle_sighup=False,
                proxy={"server": f"socks5://127.0.0.1:{port}"},
                args=["--no-sandbox", "--disable-dev-shm-usage",
                      "--disable-quic",
                      "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                      "--webrtc-ip-handling-policy=disable_non_proxied_udp",
                      "--disable-blink-features=AutomationControlled"])
        except Exception as exc:
            jail.cleanup()
            log.warning("the browser would not start: %s", exc)
            raise CannotBrowse("the browser would not start here ("
                               + str(exc).splitlines()[0][:160] + ")") from None

    async def _open(self, who, chat: str) -> Errand:
        key = (who.org_id, who.user_id)
        errand = self._errands.get(key)
        if errand is not None:
            return errand
        lock = self._starting.setdefault(key, asyncio.Lock())
        async with lock:
            errand = self._errands.get(key)
            if errand is not None:
                return errand
            state = None
            if self.logins is not None:
                with contextlib.suppress(Exception):
                    state = await asyncio.to_thread(self.logins.load, who.user_id, who.org_id)
            jail, browser, context = await self._context(who, state)
            errand = Errand(user_id=who.user_id, org_id=who.org_id, chat=chat,
                            browser=browser, context=context, jail=jail)
            page = await context.new_page()
            self._watch_page(errand, page)
            errand.page = page
            # Only after the first page, which is not a new tab of anything.
            context.on("page", lambda page: asyncio.ensure_future(self._new_page(errand, page)))
            browser.on("disconnected", lambda _browser: asyncio.ensure_future(self._lost(errand)))
            self._errands[key] = errand
            # A Live browser already open on a screen, saying the browser was
            # closed, is watching this one from the moment it exists.
            watchers = self._watchers(key)
            if watchers:
                await self._fit(errand, *getattr(watchers[-1], "web_shape", (0, 0, False)))
                await self._cast(errand, True)
            if self._sweeper is None or self._sweeper.done():
                self._sweeper = asyncio.create_task(self._sweep())
            log.info("a browser was opened for %s", who.user_id)
            return errand

    async def _relaunch(self, jail: Jail, *, seconds: float = 45.0):
        """A fresh browser after one ended. The browser container starts its Chromium again
        by itself when one ends, which takes some seconds, so the connection is tried again
        until it answers or `seconds` have gone."""
        until = time.monotonic() + seconds
        while True:
            try:
                return await self._launch(jail)
            except CannotBrowse:
                if time.monotonic() >= until:
                    raise
                await asyncio.sleep(2)

    async def _context(self, who, state):
        """A browser and a context for `who`, with as much of their saved logins as it takes.

        Tried in turn: the saved state as a browser can take it (`loadable`), then its cookies
        alone, then nothing. A try that ended the browser (a Chromium that crashed on what it
        was given) is followed by a fresh browser, never by another call on the dead one, and
        the saved logins in the database are left as they are.
        """
        tries = [("the saved logins", loadable(state))] if state else []
        if state and (state.get("origins") or []):
            tries.append(("the saved sign-ins without the sites' stored data",
                          cookies_only(state)))
        tries.append(("no saved logins", None))
        jail, browser = Jail(self.cfg), None
        for n, (what, given) in enumerate(tries):
            if browser is None or not browser.is_connected():
                if browser is not None:
                    with contextlib.suppress(Exception):
                        await browser.close()
                    jail.cleanup()
                    jail = Jail(self.cfg)
                    browser = await self._relaunch(jail)
                else:
                    browser = await self._launch(jail)
            try:
                context = await browser.new_context(
                    viewport=VIEWPORT, accept_downloads=False, storage_state=given,
                    timezone_id=clock.zone_of(who).key, locale="en-GB")
            except Exception:
                if n == len(tries) - 1:
                    with contextlib.suppress(Exception):
                        await browser.close()
                    jail.cleanup()
                    raise
                # A saved state the browser will not take is not a reason to have no
                # browser at all.
                log.warning("the browser would not start with %s (%s); trying with %s",
                            what, "it ended" if not browser.is_connected() else "refused",
                            tries[n + 1][0], exc_info=True)
                continue
            if n:
                log.warning("the browser was opened with %s", what)
            return jail, browser, context
        raise CannotBrowse("the browser would not start")

    def _watch_page(self, errand: Errand, page) -> None:
        page.on("dialog", lambda dialog: asyncio.ensure_future(self._dialog(errand, dialog)))
        page.on("close", lambda _page: asyncio.ensure_future(self._page_closed(errand, _page)))
        page.on("framenavigated", lambda frame: asyncio.ensure_future(
            self._navigated(errand, frame)))

    async def _dialog(self, errand: Errand, dialog) -> None:
        """A page's own alert, question or prompt, answered so nothing hangs.

        An alert is acknowledged, and a question - "leave this page?", "are
        you sure?" - is answered no, because a yes is exactly the kind of
        thing that should be the person's. Either way the model is told what
        it said, on the next page it reads.
        """
        said = " ".join(str(dialog.message or "").split())[:300]
        errand.dialogs.append(f"{dialog.type}: {said}")
        with contextlib.suppress(Exception):
            if dialog.type == "alert":
                await dialog.accept()
            else:
                await dialog.dismiss()

    async def _new_page(self, errand: Errand, page) -> None:
        """A page opened in a new tab is the one on the screen from now on.

        It is a browser with one window as far as anybody here can tell, so
        a link that opens a new tab goes on in the same place.
        """
        self._watch_page(errand, page)
        with contextlib.suppress(Exception):
            if page.main_frame.url.startswith("http"):
                self._follow(errand, page.main_frame)
        await self._switch(errand, page)

    async def _page_closed(self, errand: Errand, page) -> None:
        if errand.page is not page or self._errands.get(errand.key) is not errand:
            return
        left = [p for p in errand.context.pages if not p.is_closed()]
        with contextlib.suppress(Exception):
            await self._switch(errand, left[-1] if left else await errand.context.new_page())

    async def _fit(self, errand: Errand, width, height, phone=False) -> None:
        """The browser's window made the shape of the screen watching it.

        At a desk it stays 1024 wide and only its height follows the box the
        picture is drawn in, so the picture fills it. On a phone - the page
        says when it is in its phone layout - it is the box's own size, so
        the site lays itself out for a phone and the picture is drawn one to
        one: a desk's layout shrunk to a phone's width is text a third of its
        size, which nobody can read. A page laid out again sideways moves
        what Rouh read the refs of; Rouh reads the page again after every
        action, and a ref that went is said to be gone rather than pressed.
        """
        try:
            width, height = float(width), float(height)
        except (TypeError, ValueError):
            return
        if width <= 0 or height <= 0:
            return
        if phone:
            wide = int(max(320, min(VIEWPORT["width"], round(width))))
            tall = int(max(320, min(HEIGHTS[1], round(height))))
        else:
            wide = VIEWPORT["width"]
            tall = int(max(HEIGHTS[0], min(HEIGHTS[1], round(wide * height / width))))
        if wide == errand.width and abs(tall - errand.height) < 24:
            return
        errand.width, errand.height = wide, tall
        with contextlib.suppress(Exception):
            await errand.page.set_viewport_size({"width": wide, "height": tall})

    async def _switch(self, errand: Errand, page) -> None:
        casting = errand.casting
        await self._cast(errand, False)
        errand.page = page
        with contextlib.suppress(Exception):
            await page.set_viewport_size({"width": errand.width, "height": errand.height})
        if casting or self._watchers(errand.key):
            await self._cast(errand, True)
        await self._say(errand)

    async def _back(self, errand: Errand) -> None:
        """The page before this one.

        A page a link opened in a new tab has nothing before it, and in a
        browser with one window what is before it is the page the link was
        on, so Back closes it and goes there.
        """
        page = errand.page
        try:
            depth = int(await page.evaluate("history.length"))
        except Exception:
            depth = 2
        others = [p for p in errand.context.pages if p is not page and not p.is_closed()]
        if depth <= 1 and others:
            await self._switch(errand, others[-1])
            with contextlib.suppress(Exception):
                await page.close()
            return
        with contextlib.suppress(Exception):
            await page.go_back(wait_until="domcontentloaded", timeout=15000)

    async def _navigated(self, errand: Errand, frame) -> None:
        if frame.parent_frame is None:
            self._follow(errand, frame)
        if frame.page is errand.page and frame.parent_frame is None:
            await self._say(errand)

    async def _lost(self, errand: Errand) -> None:
        """The browser went away by itself: it crashed, or, in the containers, the browser
        container was started again. That errand is over, and the next open starts a new
        browser from the logins last written down."""
        if self._errands.get(errand.key) is not errand:
            return
        self._errands.pop(errand.key, None)
        if errand.jail is not None:
            errand.jail.cleanup()
        log.warning("the browser for %s went away by itself", errand.user_id)
        await self._tell(errand.key, {"type": "browser", "open": False})

    async def close(self, key: tuple[str, str], *, save: bool = True) -> bool:
        errand = self._errands.pop(key, None)
        if errand is None:
            return False
        for purchase in list(self._purchases.get(key, {}).values()):
            await self._left_unpaid(key, purchase, "the browser was closed first")
        if save:
            await self._save(errand)
        await self._cast(errand, False)
        with contextlib.suppress(Exception):
            await errand.context.close()
        with contextlib.suppress(Exception):
            await errand.browser.close()
        if errand.jail is not None:
            errand.jail.cleanup()
        log.info("a browser was closed for %s", errand.user_id)
        await self._tell(key, {"type": "browser", "open": False})
        return True

    async def stop(self) -> None:
        """Rouh is stopping: every browser saved and closed."""
        for key in list(self._errands):
            with contextlib.suppress(Exception):
                await self.close(key)
        if self._sweeper is not None:
            self._sweeper.cancel()
            self._sweeper = None
        await self.gate.stop()
        if self._driver is not None:
            with contextlib.suppress(Exception):
                await self._driver.stop()
            self._driver = None

    async def _save(self, errand: Errand) -> None:
        if self.logins is None:
            return
        try:
            state = await errand.context.storage_state()
            await asyncio.to_thread(self.logins.save, errand.user_id, errand.org_id, state)
            errand.saved_at = time.time()
        except Exception:
            log.warning("the browser's logins could not be saved", exc_info=True)

    async def _sweep(self) -> None:
        """Close what nobody is using, and write down what is open."""
        while self._errands:
            await asyncio.sleep(30)
            now = time.time()
            with contextlib.suppress(Exception):
                await self._unpaid_sweep(now)
            for key, errand in list(self._errands.items()):
                limit = IDLE_TAKEN_SECONDS if errand.control == "person" else IDLE_SECONDS
                if now - errand.used_at > limit:
                    log.info("closing a browser nobody has used for %d minutes",
                             int((now - errand.used_at) // 60))
                    await self.close(key)
                elif now - errand.saved_at > SAVE_EVERY:
                    await self._save(errand)

    # --- one page, read once -------------------------------------------------

    async def read(self, url: str) -> Reading:
        """One page, read in a browser of its own that is closed again after.

        For a page web_fetch could not read (`rouh/fetchfallback.py`). Not the
        person's browser: it carries none of their logins, so it reads what
        anybody would see, and it is never on their screen. The gatekeeper and
        the jail are the Live browser's own, so it reaches the public internet
        and nothing else. Never raises: what went wrong is the reading's
        `error`.
        """
        url = _address(url)
        if not url:
            return Reading(url="", error="that is not a web address")
        if rouhlinks.own(url, self.cfg):
            # Never from outside: it is the person's own page, and a browser
            # with none of their logins reads only its sign-in page.
            return Reading(url=url, error="it is one of Rouh's own pages, which are read inside "
                                          "Rouh with read_rouh_link and never in a browser")
        jail = Jail(self.cfg)
        browser = None
        try:
            try:
                browser = await self._launch(jail)
            except CannotBrowse as exc:
                return Reading(url=url, error=f"the browser cannot be used here: {exc}")
            context = await browser.new_context(
                viewport=VIEWPORT, accept_downloads=False,
                timezone_id=clock.zone().key, locale="en-GB",
                # The Chrome it is, without "Headless" in its name. That word
                # is turned away on sight by sites that would show the same
                # page to anybody's browser, which is the page wanted here.
                user_agent=_plain_agent(browser.version))
            page = await context.new_page()
            # Nothing is left waiting on a page's own alert or question.
            page.on("dialog", lambda dialog: asyncio.ensure_future(_dismiss(dialog)))
            return await asyncio.wait_for(_read(page, url, self.gate), READ_SECONDS)
        except asyncio.TimeoutError:
            log.warning("reading %s in the browser took more than %d seconds", url,
                        READ_SECONDS)
            return Reading(url=url, error=f"the page was still loading after {READ_SECONDS} "
                                          "seconds, so it was left")
        except Exception as exc:
            log.warning("a page could not be read in the browser", exc_info=True)
            return Reading(url=url, error=f"the browser failed ({_first_line(exc)})")
        finally:
            if browser is not None:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(browser.close(), 15)
            jail.cleanup()
