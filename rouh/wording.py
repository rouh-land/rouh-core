"""What the work is called on the screen: Content, a project, an item, a subitem.

‹owner›, 2 January 2027: "I would like to call the entire area content." A task is an item, a subtask a
subitem, the task browser is Content, and a project stays a project. Only what a person reads changes:
the code, the database, the addresses, `rouh-task` and the folders keep the names they have.

**Every Rouh's, with no switch** (`rouh/content.py`, 2 January 2027: "everything I do is for everybody").

**The words are not written twice.** What the screen says is in some four hundred strings of its scripts,
its templates and a few lists, most of which a job somewhere is changing on any day. So the sources keep
the old words, and the words are changed on their way out, in one of four ways:

- `script` - a script's own string literals, and only those that are words to read: never a comment, a
  name of a class, a type of message or a key (`reads`). `rouh/web/assets.py` serves such a file at an
  address of its own, so the two can never be mixed up in a browser's cache.
- `markup` - the text and the spoken labels of a template, before anything of the person's is in it.
- `registry` - Rouh's own lists: the navigation, the Guide, what a held control says.
- `w` - a line of Python, around the words themselves: `w("Task")`. Never around a title, a message or
  anything somebody wrote: those are theirs, and go out as they are.

`python -m rouh.wording` prints every line that is changed, old words and new, to read through.
"""
from __future__ import annotations

import re

# --- the words themselves ---------------------------------------------------------------------

#: Whole strings that are not simply their words exchanged, by what they say today.
WHOLE = {
    "Your work": "Content",
    "Show what is open: Your work": "Show what is open: Content",
    "Task browser": "Content",
    "Task Browser": "Content",
    "All tasks": "Content",
    "New task": "New",
    "New task. It files itself into the project it belongs in": "Something new, in the project it belongs in",
    "Every project and every task in your workspace": "Everything you have: projects, and the items in them",
    "Every task in your workspace": "Everything in your workspace",
    "Every task": "All content",
    "Tasks": "Content",
    "in the task list": "in Content",
    "Asks for a name, then makes a task with that name: a piece of work with its own folder, steps and chats. Rouh files it into the project it fits by itself, and it appears in the task list.":
        "Makes an empty page and opens it: type its name, then what it says. It saves itself, and Rouh files it into the project it fits a little later.",
    "What is the task called?": "What is it called?",
    "No tasks yet.": "Nothing here yet.",
    "Make task": "Make it",
    "No number yet: made with New task": "No number yet: made with New",
    "That is not an item of this task.": "That is not in this item.",
    "Show its steps (space)": "Show what is in it (space)",
    "Hide its steps (space)": "Hide what is in it (space)",
    "with its steps": "with its subitems",
    "Another step of this task": "Another subitem of this one",
    "This task has no other steps.": "This item has no other subitems.",
    "The workspace has no tasks to move to.": "There is nothing else to move to.",
    "One clear piece of work.": "Anything you keep: a page, research, or one clear piece of work.",
    "3. Sub task (optional)": "3. Subitem (optional)",
}

#: In order: the longer first, so that no shorter one takes a piece of it.
_PAIRS = [
    (r"the task browser", "Content"),
    (r"The [Tt]ask [Bb]rowser", "Content"),
    (r"[Tt]ask [Bb]rowser", "Content"),
    (r"(a|any|A|Any|each|Each) task or (?:a )?step", r"\1 item or subitem"),
    (r"([Tt]asks?)(,| and| or) steps(?= |,|\.|$)", r"\1\2 subitems"),
    (r"sub steps", "subitems"),
    (r"sub step", "subitem"),
    (r"step of (the|this|that|its|a) task", r"subitem of \1 task"),
    (r"task or step", "item or subitem"),
    (r"([Tt]ask), step", r"\1, subitem"),
    (r"Sub[- ]?tasks", "Subitems"),
    (r"Sub[- ]?task", "Subitem"),
    (r"sub[- ]?tasks", "subitems"),
    (r"sub[- ]?task", "subitem"),
    (r"a task", "an item"),
    (r"A task", "An item"),
    (r"a item", "an item"),
    (r"A item", "An item"),
    (r"Tasks", "Items"),
    (r"Task", "Item"),
    (r"tasks", "items"),
    (r"task", "item"),
]
_PAIRS = [(re.compile(rf"(?<![\w\-/.#]){a}(?![\w\-/=])"), b) for a, b in _PAIRS]
#: A task that is meant as one, an item with a status, is written `{task}` in Rouh's own lists, and is served as
#: "task". And a task that is something else: Google's, a job running behind, one a clock starts.
_OTHER = re.compile(r"\b(?:Google Tasks?|background tasks?|scheduled tasks?|Scheduled tasks?)\b|\{[Tt]asks?\}")
_ANY = re.compile(r"[Tt]ask|[Ss]ub[- ]?step")


