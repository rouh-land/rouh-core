# SPDX-License-Identifier: Apache-2.0
"""The short lines of plan an answer writes before each step of tools, kept apart from the answer.

The rule `first-line` has every chat say, before each step, what it is finding out ("Checking whether the
invoice was paid."), so the person sees words within seconds. Petar, 25 December 2026: "those should not be
present in the main response. They can be visible during the moment of investigation and then should disappear
or be bunched under a collapsible item but should not be in my main response."

So a line is never part of the answer on the screen. While it may be one it is held back from the reply (`Live.held`,
`plan` on `assistant_delta`) and shown over the message box, one at a time, until the next (Petar, 30 December 2026:
"only one of those should be visible at a time"). The moment Rouh writes on after it, it goes to the answer's one closed
fold, with the calls of its step under it (`app/steps.js`). Nothing is thrown away: the fold holds every line, and the
conversation as stored, which is what a model reads, keeps them where they were.

One place decides what such a line is (`is_plan`), and it is careful in one direction: words that may be part of
the answer are left where they are. A line is folded only when all of these hold:

- it was written straight before a step of tools, which the turn knows and never guesses;
- it is one short paragraph of plain words, with no list, heading, bold, link or question in it;
- it says what is being done ("Checking ...", "... so I'm opening it", "Let me ..."; Bulgarian too);
- words of the answer follow it. A turn that ends or is stopped there keeps its last line.

Every engine passes through the two ends of this. Live, `Live` watches what a turn sends
(`brain.Brain.run_turn`) and says `assistant_plan` when a line is over. Read back, `split_at` takes the lines out
of a stored answer (`memory.Memory._told`): a chat on the API has its calls among its words, and one on Claude
Code, whose answer is one row, is written as a block of text per step (`blocks`). One written before that has no
steps in it (`UNMARKED_UNTIL`), and only the lines at its very top are folded, never more than it had calls.
"""
from __future__ import annotations

import contextvars
import re

#: The longest a line of plan is, in characters. The rule asks for ten words; some say what was found first.
MOST = 200
#: An answer of Claude Code's from before this moment (28 December 2026) may have been written as one block.
UNMARKED_UNTIL = 1798416000.0

_CALLS = ("tool_use", "server_tool_use", "mcp_tool_use")

#: Anything that makes a paragraph more than a line of plan: Markdown of a block or of weight, a link, a quote.
_MARKED = re.compile(r"\n|\*\*|__|```|https?://|\]\(|^\s*(?:[-*+#>|]|\d+[.)]\s)")
#: Words in -ing that say nothing is being done.
_NOT_DOING = ("nothing|something|anything|everything|morning|evening|during|according|regarding|concerning|"
              "including|excluding|following|being|meaning|king|ring|string|spring|thing|building|meeting|pricing|"
              "billing|considering|assuming|depending|missing|pending|having|amazing|interesting|wing|sing|bring")
_LEAD = r"(?:(?:ok(?:ay)?|so|and|but|then|now|next|first|also|still|just|again|yes|right),?\s+)*"
_DOING = re.compile(
    rf"^{_LEAD}(?:i'm\s+|i am\s+)?(?:(?:now|also|still|just|quickly)\s+)?(?!(?:{_NOT_DOING})\b)[a-z]{{2,}}ing\b"
    rf"|^{_LEAD}(?:let me|let's|i'll|i will|i'm going to|i am going to)\s+(?:(?:now|also|first|just|quickly)\s+)?"
    r"(?!(?:let|tell|be|keep|send|remind|email|say|have|need|know|leave|stop|wait for|check back|come back|get back)\b)[a-z]+", re.I)
#: The same inside a sentence: "There is one rule, so I'm opening it", "Nothing on Rouh; checking the last one".
_THEN_DOING = re.compile(
    rf"(?:[;:]\s+|\b(?:so|and|then)\s+)(?:now\s+)?(?:i'm\s+|i am\s+)?(?:(?:now|also|still|just)\s+)?"
    rf"(?!(?:{_NOT_DOING})\b)[a-z]{{2,}}ing\b", re.I)
#: "Running it again is safe" is a statement, "Checking whether it is safe" is a plan.
_STATES = re.compile(r"^\W*(?!making sure\b)[a-z]+ing\b(?:(?!\b(?:whether|if|what|why|how|which|that|where|who|when|whose)\b)[^,;:])*?"
                     r"\s(?:is|are|was|were|will|would|can|could|should|has|had|does|did|means|takes|costs|needs|works|"
                     r"helps|gives|makes|sends|saves|keeps|leaves|puts|lets|turns|adds|breaks|fixes|hides|stops|"
                     r"starts|moves|uses|removes|gets|(?:still|also|never|always|usually|only)\s+[a-z]+s)\b", re.I)
