"""When Claude Code cannot answer on the owner's Claude plan, Codex on that owner's own ChatGPT plan answers instead.

Petar, 20 December 2026 (task 182, after step 182-40): "Yes, add the Codex fallback on my Rouh.", then the same day,
widening it: "I meant start codex jobs for everyone, whenever claude code is not available with subscription." He
decided this knowing step 182-40's open question: OpenAI's sign-in terms restrict keeping ChatGPT credentials on
remote or managed servers, which rouh.land's hosted Rouhs are.

So on every Rouh, a use moved onto the subscription (`Use.claude_code_on_plan`, step 182-39) whose question cannot be
asked of Claude Code on the owner's Claude plan goes once to Codex on the owner's own ChatGPT sign-in (``codex exec``
in that Rouh's own worker, `one/codex_ask.py`), on an OpenAI model of the same tier (`model_for`):

- when Claude Code is not signed in on a Claude plan there at all (`instead`),
- for memory's reading (`Use.plan_reads`), also when the Claude plan has no more room for it that day
  (`reads_after`), and
- when Claude Code answers that the plan's limit or a rate limit was hit, or that it is not signed in (`plan_out`).

The conditions kept from the Sign in with ChatGPT terms (step 182-40):

- the owner's own consent: the switch on the Models page, under Your Claude and ChatGPT plans (`consent`, kept in
  `ModelDefaults.codex_fallback`), which reads on once they sign Codex in with ChatGPT until they turn it off;
- only that owner's own sign-in, the one their own Rouh's worker holds: plans are never pooled, and nothing is
  ever asked of another Rouh's plan;
- a guest's or another user's question never goes on the owner's plan: only the Rouh's own people, as for the
  Claude plan (`freechat.may_use_workspace`), and never the uses that answer other people (`NOT_ON_PLAN`).

The creator-only uses (`Use.claude_code_on_own`: memory's judge, its held-out test, reviewing pull requests) fall to
Codex only on the creator's Rouh, where they run at all. Never the per-use API from this road (Codex signed in with
an API key is refused by the one program, and when Codex cannot answer the call fails quietly). With neither plan
there, a Rouh does what it did before. `WHO` is the one switch for all of it.

Every call is written into the cost log at $0 (`llmlog.plan_call`, route "codex"): endpoint `codex`, provider
openai, `usage["plan"]` "codex", so the stats screen's split by route says "On your ChatGPT plan, through Codex"
beside "On your Claude plan, through Claude Code" (`usage_drill.ROUTE_NAMES`).
"""
from __future__ import annotations

import asyncio
import logging
import re
import threading
import time

from . import plan_state

log = logging.getLogger("rouh.codex_plan")

#: Who gets the road. "every_owner": every Rouh, on its own owner's ChatGPT sign-in, with their consent (Petar,
#: 20 December 2026). "creator": only the creator's Rouh. "off": nobody.
WHO = "every_owner"

#: Claude Code's own words when the plan cannot answer: its limit, a rate limit, or no sign-in
#: (`one/claude_ask.py` hands them back as "Claude Code could not answer: ...").
PLAN_OUT = re.compile(
    r"usage limit|hit your limit|limit reached|limit will reset|resets? (at|in)\b|rate[ _-]?limit|\b429\b|"
    r"weekly limit|5-hour limit|out of (extra )?usage|"
    r"not logged in|please run /login|/login\b|invalid api key|oauth token|token (has )?expired|"
    r"authentication|unauthori[sz]ed|\b401\b|not signed in|credit balance",
    re.IGNORECASE)

#: How long the worker's word on Codex's sign-in holds, in seconds.
FRESH = 120.0
_LOCK = threading.Lock()
#: [when last asked (monotonic), signed in with ChatGPT: True, False or None (not known yet)]
_STATE: list = [0.0, None]


def plan_out(reason: str) -> bool:
    """Whether Claude Code failed because the plan cannot answer now: its limit or a rate limit, or no sign-in."""
    return bool(PLAN_OUT.search(str(reason or "")))


def on() -> bool | None:
    """Whether this Rouh's own Codex is signed in with ChatGPT (not an API key), as the worker last said; None
    before it ever has (`plan_state` keeps the answer over a restart). Never waits."""
    with _LOCK:
        known = _STATE[1]
    return known if known is not None else plan_state.last("codex_plan")


def put(value: bool | None) -> None:
    with _LOCK:
        if value is not _STATE[1]:
            log.info("this Rouh's Codex on a ChatGPT plan: %s", value)
        _STATE[:] = [time.monotonic(), value]
    plan_state.keep("codex_plan", value)


