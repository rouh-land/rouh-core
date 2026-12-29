"""What a worker shows: its screen and its log, read back into something a caller can act on.

The functions turn a captured window or a piped log into lines, the question on it and its choices (`read_screen`), or
the one line that says why a dead job died (`last_words`). `ScreenReader` is one of the parts `CrewManager`
(`rouh/crew.py`) is made of: a job's window captured, described, printed for a person, and its whole log.
"""
from __future__ import annotations

import contextlib
import os
import re
from pathlib import Path

from .crew_model import CrewError, Crewmate, UnknownCrewmate

#: The most of what a dead job printed that is kept as its reason.
SAID_MOST = 200


def _tail(text: str, lines: int) -> str:
    parts = text.rstrip("\n").split("\n")
    return "\n".join(parts[-lines:]) if lines > 0 else ""


# --------------------------------------------------------------------------------------
# Reading a worker's screen
#
# A crewmate that stops and asks a question is the normal case, not an error. Claude
# Code draws the question as a numbered list and then waits for ever. Nothing upstream
# could see that: the status said "waiting" and the reason lived only in a terminal
# nobody was looking at. These read it back out.
# --------------------------------------------------------------------------------------

# " 1. Yes", "❯ 2. Yes, allow reading from ...", "  3. No"
_OPTION = re.compile(r"^\s*[>❯]?\s*(\d{1,2})[.)]\s+(.{1,120}?)\s*$")
_ASKING = re.compile(
    r"(do you want to|would you like to|allow this|may i |shall i |"
    r"press enter to continue|\(y/n\)|continue\?|proceed\?)",
    re.I,
)
# Lines that prove a prompt is on screen but are not the question itself.
_NAVIGATION = re.compile(
    r"(esc to cancel|tab to amend|press enter|enter to confirm|to confirm|"
    r"use arrow|↑|↓|shift\+tab)", re.I
)
# The cursor Claude Code draws beside the option it has selected. Its presence on
# a numbered line is the single most reliable sign that something is waiting for
# a keypress, whatever the wording above it happens to be.
_CURSOR = re.compile(r"^\s*[>❯]\s*\d{1,2}[.)]\s")


_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07|\r")


def _strip_ansi(text: str) -> str:
    """A piped pane is full of cursor moves and colour codes. Nobody reads those."""
    return _ANSI.sub("", text or "")


# Claude Code's own furniture at the foot of its screen, which is how a finished
# job's screen ends: the mode line under the input box ("\u23f5\u23f5 auto mode on
# (shift+tab to cycle) \u00b7 install gh for PR status \u00b7 \u2190 for agents"), the
# rules above and below the input, the input itself, often holding a suggested
# next prompt ("\u276f show me the 10 largest entries with sizes"), the "\u273b
# Cooked for 21s \u00b7 done 2:07 PM" summary, and its own notices ("\u2718
# Auto-update failed ... Run claude doctor", "new task? /clear to save 305.6k
# tokens"). None of it says what the job did, and the mode line was shown under
# every finished job's title as though it did.
_CHROME = re.compile(
    r"shift\+tab to cycle|esc to interrupt|for shortcuts|\u2190 for agents|"
    r"bypass permissions on|auto mode on|accept edits on|plan mode on|"
    r"install gh for pr status|/clear to save|claude doctor|auto-update failed",
    re.I,
)
# "\u273b Cooked for 21s \u00b7 done 2:07 PM", "\u25cf Worked for 9m 53s", "\u2733 Baked for 7s".
_DONE_FOR = re.compile(
    r"^[\u273b\u2733\u2736\u2722\u273d\u273a\u2734\u25cf*\u00b7]\s+\w+ for \d+(?:\.\d+)?[smh]\b"
)
# A rule or box edge, the input prompt, and the mode line's arrows.
_FURNITURE = "\u2500\u2501\u2550\u256d\u256e\u2570\u256f\u2502\u2503\u250c\u2510\u2514\u2518\u23f5\u276f"


def _is_chrome(line: str) -> bool:
    """True for a line Claude Code draws around its prompt, not one the job wrote."""
    s = (line or "").strip()
    if not s:
        return True
    if s[0] in _FURNITURE:
        return True
    return bool(_DONE_FOR.match(s) or _CHROME.search(s))


def closing_line(text: str, limit: int = 160) -> str:
    """A job's closing message as one short line: what goes under its title.

    The message a job ends with says what it did, in its own words. The PAGE line
    an assistant job puts first is a path, not a description, so it is left out.
    """
    kept = [ln.strip() for ln in (text or "").splitlines()]
    kept = [ln for ln in kept if ln and not ln.upper().startswith("PAGE:")]
    one = re.sub(r"\s+", " ", " ".join(kept)).replace("**", "").replace("`", "").strip()
    if len(one) > limit:
        one = one[: limit - 3].rsplit(" ", 1)[0] + "..."
    return one


