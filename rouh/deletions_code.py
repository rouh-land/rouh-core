"""What a program given in a command deletes: Python read as Python, the others by their own calls (`rouh/deletions.py`).

``python3 -c "shutil.rmtree('/srv')"`` deletes as surely as ``rm -rf /srv`` and holds none of its words
(31 December 2026: 12 of 20 commands that destroy something ran unasked). A Python program is parsed,
its names followed as far as they are plain, and what it deletes is given back as paths, so its own
temporary files are told from the person's. JavaScript, Perl, Ruby, PHP and awk are read by the calls
that delete and the text given to them. Nothing is run. Standard library only.
"""
from __future__ import annotations

import ast
import re
import warnings
from dataclasses import dataclass, field

from .deletions_paths import ANY, TEMP, _MARKS

#: A Python program longer than this is judged by its words.
_LONGEST = 200_000


@dataclass
class Found:
    """What a program does: `gone` as (kind, path), `scripts` and `argvs` it runs, and whether it runs
    something written so that it cannot be read."""

    gone: list[tuple[str, str]] = field(default_factory=list)
    scripts: list[str] = field(default_factory=list)
    argvs: list[list[str]] = field(default_factory=list)
    hidden: bool = False

    def add(self, kind: str, values) -> None:
        for value in values or (ANY,):
            if (kind, value) not in self.gone:
                self.gone.append((kind, value))


# --- Python -------------------------------------------------------------------------------------

_ONE_FILE = frozenset({"os.remove", "os.unlink", "pathlib.Path.unlink"})
_FOLDER = frozenset({"shutil.rmtree", "os.removedirs"})
_SHELL_CALLS = frozenset({"os.system", "os.popen", "subprocess.getoutput", "subprocess.getstatusoutput"})
_STARTS = frozenset({"subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output",
                     "subprocess.Popen", "asyncio.create_subprocess_shell", "asyncio.create_subprocess_exec"})
_TEMP_CALLS = frozenset({"tempfile.mkdtemp", "tempfile.mkstemp", "tempfile.mktemp", "tempfile.NamedTemporaryFile",
                         "tempfile.TemporaryDirectory", "tempfile.TemporaryFile"})
_WEB_DELETES = frozenset({"requests.delete", "httpx.delete"})
#: Methods whose name alone says a store of data loses some: databases, object stores, caches.
_STORES = re.compile(r"^(?:delete_(?:objects?|bucket|table|many|one|db_\w+|collection|database|index)|"
                     r"drop_(?:all|database|collection|table)|flushall|flushdb|terminate_instances)$")


def python(text: str) -> Found | None:
    """What this Python program deletes, or None when it cannot be read as one."""
    if len(text) > _LONGEST:
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")         # an odd backslash in it is not Rouh's to report
            tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    reading = _Python()
    try:
        reading.go(tree)
    except RecursionError:
        return None
    return reading.found


