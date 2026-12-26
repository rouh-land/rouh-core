"""Suggested replies: the few ways to carry on that an answer offers, as buttons under it.

‹owner›, 20 December 2026: "I kind of like this setup, where the last message has suggestions of where to go
next. You click those buttons and they become disabled so you can't click them again and they get submitted
as my next message so with one tap, the conversation continues ... If it is either or, both get disabled. If
it multiple selection, you can still click the other one too. Consider how to make it obvious for the chat
history this is not part of it, so we don't confuse the context, unless I have clicked it. Also- maybe not
clicked also does carry information."

Since 26 December 2026 this is only for a Rouh, or an owner, without Mini Me. ‹owner›: "all of those need to be unified in 1
feature, the mini me. So we should basically discard that old feature". Where Mini Me is on (`chief_of_staff.in_charge`)
the rule that asks for the block is off, and a block that is written all the same is taken out as ever and becomes
nothing: it is not kept, not drawn, and the model is told nothing of it. Older offers are kept and not drawn either.

So an offer is data, never words of the answer:

- **How the model offers them.** It ends its written answer with one small block (the rule
  `suggested-replies`, from the Rules page): ``<replies mode="one">`` (either/or) or ``mode="many"`` (pick
  several), one reply per line, ``</replies>``. That block never reaches a screen, a voice or the chat's
  record: `Tail` holds it back from the words as they stream and from what is spoken (`brain.run_turn`, the
  one doorway of every chat's turn), and `memory.Memory.add_message` takes it out of the answer it writes
  down and keeps it here instead, against the answer's exchange (`SuggestedReply`). Read back, the model
  sees its answer without it.
- **What a press does.** The press sends the reply's words as the person's next message (`chosen`), marked
  as chosen from the offer. With ``one`` every button of the offer locks at once, with ``many`` only the
  pressed one and the others stay open. Every reply keeps its place either way: the chosen one's mark filled,
  one that can no longer be chosen struck through (‹owner›, 25 December 2026). They stand in the order the
  model wrote them, which the rule asks to be the likeliest first.
- **What not pressing says.** ‹owner›, 20 December 2026: "If you offer me buttons, but I write my own message,
  buttons should stay active for later." So a message of the person's own never closes an offer, and a newer
  answer's offer never closes an older one: every reply stays pressable until it is pressed (or, with
  ``one``, until another of its offer is). The first time they write their own words while an offer is open
  the model is told in one line, written down as a note of Rouh's software before their message, never as
  their words: what was offered, that they wrote their own reply, and that the replies are still there to
  press later (`closed_how` "typed" marks that it was told, so it is told once). A press, now or later, is
  told the same way, with what was left unpressed and, for an older answer's offer, that it was an earlier
  one.
- **The log.** Every offer keeps which reply was chosen, which passed over and when (`state` of each
  option, `closed_how`), which `stats` sums up, so the offers can be made better over time.
"""
from __future__ import annotations

import logging
import re
import time

log = logging.getLogger("rouh.suggested_replies")

#: The two kinds of offer: either/or, and pick as many as you like.
MODES = ("one", "many")
#: Each reply at most this long; a longer one is cut, never dropped. There is no count: an offer has as many
#: replies as the model wrote, one or many (‹owner›, 20 December 2026: "Can be sometimes just one. Or none. Or
#: sometimes more than 4").
LONGEST = 120

#: The block at the end of an answer. Its closing tag may be missing (a reply cut short), and it may be the
#: last thing in a text block followed only by footnote marks or white space.
_BLOCK = re.compile(r"\s*<replies(?:\s+mode\s*=\s*[\"']?(?P<mode>[a-z]+)[\"']?)?\s*>(?P<body>.*?)(?:</replies\s*>|\Z)",
                    re.S | re.I)
_OPEN = "<replies"
_CLOSE = "</replies"
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d{1,2}[.)])\s+")


def is_rule(rule: dict) -> bool:
    """Whether a rule asks for this block."""
    return _OPEN in str(rule.get("text") or "").lower()


def retired() -> bool:
    """Whether Mini Me writes the suggestions here, so none of these are kept or drawn."""
    from . import chief_of_staff

    return chief_of_staff.in_charge()


def _options(body: str) -> list[str]:
    out: list[str] = []
    for line in (body or "").splitlines():
        said = _BULLET.sub("", line).strip().strip('"').strip()
        if not said or said in out:
            continue
        out.append(said[:LONGEST].rstrip())
    return out


def split(text: str) -> tuple[str, dict | None]:
    """The answer's words without the block, and the offer it made: `{"mode", "options"}`, or None.

    Text with no block comes back unchanged. A block with no reply in it is taken out and offers nothing."""
    text = text if isinstance(text, str) else ""
    if _OPEN not in text.lower():
        return text, None
    blocks = list(_BLOCK.finditer(text))
    if not blocks:
        return text, None
    # Every block is taken out, and the last one is the offer: an answer carried on after its first (a merge its
    # chat was asked for, `one/claude_live.py`) may have written another.
    words = _BLOCK.sub("", text).rstrip()
    mode = (blocks[-1].group("mode") or "one").lower()
    options = _options(blocks[-1].group("body"))
    if not options:
        return words, None
    return words, {"mode": mode if mode in MODES else "one", "options": options}


