"""Which removals in a shell command take away only the command's own temporary files.

Petar, 25 December 2026, in Unrestricted, asked for his yes to a command that only read: "why am I
getting this permission?" It cloned a repository into a folder it had just made with ``mktemp -d``
and ended by removing that folder, and ``rm -rf`` anywhere is read as deleting his data for good
(`unrestricted.command_still_asks`). `without_cleanups` takes such a removal out of the command
before it is judged; every other one is left in, and still asks.

Taken out, and nothing else:

- ``rm`` of a variable this command itself set, once, from ``mktemp``, before the removal: ``$d``,
  ``"${d}"``, ``"${d:?}"``. Never ``$d/...``, which is a path of the machine's own if ``mktemp`` failed.
- ``rm`` of ``/tmp/<one plain name>``: no glob, no variable, and nothing below it, since a link in
  /tmp could lead anywhere (``rm`` of the link itself removes only the link).
- the same as the whole of a ``trap '...' EXIT``.

It errs on the side of asking: a removal in quotes (it may run on another machine), in a subshell or
in anything this cannot read (a here-document, backticks, ``eval``) stays, and so does every one when
the command also moves files, since what it moved into the folder would go with it. Standard library
only.
"""
from __future__ import annotations

import re

#: With any of these in the command, no removal in it is taken for a cleanup: it could put the
#: person's own files in the folder, or set a variable where this cannot see it.
_NEVER = re.compile(r"(?<!<)<<(?!<)|\bmv\b|--remove-(?:source-)?files"
                    r"|(?:^|[;&|\n({]|\b(?:then|do|else|sudo))\s*(?:mount|eval|source|alias|\.)\s")
#: ``name=$(mktemp ...)`` as a command of its own, with nothing clever among mktemp's options.
_MADE = re.compile(r"(?:^|(?<=[;\n])|(?<=&&))[ \t]*(?P<name>[A-Za-z_]\w*)="
                   r"(?P<q>\"?)\$\([ \t]*mktemp\b[^()$`;&|<>\"'\n]*\)(?P=q)(?=[ \t]*(?:;|&&|\|\||\n|$))")
_VARIABLE = r"(?:\$(?P<a>[A-Za-z_]\w*)|\$\{(?P<b>[A-Za-z_]\w*)(?::\?[\w ]*)?\})"
_TARGET = re.compile(r"(?P<q>\"?)(?:" + _VARIABLE + r"|/tmp/[A-Za-z0-9_][\w.-]*)(?P=q)")
_QUIET = re.compile(r"(?:[12&]?>\s?/dev/null|2>&1)(?=\s|$)")
#: An ``rm`` where a command starts, up to where it ends.
_REMOVAL = re.compile(r"(?:^|(?<=[;&|\n{])|(?<=\bthen)|(?<=\bdo)|(?<=\belse))[ \t]*"
                      r"(?P<rm>rm[ \t](?:2>&1|&>|\$\{[^}\n]*\}|[^;&|\n(){}])*)")
_TRAP = re.compile(r"(?:^|(?<=[;&\n]))[ \t]*trap[ \t]+(?P<q>['\"])(?P<rm>rm[ \t][^'\n;&|]*?)(?P=q)"
                   r"[ \t]+(?:EXIT|INT|TERM|HUP|ERR|0|[ \t])+(?=[ \t]*(?:;|&&|\n|$))")
#: Set by the machine and used by everything: never read as a folder of the command's own.
_NOT_NAMES = frozenset({"HOME", "PWD", "OLDPWD", "PATH"})


def _top(text: str) -> list[bool] | None:
    """For each character, whether it is the command's own shell's to run, in no quotes and no
    brackets; None when the command cannot be read that way."""
    top = [False] * len(text)
    within, i = [], 0                   # '"' for double quotes, "(" for brackets
    while i < len(text):
        c, quoted = text[i], bool(within) and within[-1] == '"'
        top[i] = not within
        if c == "\\":
            i += 2
            continue
        if c == "`" or (not quoted and text.startswith("$'", i)):
            return None
        if c == '"':
            within.pop() if quoted else within.append('"')
        elif quoted:
            if text.startswith("$(", i):
                within.append("(")
                i += 1
        elif c == "'":
            end = text.find("'", i + 1)
            if end < 0:
                return None
            i = end
        elif c == "(":
            within.append("(")
        elif c == ")":
            if not within:
                return None
            within.pop()
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;&|("):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        i += 1
    return None if within else top


def _set_elsewhere(text: str, name: str) -> bool:
    """Whether the command gives this variable a value anywhere but once."""
    if len(re.findall(rf"(?<![\w$-]){name}(?:\[[^\]]*\])?\+?=", text)) != 1:
        return True
    if re.search(rf"\$\{{{name}:?=", text):
        return True
    return bool(re.search(r"\b(?:read|mapfile|readarray|unset|for|select|getopts|declare|typeset|local|"
                          rf"export|readonly|printf|let)\b[^;&|\n]*(?<![\w$\{{-]){name}\b", text))


def _only_own(removal: str, names: set[str]) -> bool:
    """Whether every thing this ``rm`` names is the command's own temporary file or folder."""
    words = _QUIET.sub(" ", removal).split()[1:]
    targets = [w for w in words if not re.fullmatch(r"-[rRfvd]+|--(?:recursive|force|verbose)?", w)]
    for word in targets:
        got = _TARGET.fullmatch(word)
        if got is None or ((got["a"] or got["b"]) and (got["a"] or got["b"]) not in names):
            return False
    return bool(targets)


def without_cleanups(command: str) -> str:
    """The command with each removal of its own temporary files taken out, for judging only: what
    runs is always the command as it was."""
    text = str(command or "")
    if not re.search(r"\brm\b", text) or _NEVER.search(text):
        return text
    top = _top(text)
    if top is None:
        return text
    made = {}
    for m in _MADE.finditer(text):
        name = m["name"]
        if top[m.start("name")] and name not in _NOT_NAMES and not _set_elsewhere(text, name):
            made[name] = m.end()
    out, at = [], 0
    found = sorted([*_REMOVAL.finditer(text), *_TRAP.finditer(text)], key=lambda m: m.start("rm"))
    for m in found:
        start, end = m.span("rm")
        opens = m.start("q") if "q" in m.groupdict() else start
        if start < at or not top[opens]:
            continue
        if _only_own(m["rm"], {n for n, since in made.items() if since <= start}):
            out += [text[at:start], ":"]
            at = end
    return "".join([*out, text[at:]])


__all__ = ["without_cleanups"]