class _Python:
    def __init__(self) -> None:
        self.found = Found()
        self.names: dict[str, str] = {}             # what a name imported stands for
        self.vars: dict[str, tuple] = {}            # what a variable may hold
        self.wrote: set[str] = set()                # files the program itself wrote

    def go(self, tree) -> None:
        nodes = sorted((n for n in ast.walk(tree) if hasattr(n, "lineno")), key=lambda n: (n.lineno, n.col_offset))
        for node in nodes:
            if isinstance(node, ast.Import):
                for one in node.names:
                    self.names[one.asname or one.name.split(".")[0]] = one.name if one.asname else one.name.split(".")[0]
            elif isinstance(node, ast.ImportFrom):
                for one in node.names:
                    self.names[one.asname or one.name] = f"{node.module}.{one.name}"
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
                    self.vars[arg.arg] = (ANY,)
        for node in nodes:                          # what each name is given, wherever it is
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self.give(target, node.value)
            elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                self.give(node.target, node.value)
            elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
                self.hold(node.target.id, (ANY,))
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                self.each(node.target, node.iter)
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if item.optional_vars is not None:
                        self.give(item.optional_vars, item.context_expr)
        for node in ast.walk(tree):                 # comprehensions have no line of their own
            if isinstance(node, ast.comprehension):
                self.each(node.target, node.iter)
        for node in nodes:
            if isinstance(node, ast.Call):
                self.call(node)

    # --- values ---

    def hold(self, name: str, values) -> None:
        had = self.vars.get(name, ())
        got = tuple(dict.fromkeys([*had, *values]))
        self.vars[name] = got if len(got) <= 8 else (ANY,)

    def give(self, target, value) -> None:
        if isinstance(target, ast.Name):
            self.hold(target.id, self.value(value))
        elif isinstance(target, (ast.Tuple, ast.List)):
            same = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts)
            for i, one in enumerate(target.elts):
                if same:
                    self.give(one, value.elts[i])
                elif isinstance(one, ast.Name):
                    self.hold(one.id, (TEMP,) if self.value(value) == (TEMP,) else (ANY,))

    def each(self, target, over) -> None:
        if not isinstance(target, ast.Name):
            for one in ast.walk(target):
                if isinstance(one, ast.Name):
                    self.hold(one.id, (ANY,))
            return
        if isinstance(over, (ast.Tuple, ast.List, ast.Set)):
            for one in over.elts:
                self.hold(target.id, self.value(one))
            return
        self.hold(target.id, self.listed(over))

    def listed(self, node) -> tuple:
        """The files a loop goes over: ``glob.glob(...)``, ``Path(...).glob(...)``, ``iterdir()``."""
        if isinstance(node, ast.Call) and node.args[:1] and self.full(node.func) in ("sorted", "list", "set", "reversed"):
            return self.listed(node.args[0])
        if isinstance(node, ast.Call):
            name = self.full(node.func)
            if name in ("glob.glob", "glob.iglob") and node.args:
                return self.value(node.args[0])
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("glob", "rglob", "iterdir"):
                inside = self.value(node.args[0]) if node.args else ("*",)
                return tuple(f"{base}/{one}" for base in self.value(node.func.value) for one in inside)[:8] or (ANY,)
        return (ANY,)

    def full(self, node) -> str:
        """The whole name of what is called, through its imports: ``shutil.rmtree``."""
        if isinstance(node, ast.Name):
            return self.names.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            base = self.full(node.value)
            return f"{base}.{node.attr}" if base else ""
        if isinstance(node, ast.Call):
            name = self.full(node.func)
            if name in ("__import__", "importlib.import_module") and node.args:
                return self.plain(node.args[0])
            if name == "getattr" and len(node.args) > 1:
                base, said = self.full(node.args[0]), self.plain(node.args[1])
                return f"{base}.{said}" if base and said else ""
            if name in ("pathlib.Path", "pathlib.PosixPath"):
                return "pathlib.Path"
        return ""

    def plain(self, node) -> str:
        got = self.value(node)
        return got[0] if len(got) == 1 and not _MARKS.search(got[0]) else ""

    def value(self, node, depth: int = 0) -> tuple:
        """What this may be, as text: a path, a name; ANY where it cannot be told."""
        if depth > 12:
            return (ANY,)
        deeper = lambda n: self.value(n, depth + 1)  # noqa: E731
        if isinstance(node, ast.Constant):
            return (node.value,) if isinstance(node.value, str) else (ANY,)
        if isinstance(node, ast.Name):
            return self.vars.get(node.id, (ANY,))
        if isinstance(node, ast.JoinedStr):
            return self.join([deeper(v) for v in node.values], "")
        if isinstance(node, ast.FormattedValue):
            return deeper(node.value)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
            return self.join([deeper(node.left), deeper(node.right)], "/" if isinstance(node.op, ast.Div) else "")
        if isinstance(node, ast.IfExp):
            return tuple(dict.fromkeys([*deeper(node.body), *deeper(node.orelse)]))
        if isinstance(node, ast.Attribute):
            return (TEMP,) if node.attr == "name" and deeper(node.value) == (TEMP,) else (ANY,)
        if isinstance(node, ast.Call):
            name = self.full(node.func)
            if name in _TEMP_CALLS:
                return (TEMP,)
            if name == "tempfile.gettempdir":
                return ("/tmp",)
            if name in ("pathlib.Path.home",):
                return ("~",)
            if name in ("str", "os.fspath", "os.path.expanduser", "os.path.abspath", "os.path.realpath", "open") and node.args:
                return deeper(node.args[0])
            if name in ("os.path.join", "pathlib.Path") and node.args:
                return self.join([deeper(a) for a in node.args], "/")
            if name == "pathlib.Path":
                return (".",)
            if isinstance(node.func, ast.Attribute):
                if node.func.attr in ("resolve", "absolute", "expanduser", "open"):
                    return deeper(node.func.value)
                if node.func.attr == "joinpath":
                    return self.join([deeper(node.func.value), *(deeper(a) for a in node.args)], "/")
        return (ANY,)

    @staticmethod
    def join(parts: list[tuple], by: str) -> tuple:
        out = [""]
        for n, values in enumerate(parts):
            out = [one if by and v.startswith("/") and n else (f"{a}{by if n and a else ''}{v}")
                   for a in out for v in values for one in (v,)]
            if len(out) > 8:
                return (ANY,)
        return tuple(dict.fromkeys(out)) or ("",)

    # --- calls ---

    def path_of(self, node: ast.Call) -> tuple:
        given = node.args[:1] or [k.value for k in node.keywords if k.arg in ("path", "name", "filename")][:1]
        return self.value(given[0]) if given else (ANY,)

    def call(self, node: ast.Call) -> None:
        name = self.full(node.func)
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
        mode = self.plain(node.args[1]) if len(node.args) > 1 else ""
        if name == "open" and mode[:1] in ("w", "x"):
            self.wrote.update(self.path_of(node))
        elif attr in ("write_text", "write_bytes"):
            self.wrote.update(self.value(node.func.value))
        if name in _ONE_FILE and name.startswith("os."):
            self.one_file(self.path_of(node))
        elif name in _FOLDER:
            self.found.add("delete", self.path_of(node))
        elif attr == "unlink" and not node.args:
            self.one_file(self.value(node.func.value))
        elif name == "os.truncate" or (attr == "truncate" and node.args and isinstance(node.args[0], ast.Constant)
                                       and node.args[0].value == 0 and self.value(node.func.value) != (ANY,)):
            self.found.add("emptied", self.path_of(node) if name == "os.truncate" else self.value(node.func.value))
        elif attr == "close" and isinstance(node.func.value, ast.Call) and self.full(node.func.value.func) == "open" \
                and len(node.func.value.args) > 1 and self.plain(node.func.value.args[1])[:1] == "w":
            self.found.add("emptied", self.path_of(node.func.value))
        elif attr == "write_text" and node.args and self.value(node.args[0]) == ("",):
            self.found.add("emptied", self.value(node.func.value))
        elif attr == "delete" and not node.args and any(
                isinstance(n, ast.Attribute) and n.attr == "objects" for n in ast.walk(node.func)):
            self.found.add("rows", ("",))
        elif attr and _STORES.match(attr):
            self.found.add("store", (attr.replace("_", " "),))
        elif name in ("os.rename", "os.replace", "shutil.move") and len(node.args) > 1 and \
                "/dev/null" in self.value(node.args[1]):
            self.found.add("file", self.path_of(node))
        elif name in _WEB_DELETES:
            self.found.add("address", self.path_of(node))
        elif name in _SHELL_CALLS or name in _STARTS:
            self.starts(node, name)
            if any(self.decodes(a) for a in ast.walk(node)):
                self.found.hidden = True
        elif name in ("exec", "eval") and any(self.decodes(n) for n in ast.walk(node)):
            self.found.hidden = True
        if isinstance(node.func, ast.Name) and name == "map" and node.args and \
                self.full(node.args[0]) in (_ONE_FILE | _FOLDER):
            self.found.add("delete", self.listed(node.args[1]) if len(node.args) > 1 else (ANY,))

    def decodes(self, node) -> bool:
        """``base64.b64decode(...)`` and the like; ``.decode()`` alone is only bytes read as text."""
        return isinstance(node, ast.Call) and re.search(
            r"(?:\w+decode|fromhex|decompress|a2b_\w+)$", self.last(node.func)) is not None

    @staticmethod
    def last(node) -> str:
        return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""

    def one_file(self, values) -> None:
        values = [v for v in values if v not in self.wrote or ANY in v]
        if values:
            self.found.add("file", values)

    def starts(self, node: ast.Call, name: str) -> None:
        if not node.args:
            return
        first = node.args[0]
        if isinstance(first, (ast.List, ast.Tuple)) or name.endswith("_exec"):
            parts = first.elts if isinstance(first, (ast.List, ast.Tuple)) else node.args
            argv = [self.value(p)[0] if not isinstance(p, ast.Starred) else ANY for p in parts]
            if argv and argv[0] and ANY not in argv[0]:
                self.found.argvs.append(argv)
            return
        for text in self.value(first):
            if text and ANY not in text:
                self.found.scripts.append(text)