def strip_blocks(content):
    """Anthropic content blocks with the block taken out of their text, and the offer it made (or None)."""
    if not isinstance(content, list):
        if isinstance(content, str):
            return split(content)
        return content, None
    offer = None
    out = []
    for b in content:
        if isinstance(b, dict) and b.get("type") == "text" and _OPEN in str(b.get("text") or "").lower():
            words, made = split(str(b.get("text") or ""))
            offer = made or offer
            b = dict(b, text=words)
            if not words.strip() and not b.get("citations"):
                continue
        out.append(b)
    return out, offer


class Tail:
    """Holds the block back from an answer's words while they stream, and from what is spoken.

    `take` is given each piece as it arrives and hands back what may be shown now: everything before the
    block, held back only while the end of what came so far could still be its first letters, and everything
    after its closing tag. Until 21 December 2026 nothing after the block was shown at all, so what Rouh adds
    under a finished answer ("Not live yet", what was saved to the workspace) never reached the screen of an
    answer that offered replies. `seen` is whether there was a block. `speakable` cuts a sentence the same way."""

    def __init__(self) -> None:
        self.seen = False
        self._inside = False
        self._held = ""
        #: The same for what is spoken, which comes a sentence at a time, behind the words shown.
        self._unsaid = False

    def take(self, piece: str) -> str:
        now = self._held + (piece or "")
        self._held = ""
        out = ""
        while now:
            if self._inside:
                at = now.lower().find(_CLOSE)
                end = now.find(">", at) if at >= 0 else -1
                if end < 0:
                    # Its closing tag may be cut between two pieces: only what could be its start is kept.
                    self._held = now[at:] if at >= 0 else now[-(len(_CLOSE) - 1):]
                    break
                self._inside, now = False, now[end + 1:]
                continue
            at = now.lower().find(_OPEN)
            if at >= 0:
                self.seen = self._inside = True
                out, now = out + now[:at].rstrip(" \t"), now[at + len(_OPEN):]
                continue
            # The end might be the start of the block: wait for the next piece before showing it.
            for k in range(min(len(_OPEN) - 1, len(now)), 0, -1):
                if _OPEN.startswith(now[-k:].lower()):
                    self._held, now = now[-k:], now[:-k]
                    break
            out += now
            break
        return out

    def flush(self) -> str:
        """What was held back at the very end, which was not the block after all."""
        held, self._held = self._held, ""
        return "" if self._inside else held

    def speakable(self, sentence: str) -> str:
        rest, said = sentence or "", ""
        while rest:
            tag = _CLOSE if self._unsaid else _OPEN
            at = rest.lower().find(tag)
            if not self._unsaid:
                said += rest if at < 0 else rest[:at]
            if at < 0:
                break
            end = rest.find(">", at) if self._unsaid else at + len(tag) - 1
            self._unsaid = not self._unsaid
            rest = rest[end + 1:] if end >= 0 else ""
        return said.strip()


# --- kept ------------------------------------------------------------------------------------------------


def _row(r) -> dict:
    return {"id": int(r.id), "root": int(r.root), "mode": r.mode,
            "options": [dict(o) for o in (r.options or [])],
            "open": r.closed_at is None, "closed_how": r.closed_how or ""}


def record(session_id: str, root: int, message_id: int, offer: dict) -> dict | None:
    """Keep an offer an answer made. Older offers of the chat stay open: they are pressable until pressed."""
    from .models import SuggestedReply

    if not offer or not offer.get("options") or not session_id or retired():
        return None
    now = time.time()
    try:
        made = SuggestedReply.objects.create(
            session_id=session_id, root=int(root or message_id), message_id=int(message_id),
            mode=offer.get("mode") if offer.get("mode") in MODES else "one",
            options=[{"text": t, "state": "open"} for t in offer["options"]], created_at=now)
    except Exception:  # noqa: BLE001 - an offer is never worth an answer
        log.exception("the replies offered in %s could not be kept", session_id)
        return None
    return _row(made)


def _close(r, how: str, now: float) -> None:
    for o in r.options or []:
        if o.get("state") == "open":
            o["state"] = "passed" if how == "passed" else "unused"
    r.closed_at = now
    r.closed_how = how
    r.save(update_fields=["options", "closed_at", "closed_how"])


def newest(session_id: str, since: float = 0.0) -> dict | None:
    """The chat's newest open offer, made at `since` or later."""
    from .models import SuggestedReply

    r = (SuggestedReply.objects.filter(session_id=session_id, closed_at__isnull=True, created_at__gte=since)
         .order_by("-id").first())
    return _row(r) if r is not None else None


