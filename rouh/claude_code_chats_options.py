"""What a chat's Claude Code session runs with, and what of it changed since its last answer.

The model and its level (`options_for`), the switches of Chat Options as they are kept with the chat's record and
stamped for the one program (`applied`, `stamp_of`), the words the chat says a change in (`_changes`, `_model_note`),
and what the process is started with (`_process_options`), the person's time zone among it (`_zone_name`), and how long
an answer may take (`TURN_SECONDS`).
"""
from __future__ import annotations

import contextlib
import json

TURN_SECONDS = 1800


def runnable() -> list[str]:
    """The models Claude Code runs: Anthropic's (`freechat.models`)."""
    from . import freechat

    return [m["id"] for m in freechat.models()]


def options_for(chat: str, user_id: str, cfg, picked: str = "", record: dict | None = None) -> dict:
    """What a chat's session runs with: a free chat's defaults for this person (`freechat.defaults`), which is the
    Smart tier's Anthropic model at its standard level. The chat's Cheap, Smart or Auto beside the message box, and
    a tier the Auto router picked for this answer (`picked`), count for nothing here (Petar, 7 December 2026: on
    Claude Code "everything is free and you want quality"; the choice is hidden while Claude Code answers). On an
    API key it is not free, so there the model is the one the Models page says, `picked` in Balanced, and ``auto``
    says it is chosen message by message (`claude_code_paid.model_for`). A model or level set with ``/model`` or
    ``/effort`` (kept in the chat's record) wins. ``wanted`` is the model
    ``/model`` named, said in the chat when Claude Code cannot run it (`_model_note`)."""
    from . import claude_code_paid, freechat, modelstandard

    opts = freechat.defaults(user_id)
    opts["wanted"] = ""
    record = record or {}
    if claude_code_paid.pays(freechat.connection_for(str(user_id)), record):
        with contextlib.suppress(Exception):
            model, auto = claude_code_paid.model_for(chat, cfg, picked, record)
            if model:
                opts.update(model=model, auto=auto and str(record.get("model_pick") or "") not in runnable())
                level = modelstandard.effort(model) or ""
                opts["effort"] = level if level in dict(freechat.EFFORTS) else ""
    with contextlib.suppress(Exception):
        model = ""
        own = str(record.get("model_pick") or "")
        if own in runnable():
            model, opts["wanted"] = own, own
        if model:
            opts["model"] = model
            level = modelstandard.effort(model) or ""
            if level in dict(freechat.EFFORTS):
                opts["effort"] = level
    effort = str(record.get("effort_pick") or "")
    if effort in dict(freechat.EFFORTS):
        opts["effort"] = effort
    return opts


#: The switches of Chat Options a chat's session is started with, and how the chat names each (`reading.py`).
SWITCH_WORDS = (("plain", "Simple chat"), ("memory", "Recall from memory"), ("save", "Save to memory"),
                ("rules", "your rules"), ("rouh_tools", "Rouh Tools"), ("llm_tools", "LLM Tools"))


def applied(reads: dict, opts: dict) -> dict:
    """Every option of the chat a Claude Code session is started with, as it is kept with the chat's record:
    Chat Options' switches (`reading.switches`), the rules and items turned off one by one, the model and its
    level. Its stamp goes to the one program, which carries the session on in a new process when it changes
    (`one/claude_live.py`), whether or not the system prompt changed with it."""
    import hashlib

    got = {k: bool(reads.get(k, True)) for k, _ in SWITCH_WORDS if k != "plain"}
    got["plain"] = bool(reads.get("plain"))
    off = sorted(str(x) for x in reads.get("off") or [])
    got["off"] = hashlib.sha256(json.dumps(off).encode()).hexdigest()[:12] if off else ""
    got["off_n"] = len(off)
    got["model"], got["effort"] = str(opts.get("model") or ""), str(opts.get("effort") or "")
    got["wanted"] = str(opts.get("wanted") or "")
    if opts.get("auto"):
        got["auto"] = True
    return got


def stamp_of(applied_now: dict) -> str:
    import hashlib

    return hashlib.sha256(json.dumps(applied_now, sort_keys=True).encode()).hexdigest()[:16]


def _changes(before: dict, now: dict) -> list[str]:
    """What changed in the chat's options since its session last answered, in the chat's words; [] for a
    session that has not answered yet (it starts with them), or when nothing did."""
    if not before:
        return []
    said = []
    for key, name in SWITCH_WORDS:
        if key in before and bool(before[key]) != bool(now.get(key)):
            on = bool(now.get(key))
            if key == "rules" and not on:
                said.append("your rules off (those about permission, privacy and safety stay)")
            else:
                said.append(f"{name} {'on' if on else 'off'}")
    if before.get("off", "") != now.get("off", ""):
        n = int(now.get("off_n") or 0)
        said.append(f"{n} rule{'s' if n != 1 else ''} or item{'s' if n != 1 else ''} turned off one by one"
                    if n else "nothing turned off one by one any more")
    if now.get("auto") and before.get("auto"):
        pass                                    # Balanced, on an API key: the router's own choice, message by message
    elif before.get("model") and before.get("model") != now.get("model"):
        from .config import model_name

        said.append("the model " + model_name(now.get("model", "")))
    elif before.get("effort") and before.get("effort") != now.get("effort"):
        said.append("thinking " + now.get("effort", ""))
    return said


def _model_note(now: dict, before: dict) -> str:
    """Said when the chat's own model is one Claude Code cannot run, the first time and whenever it changes:
    never answered on another model in silence."""
    from .config import model_name

    wanted, model = now.get("wanted") or "", now.get("model") or ""
    if not wanted or wanted == model or (before and before.get("wanted") == wanted and before.get("model") == model):
        return ""
    return (f"Claude Code cannot run {model_name(wanted)}, so it answers with {model_name(model)}, the same tier's "
            "Anthropic model. Type /model to pick another.")


def _process_options(opts: dict, reads: dict, now_applied: dict) -> dict:
    """What the one program starts a chat's process with besides its prompt: its signature (`one/claude_live.py`
    `Pool._ready`). One place for a turn and for `warm`."""
    return {**{k: opts[k] for k in ("model", "effort", "where", "may", "browser")},
            "tools": {"rouh": bool(reads.get("rouh_tools", True)), "llm": bool(reads.get("llm_tools", True))},
            "stamp": stamp_of(now_applied), "tz": _zone_name()}


def _zone_name() -> str:
    """The person's time zone by its name ("Europe/Sofia"), which their chat's Claude Code process runs in (``TZ``),
    so the date in its own environment is theirs rather than the machine's UTC; "" when it is not known."""
    from . import clock

    with contextlib.suppress(Exception):
        return str(getattr(clock.zone(), "key", "") or "")
    return ""
