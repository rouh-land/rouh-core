"""Opens this Rouh's screen in a real browser, as its owner, and presses something on it.

Part of the protected core (guard/README.md, "A change counts once its screen opened"). Run by
``opened.py`` as a program of its own, as a user that can write nothing of the guard's, with one line of JSON
on standard input: ``{"at": "http://core:8021", "session": "...", "before": ["/tasks", ...]}``. It prints one
line, ``ROUH-OPENED {json}``: ``opened`` true or false with ``why`` in words, or null when no browser could be
had at all, which says nothing about Rouh.

It looks as a person does and changes nothing: every request that would write is refused before it leaves the
browser, and so is the page's live line, so nothing is sent, marked as read or answered. A screen counts as open when

1. the page came, and with it every script and style it names;
2. where the page says so itself (``rouhStarted``, the last line its code runs), its code ran to the end;
3. a button that is really on top of the screen answers a press: what it opens opens, or the page changes.

On a phone's screen and on a computer's. Then one more page of its own menu, which counts only against a
version on which that same page opened before.
"""
from __future__ import annotations

import contextlib
import json
import re
import sys
from urllib.parse import urlsplit

CHROMIUM = "/usr/bin/chromium"
SIZES = (("a phone", 390, 844, True), ("a computer", 1440, 900, False))
#: How long the page's code may take to run to its end, and how many buttons are tried.
START, PRESSES = 45, 10

BUTTONS = """() => {
  const on = b => { const r = b.getBoundingClientRect(); if (r.width < 12 || r.height < 12 || b.disabled) return null;
    const x = r.left + r.width / 2, y = r.top + r.height / 2; if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return null;
    const top = document.elementFromPoint(x, y); return top && (b === top || b.contains(top)) ? { x, y } : null; };
  const rank = b => b.hasAttribute('aria-expanded') ? 0 : 1;
  return [...document.querySelectorAll('button, [role=button], summary')].filter(b => !b.closest('#notOpened, #rouhDead')).sort((a, b) => rank(a) - rank(b))
    .map((b, i) => { const p = on(b); if (!p) return null; b.setAttribute('data-open-check', i); return { i, ...p }; }).filter(Boolean).slice(0, %d);
}""" % PRESSES
WATCH = """() => { window.__changes = 0; if (window.__seen) window.__seen.disconnect();
  window.__seen = new MutationObserver(m => { window.__changes += m.length; });
  window.__seen.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'hidden', 'aria-expanded', 'open', 'aria-pressed', 'aria-selected', 'aria-hidden'] }); }"""


def press(page) -> str:
    """"" when a button on the screen answered; else what was tried, in words."""
    found = page.evaluate(BUTTONS)
    if not found:
        text = page.evaluate("() => (document.body.innerText || '').trim().length")
        return "there is nothing on the screen that can be pressed" + ("" if text else ": it is empty")
    for b in found:
        page.evaluate(WATCH)
        page.wait_for_timeout(500)
        still = page.evaluate("() => window.__changes")
        was = page.evaluate("i => { const b = document.querySelector(`[data-open-check=\"${i}\"]`); return b && b.getAttribute('aria-expanded'); }", b["i"])
        page.evaluate(WATCH)
        page.mouse.click(b["x"], b["y"])
        for _ in range(8):
            page.wait_for_timeout(250)
            now = page.evaluate("i => { const b = document.querySelector(`[data-open-check=\"${i}\"]`); return b && b.getAttribute('aria-expanded'); }", b["i"])
            if was is not None and now != was:
                return ""
            if was is None and page.evaluate("() => window.__changes") > still * 6 + 1:
                return ""
        page.keyboard.press("Escape")
    return f"nothing on the screen answers a press ({len(found)} buttons were tried)"


def text(page) -> str:
    """The page's own text, from the page as it stands and never as the answer to a request: the browser lets go of
    an answer when it needs the room or the page loads itself again, and the look then learned nothing, every time."""
    for _ in range(3):
        try:
            return page.content()
        except Exception:  # noqa: BLE001 - it is loading itself again
            page.wait_for_timeout(1500)
    return page.content()


