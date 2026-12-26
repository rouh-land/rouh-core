"""Builds designs/add-connection/a-one-column/index.html, the one direction, from the page that ships (rouh/static/addconnectionpage.js and .css), with a
stand-in for its server and made-up data. The states are its menu at the foot. Run: python3 designs/add-connection/build.py"""
import json, pathlib
here = pathlib.Path(__file__).parent
cat = {"id": "home", "name": "Home Automations", "example": "Such as: my Sonos speakers, so I can say play music in the kitchen"}
base = {"category": cat, "may": True, "ai": None, "build": None, "uses": "It starts right away and uses your Claude plan.", "state": "none", "id": "", "words": "", "changes": [],
        "look": None, "said": "", "recent": []}
yes = {"answer": "yes", "headline": "Yes, Rouh can play and control your Sonos speakers.",
       "get": ["Play, pause and change the volume in any room by asking", "Group rooms, such as kitchen and living room together",
               "Ask what is playing and where"],
       "how": "Through Sonos's own sign-in: you approve Rouh once on their page, and it then controls the speakers over the internet.",
       "need": ["Your Sonos account", "A free developer key from Sonos, which the page will show you how to get"],
       "risks": ["Sonos may limit how often Rouh can ask", "Searching a music service by voice may need that service connected too"],
       "here": None, "ask": ""}
words = "My Sonos speakers, so I can say play music in the kitchen"
past = [{"title": "Sonos speakers", "state": "building", "state_name": "Being built", "href": "#"},
        {"title": "Heat pump in the garage", "state": "landed", "state_name": "Ready", "href": "#"},
        {"title": "Old doorbell camera", "state": "failed", "state_name": "Not built", "href": "#"}]
