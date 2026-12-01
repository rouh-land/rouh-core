"""Opens the sign-in link the setup printed, in headless Chromium, as the owner would on their phone and
laptop; checks Rouh's greeting, takes pictures over the first seconds, sends a first message at a desk,
and that the link works once. Task 176, step 176-32 (proof)."""
import re, sys
from playwright.sync_api import sync_playwright

transcript, name, out = sys.argv[1], sys.argv[2], sys.argv[3]
text = re.sub(r"\x1b\[[0-9;]*m", "", open(transcript, encoding="utf-8", errors="replace").read())
links = re.findall(r"(https?://[^\s]+/(?:phone/in|setup)\?code=[A-Za-z0-9_-]+)", text)
assert links, "the setup printed no sign-in link"
link = links[-1]
base = link.split("/phone/in")[0].split("/setup")[0]
print("link:", re.sub(r"code=.*", "code=<hidden>", link))
problems = []
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: problems.append("script error: " + str(e)))
    pg.goto(link, wait_until="networkidle", timeout=90000)
    print("phone landed on", pg.url)
    for s in (1, 4, 10):
        pg.wait_for_timeout(1000 if s == 1 else (3000 if s == 4 else 6000))
        pg.screenshot(path=f"{out}/{name}-phone-{s}s.png")
    g = pg.get_by_text("I will be your Rouh")
    print("greeting in the page:", g.count(), "| visible:", g.first.is_visible() if g.count() else False)
    if g.count():
        print("greeting:", g.first.inner_text()[:200])
    cookies = ctx.cookies()
    again = b.new_context().new_page()
    again.goto(link, wait_until="networkidle", timeout=60000)
    print("the same link again lands on:", again.url)
    desk = b.new_context(viewport={"width": 1440, "height": 900})
    desk.add_cookies(cookies)
    d = desk.new_page()
    d.on("pageerror", lambda e: problems.append("script error (desk): " + str(e)))
    d.goto(base + "/", wait_until="networkidle", timeout=60000)
    d.wait_for_timeout(4000)
    print("desk landed on", d.url)
    d.screenshot(path=f"{out}/{name}-desk.png")
    try:
        box = d.get_by_role("textbox", name="Message to Rouh")
        box.fill("Gmail please. How do I start?")
        box.press("Enter")
        d.get_by_text("Gmail please. How do I start?").first.wait_for(timeout=30000)
        d.wait_for_timeout(8000)
        print("first message sent at a desk")
    except Exception as e:
        problems.append("desk message: " + str(e).splitlines()[0])
    d.screenshot(path=f"{out}/{name}-desk-answered.png")
    b.close()
print("problems:", problems or "none")
