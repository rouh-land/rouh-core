#!/usr/bin/env python3
"""Builds the Free Chat prototype: one self-contained folder per state, from proto.html.

    python3 designs/free-chat/build.py

Every title and message is made up.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATES = ("chat", "options", "empty", "down", "stopped", "lost", "off", "connect", "limit")

src = (HERE / "proto.html").read_text(encoding="utf-8")
for state in STATES:
    out = HERE / f"a-{state}"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(src.replace("var STATE = 'chat';", f"var STATE = '{state}';"), encoding="utf-8")
    print(out / "index.html")
