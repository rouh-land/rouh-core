"""When the Claude plan cannot answer, Codex on the owner's ChatGPT plan answers instead, on the owner's own Rouh.

Petar, 20 December 2026 (task 182, after step 182-40): "Yes, add the Codex fallback on my Rouh." Since
step 182-39 the uses moved onto the subscription (`Use.claude_code_on_plan`, everybody's, and
`Use.claude_code_on_own`, the creator's: memory's judge, its held-out test, reviewing pull requests) ask
Claude Code on the Rouh's own Claude plan (`llm.ask_claude_code`) and, when the plan cannot answer, fail
quietly. Step 182-40 rechecked OpenAI's terms: personal, scripted automation with ``codex exec`` on one's
own ChatGPT plan is documented and supported. So on the owner's own Rouh, when Claude Code's answer is that
the plan's limit or rate limit was hit, or that Claude Code is not signed in (`plan_out`), the same question
is asked once of Codex on the worker's ChatGPT sign-in (`one/codex_ask.py`), on an OpenAI model of the same
tier (`model_for`). If Codex cannot answer either, the call fails quietly as before.

It is never the per-use API (Codex signed in with an API key is refused by the one program), plans are never
pooled (each call asks one plan, the worker's own), and nobody else's Rouh asks it: `WHO` is the switch.

Every call is written into the cost log at $0 (`llmlog.plan_call`, route "codex"): endpoint `codex`,
provider openai, `usage["plan"]` "codex", so the stats screen's split by route says "On your ChatGPT plan,
through Codex" beside "On your Claude plan, through Claude Code" (`usage_drill.ROUTE_NAMES`).
"""
from __future__ import annotations

import asyncio
import logging
import re
import time

log = logging.getLogger("rouh.codex_plan")

#: Who gets the fallback. "creator": the owner's own Rouh only (`lean.preset` "creator", the same gate as
#: memory's judge). "off": nobody. "every_owner": every Rouh on its own owner's ChatGPT sign-in, for the uses
#: that are already on that owner's Claude plan; NOT to be turned on until OpenAI's app-access route (Sign in
#: with ChatGPT for apps) is followed and keeping people's ChatGPT credentials on hosted servers is settled
#: (step 182-40). rouh.land and every other owner's Rouh stay off until then.
WHO = "creator"

#: Claude Code's own words when the plan cannot answer: its limit, a rate limit, or no sign-in
#: (`one/claude_ask.py` hands them back as "Claude Code could not answer: ...").
PLAN_OUT = re.compile(
    r"usage limit|hit your limit|limit reached|limit will reset|resets? (at|in)\b|rate[ _-]?limit|\b429\b|"
    r"weekly limit|5-hour limit|out of (extra )?usage|"
    r"not logged in|please run /login|/login\b|invalid api key|oauth token|token (has )?expired|"
    r"authentication|unauthori[sz]ed|\b401\b|not signed in|credit balance",
    re.IGNORECASE)


def plan_out(reason: str) -> bool:
    """Whether Claude Code failed because the plan cannot answer now: its limit or a rate limit, or no sign-in."""
    return bool(PLAN_OUT.search(str(reason or "")))


def allowed(use_id: str, org_id: str | None) -> bool:
    """Whether this use, on this Rouh, may be asked of Codex when the Claude plan cannot answer. Only the uses
    moved onto the subscription (`claude_code_on_plan`, `claude_code_on_own`), never the Trials (their own road,
    with pictures and a refusal ladder of Claude models), and only where `WHO` says. Never raises: no."""
    if WHO == "off":
        return False
    try:
        from . import modeldefaults

        use = modeldefaults.BY_ID.get(use_id)
        if use is None or use.claude_code or not (use.claude_code_on_plan or use.claude_code_on_own):
            return False
        if WHO == "every_owner":
            return True
        from . import lean

        return lean.preset(org_id or None) == "creator"
    except Exception:  # noqa: BLE001 - cannot be told: no fallback, as before
        log.exception("whether %s may be asked of Codex here could not be told", use_id)
        return False


