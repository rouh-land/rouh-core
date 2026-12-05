#!/usr/bin/env python3
"""Builds the prototype a-phones/index.html from its parts: one self-contained file, no network requests.
The same body, styles and script are rouh/templates/rouh/devices.html, rouh/static/devicespage.css and devicespage.js: change them here, then copy."""
from pathlib import Path

here = Path(__file__).resolve().parent / "a-phones"
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Devices</title>
<style>{(here / "devicespage.css").read_text()}</style>
</head><body>
{(here / "body.inc").read_text()}
<script>{(here / "fake.js").read_text()}</script>
<script>{(here / "devicespage.js").read_text()}</script>
</body></html>
"""
(here / "index.html").write_text(page)
print("wrote", here / "index.html")
