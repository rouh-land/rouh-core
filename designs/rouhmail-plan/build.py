#!/usr/bin/env python3
"""Builds a-ledger/index.html: one self-contained page, no network. body.html, page.css, mail.js and plan.js are the section as it
goes into rouh/templates/rouh/index.html and rouh/static/rouhmailpage.css and .js; the rest here stands in for Rouh's page and for
rouh.land. Open it with #paid, #sure, #late and so on for the other states (fake.js, `world`), and #app-... for the phone app."""
from pathlib import Path

here = Path(__file__).resolve().parent / "a-ledger"
BASE = """:root { color-scheme: dark; --bg: #0a0c10; --panel: #12161c; --panel-2: #171c24; --line: #232a34; --line-soft: #1b2129; --text: #e7ecf3;
  --dim: #8d9aac; --dimmer: #7c8898; --accent: #5ec2ff; --accent-ink: #04121c; --good: #57d9a3; --warn: #f2b45e; --bad: #ff7a70; --radius: 14px; --radius-s: 9px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 var(--sans); }
main { width: min(100% - 24px, 720px); margin: 0 auto; padding: 20px 0; display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
h3 { margin: 0; font-size: 17px; }
.setting-card { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 14px; display: grid; grid-template-columns: minmax(0, 1fr); gap: 10px; }
.setting-card[hidden] { display: none; }
h4 { margin: 0; font-size: 15px; font-weight: 600; } h5 { margin: 12px 0 4px; font-size: 13px; }
.settings-note { margin: 0; font-size: 13px; } .settings-help { margin: 0; font-size: 12px; color: var(--dimmer); line-height: 1.45; }
.settings-note.bad, .settings-help.bad { color: var(--bad); }
.settings-say { margin: 0; padding: 9px 12px; border-radius: var(--radius-s); border: 1px solid var(--line); background: var(--panel-2); font-size: 13px; }
.mono { font-family: var(--mono); }
.sr-only { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
.ctl { appearance: none; cursor: pointer; display: flex; align-items: center; background: var(--panel-2); border: 1px solid var(--line); color: var(--text);
  padding: 9px 12px; border-radius: var(--radius-s); font: 13px var(--sans); }
.ctl:hover { border-color: var(--dim); } .ctl:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; } .ctl:disabled { opacity: .5; }
.ctl[hidden] { display: none; }
.ctl.small { padding: 4px 10px; font-size: 12px; color: var(--dim); background: transparent; }
.ctl.small.primary { background: var(--accent); border-color: var(--accent); color: var(--bg); font-weight: 600; }
.setting-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.setting-form { display: grid; gap: 9px; } .setting-form[hidden] { display: none; }
.setting-form textarea, .setting-form input { width: 100%; padding: 8px 10px; border-radius: var(--radius-s); border: 1px solid var(--line); background: var(--bg); color: var(--text); font: 13px var(--sans); }
.readout { margin: 0; display: grid; gap: 3px; } .readout > div { display: flex; justify-content: space-between; gap: 10px; } .readout > div[hidden] { display: none; }
.readout dt { color: var(--dimmer); font-size: 12px; } .readout dd { margin: 0; color: var(--dim); font-size: 13px; text-align: right; overflow-wrap: anywhere; }
.mbox-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; } .mbox-list[hidden] { display: none; }
.mbox-row { border: 1px solid var(--line); border-radius: var(--radius-s); background: var(--bg); padding: 9px 11px; }
.mbox-main { display: grid; gap: 2px; } .mbox-email { font-size: 13.5px; overflow-wrap: anywhere; } .mbox-sub { font-size: 12px; color: var(--dim); }"""
read = lambda n: (here / n).read_text()  # noqa: E731
(here / "index.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rmail</title>
<style>{BASE}
{read("page.css")}</style></head><body><main><h3>Rmail</h3>
{read("body.html")}</main>
<script>{read("fake.js")}
{read("plan.js")}
{read("mail.js")}
start();</script></body></html>
""")
print("wrote", here / "index.html")