def here(org_id: str | None) -> bool:
    """Whether this Rouh asks Codex when the Claude plan cannot answer, for any use at all (`WHO`), for the
    Models page to say so. Never raises: no."""
    if WHO == "off":
        return False
    if WHO == "every_owner":
        return True
    try:
        from . import lean

        return lean.preset(org_id or None) == "creator"
    except Exception:  # noqa: BLE001 - not said
        return False


def model_for(claude_model: str, org_id: str | None = None) -> str:
    """The OpenAI model asked in place of a Claude model: the first OpenAI model of the same tier of the model
    standard (Cheaper: GPT-6 Luna; Smart: GPT-6.1 Sol). A Claude model on neither list is taken as Smart."""
    from . import modeldefaults
    from .config import current_model

    try:
        tiers = (modeldefaults.Now(org_id).doc or {}).get("tiers") or {}
    except Exception:  # noqa: BLE001 - the standard as shipped
        tiers = {}
    if not tiers:
        import json
        import os

        with open(os.path.join(os.path.dirname(__file__), "model_standard.json"), encoding="utf-8") as fh:
            tiers = json.load(fh).get("tiers") or {}
    claude = current_model(claude_model)
    tier = "cheaper" if claude in ((tiers.get("cheaper") or {}).get("models") or []) else "smart"
    models = (tiers.get(tier) or {}).get("models") or []
    return next((m for m in models if modeldefaults.company(m) == modeldefaults.OPENAI), "")


async def ask(claude_model: str, *, system: str, messages, timeout: float | None, use: str, subject: str = "",
              said: dict | None = None, why: str = ""):
    """Ask Codex on the ChatGPT plan the question Claude Code could not answer (`why`). Gives back an
    `llm.Answer` with `usage["plan"]` "codex"; raises `llm.Cannot` when Codex cannot answer either."""
    from . import llm, llmlog
    from .one_client import OneClient, OneRefused, OneUnavailable

    org = str((said or {}).get("org_id") or "") or None
    model = await asyncio.to_thread(model_for, claude_model, org)
    effort = await asyncio.to_thread(llm.standard_effort, model, org) if model else ""
    effort = {"none": "low", "max": "xhigh", "": "low"}.get(effort, effort)
    wait = float(timeout or 300)
    about = {"purpose": use, **(said or {})}
    began = time.time()
    log.info("%s%s: the Claude plan could not answer (%s), so Codex on the ChatGPT plan is asked, %s",
             use, f" ({subject})" if subject else "", str(why)[:200], model or "its default model")
    try:
        got = await OneClient(timeout=wait + 60).ask(
            "codex_ask", system=system, messages=messages, model=model, effort=effort, timeout=wait)
    except (OneUnavailable, OneRefused) as exc:
        await asyncio.to_thread(llmlog.plan_call, model=model, effort=effort, began=began, said=about,
                                error=str(exc), route="codex")
        raise llm.Cannot(f"the Claude plan could not answer, and neither could Codex on the ChatGPT plan: {exc}")
    usage = {**dict(got.get("usage") or {}), "plan": "codex", "list_usd": 0.0, "instead_of": claude_model}
    served = str(got.get("model") or model)
    text = str(got.get("text") or "")
    await asyncio.to_thread(llmlog.plan_call, model=model or served, effort=effort, began=began, said=about,
                            usage=usage, served=served, text=text, ms=int(got.get("ms") or 0), route="codex")
    log.info("%s%s: Codex on the ChatGPT plan, %s, %s ms, %s in / %s out", use, f" ({subject})" if subject else "",
             served, got.get("ms"), usage.get("input_tokens"), usage.get("output_tokens"))
    return llm.Answer(text=text, model=model or served, effort=effort, ms=int(got.get("ms") or 0), usage=usage)
