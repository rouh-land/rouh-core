"""Nothing opens an explanation because a mouse rests on something.

    python -m rouh.hover_guard changed --repo R --before B --after A   # the lines a change adds (land.sh)
    python -m rouh.hover_guard files rouh/static/app/notices.js ...      # every line of these files

The owner, 26 December 2026: "there are plenty of hover tips appearing everywhere. They really bug and annoy me ...
it is hard NOT positioning your mouse somewhere where things won't popup. I think it is great that everything is
labeled with details, but that should be paired with intentionality". So an explanation opens only when it is
asked for: by holding the thing, with a mouse as with a finger, by a press on its own (?), or by ? and a click.

What is refused on a line a change adds to the screen's scripts, styles and templates:

- a browser tooltip: `title="..."` in markup, `.title = ` on an element, `setAttribute('title', ...)`, a `title`
  element in a drawing. The words go in `data-about` instead, and the card holding opens says them (`press.js`,
  `app/hold_help.js`); a control's name for a screen reader goes in `aria-label`;
- a tooltip of our own: `role="tooltip"`;
- something that runs as a mouse comes over a thing (`pointerover`, `pointerenter`, `mouseover`, `mouseenter`), and a
  style that shows a hidden thing on `:hover` (`display`, `visibility` or a `content` of words).

A highlight, a control that appears on a row, reading ahead before a press and a menu's own submenu are not
explanations. A line that does one of those says so, on it or the line above: `hover: <why>` in a comment. A frame
still needs its `title`, which is its name for a screen reader, and `document.title` is the tab's.

Only lines a change adds are held to it: what older lines put in `title` is kept off the screen by `press.js`. Standard
library only, as the other checks of `rouh/buildchecks.py`. One line per fault, a last line, and exit 1 on any.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

#: Where a person's screen is written.
WHERE = ("rouh/static/", "rouh/templates/", "one/static/")
KINDS = (".js", ".css", ".html")
#: Vendored code, and the one file that takes the browser's tooltips away.
SKIP = ("rouh/static/press.js", "rouh/static/three/", "one/static/vendor/", "rouh/static/xterm")
MARK = re.compile(r"\bhover: \S")

TITLE = "the browser's tooltip (`title`): say it in `data-about`, which holding the thing shows"
RULES = (
    (re.compile(r"""(?<![\w.-])title=(?!\\?(["'])\\?\1)(?=\\?["'{])"""), TITLE),
    (re.compile(r"""(?<![\w$])(?!document\b)[\w$\])]+\.title\s*=(?!=)"""), TITLE),
    (re.compile(r"""setAttribute(?:NS)?\(\s*(?:null\s*,\s*)?["']title["']"""), TITLE),
    (re.compile(r"""createElementNS\([^)]*["']title["']\s*\)"""), TITLE),
    (re.compile(r"""role(?:=\\?["']|["']\s*,\s*["'])tooltip"""), "a tooltip of our own: put the words in `data-about`"),
    (re.compile(r"""addEventListener\(\s*["'](?:pointerover|pointerenter|mouseover|mouseenter)["']|\bon(?:mouseover|mouseenter|"""
                r"""pointerover|pointerenter)\s*="""), "something runs as a mouse comes over it"),
    (re.compile(r""":hover[^{}]*\{[^}]*(?:display:\s*(?!none)|visibility:\s*visible|content:\s*attr\()"""),
     "a hidden thing shown on `:hover`"),
)
#: Where a `title` is a name and not a tooltip: a frame, a style sheet's or a plain object's.
FINE = re.compile(r"<iframe\b|\b(?:i?frame|document|doc)\.title\s*=|\bif?rame\b.*setAttribute\(\s*[\"']title")


def _comment(line: str) -> bool:
    return line.lstrip().startswith(("//", "*", "/*", "{#", "<!--", "{% comment"))


def faults(text: str, path: str, lines: set[int] | None) -> list[str]:
    if not path.startswith(WHERE) or not path.endswith(KINDS) or path.startswith(SKIP):
        return []
    src = text.splitlines()
    out = []
    for i, line in enumerate(src, 1):
        if (lines is not None and i not in lines) or _comment(line):
            continue
        if MARK.search(line) or (i > 1 and MARK.search(src[i - 2])):
            continue
        for rule, why in RULES:
            if rule.search(line) and not (why is TITLE and FINE.search(line)):
                out.append(f"FAIL {path}:{i}: {why}: {line.strip()[:110]}")
                break
    return out


def _git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-c", "safe.directory=*", "-C", repo, *args], capture_output=True, text=True,
                          errors="replace", check=True).stdout


def changed(repo: str, before: str, after: str) -> list[str]:
    files: dict[str, set[int]] = {}
    path = ""
    for line in _git(repo, "diff", "-U0", "--no-color", "--no-ext-diff", before, after, "--", *WHERE).splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("@@") and path:
            m = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if m:
                start, n = int(m.group(1)), int(m.group(2) or 1)
                files.setdefault(path, set()).update(range(start, start + n))
    out: list[str] = []
    for path, lines in sorted(files.items()):
        out += faults(_git(repo, "show", f"{after}:{path}"), path, lines)
    return out


def main(argv: list[str]) -> int:
    if argv[:1] == ["changed"]:
        got = dict(zip(argv[1::2], argv[2::2]))
        found = changed(got["--repo"], got["--before"], got["--after"])
    elif argv[:1] == ["files"] and argv[1:]:
        found = [f for p in argv[1:] for f in faults(Path(p).read_text("utf-8", "replace"), p, None)]
    else:
        print(__doc__)
        return 2
    print("\n".join(found[:40]))
    print(f"{len(found)} thing{'' if len(found) == 1 else 's'} that would open on a hover." if found
          else "Nothing added opens an explanation on a hover.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
