"""A shell command read into its parts, so what it deletes can be told (`rouh/deletions.py`).

Bash as people and models write it: lists, pipelines, quotes, variables, ``$(...)``, here-documents,
functions, ``if``, ``for``, ``while`` and ``case``. Nothing is run. What it cannot read it says so
(`Unreadable`), and whoever asked then judges the command by its words alone. Standard library only.

A command is ``("list", [(node, op)])``, where a node is one of

- ``("pipe", [node], [raw text of each])``
- ``("cmd", assigns, words, redirs)``, with assigns ``[(name, word, appended)]`` (``("array",
  [word])`` for a list) and redirs ``[(op, word, document)]``
- ``("sub", list, redirs)`` and ``("group", list, redirs)``
- ``("if", [(condition, body)], otherwise, redirs)``, ``("while", condition, body, redirs)``
- ``("for", name, words or None, body, redirs)``, ``("case", word, [body], redirs)``
- ``("func", name, node)``, ``("test", [word], redirs)`` for ``[[ ]]`` and ``(( ))``

and a word is a list of parts: ``("lit", text, quoted)``, ``("var", name, operator, word, quoted)``,
``("sub", list, quoted)``.
"""
from __future__ import annotations

import re

_NAME = re.compile(r"[A-Za-z_]\w*")
_ASSIGN = re.compile(r"([A-Za-z_]\w*)(\[[^\]\n]*\])?(\+?)=")
_REDIR = re.compile(r"(?:\d+|\{\w+\})?(<<<|<<-|<<|<&|>&|&>>|&>|>>|>\||<>|<(?!\()|>(?!\())")
_RESERVED = frozenset({"then", "do", "done", "fi", "elif", "else", "esac", "}", "in"})
#: How deep brackets, substitutions and compound commands may go before it gives up.
DEEPEST = 40


class Unreadable(ValueError):
    """The command is not written in a way this reads."""


