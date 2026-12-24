"""Builds designs/rmail/a-boxes/index.html, the one direction, from the page's own script and styles (beside it until the
page shipped, `rouh/static/rmailpage.*` since) and made-up mail (`fake.js`). Run: python3 designs/rmail/build.py"""
import pathlib
root = pathlib.Path(__file__).resolve().parents[2]
here = pathlib.Path(__file__).parent / "a-boxes"
def part(name):
    ships = root / "rouh/static" / name
    return (ships if ships.exists() else here / name).read_text()
html = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rmail - prototype</title>
<style>
:root { color-scheme: dark; --bg:#0a0c10; --panel:#12161c; --panel-2:#171c24; --line:#232a34; --line-soft:#1b2129; --text:#e7ecf3; --dim:#8d9aac;
  --accent:#5ec2ff; --accent-ink:#04121c; --accent-soft:rgba(94,194,255,.14); --good:#57d9a3; --warn:#f2b45e; --bad:#ff7a70;
  --focus:#ffd76a; --focus-soft:rgba(255,215,106,.12); --shadow:0 1px 2px rgba(0,0,0,.5),0 12px 30px rgba(0,0,0,.35); --radius:14px; --radius-s:9px; }
@media (prefers-color-scheme: light) { :root { color-scheme: light; --bg:#f4f6f9; --panel:#ffffff; --panel-2:#ffffff; --line:#d5dbe3; --line-soft:#e4e8ee;
  --text:#111821; --dim:#4f5b6b; --accent:#0b6aa8; --accent-ink:#ffffff; --accent-soft:rgba(11,106,168,.10);
  --good:#137a4f; --warn:#8a5600; --bad:#b3261e; --focus:#8a6100; --focus-soft:rgba(176,120,0,.14); --shadow:0 1px 2px rgba(0,0,0,.08),0 12px 30px rgba(0,0,0,.12); } }
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--bg); color: var(--text); font-family: -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }
.layer { display: flex; flex-direction: column; height: 100dvh; max-width: 900px; margin: 0 auto; padding: 0 20px 8px; }
.run-head { display: flex; align-items: center; justify-content: space-between; padding: 12px 0 8px; }
.run-head h1 { margin: 0; font-size: 18px; }
.layer-x { width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--line); background: var(--panel); color: var(--text); font-size: 22px; }
@media (max-width: 640px) { .layer { padding: 0 14px 6px; } }
""" + part("rmailpage.css") + """
</style></head>
<body>
<article id="rmlView" class="layer rml-view" aria-label="Rmail" tabindex="-1">
  <div class="run-head"><h1>Rmail</h1><button class="layer-x" type="button" aria-label="Close and go back to the canvas">&times;</button></div>
  <div class="rml-wrap"><div id="rmlBody" class="rml-body" tabindex="-1"></div><div id="rmlFoot" class="rml-foot" hidden></div></div>
</article>
<p id="stand" role="status" hidden style="position:fixed;left:16px;top:8px;margin:0;padding:10px 14px;border-radius:10px;background:var(--panel);border:1px solid var(--accent);font-size:14px"></p>
<script>""" + (here / "fake.js").read_text() + """</script>
<script>""" + part("rmailpage.js") + """</script>
<script>
function stand(words) { var p = document.getElementById('stand'); p.textContent = words; p.hidden = false; }
document.addEventListener('click', function (e) { var a = e.target.closest('a[download]'); if (a) { e.preventDefault(); stand(a.getAttribute('download') + ' is saved to your files.'); } }, true);
function place() { return location.hash.replace(/^#\\/?/, '').replace(/^~[a-z]+\\/?/, ''); }
window.addEventListener('hashchange', function () { if (place() !== window.NOW) window.RouhRmail.shown(place()); });
window.RouhRmailHost = { address: function (p) { window.NOW = p; history.pushState(null, '', '#/' + p); }, settings: function () { stand('Settings opens at Rouh\\'s own address, where a name is typed.'); } };
window.addEventListener('popstate', function () { window.RouhRmail.shown(place()); });
window.RouhRmail.shown(place());
document.getElementById('rmlView').focus();
</script>
</body></html>
"""
(here / "index.html").write_text(html)
print(len(html))
