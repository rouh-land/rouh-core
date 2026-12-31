"""Everything the next message of a chat sends, in tokens (`rouh/reading.py`), and what its last one came to.

Rouh's instructions, the tool list, the context added for each message and the chat's own history
(`sent_now`), how the history is sent each way (`history_forms`), and the provider's own numbers of the
last message (`last_turn`).
"""
from __future__ import annotations

import copy
import logging

from .reading_chats import _runtime
from .reading_history import HISTORY_PARTS, _history
from .reading_request import _context_of, _instructions_of, _last_request, _org_of, _tools_of
from .reading_settings import HISTORY_FORMS, settings
from .reading_tasks import Item
from .reading_words import _plural

log = logging.getLogger("rouh.reading")


def last_turn(chat_id: str) -> dict | None:
    """What this chat's last message really came to, from the provider's own numbers (`memory.note_spend`):
    the tokens its first request went out with (input, read from the cache and written to it; the window
    `context_editing.window_tokens` measures), the part of them read from the cache, and how many requests
    the turn took. None before anything was answered here."""
    from .models.memory import Spend

    row = (Spend.objects.filter(session_id=chat_id).order_by("-ts")
           .values("calls", "input_tokens", "cache_read", "cache_write", "ts").first())
    if row is None:
        return None
    calls = [c for c in (row["calls"] or []) if isinstance(c, dict)]
    first = calls[0] if calls else {"input": row["input_tokens"], "cache_read": row["cache_read"],
                                    "cache_write": row["cache_write"]}
    tokens_in = sum(int(first.get(k) or 0) for k in ("input", "cache_read", "cache_write"))
    if not tokens_in:
        return None
    out = {"tokens": tokens_in, "cached": int(first.get("cache_read") or 0), "requests": max(1, len(calls)),
           "ts": row["ts"]}
    # A web search inside a call makes the API read the whole request again for each pass, and the provider
    # counts (and bills) every pass: request 824484 sent 408,117 tokens and was counted 1,237,862. Said, so the
    # number is never taken for the size of what was sent.
    from .models import LLMRequest

    req = (LLMRequest.objects.filter(session_id=chat_id, purpose="turn", started_at__lte=float(row["ts"]) + 1)
           .order_by("-started_at").values("turn_id").first())
    if req and req["turn_id"]:
        head = (LLMRequest.objects.filter(session_id=chat_id, turn_id=req["turn_id"]).order_by("started_at")
                .values("usage").first())
        used = ((head or {}).get("usage") or {}).get("server_tool_use") or {}
        out["searched"] = sum(int(v or 0) for v in used.values() if isinstance(v, (int, float)))
    return out


# --- everything the next message sends ---------------------------------------------------------------
#
# Petar, 25 November 2026 (task 182, step 182-19), of a fork whose panel said about 31,000 tokens when its
# messages went out with about 64,000, and of a chat whose panel said 12,000 when one message sent 380,000:
# "it seems that the approval and maybe other things ARE part of the chat context, but are not calculated in
# the count". The panel counted only what the strip chooses. Now it also says, always, what else goes with
# every message: Rouh's instructions, the tool list, the context added for each message and the chat's own
# history, split by what it is made of, and at its foot the total.

