#!/usr/bin/env python3
"""Builds the prototype's states, a-<state>/index.html, from src/: one self-contained file each, no network.
src/robotpage.js, robotpage.css and body.inc are what became rouh/static/robotpage.* and the robot section of
rouh/templates/rouh/index.html. Rouh's tokens (app.css, dark only) and the Devices page's components are read from
rouh/static, with Settings' own head drawn above."""
import json
import re
from pathlib import Path

here = Path(__file__).resolve().parent
static = here.parent.parent / "rouh" / "static"
tokens = re.search(r":root \{.*?\n\}", (static / "app.css").read_text(), re.S).group(0)
PROTO = """* { box-sizing: border-box; } body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 var(--sans); }
.proto { width: min(100% - 32px, 820px); margin: 0 auto; padding: 16px 0; display: grid; gap: 14px; }
.proto-head { display: flex; align-items: center; gap: 12px; font-size: 15px; } .proto-head h3 { margin: 0; font-size: 16px; }
.proto-head a { color: var(--accent); text-decoration: none; min-height: 44px; display: inline-flex; align-items: center; }"""
NOW = 1798300000
ROBOT = {"name": "robot", "chat": "robot-7", "starter": True, "waiting": False, "online": True, "last_used_at": NOW - 40, "file": "rouh-robot-3f9c.py"}
BASE = {"robots": [], "voice": True, "here_only": False, "address": "https://otter.rouh.example", "chat": "", "projector": False}
STATES = {
    "a-start": BASE,
    "a-not-ready": BASE | {"voice": False, "here_only": True, "address": ""},
    "a-steps": BASE | {"robots": [ROBOT | {"waiting": True, "online": False, "last_used_at": None}]},
    "a-here": BASE | {"robots": [ROBOT], "chat": "robot-7"},
    "a-away": BASE | {"robots": [ROBOT | {"online": False, "last_used_at": NOW - 6 * 86400}], "chat": "robot-7"},
    "a-before": BASE | {"chat": "robot-7"},
    "a-own-key": BASE | {"robots": [ROBOT | {"starter": False, "name": "beast"}], "chat": "robot-7"},
    "a-long-address": BASE | {"address": "https://the-quiet-otter-by-the-long-river.rouh.example:8443"},
    "a-everything": BASE | {"robots": [ROBOT], "chat": "robot-7", "projector": True},
    "a-ask": BASE | {"robots": [ROBOT], "chat": "robot-7"},
}
for name, data in STATES.items():
    ask = "setTimeout(() => document.querySelector('.rbt-off').click(), 50);" if name == "a-ask" else ""
    (here / name).mkdir(exist_ok=True)
    (here / name / "index.html").write_text(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Robot</title>
<style>{tokens}
{PROTO}
{(static / "devicespage.css").read_text()}
{(here / "src/robotpage.css").read_text()}</style></head><body>
<div class="proto"><div class="proto-head"><a href="#">&lsaquo; Settings</a><h3>Robot</h3></div>
{(here / "src/body.inc").read_text()}</div>
<script>
const DATA = {json.dumps(data)}; const ROBOT = {json.dumps(ROBOT)};
window.ROBOT_NOW = {NOW * 1000};
window.ROBOT_FAKE = async (method, url) => {{
  if (url.endsWith("/connect")) {{ DATA.robots = [{{ ...ROBOT, waiting: true, online: false, last_used_at: null }}]; return {{ name: ROBOT.file, file: "# made up" }}; }}
  if (url.endsWith("/off")) DATA.robots = [];
  return structuredClone(DATA);
}};
</script>
<script>{(here / "src/robotpage.js").read_text()}</script><script>{ask}</script>
</body></html>
""")
print("wrote", len(STATES), "states")
