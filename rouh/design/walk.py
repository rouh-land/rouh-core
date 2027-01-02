#!/usr/bin/env python3
"""Somebody new does real things on a screen, and the presses are counted by the tool, never from memory.

One browser the size of a phone is held open; each command does one thing in it, says what it did and leaves a new
picture. The newcomer ("The newcomer" in critic.md) sees only the pictures. `report` writes what was counted, which
`tools/design/record.py ease` turns into the mark.

    PY=.venv-e2e/bin/python                                        anything with Playwright
    $PY rouh/design/walk.py open URL_OR_FILE --dir DIR [--user U --password P] [--wide]   holds the browser; run it in
                                                                   the background, one DIR for each newcomer
    $PY rouh/design/walk.py job DIR "the job, in plain words"      back to where it opened, and the count starts
    $PY rouh/design/walk.py tap DIR X Y --looking-for "..." [--guess]   a press at a point of the picture
    $PY rouh/design/walk.py type DIR "words"                       into the field that was pressed
    $PY rouh/design/walk.py scroll DIR down|up                     most of a screen
    $PY rouh/design/walk.py done DIR "what I see that tells me"    or: gaveup DIR "why"
    $PY rouh/design/walk.py report DIR                             every job: presses, guesses, scrolls, finished
    $PY rouh/design/walk.py close DIR

Each picture is DIR/now.png, one picture point to one point of the screen, so X and Y are read straight off it. A
field typed into counts as one press. Whoever reads the report checks that each finished job really ended in the right
place (`said`, and its last picture, DIR/<job number>.png) and sets `done` to false where it did not.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import Request, urlopen


def hold(a) -> int:
    from playwright.sync_api import sync_playwright

    at = Path(a.dir).resolve()
    at.mkdir(parents=True, exist_ok=True)
    conf = Path(__file__).with_name("fonts.conf")
    if sys.platform == "linux" and conf.is_file():
        os.environ.setdefault("FONTCONFIG_FILE", str(conf))
    start = a.target if "://" in a.target else Path(a.target).resolve().as_uri()
    jobs: list[dict] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        size = {"width": 1440, "height": 900} if a.wide else {"width": 390, "height": 844}
        ctx = browser.new_context(viewport=size, color_scheme="dark", has_touch=not a.wide)
        page = ctx.new_page()
        page.goto(start, wait_until="load", timeout=90000)
        if a.user and page.locator("input:visible").count():
            page.locator("input:visible").first.fill(a.user)
            if not page.locator("input[type=password]:visible").count():
                page.keyboard.press("Enter")
            word = page.locator("input[type=password]:visible")
            word.wait_for(timeout=60000)
            word.fill(a.password)
            page.keyboard.press("Enter")
            page.wait_for_timeout(8000)

        def shot() -> str:
            page.wait_for_timeout(a.settle)
            page.screenshot(path=str(at / "now.png"))
            return f"picture: {at / 'now.png'}"

        def act(c: dict) -> str:
            do = c["do"]
            if do == "job":
                page.goto("about:blank")
                page.goto(start, wait_until="load", timeout=90000)
                page.wait_for_timeout(a.settle * 3)
                jobs.append({"job": c["words"], "presses": 0, "guesses": 0, "scrolls": 0, "done": None, "path": []})
                return shot()
            if do == "report":
                (at / "report.json").write_text(json.dumps(jobs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
                return json.dumps(jobs, indent=1, ensure_ascii=False)
            if not jobs or jobs[-1]["done"] is not None:
                return "no job is open: start one with `job`"
            j = jobs[-1]
            if do == "tap":
                x, y = c["x"], c["y"]
                hit = page.evaluate("""([x, y]) => { let e = document.elementFromPoint(x, y);
                    e = e && (e.closest('button,a,input,select,textarea,summary,label,[role=button],[role=switch],[role=tab]') || e);
                    return e ? (e.getAttribute('aria-label') || e.innerText || e.placeholder || e.tagName).trim().replace(/\\s+/g, ' ').slice(0, 70) : ''; }""", [x, y])
                page.mouse.click(x, y)
                j["presses"] += 1
                j["guesses"] += 1 if c.get("guess") else 0
                j["path"].append({"pressed": hit, "at": [x, y], "looking_for": c.get("for", ""), "guess": bool(c.get("guess"))})
                return f"pressed: {hit or 'nothing'}\n{shot()}"
            if do == "type":
                # A field is filled anew; words on a page that is typed on (contenteditable) are added to.
                if not any(
                        f.evaluate("() => !!(document.activeElement && document.activeElement.isContentEditable)") for f in page.frames):
                    page.keyboard.press("ControlOrMeta+a")
                page.keyboard.type(c["words"])
                j["path"].append({"typed": c["words"]})
                return shot()
            if do == "scroll":
                way = 1 if c["words"] == "down" else -1
                page.mouse.move(size["width"] * (0.7 if a.wide else 0.5), size["height"] * 0.5)
                page.mouse.wheel(0, way * size["height"] * 0.75)
                j["scrolls"] += 1
                j["path"].append({"scrolled": c["words"]})
                return shot()
            j["done"], j["said"] = do == "done", c["words"]
            page.screenshot(path=str(at / f"{len(jobs)}.png"))
            return f"job {len(jobs)} is over: {j['presses']} press(es), {j['guesses']} guess(es), {j['scrolls']} scroll(s)"

        over = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - the library's name
                c = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if c["do"] == "close":
                    over.append(1)
                    said = "closed"
                else:
                    try:
                        said = act(c)
                    except Exception as exc:  # noqa: BLE001 - said to whoever asked, and the browser is kept
                        said = f"that did not work: {exc}"
                body = said.encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), H)
        (at / "port").write_text(str(server.server_port), encoding="utf-8")
        print(f"held: {start} in {at}", flush=True)
        while not over:
            server.handle_request()
        browser.close()
        (at / "port").unlink(missing_ok=True)
    return 0


def ask(where: str, **c) -> int:
    port = Path(where) / "port"
    for _ in range(120):
        if port.is_file():
            break
        time.sleep(0.5)
    else:
        sys.exit(f"Nothing is held in {where}: run `walk.py open ... --dir {where}` in the background first.")
    req = Request(f"http://127.0.0.1:{port.read_text()}/", data=json.dumps(c).encode(), method="POST")
    print(urlopen(req, timeout=180).read().decode())  # noqa: S310 - this machine's own
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open")
    o.add_argument("target")
    o.add_argument("--dir", required=True)
    o.add_argument("--user", default="")
    o.add_argument("--password", default="")
    o.add_argument("--wide", action="store_true")
    o.add_argument("--settle", type=int, default=700, help="how long a press is given before the picture, in ms")
    t = sub.add_parser("tap")
    t.add_argument("dir")
    t.add_argument("x", type=float)
    t.add_argument("y", type=float)
    t.add_argument("--looking-for", default="")
    t.add_argument("--guess", action="store_true")
    for name in ("job", "type", "scroll", "done", "gaveup"):
        s = sub.add_parser(name)
        s.add_argument("dir")
        s.add_argument("words")
    for name in ("report", "close"):
        sub.add_parser(name).add_argument("dir")
    a = ap.parse_args(argv)
    if a.cmd == "open":
        return hold(a)
    if a.cmd == "tap":
        return ask(a.dir, do="tap", x=a.x, y=a.y, guess=a.guess, **{"for": a.looking_for})
    return ask(a.dir, do=a.cmd, words=getattr(a, "words", ""))


if __name__ == "__main__":
    raise SystemExit(main())
