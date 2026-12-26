"""What Claude Code's answers in the chats cost when it is on an API key, counted and held like any call.

26 December 2026, found by the nightly install test (task 196): on a new Rouh with only an Anthropic API
key, the chats are answered by Claude Code through the key proxy (`one/claude_signin.py`, `use_api_key`),
which is paid per use, and that money was nowhere: not in `llm_requests`, so today said $0.00, and not held
by the spending limit. They also ran on the Smart tier whatever the Models page said, because on a plan
"everything is free and you want quality" (Petar, 7 December 2026), which is not true of a key.

So for Claude Code on a key, and only there:

- **The model is the Models page's** (`model_for`), unless one was set in the chat with ``/model``.
- **Each answer is a row of `llm_requests`** at what it cost (`llmlog.paid_claude_code`): the figure
  Claude Code gives with a finished answer, or, for one that was stopped or failed, the calls it had made,
  priced as they went by (`Meter`).
- **The spending limit is asked** before an answer (`refusal`) and between the steps of one
  (`Meter.heard`), so a long answer stops at the limit rather than long after it.

A chat on a Claude plan, Rouh's or the person's own, costs nothing per use and none of this touches it.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time

log = logging.getLogger("rouh.claude_code_paid")

#: How Rouh's own Claude Code is paid, as the worker last said (`heard_status`): "api" on a key, "plan" on a
#: Claude plan, "" when it is not signed in or has not said.
_HOW: list[str] = [""]

#: Added to an answer that was stopped part of the way by the spending limit.
STOPPED = "**Stopped here:** your spending limit is reached."


def heard_status(status: dict) -> bool:
    """Keep how Rouh's own Claude Code is paid, from the worker's status. True when that changed."""
    from . import claude_plan

    how = "" if not status.get("signed_in") else "plan" if claude_plan.on_plan_from(status) else "api"
    changed = how != _HOW[0]
    _HOW[:] = [how]
    return changed


def how() -> str:
    """"api", "plan" or "" (not known), for Rouh's own Claude Code."""
    return _HOW[0]


def pays(connection: str, record: dict | None = None) -> bool:
    """Whether an answer on this connection is paid per use. A person's own connection never is: anything
    but their subscription is refused there (`one/claude_chat.py`, `Reading.line`). While the worker has not
    said, what this chat's last answer said of itself stands (``billing`` in its record)."""
    if connection != "rouh":
        return False
    return _HOW[0] == "api" or (not _HOW[0] and str((record or {}).get("billing") or "") == "api")


def model_for(chat: str, cfg=None, picked: str = "", record: dict | None = None) -> tuple[str, bool]:
    """(the model a chat's answer runs on when it is paid per use, whether it is chosen message by message): what the
    Models page says of the chat. Saver is the Cheaper tier's, Best the Smart tier's, Balanced the one the router
    picked for this message (`picked`; with no message to read, the last answer's, else the Smart tier's), a list
    of the person's own its own. Always one Claude Code runs (`_runs`). ("", False) when nothing says. Sync."""
    from . import chatkinds, modeldefaults

    now = modeldefaults.Now(None, cfg)
    kind = now.kind(chatkinds.use_for(chat))
    if kind in modeldefaults.TIERS:
        return _runs(chatkinds.tier_model(chat, kind, cfg), kind, now), False
    if kind != modeldefaults.AUTO:
        return _runs(chatkinds.kind_pair(chat, cfg).model, "", now), False
    last = (record or {}).get("applied") or {}
    wanted = picked or (str(last.get("model") or "") if last.get("auto") else "")
    return _runs(wanted or chatkinds.tier_model(chat, modeldefaults.AUTO_FALLBACK, cfg), "", now), True


def _runs(model: str, tier: str, now) -> str:
    """The model Claude Code answers with for `model`: itself when it is Anthropic's, else the first Anthropic model
    of its tier, else, for Cheaper, Anthropic's cheapest; "" when there is none to say."""
    from . import costs, freechat, modeldefaults

    ids = [m["id"] for m in freechat.models()]
    if model in ids:
        return model
    tier = tier or next((t for t in modeldefaults.TIERS if model in now.tier(t)), "")
    found = next((m for m in now.tier(tier) if m in ids), "") if tier else ""
    if not found and tier == modeldefaults.CHEAPER:
        found = min(ids, key=lambda m: float((costs.rates_of(m) or {}).get("in") or 1e9), default="")
    return found


