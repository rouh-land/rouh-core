"""What every use of a model asks at this moment: everything one organisation's models are, read once (`Now`).

`Now` puts the standard, the organisation's own manual set, Auto, the locks, the mode and the keys together,
and answers what a use is on, which model it asks and at which level, and why it cannot ask one. Under it are
the short ways to ask it one thing: `use_pair`, `use_model` and `use_tier`, `use_of` a request's purpose, and
the model a use asks with a key here whatever plan there is (`per_use_model`, `next_on_key`). One part of
`modeldefaults.py`.
"""
from __future__ import annotations

from . import modelstandard as standard
from .config import (DECISIONS_MODELS, OPEN_PROVIDERS, PROVIDER_NAMES, PROVIDERS, config as _config,
                     is_decisions_model, model_name)
from .modeldefaults_kinds import CUSTOM, NONE, Pair, _boxes, _same, box_of, company, is_custom
from .modeldefaults_reading import _layer, _read_choice, _row, _shares_of, org_now
from .modeldefaults_roads import PLAN_ONLY_SAID, _codex_instead, plan_reader, reads_effort, reads_on_key
from .modeldefaults_uses import BY_ID, ITEMS, USES, Use
from .modelstandard import ANTHROPIC, AUTO, BALANCED, BEST, CHEAPER, MODES, OFF, SAVER, SMART, TIERS


