"""The rescue page, as Rouh's own pages know it: where it is, when there is one.

The page itself is the protected core's (``guard/rescue``, guard/README.md "The rescue page"), and nothing here
draws or serves it: its door is in front of Rouh's server (``guard/front/sitecustomize.py``), which says so in
the server's own environment. A Rouh whose protected core is from before 1.3 has none, and is never sent there.
"""
from __future__ import annotations

import os


def address() -> str:
    """"/rescue", or "" where this Rouh's protected core has no rescue page."""
    return os.environ.get("ROUH_RESCUE_PAGE", "")


def screen() -> dict:
    """What the protected core saw of this Rouh's screen since the last change went live:
    {"looking", "opened", "failed", "why", "went_back": when it went back to the version that runs,
    "left": the release it went back from}; {} where it does not look."""
    from . import guardface

    if not guardface.here():
        return {}
    try:
        return guardface.ask("status", timeout=10).get("opened") or {}
    except (guardface.Refused, guardface.Unavailable):
        return {}