async def _org(who) -> str:
    from . import spending_limit

    return str(getattr(who, "org_id", "") or "") or await spending_limit.only_org()


async def refusal(who) -> str:
    """The words to refuse an answer with when the spending limit is reached and set to stop, else ""."""
    from . import spending_limit

    try:
        return await spending_limit.gate(await _org(who), b"", "turn") or ""
    except Exception:  # noqa: BLE001 - a limit that cannot be read stops nothing, as for any call
        log.exception("the spending limit could not be checked before an answer of Claude Code's")
        return ""


async def say_refused(emit, words: str) -> None:
    """The refusal as a chat on the API says it (`Brain._turn`): it stays until closed, with the way to the
    screen where more is allowed or the limit raised."""
    from . import error_details

    await emit({"type": "error", "fatal": False, "lasting": True, "costs": True, "message": words, "link": None,
                "details": error_details.of_text(words, service="Rouh", where="chat answer, Claude Code")})


async def end_calls(emit, names: dict, done: set) -> None:
    """The lines of the tools still running when an answer is stopped at the limit, ended, so none of them goes on
    saying it runs."""
    for call, name in names.items():
        if call not in done:
            await emit({"type": "tool_end", "id": call, "name": name.rsplit("__", 1)[-1], "ok": False,
                        "summary": "stopped", "where": "claude_code"})


class Meter:
    """What one answer has cost so far, from the usage of each call Claude Code makes for it (the ``cost``
    events of `one/claude_chat.py`, sent only on a key)."""

    def __init__(self, who, model: str = "", session: str = "") -> None:
        self.who, self.model, self.session = who, model, session
        self.written = False
        self.began = time.time()
        #: message id -> (model, usage): a call is said more than once while it is answered, the last whole.
        self.calls: dict[str, tuple[str, dict]] = {}
        #: The words it was stopped with, once the limit was reached part of the way, and who waits for that.
        self.stopped = ""
        self.limit = asyncio.Event()

    def total(self) -> float:
        from . import costs

        return sum(float(costs.request_cost(u, m) or 0) for m, u in self.calls.values())

    def usage(self) -> dict:
        from . import costs

        out = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
        for _, u in self.calls.values():
            took = costs.tokens_of(u)
            for k in out:
                out[k] += took[k]
        return out

    async def heard(self, m: dict) -> None:
        """One ``cost`` event. With ``more`` another call follows it, so the limit is asked now."""
        self.calls[str(m.get("id") or len(self.calls))] = (str(m.get("model") or self.model), m.get("usage") or {})
        if not m.get("more") or self.stopped:
            return
        from . import spending_limit

        with contextlib.suppress(Exception):
            st = await spending_limit.current(await _org(self.who))
            words = spending_limit.reached_with(st, self.total()) if st is not None else ""
            if words:
                self.stopped = words
                self.limit.set()

    async def write(self, *, got: dict | None = None, effort: str = "", status: str = "ok", error: str = "",
                    text: str = "") -> float:
        """The answer written down once, at Claude Code's own figure when it finished (`got`), else at the calls
        counted here. Gives back the dollars. Never raises."""
        from . import llmlog, spending_limit

        got = got or {}
        if self.written or (got.get("billing") != "api" and not self.calls):
            return 0.0
        self.written = True
        usd = float(got.get("list_usd") or 0)
        if not usd or got.get("cut"):
            usd = max(usd, self.total())
        tokens = got.get("usage") or {}
        used = {"input": int(tokens.get("fresh_input") if tokens.get("fresh_input") is not None
                             else tokens.get("input_tokens") or 0),
                "output": int(tokens.get("output_tokens") or 0), "cache_read": int(tokens.get("cache_read") or 0),
                "cache_write": int(tokens.get("cache_write") or 0)} if tokens else self.usage()
        if usd <= 0 and not any(used.values()):
            return 0.0
        model = str(got.get("model") or next((m for m, _ in reversed(self.calls.values()) if m), "") or self.model)
        try:
            await asyncio.to_thread(llmlog.paid_claude_code, session=self.session, who=self.who, model=model, effort=effort, began=self.began,
                                    usd=usd, usage=used, calls=len(self.calls), status=status, error=error, text=text)
            spending_limit.forget(await _org(self.who))
        except Exception:  # noqa: BLE001 - the log is never why an answer fails
            log.exception("what an answer of Claude Code's cost could not be written down")
        return usd


__all__ = ["Meter", "STOPPED", "end_calls", "heard_status", "how", "model_for", "pays", "refusal", "say_refused"]