def st(**k): return {**base, **k}
DATA = {
 "ask": st(), "ask-past": st(recent=past),
 "looking": st(state="looking", words=words),
 "yes": st(state="ready", id="a", words=words, look=yes),
 "changed": st(state="ready", id="b", words=words, changes=["Only the kitchen and the living room", "And never after ten at night", "The living room quieter than the kitchen"],
   look={**yes, "headline": "Yes: those two rooms, quiet after ten, and the living room lower.",
     "reply": "Lower means Rouh sets the living room a step below the kitchen each time it plays.",
     "get": ["Play, pause and change the volume in the kitchen and the living room", "Nothing starts by itself after ten at night"]}),
 "partly": st(state="ready", id="c", words="My old doorbell camera, show me who rang", look={**yes, "answer": "partly",
   "headline": "In part: Rouh can tell you that somebody rang, but not show the picture.", "get": ["A message when somebody rings"],
   "how": "Through the smart home hub the doorbell is already in.", "need": [], "risks": ["The maker keeps the picture inside its own app"]}),
 "already": st(state="ready", id="d", words="Philips Hue lights", look={**yes, "answer": "already", "headline": "Rouh already connects to Philips Hue.",
   "get": ["Turn lights on and off, by room or all together", "Set scenes and colours"], "how": "", "need": ["Your Hue account"], "risks": [],
   "here": {"name": "Philips Hue", "href": "#"}}),
 "no": st(state="ready", id="e", words="Read the display of my 1998 oven", look={**yes, "answer": "no", "headline": "No, this oven has nothing Rouh could connect to.",
   "get": [], "how": "It has no network, app or signal.", "need": [], "risks": [], "ask": "You could ask for a smart plug that tells you when the oven is on."}),
 "unclear": st(state="ready", id="f", words="the thing in the hall", look={**yes, "answer": "unclear", "headline": "Rouh cannot tell what this is yet.",
   "get": [], "how": "", "need": [], "risks": [], "ask": "What is its maker and model?"}),
 "no-ai": st(ai={"why": "Rouh needs an AI to look at this, and none is connected.", "href": "#", "link": "Connect one"}),
 "no-build": st(state="ready", id="g", words=words, look=yes, build={"why": "This Rouh is set up without the part that changes its own code, so it cannot build connections. Whoever set this Rouh up can add that part.", "href": "", "link": ""}),
 "no-build-ask": st(build={"why": "This Rouh is set up without the part that changes its own code, so it cannot build connections. Whoever set this Rouh up can add that part.", "href": "", "link": ""}),
 "not-admin": st(may=False, build={"why": "Only an administrator of this Rouh can add a connection. Tell yours what you would like connected.", "href": "", "link": ""}),
 "failed": st(state="failed", words=words, said="Rouh could not work it out: the AI did not answer in time."),
 "long": st(state="ready", id="h", words=(words + ". ") * 30, look=yes),
}
css, js = (here.parents[1] / "rouh/static/addconnectionpage.css").read_text(), (here.parents[1] / "rouh/static/addconnectionpage.js").read_text()
html = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Add another - prototype</title><style>
:root { color-scheme: dark; --bg:#0a0c10; --panel:#12161c; --panel-2:#171c24; --line:#232a34; --line-soft:#1b2129; --text:#e7ecf3; --dim:#8d9aac;
  --accent:#5ec2ff; --accent-ink:#04121c; --good:#57d9a3; --warn:#f2b45e; --bad:#ff7a70; }
@media (prefers-color-scheme: light) { :root { color-scheme: light; --bg:#f6f7f9; --panel:#ffffff; --panel-2:#e9edf2; --line:#cfd6df;
  --line-soft:#e0e5eb; --text:#121821; --dim:#4f5b6b; --accent:#0a66a6; --accent-ink:#ffffff; --good:#137a4f; --warn:#8a5a00; --bad:#b3261e; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
main { max-width: 760px; margin: 0 auto; padding: 16px 16px 40px; }
.back { color: var(--accent); min-height: 44px; display: inline-flex; align-items: center; text-decoration: none; }
h3 { margin: 0 0 12px; font-size: 20px; }
.ctl { border: 1px solid var(--line); background: var(--panel); color: var(--text); font: inherit; cursor: pointer; }
.ctl.primary { background: var(--accent); border-color: var(--accent); color: var(--accent-ink); }
.states { margin-top: 48px; padding-top: 12px; border-top: 1px solid var(--line); display: flex; flex-wrap: wrap; gap: 0 14px; }
.states a { color: var(--dim); min-height: 44px; display: inline-flex; align-items: center; }
</style><style>""" + css + """</style></head><body><main><a class="back" href="#ask">Connections</a><h3>Add a connection</h3>
<div id="addConnectionBody"></div><nav class="states" aria-label="States of this prototype"></nav></main><script>
var DATA = """ + json.dumps(DATA, ensure_ascii=False) + """;
var AT = location.hash.slice(1) || 'ask';
window.fetch = function (url, o) {
  var b = o && o.body ? JSON.parse(o.body) : null, got;
  if (b && /password/i.test(b.words || b.change || '')) return Promise.resolve({ status: 400, ok: false, json: function () {
    return Promise.resolve(Object.assign({ error: "That looks like it holds a password. Take it out: you add keys and passwords on the connection's own page once it is built." }, DATA[AT])); } });
  if (b && b.do === 'look') { AT = 'looking'; setTimeout(function () { AT = b.change ? 'changed' : 'yes'; }, 1500); }
  if (b && b.do === 'reset') AT = 'ask';
  if (b && b.do === 'build') AT = 'ask-past';
  got = JSON.parse(JSON.stringify(DATA[AT]));
  if (b && b.do === 'look') got.words = b.words || got.words;
  if (b && b.do === 'build') got.started = { title: 'Sonos speakers', said: 'About 40 minutes. Rouh tells you when it is done, and then it is in Connections.', href: '#' };
  return Promise.resolve({ status: 200, ok: true, json: function () { return Promise.resolve(got); } });
};
Object.keys(DATA).forEach(function (k) { var a = document.createElement('a'); a.href = '#' + k; a.textContent = k; document.querySelector('.states').appendChild(a); });
</script><script>""" + js + """</script><script>
function show() { AT = location.hash.slice(1) || 'ask'; window.RouhAddConnection.hidden(); window.RouhAddConnection.shown('home'); }
addEventListener('hashchange', show); show();
</script></body></html>"""
(here / "a-one-column/index.html").write_text(html)