class Now:
    """Everything one organisation's models are, read once: the standard, its own
    manual set, whether each box is on Auto, the locks, and which providers it has a
    key for. Never raises.

    A box on Auto (the default): every item in it is what the standard says, except
    a locked one, which keeps its manual value. Auto off: the manual set (`manual`),
    which no standard moves; anything it does not name (a use added since) is the
    standard's.
    """

    def __init__(self, org_id: str | None = None, cfg=None) -> None:
        self.cfg = cfg or _config
        self.org = org_id or org_now()
        self.row = _row(self.org)
        self.doc = standard.current()
        row = self.row
        self.auto_tiers = True if row is None else bool(getattr(row, "auto_tiers", True))
        self.auto_uses = True if row is None else bool(getattr(row, "auto_uses", True))
        undo = (getattr(row, "undo", None) or {}) if row is not None else {}
        self.undo = undo if isinstance(undo, dict) else {}
        self.locked = {str(x) for x in ((getattr(row, "locked", None) or []) if row is not None else [])
                       if x in TIERS or x in BY_ID}
        manual = (getattr(row, "manual", None) or {}) if row is not None else {}
        manual = manual if isinstance(manual, dict) else {}
        self.manual_tiers, self.manual_uses = _layer(manual.get("tiers"), manual.get("uses"), self.doc)
        #: The mode (Best, Balanced or Saver): the organisation's own once it picked one,
        #: else the service's default.
        picked = str(getattr(row, "mode", "") or "") if row is not None else ""
        self.mode = picked if picked in MODES else standard.default_mode(self.doc)
        #: The router's bar set by hand, or None to follow the service's (`bar`).
        try:
            held = manual.get("bar")
            self.manual_bar = None if held is None else min(1.0, max(0.5, float(held)))
        except (TypeError, ValueError):
            self.manual_bar = None
        #: The two sharing choices (Petar, 24 October 2026), each apart from Auto.
        self.share_totals = _shares_of(row, self.org)
        self.compare = False if row is None else bool(getattr(row, "compare", False))
        try:
            self.compare_per_day = max(0, int(getattr(row, "compare_per_day", 1) if row is not None else 1))
        except (TypeError, ValueError):
            self.compare_per_day = 1
        #: Which providers can be asked here, read once (`providerkeys.has`).
        from . import providerkeys

        self.keys = {p: providerkeys.has(p, self.org, self.cfg) for p in PROVIDERS}
        #: The models OpenRouter and your own server offer this organisation (G23): one of theirs
        #: is asked only while it is still on that list.
        self.open_models = {p: {m["id"] for m in providerkeys.models_of(p, self.org, self.cfg)}
                            for p in OPEN_PROVIDERS if self.keys.get(p)}

    @property
    def bar(self) -> float:
        """How sure Balanced's router must be that a message is easy for Cheaper to answer
        it: set by hand under Customise, or the service's."""
        return self.manual_bar if self.manual_bar is not None else standard.bar(self.doc)

    @property
    def auto(self) -> bool:
        """Whether either box is on Auto."""
        return self.auto_tiers or self.auto_uses

    def auto_in(self, box: str) -> bool:
        return self.auto_tiers if box == "tiers" else self.auto_uses

    def _manual(self, item: str) -> bool:
        """Whether this item is answered from the manual set: its box's Auto off, or
        locked."""
        return not self.auto_in(box_of(item)) or item in self.locked

    def own_plan(self) -> bool:
        """Whether this is the owner's own Rouh, where the uses marked `claude_code_on_own` ask Claude
        Code on the subscription (`lean.preset` "creator"). Read once; no when it cannot be told."""
        if not hasattr(self, "_own_plan"):
            try:
                from . import lean

                self._own_plan = lean.preset(self.org) == "creator"
            except Exception:  # noqa: BLE001 - the per-use API, as before
                self._own_plan = False
        return self._own_plan

    def on_plan(self) -> bool:
        """Whether this Rouh's own Claude Code is signed in on a Claude plan, as the worker last said
        (`claude_plan`), where the uses marked `claude_code_on_plan` ask a Claude model there. No when it
        is not known."""
        try:
            from . import claude_plan

            return claude_plan.on() is True
        except Exception:  # noqa: BLE001 - the per-use API, as before
            return False

    def _plan_known(self) -> bool | None:
        """What the worker last said of a Claude plan (`claude_plan.on`): None when not known."""
        try:
            from . import claude_plan

            return claude_plan.on()
        except Exception:  # noqa: BLE001 - not known
            return None

    def can_ask(self, model: str) -> bool:
        """Whether this model's provider has a key here (and, for OpenRouter's and your own
        server's, whether the model is still one it offers)."""
        p = company(model)
        if p in OPEN_PROVIDERS:
            return bool(self.keys.get(p)) and model in self.open_models.get(p, ())
        return bool(self.keys.get(p))

    def tier(self, tier: str) -> list:
        """A tier's models, in order."""
        if self._manual(tier) and tier in self.manual_tiers:
            return list(self.manual_tiers[tier])
        return standard.tier_pick(tier, self.doc)

    def tier_model(self, tier: str) -> str:
        """The first model on a tier's list that can be asked here, else its first."""
        models = self.tier(tier)
        return next((m for m in models if self.can_ask(m)), models[0] if models else NONE)

    def base_choice(self, use_id: str):
        """What a use is on before the mode moves it: a tier, `OFF`, or a Custom list."""
        if self._manual(use_id) and use_id in self.manual_uses:
            return self.manual_uses[use_id]
        return _read_choice(standard.tier_of_use(use_id, self.doc))

    def choice(self, use_id: str):
        """What a use is on: a tier, `OFF`, or a Custom list, with the mode applied. Best
        and Saver put the chats the mode decides on Smart and Cheaper, and Saver puts every
        other use paid per token that is on Smart on Cheaper. A locked use, one on a model
        of its own and one that is off are left as they are."""
        choice = self.base_choice(use_id)
        if use_id in self.locked or is_custom(choice) or choice not in TIERS:
            return choice
        if standard.routed(use_id, self.doc):
            return {BEST: SMART, SAVER: CHEAPER}.get(self.mode, choice)
        if self.mode == SAVER and choice == SMART and not BY_ID[use_id].subscription:
            return CHEAPER
        return choice

    def routed(self, use_id: str) -> bool:
        """Whether each message this use answers has its tier picked by the router
        (`rouh/modelrouter.py`): only in Balanced, only for the chats the service's
        standard routes, and never for a locked use, which keeps its own tier."""
        return (self.mode == BALANCED and use_id not in self.locked
                and standard.routed(use_id, self.doc)
                and not is_custom(self.base_choice(use_id))
                and self.base_choice(use_id) in TIERS)

    def moved(self, use_id: str) -> bool:
        """Whether the mode moved this use off the tier it is set to (Best or Saver)."""
        return self.choice(use_id) != self.base_choice(use_id)

    def kind(self, use_id: str) -> str:
        """The choice with a model of its own named `CUSTOM`, and a routed use `AUTO`:
        what is written down of a call."""
        if self.routed(use_id):
            return AUTO
        choice = self.choice(use_id)
        return CUSTOM if is_custom(choice) else choice

    def candidates(self, use: Use, choice) -> list:
        """The models a use would ask on this choice, first asked first: a tier's list in the
        use's own order for that tier (`modelstandard.use_order`), or its Custom list; only
        those of a provider it can ask."""
        if is_custom(choice):
            models = list(choice)
        elif choice in TIERS and self._manual(choice) and choice in self.manual_tiers:
            # A tier the organisation set by hand is asked in its own order by every use:
            # the standard's order for a use is for the standard's list.
            models = self.tier(choice)
        elif choice in TIERS:
            models = standard.order_by(self.tier(choice), standard.use_order(use.id, choice, self.doc))
        else:
            return []
        return [m for m in models if company(m) in use.providers]

    def first(self, use: Use, models: list) -> str:
        """The model a use asks of these: the first whose provider has a key here, or, for a
        use that signs in by itself (Claude Code, Codex), simply the first."""
        if not use.needs_key:
            # Claude Code and Codex sign in by themselves; a model of your own server is asked only
            # when that server is set up here and still offers it.
            return next((m for m in models if company(m) not in OPEN_PROVIDERS or self.can_ask(m)), NONE)
        if use.claude_code_on_plan and self.on_plan() and not reads_on_key(use, self.org):
            # This Rouh's own Claude Code is on a Claude plan: the first Claude model of its list is asked
            # there, at $0 per use and with no Anthropic key here, ahead of a model paid per use
            # (`on_claude_code`). A list with no Claude model on it (a Custom list) keeps its own order.
            claude = next((m for m in models if company(m) == ANTHROPIC), "")
            if claude:
                return claude
        if use.claude_code_on_own and any(company(m) == ANTHROPIC for m in models) and self.own_plan():
            # On the owner's own Rouh a Claude model is asked of Claude Code, which signs in by itself, so
            # it needs no Anthropic key here (`on_claude_code`).
            return next((m for m in models if company(m) == ANTHROPIC or self.can_ask(m)), NONE)
        return next((m for m in models if self.can_ask(m)), NONE)

    def _fallback(self, use: Use, choice) -> str:
        """For a use tied to a provider with no key here that answers as one plain question
        instead (`Use.fallback_any`): the first model on its tier's list, any provider's,
        that can be asked."""
        if not use.fallback_any:
            return NONE
        tier = choice if choice in TIERS else SMART
        models = standard.order_by(self.tier(tier), standard.use_order(use.id, tier, self.doc))
        if is_custom(choice):
            models = list(choice) + models
        return next((m for m in models if self.can_ask(m)), NONE)

    def model_for(self, use: Use, tier) -> str:
        """The model a use asks on this tier (or Custom list): the first on its list it can
        ask here. Never another provider's in secret: a use tied to one provider asks only
        that provider's (`Use.needs` says why), and its fallback is said on the page."""
        if use.plan_reads and tier in TIERS and self.on_plan() and not reads_on_key(use, self.org):
            return plan_reader() or self.first(use, self.candidates(use, tier))
        return self.first(use, self.candidates(use, tier))

    def tier_pair(self, use_id: str, tier: str) -> Pair:
        """The model and level a use asks on this tier, whatever tier it is set to:
        what the router's pick becomes (`rouh/modelrouter.py`)."""
        use = BY_ID[use_id]
        model = self.model_for(use, tier)
        fallback = False
        if not model:
            model, fallback = self._fallback(use, tier), True
        level = standard.effort(model, self.doc) if model else ""
        if use.plan_reads and level:
            level = reads_effort(model)
        return Pair(model, (use.effort if level and use.effort else level), fallback=fallback and bool(model))

    def pair(self, use_id: str) -> Pair:
        """The model and level a use asks: `OFF` for a use that is off, `NONE` for one with
        nothing on its list it can ask here. A routed use with no message to read asks its
        own tier's: a turn is routed before it asks (`modelrouter`)."""
        choice = self.choice(use_id)
        if choice == OFF:
            return Pair(OFF, "")
        return self.tier_pair(use_id, choice)

    def standard_value(self, item: str, doc: dict | None = None):
        """What the standard (or `doc`) says an item is."""
        doc = doc or self.doc
        if item in TIERS:
            return standard.tier_pick(item, doc)
        return _read_choice(standard.tier_of_use(item, doc))

    def value(self, item: str):
        return self.tier(item) if item in TIERS else self.base_choice(item)

    def manual_value(self, item: str):
        """An item's value in the manual set, or the standard's where it names none."""
        held = self.manual_tiers.get(item) if item in TIERS else self.manual_uses.get(item)
        return held if held is not None else self.standard_value(item)

    def blocked(self, use_id: str) -> str:
        """Why a use cannot ask a model here, or what it does instead, in words for the
        page, or ""."""
        use = BY_ID[use_id]
        choice = self.choice(use_id)
        if choice == OFF:
            return ""
        pair = self.pair(use_id)
        if use_id == "code_adapt" and pair.model not in standard.tier_pick(SMART, self.doc):
            return "Needs a frontier model from the model standard's Smart tier. These changes wait."
        if use.plan_only and self._plan_known() is False and not _codex_instead(use, self, pair.model):
            return PLAN_ONLY_SAID
        if pair.fallback:
            return use.fallback or f"Its provider has no key here, so {model_name(pair.model)} answers instead."
        if not pair.model or pair.model == NONE:
            if _codex_instead(use, self, pair.model):
                # Asked of Codex on the owner's ChatGPT plan instead (`codex_plan.instead`): it runs.
                return ""
            if use.fallback_use and self.choice(use.fallback_use) != OFF and self.pair(use.fallback_use).model:
                return use.fallback
            asked = sorted({company(m) for m in self.candidates(use, choice)}, key=PROVIDERS.index)
            who = " or ".join(PROVIDER_NAMES[p] for p in asked) or "any provider"
            said = (f"No model on its list can be asked here: there is no {who} key, so this does "
                    "not run." + (f" {use.fallback}" if use.fallback else " Add a key in Models, above."))
            if use.claude_code_on_plan and ANTHROPIC in use.providers and self._plan_known() is False:
                said += " Or sign in with Claude in Connections, and it runs on your own Claude plan at no cost per use."
            return said
        if use.decisions and not is_decisions_model(pair.model):
            return (f"{model_name(pair.model)} cannot be asked: OpenAI's Decisions API takes only "
                    + ", ".join(model_name(m) for m in DECISIONS_MODELS) + ", so this does not run.")
        return ""

    def differs(self, box: str | None = None) -> bool:
        """Whether Reset to defaults would change anything in a box (or either): with
        its Auto off, an item not locked that is not what the standard built into this
        Rouh says. With Auto on there is nothing of the person's to reset."""
        base = standard.merged(None)
        return any(not self.auto_in(b) and any(
            _same(self.value(i), self.standard_value(i, base)) is False
            for i in ITEMS if box_of(i) == b and i not in self.locked) for b in _boxes(box))


