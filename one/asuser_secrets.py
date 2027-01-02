"""The boxes handed to a run: put in its folder, read back for redacting, and shredded.

The ``secrets-put``, ``secrets-read`` and ``secrets-shred`` commands of ``asuser.py``; ``sealed.py``
has the boxes themselves.
"""
from __future__ import annotations

import json
import os
import sys
from importlib import import_module

from .asuser_git import _inside, _out
from .asuser_transcript import _transcript_files

# By its whole name: under python3 -I asuser.py has loaded it, and there is no package to ask for it.
_sealed = import_module("one.sealed")


def secrets_put(args) -> int:
    """Put the boxes handed to a run in ``<cwd>/.secrets``, as the run's own user (``sealed.py``).

    What goes in comes on stdin, as JSON, and never on a command line; nothing of it is printed.
    """
    if not _inside(args.cwd, args.runs) or os.path.realpath(args.cwd) == os.path.realpath(args.runs):
        return _out({"ok": False, "reason": f"{args.cwd} is not a run's folder inside {args.runs}"})
    try:
        given = json.loads(sys.stdin.buffer.read() or b"{}").get("boxes") or []
        written = _sealed.put(args.cwd, given)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _out({"ok": False, "reason": f"the boxes could not be written: {type(exc).__name__}"})
    return _out({"ok": True, "written": len(written)})


def secrets_read(args) -> int:
    """What a run's boxes hold, on stdout to the program alone, so it can scrub its own record of
    the run's terminal (``tty.log``, which the run's user cannot write) before they are shredded."""
    if not _inside(args.cwd, args.runs) or os.path.realpath(args.cwd) == os.path.realpath(args.runs):
        return _out({"ok": False, "reason": f"{args.cwd} is not a run's folder inside {args.runs}"})
    held = _sealed.read(_sealed.folder(args.cwd))
    return _out({"ok": True, "boxes": [{"number": n, "content": c} for n, c in held]})


def secrets_shred(args) -> int:
    """Scrub a run's transcript of what its boxes held, then shred them (``sealed.shred``)."""
    if not _inside(args.cwd, args.runs) or os.path.realpath(args.cwd) == os.path.realpath(args.runs):
        return _out({"ok": False, "reason": f"{args.cwd} is not a run's folder inside {args.runs}"})
    scrub = [f for path in (args.scrub or []) for f in _transcript_files(path)]
    scrub.append(os.path.join(args.cwd, ".one", "claude-debug.log"))
    got = _sealed.shred(args.cwd, scrub)
    return _out({"ok": True, **got})
