"""Where a guest's quick change ends and a larger one begins, decided by Rouh's code and never by a model.

Petar, 11 December 2026 (task 182): "where do we draw the boundary of small and large fix? and how do we enforce it?"
A person a page is shared with (a guest, or a visitor with a public link that may change it) asks in the page's shared
room (`rouh/rooms.py`), and their own turn may change the page with `edit_page` (`rouh/page_in_chat.py`). That turn
runs on the paid API of the page's owner, so it is held to hard limits here, checked in code before anything is sent
and before any change is written:

- **One page.** The turn reaches only the page it was asked on (`senders.Grant`), as before.
- **A few edits.** At most `edits` find-and-replace pairs in the whole request.
- **Small pieces.** Each text found or put in at most `span` characters, and all of them together at most `diff`.
- **Two misses.** After `retries` changes that could not be made, the turn stops trying.
- **A ceiling on the price.** Before the turn is sent, its tokens are counted (`rouh/tokencount.py`, no network) and
  priced at the model's rates with the prompt cache as it will be (`estimate`); a request estimated over
  `request_usd` is not sent at all. To keep quick changes under it, a message about a selected passage or a picked
  part of the page is sent only that section of the page, not all of it (`section_of`), and a plain copy edit on such
  a section goes to the Cheaper tier's model (`copy_edit`).

Anything past a limit is refused by the tool (or before the call) and becomes a larger request automatically
(`rouh/guest_requests.py`): it runs as a boxed job on the guest's own Claude subscription, on the paid API if their
share allows it, or waits for the owner's approval of that very request.

The limits are the owner's settings (`UserSetting` "guest_limits"), with the defaults below, shown and changed on the
stats screen beside each guest's monthly cap (`rouh/usage_drill.py`).
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass

log = logging.getLogger("rouh.guest_limits")

SETTING = "guest_limits"

#: The defaults, and the range each may be set in. Picked on task 61's real site page (613 KB): a typical copy fix -
#: a sentence, a price, a heading, a button's words - is one to three pairs of under 600 characters, and costs about
#: $0.03 to $0.08 on a section with the Cheaper model, and $0.10 to $0.20 on the whole page once it is cached.
DEFAULTS = {
    #: Find-and-replace pairs in the whole request.
    "edits": 4,
    #: Characters in one text found or one text put in.
    "span": 1500,
    #: Characters changed in all, the larger of each pair's two sides added up.
    "diff": 4000,
    #: Changes that could not be made before the request is handed on as a larger one.
    "retries": 2,
    #: Dollars a request is estimated to cost before it is sent.
    "request_usd": 0.25,
    #: Characters of the page's source sent around a selected passage or a picked part.
    "section": 8000,
}
RANGES = {"edits": (1, 20), "span": (100, 20_000), "diff": (200, 60_000), "retries": (0, 5),
          "request_usd": (0.01, 5.0), "section": (1000, 60_000)}
#: The words of each limit, as the stats screen names it.
NAMES = {"edits": "Edits in one request", "span": "Characters in one edit", "diff": "Characters changed in all",
         "retries": "Misses before it is handed on", "request_usd": "Most a quick change may cost",
         "section": "Page sent around a selection"}

#: Tokens an answer is taken to need when its price is estimated, and how many model calls a change takes (one that
#: calls edit_page, one after its result).
ANSWER_TOKENS = 900
CALLS_FOR_A_CHANGE = 2
#: A copy edit, for the Cheaper model: about a selection, short, and in the words of a change to its text.
COPY_MOST = 400
_COPY = re.compile(r"\b(change|replace|rename|fix|correct|reword|rewrite|rephrase|typo|spell|update|make it|"
                   r"should say|should read|instead of|to say|capitali[sz]e|remove the word|add the word|"
                   r"shorten|swap)\b", re.I)
#: Words that ask for more than a copy edit, which keep the turn on the chat's own model.
_NOT_COPY = re.compile(r"\b(redesign|layout|section|page|pages|script|javascript|css|style|colou?r|animation|"
                       r"table|chart|image|picture|form|new|add a|whole|every|all of|restructure|translate)\b", re.I)


def settings(owner_id: str, org_id: str) -> dict:
    """The limits the owner set, each one filled in from the defaults."""
    from .models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(owner_id), org_id=str(org_id or ""), name=SETTING)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        held = {}
    out = dict(DEFAULTS)
    if isinstance(held, dict):
        for key, (lo, hi) in RANGES.items():
            try:
                if key in held:
                    out[key] = type(DEFAULTS[key])(min(hi, max(lo, float(held[key]))))
            except (TypeError, ValueError):
                continue
    return out


def put(owner_id: str, org_id: str, changes: dict) -> dict:
    """Change some of the limits. A value out of its range is refused with the range."""
    from django.db import transaction

    from .models import UserSetting

    held = settings(owner_id, org_id)
    for key, value in (changes or {}).items():
        if key not in RANGES:
            raise ValueError(f"There is no limit called {key}.")
        lo, hi = RANGES[key]
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{NAMES[key]} must be a number.") from None
        if not lo <= number <= hi:
            raise ValueError(f"{NAMES[key]} is between {lo:g} and {hi:g}.")
        held[key] = round(number, 2) if isinstance(DEFAULTS[key], float) else int(number)
    with transaction.atomic():
        UserSetting.objects.bulk_create(
            [UserSetting(user_id=str(owner_id), org_id=str(org_id or ""), name=SETTING,
                         value=json.dumps(held), updated_at=time.time())],
            update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
    return held


# --- the edits of one request -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Over:
    """A limit a request went past: which, and the sentence that says so."""

    limit: str
    words: str


def check_edits(edits, limits: dict, tried: dict) -> Over | None:
    """Whether these edits, after what this request already changed (`tried`), stay a quick change."""
    pairs = [e for e in edits if isinstance(e, dict)] if isinstance(edits, list) else []
    made = int(tried.get("pairs") or 0)
    if made + len(pairs) > limits["edits"]:
        return Over("edits", f"it needs more than {limits['edits']} edits")
    changed = int(tried.get("chars") or 0)
    for e in pairs:
        find, new = str(e.get("find") or ""), str(e.get("replace") or "")
        longest = max(len(find), len(new))
        if longest > limits["span"]:
            return Over("span", f"one edit changes {longest:,} characters, more than {limits['span']:,}")
        changed += longest
    if changed > limits["diff"]:
        return Over("diff", f"it changes {changed:,} characters in all, more than {limits['diff']:,}")
    return None


def note_made(edits, tried: dict) -> None:
    """Count edits that were made, against the request's limits."""
    pairs = [e for e in edits if isinstance(e, dict)] if isinstance(edits, list) else []
    tried["pairs"] = int(tried.get("pairs") or 0) + len(pairs)
    tried["chars"] = int(tried.get("chars") or 0) + sum(
        max(len(str(e.get("find") or "")), len(str(e.get("replace") or ""))) for e in pairs)