#: A direct answer to what was asked, whatever is said after it.
_ANSWERS = re.compile(r"^(?:yes|no|да|не)\s*[,.!:]", re.I)
#: Bulgarian says it with the verb first, in the first person: "Проверявам дали ...", "Сега чета писмото."
_DOING_BG = re.compile(
    r"^(?:(?:добре|сега|първо|после|и|а|още|само|също),?\s+)*"
    r"(?:(?!(?:имам|нямам|искам|знам|смятам|разбирам|очаквам|препоръчвам|мога|съм)\b)[а-я]{3,}(?:ам|ям)|"
    r"търся|чета|пиша|гледам|отварям|пращам|ще\s+(?!(?:ти|ви|те|бъде|е|са|има|трябва)\b)[а-я]+)\b", re.I)


def is_plan(paragraph: str) -> bool:
    """Whether a paragraph written straight before a step of tools only says what that step is for."""
    said = str(paragraph or "").strip().replace("’", "'")
    if not said or len(said) > MOST or _MARKED.search(said) or said.endswith(("?", ":")):
        return False
    if _ANSWERS.search(said):
        return False
    # What is about to be done is the last thing said before doing it.
    last = re.split(r"(?<=[.!\u2026])\s+", said)[-1]
    return bool((_DOING.search(last) and not _STATES.search(last)) or _THEN_DOING.search(last)
                or _DOING_BG.search(last))


def _paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n[ \t]*\n+", text) if p.strip()]


def _tail(text: str) -> tuple[str, list[str]]:
    """Words written before a step, without the lines of plan they end with, and those lines."""
    rest, plans = text.rstrip(), []
    while rest:
        last = _paragraphs(rest)[-1]
        if not is_plan(last):
            break
        plans.insert(0, last.strip())
        rest = rest[: rest.rstrip().rfind(last)].rstrip()
    # A fence left open above it means the line is part of a block of code.
    if plans and rest.count("```") % 2:
        return text, []
    return (rest, plans) if plans else (text, [])


# --- live ----------------------------------------------------------------------------------------------


class Live:
    """What one turn has written, step by step (`brain.Brain.run_turn` shows it every message it sends)."""

    def __init__(self) -> None:
        self._now = ""                       # the words since the last step
        self.step: list[str] = []            # the lines before the step a call has just begun, for its first call
        self._over: list[str] = []           # the lines before a step, until words follow it
        self._steps: list[str] = []          # every run of words that a step ended, in order

    def saw(self, message: dict) -> list[str]:
        """The lines of plan that are over as this message goes out: said before it, as `assistant_plan`."""
        kind = message.get("type")
        if kind == "tool_start" and not message.get("orb_only"):
            self.step = []
            if self._now.strip():
                self._steps.append(self._now)
                self._over = self.step = _tail(self._now)[1]
                self._now = ""
        elif kind == "assistant_delta":
            text = str(message.get("text") or "")
            self._now += text
            if text.strip() and self._over:
                over, self._over = self._over, []
                return over
        elif kind == "assistant_retract":
            self.__init__()
        return []

    def held(self) -> list[str]:
        """The lines the words written now end with that may be a plan, a last one still being written included:
        kept out of the reply until a step or other words settle it. One or two words of a sentence say nothing
        yet, so they wait for the third."""
        paragraphs = _paragraphs(self._now)
        if not paragraphs or self._now.count("```") % 2:
            return []
        out: list[str] = []
        last = paragraphs[-1]
        if (len(last.split()) < 3 and not _MARKED.search(last) and not self._now.endswith("\n")
                and not re.search(r"[.!?:\u2026]\s*$", last)):
            out = [last.strip()]
            paragraphs.pop()
        while paragraphs and is_plan(paragraphs[-1]):
            out.insert(0, paragraphs.pop().strip())
        return out

    def blocks(self, text: str) -> list[dict]:
        """An answer that is one text, as a block for each run of words a step ended and one for the rest.
        Joined as they are they are the text again, so whoever reads the words reads the same ones."""
        cuts, at = [], 0
        for run in self._steps:
            found = text.find(run.strip(), at)
            if found < 0:
                continue
            at = found + len(run.strip())
            cuts.append(at)
        out, start = [], 0
        for cut in cuts:
            piece = text[start:cut]
            gap = re.match(r"\s*", text[cut:]).group(0)
            if not text[cut + len(gap):].strip():
                break
            if piece.strip():
                out.append({"type": "text", "text": piece + ("\n\n" if gap.count("\n") < 2 else gap)})
                start = cut + len(gap)
        out.append({"type": "text", "text": text[start:]})
        return out

    def answer(self, text: str) -> str:
        """The finished answer's words, without the lines of plan that are over."""
        kept, plans = split(self.blocks(text))
        return "".join(str(b.get("text") or "") for b in kept).strip() if plans else text


