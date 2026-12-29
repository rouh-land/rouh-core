"""The person's own wording of a step: typed over by them, or rewritten by Rouh as they ask.

`reword` keeps what they typed, and `revise` asks the model for the step
rewritten and saves nothing.

`goals` imports this module at its bottom, so callers keep reaching what they
use as `goals.<name>`.
"""
from __future__ import annotations

import asyncio
import json
import re


# --- the person's own wording -----------------------------------------------------
#
# Petar, 27 September 2026, looking at a plan Rouh had just written: "I should
# be able to have an extra option to correct what it says there and to steer it
# in my direction before submitting it be done." So a step can be changed before
# it is started - typed over on the page, or rewritten by Rouh from what he says
# he wants different - as many times as he likes, and what is started is what
# he ended with. Nothing is saved until he saves it or starts it.
#
# And the same day (fr_14155d5f5e95), of a step waiting on him that asked the
# wrong thing: "I should be able to change stuff if something I see is wrong".
# So what a step asks of him - its kind, the words, a decision's options - and
# what has to be true for it to be complete are his to change too, on any step
# not yet complete, and what he wrote is what the step asks from then on.

#: The parts of a step the person can reword, as the page sends them.
WORDING = ("title", "kind", "ask", "options", "outcome", "how", "challenge", "solution")


def read_wording(said) -> dict:
    """A step's wording as the page sent it, trimmed the way a step keeps it.

    Only what was sent is kept: a page from before a part was there to change
    leaves it as it is."""
    said = said if isinstance(said, dict) else {}
    out = {"title": _one_line(said.get("title"), 160)}
    for key in ("how", "challenge", "solution", "outcome"):
        if key in said:
            out[key] = _words(said.get(key))
    if "kind" in said:
        out["kind"] = _kind(said.get("kind"))
    if "ask" in said:
        out["ask"] = _words(said.get("ask"), 400)
    if "options" in said:
        out["options"] = _options(said.get("options"))
    if not out["title"]:
        raise Refused("A step needs a title.")
    return out


def reword(step, wording: dict) -> None:
    """Keep the person's wording on the step."""
    change_step(step, by_person=True, **read_wording(wording))


REVISE_SYSTEM = (
    "You rewrite one step of a plan the way the person asks. The plan is for one "
    "of their goals, and you wrote the step yourself; they want it changed before "
    "it is done. Change what they ask for, keep what they did not mention, write "
    "plainly and briefly in the same voice, and never use the em dash. Answer with "
    "one JSON object and nothing else: {\"title\": ..., \"kind\": ..., \"ask\": ..., "
    "\"options\": [...], \"outcome\": ..., \"how\": ..., \"challenge\": ..., "
    "\"solution\": ...}, where kind is what the step asks of the person - action "
    "(something only they can do), decision (something they choose), or empty when it "
    "asks nothing of them, never a look over Rouh's work - ask is that in a line, "
    "starting with the verb, options are "
    "what a decision chooses between, outcome is what has to be true for the step to "
    "be complete, how is what will be done and how, challenge is the hard part and "
    "solution is what to do about it. Any but title may be empty.")

REVISE_TIMEOUT = 60.0


def revise_text(v: dict, step: dict, wording: dict, ask: str) -> str:
    """What the model is asked: the goal, its plan, the step as it stands, the ask."""
    return (f"{detail_for_model(v)}\n\n"
            f"The step to change is {step['n']}. As it stands now, with any changes "
            f"the person has typed:\n{json.dumps(wording, ensure_ascii=False, indent=1)}\n\n"
            f"What the person wants changed, in their words:\n{ask}")


def read_revision(said: str) -> dict | None:
    """The JSON object out of what the model wrote, or None."""
    found = re.search(r"\{.*\}", said or "", re.S)
    if not found:
        return None
    try:
        body = json.loads(found.group(0))
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    try:
        return read_wording(body)
    except Refused:
        return None


async def revise(v: dict, step: dict, wording: dict, ask: str, *, who=None) -> dict:
    """The step rewritten the way the person asked, by the model the Models page
    has for it, whichever company's (`rouh/llm.py`). Saves nothing.

    Raises Refused, in words to say back, when there is no answer to show.
    """
    from . import llm

    wording = read_wording(wording)
    ask = _words(ask, 2000)
    if not ask:
        raise Refused("Say what to change first.")
    try:
        got = await llm.ask("goal_revise", system=REVISE_SYSTEM,
                            messages=[{"role": "user", "content": revise_text(v, step, wording, ask)}],
                            max_tokens=2000, who=who, purpose="goal_step_revise",
                            subject=str(step.get("id") or ""), timeout=REVISE_TIMEOUT)
    except llm.Cannot as exc:
        raise Refused(f"Rouh cannot be asked here ({exc}). Change the words yourself.") from None
    except asyncio.CancelledError:
        raise
    except Exception as exc:                      # noqa: BLE001 - said back instead
        log.warning("a goal step could not be rewritten: %s", exc)
        raise Refused("Rouh could not rewrite it just now. Try again, or change the "
                      "words yourself.") from exc
    out = read_revision(got.text)
    if out is None:
        raise Refused("Rouh's answer could not be read. Try again, or change the words "
                      "yourself.")
    return out


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `goals` and its modules load in either order.
from .goals import Refused, _one_line, _words, log  # noqa: E402
from .goals_steps import _kind, _options, change_step  # noqa: E402
from .goals_words import detail_for_model  # noqa: E402
