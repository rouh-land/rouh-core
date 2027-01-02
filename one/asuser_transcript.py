"""Reading the transcript a run's agent writes, and nothing else of this user's.

The ``transcript`` command of ``asuser.py``, which with ``--follow`` goes on reading as the agent
writes, and the finding of an agent's transcript with its sub-agents', for the scrubbing of boxes
(``asuser_secrets.py``).
"""
from __future__ import annotations

import contextlib
import os
import select
import sys
import time
from importlib import import_module

from .asuser_git import _home, _inside

# By its whole name: under python3 -I asuser.py has loaded it, and there is no package to ask for it.
_sealed = import_module("one.sealed")


def _transcript_files(path: str) -> list[str]:
    """An agent's own transcript and its sub-agents', when ``path`` is one this user's agent wrote."""
    home = _home()
    real = os.path.realpath(path)
    if not real.endswith(".jsonl") or not any(_inside(real, os.path.join(home, where))
                                              for where in TRANSCRIPTS):
        return []
    out = [real]
    subagents = os.path.join(real[:-len(".jsonl")], "subagents")
    with contextlib.suppress(OSError):
        out += [os.path.join(subagents, n) for n in os.listdir(subagents) if n.endswith(".jsonl")]
    return out


#: The folders an agent keeps its transcripts in, under this user's home:
#: Claude Code's projects, and Codex's sessions.
TRANSCRIPTS = (os.path.join(".claude", "projects"), os.path.join(".codex", "sessions"))
#: How long a reader that follows stays, at most. The program starts another if
#: somebody is still reading.
FOLLOW_FOR = 12 * 3600


def transcript(args) -> int:
    """Hand the program a run's transcript, line by line, as the agent writes it.

    The agent writes its transcript in this user's home, readable by this user
    only, and the program runs as another user; this is how the Read tab reads
    it (one/transcripts.py). Only an agent's own transcript is read: a
    ``.jsonl`` under ``~/.claude/projects`` or ``~/.codex/sessions``, so no
    other file of this user's can be asked for this way.

    It prints the file's complete lines from ``--from`` onwards, exactly as
    they are, and then a line of its own, ``#at <offset>``, each time it has
    caught up: where a reader should start again from. A line the agent is
    still writing waits until it is whole. ``#refused <why>`` means it will not
    read the path at all, and ``#reset`` that the file was cut back and is
    being read again from the start.

    With ``--follow`` it stays and hands on every line the agent adds, looking
    four times a second, until the program closes its input or stops reading
    what it prints.
    """
    out = sys.stdout.buffer
    home = _home()
    path = os.path.realpath(args.path)
    allowed = any(_inside(path, os.path.join(home, where)) for where in TRANSCRIPTS)
    if not allowed or not path.endswith(".jsonl"):
        out.write(b"#refused that is not a transcript an agent of this user wrote\n")
        out.flush()
        return 1
    offset = max(0, int(args.start or 0))
    # A run handed boxes: what they hold is taken out of every line before the program sees it.
    sealed = _sealed.read(args.secrets) if getattr(args, "secrets", "") else []
    pending = b""
    said = None
    fh = None
    until = time.monotonic() + FOLLOW_FOR
    try:
        while True:
            if fh is None:
                with contextlib.suppress(FileNotFoundError):
                    fh = open(path, "rb")  # noqa: SIM115 - held open while it follows
                    fh.seek(offset)
            if fh is not None:
                if os.fstat(fh.fileno()).st_size < offset:
                    offset, pending = 0, b""
                    fh.seek(0)
                    out.write(b"#reset\n")
                while True:
                    chunk = fh.read(1 << 20)
                    if not chunk:
                        break
                    offset += len(chunk)
                    pending += chunk
                    cut = pending.rfind(b"\n")
                    if cut >= 0:
                        out.write(_sealed.redact_bytes(pending[:cut + 1], sealed))
                        pending = pending[cut + 1:]
            whole = offset - len(pending)
            if whole != said:
                out.write(f"#at {whole}\n".encode())
                out.flush()
                said = whole
            if not args.follow or time.monotonic() > until:
                return 0
            ready, _, _ = select.select([sys.stdin], [], [], 0.25)
            if ready and not os.read(sys.stdin.fileno(), 4096):
                return 0
    except (BrokenPipeError, ConnectionResetError):
        return 0
    finally:
        if fh is not None:
            fh.close()