def history_forms(chat_id: str, s: dict) -> dict:
    """How the chat's history is sent when it is on, for its row (Petar, 25 November 2026: "I should be able to
    select in the context options to send the full text or the summary, summary being default"): {"form":
    "summary" or "full", "forms": [{"id", "name", "tokens"}], "form_said": a line}, or {} for a chat the choice
    is not for (General, which has its own window and summary; a fork; an incognito chat; a shared room).
    Sized by `chat_window.sizes`: Summary as it is sent once the summary is written, Full text whole."""
    from . import chat_window

    try:
        got = chat_window.sizes(chat_id, _runtime()[1])
    except Exception:  # noqa: BLE001 - a size is never worth the panel
        log.exception("chat %s's history could not be sized each way", chat_id)
        return {}
    if not got.get("applies"):
        return {}
    form = s.get("history_form") if s.get("history_form") in HISTORY_FORMS else "summary"
    if form == "full":
        said = "Every message of this chat, whole."
    elif got.get("summary_now"):
        said = (f"The newest messages whole, and {_plural(int(got.get('covered') or 0), 'earlier exchange')} "
                "as a short summary.")
    elif int(got.get("summary") or 0) < int(got.get("full") or 0):
        said = ("The newest messages whole and the older ones as a short summary, written once this chat has "
                "been quiet for an hour. Until then it is sent whole.")
    else:
        said = "Short enough to send whole: a summary starts once it grows past about 24k tokens."
    return {"form": form, "form_said": said,
            "forms": [{"id": "summary", "name": "Summary", "tokens": int(got.get("summary") or 0)},
                      {"id": "full", "name": "Full text", "tokens": int(got.get("full") or 0)}]}


#: What goes with each message, by part, in the panel's order.
SENT_PARTS = (
    ("instructions", "Rouh's instructions", "How Rouh works, the list of every tool a line each, and your rules"),
    ("tools", "Tool list", "The tools sent in full, and what the API says about the rest"),
    ("context", "Context added for each message",
     "The clock, the page beside the chat, memory, genes on offer, the task's family, the heartbeat"),
    ("history", "This chat's history", "Everything said in this chat, sent again with every message. Off: Rouh "
                                       "won't see what was said earlier in this chat"),
)


def sent_now(chat_id: str, got: list[Item], who=None, s: dict | None = None) -> dict:
    """Everything the next message of this chat sends, in tokens: Rouh's instructions, the tool list and the
    context added for each message as its last message sent them (this Rouh's latest message anywhere, for a
    chat with none yet), the task's material and the parent chats the strip has on (`items`), and the chat's
    own history as it stands now, split by what it is made of, with its own switch (`history`). The total is
    the sum of what is on, which is what the model is sent with the next message, to within a few percent
    (`tokencount`; measured against count_tokens on 25 November 2026)."""
    s = s or settings(chat_id, who)
    row, mine = _last_request(chat_id, _org_of(who))
    org = str((row or {}).get("org_id") or "")
    # What a logged piece says never changes, so each is counted once, by its hash (`_TOOLS`, `_INSTRUCTIONS`,
    # `_CONTEXT`): the instructions and the tools are the same pieces in request after request.
    fixed: dict[str, dict] = {}
    defs, fixed["tools"] = _tools_of(str((row or {}).get("tools_piece") or ""))
    fixed["instructions"], rest = _instructions_of(str((row or {}).get("system_piece") or ""), org)
    fixed["context"] = (_context_of(row, org, rest) if (row is not None and mine)
                        else {"tokens": 0, "parts": [], "known": bool(mine)})
    rows: dict[str, dict] = {k: copy.deepcopy(v) for k, v in fixed.items()}
    own = _history(chat_id, defs)
    parts = own["parts"]
    rows["history"] = {"tokens": sum(p["tokens"] for p in parts.values()), "messages": own["messages"],
                       "on": bool(s.get("history", True)), **history_forms(chat_id, s),
                       "parts": [{"key": k, "label": n, "tokens": parts[k]["tokens"], "count": parts[k]["count"],
                                  "items": parts[k]["items"]} for k, n in HISTORY_PARTS if parts[k]["tokens"]]}
    reads = sum(i.sent for i in got if i.on and not i.elsewhere)
    parents = sum(i.tokens for i in got if i.kind == "fork" and i.on)
    out = [{"key": key, "title": title, "sub": sub, **rows[key]} for key, title, sub in SENT_PARTS]
    total = reads + parents + sum(r["tokens"] for r in out if r.get("on", True))
    return {"rows": out, "reads": reads, "parents": parents, "total": total,
            "request": row.get("id") if row else None, "own": mine}
