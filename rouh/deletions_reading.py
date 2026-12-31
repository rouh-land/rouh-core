"""A shell command gone through as the shell would, its variables and its folder followed (`rouh/deletions.py`).

`rouh/shellread.py` reads the text into its parts. Here the parts are gone through in order: lists,
pipes, ``if`` and the loops, each word worked out every way it may turn out, and the shell's own
commands (``cd``, ``set``, ``export``, ``trap``), which change what the next one means. `_Reads` is the
half of the shell (`deletions._Shell`) that does so; the other half, in `rouh/deletions_verdicts.py`,
judges each command it comes to. Nothing is run. Standard library only.
"""
from __future__ import annotations

import itertools
import re

from . import shellread
from .deletions_paths import (ANY, HERE, MOST, SPLIT, TEMP, TEMP_MAYBE, _CLOSE, _COMMA, _GAP, _OPEN, _absolute,
                              _braces, _some)
from .deletions_commands import _DEVICE, _decodes
from .deletions_verdicts import LETS_IN, words_of
from .shellread import Unreadable

#: Files that are read and never run, by their ending.
_READ_ONLY = re.compile(r"\.(?:md|txt|log|html|css|json|csv|patch|diff)$")


class _State:
    """The variables, the folder and the rest, as they are at one place in the command."""

    def __init__(self) -> None:
        self.vars: dict[str, tuple] = {}
        self.cwd: tuple = (HERE,)
        self.old: tuple = (HERE,)
        self.stack: list[tuple] = []
        self.stops = False                          # set -e
        self.funcs: dict[str, tuple] = {}
        self.args: list[str] | None = None

    def copy(self) -> "_State":
        new = _State()
        new.vars, new.cwd, new.old = dict(self.vars), self.cwd, self.old
        new.stack, new.stops, new.funcs = list(self.stack), self.stops, dict(self.funcs)
        new.args = self.args
        return new

    def take(self, other: "_State") -> None:
        self.__dict__.update(other.copy().__dict__)

    def join(self, other: "_State") -> None:
        """This, or the other: what either may be."""
        for name in {*self.vars, *other.vars}:
            self.vars[name] = _some((*self.vars.get(name, (ANY,)), *other.vars.get(name, (ANY,))))
        self.cwd, self.old = _some((*self.cwd, *other.cwd)), _some((*self.old, *other.old))
        self.stops = self.stops and other.stops
        self.funcs = {**other.funcs, **self.funcs}