async def know(force: bool = False) -> bool | None:
    """Asks the worker whether Codex is signed in with ChatGPT, at most once every `FRESH` seconds. Never raises."""
    if WHO == "off":
        return False
    with _LOCK:
        fresh = _STATE[0] and time.monotonic() - _STATE[0] < FRESH
    known = on()
    if fresh and not force:
        return known
    from .one_client import OneClient

    try:
        s = await OneClient(timeout=15).ask("codex_signin", do="status")
    except Exception as exc:  # noqa: BLE001 - not reachable: the last answer stands
        with _LOCK:
            _STATE[0] = time.monotonic()
        log.debug("whether Codex is signed in could not be asked: %s", exc)
        return known
    s = s if isinstance(s, dict) else {}
    value = bool(s.get("signed_in")) and s.get("method") == "chatgpt"
    put(value)
    return value


def consent(org_id: str | None) -> bool:
    """The owner's own choice on the Models page: on until they turn it off (it only does anything once Codex is
    signed in with ChatGPT, which is theirs to do). Never raises: no, when it cannot be read."""
    try:
        from .models import ModelDefaults

        row = ModelDefaults.objects.filter(org_id=str(org_id or "")).only("codex_fallback").first()
        held = None if row is None else row.codex_fallback
        return True if held is None else bool(held)
    except Exception:  # noqa: BLE001 - cannot be read: not asked
        log.exception("the Codex consent of %s could not be read", org_id)
        return False


def _creator(org_id: str | None) -> bool:
    try:
        from . import lean

        return lean.preset(org_id or None) == "creator"
    except Exception:  # noqa: BLE001 - not the creator's
        return False


def here(org_id: str | None) -> bool:
    """Whether this Rouh may ask Codex at all for its plan features: `WHO`, and the owner's consent."""
    if WHO == "off" or (WHO == "creator" and not _creator(org_id)):
        return False
    return consent(org_id)


def allowed(use_id: str, org_id: str | None, user_id: str = "") -> bool:
    """Whether this use's question, on this Rouh, for this person, may be asked of Codex on the owner's ChatGPT
    plan: only the uses moved onto the subscription (never the Trials, their own road), the creator-only ones only
    on the creator's Rouh, only with the owner's consent (`here`), and never a guest's or another user's question.
    Never raises: no."""
    try:
        from . import modeldefaults

        use = modeldefaults.BY_ID.get(use_id)
        if use is None or use.claude_code or not (use.claude_code_on_plan or use.claude_code_on_own):
            return False
        if use.private:   # the person was told who reads it, and Codex was not named
            return False
        if use.claude_code_on_own and not use.claude_code_on_plan and not _creator(org_id):
            return False
        if not here(org_id):
            return False
        if user_id:
            from . import freechat

            return bool(freechat.may_use_workspace(str(user_id)))
        return True
    except Exception:  # noqa: BLE001 - cannot be told: not asked
        log.exception("whether %s may be asked of Codex here could not be told", use_id)
        return False


def instead(use_id: str, org_id: str | None, model: str, user_id: str = "") -> bool:
    """Whether this use goes straight to Codex because Claude Code is not on a Claude plan here at all: a use on
    the subscription for everybody, Claude Code not signed in on a plan, Codex signed in with ChatGPT, and
    `allowed`. Never raises: no."""
    try:
        from . import claude_plan, modeldefaults

        use = modeldefaults.BY_ID.get(use_id)
        if use is None or not use.claude_code_on_plan or use.claude_code or modeldefaults.reads_on_key(use, org_id):
            return False
        if use.plan_reads and claude_plan.on() is True:
            # Beside a Claude plan memory's reading goes where its model is: Haiku on the Claude plan first, and
            # Codex after it (`reads_after`); a list of the owner's own with OpenAI's model first, on Codex.
            if modeldefaults.company(model) == modeldefaults.ANTHROPIC:
                return False
            return on() is True and allowed(use_id, org_id, user_id)
        if claude_plan.on() is True:
            # Claude Code is on the plan here: a Claude model goes there, and a model chosen of another company
            # stays the owner's own choice.
            return False
        if on() is not True:
            return False
        return allowed(use_id, org_id, user_id)
    except Exception:  # noqa: BLE001 - cannot be told: as before
        log.exception("whether %s goes to Codex here could not be told", use_id)
        return False


def reads_after(use_id: str, org_id: str | None, user_id: str = "") -> bool:
    """Whether one of memory's readings may be asked of Codex on the owner's ChatGPT plan once the Claude plan has no
    room for it (`Use.plan_reads`). Never raises: no."""
    try:
        from . import modeldefaults

        use = modeldefaults.BY_ID[use_id]
        return use.plan_reads and not modeldefaults.reads_on_key(use, org_id) and on() is True \
            and allowed(use_id, org_id, user_id)
    except Exception:  # noqa: BLE001 - cannot be told: not asked
        log.exception("whether %s may go on to Codex here could not be told", use_id)
        return False


def reads_level(use_id: str) -> str:
    """The level Codex reads for memory at, or "" for any other use: its model's own. Luna at its own level left a
    quarter of the readings blank (task 182, step 182-43)."""
    from . import modeldefaults

    use = modeldefaults.BY_ID.get(use_id)
    return modeldefaults.READS_EFFORT if use is not None and use.plan_reads else ""


