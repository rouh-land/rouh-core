"""The road a use's question goes by: the owner's Claude plan, their ChatGPT plan through Codex, or a key paid
per use; and what the Models page says of it.

`on_claude_code` says whether a question is asked of Claude Code on the subscription, `reads_on_key`,
`reads_effort` and `plan_reader` how memory's readings are asked, `_plan_said` and its helpers what the page
says beside each use, and `NOT_ON_PLAN` keeps why every other use is not on a plan. One part of
`modeldefaults.py`.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from . import modelstandard as standard
from .config import OPEN_PROVIDERS, model_name
from .modeldefaults_kinds import company
from .modeldefaults_uses import BY_ID, Use
from .modelstandard import ANTHROPIC

if TYPE_CHECKING:        # `modeldefaults_now` reads this file
    from .modeldefaults_now import Now

#: One log for the model choices, whichever of their files a line is written from.
log = logging.getLogger("rouh.modeldefaults")

#: The level memory's readings are asked at, on a plan and on a key alike: read as well as at the model's usual one,
#: in a third of the time (task 182, step 182-42), and never thinking its answer's room away. A model measured to
#: need another is in `config.READS_LEVEL`. Its summaries (layers) are written at the model's own level.
READS_EFFORT = "low"


def reads_effort(model: str) -> str:
    """How deeply `model` thinks over one of memory's readings, or "" for a model that takes no level."""
    from .config import READS_LEVEL

    own = standard.effort(model) if model else ""
    if own in ("", "none"):
        return "" if company(model) == ANTHROPIC else own
    return READS_LEVEL.get(model, READS_EFFORT)


def reads_on_key(use: Use, org_id: str | None) -> bool:
    """Whether the owner chose their paid key over their plan for this one of memory's readings
    (`synapse/reads_road.py`)."""
    if not use.plan_reads:
        return False
    from .synapse import reads_road

    return reads_road.on_key(org_id)


def plan_reader() -> str:
    """The Claude model memory's readings are asked of on a Claude plan: Haiku 5.5, the one measured to need a level
    of its own (`config.READS_LEVEL`). Petar, 28 December 2026: "I saw better results on haiku 5.5 so that should
    be the default model if we have both companies": on 176 real readings two blind judges marked it as good as Luna on items, long files and pictures, and better on
    summaries and dreaming,
    and it quoted every claim right (task 182, step 182-43). Sonnet until then."""
    from .config import READS_LEVEL

    return next((m for m in READS_LEVEL if company(m) == ANTHROPIC), "")


#: What the Models page says beside a use asked of Claude Code on this Rouh only (`claude_code_on_own`).
ON_OWN_PLAN_SAID = ("On this Rouh a Claude model here is asked through Claude Code on your Claude subscription, "
                    "never the per-use API; if the plan cannot answer, it waits rather than paying.")


#: What the Models page says beside a use asked of Claude Code on this Rouh's own Claude plan
#: (`claude_code_on_plan`), while it is.
ON_PLAN_SAID = ("On this Rouh a Claude model here is asked through Claude Code on your own Claude plan, at $0 "
                "per use; if the plan cannot answer, it waits rather than paying.")

#: What either of the two says on a Rouh where Codex on the owner's ChatGPT plan answers when the Claude plan
#: cannot (`codex_plan`, task 182, 20 December 2026), in place of "it waits rather than paying".
CODEX_FALLBACK_SAID = ("if the plan cannot answer, Codex on your ChatGPT plan is asked instead, also $0 per use; "
                       "if neither can, it waits rather than paying.")

#: What the Models page says beside a plan use on a Rouh with no Claude plan, whose owner's Codex is signed in with
#: ChatGPT and who has not turned that off (`codex_plan.instead`, task 182).
ON_CODEX_SAID = ("On this Rouh this is asked through Codex on your own ChatGPT plan, at $0 per use, because Claude "
                 "Code is not signed in on a Claude plan; if Codex cannot answer, it waits rather than paying.")

#: What it says beside memory's reading (`Use.plan_reads`) where Codex is asked first: with no Claude plan, or on a
#: list of the owner's own with OpenAI's model first.
READS_ON_CODEX_SAID = "At $0 per use. Once your ChatGPT plan is {used}% used, it waits."
#: And the same reading on the Claude plan, with the ChatGPT plan after it or alone.
READS_ON_CLAUDE_SAID = "At $0 per use. Once your Claude plan is {used}% used, or has read {most} in a day, it {then}."
#: And where the owner chose their key for it over their plan (`synapse/reads_road.py`).
READS_ON_KEY_SAID = "Paid per use on your key, as you chose, up to ${most} a day. Past that it waits for the next day."

#: What the Models page says beside the same use on a Rouh whose Claude Code is not signed in on a plan.
FREE_WITH_PLAN_SAID = ("Free with a Claude sign-in: sign in with Claude in Connections and this runs on your "
                       "own Claude plan instead of the per-use API.")