def look(browser, base: str, session: str, path: str, size, pressing: bool = True) -> str:
    """"" when this screen opened; else why not."""
    name, w, h, touch = size
    origin = base.rstrip("/")
    ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=touch, is_mobile=touch, service_workers="block")
    try:
        ctx.add_cookies([{"name": "rouh_session", "value": session, "url": origin}])
        page = ctx.new_page()
        errors, missing = [], []
        page.on("pageerror", lambda e: errors.append(str(e).splitlines()[0][:200]))
        ours = urlsplit(origin).netloc

        def came(r):
            if r.status >= 400 and urlsplit(r.url).netloc == ours and r.request.resource_type in ("script", "stylesheet"):
                missing.append(urlsplit(r.url).path.rsplit("/", 1)[-1])
        page.on("response", came)
        page.route("**/*", lambda route: route.continue_() if route.request.method in ("GET", "HEAD") and urlsplit(route.request.url).netloc in (ours, "")
                   or route.request.url.startswith(("data:", "blob:")) else route.abort())
        page.route_web_socket("**/*", lambda ws: None)
        r = page.goto(origin + path, wait_until="domcontentloaded", timeout=60_000)
        if r is None or r.status >= 400:
            return f"on {name}'s screen the page answered with an error ({r.status if r else 'nothing'})"
        if urlsplit(page.url).path.startswith(("/login", "/setup")):
            raise SignedOut(urlsplit(page.url).path)
        said = "; ".join(dict.fromkeys(errors))
        if "rouhStarted" in text(page):
            try:
                # Broken or missing scripts are given a third of the time a slow start gets: nothing more is coming.
                page.wait_for_function("() => window.rouhStarted === true", timeout=START * 1000 / 3)
            except Exception:  # noqa: BLE001 - not yet
                if not errors and not missing:
                    with contextlib.suppress(Exception):
                        page.wait_for_function("() => window.rouhStarted === true", timeout=START * 2000 / 3)
            if not page.evaluate("() => window.rouhStarted === true"):
                said = "; ".join(dict.fromkeys(errors))
                return (f"on {name}'s screen the page's own code stopped before its end"
                        + (f"; missing files: {', '.join(missing[:5])}" if missing else "") + (f": {said[:400]}" if said else ""))
        if missing:
            return f"on {name}'s screen the page is missing files it needs: {', '.join(missing[:5])}"
        if not pressing:
            return ""
        page.wait_for_timeout(1500)
        why = press(page)
        said = "; ".join(dict.fromkeys(errors))
        return f"on {name}'s screen {why}" + (f": {said[:400]}" if said else "") if why else ""
    finally:
        ctx.close()


class SignedOut(Exception):
    pass


def others(browser, base: str, session: str) -> list[str]:
    """The first pages its own menu leads to."""
    ctx = browser.new_context(service_workers="block")
    try:
        ctx.add_cookies([{"name": "rouh_session", "value": session, "url": base}])
        # In a page and never by Playwright's own request, which does not know where localhost is sent. Nothing but
        # the page's own text is asked for.
        page = ctx.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.resource_type == "document" else route.abort())
        r = page.goto(base + "/", wait_until="domcontentloaded", timeout=60_000)
        out = []
        for m in re.finditer(r'<a\b[^>]*\bhref="(/[a-z][a-z0-9/_-]*)"', text(page) if r and r.ok else ""):
            if m[1] not in out and not m[1].startswith(("/log", "/static", "/one", "/setup", "/recover")):
                out.append(m[1])
        return out[:2]
    finally:
        ctx.close()


def main() -> int:
    ask = json.loads(sys.stdin.readline())
    out: dict = {"opened": None, "why": "", "screens": []}
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            # localhost, as Rouh answers to it everywhere, sent to where the core really is.
            to = urlsplit(ask["at"])
            base = f"http://localhost:{to.port or 80}"
            browser = p.chromium.launch(executable_path=ask.get("chromium") or CHROMIUM, args=[
                "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--no-proxy-server",
                f"--host-resolver-rules=MAP localhost {to.hostname}"])
            try:
                why = ""
                for size in SIZES:
                    why = look(browser, base, ask["session"], "/", size)
                    if why:
                        break
                if not why:
                    for path in others(browser, base, ask["session"]):
                        bad = look(browser, base, ask["session"], path, SIZES[1], pressing=False)
                        if not bad:
                            out["screens"].append(path)
                        elif path in (ask.get("before") or []):
                            why = f"the page {path} opened before and does not now: {bad}"
                            break
                out.update(opened=not why, why=why)
            finally:
                browser.close()
    except SignedOut as exc:
        out["why"] = f"the browser was sent to {exc} instead of the screen"
    except Exception as exc:  # noqa: BLE001 - no browser, no answer: nothing was learned about Rouh
        out["why"] = f"the browser could not look: {type(exc).__name__}: {str(exc).splitlines()[0][:300]}"
    print("ROUH-OPENED " + json.dumps(out), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
