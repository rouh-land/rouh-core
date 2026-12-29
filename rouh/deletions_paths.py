"""A path as a command's variables leave it, whose it is, and the words for it (`rouh/deletions.py`).

What a command deletes is worked out before it runs, so a path may hold a part nobody knows yet: the
marks here stand for those parts. `temporary` says whether a path is a temporary file or folder by its
own name, and `place` says a path in plain words. Standard library only.
"""
from __future__ import annotations

import re

from .shellread import Unreadable

# --- values ------------------------------------------------------------------------------------

#: One character each, standing in a value for what is not known until the command runs. TEMP is a
#: folder mktemp made, TEMP_MAYBE one whose making was not checked (empty, had it failed), ANY some
#: text, SPLIT some text that may be several words, HERE the folder the command starts in.
TEMP, TEMP_MAYBE, ANY, SPLIT, HERE = "", "", "", "", ""
_GAP, _OPEN, _COMMA, _CLOSE = "", "", "", ""
_MARKS = re.compile("[-]")
#: The folders at the top of a machine, where "$d/name" would lead if $d were empty.
_TOPS = frozenset("app apps backup backups bin boot code data dev etc home lib lib64 media mnt opt private proc "
                  "root run sbin srv sys tmp usr var volumes workspace workspaces Users Library System "
                  "Applications Volumes".split())
#: How many ways a word, a folder or a command may turn out before it gives up.
MOST = 64


def _some(values) -> tuple:
    out = tuple(dict.fromkeys(values))
    if len(out) > MOST:
        raise Unreadable("too many ways")
    return out


def _absolute(path: str, cwd: str) -> str:
    """The path from the top, its ``.`` and ``..`` worked out where they can be."""
    if not path.startswith(("/", "~", TEMP, TEMP_MAYBE)):
        path = f"{cwd}/{path}"
    first, *rest = path.split("/")
    out: list[str] = []
    for part in rest:
        if part in ("", "."):
            continue
        if part == "..":
            if out:
                out.pop()
            elif first:
                return ANY                          # above a folder whose place is not known
            continue
        out.append(part)
    return "/".join([first, *out]) or "/"


def _plain_start(name: str) -> bool:
    """A name of its own: not a pattern that could be every name, nor one that could be empty."""
    return bool(re.match(r"[A-Za-z0-9_][\w.@:+-]{2}", name)) if re.search(f"[*?\\[{ANY}]", name) else \
        bool(re.fullmatch(r"[A-Za-z0-9_][\w.@:+=, -]*", name))


def temporary(path: str) -> bool:
    """Whether this whole path is a temporary file or folder by its own name."""
    if SPLIT in path or HERE in path:
        return False
    first, *rest = path.split("/")
    if first in (TEMP, TEMP_MAYBE):
        if any(ANY in part or _MARKS.search(part) for part in rest):
            return False
        return first == TEMP or not rest or (_plain_start(rest[0]) and rest[0] not in _TOPS
                                             and not re.search(r"[*?\[]", rest[0]))
    for top in (["tmp"], ["var", "tmp"], ["dev", "shm"], ["private", "tmp"]):
        if not first and rest[:len(top)] == top:
            rest = rest[len(top):]
            return bool(rest) and _plain_start(rest[0]) and not any(_MARKS.search(p) for p in rest[1:]) \
                and not _MARKS.search(rest[0].replace(ANY, ""))
    return False


def _braces(text: str) -> list[str]:
    """``{a,b}`` as the words it becomes; a brace that is only a brace is put back."""
    got = re.search(f"{_OPEN}([^{_OPEN}{_CLOSE}]*){_CLOSE}", text)
    if got is None:
        return [text.replace(_OPEN, "{").replace(_CLOSE, "}").replace(_COMMA, ",")]
    before, after = text[:got.start()], text[got.end():]
    if _COMMA in got[1]:
        return [w for one in got[1].split(_COMMA) for w in _braces(before + one + after)]
    if re.fullmatch(r"\w+\.\.\w+(?:\.\.\w+)?", got[1]):
        return _braces(before + "0" + after)
    return _braces(before + "{" + got[1] + "}" + after)


def _into(path: str) -> bool:
    """Whether something put there would be in a temporary folder, or may be."""
    return temporary(path) or bool(re.search(f"[{ANY}{SPLIT}{TEMP}{TEMP_MAYBE}]", path)) or path.startswith("/tmp")


# --- a path in words --------------------------------------------------------------------------


def _said(text: str) -> str:
    """A name as it is shown: a long path by its end, which is what tells it from the others."""
    text = " ".join(_MARKS.sub("…", str(text)).split())
    if len(text) > 60 and "/" in text:
        text = "…/" + "/".join(text.rstrip("/").split("/")[-2:])
    return text if len(text) <= 60 else text[:59] + "…"


def place(path: str) -> str:
    """A path in words: "photos in your home folder", "everything in /srv/files"."""
    first, *rest = path.split("/")
    if ANY in path or SPLIT in path:
        known = []
        for part in [first, *rest]:
            if ANY in part or SPLIT in part:
                break
            known.append(part)
        base = "/".join(known)
        if not base or base == HERE:
            return "files it picks only as it runs"
        return f"something in {_folder(base)}"
    if len(rest) > 1 and rest[-2] == "**":
        return f"everything named {_said(rest[-1])} in {_folder('/'.join([first, *rest[:-2]]))}"
    if path in ("", "/"):
        return "everything on the machine"
    if rest and rest[-1] in ("*", ".*", "{*,.*}"):
        return f"everything in {_folder('/'.join([first, *rest[:-1]]))}"
    if first == HERE and rest:
        return _said("/".join(rest))
    if first == "~" and rest:
        return f"{_said('/'.join(rest))} in your home folder"
    if first in (TEMP, TEMP_MAYBE) and rest:
        return f"{_said('/'.join(rest))} in its temporary folder"
    if path in ("~", "/", "", HERE, "/tmp"):
        return f"everything in {_folder(path)}"
    return _folder(path)


def _folder(path: str) -> str:
    if path in ("", "/"):
        return "the whole machine"
    if path == "/tmp":
        return "/tmp, the machine's folder for temporary files"
    if path == HERE:
        return "the folder it runs in"
    if path in (TEMP, TEMP_MAYBE):
        return "its temporary folder"
    if path.startswith("~"):
        return "your home folder" + (f"'s {_said(path[2:])}" if len(path) > 2 else "")
    if path.startswith((HERE, TEMP, TEMP_MAYBE)):
        return _said(path[2:])
    return _said(path)


def _list(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    if len(names) > 3:
        names = [*names[:2], f"{len(names) - 2} more"]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"


def _found(path: str) -> str:
    first, _slash, last = path.rpartition("/")
    if first and re.search(r"[*?\[]", last):
        return f"{_folder(first)} (named {_said(last)})"
    return _folder(path)
