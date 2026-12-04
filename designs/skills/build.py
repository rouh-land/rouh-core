"""Writes the one direction, a-find, in each of its states from proto.html."""
from pathlib import Path

HERE = Path(__file__).parent
SRC = (HERE / "proto.html").read_text()
for state in ("main", "empty", "nothing", "offline", "refused", "dangerous", "viewer", "improved", "report", "busy",
              "toast", "blocked"):
    folder = HERE / ("a-find" if state == "main" else f"a-find-{state}")
    folder.mkdir(exist_ok=True)
    (folder / "index.html").write_text(SRC.replace("/*STATE*/", f"window.STATE = {state!r};"))
