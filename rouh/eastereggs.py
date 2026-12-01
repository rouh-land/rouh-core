"""Rouh's easter eggs: small hidden surprises people find on their own (task 197, step 197-10).

Petar's definition (surface 44 on step 197-09): fun, shareable and revelational, sometimes useful;
only to look at, and no model cost. So everything here is a fixed answer or a count, worked out
without asking any model, and nothing here changes anything.

- `answer(words, base)`: a fixed reply, matched before the model is asked, for "Jarvis" (Rouh's old name,
  until 22 September 2026, RENAME.md) and for "genome" (the Genome view of Mutations).
- `code_note()`: the note for people who read the page's source or its console: how many of the
  last changes to this Rouh's code it wrote itself, counted from its own git history.
- `idea_title(path)`: an idea's title made from an address Rouh does not have, for the page that
  does not exist yet (`rouh/web/views.py`, `not_found`).
"""
from __future__ import annotations

import functools
import logging
import re
import time
from pathlib import Path

log = logging.getLogger(__name__)

#: Where the Genome view is.
GENOME = "/evolution/mutations/genome"
#: The record of the day Jarvis became Rouh, in Rouh's public code.
RENAME_RECORD = "https://github.com/rouh-land/rouh-core/blob/main/RENAME.md"

_JARVIS = re.compile(r"^(?:(?:hey|hi|hello|ok|okay|yo)\s+)?jarvis(?:\s*[?!.,]+)?$|^(?:are\s+you|were\s+you)\s+jarvis\s*[?!.]*$", re.I)
_GENOME = re.compile(r"^(?:(?:show\s+(?:me\s+)?)?(?:your|my|the)\s+)?genome\s*[?!.]*$", re.I)


def answer(words: str, base: str = "") -> tuple[str, str] | None:
    """A fixed reply to the whole of a short message, as (written, spoken), or None.

    Only the whole message is matched, so "ask Jarvis about the weather" or a question about genomes
    in a longer sentence still goes to the model."""
    text = " ".join(str(words or "").split())
    if not text or len(text) > 40:
        return None
    if _JARVIS.match(text):
        said = ("That was me, until 22 September 2026. I grew out of the name. Deep inside, my machine "
                "parts still say jarvis, the way a tree keeps its first ring.")
        return said + f" [The day it changed]({RENAME_RECORD})", said
    if _GENOME.match(text):
        said = "Here is my genome: every gene I have, one band each."
        where = "It is in Evolution, under Mutations, Genome."
        # The chat makes a link only of a whole web address, so the installation's own is put in front.
        base = str(base or "").rstrip("/")
        return (said + (f" [Open the genome]({base}{GENOME})" if base.startswith(("http://", "https://")) else " " + where),
                said + " " + where)
    return None


#: How many of the latest commits the code note counts.
NOTE_OF = 512
#: The authors that are this Rouh itself: its own commits, as the code volume's git writes them.
SELF_AUTHORS = ("Rouh",)
_note: dict = {"at": 0.0, "text": ""}


def _count(app_dir: Path) -> tuple[int, int]:
    from . import gitutil

    try:
        done = gitutil.run(app_dir, "log", f"-{NOTE_OF}", "--format=%an", "HEAD", timeout=10,
                           safe_directory=False)
    except Exception:  # noqa: BLE001 - no history is no note, never a broken page
        log.info("the code note could not read the history", exc_info=True)
        return 0, 0
    if done.returncode != 0:
        return 0, 0
    names = [n.strip() for n in done.stdout.splitlines() if n.strip()]
    return sum(1 for n in names if n in SELF_AUTHORS), len(names)


def code_note(app_dir: Path | None = None) -> str:
    """The note for people who read the code, counted at most once an hour."""
    if _note["text"] and time.time() - _note["at"] < 3600:
        return _note["text"]
    if app_dir is None:
        from .config import config

        app_dir = Path(getattr(config, "app_dir", "") or ".")
    mine, of = _count(app_dir)
    if not of:
        changes = "Most changes to me are written by me."
    else:
        changes = f"{mine} of the last {of} changes to me were written by me."
    text = "\n".join([
        "      .-~~~-.",
        "    .'  .-.  '.",
        "   (   ( o )   )",
        "    '.  '-'  .'",
        "      '-...-'",
        "",
        "You're reading my code. So do I, every night.",
        changes,
        "Want to change me? Say it to your Rouh, or send a pull request:",
        "https://github.com/rouh-land/rouh-core",
    ])
    _note.update(at=time.time(), text=text)
    return text


@functools.lru_cache(maxsize=256)
def idea_title(path: str) -> str:
    """'A teleporter page' from /evolution/teleporter: the last part of the address that has words."""
    from urllib.parse import unquote

    parts = [p for p in str(path or "").split("?")[0].split("#")[0].split("/") if p]
    for part in reversed(parts):
        words = re.sub(r"[-_+.]+", " ", re.sub(r"\.(?:html?|php|aspx?)$", "", unquote(part), flags=re.I))
        words = " ".join(re.sub(r"[^\w ]+", " ", words).split()).strip()
        if words and not re.fullmatch(r"[\d ]+", words):
            words = words.lower()[:80]
            return ("An " if words[0] in "aeio" else "A ") + words + " page"
    return "A new page"
