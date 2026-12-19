"""Builds designs/ideas/a-rows/index.html, the one direction, from the page that ships (rouh/static/ideaspage.js and .css)
and rouh/ideas.json, with a stand-in for /api/ideas and made-up connection states. Run: python3 designs/ideas/build.py"""
import json, pathlib
root = pathlib.Path(__file__).resolve().parents[2]
here = pathlib.Path(__file__).parent
data = json.loads((root / "rouh/ideas.json").read_text())
names = {"google": "Google", "hue": "Philips Hue", "dreame": "the robot vacuum"}
state = {"google": ("off", "Not connected"), "hue": ("live", "Connected"), "dreame": ("unknown", "Status unknown")}
ideas = []
for i in data["ideas"]:
    needs = [{"key": n, "name": names.get(n, n), "kind": state.get(n, ("live",))[0], "words": state.get(n, ("live", "Connected"))[1], "lesson": {"google": "google", "hue": "lights", "dreame": "vacuum"}.get(n, "")} for n in i["needs"]]
    j = dict(i); j["needs"] = needs; j["ready"] = all(n["kind"] == "live" for n in needs); ideas.append(j)
payload = {"title": data["title"], "intro": data["intro"], "more": data["more"], "groups": data["groups"],
           "glyphs": data["glyphs"], "ideas": ideas, "hidden": {"daily-quiz": 1}}
css = (root / "rouh/static/ideaspage.css").read_text()
js = (root / "rouh/static/ideaspage.js").read_text()
html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ideas - prototype</title>
<style>
:root {{ color-scheme: dark; --bg:#0a0c10; --panel:#12161c; --line:#232a34; --line-soft:#1b2129; --text:#e7ecf3; --dim:#8d9aac;
  --dimmer:#6f7b8b; --accent:#5ec2ff; --accent-ink:#04121c; --accent-soft:rgba(94,194,255,.14); --good:#57d9a3; --warn:#f2b45e;
  --focus:#ffd76a; --shadow:0 1px 2px rgba(0,0,0,.5),0 12px 30px rgba(0,0,0,.35); --radius:14px; --radius-s:9px;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }}
@media (prefers-color-scheme: light) {{ :root {{ color-scheme: light; --bg:#f4f6f9; --panel:#ffffff; --line:#d5dbe3; --line-soft:#e4e8ee;
  --text:#111821; --dim:#4f5b6b; --dimmer:#5f6b7a; --accent:#0b6aa8; --accent-ink:#ffffff; --accent-soft:rgba(11,106,168,.10);
  --good:#137a4f; --warn:#8a5600; --focus:#b07800; --shadow:0 1px 2px rgba(0,0,0,.08),0 12px 30px rgba(0,0,0,.12); }}
  .ide-view {{ --ide-row-hover: rgba(0,0,0,.045); }} }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; background: var(--bg); color: var(--text); font-family: var(--sans); }}
.layer {{ display: flex; flex-direction: column; min-height: 100vh; max-width: 980px; margin: 0 auto; padding: 0 20px; }}
.run-head {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 0 10px; }}
.run-head h1 {{ margin: 0; font-size: 18px; }}
.layer-x {{ width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--line); background: var(--panel); color: var(--text);
  font-size: 22px; cursor: pointer; }}
.layer-x:focus-visible {{ outline: 2px solid var(--focus); outline-offset: 2px; }}
.chatlog {{ position: fixed; left: 16px; bottom: 16px; max-width: min(420px, calc(100vw - 32px)); padding: 12px 14px; border-radius: 12px;
  background: var(--panel); border: 1px solid var(--accent); font-size: 13.5px; z-index: 9; }}
@media (max-width: 640px) {{ .layer {{ padding: 0 16px; }} }}
{css}
</style></head>
<body>
<article id="ideasView" class="layer ide-view" aria-label="Ideas">
  <div class="run-head"><h1>Ideas</h1><button class="layer-x" type="button" aria-label="Close and go back to the canvas">&times;</button></div>
  <div class="ide-wrap"><div id="ideasBody" class="ide-body"></div></div>
</article>
<div id="chatlog" class="chatlog" role="status" hidden></div>
<script>
var DATA = {json.dumps(payload, ensure_ascii=False)};
var realFetch = window.fetch;
window.fetch = function (path, opts) {{
  var json = path === '/api/ideas' ? DATA : (function () {{ var b = JSON.parse(opts.body); if (b.hidden) DATA.hidden[b.idea] = 1; else delete DATA.hidden[b.idea]; return {{ hidden: DATA.hidden }}; }})();
  return Promise.resolve({{ ok: true, status: 200, json: function () {{ return Promise.resolve(JSON.parse(JSON.stringify(json))); }} }});
}};
window.RouhIdeasHost = {{
  start: function (say, send) {{ var c = document.getElementById('chatlog'); c.hidden = false;
    c.textContent = (send ? 'A new chat opened and sent: ' : 'A new chat opened with this in its box: ') + say; return true; }},
  lesson: function (id) {{ var c = document.getElementById('chatlog'); c.hidden = false; c.textContent = 'The Guide opened its tip: ' + id; }},
  connected: function () {{ return !/offline/.test(location.hash); }},
  address: function () {{}}
}};
</script>
<script>{js}</script>
<script>window.RouhIdeas.shown((location.hash.match(/idea=([a-z0-9-]+)/) || [])[1]);</script>
</body></html>
"""
out = root / "designs/ideas/a-rows/index.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(html)
print(out, len(html))
