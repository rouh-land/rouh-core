"""Makes the recovery page's prototype out of the page itself (guard/rescue/page.py), with made-up values.

    python3 designs/rescue/build.py     writes designs/rescue/a-way-in/index.html

Every state is a real whole page in a frame of its own; the strip on top picks one. ``#<state>``
opens one alone, which is what the screenshots are taken of.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from guard.rescue import page as p  # noqa: E402

T = 1798300800
WORKED = {"label": "Rouh 1.32.4", "said": "Opened {at}", "at": T - 86400 * 2, "mark": "good"}
BROKE = {"label": "Rouh 1.32.5, running now", "said": "Installed {at}, did not open", "at": T - 5400, "mark": "bad"}
BACK = {"ok": True, "label": "Rouh 1.32.4"}
DOWN = {**BROKE, "label": "Rouh 1.32.5, the version it is on"}
UNSAFE = "Going back is not safe now. The version now running changed how your data is kept, and the older one could not use it."
base = {"name": "Juniper", "running": True, "newer": "Rouh 1.32.6", "broken": False, "mark": "m"}
broken = {**base, "broken": True, "main": "back", "back": BACK, "trail": [WORKED, BROKE],
          "headline": "Rouh’s screen does not open since the last update",
          "lead": ""}
STATES = {
    "does-not-open": p.home(broken, token="t"),
    "back-does-not-fit": p.home({**broken, "main": "update", "back": {"ok": False, "why": "Going back is not safe now. The version now running changed how your data is kept, and the older one could not use it."},
                                 "lead": ""}, token="t"),
    "works": p.home({**base, "main": "open", "back": BACK, "headline": "Rouh works", "lead": "",
                     "trail": [WORKED, {"label": "Rouh 1.32.5, running now", "said": "Opened {at}", "at": T - 5400, "mark": "good"}]}, token="t"),
    # The same release twice, told apart by what the newer has more; and on the newest version there is.
    "works-one-release": p.home({**base, "main": "open", "newer": "", "headline": "Rouh works", "lead": "It is on the newest version, Rouh 1.32.5.",
                                 "back": {"ok": True, "label": "Rouh 1.32.5 without “The shopping list keeps what you ticked off”", "until": T - 5460},
                                 "trail": [{**WORKED, "label": "Rouh 1.32.5"}, {"label": "Rouh 1.32.5, running now", "said": "Opened {at}", "at": T - 5400, "mark": "good",
                                           "new": "New in it: “The shopping list keeps what you ticked off”"}]}, token="t"),
    "sure-back-one-release": p.sure({**base, "back": {"ok": True, "label": "Rouh 1.32.5 without “The shopping list keeps what you ticked off”", "until": T - 5460}}, "back", token="t"),
    "put-itself-back": p.home({**base, "main": "open", "back": None, "headline": "Rouh works, on the version before",
                               "lead": "Rouh went back by itself. Nothing was lost. The version that did not open is not installed again by itself.",
                               "trail": [{"label": "Rouh 1.32.5", "said": "Installed {at}, did not open", "at": T - 5400, "mark": "bad"},
                                         {"label": "Rouh 1.32.4, running now", "said": "Opened {at}", "at": T - 5000, "mark": "good"}]}, token="t"),
    "back-again": p.home({**base, "main": "open", "newer": "", "headline": "Rouh works, and is back on Rouh 1.32.4", "lead": "Nothing was lost. The version you left is not installed again by itself.",
                          "trail": [{"label": "Rouh 1.32.5", "said": "Installed {at}, did not open", "at": T - 5400, "mark": "bad"},
                                    {"label": "Rouh 1.32.4, running now", "said": "Opened {at}", "at": T - 200, "mark": "good"}]}, token="t"),
    "first-version": p.home({**broken, "back": None, "newer": "", "main": "restart", "headline": "Rouh’s screen does not open",
                             "lead": "There is no earlier version to go back to and no newer one yet. Rouh looks for a repaired one every ten minutes and takes it by itself.",
                             "trail": [BROKE]}, token="t"),
    "not-running": p.home({**broken, "running": False, "trail": [WORKED, DOWN], "headline": "Rouh is not running", "lead": "It stopped right after it started."}, token="t"),
    "nothing-fits": p.home({**broken, "main": "restart", "newer": "", "back": {"ok": False, "why": UNSAFE},
                            "lead": "There is no newer version yet. Rouh looks for a repaired one every ten minutes and takes it by itself."}, token="t"),
    "going-back-failed": p.home({**broken, "main": "update"}, token="t", said="Going back did not work. Nothing was changed.", wrong=True),
    "data-away": p.simple("Rouh’s data does not answer", "A new sign-in needs it. A browser that was already signed in can still use this page. If it stays so, restart the computer Rouh runs on.", name="Juniper", button="Try again"),
    "sure-back-warned": p.sure({**broken, "back": {**BACK, "warn": "The version now running also rewrote some of your data, and the older one may show that part wrongly. Nothing is erased."}}, "back", token="t"),
    "wrong-password": p.sign_in(name="Juniper", step="password", email="alex@example.com", said="That email and password do not sign the owner of this Rouh in.", wrong=True),
    "nothing-repairs": p.home({**base, "running": False, "broken": True, "newer": "", "main": "restart", "headline": "Rouh is not running",
                               "lead": "The part that changes versions does not answer either. Starting again often helps.", "trail": []}, token="t"),
    "failed": p.home(broken, token="t", said="The update could not be fetched: rouh.land did not answer. Nothing was changed.", wrong=True),
    "sure-back": p.sure(broken, "back", token="t"),
    "sure-update": p.sure(broken, "update", token="t"),
    "sure-restart": p.sure(broken, "restart", token="t"),
    "going": p.going({**base, "going": {"title": "Rouh is going back to Rouh 1.32.4", "step": "Checking that your data fits the older version.", "since": T, "takes": "one to five minutes"}}),
    "report": p.report(base, "Rouh’s screen: did not open\nRouh itself: running\nWhat was seen: TypeError: null is not an object\nRouh 1.32.4: Opened 24 December 2026, 14:00 UTC\nRouh 1.32.5, running now: Installed 26 December 2026, 14:30 UTC, did not open\nRuns on: Linux, x86_64; recovery part 1.3.0", token="t"),
    "sent": p.simple("The report is sent", "Rouh’s makers answer to your sign-in email.", name="Juniper", button="Back to the recovery page"),
    "report-kept": p.simple("The report is saved", "Rouh’s makers could not be reached just now. Rouh sends it when it runs and can reach them.", name="Juniper", button="Back to the recovery page"),
    "sign-in": p.sign_in(name="Juniper", other=True),
    "code": p.sign_in(name="Juniper", step="code", email="alex@example.com"),
    "wrong-code": p.sign_in(name="Juniper", step="code", email="alex@example.com", said="That code is not right, or is too old. The newest email has the right one.", wrong=True),
    "password": p.sign_in(name="Juniper", step="password"),
    "starting": p.not_running({"name": "Juniper", "starting": True}),
    "stopped": p.not_running({"name": "Juniper", "starting": False, "step": "It stopped and could not start again."}),
}
# The message Rouh's own dead page puts in its place (rouh/templates/rouh/index.html), kept beside it here.
dead = HERE / "dead-screen.html"
if dead.is_file():
    STATES["dead-screen"] = dead.read_text()

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Recovery page, every state</title><style>
:root{color-scheme:dark light}body{margin:0;font:14px/1.4 system-ui,sans-serif;background:Canvas;color:CanvasText;display:flex;flex-direction:column;height:100vh;height:100dvh}
nav{display:flex;gap:8px;align-items:center;padding:8px 12px;border-bottom:1px solid GrayText}label{flex:none}select{font:inherit;min-height:44px;min-width:0;flex:1}iframe{flex:1;border:0;width:100%%}
.about{margin:0;padding:8px 12px;border-bottom:1px solid GrayText}body.alone nav,body.alone .about{display:none}</style></head><body><nav><label for="s">State</label><select id="s"></select></nav><p class="about">A way into a Rouh that does not need Rouh. Pick a state above: each one is the real page, whole, with made-up values. Add #and the state’s name to the address to see one alone.</p><iframe id="f" title="The recovery page"></iframe>
<script>var STATES=%s;var s=document.getElementById('s'),f=document.getElementById('f');
Object.keys(STATES).forEach(function(k){var o=document.createElement('option');o.value=o.textContent=k;s.appendChild(o)});
function go(){var k=decodeURIComponent(location.hash.slice(1));if(STATES[k]){document.body.classList.add('alone');s.value=k}f.srcdoc=STATES[s.value]}
window.show=function(k){s.value=k;f.srcdoc=STATES[k]};s.onchange=function(){f.srcdoc=STATES[s.value]};window.onhashchange=go;go()</script></body></html>"""
# A press in the prototype opens the state it leads to, as the real page would.
WALK = """<script>(function(){var TO={'/recover':'does-not-open','/recover/back':'sure-back','/recover/update':'sure-update','/recover/restart':'sure-restart',
'/recover/report':'report','/recover/sign-in':'sign-in','/recover/sign-in?with=password':'password','/':'works'};
function go(k,e){e.preventDefault();parent.show(k)}
document.addEventListener('click',function(e){var a=e.target.closest('a');if(a)go(TO[a.getAttribute('href').replace(/&.*/,'')]||'sign-in',e)});
document.addEventListener('submit',function(e){var f=e.target,w=f.getAttribute('action'),s=f.querySelector('[name=step]');
go(w==='/recover/report'?'sent':s?(s.value==='email'?'code':'does-not-open'):'going',e)});}());</script>"""
out = HERE / "a-way-in" / "index.html"
# The page follows Rouh's state by asking it; a prototype has nothing to ask.
clean = {k: v.replace("setInterval(function () {\n    fetch('/recover/state'", "0 && setInterval(function () {\n    fetch('/recover/state'").replace("</body>", WALK + "</body>") for k, v in STATES.items()}
out.write_text(PAGE % json.dumps(clean).replace("</", "<\\/"))
print(out, len(STATES), "states")