def put_consent(org_id: str, on_: bool, by: str = "") -> bool:
    """The owner's switch, saved. Gives back what it now is."""
    from .models import ModelDefaults

    if not ModelDefaults.objects.filter(org_id=str(org_id)).update(codex_fallback=bool(on_),
                                                                    changed_by=str(by or "")[:120],
                                                                    changed_at=time.time()):
        ModelDefaults.objects.create(org_id=str(org_id), codex_fallback=bool(on_), changed_by=str(by or "")[:120],
                                     changed_at=time.time())
    log.info("Codex on the ChatGPT plan for %s set %s by %s", org_id, bool(on_), by or "somebody")
    return consent(org_id)


def model_for(model: str, org_id: str | None = None, use_id: str = "") -> str:
    """The OpenAI model Codex is asked on: the use's own model when it is already OpenAI's, else the first OpenAI
    model of the same tier of the model standard (Cheaper: GPT-6 Luna; Smart: GPT-6.1 Sol): the tier the model is
    on, else the tier the use is on, else Smart."""
    from . import modeldefaults
    from .config import current_model

    if model and modeldefaults.company(model) == modeldefaults.OPENAI:
        return model
    try:
        tiers = (modeldefaults.Now(org_id).doc or {}).get("tiers") or {}
    except Exception:  # noqa: BLE001 - the standard as shipped
        tiers = {}
    if not tiers:
        import json
        import os

        with open(os.path.join(os.path.dirname(__file__), "model_standard.json"), encoding="utf-8") as fh:
            tiers = json.load(fh).get("tiers") or {}
    name = current_model(model) if model else ""
    tier = next((t for t in ("cheaper", "smart") if name and name in ((tiers.get(t) or {}).get("models") or [])), "")
    if not tier and use_id:
        try:
            kind = modeldefaults.use_tier(use_id, org_id)
            tier = kind if kind in ("cheaper", "smart") else ""
        except Exception:  # noqa: BLE001 - Smart
            tier = ""
    models = (tiers.get(tier or "smart") or {}).get("models") or []
    return next((m for m in models if modeldefaults.company(m) == modeldefaults.OPENAI), "")


async def ask(claude_model: str, *, system: str, messages, timeout: float | None, use: str, subject: str = "",
              said: dict | None = None, why: str = "", effort: str = ""):
    """Ask Codex on the ChatGPT plan the question Claude Code could not answer (`why`). Gives back an
    `llm.Answer` with `usage["plan"]` "codex"; raises `llm.Cannot` when Codex cannot answer either."""
    from . import llm, llmlog, owner
    from .one_client import OneClient, OneRefused, OneUnavailable

    system, messages = await owner.asked(system, messages, str((said or {}).get("user_id") or ""), use)
    org = str((said or {}).get("org_id") or "") or None
    model = await asyncio.to_thread(model_for, claude_model, org, use)
    effort = effort or (await asyncio.to_thread(llm.standard_effort, model, org) if model else "")
    effort = {"none": "low", "max": "xhigh", "": "low"}.get(effort, effort)
    wait = float(timeout or 300)
    about = {"purpose": use, **(said or {})}
    private = bool(about.get("private"))   # then no word of it is written down, not even an error's own text
    began = time.time()
    log.info("%s%s: Codex on the ChatGPT plan is asked (%s), %s",
             use, f" ({subject})" if subject else "", "its words are not kept" if private else str(why)[:200], model or "its default model")
    try:
        got = await OneClient(timeout=wait + 60).ask(
            "codex_ask", system=system, messages=messages, model=model, effort=effort, timeout=wait)
    except (OneUnavailable, OneRefused) as exc:
        await asyncio.to_thread(llmlog.plan_call, model=model, effort=effort, began=began, said=about,
                                error=llm.PRIVATE_FAILED if private else str(exc), route="codex")
        raise llm.Cannot(f"Codex on the ChatGPT plan could not answer ({str(why)[:200]}): {exc}")
    usage = {**dict(got.get("usage") or {}), "plan": "codex", "list_usd": 0.0, "instead_of": claude_model}
    served = str(got.get("model") or model)
    text = str(got.get("text") or "")
    await asyncio.to_thread(llmlog.plan_call, model=model or served, effort=effort, began=began, said=about,
                            usage=usage, served=served, text="" if private else text, ms=int(got.get("ms") or 0),
                            route="codex")
    log.info("%s%s: Codex on the ChatGPT plan, %s, %s ms, %s in / %s out", use, f" ({subject})" if subject else "",
             served, got.get("ms"), usage.get("input_tokens"), usage.get("output_tokens"))
    return llm.Answer(text=text, model=model or served, effort=effort, ms=int(got.get("ms") or 0), usage=usage)