#: What it says beside a use that is only ever asked on a plan (`Use.plan_only`), on a Rouh with neither.
PLAN_ONLY_SAID = ("Waits for your own Claude or ChatGPT plan, and never uses a paid API key. Sign in with Claude in "
                  "Connections and it runs there at $0 per use.")

#: Every use that is not asked on a Claude plan, and why (task 182, 20 December 2026, each reason tried again on 28
#: December 2026). Said in the task and kept here so a use added later is weighed the same way; the uses on the plan
#: are marked `claude_code_on_plan` (everybody's) or `claude_code_on_own` (the creator's only).
_A_RUN = "a run of its own: on the subscription where one is signed in, on the owner's key only where nothing else is"
_LIVE = "already on Claude Code"
NOT_ON_PLAN = {
    **{use: _A_RUN for use in ("code_update_run", "code_runs", "codex_runs", "merge_pass", "workers",
                               "nightly_feature_run", "nightly_refactor_run", "case_fix_run", "heartbeat_decide",
                               "chief_try", "present_ideas")},
    **{use: _LIVE for use in ("trial_tester", "trial_matcher", "trial_writer", "trial_discuss", "trial_step_names",
                              "greeting_words", "launch_reader", "chief_draft", "chief_learn", "chief_chat", "chief_judge")},
    "general": "a chat's turn: a chat runs on Claude Code by its own switch, Answered by, on for an administrator "
               "whose Rouh is signed in with Claude",
    "chats": "a chat's turn: a chat runs on Claude Code by its own switch, Answered by, on for an administrator "
             "whose Rouh is signed in with Claude",
    "case_read": "a turn about somebody else's message, held to a few guarded tools of Rouh's own",
    "router_decisions": "OpenAI's own Decisions API, which no plan has",
    "synapse_decisions_api": "OpenAI's own Decisions API, which no plan has",
    "synapse_decision": "OpenAI's decision backend, which no plan has",
    "router_question": "it must answer in a second or two, before a chat's reply; a plan takes five to ten",
    "phone": "live speech on a call: every word has to come at once",
    "page_listen": "it reads a page aloud as the words come, and a plan's answer comes whole, at the end",
    "page_define": "somebody waits beside a selected word: a plan would make two seconds five to ten",
    "askai": "a loop with tools for a guest on a shared page; the owner's own question goes to their chat",
    "comment_pass": "a loop with tools, answering other people's comments",
    "subagent": "a loop with Rouh's own tools, inside an answer somebody waits for",
    "computer_use": "one step after another on a screen somebody watches, many a minute",
    "provider_check_anthropic": "it checks Anthropic's per-use API itself",
    "provider_check_openai": "it checks OpenAI's per-use API itself",
    "key_check_anthropic": "it checks a new API key itself", "key_check_openai": "it checks a new API key itself",
    "key_check_google": "it checks a new API key itself",
    "triage": "no longer used",
    "synapse_answer": "somebody waits for memory's answer, which comes in three seconds; a plan would double it",
    "synapse_recall_first": "on every message, before Rouh's reply starts: a plan would add five to ten seconds",
    "synapse_recall_second": "on every message, when the first reader is slow",
    "double_judge": "it compares two per-use models to choose between them: that is the comparison itself",
}


def on_claude_code(use_id: str, org_id: str | None, model: str, user_id: str = "") -> bool:
    """Whether this use's question, to this model, is asked of Claude Code on the subscription here
    rather than of the per-use API: always for a use marked `claude_code` (Trials); for one marked
    `claude_code_on_plan` on any Rouh whose own Claude Code is signed in on a Claude plan (`claude_plan`),
    for a Claude model, and never for a person who is not one of its administrators (`user_id`, a guest);
    and for one marked `claude_code_on_own` only on the owner's own Rouh (`lean.preset` "creator") and only
    for a Claude model. Never raises: when it cannot be told, the answer is no, which is the per-use API as
    before."""
    use = BY_ID.get(use_id)
    if use is None:
        return False
    if use.claude_code:
        return True
    if company(model) != ANTHROPIC:
        return False
    if use.claude_code_on_plan:
        if reads_on_key(use, org_id):
            return False
        try:
            from . import claude_plan

            if claude_plan.on() is not True:
                return False
            if user_id:
                from . import freechat

                return freechat.may_use_workspace(str(user_id))
            return True
        except Exception:  # noqa: BLE001 - cannot be told: the per-use API, as before
            log.exception("whether %s runs on Claude Code here could not be told", use_id)
            return False
    if not use.claude_code_on_own:
        return False
    try:
        from . import lean

        return lean.preset(org_id) == "creator"
    except Exception:  # noqa: BLE001 - cannot be told: the per-use API, as before
        log.exception("whether %s runs on Claude Code here could not be told", use_id)
        return False