class _Reads:
    """Going through a command's parts in order: the reading half of `deletions._Shell`."""

    # --- running a list ------------------------------------------------------------------------

    def list(self, node: tuple) -> None:
        chain: list[tuple] = []
        for item in node[1]:
            chain.append(item)
            if item[1] not in ("&&", "||"):
                self.chain(chain)
                chain = []
        if chain:
            self.chain(chain)

    def chain(self, chain: list[tuple]) -> None:
        """Commands joined by && and ||: what is known after them is what holds however they went."""
        outer, self.unsure, self.fresh = (self.unsure, self.fresh), [], []
        ways: list[_State] = []
        before = ""
        for n, (node, op) in enumerate(chain):
            last = n == len(chain) - 1
            if before == "&&":
                ways.append(self.s.copy())
                self.sure()
            elif before == "||":
                failed = self.s.copy()
                if self.unsure:                     # what is on the right runs when cd failed
                    failed.cwd = _some([c for old in self.unsure for c in old])
                if _name_of(node) in ("exit", "return", "continue", "break"):
                    kept, self.s = self.s, failed
                    self.node(node)
                    self.s = kept
                    self.sure()
                    self.unsure = []
                    before = op
                    continue
                ways.append(self.s.copy())
                failed.join(self.s)
                self.s = failed
            unsure = len(self.unsure)
            kept = self.s.copy()
            # set -e stops only at the last of a chain, and at nothing inside the others.
            if not last and _name_of(node) != "set":
                self.s.stops = False
            self.node(node)
            if op == "&":
                self.s = kept
            elif not last and _name_of(node) != "set":
                self.s.stops = kept.stops
            if last and self.s.stops:
                self.unsure = self.unsure[:unsure]
            before = op
        if self.unsure:
            self.s.cwd = _some([*self.s.cwd, *(c for old in self.unsure for c in old)])
        for way in ways:
            self.s.join(way)
        self.unsure, self.fresh = outer

    def sure(self) -> None:
        """What came before worked: the folder mktemp was asked for is there."""
        for name in self.fresh:
            self.s.vars[name] = tuple(v.replace(TEMP_MAYBE, TEMP) for v in self.s.vars.get(name, ()))
        self.fresh = []

    def node(self, node: tuple) -> None:
        self.r.steps += 1
        if self.r.steps > 4000:
            raise Unreadable("too long")
        kind = node[0]
        if kind == "pipe":
            nodes, raws = node[1], node[2]
            if len(nodes) == 1:
                self.one(nodes[0], None)
                return
            for i, one in enumerate(nodes):         # each stage is a shell of its own
                inner = self.apart(self.s.copy())
                inner.one(one, (nodes[:i], "|".join(raws[:i])) if i else None)
                for body in inner.traps:
                    inner.list(shellread.read(body, self.depth + 1))
        elif kind == "list":
            self.list(node)
        else:
            self.one(node, None)

    def condition(self, node: tuple) -> None:
        """What an if or a while asks, where set -e stops nothing."""
        kept, self.s.stops = self.s.stops, False
        self.list(node)
        self.s.stops = kept

    def one(self, node: tuple, piped: tuple | None) -> None:
        kind = node[0]
        if kind == "cmd":
            self.simple(node, piped)
            return
        if kind == "func":
            self.s.funcs[node[1]] = node[2]
            return
        for redir in node[-1]:
            self.redirect(redir)
        if kind == "sub":
            inner = self.apart(self.s.copy())
            inner.piped = piped
            inner.list(node[1])
            for body in inner.traps:
                inner.list(shellread.read(body, self.depth + 1))
            return
        if piped and words_of(piped[1]):
            self.r.words(piped[1], self.where)      # handed to a loop, which may do anything with it
        if kind == "group":
            self.list(node[1])
        elif kind == "test":
            for word in node[1]:
                self.value(word)
        elif kind == "if":
            ways = []
            for condition, body in node[1]:
                self.condition(condition)
                kept = self.s.copy()
                self.list(body)
                ways.append(self.s)
                self.s = kept
            if node[2]:
                self.list(node[2])
            for way in ways:
                self.s.join(way)
        elif kind == "case":
            self.value(node[1])
            start, ways = self.s.copy(), []
            for body in node[2]:
                self.s = start.copy()
                self.list(body)
                ways.append(self.s)
            self.s = start
            for way in ways:
                self.s.join(way)
        elif kind == "while":
            for _again in range(2):
                self.condition(node[1])
                kept = self.s.copy()
                self.list(node[2])
                self.s.join(kept)
        elif kind == "for":
            values: list[str] = [ANY]
            if node[2] is not None:
                values = [v for word in node[2] for fields in self.fields(word) for v in fields]
                values = [v.replace(SPLIT, ANY) for v in values]
            if not values:
                return
            for _again in range(2):
                kept = self.s.copy()
                self.s.vars[node[1]] = _some(values)
                self.list(node[3])
                kept.vars.setdefault(node[1], (ANY,))
                self.s.join(kept)

    # --- words ---------------------------------------------------------------------------------

    def inner(self, node: tuple) -> str:
        """What a ``$(...)`` is replaced by: the folder mktemp made, a plain word, or ANY."""
        shell = self.apart(self.s.copy())
        shell.list(node)
        if len(node[1]) == 1 and node[1][0][0][0] == "pipe":
            stages = node[1][0][0][1]
            text = self.sent(stages)
            if text is not None and len(text) < 20_000:
                return text.rstrip("\n")
            for one in stages:
                if one[0] == "cmd" and one[2]:
                    argv = [v for word in one[2] for v in self.value(word)[:1]]
                    name = argv[0].rsplit("/", 1)[-1]
                    if _decodes(name, argv[1:]):
                        self.r.hidden = not self.r.packed
                    elif name in ("base64", "gbase64"):
                        self.r.packed = True
        if len(node[1]) == 1 and node[1][0][0][0] == "pipe" and len(node[1][0][0][1]) == 1:
            cmd = node[1][0][0][1][0]
            if cmd[0] == "cmd" and not cmd[1] and cmd[2]:
                name = self.value(cmd[2][0])
                if name == ("mktemp",):
                    return TEMP_MAYBE
                if name == ("pwd",) and len(self.s.cwd) == 1:
                    return self.s.cwd[0]
                if name and name[0] in ("date", "id", "whoami", "uuidgen", "hostname") and len(name) == 1:
                    return "0"
        return ANY

    def var(self, part: tuple) -> tuple:
        _var, name, op, word, _quoted = part
        if name == "#" and word:
            self.value(word)
        if name in ("#", "$", "?", "!", "-", "RANDOM", "SECONDS", "EPOCHSECONDS", "UID", "PPID", "BASHPID",
                    "LINENO", "USER", "LOGNAME", "HOSTNAME") and not op and name not in self.s.vars:
            return ("0",)
        inside = self.value(word) if word else ("",)
        if name.isdigit() and name != "0" and self.s.args is not None:
            at = int(name) - 1
            values: tuple = (self.s.args[at],) if at < len(self.s.args) else ("",)
        elif name in ("@", "*"):
            values = tuple(self.s.args) if self.s.args and len(self.s.args) == 1 else (SPLIT,)
        else:
            values = self.s.vars.get(name, ())
        if name == "PWD" and not values:
            values = self.s.cwd
        if name == "HOME" and not values:
            values = ("~",)
        if op in ("", ":?", "?"):
            if op and values:                       # it stops here when the variable is empty
                values = tuple(v.replace(TEMP_MAYBE, TEMP) for v in values if v)
            return values or (ANY,)
        if op in (":-", "-"):
            if name == "TMPDIR" and not values:
                return inside
            return _some([*(values or (ANY,)), *(inside if "" in values or not values else ())])
        if op in (":+", "+"):
            return _some(["", *inside])
        if op in (":=", "="):
            self.s.vars[name] = (ANY,)
        return (ANY,)

    def ways(self, word: list) -> list[list[tuple[str, bool]]]:
        """Every way the word's parts may turn out, each part with whether it is quoted."""
        each: list[list[tuple[str, bool]]] = []
        for part in word:
            if part[0] == "lit":
                text, quoted = part[1], part[2]
                if not quoted:
                    text = text.replace("{", _OPEN).replace("}", _CLOSE).replace(",", _COMMA)
                each.append([(text, True)])
            elif part[0] == "var":
                each.append([(v, part[4]) for v in self.var(part)])
            else:
                each.append([(self.inner(part[1]), part[2])])
        total = 1
        for part in each:
            total *= max(1, len(part))
        if total > MOST:
            raise Unreadable("too many ways")
        first = word[0] if word else None
        got = [list(way) for way in itertools.product(*each)]
        if first and first[0] == "lit" and not first[2] and re.match(r"~(?:/|$)", first[1]):
            home = self.s.vars.get("HOME", ("~",))
            got = [[(h + way[0][0][1:], True), *way[1:]] for way in got for h in home]
        return got

    def value(self, word) -> tuple:
        """The word as one value, never split: what a variable is given."""
        if isinstance(word, tuple):                 # a list
            for one in word[1]:
                self.value(one)
            return (SPLIT,)
        return _some(["".join(text for text, _q in way).replace(_OPEN, "{").replace(_CLOSE, "}")
                      .replace(_COMMA, ",") for way in self.ways(word)] or [""])

    def fields(self, word: list) -> list[list[str]]:
        """The word as the arguments it becomes, every way it may turn out."""
        out = []
        for way in self.ways(word):
            text = ""
            for piece, quoted in way:
                if not quoted:
                    piece = re.sub(r"[ \t\n]+", _GAP, piece.replace(ANY, SPLIT))
                text += piece
            quoted_empty = not text and any(p[0] == "lit" and p[2] for p in word)
            fields = [f for bit in text.split(_GAP) if bit for f in _braces(bit)]
            out.append(fields or ([""] if quoted_empty else []))
        return out

    # --- one command ---------------------------------------------------------------------------

    piped: tuple | None = None

    def redirect(self, redir: list) -> str:
        """A redirect: what it writes to is looked at, and what it reads in is given back."""
        op, word, doc = redir
        if op.startswith("<<"):
            return "\n".join(self.value(doc or [])[:1])
        for target in self.value(word):
            if ">" in op and "authorized_keys" in target:
                self.r.hold("lets in", "", self.where, LETS_IN)
            if ">" in op and _DEVICE.match(target):
                self.r.hold("erase", target, self.where)
        return ""

    def emptied(self, node: tuple) -> None:
        """``> file``, ``: > file``, ``cat /dev/null > file``: the file is there, and nothing is in it."""
        _cmd, _assigns, words, redirs = node
        nothing = not words
        if words and len(words) < 4:
            said = [self.value(w)[0] for w in words]
            nothing = said in ([":"], ["true"], ["cat", "/dev/null"], ["echo", "-n"], ["echo", "-n", ""], ["printf", ""])
        for op, word, _doc in redirs:
            for target in self.value(word) if op in (">", ">|", ">>", "&>", "&>>") else ():
                for cwd in self.s.cwd:
                    whole = _absolute(target, cwd)
                    if op in (">>", "&>>"):
                        self.r.added.add(whole)
                    elif not nothing:
                        self.r.wrote.add(whole)
                if nothing and op in (">", ">|"):
                    self.files("emptied", [target])

    def simple(self, node: tuple, piped: tuple | None) -> None:
        _cmd, assigns, words, redirs = node
        piped = piped or self.piped
        documents = [self.redirect(r) for r in redirs]
        if redirs:
            self.emptied(node)
        self.nothing_in = any(r[0] == "<" and "/dev/null" in self.value(r[1]) for r in redirs)
        document = "\n".join(d for d in documents if d)
        writes = [t for r in redirs if ">" in r[0] and r[0] != ">&" for t in self.value(r[1])
                  if t not in ("/dev/null", "/dev/stdout", "/dev/stderr") and not _READ_ONLY.search(t)]
        given = [(name, self.value(word), more) for name, word, more in assigns]
        if not words:
            for name, values, more in given:
                if more:
                    values = _some([a + b for a in self.s.vars.get(name, (ANY,)) for b in values])
                elif self.s.stops:
                    values = tuple(v.replace(TEMP_MAYBE, TEMP) if v == TEMP_MAYBE else v for v in values)
                self.s.vars[name] = values
                if TEMP_MAYBE in values:
                    self.fresh.append(name)
            return
        ways = [[]]
        for word in words:
            ways = [[*way, *fields] for way in ways for fields in self.fields(word)]
            if len(ways) > MOST:
                raise Unreadable("too many ways")
        start = self.s
        ends: list[_State] = []
        for way in ways:
            self.s = start.copy()
            if way:
                self.run(way, document, piped, writes)
            ends.append(self.s)
        self.s = ends[0]
        for end in ends[1:]:
            self.s.join(end)

    # --- the shell's own -----------------------------------------------------------------------

    def _cd(self, args, _document, _piped) -> None:
        paths = [a for a in args if a == "-" or not a.startswith("-")]
        was = self.s.cwd
        if paths and paths[0] == "-":
            self.s.cwd, self.s.old = self.s.old, was
            return
        path = paths[0] if paths else "~"
        whole = _some(_absolute(path, c) for c in was)
        self.s.cwd, self.s.old = whole, was
        # Rouh, and everybody, has these: any other folder may not be there, and then it stays.
        if not all(w in ("/", "/tmp", "/var/tmp", "~", TEMP, TEMP_MAYBE) or w in self.r.made or
                   (path in (".", "..")) for w in whole):
            self.unsure.append(was)

    def _pushd(self, args, document, piped) -> None:
        self.s.stack.append(self.s.cwd)
        self._cd(args, document, piped)

    def _popd(self, _args, _document, _piped) -> None:
        self.s.cwd = self.s.stack.pop() if self.s.stack else (HERE,)

    def _set(self, args, _document, _piped) -> None:
        for i, a in enumerate(args):
            if a == "--":
                self.s.args = args[i + 1:]
                return
            if re.match(r"-[a-zA-Z]*e", a) or (a == "errexit" and args[i - 1].endswith("o")):
                self.s.stops = True
            elif re.match(r"\+[a-zA-Z]*e", a):
                self.s.stops = False

    def _read(self, args, _document, _piped) -> None:
        for a in args:
            got = re.match(r"([A-Za-z_]\w*)", a)
            if got:
                self.s.vars[got[1]] = (ANY,)

    _mapfile = _readarray = _getopts = _let = _read

    def _printf(self, args, _document, _piped) -> None:
        if len(args) > 1 and args[0].startswith("-v"):
            self.s.vars[args[0][2:] or args[1]] = (ANY,)

    def _unset(self, args, _document, _piped) -> None:
        for a in args:
            self.s.vars[a] = ("",)

    def _export(self, args, _document, _piped) -> None:
        for a in args:
            name, is_set, value = a.partition("=")
            if is_set:
                self.s.vars[name.rstrip("+")] = (ANY if name.endswith("+") else value.replace(SPLIT, ANY),)

    _declare = _typeset = _local = _readonly = _export

    def _eval(self, args, document, piped) -> None:
        text = " ".join(args)
        if ANY in text or SPLIT in text:
            self.lost()
            self.r.words(text, self.where)
            if self.r.hidden:
                self.r.hold("hidden", "", self.where)
            return
        self.list(shellread.read(text, self.depth + 1))

    def lost(self) -> None:
        """Something ran here that this did not see: nothing known before still is."""
        self.s.vars = {name: (ANY,) for name in self.s.vars}
        self.s.cwd, self.s.funcs = (HERE,), {}

    def _source(self, args, _document, _piped) -> None:
        self.r.may_run(args)
        self.lost()

    def _trap(self, args, _document, _piped) -> None:
        args = args[1:] if args[:1] == ["--"] else args
        if len(args) > 1 and args[0] not in ("", "-") and not args[0].startswith("-"):
            self.traps.append(args[0])


def _name_of(node: tuple) -> str:
    """The name of a command on its own, or of the last in ``{ ...; exit 1; }``; "" for any other."""
    if node[0] == "pipe" and len(node[1]) == 1:
        node = node[1][0]
    if node[0] == "group" and node[1][1]:
        return _name_of(node[1][1][-1][0])
    if node[0] == "cmd" and node[2] and len(node[2][0]) == 1 and node[2][0][0][0] == "lit":
        return node[2][0][0][1]
    return ""
