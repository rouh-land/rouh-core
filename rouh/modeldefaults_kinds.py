"""The words a model choice is made of: the names a use may be on, the boxes of the Models page, whose a model
is, and a model with its level.

`Pair` is a model and how deeply it is asked to think, `Refused` a change that was not made, `CUSTOM`,
`NONE` and `CHOICE_NAMES` what a choice may be beside a tier, `BOXES` the two boxes of the page, and
`company` whose a model is. Nothing here reads a row or a key. One part of `modeldefaults.py`.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import EFFORT_NAMES, MODEL_CHOICES, is_choice, model_name, provider_of
from .modelstandard import AUTO, OFF, SMART, TIER_NAMES, TIERS

#: A use on a model of its own rather than a tier's, as the page and a call's record
#: name it. The choice itself is kept as the model's id.
CUSTOM = "custom"

_MODELS = {m for m, _ in MODEL_CHOICES}

#: The model a use asks when no model on its list can be asked here: none. `llm.ask` says so
#: in words (`Cannot`), and the Models page beside the use (`Now.blocked`).
NONE = ""


def _is_model_id(value: str) -> bool:
    return str(value or "").startswith(("claude-", "gpt-", "gemini-", "grok-")) or is_choice(value)

#: What a chat answers on when the router cannot say: Smart (Petar, 23 October 2026: "If it
#: is unsure, slower than its time limit, or fails, the message stays on Smart").
AUTO_FALLBACK = SMART

#: Every choice a use may be on, by name, as the page and the model say it.
CHOICE_NAMES = {**TIER_NAMES, OFF: "Off", AUTO: "Routed", CUSTOM: "Custom"}

#: The two boxes of the Models page, each with its own Auto and Sync: the three tiers,
#: and every use.
BOXES = ("tiers", "uses")
BOX_NAMES = {"tiers": "Models", "uses": "Each use"}


class Refused(ValueError):
    """A change that was not made, with the reason in words a person can read."""


@dataclass(frozen=True)
class Pair:
    """A model, and how deeply it is asked to think. `fallback` is a use that can only ask
    one provider answering with another's model as one plain question, since that provider
    has no key here (`Use.fallback`)."""

    model: str
    effort: str
    fallback: bool = False

    def as_dict(self) -> dict:
        return {"model": self.model, "model_name": model_name(self.model),
                "effort": self.effort, "effort_name": EFFORT_NAMES.get(self.effort, self.effort)}


def box_of(item: str) -> str:
    """The box of the Models page an item is in: a tier's or a use's."""
    return "tiers" if item in TIERS else "uses"


def _boxes(box: str | None) -> tuple:
    """One box by name, or both for none. Refused for anything else."""
    if box in (None, "", "both", "all"):
        return BOXES
    box = str(box).strip().lower()
    box = {"models": "tiers", "tier": "tiers", "use": "uses", "each use": "uses"}.get(box, box)
    if box not in BOXES:
        raise Refused(f"There is no box called {box!r}: it is tiers (Models) or uses (Each use).")
    return (box,)


def company(model: str) -> str:
    """Whose a model is: anthropic, openai, google, xai, openrouter or local."""
    return provider_of(model)


def is_custom(choice) -> bool:
    return isinstance(choice, (list, tuple))


def _same(a, b) -> bool:
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return list(a) == list(b)
    return a == b
