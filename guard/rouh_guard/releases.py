"""The newest release of Rouh's code, taken only when its signature checks (core 1.3).

Part of the protected core (guard/README.md). The check is Rouh's own file, ``rouh/release_signature.py``,
with its list of keys, copied into this image when it is built (guard/Dockerfile), so a Rouh cannot change
which keys are believed. A release nobody on the list signed is refused: by the look for a newer release
(``opened.py``) and by the core's copy of ``rouh-catch-up``, which Unstuck, Update now and the way out of a
broken screen all run.

``ROUH_CODE_RELEASE_KEY`` in the installation's own settings adds one key, base64 of a raw Ed25519 public key:
the stack test signs its stand-in releases with one. Rouh's code cannot reach those settings.
"""
from __future__ import annotations

import json
import urllib.request
from importlib import util
from pathlib import Path

from . import VERSION

try:
    from . import release_signature as rs
except ImportError:                 # a checkout, where the file is still in its own place
    _spec = util.spec_from_file_location("release_signature", Path(__file__).resolve().parents[2] / "rouh" / "release_signature.py")
    rs = util.module_from_spec(_spec)
    _spec.loader.exec_module(rs)

Bad = rs.Bad
number_key = rs.number_key


def checked(got: dict) -> dict:
    """release.json's newest row, as its own signature says it; raises Bad."""
    return rs.checked_row(got if isinstance(got, dict) else {})


def newest() -> dict:
    """{"commit", "number", "numbers": {commit: number}} of the newest signed release. Raises."""
    from .updatestep import release_url

    req = urllib.request.Request(release_url(), headers={"User-Agent": f"rouh-guard/{VERSION}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        got = json.loads(r.read(4 * 1024 * 1024))
    top = checked(got)
    numbers = {top["commit"]: top["number"]}
    for row in got.get("recent") or []:
        try:
            one = checked(row)
        except Bad:
            continue
        numbers[one["commit"]] = one["number"]
    return {"commit": top["commit"], "number": top["number"], "numbers": numbers}