#: A line that says what went wrong, rather than one that happens to be last.
_REASON = re.compile(
    r"(error|not found|no such|does not exist|denied|refus|cannot|can't|could not|"
    r"failed|invalid|unknown option|not allowed|may not|killed|panic|exception)",
    re.IGNORECASE)


#: A cursor sent to another row, which to somebody reading the log afterwards
#: is a new line.
_ROW_MOVE = re.compile(r"\x1b\[[0-9;]*[HfBEd]")
#: Every other escape a terminal program writes: the rest of CSI, including
#: the private ones Claude Code uses for its keyboard (`ESC [>5u`), OSC, the
#: character sets, and the two-character ones such as saving the cursor
#: (`ESC 7`). `_ANSI` is the short list the screen readers here need; a raw
#: log needs all of them.
_ESCAPE = re.compile(
    r"\x1b\[[0-9;?<>=!]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    r"|\x1b[()*+][0-9A-Za-z]|\x1b[0-9=>A-Z\\^_`a-z]|[\x00-\x08\x0b-\x1f\x7f]")


def _terminal_lines(raw: str) -> list[str]:
    """A piped terminal, as the lines a person would have read on it."""
    text = _ROW_MOVE.sub("\n", raw.replace("\r\n", "\n").replace("\r", "\n"))
    return [re.sub(r"[ \t]+", " ", ln).strip() for ln in _ESCAPE.sub("", text).split("\n")]


def _without_tmux(screen: str) -> list[str]:
    """A captured window as lines, without the one tmux adds under a window
    kept after its program exited - "Pane is dead (status 1, ...)" - which the
    job never said."""
    return [ln.rstrip() for ln in _strip_ansi(screen or "").splitlines()
            if not ln.startswith("Pane is dead")]


def _read_end(path: Path, most: int = 16384) -> str:
    """The last `most` bytes of a file, as text. Raises OSError when it is not there."""
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - most))
        return fh.read().decode("utf-8", errors="replace")


def last_words(text: str) -> str:
    """What a dead job last printed that reads as a reason, as one short line.

    The last line that sounds like an error wins over the last line of all,
    because a program that fails usually says why and then something after
    it: a usage hint, a stack frame, a blank prompt. Claude Code's own
    furniture is never a reason (`_is_chrome`). Empty when there is nothing.
    """
    lines = [ln for ln in _terminal_lines(text or "") if ln and not _is_chrome(ln)]
    if not lines:
        return ""
    reasons = [ln for ln in lines if _REASON.search(ln)]
    said = (reasons or lines)[-1]
    if len(said) > SAID_MOST:
        said = said[: SAID_MOST - 3].rstrip() + "..."
    return said


def read_screen(text: str) -> dict:
    """Turn a captured pane into something a caller can act on.

    Returns the last lines, whether it looks like a question is on screen, the
    numbered choices if there are any, and the question itself.
    """
    lines = [ln.rstrip() for ln in (text or "").splitlines()]
    visible = [ln for ln in lines if ln.strip()]
    tail = visible[-40:]

    options: list[dict] = []
    for ln in tail:
        m = _OPTION.match(ln)
        if m:
            label = m.group(2).strip()
            # A diff or a file listing also starts with a number. A real choice
            # has words in it and is not mostly punctuation.
            # A diff line or a file listing also starts with a number. A real
            # choice reads as words. "No" is two letters, so the floor is two.
            if sum(c.isalpha() for c in label) >= 2 and not label.startswith("|"):
                options.append({"number": m.group(1), "label": label})

    near = tail[-25:]
    selected = any(_CURSOR.match(ln) for ln in near)
    asking = bool(options) and (
        selected
        or any(_ASKING.search(ln) for ln in near)
        or any(_NAVIGATION.search(ln) for ln in near)
    )
    if not asking:
        # Some prompts carry no numbered list, e.g. a bare "continue?".
        asking = any(_ASKING.search(ln) for ln in tail[-8:])

    question = ""
    if asking:
        # The question, not the keyboard hint underneath it. Prefer a real
        # question mark; fall back to the last line that reads like an ask.
        for ln in reversed(near):
            if _NAVIGATION.search(ln) or _OPTION.match(ln):
                continue
            if ln.strip().endswith("?"):
                question = ln.strip()
                break
        if not question:
            for ln in reversed(near):
                if _ASKING.search(ln) and not _OPTION.match(ln) and not _NAVIGATION.search(ln):
                    question = ln.strip()
                    break
        if not question and options:
            # No question mark anywhere. The prompt is whatever was said last
            # before the list of choices started.
            first_option = None
            for idx, ln in enumerate(near):
                if _OPTION.match(ln):
                    first_option = idx
                    break
            if first_option:
                for ln in reversed(near[:first_option]):
                    if ln.strip() and not _NAVIGATION.search(ln):
                        question = ln.strip()
                        break
        if not question and options:
            question = "A choice is on screen and nobody has answered it."

    return {
        "asking": asking,
        "question": question,
        "options": options[:8],
        "tail": "\n".join(tail),
        # The last thing the job wrote, not Claude Code's furniture below it.
        "last_line": next((ln.strip() for ln in reversed(tail) if not _is_chrome(ln)), ""),
    }


class ScreenReader:
    """A job's window and its log, as text."""

    async def capture(self, id: str, lines: int = 200) -> str:
        """The tail of what that window is showing right now."""
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        target = await self._resolve_target(mate)
        if target is None:
            raise CrewError(
                f"crewmate {id} has no tmux window any more (status {mate.status}); "
                "there is nothing left to capture"
            )
        return _tail(await self.tmux.capture(target, lines), lines)

    async def describe(self, id: str, lines: int = 120) -> dict:
        """Everything knowable about one crewmate, including what is on its screen.

        This exists because "waiting" on its own is useless. A person asking "what
        is it doing" wants the answer, and the answer is on the terminal.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        await self.reconcile()
        mate = self.get(id) or mate
        # as_dict(), not get(). Crewmate.get(key) is a dictionary-style accessor
        # and calling it with no argument raises, which turned "show me the
        # worker's screen" into a type error the assistant then had to apologise
        # for while it read the log instead.
        out = mate.as_dict()
        out["log_path"] = str(self._log_path(mate))
        try:
            screen = read_screen(await self.capture(id, lines))
            out.update(
                asking=screen["asking"],
                question=screen["question"],
                options=screen["options"],
                screen=screen["tail"],
                last_line=screen["last_line"],
            )
        except Exception as exc:
            out.update(
                asking=False, question="", options=[], screen="",
                screen_error=f"{type(exc).__name__}: {exc}",
            )
        return out

    def _log_path(self, mate: "Crewmate") -> Path:
        return Path(mate.workdir) / ".rouh" / "session.log"

    def _log_paths(self, mate: Crewmate) -> list[Path]:
        """Where a job's log may be: `.rouh/`, or `.jarvis/` for a job from
        before the rename on 22 September 2026."""
        return [self._log_path(mate), Path(mate.workdir) / ".jarvis" / "session.log"]

    async def printed(self, mate: Crewmate, lines: int = 160) -> tuple[str, str]:
        """What a job printed, for a person to read, and where it was read from.

        Its window's own screen while tmux still has the window - running, or
        kept after it exited - because that is the job's terminal exactly as it
        looks. Otherwise its log, which is the same window as tmux piped it:
        mostly Claude Code moving the cursor about and redrawing its frame, so
        that is turned back into lines and the lines a redraw repeats are
        dropped. ``("", "")`` when there is neither.
        """
        with contextlib.suppress(Exception):
            target = await self._resolve_target(mate)
            if target:
                kept = _without_tmux(await self.tmux.capture(target, lines))
                while kept and not kept[-1]:
                    kept.pop()
                if any(kept):
                    return "\n".join(kept[-lines:]), "its window"
        for path in self._log_paths(mate):
            try:
                raw = _read_end(path, 262144)
            except OSError:
                continue
            kept = []
            for ln in _terminal_lines(raw):
                if not ln.strip() or _is_chrome(ln) or ln in kept[-40:]:
                    continue
                kept.append(ln)
            return "\n".join(kept[-lines:]), str(path)
        return "", ""

    # -- the launcher, and what a job that never reported died of ---------------

    async def tail_log(self, id: str, lines: int = 200) -> str:
        """The full history, not just what still fits on the screen.

        tmux only keeps what is in the pane. A job that has been running for an
        hour has scrolled most of its life away, so everything is also piped to
        a file from the moment the window opens.
        """
        mate = self.get(id)
        if mate is None:
            raise UnknownCrewmate(f"no crewmate with id {id!r}")
        path = self._log_path(mate)
        if not path.exists():
            return f"(no log at {path} yet)"
        try:
            data = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return f"(could not read {path}: {exc})"
        return _tail(_strip_ansi(data), lines)