def of_chat(session_id: str, roots) -> dict[int, dict]:
    """Every offer made in these exchanges of the chat, by exchange, for the transcript read back."""
    from .models import SuggestedReply

    roots = [int(x) for x in roots if x is not None]
    if not roots or retired():
        return {}
    out: dict[int, dict] = {}
    for r in SuggestedReply.objects.filter(session_id=session_id, root__in=roots).exclude(  # bounded: the answers on screen
            closed_how="drafted").order_by("id"):
        out[int(r.root)] = _row(r)
    return out


def _quoted(options: list[dict], states=None) -> str:
    return " | ".join(f'"{o.get("text")}"' for o in options if states is None or o.get("state") in states)


def moved_on(session_id: str, pick: dict | None, text: str, drafted: bool = False) -> tuple[str, list[dict]]:
    """The person said something while offers were open: mark a pressed one, and say so to the model.

    `pick` is `{"offer": id, "option": n}` when they pressed a reply rather than writing their own. Their own
    words close nothing: every open offer stays pressable for later (‹owner›, 20 December 2026), and the model
    is told once per offer that they wrote their own reply instead. Hands back the one line the model is told
    (a note of Rouh's software, never the person's words; "" when there is nothing new to tell), and the
    offers whose state changed, for every tab of the chat.

    `drafted` is that they answered with the message Rouh had drafted for them, under which the newest offer's
    replies stood (`rouh/chief_of_staff.py`): that offer is over, and closes with nothing on the screen.
    """
    from django.db import transaction

    from .models import SuggestedReply

    if retired():
        return "", []
    now = time.time()
    lines: list[str] = []
    changed: list[dict] = []
    want = None
    if isinstance(pick, dict):
        try:
            want = (int(pick.get("offer")), int(pick.get("option")))
        except (TypeError, ValueError):
            want = None
    try:
        with transaction.atomic():
            rows = list(SuggestedReply.objects.select_for_update()
                        .filter(session_id=session_id, closed_at__isnull=True).order_by("id"))
            newest_id = rows[-1].id if rows else None
            hit = None
            if want:
                for r in rows:
                    opts = r.options or []
                    if want[0] == r.id and 0 <= want[1] < len(opts) and opts[want[1]].get("state") == "open" \
                            and opts[want[1]].get("text", "").strip() == (text or "").strip():
                        hit = r
            if hit is not None:
                opts = hit.options or []
                opts[want[1]]["state"] = "chosen"
                opts[want[1]]["at"] = now
                left = [o for o in opts if o.get("state") == "open"]
                if hit.mode == "one" or not left:
                    # Pressed after they had written their own reply past it: said "later" under it.
                    _close(hit, "chosen_later" if hit.closed_how == "typed" else "chosen", now)
                else:
                    hit.save(update_fields=["options"])
                others = _quoted(opts, ("unused", "open", "passed"))
                earlier = " under an earlier answer" if hit.id != newest_id else ""
                lines.append(f"[Rouh's software, not the person: they pressed one of the replies you offered{earlier}, "
                             f'"{opts[want[1]]["text"]}"' + (f"; not pressed: {others}" if others else "")
                             + ". Their message that follows is that reply.]")
                changed.append(_row(hit))
            elif drafted and rows:
                newest_one = rows[-1]
                offered = _quoted([o for o in (newest_one.options or []) if o.get("state") == "open"])
                _close(newest_one, "drafted", now)
                if offered:
                    lines.append(f"[Rouh's software, not the person: you offered the replies {offered}; they answered "
                                 "with the message that follows instead.]")
                changed.append(_row(newest_one))
            else:
                # Their own words: tell the model about each offer it has not yet been told was passed by, and
                # leave every button live.
                for r in rows:
                    if r.closed_how == "typed":
                        continue
                    offered = _quoted([o for o in (r.options or []) if o.get("state") == "open"])
                    r.closed_how = "typed"
                    r.save(update_fields=["closed_how"])
                    if offered:
                        lines.append(f"[Rouh's software, not the person: you offered the replies {offered}; they "
                                     "wrote their own reply instead, which follows. Those replies stay on their "
                                     "screen and they may still press one later.]")
                    changed.append(_row(r))
    except Exception:  # noqa: BLE001 - a message is never held up by its offer
        log.exception("the replies offered in %s could not be marked", session_id)
        return "", []
    return (lines[-1] if lines else ""), changed


def stats(days: int = 30) -> dict:
    """How the offers of the last `days` went: offered, chosen, passed over, left when a newer came, and how
    many offers the person first wrote their own reply past (`typed_over`)."""
    from .models import SuggestedReply

    since = time.time() - days * 86400
    out = {"offers": 0, "chosen": 0, "passed": 0, "unused": 0, "typed_over": 0, "by_mode": {}}
    for r in SuggestedReply.objects.filter(created_at__gte=since):
        out["offers"] += 1
        if r.closed_how in ("typed", "chosen_later"):
            out["typed_over"] += 1
        m = out["by_mode"].setdefault(r.mode, {"offers": 0, "chosen": 0})
        m["offers"] += 1
        for o in r.options or []:
            st = o.get("state")
            if st in ("chosen", "passed", "unused"):
                out[st] += 1
            if st == "chosen":
                m["chosen"] += 1
    return out