# --- the other languages --------------------------------------------------------------------------

_QUOTED = r"""(?:'([^'\n]*)'|"([^"\n]*)"|`([^`\n]*)`)"""
_JS = re.compile(r"\b(?:unlinkSync|rmSync|rmdirSync|removeSync|emptyDirSync|deleteAsync|deleteSync|Deno\.remove(?:Sync)?|"
                 r"truncateSync|rimraf(?:Sync|\.sync)?|(?:fs|fsp|promises|fse?)\s*\.\s*(?:unlink|rm|rmdir|remove|emptyDir))\s*\(\s*"
                 r"([^,)]*)|require\(['\"]rimraf['\"]\)(?:\.sync)?\s*\(\s*([^,)]*)")
_PERL = re.compile(r"(?<![/'\"\w$@%])(?:unlink|rmtree|remove_tree)\b\s*\(?\s*([^;,)}]*)")
_RUBY = re.compile(r"\b(?:FileUtils\.(?:rm\w*|remove\w*)|(?:File|Dir|Pathname)\.(?:delete|unlink|rmtree))\b\s*\(?\s*([^;,)}\n]*)")
_PHP = re.compile(r"\bunlink\s*\(\s*([^;,)]*)|\barray_map\(\s*['\"]unlink['\"]\s*,\s*([^;,)]*)")
_PERL_EMPTY = re.compile(r"""\bopen\s*\(?\s*(?:my\s+)?[$\w]+\s*,\s*['"]\s*>(?!>)\s*['"]?\s*,?\s*['"]?([^'"]+)['"]""")
_RUNS_TEXT = re.compile(r"\b(?:system|exec|execSync|spawnSync|popen|shell_exec|passthru|qx|sh)\s*\(?\s*" + _QUOTED)
_LANGUAGES = {"js": _JS, "perl": _PERL, "ruby": _RUBY, "php": _PHP}