def words(text: str) -> str:
    """One line of Rouh's own words, in the new ones."""
    bare = text.strip()
    if bare in WHOLE:
        return text.replace(bare, WHOLE[bare], 1)
    if not _ANY.search(text):
        return text
    kept: list[str] = []

    def hold(found) -> str:
        kept.append(found.group(0))
        return f"\x00{len(kept) - 1}\x00"

    out = _OTHER.sub(hold, text)
    for find, put in _PAIRS:
        out = find.sub(put, out)
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))].strip("{}"), out)


def w(text: str) -> str:
    """Rouh's own words in the ones this Rouh's screen uses now."""
    return words(text) if isinstance(text, str) else text   # a list's yes, no and nothing go out as they are


# --- what in a source is there to be read -----------------------------------------------------

#: One word, or a few in small letters with nothing else, is a class, a key or a kind and not a line to read,
#: unless it begins with a capital or is one of these.
_SHORT = frozenset({"a task", "the task", "this task", "another task", "its task", "a subtask", "this subtask",
                    "the subtask", " task", " tasks", " subtask", " subtasks", "task ", "subtask ", " tasks.",
                    "of this task", "to a task", "in a task", "under a task", "no task", "your tasks"})
#: What only code says: an address, a selector, a path, a file, a property, a mark-up's own attributes.
_CODE = re.compile(r"^(?:[#\[/?&:]|\.\w|https?:|data-)|[{}=]|::|\w\(\)|\.(?:js|css|md|json|html)\b|_|/task|task/|\btask-|-task\b")
_PLAIN = re.compile(r"^[a-z]+(?: [a-z]+)*$")
_LITTLE = re.compile(r"\b(?:the|its|this|that|of|with|archived|earlier|older|another|no|your)\b")
_MARKUP = re.compile(r"<[a-zA-Z/!]")


def reads(text: str) -> bool:
    """Whether a string of a script is words on a screen."""
    if text in WHOLE or text in _SHORT:
        return True
    if not _ANY.search(text):
        return False
    bare = text.strip()
    if _CODE.search(bare):
        return bool(re.search(r"[a-z] [a-z]+ [a-z]", bare)) and not re.match(r"^(?:[#\[/?&:]|\.\w)", bare) \
            and not re.search(r"[{}=]|::|_", bare)
    if re.match(r"^[A-Z(“\"]", bare):
        return True
    if _PLAIN.match(bare) and (text != bare or _LITTLE.search(bare)):
        return " " in text
    return len(bare.split()) >= 4 or bool(re.search(r"[.,:;!?’']", bare)) and " " in bare


_LABELS = re.compile(r"(\s(?:title|aria-label|aria-description|placeholder|alt|data-about|data-name|data-label)\s*=\s*)"
                     r"(\"[^\"]*\"|'[^']*')")
#: A tag, a comment, a whole script or style, or one of Django's own marks: none of them is text.
_NOT_TEXT = re.compile(r"(\{%\s*comment\b.*?\{%\s*endcomment\s*%\}|<!--.*?-->|<(script|style|svg)\b.*?</\2\s*>|\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}|<[^<>]*(?:>|$))", re.S)
#: A piece of a script's mark-up that begins inside a tag: everything to its end is the tag's.
_INSIDE = re.compile(r"^[^<>]*=[\"'][^<>]*(?:>|$)")


def _labels(tag: str) -> str:
    """One tag, with the labels a screen reader or a held finger is told changed."""
    return _LABELS.sub(lambda m: m.group(1) + m.group(2)[0] + words(m.group(2)[1:-1]) + m.group(2)[0], tag)


def markup(source: str) -> str:
    """A template, or any piece of mark-up that holds nothing of the person's, with its words changed."""
    if not _ANY.search(source):
        return source
    inside = _INSIDE.match(source)
    out, at = [], 0
    if inside:
        out.append(_labels(" " + inside.group(0))[1:])
        at = inside.end()
    for found in _NOT_TEXT.finditer(source, at):
        out.append(words(source[at:found.start()]))
        piece = found.group(0)
        if piece.startswith("<script"):
            out.append(script(piece) if "src=" not in piece.split(">", 1)[0] else piece)
        elif piece.startswith("<") and not piece.startswith(("<!--", "<style")):
            out.append(_labels(piece))
        else:
            out.append(piece)
        at = found.end()
    out.append(words(source[at:]))
    return "".join(out)


#: A script, piece by piece: what is skipped (a comment, a regular expression) and what is a string.
_PIECE = re.compile(
    r"(?P<comment>//[^\n]*|/\*.*?\*/)"
    r"|(?P<string>'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\")"
    r"|(?P<template>`(?:[^`\\]|\\.)*`)"
    r"|(?P<regex>(?:(?<=[=(,:;!&|?{}\[\n])|(?<=return))[ \t]*/(?![/*])(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*)",
    re.S)
