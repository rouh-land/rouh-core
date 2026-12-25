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
Standard library only, and nothing is ever run.
"""
from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

from . import shellread
from .shellread import Unreadable

DELETES, LETS_IN = "deletes_for_good", "outsider_access"

#: The words that make a command worth reading, and what they are. Each reads one line.
WORDS = (
    (r"\brm\b[^|;&\n]*\s-(?:[a-zA-Z]*[rR][a-zA-Z]*)\b|\brm\b[^|;&\n]*--recursive", DELETES),
    (r"\b(?:shred|wipefs|mkfs(?:\.\w+)?|blkdiscard)\b", DELETES),
    (r"\bdd\b[^|;&\n]*\bof=", DELETES),
    (r"\bfind\b[^|;&\n]*\s-delete\b", DELETES),
    (r"\bgit\b[^|;&\n]*\bpush\b[^|;&\n]*(?:\s--force\b|\s-f\b|\s--delete\b|\s:[\w/.-]+)", DELETES),
    (r"\bgit\b[^|;&\n]*\b(?:clean\s+-[a-zA-Z]*f|branch\s+-D|reset\s+--hard|stash\s+(?:drop|clear)|"
     r"reflog\s+expire|gc\s+--prune)", DELETES),
    (r"\bdocker\b[^|;&\n]*\b(?:volume\s+(?:rm|prune)|system\s+prune|rm\b[^|;&\n]*\s-v\b|"
     r"compose\b[^|;&\n]*\bdown\b[^|;&\n]*\s-v\b)", DELETES),
    (r"(?i)\b(?:drop\s+(?:table|database|schema)|truncate\s+table|delete\s+from)\b", DELETES),
    (r"\b(?:ssh-copy-id)\b|authorized_keys", LETS_IN),
)
_WORDS = tuple((re.compile(pattern), key) for pattern, key in WORDS)


def words_of(text: str) -> str:
    """The key the words alone would make this, or ""."""
    return next((key for pattern, key in _WORDS if pattern.search(text)), "")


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

#: Files that are read and never run, by their ending.
_READ_ONLY = re.compile(r"\.(?:md|txt|log|html|css|json|csv|patch|diff)$")
#: What a Python program has to have in it to run a command or change a database.
_RUNS = re.compile(r"subprocess|\bos\.(?:system|popen|exec|spawn|posix)|\b(?:exec|eval|compile)\(|execute|"
                   r"connect|\bpty\b|create_sub|runpy|importlib|__import__|paramiko|rmtree|manage\.py")
_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ash", "ksh"})
_SQL = frozenset({"psql", "mysql", "mariadb", "sqlite3", "duckdb", "clickhouse-client"})
#: Commands that only read or print what they are given: words in them are only words.
_ONLY_WORDS = frozenset(
    "[ basename cat cksum cmp column comm curl cut date df diff dirname du echo egrep expr false fgrep file "
    "fold gh grep head hostname id jq less ls md5sum more nl paste pgrep pidof printf ps pwd readlink realpath "
    "rev rg seq sha256sum sleep sort stat strings tac tail test tr tree true type uname uniq uptime wait wc "
    "which whoami xxd yq zcat zgrep".split())
#: Commands that change nothing of what a word means here, and run none of their words.
_PLAIN = frozenset(
    "break chmod chown continue cp exit gzip gunzip kill logout mkdir return rmdir shift tee touch "
    "umask unzip zip :".split())
#: What passes its input on without running it, between ``find`` and ``xargs``.
_FILTERS = frozenset({"grep", "egrep", "fgrep", "head", "tail", "sort", "uniq", "cat"})
#: Their options that take a value, for finding the command after them.
_TAKES = {
    "sudo": "-u -g -h -p -C -T -U -R -D -r -t", "doas": "-u -C", "nice": "-n", "ionice": "-c -n -p",
    "timeout": "-s -k --signal --kill-after", "env": "-u -C -S", "stdbuf": "-i -o -e", "watch": "-n",
    "xargs": "-n -L -P -s -d -E -a -I --max-args --max-procs --delimiter --arg-file",
    "runuser": "-u -g -G", "su": "-s -g -G",
    "ssh": "-B -b -c -D -E -e -F -I -i -J -L -l -m -O -o -p -Q -R -S -W -w",
    "docker": "-H --host --context -c -l --log-level", "podman": "",
    "docker exec": "-u --user -w --workdir -e --env --env-file --detach-keys --index",
    "compose": "-f --file -p --project-name --project-directory --profile --env-file",
    "git": "-c --git-dir --work-tree --namespace",
}


@dataclass(frozen=True)
class Held:
    """One thing a command does that waits for a yes: its key, a kind, what it is done to, where."""

    key: str
    kind: str
    what: str = ""
    where: str = ""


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


class _Shell:
    """One shell running one command: this one, or one it starts, here or somewhere else."""

    def __init__(self, reading: _Reading, where: str = "", depth: int = 0, state: _State | None = None) -> None:
        self.r, self.where, self.depth = reading, where, depth
        self.s = state or _State()
        self.traps: list[str] = []
        self.unsure: list[tuple] = []               # folders a failed cd would have left it in
        self.fresh: list[str] = []                  # variables mktemp set in the command before
        self.calls = 0

    # --- running a list ------------------------------------------------------------------------

    def script(self, text: str) -> None:
        """A whole command: read, run through, and its traps at the end."""
        if self.depth > 8:
            raise Unreadable("too deep")
        self.list(shellread.read(text, self.depth))
        for body in self.traps:
            self.list(shellread.read(body, self.depth + 1))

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

    def apart(self, state: _State | None = None, where: str | None = None) -> "_Shell":
        return _Shell(self.r, self.where if where is None else where, self.depth + 1, state)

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
        return ""

    def simple(self, node: tuple, piped: tuple | None) -> None:
        _cmd, assigns, words, redirs = node
        piped = piped or self.piped
        documents = [self.redirect(r) for r in redirs]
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

    def run(self, argv: list[str], document: str = "", piped: tuple | None = None, writes=()) -> None:
        """One command with its arguments: `document` and `piped` are what it is given to read."""
        name = argv[0].rsplit("/", 1)[-1]
        args = argv[1:]
        said = " ".join(argv)
        read = "\n".join(x for x in (document, piped[1] if piped else "") if x)
        if name in self.s.funcs and "/" not in argv[0]:
            self.calls += 1
            if self.calls > 20:
                raise Unreadable("a function that calls itself")
            kept, self.s.args = self.s.args, args
            self.node(self.s.funcs[name]) if self.s.funcs[name][0] == "list" else self.one(self.s.funcs[name], piped)
            self.s.args = kept
            self.calls -= 1
            return
        handler = getattr(self, "_" + name.replace("-", "_").replace(".", "_"), None) \
            if re.fullmatch(r"[a-z][\w.-]*", name) else None
        if name.startswith("mkfs"):
            handler = self._wipefs
        if name in _SHELLS:
            return self.shell(args, document, piped)
        if name in _SQL:
            return self.sql(name, args, read)
        if name in _WRAPPERS:
            return self.wrapped(name, args, document, piped)
        if handler is not None and (name in _HANDLED or name.startswith("mkfs")) and (
                name != "printf" or args[:1] and args[0].startswith("-v")):
            if "authorized_keys" in said and name not in ("ssh", "docker", "podman", "xargs", "eval", "trap", "git"):
                self.r.hold("lets in", "", self.where, LETS_IN)
            return handler(args, document, piped)
        if name in _ONLY_WORDS or (name == "sed" and not any(re.match(r"-[a-zA-Z]*i|--in-place", a) for a in args)):
            if writes:
                self.r.write(document or f"{' '.join(args)}\n{read}", writes)
            return
        if name == "tee":
            if "authorized_keys" in said:
                self.r.hold("lets in", "", self.where, LETS_IN)
            self.r.write(document or read, [a for a in args if not a.startswith("-")])
            return
        if name == "sed" and "authorized_keys" not in said:
            self.r.write(said, args)
            return
        if name in ("tar", "zip") and any(a == "--remove-files" or (name == "zip" and re.match(r"-[a-zA-Z]*m", a))
                                          for a in args):
            self.r.moved.append(args[-1])
        if name in _PLAIN or name in ("alias", "mktemp", "tar"):
            if name in ("alias", "cp", "chmod", "chown", "tar"):
                self.r.words(said, self.where)
            if name in ("cp", "tar"):
                self.r.may_run(args)
            if name == "mkdir":
                for a in args:
                    if not a.startswith("-"):
                        self.r.made.update(_absolute(a, c) for c in self.s.cwd)
            return
        # Anything else may run what it is given.
        self.r.may_run(argv)
        if re.fullmatch(r"python[\d.]*", name) and not _RUNS.search(f"{said}\n{document}"):
            self.r.write(f"{said}\n{document}", ())
            self.r.words(piped[1] if piped else "", self.where, name)
            return
        self.r.words(f"{said}\n{read}", self.where, name if re.fullmatch(r"[\w.-]+", name) else "")

    def deletes(self, kind: str, paths: list[str]) -> None:
        for path in paths:
            wholes = [_absolute(path, cwd) for cwd in self.s.cwd]
            own = [temporary(w) or w in ("/dev/null", "/dev/stdout") for w in wholes]
            for whole, mine in zip(wholes, own):
                if mine:
                    self.r.used.append((kind, whole + ("/." if path.endswith("/") else ""), self.where))
                elif any(own) or temporary(whole.replace(TEMP_MAYBE, TEMP)):
                    self.r.hold("unchecked", whole, self.where)
                else:
                    self.r.hold(kind, whole, self.where)

    def _rm(self, args, _document, piped) -> None:
        flags, paths = _split(args)
        if any(f.startswith("--r") or re.match(r"-[a-zA-Z]*[rR]", f) for f in flags):
            self.deletes("delete", [p for p in paths if p])

    def _find(self, args, document, piped) -> None:
        links = False
        while args and args[0] in ("-H", "-L", "-P"):
            links = links or args[0] == "-L"
            args = args[1:]
        n = next((i for i, a in enumerate(args) if a.startswith(("-", "!", "(")) and a != "-"), len(args))
        roots, tests = args[:n] or ["."], args[n:]
        named = next((tests[i + 1] for i, a in enumerate(tests[:-1]) if a in ("-name", "-iname")), "")
        if "-delete" in tests:
            if links:
                self.r.linked = True
            for root in roots:
                self.deletes("find", [f"{root}/{named}" if named and "/" not in named else root])
        i = 0
        while i < len(tests):
            if tests[i] in ("-exec", "-execdir", "-ok", "-okdir"):
                end = next((j for j in range(i + 1, len(tests)) if tests[j] in (";", "+")), len(tests))
                command = tests[i + 1:end]
                for root in roots if command else ():
                    self.run([a.replace("{}", self.under(root, named)) for a in command])
                i = end
            i += 1

    def under(self, root: str, named: str = "") -> str:
        """What a ``find`` in this folder finds."""
        if all(temporary(_absolute(root, c)) for c in self.s.cwd):
            return f"{root}/found"
        return f"{root}/**/{named}" if named else f"{root}/*"

    def _xargs(self, args, document, piped) -> None:
        opts, rest = _command(args, _TAKES["xargs"])
        if not rest:
            return
        token = next((o[2:] or None for o in opts if o.startswith("-I")), "")
        if token is None:
            token = opts[opts.index("-I") + 1] if opts.index("-I") + 1 < len(opts) else "{}"
        found = self.found(piped) or [SPLIT]
        for one in found:
            self.run([a.replace(token, one) for a in rest] if token else [*rest, one], document)

    def found(self, piped: tuple | None) -> list[str]:
        """The files a pipeline names, when what starts it is a ``find`` or an ``ls -d``."""
        if not piped or not piped[0] or piped[0][0][0] != "cmd":
            return []
        for node in piped[0][1:]:
            if node[0] != "cmd" or not node[2] or self.value(node[2][0])[0] not in _FILTERS:
                return []
        ways = [[]]
        for word in piped[0][0][2]:
            ways = [[*way, *fields] for way in ways for fields in self.fields(word)]
        if len(ways) != 1 or not ways[0]:
            return []
        name, *args = ways[0]
        if name == "find" and "-L" not in args:
            n = next((i for i, a in enumerate(args) if a.startswith(("-", "!", "("))), len(args))
            named = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-name", "-iname")), "")
            return [self.under(root, named) for root in args[:n] or ["."]]
        flags, paths = _split(args)
        return paths if name == "ls" and any("d" in f for f in flags) else []

    def _shred(self, args, _document, _piped) -> None:
        values = [a for i, a in enumerate(args) if not a.startswith("-") and (not i or args[i - 1] not in ("-n", "-s"))]
        self.deletes("erase", values)

    _wipefs = _blkdiscard = _shred

    def _dd(self, args, _document, _piped) -> None:
        self.deletes("erase", [a[3:] for a in args if a.startswith("of=")])

    def _mv(self, args, _document, _piped) -> None:
        flags, paths = _split(args)
        for cwd in self.s.cwd:
            whole = [_absolute(p, cwd) for p in paths]
            if len(whole) > 1 and (_into(whole[-1]) or any(f.startswith(("-t", "--t")) for f in flags)):
                self.r.moved += [p for p in whole[:-1] if not temporary(p)]

    def _rsync(self, args, _document, _piped) -> None:
        if any(a.startswith("--remove-s") for a in args):
            self.r.moved.append(next((a for a in args if not a.startswith("-")), ANY))
        self.r.words(" ".join(args), self.where)

    def _ln(self, _args, _document, _piped) -> None:
        self.r.linked = True

    def _mount(self, args, _document, _piped) -> None:
        self.r.mounted = self.r.mounted or len(args) > 1

    def _ssh_copy_id(self, _args, _document, _piped) -> None:
        self.r.hold("lets in", "", self.where, LETS_IN)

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

    # --- a command that runs another -----------------------------------------------------------

    def wrapped(self, name: str, args, document, piped) -> None:
        opts, rest = _command(args, _TAKES.get(name, ""))
        if name in ("su", "runuser") or (name in ("sudo", "doas") and not rest):
            script = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-c", "--command")), None)
            if script is not None:
                return self.apart().script(script)
            if name == "su":
                return self.shell([], document, piped)
        if name == "env":
            while rest and re.match(r"[A-Za-z_]\w*=", rest[0]):
                rest = rest[1:]
        if name in ("timeout", "chroot") and rest:
            rest = rest[1:]
        if name in ("command", "builtin") and any(o in ("-v", "-V") for o in opts):
            return
        if name == "watch" and rest:
            return self.apart(self.s.copy()).script(" ".join(rest))
        if rest:
            self.run(rest, document, piped)
        elif document or piped:
            self.shell([], document, piped)
        else:
            self.r.words(" ".join(args), self.where)

    def shell(self, args, document, piped, where: str | None = None) -> None:
        """A shell started with a script of its own, given as words or to read."""
        inner = self.apart(where=where)
        script, i = None, 0
        while i < len(args) and args[i].startswith(("-", "+")):
            if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", args[i]):
                script = args[i + 1] if i + 1 < len(args) else ""
                inner.s.args = args[i + 3:]
                break
            if args[i] in ("-o", "-O", "+o", "+O"):
                i += 1
            if args[i] == "-s" or args[i] == "--":
                break
            i += 1
        if script is not None:
            if ANY in script or SPLIT in script:
                self.r.words(script, inner.where)
            inner.script(script)
        elif i < len(args) and not args[i].startswith("-"):
            self.r.may_run(args[i:])                # a file, whose words are judged where it is written
        elif document:
            inner.script(document)
        elif piped:
            self.r.words(piped[1], inner.where)

    def _ssh(self, args, document, piped) -> None:
        opts, rest = _command(args, _TAKES["ssh"])
        if not rest:
            return
        self.r.words(" ".join(opts), self.where)
        host = rest[0].rsplit("@", 1)[-1]
        rest = rest[1:]
        while rest and rest[0].startswith("-") and rest[0] != "--":
            opts, rest = _command(rest, _TAKES["ssh"])
        rest = rest[1:] if rest[:1] == ["--"] else rest
        where = f"on {_said(host)}" if _MARKS.search(host) is None else "on another machine"
        if not rest:
            return self.shell([], document, piped, where)
        script = " ".join(rest)
        inner = self.apart(where=where)
        if document or piped:
            inner.piped = ([], "\n".join(x for x in (document, piped[1] if piped else "") if x))
            if document and re.match(r"\s*(?:sudo\s+(?:-\w+\s+)*)?(?:env\s+(?:\w+=\S*\s+)*)?"
                                     r"(?:ba|z|da|a|k)?sh(?:\s+-(?:s|l|ls|e|x|ex|eu)*)*\s*(?:--\s*)?$", script):
                return self.apart(where=where).script(document)
        inner.script(script)

    def _docker(self, args, document, piped) -> None:
        _opts, rest = _command(args, _TAKES["docker"])
        if not rest:
            return
        verb, rest = rest[0], rest[1:]
        compose = verb in ("compose", "stack")
        if compose:
            _opts, rest = _command(rest, _TAKES["compose"])
            verb, rest = (rest[0], rest[1:]) if rest else ("", [])
        if verb in ("container", "volume", "system", "image", "network", "builder") and rest:
            verb, rest = (rest[0] if verb == "container" else f"{verb} {rest[0]}"), rest[1:]
        flags, names = _split(rest)
        if verb == "exec":
            _opts, rest = _command(rest, _TAKES["docker exec"])
            if len(rest) > 1:
                self.apart(where=_and(f"in the container {_said(rest[0])}", self.where)).run(rest[1:], document, piped)
        elif verb in ("run", "create", "volume create"):
            made = [rest[i + 1] for i, a in enumerate(rest[:-1]) if a == "--name"]
            made += [a.split("=", 1)[1] for a in rest if a.startswith("--name=")]
            self.r.made.update(f"docker:{n}" for n in (names if verb == "volume create" else made))
            at = next((i for i, a in enumerate(rest) if i and a.rsplit("/", 1)[-1] in
                       _SHELLS | _SQL | _HANDLED_FILES), None)
            if re.search(r"(?::|(?:target|dst|destination)=)/(?:tmp|var/tmp|dev/shm)\b", " ".join(rest)):
                self.r.mounted = True               # somebody's folder, named as a temporary one inside
            if at is not None and verb == "run":
                self.apart(where=_and("in a container", self.where)).run(rest[at:], document, piped)
            elif verb == "run" and words_of(" ".join(rest).replace("--rm", "")):
                self.r.words(" ".join(rest).replace("--rm", ""), self.where)
        elif verb in ("rm", "volume rm") and (verb != "rm" or compose or any(
                re.match(r"-[a-zA-Z]*v", f) or f == "--volumes" for f in flags)):
            for one in names or [ANY]:
                if f"docker:{one}" not in self.r.made and not (compose and not flags):
                    self.r.hold("container" if verb == "rm" else "volume", one, self.where)
        elif verb == "volume prune":
            self.r.hold("volumes", "", self.where)
        elif verb == "system prune":
            self.r.hold("prune", "", self.where)
        elif verb == "down" and any(re.match(r"-[a-zA-Z]*v", f) or f == "--volumes" for f in flags):
            self.r.hold("compose", "", self.where)

    _podman = _docker

    def sql(self, name: str, args, read: str) -> None:
        if name in ("sqlite3", "duckdb"):
            base = next((a for a in args if not a.startswith("-")), ":memory:")
            if base == ":memory:" or all(temporary(_absolute(base, c)) for c in self.s.cwd):
                self.r.used.append(("delete", TEMP if base == ":memory:" else _absolute(base, self.s.cwd[0]), self.where))
                return
        text = " ".join(args) + "\n" + read
        for got in re.finditer(r"(?i)\b(drop\s+(?:table|database|schema)|truncate\s+table|delete\s+from)\s+"
                               r"(?:if\s+exists\s+)?(?:only\s+)?[\"'`]*([\w.]*)", text):
            verb = got[1].lower().split()
            kind = {"drop": f"drop {verb[-1]}", "truncate": "empty", "delete": "rows"}[verb[0]]
            self.r.hold(kind, got[2], self.where)
        if words_of(text) == LETS_IN:
            self.r.words(text, self.where)

    def _git(self, args, document, piped) -> None:
        cwds = self.s.cwd
        opts, rest = _command(args, _TAKES["git"] + " -C")
        for i, o in enumerate(opts[:-1]):
            if o == "-C":
                cwds = tuple(_absolute(opts[i + 1], c) for c in cwds)
        if not rest or any(o.startswith(("--git-dir", "--work-tree")) for o in opts):
            if words_of("git " + " ".join(rest)):
                self.r.hold("unsaved", ANY, self.where)
            return
        self.r.words(" ".join(opts), self.where, "git")
        verb, rest = rest[0], rest[1:]
        flags, names = _split(rest)
        short = "".join(f[1:] for f in flags if not f.startswith("--"))
        if verb == "clone":
            url = names[0] if names else ""
            folder = names[1] if len(names) > 1 else re.sub(r"\.git$", "", url.rstrip("/").rsplit("/", 1)[-1])
            self.r.made.update(_absolute(folder, c) for c in cwds if folder)
        elif verb == "push":
            if "--dry-run" in flags or "n" in short:
                return
            branch = _said(names[1].lstrip("+:").split(":")[-1]) if len(names) > 1 else ""
            if "--delete" in flags or "d" in short or any(n.startswith(":") for n in names[1:]):
                self.r.hold("online branch", branch, self.where)
            elif any(f.startswith("--force") for f in flags) or "f" in short or any(n.startswith("+") for n in names[1:]):
                self.r.hold("online history", branch, self.where)
        elif verb in ("filter-branch", "submodule", "bisect", "rebase", "worktree", "config"):
            self.r.words(" ".join(rest), self.where, "git")
        else:
            kind = ""
            if verb == "reset" and "--hard" in flags:
                kind = "unsaved"
            elif verb == "clean" and ("f" in short or "--force" in flags) and "n" not in short and "--dry-run" not in flags:
                kind = "untracked"
            elif verb == "branch" and ("D" in short or ("d" in short and "f" in short)):
                kind = "branch"
            elif verb == "stash" and names[:1] in (["drop"], ["clear"]):
                kind = "stash"
            elif (verb == "reflog" and names[:1] == ["expire"]) or (verb == "gc" and any(f.startswith("--prune") for f in flags)):
                kind = "history"
            elif verb == "rm" and ("f" in short or "--force" in flags) and "--cached" not in flags:
                return self.deletes("delete", names)
            if kind:
                for cwd in cwds:
                    if temporary(cwd):
                        self.r.used.append((kind, cwd, self.where))
                    else:
                        self.r.hold(kind, " ".join(names) if kind == "branch" else cwd, self.where)

    def _gh(self, args, _document, _piped) -> None:
        if args[:2] == ["repo", "clone"]:
            self._git(["clone", *[a for a in args[2:] if a != "--"][:2]], "", None)


#: Commands with a method of their own here, by their name.
_HANDLED_FILES = frozenset({"rm", "find", "shred", "dd", "wipefs", "xargs"})
_HANDLED = _HANDLED_FILES | frozenset(
    "blkdiscard mv rsync ln mount ssh-copy-id cd pushd popd set read mapfile readarray getopts let printf unset "
    "export declare typeset local readonly eval source trap ssh docker podman git gh".split())
_WRAPPERS = frozenset("sudo doas env nohup time nice ionice timeout exec command builtin stdbuf setsid watch su "
                      "runuser chroot".split())


def _name_of(node: tuple) -> str:
    """The name of a command on its own, or of the last in ``{ ...; exit 1; }``; "" for any other."""
    if node[0] == "pipe" and len(node[1]) == 1:
        node = node[1][0]
    if node[0] == "group" and node[1][1]:
        return _name_of(node[1][1][-1][0])
    if node[0] == "cmd" and node[2] and len(node[2][0]) == 1 and node[2][0][0][0] == "lit":
        return node[2][0][0][1]
    return ""


def _split(args) -> tuple[list[str], list[str]]:
    """The options, and the rest."""
    flags, rest = [], []
    for i, a in enumerate(args):
        if a == "--":
            rest += args[i + 1:]
            break
        (flags if a.startswith("-") and len(a) > 1 else rest).append(a)
    return flags, rest


def _command(args, takes: str) -> tuple[list[str], list[str]]:
    """The options before a command, each with its value, and the command."""
    takes, i = takes.split(), 0
    while i < len(args) and args[i].startswith("-") and len(args[i]) > 1:
        if args[i] == "--":
            return list(args[:i]), list(args[i + 1:])
        i += 2 if args[i] in takes else 1
    return list(args[:i]), list(args[i:])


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


def _and(inner: str, outer: str) -> str:
    return f"{inner} {outer}".strip()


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


def _found(path: str) -> str:
    first, _slash, last = path.rpartition("/")
    if first and re.search(r"[*?\[]", last):
        return f"{_folder(first)} (named {_said(last)})"
    return _folder(path)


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
