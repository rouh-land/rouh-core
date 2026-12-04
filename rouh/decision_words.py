"""Whether the person's own words decide something, and when they replace an older choice outright.

Petar, 4 December 2026, after a side chat of a task answered "On the rented server (the Hetzner AX102 ...)"
twenty minutes after he had said in another chat "we are ordering the ax42, not the ax102": the task's
files still said AX102, nothing marked them replaced, and the side chat then read "we are not getting the
ax102" as the choice being reopened. Six fixes followed; this module is the part of them that reads words,
in code and with no model, so it is the same every time and costs nothing:

- **`outright`**: the person names the old choice and says it is not the one - "the ax42, not the ax102",
  "we are not getting the ax102", "X instead of Y", "X rather than Y". Only this replaces an older claim at
  once (`rouh/synapse/said.py`); everything else waits for the night of dreaming, with its Undo.
- **`decides`**: a decision or a correction in a broader sense ("let's go with the ax42", "we're ordering
  the ax42", "make it Tuesday"), which a task's record should then hold (`rouh/task_decisions.py`).
- **Never a question or a maybe.** A sentence that ends with a question mark, starts the way a question
  does, or hedges ("maybe", "do you think", "should we", "what if") decides nothing, so "do you think we can
  use ax42?" is not a decision.

Words are matched sentence by sentence, so a hedge in one sentence does not stop a plain decision in the
next, and a question beside a decision does not hide it.
"""
from __future__ import annotations

import re

#: A sentence that only wonders, asks or weighs: never a decision.
HEDGE = re.compile(
    r"\b(maybe|perhaps|possibly|probably|might|could we|can we|should we|shall we|would it|could it|"
    r"do you think|don't you think|what if|wondering|i wonder|i guess|not sure|unsure|considering|"
    r"thinking about|thinking of|any idea|what about|how about|is it|are we|would you|could you|"
    r"in case|if we|whether)\b", re.I)
#: How a question starts, when the person leaves the question mark off (spoken words often do).
ASKS = re.compile(r"^\s*(do|does|did|can|could|should|would|will|is|are|was|were|what|which|how|why|when|where|"
                  r"who|whom|whose|shall|may)\b", re.I)
#: A thing chosen: a word or two, a model name, a number with letters ("ax42", "the 15th", "Option B").
THING = r"(?:the |a |an |our |my )?([a-z0-9][\w.+/-]*(?: [a-z0-9][\w.+/-]*){0,2})"
#: The verbs of a choice the person says they are not making ("we are not getting the ax102").
CHOOSING = (r"(?:getting|doing|ordering|buying|using|going with|renting|taking|booking|picking|choosing|"
            r"keeping|signing|hiring|paying for|building|running)")
_NOT_Y = re.compile(r"\b" + THING + r",? (?:and )?not (?:the |a |an |our |my )?([a-z0-9][\w.+/-]*(?: [a-z0-9][\w.+/-]*){0,1})"
                    r"(?=[\s.,;!:)]|$)", re.I)
_INSTEAD = re.compile(r"\b" + THING + r",? (?:instead of|rather than) (?:the |a |an |our |my )?"
                      r"([a-z0-9][\w.+/-]*(?: [a-z0-9][\w.+/-]*){0,1})", re.I)
_NOT_DOING = re.compile(r"\b(?:we(?:'re| are)?|i(?:'m| am)?|we will|we'll|i will|i'll)\s+(?:definitely |really )?"
                        r"(?:not|never|no longer)\s+" + CHOOSING + r"\s+(?:the |a |an |our |my )?"
                        r"([a-z0-9][\w.+/-]*(?: [a-z0-9][\w.+/-]*){0,1})", re.I)
_DONT = re.compile(r"\b(?:don't|do not|we don't|stop|no more)\s+(?:get|order|buy|use|rent|take|book|pick|choose|"
                   r"keep|go with|build|run)\s+(?:the |a |an |our |my )?([a-z0-9][\w.+/-]*(?: [a-z0-9][\w.+/-]*){0,1})",
                   re.I)
#: Broader words of a decision or a correction (`decides`).
_DECIDES = re.compile(
    r"\b(let's go with|lets go with|go with|we(?:'re| are) (?:ordering|getting|buying|renting|going with|using|"
    r"taking|booking|picking|choosing|doing|keeping|hiring|building)|we(?:'ll| will) (?:go with|use|take|order|get|"
    r"buy|rent|book|do|keep)|i(?:'ve| have)? decided|we(?:'ve| have)? decided|decided|decision is|final answer|"
    r"the answer is|change it to|switch (?:it )?to|cancel the|we're done with|that's wrong|that is wrong|"
    r"actually,? (?:it's|it is|we)|correction:|no,? (?:it's|it is|we're|we are|the))\b",
    re.I)