def taken_out(text: str, lines: list[str]) -> str:
    """What was written so far without these lines, the newest of each: for whoever keeps an answer's words as
    they are written and is told the lines are over."""
    for line in reversed(lines):
        at = text.rfind(line)
        if at >= 0:
            before, after = text[:at].rstrip(), text[at + len(line):].lstrip()
            text = before + ("\n\n" if before else "") + after
    return text


#: The turn being answered here.
CURRENT: contextvars.ContextVar["Live | None"] = contextvars.ContextVar("rouh_plan_lines", default=None)


def blocks(text: str) -> list[dict]:
    """The content to store for an answer written by a program that hands back one text (`Live.blocks`)."""
    live = CURRENT.get()
    return live.blocks(text) if live is not None else [{"type": "text", "text": text}]


# --- read back -----------------------------------------------------------------------------------------


def _words_only(block) -> bool:
    return isinstance(block, dict) and block.get("type") == "text"


def split(content, unmarked: int = 0, ended: bool = False) -> tuple[object, list[str]]:
    """A stored answer without its lines of plan, and those lines in order (`split_at`)."""
    rest, plans = split_at(content, unmarked, ended)
    return rest, [line for _at, line in plans]


def split_at(content, unmarked: int = 0, ended: bool = False) -> tuple[object, list[tuple[int, str]]]:
    """A stored answer without its lines of plan, and those lines in order, each with the place of its block.

    `unmarked` is how many calls an answer had that is one text with no steps in it (module docstring); 0 is an
    answer that is as it says. `ended` says nothing was written after it, so its last words stay. The blocks come
    back in the same number and order, so whatever is matched to them by place still is; one that was only a line
    is left empty."""
    if isinstance(content, str):
        rest, plans = _top(content, unmarked)
        return rest, [(0, line) for line in plans]
    if not isinstance(content, list):
        return content, []
    out, plans = list(content), []
    called = any(isinstance(b, dict) and b.get("type") in _CALLS for b in out)
    texts = [i for i, b in enumerate(out) if _words_only(b)]
    if not called and unmarked and len(texts) == 1:
        i = texts[0]
        rest, plans = _top(str(out[i].get("text") or ""), unmarked)
        out[i] = dict(out[i], text=rest)
        return (out, [(i, line) for line in plans]) if plans else (content, [])
    if ended:
        texts = [i for i in texts if str(out[i].get("text") or "").strip()][:-1]
    for i in texts:
        text, cited = str(out[i].get("text") or ""), out[i].get("citations")
        after = next((b for b in out[i + 1:] if isinstance(b, dict)
                      and b.get("type") not in ("thinking", "redacted_thinking")), None)
        if cited or after is None:
            continue
        before = i and _words_only(out[i - 1]) and out[i - 1].get("citations")
        stepped = after.get("type") in _CALLS or (not called and _words_only(after) and text.endswith("\n\n"))
        if not stepped or before:
            continue
        rest, some = _tail(text)
        if some:
            plans += [(i, line) for line in some]
            out[i] = dict(out[i], text=rest + "\n\n" if rest and _words_only(after) else rest)
    return (out, plans) if plans else (content, [])


def step_of(line: str, plans: list[str], at: int) -> int:
    """Which of an answer's lines of plan, from place `at` on, a call's bar says it ran under
    (`turntrace.plan_of`, kept on the bar as `plan`), or `at` when it names none of them."""
    from .turntrace import plan_of

    for k in range(max(at, 0), len(plans)):
        if line and plan_of(plans[k]) == line:
            return k
    return at


def _top(text: str, calls: int) -> tuple[str, list[str]]:
    """The lines at the very top of an answer with no steps in it: at most as many as it had calls, and never
    its last paragraph."""
    plans = []
    rest = text.lstrip()
    while len(plans) < calls:
        first, gap, more = rest.partition("\n\n")
        if not gap or not more.strip() or not is_plan(first):
            break
        plans.append(first.strip())
        rest = more.lstrip("\n")
    return (rest, plans) if plans else (text, [])
