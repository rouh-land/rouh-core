"""The head of a chat: a solid bar where the bars at the sides show, floating pills where they do not.

    python -m rouh.chat_head_guard                                      # the page, as it is
    python -m rouh.chat_head_guard changed --repo R --before B --after A  # what a change would break (landing)

The owner, 30 December 2026: "On desktop we have plenty screen, doesn't need to be transparent. Mobile depends on
whether we are in writing mode or reading mode (reading mode has side/bars, writing mode has none-clean)". That
settled three layouts, and replaced the rule of the same morning (see-through at every width):

1. a computer and a tablet: a solid bar from end to end, above the bars at the sides;
2. a phone while those bars show: the same solid bar;
3. a phone without them (`html.kb-up`): no bar, but pills over a blur that deepens towards the top of the glass.

The head changed by accident many times while something in it was being lined up, so the rules that make the three
(app.css, "the head of a chat: a solid bar, or floating pills") are named here (`NEEDS`), and a change that drops
one is refused. What only a browser can see, `record.py screens` asks of the real page at four widths on every
change of the screen (`HEAD_JS` in tools/design/record.py). Standard library only. One line per fault, a last
line, exit 1 on any.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

APP = "rouh/static/app.css"
CHATS = "rouh/static/app/chats.js"
PAGE = "rouh/templates/rouh/index.html"
FILES = (APP, CHATS, PAGE)
WIDE, PHONE = "(min-width: 641px)", "(max-width: 640px)"
READING = "html:not(.kb-up, .chats-list) #chatCol.stripped > .chat-head-back"
#: (the media it stands in, the selector, what its declarations must hold, what is lost without it).
NEEDS = (
    ("", "#chatCol", r"--chat-ground:\s*var\(--panel\)", "the bar has no solid ground of its own"),
    ("", "#chatCol", r"--pill:[^;]*transparent\)", "the pills on a phone are not see-through"),
    (WIDE, ".chat-head-lift", r"background:\s*var\(--chat-ground\)", "the bar on a computer and a tablet is not solid"),
    (PHONE, ".chat-head-back::after", r"background:\s*var\(--chat-ground\)[^}]*opacity:\s*0", "the solid bar on a phone is gone, or shows while writing"),
    ("(max-width: 899px)", ".chat-head-lift", r"border-radius:\s*var\(--bar-round\)", "the bar on a tablet held upright is not closed at its corners"),
    (PHONE, ".chat-head-back::after", r"top:\s*var\(--sa-t\)[^}]*border-radius:", "the bar on a phone is not a closed bar under the clock"),
    (PHONE, READING + "::after", r"opacity:\s*1", "the bar on a phone is not solid while the bars at the sides show"),
    (PHONE, ".chat-head-back > i:nth-child(3)", r"backdrop-filter:\s*blur\(", "nothing blurs what scrolls behind the pills on a phone"),
    (PHONE, ".crumb-pill", r"background:\s*var\(--pill\)", "the title on a phone is not in a pill"),
    (PHONE, "#chatCol .crumb-acts", r"background:\s*var\(--pill\)", "the buttons on a phone are not in a pill"),
)
#: What the script and the page must still hold for those rules to have something to work on.
WORDS = (
    (CHATS, "!headFloats()", "the head is not lifted over the bars at the sides on a computer and a tablet"),
    (PAGE, 'class="chat-head-back"', "the ground behind the head on a phone is gone from the page"),
    (PAGE, 'class="crumb-pill"', "the title's pill is gone from the page"),
)


def rules(css: str):
    """(the @media it stands in, selector, declarations) of every rule."""
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)
    stack: list[list] = []
    start = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "{":
            head = text[start:i]
            stack.append([head.strip(), ""])
            start = i + 1
        elif ch == ";" and stack:
            stack[-1][1] += text[start:i + 1]
            start = i + 1
        elif ch == "}" and stack:
            sel, body = stack.pop()
            body += text[start:i]
            start = i + 1
            media = " ".join(s[0] for s in stack if s[0].startswith("@media"))
            if sel and not sel.startswith("@"):
                yield media, " ".join(sel.split()), body
        elif ch == "}":
            start = i + 1
        i += 1


def split(sel: str) -> list[str]:
    """A selector list cut at its own commas."""
    out, depth, at = [], 0, 0
    for i, ch in enumerate(sel):
        depth += (ch in "([") - (ch in ")]")
        if ch == "," and not depth:
            out.append(sel[at:i].strip())
            at = i + 1
    return [*out, sel[at:].strip()]


def check(files: dict[str, str]) -> list[str]:
    """The faults of the page, given as path to text."""
    css = list(rules(files.get(APP, "")))
    out = [f"FAIL {APP}:1: {why} (`{sel}`)" for media, sel, holds, why in NEEDS
           if not any((media in m if media else not m) and sel in split(s) and re.search(holds, body) for m, s, body in css)]
    return out + [f"FAIL {path}:1: {why} (`{word}`)" for path, word, why in WORDS if word not in files.get(path, "")]


def here(tree: Path) -> dict[str, str]:
    return {p: (tree / p).read_text("utf-8", "replace") for p in FILES if (tree / p).is_file()}


def at(repo: str, rev: str) -> dict[str, str]:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-c", "safe.directory=*", "-C", repo, *args], capture_output=True, text=True,
                              errors="replace", check=True).stdout

    return {n: git("show", f"{rev}:{n}") for n in git("ls-tree", "--name-only", rev, "--", *FILES).split("\n") if n}


def changed(repo: str, before: str, after: str) -> list[str]:
    """Only what the change breaks: a Rouh whose owner made its header otherwise is not held up by it."""
    was = check(at(repo, before))
    return [f for f in check(at(repo, after)) if f not in was]


def main(argv: list[str]) -> int:
    if argv[:1] == ["changed"]:
        got = dict(zip(argv[1::2], argv[2::2]))
        found = changed(got["--repo"], got["--before"], got["--after"])
    elif not argv:
        found = check(here(Path(__file__).resolve().parent.parent))
    else:
        print(__doc__)
        return 2
    print("\n".join(found[:40]))
    print(f"{len(found)} fault{'' if len(found) == 1 else 's'}: the chat's title header has lost one of its three layouts."
          if found else "The chat's title header is a solid bar beside the side bars, and floating pills without them.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