def other(language: str, text: str) -> Found:
    """What a program in another language deletes, by the calls that do."""
    found = Found()
    calls = _LANGUAGES.get(language)
    for got in calls.finditer(text) if calls else ():
        found.add("file" if "unlink" in got.group(0) else "delete", _literals(next((g for g in got.groups() if g), ""), text))
    if language == "perl" and not re.search(r"\b(?:print|say|printf)\b", text):
        for got in _PERL_EMPTY.finditer(text):
            found.add("emptied", (got[1],))
    for got in _RUNS_TEXT.finditer(text):
        found.scripts.append(next((g for g in got.groups() if g is not None), "").replace("\\n", "\n"))
    if re.search(r"\beval\s*\(?[^;\n]{0,60}(?:decode|atob|base64|unpack)", text):
        found.hidden = True
    return found


def _literals(said: str, text: str, depth: int = 0) -> tuple:
    """The path a call is given: its quoted text, or the plain text its variable was given."""
    said = said.strip()
    got = re.search(_QUOTED, said)
    if got is not None:
        path = next(g for g in got.groups() if g is not None)
        path = re.sub(r"\$\{[^}]*\}|\$\w+|#\{[^}]*\}", ANY, path)
        return (path if re.match(r"(?:glob\b\s*\(?\s*)?['\"`]", said) else ANY,)
    name = re.fullmatch(r"[$@]?(\w+)", said)
    if name is not None and depth < 3:
        given = re.findall(r"(?<![\w.])[$@]?" + re.escape(name[1]) + r"\s*=\s*([^;\n]+)", text)
        if len(given) == 1:
            if re.search(r"mkdtemp|mktmpdir|tempdir|tempfile|Tempfile|tmpdir\(\)\s*,", given[0]):
                return (TEMP,)
            if re.match(r"\s*['\"`]", given[0]):
                return _literals(given[0], text, depth + 1)
    return (ANY,)


__all__ = ["Found", "other", "python"]
