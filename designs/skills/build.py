"""Writes the one direction, a-shelf, in each of its states from proto.html."""
from pathlib import Path

HERE = Path(__file__).parent
SRC = (HERE / "proto.html").read_text()
for state in ("main", "empty", "refused", "dangerous", "viewer", "busy", "nothing", "many", "toast", "partial"):
    folder = HERE / ("a-shelf" if state == "main" else f"a-shelf-{state}")
    folder.mkdir(exist_ok=True)
    (folder / "index.html").write_text(SRC.replace("/*STATE*/", f"window.STATE = {state!r};"))