#: What comes before or after a string that is compared, looked up or sent rather than shown.
_ASKED_BEFORE = re.compile(r"(?:[=!]==?|\bcase|\bindexOf\(|\bincludes\(|\btype:|\bkind:|\bact:|\bclassName\s*=|"
                           r"\bclassList\.\w+\(|\bquerySelector(?:All)?\(|\bel\('[a-z0-9]+',|\bgetElementById\(|\$\()\s*$")
_ASKED_AFTER = re.compile(r"^\s*(?:[=!]==?|:)")


#: A lone "task" that is counted or said beside its capital is a word; any other is a kind.
_ALONE = {"sub task": "subitem", "sub step": "subitem", "task": "item", "subtask": "subitem", "tasks": "items", "subtasks": "subitems"}
_SAID_BEFORE = re.compile(r"(?:\bplural\([^()\n]*|'(?:Task|Subtask)'\s*:\s*|'archived task'\s*:\s*)$")
#: And a step is a subitem where it is said in turn with a task: `isStep(t) ? 'step ' : 'task '`.
_STEP = re.compile(r"^(?:[Ss]tep |Step)$")
_BESIDE_AFTER = re.compile(r"\s*:\s*['\"][Tt]ask ?['\"]")
_BESIDE_BEFORE = re.compile(r"['\"][Tt]ask ?['\"](?:\s*:|,\s*step:)\s*$")


def script(source: str) -> str:
    """A script, with the words in its strings changed."""
    if not _ANY.search(source) and not any(whole in source for whole in WHOLE):
        return source

    def piece(found) -> str:
        text = found.group(0)
        inner = text[1:-1]
        if found.lastgroup not in ("string", "template") or not (_ANY.search(text) or _STEP.match(inner)
                                                                 or inner in _ALONE or inner in WHOLE):
            return text
        if _ASKED_BEFORE.search(source, max(0, found.start() - 40), found.start()):
            return text
        if _ASKED_AFTER.match(source, found.end(), found.end() + 12) and not inner.strip().count(" "):
            return text
        if inner == "sub task":
            return text[0] + _ALONE[inner] + text[-1]
        if _SAID_BEFORE.search(source, max(0, found.start() - 90), found.start()) and inner in _ALONE:
            return text[0] + _ALONE[inner] + text[-1]
        if _STEP.match(inner):
            if _BESIDE_AFTER.match(source, found.end(), found.end() + 30) or \
                    _BESIDE_BEFORE.search(source, max(0, found.start() - 30), found.start()):
                return text[0] + inner.replace("step", "subitem").replace("Step", "Subitem") + text[-1]
            return text
        if _MARKUP.search(inner) or _INSIDE.match(inner):
            return text[0] + markup(inner) + text[-1]
        if found.lastgroup == "template":
            parts = re.split(r"(\$\{[^}]*\})", inner)
            return "`" + "".join(p if p.startswith("${") else (words(p) if reads(p) else p) for p in parts) + "`"
        return text[0] + words(inner) + text[-1] if reads(inner) else text

    return _PIECE.sub(piece, source)


#: What in Rouh's own lists is never read on a screen: ids, addresses, the names of pictures and places.
KEYS = frozenset({"id", "src", "href", "at", "guide", "route", "kind", "lesson", "detect", "icon", "glyph", "art", "nav",
                  "aliases", "row_id", "css", "class", "opens", "press", "controls", "views", "group", "switch", "version",
                  "renamed", "old_lessons", "old_pages", "key", "type", "attaches_to", "choices"})


def registry(got):
    """One of Rouh's own lists, as it is read from its file, with what it says changed."""
    if isinstance(got, dict):
        return {k: v if k in KEYS else registry(v) for k, v in got.items()}
    if isinstance(got, (list, tuple)):
        return type(got)(registry(v) for v in got)
    if isinstance(got, str):
        # One small word is a name of the code's, here as in a script.
        return words(got) if " " in got or got[:1].isupper() else got
    return got


_KEPT: dict[str, tuple] = {}


def ours(name: str, got, at=None):
    """`registry`, worked out once for each version (`at`) of the list and only while the switch is on.
    A list with no name is made anew each time it is asked for, and is small."""
    from . import content

    if not content.on():
        return got
    if not name:
        return registry(got)
    held = _KEPT.get(name)
    if held is None or held[0] != at or at is None:
        held = (at, registry(got))
        _KEPT[name] = held
    return held[1]


def listing() -> list[str]:
    """Every line of a script or a template this changes, as it is and as it is served."""
    from pathlib import Path

    here, out = Path(__file__).parent, []
    for path in sorted([*here.glob("static/**/*.js"), *here.glob("templates/**/*.html")]):
        if "three" in path.parts:
            continue
        was = path.read_text(encoding="utf-8")
        now = script(was) if path.suffix == ".js" else markup(was)
        for a, b in zip(was.splitlines(), now.splitlines()):
            if a != b:
                out += [f"{path.relative_to(here)}", f"  - {a.strip()[:200]}", f"  + {b.strip()[:200]}"]
    return out


if __name__ == "__main__":
    print("\n".join(listing()))
