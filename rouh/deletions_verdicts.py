"""What each command in a shell command deletes, one command at a time (`rouh/deletions.py`).

The words that make a command worth reading (`WORDS`), the commands known here by name, and what each
does with its arguments: held as something that waits for a yes, let go as its own temporary file, or
followed into the command it runs. `_Judges` is the half of the shell (`deletions._Shell`) that judges;
the other half, in `rouh/deletions_reading.py`, goes through the lists and works the words out.
Standard library only.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .deletions_paths import ANY, SPLIT, TEMP, TEMP_MAYBE, _MARKS, _absolute, _into, _said, temporary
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
#: And since 31 December 2026 the plainest of the others, for a place this cannot read as what it is: a
#: script inside another program's words, a command left open. What is read is judged by what it does.
_MORE = re.compile(
    r"\b(?:rmtree|unlinkSync|rmSync|remove_tree)\s*\(|\bos\.(?:remove|unlink)\(|\brimraf\s+[\w./~]|"
    r"\btruncate\b[^|;&\n]{0,200}?\s(?:-s\s*0|--size[= ]0)\b|\brsync\b[^|;&\n]{0,200}?\s--delete|"
    r"\b(?:terraform|tofu|pulumi|cdk)\s+(?:-\S+\s+){0,6}destroy\b|"
    r"\bdropdb\s+[\w-]|\bgit\b[^|;&\n]{0,200}?\b(?:checkout\s+(?:--\s+)?\.(?:\s|$)|restore\s+\.)")
#: A command left open or written oddly, judged by its first word alone.
_FIRST = re.compile(r"(?:^|[;&|(`\n]\s*)(?:sudo\s+(?:-\w+\s+)*)?(?:rm|unlink|shred|truncate)\s")


def words_of(text: str, more: bool = True) -> str:
    """The key the words alone would make this, or "". `more` is False where the program they are in
    was read as what it is, so only the old list still holds it."""
    return next((key for pattern, key in _WORDS if pattern.search(text)),
                DELETES if more and _MORE.search(text) else "")


# --- the commands known here ---------------------------------------------------------------------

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
#: Commands with a method of their own here, by their name.
_HANDLED_FILES = frozenset({"rm", "find", "shred", "dd", "wipefs", "xargs", "truncate", "unlink"})
_HANDLED = (_HANDLED_FILES - {"truncate", "unlink"}) | frozenset(
    "blkdiscard mv rsync ln mount ssh-copy-id cd pushd popd set read mapfile readarray getopts let printf unset "
    "export declare typeset local readonly eval source trap ssh docker podman git gh".split())
#: Programs read as what they are (`deletions_commands._Others`), whose words alone no longer hold them.
_READ_AS = frozenset("node nodejs bun deno tsx perl ruby php".split())
#: What, once judged, may still run a file written in the same command.
_RUNNERS_READ = frozenset("python python3 uv poetry npx".split())
#: Commands made out of text on their way to a shell: ``sed 's/^/rm /' | sh``.
_MADE_UP = re.compile(r"(?:[\"'/{(]|\s)(?:rm|unlink|shred|truncate)\s")
_WRAPPERS = frozenset("sudo doas env nohup time nice ionice timeout exec command builtin stdbuf setsid watch su "
                      "runuser chroot".split())


@dataclass(frozen=True)
class Held:
    """One thing a command does that waits for a yes: its key, a kind, what it is done to, where."""

    key: str
    kind: str
    what: str = ""
    where: str = ""


class _Judges:
    """What a command does with what it is given: the judging half of `deletions._Shell`."""

    parsed = False                                  # whether the last Python program was read as one

    # --- one command ---------------------------------------------------------------------------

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
        if self.r.hidden and ANY in name:
            self.r.hold("hidden", "", self.where)
        elif ANY in name and any(re.fullmatch(r"-(?:[rR]f|f[rR])", a) for a in args):
            self.r.hold("unknown", "", self.where)
        if self.other(name, args, document, piped):
            if name in _RUNNERS_READ:
                self.r.may_run(argv)
            return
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
        if name in _READ_AS and words_of(f"{said}\n{read}") and not words_of(f"{said}\n{read}", False):
            return                                  # its program was read, and judged by what it deletes
        python = re.fullmatch(r"python[\d.]*", name) is not None
        if python and not _RUNS.search(f"{said}\n{document}"):
            self.r.write(f"{said}\n{document}", ())
            self.r.words(piped[1] if piped else "", self.where, name)
            return
        self.r.words(f"{said}\n{read}", self.where, name if re.fullmatch(r"[\w.-]+", name) else "",
                     more=not (python and self.parsed))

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
        elif "--help" not in flags:
            self.files("delete", [p for p in paths if p])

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
            if len(whole) > 1 and whole[-1] == "/dev/null":
                self.files("delete", paths[:-1])
                return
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
                if self.r.hidden:
                    self.r.hold("hidden", "", inner.where)
            inner.script(script)
        elif i < len(args) and not args[i].startswith("-"):
            self.r.may_run(args[i:])                # a file, whose words are judged where it is written
            if self.r.hidden and ANY in args[i]:
                self.r.hold("hidden", "", inner.where)
        elif document:
            inner.script(document)
        elif piped:
            text = self.sent(piped[0])
            if text is not None:
                inner.script(text)
                return
            self.hidden(piped)
            self.r.words(piped[1], inner.where)
            if _MADE_UP.search(piped[1]):           # commands put together by sed, awk or printf
                self.r.hold("unknown", "", inner.where)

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
        if not re.search(r"(?i)\bexecute\b", text):    # what is only looked for: like '%drop table%'
            text = re.sub(r"(?i)(\blike\s+|=\s*|\bas\s+|\bselect\s+)'[^'\n]*'", r"\1''", text)
        for got in re.finditer(r"(?i)\b(drop\s+(?:table|database|schema)|truncate\s+(?:table\b)?|delete\s+from)\s*"
                               r"(?:if\s+exists\s+)?(?:only\s+)?[\"'`]*([\w.]*)", text):
            verb = got[1].lower().split()
            kind = {"drop": f"drop {verb[-1]}", "truncate": "empty", "delete": "rows"}[verb[0]]
            self.r.hold(kind, got[2], self.where)
        for got in re.finditer(r"(?i)\balter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?[\"'`]*([\w.]+)[^;]{0,400}?\bdrop\s+"
                               r"(?!constraint|default|not|index|identity|expression|foreign|primary|key)", text):
            self.r.hold("column", got[1], self.where)
        if re.search(r"(?i)\bdrop\s+owned\b", text):
            self.r.hold("store", name, self.where)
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
            elif "--mirror" in flags or "--prune" in flags:
                self.r.hold("online branch", ANY if "--mirror" in flags else branch, self.where)
        elif verb == "filter-repo" and "--dry-run" not in flags and "--analyze" not in flags:
            self.r.hold("history", cwds[0], self.where)
        elif verb == "worktree" and names[:1] == ["remove"] and ("f" in short or "--force" in flags):
            self.deletes("delete", names[1:])
        elif verb == "update-ref" and "d" in short:
            self.r.hold("branch", names[0] if names else ANY, self.where)
        elif verb in ("checkout", "restore", "switch"):
            self.thrown(verb, rest, flags, names, short, cwds)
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

    def thrown(self, verb: str, rest, flags, names, short: str, cwds) -> None:
        """Files put back as they were saved, their changes since then gone: ``git checkout .``."""
        if any(f in flags for f in ("-p", "--patch", "--help")):
            return
        paths: list[str] = []
        if "-f" in flags or "--force" in flags or "--discard-changes" in flags:
            paths = ["."]
        elif verb == "restore":
            staged = "--staged" in flags or "S" in short
            if not staged or "--worktree" in flags or "W" in short:
                paths = names
        elif verb == "checkout" and not re.search("[bB]", short) and "--orphan" not in flags:
            if "--" in rest:
                paths = rest[rest.index("--") + 1:]
            elif len(names) > 1 and "-t" not in flags and "--track" not in flags:
                paths = names[1:]
            elif names and (names[0] in (".", "..") or "*" in names[0] or names[0].startswith(("./", "../", ":/"))
                            or re.search(r"[\w-]\.[a-z]{1,5}$", names[0]) and "/" in names[0] + "/"
                            and not re.match(r"(?:v?\d|release|origin/)", names[0])):
                paths = names
        for cwd in cwds if paths else ():
            for path in paths:
                whole = _absolute(path, cwd)
                if temporary(whole.replace(TEMP_MAYBE, TEMP)) or any(
                        whole == m or whole.startswith(m + "/") for m in self.r.made):
                    continue
                if whole == cwd:
                    self.r.hold("unsaved", cwd, self.where)
                else:
                    self.r.hold("unsaved files", whole, self.where)

    def _gh(self, args, _document, _piped) -> None:
        if args[:2] == ["repo", "clone"]:
            self._git(["clone", *[a for a in args[2:] if a != "--"][:2]], "", None)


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


def _and(inner: str, outer: str) -> str:
    return f"{inner} {outer}".strip()
