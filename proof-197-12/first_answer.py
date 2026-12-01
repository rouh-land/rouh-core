"""Opens the sign-in link the setup printed, as the owner would, asks a first question and times
each part: the page signed in, the greeting, the first answer. Task 197, step 197-12 (proof).
Usage: first_answer.py TRANSCRIPT OUT"""
import os, re, sys, time
from playwright.sync_api import sync_playwright

transcript, out = sys.argv[1], sys.argv[2]
T0 = float(os.environ.get("T0") or time.time())
text = re.sub(r"\x1b\[[0-9;]*m", "", open(transcript, encoding="utf-8", errors="replace").read())
links = re.findall(r"(https?://[^\s]+/(?:phone/in|setup)[^\s]*code=[A-Za-z0-9_-]+)", text)
assert links, "the setup printed no sign-in link"
link = links[-1]


def stamp(what):
    line = f"{time.strftime('%H:%M:%S', time.gmtime())} {time.time() - T0:7.1f}s {what}"
    print(line)
    open(out + "/times.txt", "a").write(line + "\n")


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    stamp("browser: opening the sign-in link")
    pg.goto(link, wait_until="domcontentloaded", timeout=120000)
    stamp("browser: page loaded at " + re.sub(r"code=.*", "code=<hidden>", pg.url))
    box = pg.get_by_role("textbox", name="Message")
    box.wait_for(timeout=120000)
    stamp("browser: the message box is there")
    pg.screenshot(path=f"{out}/first-page.png")
    try:
        pg.get_by_text("I will be your Rouh").first.wait_for(timeout=30000)
        stamp("browser: the greeting is there")
    except Exception as e:
        stamp(f"browser: no greeting in 30 s ({type(e).__name__})")
    pg.wait_for_timeout(15000)  # the person reads the greeting and types (15 s)
    box.fill("PROOF-197-12 What can you do for me?")
    pg.get_by_role("button", name="Send message").click()
    stamp("browser: first question sent (after 15 s of the person reading and typing)")
    try:
        pg.get_by_text("Here is my first answer").first.wait_for(timeout=180000)
        stamp("browser: FIRST ANSWER on screen")
    except Exception as e:
        stamp(f"browser: no answer in 180 s ({type(e).__name__})")
    pg.screenshot(path=f"{out}/first-answer.png")
    open(out + "/page-text.txt", "w").write(pg.inner_text("body"))
    b.close()
