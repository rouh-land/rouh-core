#!/usr/bin/env python3
"""Builds a-form/index.html: one self-contained page, no network. name.html, name.css and name.js are the form as it goes into
rouh/templates/rouh/index.html, app.css and app/runs.js; the rest here stands in for Rouh's page and for rouh.land.
Open it with #free, #taken, #refused, #gone, #ready, #long, #ready-long, #trouble, #trouble-typed, #checking, #pressed, #none-free,
#long-names, #none or #off for the other states."""
from pathlib import Path

here = Path(__file__).resolve().parent / "a-form"
TOKENS = """:root { color-scheme: dark; --bg: #0a0c10; --panel: #12161c; --panel-2: #171c24; --line: #232a34; --line-soft: #1b2129; --text: #e7ecf3;
  --dim: #8d9aac; --dimmer: #7c8898; --accent: #5ec2ff; --good: #57d9a3; --warn: #f2b45e; --bad: #ff7a70; --radius: 14px; --radius-s: 9px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 var(--sans); }
main { width: min(100% - 24px, 720px); margin: 0 auto; padding: 20px 0; }
.setting-card { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px; display: grid; gap: 10px; }
h4 { margin: 0; font-size: 15px; font-weight: 600; } h5 { margin: 12px 0 4px; font-size: 13px; }
.settings-note { margin: 0; font-size: 13px; } .settings-help { margin: 0; font-size: 12px; color: var(--dimmer); line-height: 1.45; }
.mono { font-family: var(--mono); }
.sr-only { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
.ctl { appearance: none; cursor: pointer; display: flex; align-items: center; background: var(--panel-2); border: 1px solid var(--line); color: var(--text);
  padding: 9px 12px; border-radius: var(--radius-s); font: 13px var(--sans); }
.ctl:hover { border-color: var(--dim); } .ctl:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.ctl.small { padding: 4px 10px; font-size: 12px; color: var(--dim); background: transparent; }
.ctl.small.primary { background: var(--accent); border-color: var(--accent); color: var(--bg); font-weight: 600; }
.setting-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.readout { margin: 0; display: grid; gap: 3px; } .readout > div { display: flex; justify-content: space-between; gap: 10px; }
.readout dt { color: var(--dimmer); font-size: 12px; } .readout dd { margin: 0; color: var(--dim); font-size: 13px; text-align: right; overflow-wrap: anywhere; }
.rmail-address { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin: 4px 0 10px; }
.rmail-address .mono { font-size: 15px; overflow-wrap: anywhere; }"""
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Choosing Rouh's address</title>
<style>{TOKENS}
{(here / "name.css").read_text()}</style></head><body><main>
<section class="setting-card" aria-labelledby="rmailHead">
  <h4 id="rmailHead">Rouh's own address</h4>
  <p id="rmailState" class="settings-note" hidden></p>
{(here / "name.html").read_text()}
  <div id="rmailReady" hidden>
    <p class="rmail-address"><span id="rmailAddress" class="mono"></span>
      <button type="button" id="rmailCopy" class="ctl small">Copy</button></p>
    <dl class="readout">
      <div><dt>Replies</dt><dd>On, to anyone who wrote first: 0 of 20 sent today</dd></div>
      <div><dt>Mail waits for Rouh</dt><dd>Up to 30 days at rouh.land while your Rouh is away</dd></div>
    </dl>
    <h5>Mail</h5><p class="settings-note">No mail yet.</p>
  </div>
  <p id="rmailSaid" class="settings-help" role="status"></p>
</section></main>
<script>{(here / "fake.js").read_text()}
{(here / "name.js").read_text()}
rmailDraw(); start();</script></body></html>
"""
(here / "index.html").write_text(page)
print("wrote", here / "index.html")
