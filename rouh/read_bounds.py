"""No reading loads a whole collection: every list a page or an API reads is bounded.

    python -m rouh.read_bounds changed --repo R --before B --after A   # the lines a change adds (land.sh)
    python -m rouh.read_bounds files rouh/trials/__init__.py ...         # every line of these files

Petar, 20 December 2026, of the Testing pages: "all pages there - no matter if we talk about dashboard, or
list of problems or anything else should load sub-1s. you can't pull 11000 objects at once and all their
related data. this should be a rule of hte SDLC". The rule is in AGENTS.md ("Every page loads in under a
second") and in what every build is told (`rouh/design_standard.py`); this is the part a machine can hold.

A reading of the database that is turned into rows in Python - `list(...)`, `sorted(...)`, `tuple(...)`,
`set(...)`, `dict(...)`, a `for` loop or a comprehension over it - must be bounded:

- a slice (`[:40]`, `[offset:offset + limit]`) anywhere in the chain;
- a count, a sum or a group done by the database: `.count()`, `.exists()`, `.aggregate(...)`, or
  `.values(...)` followed by `.annotate(...)` (one row for each group, not for each record);
- one row: `.get(...)`, `.first()`, `.last()`;
- the rows of ids already in hand: a filter on `id__in`, `pk__in`, `number__in` or `key__in`;
- or a comment `# bounded: <why>` on the statement or the line above it, saying why the whole of it is
  small and stays small (the testers of one person, the teams, a try's own steps).

Only lines a change adds are held to it (`changed`), so old code is checked when somebody touches it. Standard
library only: it runs from a bare copy, as the other checks of `rouh/buildchecks.py` do. One line per fault,
a last line, and exit 1 on any fault.
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

#: Methods of a queryset that keep it a queryset of every row they match.
WIDE = {"all", "filter", "exclude", "order_by", "select_related", "prefetch_related", "only", "defer", "values",
        "values_list", "distinct", "annotate", "alias", "using", "reverse", "extra", "iterator", "union"}
#: Methods that make an answer of one row, or a number.
NARROW = {"count", "exists", "aggregate", "get", "first", "last", "earliest", "latest", "in_bulk", "update",
          "delete", "get_or_create", "update_or_create", "create", "bulk_create", "bulk_update"}
#: Filters on ids already in hand.
GIVEN = re.compile(r"^(id|pk|number|key)__in$")
#: Turning a reading into rows.
ROWS = {"list", "sorted", "tuple", "set", "dict", "frozenset", "enumerate", "zip", "len", "sum", "max", "min"}
#: Where the rule does not apply: migrations, the test harness, the self-checks, management commands run by hand.
SKIP = ("rouh/migrations/", "rouh/testing/", "rouh/selfcheck/", "rouh/management/", "rouh/read_bounds.py")
MARK = "# bounded:"


def _chain(node: ast.AST) -> tuple[bool, bool]:
    """(is a reading of the database, is it bounded) for an expression."""
    calls: list[ast.Call] = []
    sliced = False
    n = node
    while True:
        if isinstance(n, ast.Subscript):
            if isinstance(n.slice, ast.Slice) and n.slice.upper is not None:
                sliced = True
            elif not isinstance(n.slice, ast.Slice):
                return False, True  # one row by index
            n = n.value
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            calls.append(n)
            n = n.func.value
        elif isinstance(n, ast.Attribute):
            if n.attr == "objects":
                break
            n = n.value
        else:
            return False, True
    names = [c.func.attr for c in reversed(calls)]  # in the order they are written
    if not names or any(m not in WIDE and m not in NARROW for m in names):
        return False, True  # not a queryset chain we can read
    if sliced or any(m in NARROW for m in names):
        return True, True
    if "values" in names and "annotate" in names[names.index("values"):]:
        return True, True  # grouped by the database
    if "values_list" in names and "annotate" in names[names.index("values_list"):]:
        return True, True
    for c in calls:
        if c.func.attr in ("filter", "exclude") and any(k.arg and GIVEN.match(k.arg) for k in c.keywords):
            return True, True
    return True, False


def _faults(text: str, path: str, lines: set[int] | None) -> list[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    src = text.splitlines()
    out: list[str] = []

    def marked(a: int, b: int) -> bool:
        return any(MARK in src[i - 1] for i in range(max(1, a - 1), min(len(src), b) + 1))

    def hold(read: ast.AST, at: ast.AST) -> None:
        is_read, bounded = _chain(read)
        if not is_read or bounded:
            return
        a, b = at.lineno, getattr(at, "end_lineno", at.lineno) or at.lineno
        if lines is not None and not any(a <= ln <= b for ln in lines):
            return
        if marked(a, b):
            return
        out.append(f"FAIL {path}:{a}: a whole collection is read into rows with no bound: "
                   f"{src[a - 1].strip()[:110]}")

    # The innermost statement around each node: `ast.walk` goes outer first, so an inner statement overwrites.
    parent_stmt: dict[int, ast.stmt] = {}
    for s in ast.walk(tree):
        if isinstance(s, ast.stmt):
            for child in ast.walk(s):
                if not (isinstance(child, ast.stmt) and child is not s):
                    parent_stmt[id(child)] = s
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ROWS and n.args:
            if n.func.id == "len":
                is_read, _ = _chain(n.args[0])
                if is_read:  # len() of a reading loads every row to count them
                    hold(n.args[0], parent_stmt.get(id(n), n))
                continue
            hold(n.args[0], parent_stmt.get(id(n), n))
        elif isinstance(n, (ast.For, ast.AsyncFor)):
            hold(n.iter, n)
        elif isinstance(n, ast.comprehension):
            hold(n.iter, parent_stmt.get(id(n.iter), n.iter))
    return sorted(set(out), key=lambda s: (s.split(":")[0], int(s.split(":")[1])))  # "FAIL path", line


def _added(repo: str, before: str, after: str) -> dict[str, set[int]]:
    got = subprocess.run(["git", "-c", "safe.directory=*", "-C", repo, "diff", "-U0", "--no-color", before, after,
                          "--", "rouh/*.py", "rouh/**/*.py"], capture_output=True, text=True)
    files: dict[str, set[int]] = {}
    path = ""
    for line in got.stdout.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("@@") and path:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start, n = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
                files.setdefault(path, set()).update(range(start, start + n))
    return {p: ls for p, ls in files.items() if ls and not p.startswith(SKIP)}


def changed(repo: str, before: str, after: str) -> list[str]:
    out: list[str] = []
    for path, lines in sorted(_added(repo, before, after).items()):
        got = subprocess.run(["git", "-c", "safe.directory=*", "-C", repo, "show", f"{after}:{path}"],
                             capture_output=True, text=True)
        if got.returncode == 0:
            out += _faults(got.stdout, path, lines)
    return out


def files(paths: list[str]) -> list[str]:
    out: list[str] = []
    for p in paths:
        if not p.startswith(SKIP):
            out += _faults(Path(p).read_text(encoding="utf-8"), p, None)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["changed"]:
        opts = dict(zip(argv[1::2], argv[2::2]))
        faults = changed(opts.get("--repo", "."), opts["--before"], opts["--after"])
    elif argv[:1] == ["files"]:
        faults = files(argv[1:])
    else:
        print(__doc__)
        return 2
    for f in faults:
        print(f)
    if faults:
        print(f"{len(faults)} reading(s) load a whole collection. Page it (a slice), count or group it in the "
              f"database, or say why it is small with '{MARK} <why>' (AGENTS.md, \"Every page loads in under a second\").")
        return 1
    print("every reading the change adds is bounded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