class _Reader:
    def __init__(self, text: str, depth: int = 0) -> None:
        if depth > DEEPEST:
            raise Unreadable("too deep")
        self.t, self.i, self.depth = text, 0, depth
        self.docs: list[list] = []          # here-documents whose text is still to come

    # --- small steps ---------------------------------------------------------------------------

    def at(self, what: str) -> bool:
        return self.t.startswith(what, self.i)

    def blanks(self) -> None:
        while self.i < len(self.t):
            c = self.t[self.i]
            if c in " \t\r":
                self.i += 1
            elif self.at("\\\n"):
                self.i += 2
            elif c == "#" and (self.i == 0 or self.t[self.i - 1] in " \t\r\n;&|()"):
                end = self.t.find("\n", self.i)
                self.i = len(self.t) if end < 0 else end
            else:
                return

    def newline(self) -> None:
        self.i += 1
        docs, self.docs = self.docs, []
        for redir, end, quoted, tabs in docs:
            lines = []
            while True:
                if self.i >= len(self.t):
                    break                   # bash takes the end of the text for the end of the document
                stop = self.t.find("\n", self.i)
                stop = len(self.t) if stop < 0 else stop
                line = self.t[self.i:stop]
                self.i = min(stop + 1, len(self.t))
                if (line.lstrip("\t") if tabs else line) == end:
                    break
                lines.append(line.lstrip("\t") if tabs else line)
            body = "\n".join(lines)
            redir[2] = [("lit", body, True)] if quoted else _Reader(body, self.depth + 1).quoted_text(None)

    def skip(self) -> None:
        """Blanks, comments and line ends."""
        while True:
            self.blanks()
            if self.i < len(self.t) and self.t[self.i] == "\n":
                self.newline()
            else:
                return

    def word_ahead(self) -> str:
        """The plain word here, to tell a reserved word by, or ""."""
        got = re.compile(r"[^\s;&|()<>\"'$`\\]+").match(self.t, self.i)
        if got is None:
            return ""
        after = self.t[got.end():got.end() + 1]
        return "" if after and after in "\"'$`\\" else got.group(0)

    def expect(self, word: str) -> None:
        self.skip()
        if self.word_ahead() != word:
            raise Unreadable(f"no {word}")
        self.i += len(word)

    # --- words ---------------------------------------------------------------------------------

    def word(self) -> list:
        parts: list = []
        plain: list[str] = []

        def flush() -> None:
            if plain:
                parts.append(("lit", "".join(plain), False))
                plain.clear()

        while self.i < len(self.t):
            c = self.t[self.i]
            if c in " \t\r\n;&|)" or (c in "<>" and not self.t.startswith("(", self.i + 1)):
                break
            if c == "(":
                raise Unreadable("a bracket in a word")
            if c in "<>":                   # <(...): what it runs matters, its name does not
                flush()
                self.i += 1
                parts.append(("sub", self.bracketed(), True))
            elif c == "\\":
                if self.i + 1 >= len(self.t):
                    raise Unreadable("ends in a backslash")
                flush()
                if self.t[self.i + 1] != "\n":
                    parts.append(("lit", self.t[self.i + 1], True))
                self.i += 2
            elif c == "'":
                flush()
                end = self.t.find("'", self.i + 1)
                if end < 0:
                    raise Unreadable("a quote left open")
                parts.append(("lit", self.t[self.i + 1:end], True))
                self.i = end + 1
            elif c == '"':
                flush()
                self.i += 1
                parts += self.quoted_text('"') or [("lit", "", True)]
            elif c == "`" or c == "$":
                flush()
                parts.append(self.dollar(False))
            else:
                plain.append(c)
                self.i += 1
        flush()
        return parts

    def quoted_text(self, end: str | None) -> list:
        """The inside of double quotes up to `end`, or a whole here-document (None)."""
        parts: list = []
        plain: list[str] = []
        while True:
            if self.i >= len(self.t):
                if end is None:
                    break
                raise Unreadable("a quote left open")
            c = self.t[self.i]
            if end is not None and c == end:
                self.i += 1
                break
            if c == "\\" and self.i + 1 < len(self.t) and self.t[self.i + 1] in '$`"\\\n':
                if self.t[self.i + 1] != "\n":
                    plain.append(self.t[self.i + 1])
                self.i += 2
            elif c in "$`":
                if plain:
                    parts.append(("lit", "".join(plain), True))
                    plain = []
                parts.append(self.dollar(True))
            else:
                plain.append(c)
                self.i += 1
        if plain:
            parts.append(("lit", "".join(plain), True))
        return parts

    def bracketed(self) -> tuple:
        """From an opening bracket to its closing one, read as commands."""
        self.i += 1
        inner = _Reader(self.t, self.depth + 1)
        inner.i = self.i
        got = inner.list({")"})
        inner.skip()
        if not inner.at(")"):
            raise Unreadable("a bracket left open")
        self.i = inner.i + 1
        return got

    def dollar(self, quoted: bool) -> tuple:
        if self.at("`"):
            end = self.i + 1
            while end < len(self.t) and self.t[end] != "`":
                end += 2 if self.t[end] == "\\" else 1
            if end >= len(self.t):
                raise Unreadable("a backtick left open")
            said = re.sub(r"\\([\\`$])", r"\1", self.t[self.i + 1:end])
            self.i = end + 1
            return ("sub", _Reader(said, self.depth + 1).whole(), quoted)
        if self.at("$(("):
            self.i += 1
            return ("var", "#", "", self.sum(), quoted)
        if self.at("$("):
            self.i += 1
            return ("sub", self.bracketed(), quoted)
        if self.at("${"):
            got = re.compile(r"\$\{(#|!)?([A-Za-z_]\w*|\d+|[@*#?$!-])(\[[^\]}]*\])?").match(self.t, self.i)
            if got is None or "$(" in (got[3] or "") or "`" in (got[3] or ""):
                raise Unreadable("an expansion")
            self.i = got.end()
            op = re.compile(r":?[-=?+]|[^}\w]?").match(self.t, self.i).group(0)
            self.i += len(op)
            inside = self.expansion_word()
            if got[1] == "#":
                return ("var", "#", "", None, quoted)
            name, op = got[2], ("?" + op if got[1] or got[3] else op)
            return ("var", name, op, inside, quoted)
        if not quoted and self.at("$'"):
            got = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S).match(self.t, self.i)
            if got is None:
                raise Unreadable("a quote left open")
            self.i = got.end()
            return ("lit", _codes(got[1]), True)
        if not quoted and self.at('$"'):
            raise Unreadable("a quote with codes in it")
        got = re.compile(r"\$([A-Za-z_]\w*|[0-9@*#?$!-])").match(self.t, self.i)
        if got is None:
            self.i += 1
            return ("lit", "$", True)
        self.i = got.end()
        return ("var", got[1], "", None, quoted)

    def sum(self) -> list:
        """``((...))``: a number, whatever it is, and the commands that are run for it."""
        level, at = 0, self.i
        while at < len(self.t):
            level += {"(": 1, ")": -1}.get(self.t[at], 0)
            at += 1
            if not level:
                break
        if level or self.t[at - 2:at] != "))":
            raise Unreadable("a sum")
        said = self.t[self.i + 2:at - 2]
        self.i = at
        return _Reader(said, self.depth + 1).quoted_text(None)

    def expansion_word(self) -> list:
        """What is said after the operator in ``${name:-...}``, up to its closing bracket."""
        parts: list = []
        plain: list[str] = []
        while True:
            if self.i >= len(self.t):
                raise Unreadable("an expansion left open")
            c = self.t[self.i]
            if c == "}":
                self.i += 1
                break
            if c in "\"'\\$`" and plain:
                parts.append(("lit", "".join(plain), True))
                plain = []
            if c == "\\":
                parts.append(("lit", self.t[self.i + 1:self.i + 2], True))
                self.i += 2
            elif c == "'":
                end = self.t.find("'", self.i + 1)
                if end < 0:
                    raise Unreadable("a quote left open")
                parts.append(("lit", self.t[self.i + 1:end], True))
                self.i = end + 1
            elif c == '"':
                self.i += 1
                parts += self.quoted_text('"')
            elif c in "$`":
                parts.append(self.dollar(True))
            else:
                plain.append(c)
                self.i += 1
        if plain:
            parts.append(("lit", "".join(plain), True))
        return parts

    # --- commands ------------------------------------------------------------------------------

    def whole(self) -> tuple:
        got = self.list(set())
        self.skip()
        if self.i < len(self.t):
            raise Unreadable("something left over")
        if self.docs:
            self.newline()
        return got

    def list(self, ends: set[str]) -> tuple:
        """Commands up to one of these words or marks, which is left to be read."""
        out: list = []
        while True:
            self.skip()
            if self.i >= len(self.t) or any(e in ")" and self.at(e) for e in ends) or \
                    (";;" in ends and self.at(";;")) or self.word_ahead() in ends:
                return ("list", out)
            node = self.pipeline()
            self.blanks()
            op = ";"
            for mark in ("&&", "||", ";;", ";", "&", "\n"):
                if self.at(mark):
                    if mark == ";;":
                        break
                    op = ";" if mark == "\n" else mark
                    if mark == "\n":
                        self.newline()
                    else:
                        self.i += len(mark)
                    break
            else:
                if self.i < len(self.t) and not self.at(")"):
                    raise Unreadable(f"at {self.t[self.i:self.i + 12]!r}")
            out.append((node, op))

    def pipeline(self) -> tuple:
        nodes, raws = [], []
        while True:
            self.skip()
            while self.word_ahead() in ("!", "time"):
                self.i += len(self.word_ahead())
                self.blanks()
                if self.at("-p "):
                    self.i += 2
                self.skip()
            start = self.i
            nodes.append(self.command())
            raws.append(self.t[start:self.i])
            self.blanks()
            if self.at("||") or not self.at("|"):
                return ("pipe", nodes, raws)
            self.i += 2 if self.at("|&") else 1

    def redirect(self, redirs: list) -> bool:
        got = _REDIR.match(self.t, self.i)
        if got is None:
            return False
        self.i = got.end()
        self.blanks()
        start = self.i
        word = self.word()
        if self.i == start:
            raise Unreadable("a redirect to nothing")
        redir = [got[1], word, None]
        if got[1] in ("<<", "<<-"):
            if any(p[0] != "lit" for p in word):
                raise Unreadable("a document's end")
            self.docs.append([redir, "".join(p[1] for p in word), any(p[2] for p in word), got[1] == "<<-"])
        elif got[1] == "<<<":
            redir[2] = word
        redirs.append(redir)
        return True

    def redirects(self) -> list:
        redirs: list = []
        while True:
            self.blanks()
            if not self.redirect(redirs):
                return redirs

    def command(self) -> tuple:
        ahead = self.word_ahead()
        if self.at("(("):
            return ("test", [self.sum()], self.redirects())
        if self.at("("):
            return ("sub", self.bracketed(), self.redirects())
        if ahead == "{":
            self.i += 1
            body = self.list({"}"})
            self.expect("}")
            return ("group", body, self.redirects())
        if ahead == "[[":
            self.i += 2
            words = []
            while True:
                self.skip()
                if self.word_ahead() == "]]":
                    self.i += 2
                    return ("test", words, self.redirects())
                if self.i >= len(self.t):
                    raise Unreadable("a test left open")
                start = self.i
                if self.t[self.i] in "<>&|()":
                    self.i += 1
                else:
                    words.append(self.word())
                if self.i == start:
                    raise Unreadable("a test")
        if ahead == "if":
            self.i += 2
            arms, otherwise = [], None
            while True:
                condition = self.list({"then"})
                self.expect("then")
                arms.append((condition, self.list({"elif", "else", "fi"})))
                self.skip()
                ahead = self.word_ahead()
                self.i += len(ahead)
                if ahead == "else":
                    otherwise = self.list({"fi"})
                    self.expect("fi")
                elif ahead == "elif":
                    continue
                elif ahead != "fi":
                    raise Unreadable("no fi")
                return ("if", arms, otherwise, self.redirects())
        if ahead in ("while", "until"):
            self.i += 5
            condition = self.list({"do"})
            return ("while", condition, self.do(), self.redirects())
        if ahead in ("for", "select"):
            self.i += len(ahead)
            self.blanks()
            if self.at("(("):
                sums = self.sum()
                self.skip()
                if self.at(";"):
                    self.i += 1
                return ("while", ("list", [(("test", [sums], []), ";")]), self.do(), self.redirects())
            got = _NAME.match(self.t, self.i)
            if got is None:
                raise Unreadable("a for")
            self.i = got.end()
            self.skip()
            words = None
            if self.word_ahead() == "in":
                self.i += 2
                words = []
                while True:
                    self.blanks()
                    if self.i >= len(self.t) or self.t[self.i] in ";\n":
                        break
                    start = self.i
                    words.append(self.word())
                    if self.i == start:
                        raise Unreadable("a for")
            self.blanks()
            if self.at(";"):
                self.i += 1
            return ("for", got[0], words if ahead == "for" else None, self.do(), self.redirects())
        if ahead == "case":
            self.i += 4
            self.blanks()
            word = self.word()
            self.expect("in")
            bodies = []
            while True:
                self.skip()
                if self.word_ahead() == "esac":
                    self.i += 4
                    return ("case", word, bodies, self.redirects())
                if self.at("("):
                    self.i += 1
                while not self.at(")"):
                    self.blanks()
                    start = self.i
                    if self.at("|"):
                        self.i += 1
                    elif not self.at(")"):
                        pattern = self.word()
                        if self.i == start or any(p[0] == "sub" for p in pattern):
                            raise Unreadable("a case")
                self.i += 1
                bodies.append(self.list({"esac", ";;"}))
                self.skip()
                if self.at(";;"):
                    self.i += 3 if self.at(";;&") else 2
        if ahead == "function":
            self.i += 8
            self.blanks()
            got = re.compile(r"[\w-]+(?:[ \t]*\([ \t]*\))?").match(self.t, self.i)
            if got is None:
                raise Unreadable("a function")
            self.i = got.end()
            self.skip()
            return ("func", got[0].split("(")[0].strip(), self.command())
        got = re.compile(r"([A-Za-z_][\w-]*)[ \t]*\([ \t]*\)").match(self.t, self.i)
        if got is not None:
            self.i = got.end()
            self.skip()
            return ("func", got[1], self.command())
        if ahead in _RESERVED or ahead == "coproc":
            raise Unreadable(f"{ahead} on its own")
        return self.simple()

    def do(self) -> tuple:
        self.expect("do")
        body = self.list({"done"})
        self.expect("done")
        return body

    def simple(self) -> tuple:
        assigns, words, redirs = [], [], []
        while True:
            self.blanks()
            if self.i >= len(self.t) or self.t[self.i] in "\n;&|)":
                if not self.at("&>"):
                    break
            if self.redirect(redirs):
                continue
            got = None if words else _ASSIGN.match(self.t, self.i)
            if got is not None:
                self.i = got.end()
                if got[2] and ("$(" in got[2] or "`" in got[2]):
                    raise Unreadable("a command in a list's place")
                if self.at("("):
                    assigns.append((got[1], ("array", self.array()), False))
                elif got[2]:
                    assigns.append((got[1], ("array", [self.word()]), False))
                else:
                    assigns.append((got[1], self.word(), bool(got[3])))
                continue
            start = self.i
            words.append(self.word())
            if self.i == start:
                raise Unreadable(f"at {self.t[self.i:self.i + 12]!r}")
        if not (assigns or words or redirs):
            raise Unreadable("no command")
        return ("cmd", assigns, words, redirs)

    def array(self) -> list:
        self.i += 1
        words = []
        while True:
            self.skip()
            if self.at(")"):
                self.i += 1
                return words
            start = self.i
            words.append(self.word())
            if self.i == start:
                raise Unreadable("a list")


_CODE = re.compile(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,3}|c.|.)", re.S)
_LETTERS = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b", "E": "\x1b"}


def _codes(text: str) -> str:
    """The inside of ``$'...'``: its codes as the characters they are."""
    def one(got) -> str:
        said = got[1]
        if said[0] in "xuU" and len(said) > 1:
            at = int(said[1:], 16)
            return chr(at) if at < 0x110000 else ""
        if said[0] in "01234567":
            return chr(int(said, 8) & 255)
        return _LETTERS.get(said, said if len(said) == 1 else "")
    return _CODE.sub(one, text)


def read(text: str, depth: int = 0) -> tuple:
    """The whole command, read, or `Unreadable`."""
    try:
        return _Reader(str(text or ""), depth).whole()
    except (IndexError, RecursionError, AttributeError) as exc:
        raise Unreadable(str(exc)) from exc


__all__ = ["DEEPEST", "Unreadable", "read"]