def use_pair(use_id: str, org_id: str | None = None, cfg=None) -> Pair:
    """The model a use asks, and the level it thinks at: its tier's pick of the
    company it can ask, or its main model, or the model of its own on Custom, at
    the level that comes with the model. `OFF` comes back as the model `OFF`, for
    the one use that may be off. Never raises for a use that exists."""
    return Now(org_id, cfg).pair(use_id)


def use_model(use_id: str, org_id: str | None = None, cfg=None) -> str:
    """Only the model a use asks (`use_pair`)."""
    return use_pair(use_id, org_id, cfg).model


def use_tier(use_id: str, org_id: str | None = None, cfg=None) -> str:
    """What a use is on: a tier, `OFF`, `AUTO`, or `CUSTOM`."""
    return Now(org_id, cfg).kind(use_id)


def use_of(purpose: str, session_id: str = "") -> str:
    """The use a request written down under this purpose was made for, or "".
    A turn is a chat's: Rouh's, a heartbeat's, or every other chat's."""
    if purpose == "turn":
        from . import chatkinds

        return chatkinds.use_for(session_id)
    for use in USES:
        if purpose in use.purposes and purpose != "turn":
            return use.id
    return ""


def per_use_model(use_id: str, org_id: str | None = None) -> str:
    """The first model on a use's list with a key here, whatever plan there is: for a person whose questions may not
    go on the owner's plan (another user of this Rouh)."""
    now, use = Now(org_id), BY_ID[use_id]
    choice = now.choice(use_id)
    return NONE if choice == OFF else next((m for m in now.candidates(use, choice) if now.can_ask(m)), NONE)


def next_on_key(use_id: str, org_id: str | None, model: str) -> str:
    """The model after this one on a use's own list, of another company with a key here, or "": who reads for memory
    while the first company's key cannot (`synapse/ai.py`, `key_failed`)."""
    now, use = Now(org_id), BY_ID[use_id]
    models = now.candidates(use, now.choice(use_id))
    after = models[models.index(model) + 1:] if model in models else []
    return next((m for m in after if company(m) != company(model) and now.can_ask(m)), "")
