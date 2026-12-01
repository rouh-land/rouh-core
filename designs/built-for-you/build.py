"""Writes the one direction, a-month, and each key state of it, from src/proto.html (made-up data only)."""
from pathlib import Path

HERE = Path(__file__).parent
SRC = (HERE / "src" / "proto.html").read_text(encoding="utf-8")
# The review panel's states (review, edit, done, fail, scale-review) open over the page, so they are
# clicked into by shots.mjs (a-month/index.html#review and so on), not opened as the page loads.
STATES = {"a-month": "main", "a-month-shared": "shared", "a-month-empty": "empty",
          "a-month-unconnected": "unconnected", "a-month-viewer": "viewer", "a-month-long": "long",
          "a-month-scale": "scale"}
for folder, state in STATES.items():
    out = HERE / folder
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(SRC.replace("/*STATE*/'main'/*END*/", repr(state)), encoding="utf-8")
print(len(STATES), "states written")
