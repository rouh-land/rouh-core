"""No screen reads a page's whole list behind the person's back (`rouh/sidebar_counts.py`).

    python -m rouh.background_guard

Petar, 29 November 2026: goals, then Clockwork, said they were slow on screens that showed
neither, because each section read its whole list to draw one number on the sidebar - at every
page load, every reconnect and every change anywhere. This holds the line the fix drew, over
the page's own scripts (`rouh/static`, and the scripts in `rouh/templates`):

1. A page's whole list (`WHOLE_LISTS`) is read only by its own page's file, which reads it only
   while it is open, and by the offline copy (`EVERY_LIST`). A sidebar number is a count in
   `COUNTS`, from `GET /api/counts`, never a reading of the list.
2. Nothing is added to the start of the page (`rouhLater`, which runs once the conversation is
   on the screen) outside the files `STARTUP` names, each with its reason.

The lists are read out of `rouh/sidebar_counts.py` without importing it, so this runs from a
bare copy of the code with the standard library alone. It prints one line per fault and a last
line, and exits 1 on any fault.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: The definition of `rouhLater` itself, which is not a use of it.
_DEFINES = re.compile(r"window\.rouhLater\s*=")
_USES = re.compile(r"\brouhLater\s*\(")


def _lists(source: Path) -> tuple[dict, tuple, dict]:
    tree = ast.parse(source.read_text(encoding="utf-8"))
    found: dict = {}
    for node in tree.body:
        target = (node.target if isinstance(node, ast.AnnAssign)
                  else node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1
                  else None)
        if isinstance(target, ast.Name) and target.id in ("WHOLE_LISTS", "EVERY_LIST", "STARTUP"):
            found[target.id] = ast.literal_eval(node.value)
    return found.get("WHOLE_LISTS", {}), tuple(found.get("EVERY_LIST", ())), found.get("STARTUP", {})


def _scripts(root: Path):
    static = root / "static"
    for path in sorted(static.rglob("*.js")):
        if "vendor" in path.parts or path.name.endswith(".min.js"):
            continue
        yield path.relative_to(static).as_posix(), path.read_text(encoding="utf-8", errors="replace")
    for path in sorted((root / "templates").rglob("*.html")):
        yield "templates/" + path.relative_to(root / "templates").as_posix(), \
            path.read_text(encoding="utf-8", errors="replace")


def _code(text: str) -> str:
    """The script without its comments, so a comment naming an address is not a reading of it."""
    for block in (r"/\*.*?\*/", r"<!--.*?-->", r"\{% comment %\}.*?\{% endcomment %\}"):
        text = re.sub(block, lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return re.sub(r"(^|[^:'\"\\])//[^\n]*", r"\1", text)


def faults(root: Path = HERE) -> list[str]:
    whole, every, startup = _lists(root / "sidebar_counts.py")
    out: list[str] = []
    reads = {addr: re.compile(r"""['"]""" + re.escape(addr) + r"""(?=['"?])""") for addr in whole}
    for name, text in _scripts(root):
        code = _code(text)
        for n, line in enumerate(code.splitlines(), 1):
            for addr, pattern in reads.items():
                if pattern.search(line) and name not in whole[addr] and name not in every:
                    out.append(f"{name}:{n} reads {addr}, a page's whole list, which only "
                               f"{' and '.join(whole[addr] + every)} may read: a sidebar number is a "
                               "count in COUNTS (GET /api/counts, rouh/sidebar_counts.py)")
            if _USES.search(line) and not _DEFINES.search(line) and name not in startup:
                out.append(f"{name}:{n} adds work to the start of the page (rouhLater), which only the "
                           "files STARTUP names do (rouh/sidebar_counts.py): a page's list is read when "
                           "the page is opened, and a sidebar number comes from GET /api/counts")
    return out


def main() -> int:
    found = faults()
    for line in found:
        print("FAIL " + line)
    if found:
        print(f"{len(found)} background reading{'s' if len(found) != 1 else ''} the screen did not ask for")
        return 1
    print("every page's whole list is read only by its page, and the start of the page holds only what STARTUP names")
    return 0


if __name__ == "__main__":
    sys.exit(main())
