"""The record kept of each chat's Claude Code session, a row of `user_settings` for each chat (`RECORD`).

What is in it and what a page is told of it (`_record`, `record_of`), how it is written (`_put`), how it moves on once
the session has seen the chat's messages (`_seen`) or a command was answered (`_after_command`), and the job id a
chat's session goes by (`job_of`, `chat_of`).
"""
from __future__ import annotations

import contextlib
import json
import time

#: A chat's live session, a row of `user_settings` per chat: ``RECORD + chat id``.
RECORD = "claude_code_session:"
#: What a chat's job id is prefixed with (`job_of`): its own, so it is never taken for a free chat's.
JOB_PREFIX = "cc-"


def _put(org_id: str, user_id: str, name: str, value) -> None:
    from .models import UserSetting

    UserSetting.objects.update_or_create(
        user_id=str(user_id), name=name,
        defaults={"org_id": str(org_id or ""), "value": json.dumps(value), "updated_at": time.time()})


def _record(who, chat: str) -> dict:
    from .models import UserSetting

    value = UserSetting.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""),
                                       name=RECORD + chat).values_list("value", flat=True).first()
    with contextlib.suppress(ValueError, TypeError):
        got = json.loads(value) if value else {}
        return got if isinstance(got, dict) else {}
    return {}


def record_of(who, chat: str) -> dict:
    """What Chat Options says of this chat's session: its id, the process that answered last, and how many
    messages it has answered. Sync."""
    if who is None or not chat:
        return {}
    got = _record(who, chat)
    return {k: got[k] for k in ("session", "pid", "turns", "at", "live", "model") if k in got}


def job_of(chat_id: str) -> str:
    return JOB_PREFIX + str(chat_id or "")


def chat_of(job_id: str) -> str:
    job_id = str(job_id or "").strip()
    return job_id[len(JOB_PREFIX):] if job_id.startswith(JOB_PREFIX) and len(job_id) > len(JOB_PREFIX) else ""


def _seen(who, chat: str, record: dict, session: str, now_applied: dict, got: dict | None = None,
          opts: dict | None = None, rewind: bool = False, parents: list | None = None) -> None:
    """The chat's record moved on: its session has seen every message of the chat there is now. With `got` (a
    finished answer) also what it ran on, how many answers it gave, and what the session has cost and how full it
    is; a session that is new (or started again) starts those counts again. Sync."""
    new = dict(_record(who, chat) or record)
    for key in ("model_pick", "effort_pick"):
        if key in record:
            new[key] = record[key]
    started = bool(session and session != new.get("session")) or rewind
    if session:
        new["session"] = session
    new["upto"] = int(_last_id(chat) or 0)
    new["applied"] = now_applied
    if parents is not None:
        # The parent chats the session has been told (`_parents_due`).
        new["parents"] = parents
    new.pop("from", None)
    if started:
        new["spent"] = {}
        new["turns"] = 0
    if got:
        usage = got.get("usage") or {}
        spent = dict(new.get("spent") or {})
        spent["usd"] = round(float(spent.get("usd") or 0) + float(got.get("list_usd") or 0), 6)
        spent["in"] = int(spent.get("in") or 0) + int(usage.get("input_tokens") or 0)
        spent["out"] = int(spent.get("out") or 0) + int(usage.get("output_tokens") or 0)
        new["spent"] = spent
        if got.get("billing"):
            # What Claude Code said it answers with: "plan" (a subscription) or "api" (a key, paid per use).
            new["billing"] = str(got["billing"])
        context = got.get("context") or {}
        if context.get("used"):
            new["context"] = {"used": int(context["used"]), "window": int(context.get("window") or 0)}
        new.update(pid=int(got.get("pid") or 0), turns=int(new.get("turns") or 0) + 1, at=time.time(),
                   live=bool(got.get("live")), model=str(got.get("model") or (opts or {}).get("model") or ""))
    elif "context" in record:
        new["context"] = record["context"]
    record.clear()
    record.update(new)
    _put(who.org_id, who.user_id, RECORD + chat, new)


def _last_id(chat: str) -> int:
    from .models.memory import TranscriptMessage

    return int(TranscriptMessage.objects.filter(session_id=chat).order_by("-id").values_list("id", flat=True).first() or 0)


def _after_command(who, chat: str, word: str, caught_up: bool) -> None:
    """The record after a command: past its exchange when the session had seen all before it; after ``/new`` a
    session to start fresh from here. Sync."""
    record = _record(who, chat)
    last = _last_id(chat)
    if word == "/new":
        for key in ("session", "upto", "applied", "spent", "context", "pid", "live", "parents"):
            record.pop(key, None)
        record.update({"from": last, "turns": 0})
    elif caught_up:
        record["upto"] = last
    _put(who.org_id, who.user_id, RECORD + chat, record)
