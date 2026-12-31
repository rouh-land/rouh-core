"""Makes the evolving screen's prototype out of the screen itself (guard/rescue/page.py), with made-up values.

    python3 designs/evolving/build.py     writes designs/evolving/a-new-tentacle/index.html

One whole page with the 3D packed in, so it opens from a file. ``#<state>`` holds it in one state, which is
what the screenshots are taken of: calm, untold, start, late, stopped, lost, ready.
"""
import base64
import gzip
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[1]
sys.path.insert(0, str(TOP))
from guard.rescue import page as p  # noqa: E402

CHANGES = {"changes": [
    {"what": "The shopping list keeps what you ticked off, and sorts it by shop", "from": "Shopping and errands", "chat": "chat-1", "icon": "🛒", "task": "12 The new kitchen"},
    {"what": "Reminders say the time in your own clock", "from": "Reminders", "chat": "chat-2", "icon": "⏰"},
    {"what": "The software Rouh runs on is brought up to date", "from": "Rouh’s nightly update"}], "more": 2}


def packed(path: Path) -> str:
    return base64.b64encode(gzip.compress(path.read_bytes(), 9, mtime=0)).decode()


html = p.evolving({"planned": True, "since": 35}, app=True)
html = html.replace("<body ", "<body data-held ", 1)
before = f"""<script>
var DATA = {json.dumps(CHANGES, ensure_ascii=False)}, state = location.hash.slice(1) || 'calm';
if (state === 'long') DATA.changes[0].what = 'The shopping list keeps what you ticked off for thirty days, sorts everything by the shop it comes from and the aisle it stands in, and tells you on the way home which two things are still missing.';
try {{ if (state === 'untold') localStorage.removeItem('rouh.evolving.what');
  else localStorage.setItem('rouh.evolving.what', JSON.stringify(Object.assign({{ at: Date.now() }}, DATA))); }} catch (e) {{}}
document.body.className = 'is-' + (state === 'untold' || state === 'long' ? 'calm' : state);
document.body.setAttribute('data-state', state === 'start' ? 'start' : 'calm');
function unpack(b) {{ return new Response(new Blob([Uint8Array.from(atob(b), function (c) {{ return c.charCodeAt(0); }})]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
  .then(function (x) {{ return import('data:text/javascript;charset=utf-8,' + encodeURIComponent(x)); }}); }}
var PACK = {{ orb: '{packed(p.ORB / "orb.js")}', three: '{packed(TOP / "rouh/static/three/three.module.min.js")}',
  rules: {json.dumps(json.loads((TOP / "rouh/static/orb-branching.json").read_text()))} }};
addEventListener('hashchange', function () {{ location.reload(); }});
</script>"""
html = html.replace("</main><script>", "</main>" + before + "<script>", 1)
html = html.replace(f"import('{p.ROOT}/orb/orb.js' + q)", "unpack(PACK.orb)").replace(f"import('{p.ROOT}/orb/three.js' + q)", "unpack(PACK.three)")
html = html.replace(f"'{p.ROOT}/orb/rules.json' ? fetch('{p.ROOT}/orb/rules.json'", "'' ? fetch(''").replace(": null]).then", ": PACK.rules]).then")
(HERE / "a-new-tentacle" / "index.html").write_text(html)
print("written", len(html))