#: Words that are not a thing chosen, however a pattern caught them.
_NOT_A_THING = {"it", "that", "this", "them", "those", "these", "one", "ones", "now", "yet", "really", "sure",
                "only", "just", "so", "too", "even", "me", "you", "him", "her", "us", "there", "here", "all",
                "anything", "something", "nothing", "everything", "much", "many", "more", "less", "again",
                "true", "the case", "ready", "done", "needed", "necessary", "important", "possible", "allowed",
                "working", "going", "happening", "a problem", "an issue", "bad", "good", "right", "wrong", "enough"}


def sentences(text: str) -> list[str]:
    """The text in sentences, a question mark kept with its sentence."""
    out = []
    for part in re.split(r"(?<=[.!?\n])\s+|\n+", str(text or "")):
        part = " ".join(part.split())
        if part:
            out.append(part)
    return out


def wonders(sentence: str) -> bool:
    """Whether a sentence asks or hedges rather than says."""
    s = sentence.strip()
    return s.endswith("?") or bool(ASKS.match(s)) or bool(HEDGE.search(s))


def _thing(value: str) -> str:
    v = " ".join(str(value or "").lower().strip(" .,;:!\"'()").split())
    for lead in ("the ", "a ", "an ", "our ", "my "):
        if v.startswith(lead):
            v = v[len(lead):]
    return "" if not v or v in _NOT_A_THING or len(v) < 2 else v


def _last_words(value: str, most: int = 2) -> str:
    """The chosen thing is the end of what came before "not": "we are ordering the ax42" is "ax42"."""
    words = _thing(value).split()
    # A verb or a pronoun in front is not part of the thing.
    while words and words[0] in ("we", "i", "are", "is", "am", "ordering", "getting", "using", "buying",
                                 "renting", "taking", "it's", "its", "go", "with", "order", "get", "use", "it",
                                 "that", "this", "so", "and", "but", "yes", "ok", "okay", "no"):
        words = words[1:]
    words = words[-most:]
    while words and words[0] in ("the", "a", "an", "our", "my", "is", "are", "was", "be"):
        words = words[1:]
    return " ".join(words)


def outright(text: str) -> list[dict]:
    """Every old choice the person's words replace outright: [{"new": "ax42", "old": "ax102", "said": sentence}].
    "new" is "" when they only say what they are not doing ("we are not getting the ax102")."""
    out = []
    for sentence in sentences(text):
        if wonders(sentence):
            continue
        found = []
        for m in _NOT_Y.finditer(sentence):
            new, old = _last_words(m.group(1)), _thing(m.group(2))
            # "not the ax102" only after a thing that is a choice; "it's not ready" is no replacement.
            if new and old and new != old:
                found.append((new, old))
        for m in _INSTEAD.finditer(sentence):
            new, old = _last_words(m.group(1)), _thing(m.group(2))
            if new and old and new != old:
                found.append((new, old))
        for pattern in (_NOT_DOING, _DONT):
            for m in pattern.finditer(sentence):
                old = _thing(m.group(1))
                if old:
                    found.append(("", old))
        seen = set()
        for new, old in found:
            if old in seen:
                continue
            seen.add(old)
            out.append({"new": new, "old": old, "said": sentence})
    return out


def decides(text: str) -> bool:
    """Whether the person's words decide or correct something (a sentence that says, never one that asks)."""
    for sentence in sentences(text):
        if wonders(sentence):
            continue
        if _DECIDES.search(sentence) or outright(sentence):
            return True
    return False


def quote(text: str, most: int = 300) -> str:
    """The person's words that decide, as they said them, for a record: the deciding sentences, else the whole."""
    picked = [s for s in sentences(text) if not wonders(s) and (_DECIDES.search(s) or outright(s))]
    said = " ".join(picked) if picked else " ".join(str(text or "").split())
    return said if len(said) <= most else said[:most - 3].rstrip() + "..."


def specific(thing: str) -> bool:
    """A thing named precisely enough to find it in any task's words: a model or code with a digit in it, or
    two words or more ("ax102", "option b", "hetzner cloud"). A single plain word ("car") is not."""
    t = _thing(thing)
    return bool(t) and (any(ch.isdigit() for ch in t) or " " in t)


def mentions(text: str, thing: str) -> bool:
    """Whether some words name the thing, whole, in any case ("AX102" names "ax102"; "ax1020" does not)."""
    t = _thing(thing)
    if not t:
        return False
    return re.search(r"(?<![\w])" + re.escape(t).replace(r"\ ", r"[\s-]+") + r"(?![\w])", str(text or ""), re.I) is not None
