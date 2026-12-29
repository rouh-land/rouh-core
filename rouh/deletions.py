"""What a shell command would delete for good, and the words for it.

Petar, 25 December 2026, in Unrestricted: "can you double check if it still asks for some commands
that only clean up their own temporary files, and says it deletes my data for good, which is not
true. In unrestricted mode that should never stop me. And when it really has to ask, tell me in
plain words what will be deleted, as the title, instead of the start of a command."

Until that day a command was judged by words found anywhere in it (`WORDS`): any ``rm -r`` was his
data deleted for good, in a temporary folder, in a line that only searched for the words, and in the
``--rm`` of ``docker run --rm -v``. Now the words are only what makes a command worth reading. It is
read as the shell would read it (`rouh/shellread.py`), its variables and its folder followed, and
each part that deletes is judged by what it deletes:

- **its own temporary files run at once**: a folder made with ``mktemp``, and anything by name under
  /tmp, /var/tmp or /dev/shm; a file, a clone, a small database or a Docker container and volume the
  command made there itself; here, over ``ssh``, or in a container;
- **words that are only words run at once**: searched for, printed or read, and never handed to
  something that runs them;
- **its own temporary folder, but not if making it had failed** (``cd $d; rm -rf *``) is given back to
  be written so that it stops then (`REWRITE`), and nobody is asked;
- **everything else is asked** (`Held`), with what it deletes in plain words (`title`).

It errs on the side of asking. A name it cannot work out, a folder it cannot follow, files moved
into the temporary folder from outside, a link or a mount that could lead out of it, and a command it
cannot read at all are all asked. Nothing is asked that the words alone would not have asked.

This is the door: `held` reads a command and `title` says it. The shell it is read with (`_Shell`) is in
two halves, going through the command (`rouh/deletions_reading.py`) and judging each command in it
(`rouh/deletions_verdicts.py`); paths are in `rouh/deletions_paths.py`.

Standard library only, and nothing is ever run.
"""
from __future__ import annotations

import re

from . import shellread
from .deletions_paths import ANY, TEMP, TEMP_MAYBE, _MARKS, _folder, _found, _list, _said, place, temporary
from .deletions_reading import _Reads, _State
from .deletions_verdicts import DELETES, LETS_IN, WORDS, Held, _Judges, _RUNS, words_of
from .shellread import Unreadable


class _Reading:
    """One command being read: what it deletes, and what would make a temporary folder not one."""

    def __init__(self) -> None:
        self.held: list[Held] = []
        self.used: list[tuple[str, str, str]] = []  # what was let go as temporary: (kind, path, where)
        self.moved: list[str] = []                  # what was moved into a temporary folder
        self.linked = self.mounted = False
        self.ran: set[str] = set()                  # the names given to what may run a file
        self.written: list[tuple[str, tuple]] = []  # words written to files, and the files' names
        self.made: set[str] = set()                 # folders, containers and volumes it made
        self.steps = 0

    def hold(self, kind: str, what: str = "", where: str = "", key: str = DELETES) -> None:
        got = Held(key, kind, what, where)
        if got not in self.held:
            self.held.append(got)

    def may_run(self, argv: list[str]) -> None:
        self.ran.update(word.rstrip("/").rsplit("/", 1)[-1] for said in argv for word in said.split())

    def write(self, text: str, names) -> None:
        if words_of(text):
            self.written.append((text, tuple(n.rsplit("/", 1)[-1] for n in names)))

    def run_later(self) -> None:
        """The files written here that something here may run, judged as what they are."""
        for text, names in list(self.written):
            known = [n for n in names if not _MARKS.search(n) and "*" not in n]
            ran = [n for n in known if n in self.ran] or (self.ran if len(known) < len(names) else [])
            if not names:                           # a program that may write it anywhere
                ran = [n for n in self.ran if n in text and re.search(r"\.\w+$", n)]
            if not ran:
                continue
            if names and all(n.endswith(".py") for n in names):
                if _RUNS.search(text):
                    self.words(text, "", names[0])
            elif not names or text.startswith("sed "):   # words put into a file, not the whole of one
                self.words(text, "")
            else:
                _Shell(self, depth=1).script(text)

    def words(self, text: str, where: str, what: str = "") -> None:
        """Words handed to something this does not know: held when they are of the list."""
        key = words_of(text)
        if key:
            self.hold("lets in" if key == LETS_IN else "unknown", what, where, key)


class _Shell(_Reads, _Judges):
    """One shell running one command: this one, or one it starts, here or somewhere else."""

    def __init__(self, reading: _Reading, where: str = "", depth: int = 0, state: _State | None = None) -> None:
        self.r, self.where, self.depth = reading, where, depth
        self.s = state or _State()
        self.traps: list[str] = []
        self.unsure: list[tuple] = []               # folders a failed cd would have left it in
        self.fresh: list[str] = []                  # variables mktemp set in the command before
        self.calls = 0

    def script(self, text: str) -> None:
        """A whole command: read, run through, and its traps at the end."""
        if self.depth > 8:
            raise Unreadable("too deep")
        self.list(shellread.read(text, self.depth))
        for body in self.traps:
            self.list(shellread.read(body, self.depth + 1))

    def apart(self, state: _State | None = None, where: str | None = None) -> "_Shell":
        return _Shell(self.r, self.where if where is None else where, self.depth + 1, state)


# --- the judgement ------------------------------------------------------------------------------