def _plan_said(use: Use, now: "Now", model: str) -> str:
    """What the Models page says beside a use about the Claude plan: that it runs there, that it runs on the
    ChatGPT plan through Codex instead, that it would be free with a Claude sign-in, or, for a use with nothing
    to do with it, its own fallback."""
    from . import plan_state

    if reads_on_key(use, now.org):
        from .synapse import reads_road

        return READS_ON_KEY_SAID.format(most=f"{reads_road.limit(now.org):.2f}")
    if _codex_instead(use, now, model):
        return ON_CODEX_SAID if not use.plan_reads else READS_ON_CODEX_SAID.format(
            used=f"{plan_state.HOLD[plan_state.CODEX]:.0f}")
    if use.plan_reads and on_claude_code(use.id, now.org, model):
        from . import codex_plan
        from .synapse import ai

        return READS_ON_CLAUDE_SAID.format(
            used=f"{plan_state.HOLD[plan_state.CLAUDE]:.0f}", most=ai.PLAN_CALLS_PER_DAY[ai.PLAN_BACKEND],
            then="asks your ChatGPT plan, then waits" if codex_plan.reads_after(use.id, now.org) else "waits")
    if use.claude_code_on_own and on_claude_code(use.id, now.org, model):
        return _with_codex(use, now, ON_OWN_PLAN_SAID)
    if use.claude_code_on_plan:
        if on_claude_code(use.id, now.org, model):
            return _with_codex(use, now, ON_PLAN_SAID)
        try:
            from . import claude_plan

            known = claude_plan.on()
        except Exception:  # noqa: BLE001 - not known: nothing said
            known = None
        if known is False and not use.plan_only:
            return FREE_WITH_PLAN_SAID
    return "" if company(model) in OPEN_PROVIDERS else use.fallback


def _codex_instead(use: Use, now: "Now", model: str) -> bool:
    """Whether this use goes straight to Codex on the owner's ChatGPT plan here (`codex_plan.instead`)."""
    try:
        from . import codex_plan

        return codex_plan.instead(use.id, now.org, model)
    except Exception:  # noqa: BLE001 - not said
        return False


def _codex_model_name(use: Use, now: "Now", model: str) -> str:
    """The model Codex answers this use on, by its name, when it goes straight to Codex here; else ""."""
    if not _codex_instead(use, now, model):
        return ""
    try:
        from . import codex_plan

        return model_name(codex_plan.model_for(model, now.org, use.id)) or "Codex's own model"
    except Exception:  # noqa: BLE001 - not named
        return "Codex's own model"


def _codex_shown(org: str | None) -> dict:
    """The switch under Your Claude and ChatGPT plans: whether this Rouh may ask Codex at all, the owner's choice, and whether
    Codex is signed in with ChatGPT (None: not known yet)."""
    try:
        from . import claude_plan, codex_plan

        may = codex_plan.WHO == "every_owner" or (codex_plan.WHO == "creator" and codex_plan._creator(org))
        return {"may": may, "on": codex_plan.consent(org), "signed_in": codex_plan.on(),
                "claude": claude_plan.on()}
    except Exception:  # noqa: BLE001 - not shown
        return {"may": False, "on": False, "signed_in": None, "claude": None}


def _memory_shown(org: str | None) -> dict:
    """The switch under Your Claude and ChatGPT plans for memory's reading (`synapse/reads_road.shown`)."""
    try:
        from .synapse import reads_road

        return reads_road.shown(org)
    except Exception:  # noqa: BLE001 - not shown
        log.exception("where memory reads could not be shown")
        return {"both": False, "on": "plan"}


def _codex_here(org: str | None) -> bool:
    """Whether Codex on the ChatGPT plan answers here when the Claude plan cannot (`codex_plan.here`)."""
    try:
        from . import codex_plan

        return codex_plan.here(org)
    except Exception:  # noqa: BLE001 - not said
        return False


def _with_codex(use: Use, now: "Now", said: str) -> str:
    """A plan sentence, saying Codex answers when the plan cannot, where it does (`codex_plan.allowed`)."""
    try:
        from . import codex_plan

        if not codex_plan.allowed(use.id, now.org) or codex_plan.on() is not True:
            return said
    except Exception:  # noqa: BLE001 - said as before
        return said
    cut = said.find("if the plan cannot answer")
    return said[:cut] + CODEX_FALLBACK_SAID if cut >= 0 else said


def next_claude_model(first: str) -> str:
    """The Claude model after `first` on the Models page's own list of Anthropic's models
    (`config.ANTHROPIC_CHOICES`), for a use asked of Claude Code (`Use.claude_code`) whose model
    refused: Claude Code asks only Anthropic's, and a subscription use never falls back to the
    per-use API. "" when there is no other."""
    from .config import ANTHROPIC_CHOICES, current_model

    models = [m for m, _ in ANTHROPIC_CHOICES]
    first = current_model(first)
    if first not in models:
        return models[0] if models else ""
    after = models[models.index(first) + 1:] + models[:models.index(first)]
    return after[0] if after else ""
