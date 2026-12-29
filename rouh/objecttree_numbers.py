"""What a new or a moved object's folder is called: the next free task number,
the next free step number inside a task, and the slug made out of a title.

Part of `objecttree`; callers reach every name they use as `objecttree.<name>`.
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from . import objects
from .objecttree_disk import STEP_FOLDER, _skip


# ---------------------------------------------------------------------------
# The numbers
# ---------------------------------------------------------------------------


def _highest_on_disk(root: Path) -> int:
    """The highest task number any folder in the workspace carries, or 0.

    A numbered task's folder is `NN.slug`; a step's is `NN-NN.slug` and is not
    counted. Nothing below a step is walked: that is where the pages and their
    pictures are, and there is no task in there.
    """
    top = 0
    for dirpath, dirnames, _files in os.walk(root):
        keep = []
        for name in dirnames:
            if _skip(name) or name in ("node_modules", "source-code", ".git"):
                continue
            found = re.match(r"^(\d+)\.", name)
            if found:
                top = max(top, int(found.group(1)))
            keep.append(name)
        # Below a step there is nothing numbered, only what the step made.
        dirnames[:] = [] if re.match(r"^\d+-\d+\.", os.path.basename(dirpath)) else keep
    return top


def free_task_number(root: Path, store: objects.ObjectStore) -> int:
    """The next task number nobody has: not a row's, not a folder's, and not
    the one in front of a row's id (`task-61`), which a task put inside
    another task keeps after it has given its number up."""
    from . import artifacts

    number = max(store.next_task_number(), _highest_on_disk(root) + 1)
    while store.get_task(artifacts.task_id(f"{number}.x")) is not None:
        number += 1
    return number


def _number_above(rows: dict, owner: dict, ident: str) -> int | None:
    """The number of the numbered task this sits inside, walking up.

    A step is called `30-06` because it is the sixth step of task 30, and a
    step of a step keeps the same front: what the person says out loud is the
    task's number, and everything under it wears it.
    """
    at: str | None = ident
    seen: set[str] = set()
    while at is not None and at not in seen:
        seen.add(at)
        row = rows.get(at)
        if row is None:
            return None
        if row.get("number") is not None:
            return int(row["number"])
        at = owner.get(at)
    return None


def _next_step_number(rows: dict, under: dict, owner_id: str,
                      task_number: int | None) -> str:
    """The next free step number inside a task, out of the rows.

    A step folder is `30-09.something`, so the next one is the highest second
    number among what this task already owns, plus one. Read off the rows'
    slugs - which are the folder names the rows themselves hold - rather than
    off a walk of the directory, because the rows are what the number is
    allocated from now and a folder somebody made by hand is a row by the time
    this is asked (`ensure_imported`).
    """
    highest = 0
    for child in under.get(owner_id, []):
        found = STEP_FOLDER.match(rows[child].get("slug") or "")
        if found and (task_number is None or int(found.group(1)) == task_number):
            highest = max(highest, int(found.group(2)))
    nth = highest + 1
    return f"{task_number}-{nth:02d}" if task_number is not None else f"{nth:02d}"


def _next_step_label(root: Path, rows: dict, under: dict, owner_row: dict,
                     front: int | None) -> str:
    """The next subtask number inside a task, out of its rows and its folder.

    `_next_step_number` reads the rows alone, which is right for a step Rouh
    makes; most steps are folders a job wrote and no row has heard of, and a
    subtask moved in has to go after those too, or it lands on one of them.
    """
    names = [rows[c].get("slug") or "" for c in under.get(owner_row["id"], [])]
    names += [str(rows[c].get("folder") or "").rsplit("/", 1)[-1]
              for c in under.get(owner_row["id"], [])]
    try:
        with os.scandir(root / owner_row["folder"]) as found:
            names += [e.name for e in found if e.is_dir(follow_symlinks=False)]
    except OSError:
        pass
    highest = 0
    for name in names:
        step = STEP_FOLDER.match(name)
        if step and (front is None or int(step.group(1)) == front):
            highest = max(highest, int(step.group(2)))
        elif front is None and re.match(r"^(\d+)[-.]", name):
            highest = max(highest, int(re.match(r"^(\d+)", name).group(1)))
    nth = highest + 1
    return f"{front}-{nth:02d}" if front is not None else f"{nth:02d}"


# ---------------------------------------------------------------------------
# The names
# ---------------------------------------------------------------------------

# Cyrillic to Latin for a folder name: the official Bulgarian system (the
# Transliteration Act of 2009), with the Russian, Ukrainian, Serbian and
# Macedonian letters Bulgarian lacks added alongside. A Cyrillic title used to
# lose every letter and become "N.object"; "Годишна инвентаризация на склада"
# is now 6.godishna-inventarizatsiya-na-sklada.
_CYRILLIC = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y",
    "ю": "yu", "я": "ya",
    # Russian and Belarusian
    "ё": "yo", "ы": "y", "э": "e", "ў": "u",
    # Ukrainian
    "є": "ye", "і": "i", "ї": "yi", "ґ": "g",
    # Serbian and Macedonian
    "ђ": "dj", "ћ": "c", "џ": "dz", "ј": "j", "љ": "lj", "њ": "nj",
    "ѓ": "gj", "ќ": "kj", "ѕ": "dz",
})

# Latin letters that are not a plain letter with an accent on it, so taking
# the accent off (below) leaves them as they were and they would be dropped.
_LATIN = str.maketrans({
    "ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d",
    "þ": "th", "ı": "i", "ħ": "h", "ŋ": "ng",
})


def _dashed(said: str) -> str:
    said = re.sub(r"[^a-z0-9]+", "-", said).strip("-")
    return re.sub(r"-{2,}", "-", said)[:48].strip("-")


def slug_of(title: str) -> str:
    """A folder's slug from a title: lower case, words joined by dashes.

    One rule for a folder name, in one place. The emoji a chat's title starts
    with is not part of a folder name, and neither is a comma, so both come off
    here rather than becoming a row of dashes. Cyrillic is written in Latin
    letters first, so a Bulgarian title gives a name a person can read, and an
    accented Latin letter loses its accent rather than the letter: "Café
    Žižek" is cafe-zizek, where it was caf-i-ek.

    A title with nothing left after that is named for its pictures. Petar named
    a project "💸" on 13 October 2026 (fr_d4e957a75d90) and it became the
    folder `object`, as did every other title of emoji alone, so the second one
    in a column was refused with "There is already a folder at rouh/object". It
    would be `money-with-wings` now. A title in a script with no Latin spelling here,
    such as Chinese, is still "object", and `create` gives it a free name.
    """
    said = (title or "").lower().translate(_CYRILLIC).translate(_LATIN)
    said = "".join(ch for ch in unicodedata.normalize("NFKD", said)
                   if not unicodedata.combining(ch))
    slug = _dashed(said)
    if not slug:
        slug = _dashed(" ".join(
            unicodedata.name(ch, "").lower() for ch in (title or "")
            if unicodedata.category(ch).startswith("S")))
    return slug or "object"


def _free_folder(root: Path, rows: dict, rel: str) -> str:
    """`rel`, or `rel-2`, `rel-3` and on, whichever no folder and no row has.

    Two names can make one slug - "Sales" and "Sales!", or two titles in a
    script the slug cannot spell - and a project's folder has no number in
    front to tell them apart, so the second takes the next free one rather
    than being refused.
    """
    taken = {str(row.get("folder") or "") for row in rows.values()}
    base, n = rel, 1
    while (root / rel).exists() or rel in taken:
        n += 1
        rel = f"{base}-{n}"
    return rel