# --- what a quick change is sent --------------------------------------------------------------------------------


def copy_edit(question: str, quote: str, picked: str) -> bool:
    """Whether a message reads as a plain copy edit on a selected passage: the Cheaper model's work."""
    words = " ".join(str(question or "").split())
    if not words or len(words) > COPY_MOST or not (quote or picked):
        return False
    return bool(_COPY.search(words)) and not _NOT_COPY.search(words)


def section_of(source: str, quote: str, picked: str, most: int) -> tuple[str, int]:
    """The part of a page's source a message about a passage is about: (the piece, where it starts), or ("", -1)."""
    if picked and picked in source:
        at = source.find(picked)
        return _around(source, at, len(picked), most)
    words = " ".join(str(quote or "").split())
    if not words:
        return "", -1
    for probe in (words, " ".join(words.split()[:6]), " ".join(words.split()[:3])):
        if len(probe) >= 4 and probe in source:
            at = source.find(probe)
            return _around(source, at, len(probe), most)
    # Markup between the words: the first word that is long enough to be found once.
    for word in sorted(set(words.split()), key=len, reverse=True):
        if len(word) >= 6 and source.count(word) == 1:
            return _around(source, source.find(word), len(word), most)
    return "", -1


def _around(source: str, at: int, length: int, most: int) -> tuple[str, int]:
    pad = max(0, (most - length) // 2)
    lo = max(0, at - pad)
    hi = min(len(source), at + length + pad)
    # Start and end on a tag's edge where one is near, so the piece reads as markup.
    lt = source.rfind("<", lo, at)
    lo = lt if lt >= 0 and at - lt < pad else lo
    gt = source.find(">", at + length, hi)
    end = source.rfind(">", at + length, hi)
    hi = end + 1 if end > 0 else (gt + 1 if gt > 0 else hi)
    return source[lo:hi], lo


def outline_of(source: str, most: int = 60) -> str:
    """The page's headings, in order, so a turn sent one section still knows where it is."""
    from . import reading

    out = []
    for m in re.finditer(r"<h([1-4])\b[^>]*>(.*?)</h\1\s*>", source, re.I | re.S):
        text = " ".join(reading.html_text(m.group(2)).split())[:120]
        if text:
            out.append(("  " * (int(m.group(1)) - 1)) + "- " + text)
        if len(out) >= most:
            break
    return "\n".join(out)


# --- the price, before it is sent ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Estimate:
    tokens: int
    usd: float
    cached: bool
    model: str

    def words(self) -> str:
        return f"about {self.tokens:,} tokens, ${self.usd:.2f}"


def estimate(model: str, system_text: str, messages, *, cached: bool, calls: int = CALLS_FOR_A_CHANGE,
             tools_tokens: int = 1500) -> Estimate:
    """What a guest's turn will cost, counted on what is sent and priced at the model's rates.

    `cached` is whether the page and rules were sent within the hour, so the first call reads them back from the
    prompt cache rather than writing them. Every call after the first reads the whole of what came before from the
    cache, and adds an answer."""
    from . import costs, tokencount

    system_tokens = int(tokencount.text(system_text)) + tools_tokens
    try:
        conv_tokens = int(tokencount.messages(messages))
    except Exception:  # noqa: BLE001 - a count that fails is a count of the words
        conv_tokens = int(tokencount.text(json.dumps(messages, ensure_ascii=False, default=str)))
    rates = costs.rates_of(model) or {"in": 5.0, "out": 25.0, "cache_read": 0.5, "cache_write_1h": 10.0}
    per = 1_000_000.0
    first_in = (system_tokens * (rates["cache_read"] if cached else rates["cache_write_1h"])
                + conv_tokens * rates["cache_write_1h"]) / per
    later_in = (system_tokens + conv_tokens) * rates["cache_read"] / per
    answers = ANSWER_TOKENS * rates["out"] / per
    usd = first_in + max(0, calls - 1) * (later_in + ANSWER_TOKENS * rates["cache_write_1h"] / per) + calls * answers
    return Estimate(tokens=system_tokens + conv_tokens, usd=round(usd, 4), cached=cached, model=model)
