#!/usr/bin/env python3
"""Builds the prototype a-phones/index.html from its parts: one self-contained file, no network requests.
The same body, styles and script are the Devices section of rouh/templates/rouh/index.html (data-section="devices"),
rouh/static/devicespage.css and devicespage.js: change them here, then copy. Since 5 December 2026 (step 218-13) the section
sits inside Rouh's own page and uses Rouh's tokens (app.css); TOKENS stands in for them here, with Anatomy's head above it."""
from pathlib import Path

here = Path(__file__).resolve().parent / "a-phones"
#: Rouh's own tokens (rouh/static/app.css, dark only) that the section reads, and Anatomy's section head.
TOKENS = """:root { color-scheme: dark; --bg: #0a0c10; --panel: #12161c; --panel-2: #171c24; --line: #232a34; --text: #e7ecf3;
  --dim: #8d9aac; --accent: #5ec2ff; --accent-ink: #04121c; --good: #57d9a3; --warn: #f2b45e; --bad: #ff7a70;
  --radius: 14px; --radius-s: 9px; --shadow: 0 1px 2px rgba(0,0,0,.5), 0 12px 30px rgba(0,0,0,.35);
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 var(--sans); }
.proto { width: min(100% - 24px, 820px); margin: 0 auto; padding: 16px 0; display: grid; gap: 14px; }
.proto-head { display: flex; align-items: baseline; gap: 12px; font-size: 15px; }
.proto-head a { color: var(--accent); text-decoration: none; }
.proto-head h3 { margin: 0; font-size: 16px; }"""
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Devices</title>
<style>{TOKENS}
{(here / "devicespage.css").read_text()}</style>
</head><body>
<div class="proto"><div class="proto-head"><a href="#">&lsaquo; Connections</a><h3>Devices</h3></div>
{(here / "body.inc").read_text()}</div>
<script>{(here / "fake.js").read_text()}</script>
<script>{(here / "devicespage.js").read_text()}</script>
</body></html>
"""
(here / "index.html").write_text(page)
print("wrote", here / "index.html")