def _unread(key: str) -> Held:
    return Held(key, "lets in" if key == LETS_IN else "unknown")


def held(command: str) -> list[Held]:
    """What in this command waits for a yes, in the order it happens; [] when it may run."""
    text = str(command or "").replace("\\\n", " ")
    key = words_of(text)
    if not key:
        return []
    if _MARKS.search(text):
        return [_unread(key)]
    reading = _Reading()
    try:
        _Shell(reading).script(text)
        reading.run_later()
    except Unreadable:
        return [*reading.held, _unread(key)]
    for kind, path, where in reading.used:
        path = path.removesuffix("/.") if reading.moved or reading.mounted else path
        if reading.moved:
            reading.hold("moved", reading.moved[0], where)
        elif reading.mounted or (reading.linked and path.strip("/").count("/") > (0 if path[0] in TEMP + TEMP_MAYBE else 1)):
            reading.hold(kind, path.removesuffix("/."), where)
    return reading.held


def unchecked(found: list[Held]) -> bool:
    """Whether the command clears up its own temporary folder, but would delete outside it if making or
    opening that folder failed: ``cd $d; rm -rf *``. Nothing the person can judge: whoever wrote it
    writes it again so that it stops there (`REWRITE`)."""
    return any(one.kind == "unchecked" for one in found)


#: What the writer of such a command is told, instead of the person being asked.
REWRITE = ("Nothing ran, and nobody was asked. This clears up its own temporary folder, but if making or "
           "opening that folder failed it would delete files outside it. Write it so it stops there: put "
           "`set -e` on a line of its own first (inside the quotes, when it runs over ssh or in another "
           "shell), make the folder and cd into it each as a command of its own, or remove the folder by "
           "its whole name. Then run it again.")


# --- the words ----------------------------------------------------------------------------------


def _phrase(kind: str, whats: list[str]) -> str:
    """One thing a command does, as the start of a sentence."""
    names = [w for w in whats if w]
    plain = _list([_said(w) for w in names]) if names else ""
    code = f"the code in {_list([_folder(w) for w in names])}" if names and ANY not in names[0] else "a copy of code"
    said = {
        "delete": lambda: f"Delete {_list([place(w) for w in names])} for good",
        "find": lambda: f"Delete the files it finds in {_list([_found(w) for w in names])} for good",
        "erase": lambda: f"Erase {_list([place(w) for w in names])} for good",
        "unchecked": lambda: f"Delete {_list([place(w) for w in names])} for good",
        "moved": lambda: f"Delete {place(names[0])} for good, after moving it into a temporary folder",
        "container": lambda: f"Delete the container {plain} and the data only it keeps, for good",
        "volume": lambda: f"Delete the Docker volume {plain} and the data stored in it for good",
        "volumes": lambda: "Delete all stored data no container uses now (Docker volumes) for good",
        "prune": lambda: "Delete every Docker container, image and network not in use, for good",
        "compose": lambda: "Stop a group of containers and delete the data they store, for good",
        "drop table": lambda: f"Delete the database table {plain} and everything in it for good".replace("  ", " "),
        "drop database": lambda: f"Delete the whole database {plain} for good".replace("  ", " "),
        "drop schema": lambda: f"Delete the part {plain} of the database, with all its tables, for good".replace("  ", " "),
        "empty": lambda: f"Empty the database table {plain} for good".replace("  ", " "),
        "rows": lambda: f"Delete entries from the database table {plain} for good".replace("  ", " "),
        "online branch": lambda: f"Delete the branch {plain} from the online copy of the code for good".replace("  ", " "),
        "online history": lambda: ("Replace " + (f"the branch {plain} in " if plain else "") + "the online copy of the code, "
                                   "losing for good any changes only it has"),
        "unsaved": lambda: f"Throw away the unsaved changes to {code} for good",
        "untracked": lambda: f"Delete the files that were never saved to {code} for good",
        "branch": lambda: f"Delete the branch {plain} of the code, with any work only it holds, for good".replace("  ", " "),
        "stash": lambda: f"Delete changes set aside in {code} for good",
        "history": lambda: f"Delete the old versions that can still be brought back in {code} for good",
        "lets in": lambda: "Change who can sign in, by changing the list of keys let in",
        "unknown": lambda: (f"Delete something for good with {plain}: Rouh cannot tell what" if plain else
                            "Delete something for good: Rouh cannot tell what from the command"),
    }[kind]()
    return said.replace("as it runs for good", "as it runs, for good")


def title(found: list[Held]) -> str:
    """What the command would delete, in plain words, as a title: "Delete photos in your home folder
    for good". The first two things it does, and how many more."""
    groups: dict[tuple[str, str], list[str]] = {}
    for one in found:
        groups.setdefault((one.kind, one.where), []).append(one.what)
    said = []
    for (kind, where), whats in groups.items():
        text = _phrase(kind, whats)
        if where:
            text = re.sub(r"(,? for good)$", f" {where}\\1", text) if text.endswith("for good") else f"{text}, {where}"
        said.append(text)
    if not said:
        return ""
    out = said[0]
    if len(said) > 1:
        out += ", and " + said[1][0].lower() + said[1][1:]
    if len(said) > 2:
        out += f", and {len(said) - 2} more like it"
    return out[:240]


__all__ = ["DELETES", "Held", "LETS_IN", "REWRITE", "WORDS", "held", "temporary", "title", "unchecked",
           "words_of"]
