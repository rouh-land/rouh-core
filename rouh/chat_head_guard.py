"""The head of a chat has no ground: the conversation is seen behind it.

    python -m rouh.chat_head_guard                                      # every style sheet of the page, as it is
    python -m rouh.chat_head_guard changed --repo R --before B --after A  # what a change would break (landing)

The owner, 30 December 2026: "You made the title header not transparent background and I don't like that. Multiple
times you have done this and multiple times I have asked you to revert to transparent." It had come back solid after
19 November and 18 December 2026 in two ways, and both are refused here:

- **a ground**: a rule that paints a background, a blur, a shadow or a line across on the title, on its row, on the
  bar over the strips, on a row under it or on Find's row (`HEAD`). A button, a pill, a menu or a list in the head
  is a thing of its own and keeps its own;
- **a gap**: the conversation stopping under the head instead of passing behind it, which looks the same as a ground
  and is how it came back most often. The conversation is pulled up behind whatever rows the head has by one rule
  (`--head-h`, app.css "a chat's head has no ground"), measured by `headRoom` in app/transcript.js; the rule, the
  measuring and its start must be there, and no other rule may set that margin with more weight.

What only a browser can see, `record.py screens` asks of the real page at four widths on every change of the screen
(`HEAD_JS` in tools/design/record.py). Standard library only. One line per fault, a last line, exit 1 on any.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

STATIC = "rouh/static"
APP = STATIC + "/app.css"
SCRIPTS = (STATIC + "/app/transcript.js", STATIC + "/app/controls.js")
#: The parts of the head that are never painted: what a rule's selector ends on.
HEAD = re.compile(r"(?:\.crumb|\.crumb-line|\.crumb-title|\.crumb-end|\.chat-head-lift|#chatHeadLift|#crumbTitle|#crumbLine|"
                  r"\.chat-name|\.chome-h|\.reading-strip|#readingStrip|\.fc-strip|#freeStrip|\.calm-myq|#chatActiveBar|"
                  r"#myQuestions|\.warm-find|#chatFind|\.warm-find-tabs)(?:\[[^\]]*\]|\.[\w-]+|:(?!hover|focus|active)[\w-]+(?:\([^)]*\))?|::before|::after)*$")
PAINT = re.compile(r"(?:^|;)\s*(background(?:-color|-image)?|(?:-webkit-)?backdrop-filter|box-shadow|border-bottom(?:-color)?|border)\s*:\s*([^;]+)")
NOTHING = re.compile(r"^(?:none|transparent|0|0 none|inherit|unset|initial|\d+px solid transparent)(?:\s*!important)?$")
#: The conversation itself, and what must be true of it.
RULE = re.compile(r"#chatSelf #transcript\.transcript\s*\{[^}]*margin-top:\s*calc\(0px - \(var\(--head-h")


def rules(css: str):
    """(line, selector, declarations) of every rule, the ones inside @media and nested ones included."""
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)
    stack: list[list] = []
    start = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "{":
            head = text[start:i]
            stack.append([text.count("\n", 0, i) + 1, head.strip(), ""])
            start = i + 1
        elif ch == ";" and stack:
            stack[-1][2] += text[start:i + 1]
            start = i + 1
        elif ch == "}" and stack:
            line, sel, body = stack.pop()
            body += text[start:i]
            start = i + 1
            if sel and not sel.startswith("@"):
                yield line, " ".join(sel.split()), body
        elif ch == "}":
            start = i + 1
        i += 1


def split(sel: str) -> list[str]:
    """A selector list cut at its own commas, with what `:is(...)` holds said one by one."""
    out, depth, at = [], 0, 0
    for i, ch in enumerate(sel):
        depth += (ch in "([") - (ch in ")]")
        if ch == "," and not depth:
            out.append(sel[at:i].strip())
            at = i + 1
    out.append(sel[at:].strip())
    full = []
    for one in out:
        end = re.search(r":(?:is|where)\(((?:[^()]|\([^()]*\))*)\)([^\s>+~]*)$", one)
        if end:
            full += [one[:end.start()] + part + end.group(2) for part in split(end.group(1))]
        else:
            full.append(one)
    return full


def last(sel: str) -> str:
    """The element a selector is about: what stands after its last combinator."""
    depth = 0
    for i in range(len(sel) - 1, -1, -1):
        ch = sel[i]
        depth += (ch in ")]") - (ch in "([")
        if not depth and ch in " >+~":
            return sel[i + 1:]
    return sel


def faults(css: str, path: str) -> list[str]:
    out = []
    for line, sel, body in rules(css):
        # The little number before a side chat's name is a badge, not a ground (`[data-depth]::before`).
        about = [a for a in map(last, split(sel)) if not a.endswith("[data-depth]::before")]
        if any(HEAD.match(a) for a in about):
            for prop, value in PAINT.findall(body):
                if not NOTHING.match(value.strip()):
                    out.append(f"FAIL {path}:{line}: {sel[:90]} paints the chat's title header ({prop.strip()}: {value.strip()[:60]})")
        moved = re.search(r"(?:^|;)\s*margin(?:-top)?\s*:([^;]*)", body)
        if moved and "--head-h" not in body and any(
                re.match(r"#transcript\b", a) or (re.match(r"\.transcript\b", a) and "!important" in moved.group(1)) for a in about):
            out.append(f"FAIL {path}:{line}: {sel[:90]} moves the conversation from behind the chat's title header (margin)")
    return out


def check(files: dict[str, str]) -> list[str]:
    """The faults of the page's style sheets and scripts, given as path to text."""
    out = []
    for path in sorted(p for p in files if p.endswith(".css")):
        out += faults(files[path], path)
    if not RULE.search(re.sub(r"/\*.*?\*/", "", files.get(APP, ""), flags=re.S)):
        out.append(f"FAIL {APP}:1: the rule that pulls the conversation up behind the chat's title header (`--head-h`) is gone")
    script = "\n".join(files.get(p, "") for p in SCRIPTS)
    for name, why in (("setProperty('--head-h'", "nothing measures the chat's title header (`headRoom`)"),
                      ("\nheadRoomWatch();", "nothing starts measuring the chat's title header (`headRoomWatch`)")):
        if name not in script:
            out.append(f"FAIL {SCRIPTS[0]}:1: {why}, so the conversation would stop under it")
    return out


def here(tree: Path) -> dict[str, str]:
    paths = [*sorted((tree / STATIC).glob("*.css")), *(tree / p for p in SCRIPTS)]
    return {p.relative_to(tree).as_posix(): p.read_text("utf-8", "replace") for p in paths if p.is_file()}


def at(repo: str, rev: str) -> dict[str, str]:
    def git(*args: str) -> str:
        return subprocess.run(["git", "-c", "safe.directory=*", "-C", repo, *args], capture_output=True, text=True,
                              errors="replace", check=True).stdout

    names = git("ls-tree", "--name-only", rev, "--", STATIC + "/", *SCRIPTS).split("\n")
    return {n: git("show", f"{rev}:{n}") for n in names if n.endswith(".css") or n in SCRIPTS}


def changed(repo: str, before: str, after: str) -> list[str]:
    """Only what the change breaks: a Rouh whose owner made its header otherwise is not held up by it."""
    def plain(fault: str) -> str:
        return re.sub(r":\d+:", ":", fault, count=1)

    was = {plain(f) for f in check(at(repo, before))}
    return [f for f in check(at(repo, after)) if plain(f) not in was]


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
    print(f"{len(found)} fault{'' if len(found) == 1 else 's'}: a chat's title header has no ground, and the conversation passes behind it."
          if found else "The chat's title header has no ground, and the conversation passes behind it.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
