"""Builds the prototype (a-live/index.html) from the live view's own files, so the prototype and the wall are one
code: src/projector-live.css and src/projector-live.js, which go to rouh/static/ unchanged, and demo.js, a made-up
session. Run: python3 designs/projector-live/build.py"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
css = (HERE / "src" / "projector-live.css").read_text()
js = (HERE / "src" / "projector-live.js").read_text()
demo = (HERE / "demo.js").read_text()
page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wall live view</title>
<style>
:root {{
  color-scheme: dark;
  --ground: #000; --stage: #0b0f14; --line: #27313d; --ink: #eef2f7; --dim: #a3aebb; --faint: #7d8896;
  --accent: #5ec2ff; --accent-ink: #04121c; --warn: #f2b45e; --warn-ink: #1d1405;
  --u: min(1vw, 1.7778vh);
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "DejaVu Sans", Helvetica, Arial, sans-serif;
}}
/* The wall itself is always dark (a projector draws black as no light); a person's own light screen gets these. */
@media (prefers-color-scheme: light) {{
  :root:not([data-theme="dark"]) {{
    color-scheme: light;
    --ground: #f6f7f9; --stage: #ffffff; --line: #cfd6de; --ink: #0d1620; --dim: #45505c; --faint: #5d6874;
    --accent: #0b5f95; --accent-ink: #ffffff; --warn: #8a4b00; --warn-ink: #ffffff;
  }}
}}
* {{ box-sizing: border-box; }}
[hidden] {{ display: none !important; }}
html, body {{ margin: 0; height: 100%; }}
body {{ background: var(--ground); color: var(--ink); font-family: var(--sans); overflow: hidden; }}
.orb-stand {{ position: fixed; top: calc(1.6 * var(--u)); right: calc(2.2 * var(--u)); width: min(21vh, 20vw); height: min(21vh, 20vw);
  display: grid; place-items: center; z-index: 0; }}
.orb-stand svg {{ width: 100%; height: 100%; }}
.wall {{ display: none; }}
/* The resting wall's card, as projector.css draws it (only what the prototype needs to show one). */
.stage {{ position: relative; overflow: hidden; border-radius: calc(1.2 * var(--u)); background: var(--stage); border: 1px solid var(--line); }}
.card {{ position: absolute; inset: 0 0 auto 0; padding: calc(2 * var(--u)) calc(2.4 * var(--u)); display: grid; gap: calc(1.2 * var(--u)); }}
.card h1 {{ margin: 0; font-size: calc(1.9 * var(--u)); line-height: 1.2; }}
.card p {{ margin: 0; font-size: calc(1.3 * var(--u)); color: var(--dim); line-height: 1.4; }}
.card .pic {{ aspect-ratio: 4 / 3; border-radius: calc(.8 * var(--u)); background: var(--line); display: grid; place-items: center; color: var(--dim); font-size: calc(1.2 * var(--u)); }}
body.orb-off .orb-stand {{ display: none; }}
{css}
@media (max-width: 700px) {{ .orb-stand {{ width: 30vw; height: 30vw; left: 50%; right: auto; transform: translateX(-50%); }} }}
</style>
</head>
<body class="liveview">
<div class="orb-stand" aria-hidden="true">
  <svg viewBox="0 0 100 100"><defs><radialGradient id="g"><stop offset="0" stop-color="#fff"/><stop offset=".18" stop-color="#9fe8ff"/>
  <stop offset=".5" stop-color="#2bb3c9" stop-opacity=".35"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient></defs>
  <circle cx="50" cy="50" r="48" fill="url(#g)"/>
  <g stroke="#3fc6d6" stroke-width="3" stroke-linecap="round" fill="none" opacity=".85">
  <path d="M50 50 C44 38 42 28 36 16"/><path d="M50 50 C60 44 70 44 82 42"/><path d="M50 50 C58 60 62 70 70 82"/>
  <path d="M50 50 C40 56 30 58 18 62"/></g><circle cx="50" cy="50" r="4" fill="#fff"/></svg>
</div>
<main class="wall" id="wall"><section class="stage" aria-label="What Rouh put on screen">
  <article class="card"><h1>A field mouse</h1><div class="pic">[picture Rouh drew]</div>
  <p>Wood mice live in hedges and woods across Europe and come indoors in winter.</p></article></section></main>
<main class="live-root" id="live" aria-label="The voice, live"></main>
<script>
{js}
</script>
<script>
{demo}
</script>
<script>
if (/card/.test(location.hash)) document.body.classList.add('card-up');
if (/orboff/.test(location.hash)) document.body.classList.add('orb-off');
window.ProjectorLive.start(document.getElementById('live'), {{ source: window.PROJECTOR_LIVE_DEMO }});
</script>
</body>
</html>
"""
(HERE / "a-live" / "index.html").write_text(page)
print("built", HERE / "a-live" / "index.html")
