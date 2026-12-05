#!/usr/bin/env python3
"""Builds the prototype a-grants/index.html: the Devices section (designs/devices/a-phones) with what Rouh may ask
each phone, what it asked lately and saved places (devicecommands.js/.css, task 218 device commands). One
self-contained file, no network requests. The same files are rouh/static/devicecommands.js and .css: change them
here, then copy. Rouh has one theme (dark), so the prototype has one too."""
import importlib.util
from pathlib import Path

here = Path(__file__).resolve().parent
phones = here.parent / "devices" / "a-phones"
spec = importlib.util.spec_from_file_location("devbuild", here.parent / "devices" / "build.py")
src = (here.parent / "devices" / "build.py").read_text()
TOKENS = src.split('TOKENS = """', 1)[1].split('"""', 1)[0]
a = here / "a-grants"
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Devices</title>
<style>{TOKENS}
{(phones / "devicespage.css").read_text()}
{(a / "devicecommands.css").read_text()}</style>
</head><body>
<div class="proto"><div class="proto-head"><a href="#">&lsaquo; Connections</a><h3>Devices</h3></div>
{(phones / "body.inc").read_text()}</div>
<script>{(phones / "fake.js").read_text()}</script>
<script>{(a / "fake-commands.js").read_text()}</script>
<script>{(a / "devicecommands.js").read_text()}</script>
<script>{(phones / "devicespage.js").read_text()}</script>
</body></html>
"""
(a / "index.html").write_text(page)
print("wrote", a / "index.html")
