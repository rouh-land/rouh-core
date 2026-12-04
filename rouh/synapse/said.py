"""The person's own words in a chat, kept in Synapse Master the moment they are sent, and a choice they replace
outright marked replaced at once.

Petar, 4 December 2026 (from the chat where he and Rouh went through why a side chat of task 214 answered with
the server he had already ruled out): chats reach Master in batches every few minutes (`master.sync_chats`), so
a decision said in one chat was not in memory yet when another chat was asked about it, and nothing marked the
older choice in the task's files replaced, so the old one ranked first. He agreed to these two of the six fixes:

- **Each message of the person's own, kept as it is sent** (`keep`): one item of kind `chat_turn` per message,
  keyed `chat:<chat>:said:<moment>` under the chats' own source, so it is found, filed and deleted with its
  chat (`master.sync_chats` keeps it while the chat is there). It carries the chat's task, a fork's task
  included, so a task's decisions are found whatever words they were said in (`rouh/task_decisions.py`). Only
  the person's own words in a turn they started, never in an incognito chat, a chat with Save to memory off, a
  Synapse dataset's own chat, a guest's turn or the stage; a message of one or two words ("okay", "yes do it")
  says nothing on its own and is left to the chat's batch.
- **A choice replaced outright, marked at once** (`replace_outright`): only when the person says it outright
  ("the ax42, not the ax102", "we are not getting the ax102", "X instead of Y"; `rouh/decision_words.py`). A
  decision claim of an older item that names the old choice is marked replaced by this message, as a change of
  its own that its Undo puts back exactly (`dreaming.apply_change`, on a "said" row of its own beside the
  nights, `SAID_STATUS`), so the older choice ranks lower and every answer reads it as replaced. Only decision
  claims: a fact stays true (the AX102's price is still its price; only the choice changed). A thing named by
  one plain word is looked for only in the same task's items, a precise one (a model, a code, two words) in
  any. Everything that is not said outright - "maybe", a question, a change worded any other way - waits for the
  night of dreaming, which compares items with a model and has the same Undo.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

from . import datasets, db, master

log = logging.getLogger("rouh.synapse.said")

#: What a message of the person's is kept under, after its chat's key: `chat:<chat>:said:<moment>`.
SAID = ":said:"
#: Fewer words than this say nothing alone ("okay", "yes do it"), and wait for the chat's batch.
FEWEST_WORDS = 3
#: The status of the row the instant replacements hang on, one a day: never a night (`dreaming._since` and
#: `dreaming.running` read only nights), so it moves no night's window.
SAID_STATUS = "said"
#: How many older claims one message may mark replaced at most, and how far back a precise thing is looked for.
MOST_REPLACED = 12
LOOK_BACK_DAYS = 400


def key_of(chat_id: str, at: float | None = None) -> str:
    return f"chat:{chat_id}{SAID}{int((at or time.time()) * 1000)}"


def chat_of_key(key: str) -> str:
    """The chat a kept message belongs to, or "" for a key that is not one."""
    if not key.startswith("chat:") or SAID not in key:
        return ""
    return key[len("chat:"):].split(SAID, 1)[0]


def _task_of(chat_id: str):
    """The chat's task: its own, or a fork's (the first chat above it that a task owns)."""
    from .. import conversations, forks

    task = conversations.task_of(chat_id)
    if task is None:
        try:
            task = forks.task_above(chat_id)
        except Exception:  # noqa: BLE001 - kept without a task
            task = None
    return task


def may_keep(chat_id: str, words: str) -> bool:
    """Whether this message of the person's is kept now (see the module's first list)."""
    from .. import incognito
    from . import chat as synapse_chat

    if not chat_id or len(str(words or "").split()) < FEWEST_WORDS:
        return False
    if incognito.quiet(chat_id):
        return False
    try:
        from .. import reading

        if not reading.switches(chat_id).get("save", True):
            return False
    except Exception:  # noqa: BLE001 - Save to memory is on unless it says otherwise
        pass
    try:
        if synapse_chat.dataset_of_chat(chat_id) is not None:
            return False
    except Exception:  # noqa: BLE001
        pass
    return True


def keep(ds: dict, chat_id: str, words: str, *, at: float | None = None) -> dict:
    """The person's message kept as one item now, and what it replaces outright marked so. Never raises."""
    from .. import conversations
    from . import ingest

    at = at or time.time()
    words = str(words or "").strip()
    out: dict = {"ok": False}
    if _kept_already(ds, chat_id, words):
        # The same message asked again ("Ask this again", or sent twice): kept once.
        return {"ok": False, "why": "kept already"}
    try:
        chat = conversations.store().get_chat(chat_id)
        name = (chat.title if chat is not None and chat.title else "") or "a chat"
        task = _task_of(chat_id)
        me = datasets.me(ds)
        who = master.people.owner_name_of(ds) or "The owner"
        where = f"in the chat \"{name}\"" + (f", of task {task.number} {task.title}" if task is not None
                                             and task.number is not None else
                                             f", of the task {task.title}" if task is not None else "")
        payload = {"kind": "chat_turn", "source": master.CHAT_SOURCE, "source_key": key_of(chat_id, at),
                   "title": f"{who} said, {where}: {' '.join(words.split())[:120]}"[:300],
                   "text": f"{who} said, {where}, on {datetime.fromtimestamp(at, timezone.utc).isoformat()[:16]}Z:"
                           f"\n\n{words}",
                   "said_at": datetime.fromtimestamp(at, timezone.utc), "thread": f"chat:{chat_id}",
                   "readers": [me], "owner": me, "messages": "1"}
        if task is not None:
            payload.update({"attached_to": [f"task:{task.id}"], "task": str(task.id)})
        out = ingest.store(ds, payload, by="said", lane="live")
    except Exception:  # noqa: BLE001 - the chat's batch keeps it all the same
        log.exception("the person's message in %s could not be kept in Synapse Master now", chat_id)
        return {"ok": False}
    if out.get("ok") and out.get("item"):
        try:
            out["replaced"] = replace_outright(ds, str(out["item"]), words, task)
        except Exception:  # noqa: BLE001 - the night still compares them
            log.exception("what the person's message in %s replaces could not be marked", chat_id)
    return out


#: A message the same as one kept in the same chat this long ago is the same message asked again.
AGAIN_S = 3600


def _kept_already(ds: dict, chat_id: str, words: str) -> bool:
    try:
        return bool(db.value(
            "SELECT EXISTS (SELECT 1 FROM synapse.item WHERE dataset_id = %s AND source = %s AND source_key LIKE %s "
            "AND deleted_at IS NULL AND stored_at > now() - make_interval(secs => %s) AND right(raw, %s) = %s)",
            (ds["id"], master.CHAT_SOURCE, f"chat:{chat_id}{SAID}%", AGAIN_S, len(words), words)))
    except Exception:  # noqa: BLE001 - kept again rather than lost
        return False


def keep_soon(ds: dict | None, chat_id: str, words: str) -> None:
    """`keep` on a thread of its own, so the turn never waits for it."""
    if ds is None or ds.get("frozen") or not may_keep(chat_id, words):
        return
    threading.Thread(target=keep, args=(ds, chat_id, words), kwargs={"at": time.time()},
                     name="synapse-said", daemon=True).start()


# --- what is replaced outright ---------------------------------------------------------------------------

def family_of(task) -> list[str]:
    """A task's id and its steps' (the tasks it owns, two levels down), whose items are the task's own."""
    if task is None:
        return []
    ids, frontier = [str(task.id)], [str(task.id)]
    for _ in range(2):
        if not frontier:
            break
        got = [str(r["dst_id"]) for r in db.rows(
            "SELECT dst_id FROM link WHERE rel = 'owns' AND src_type = 'task' AND dst_type = 'task' "
            "AND src_id = ANY(%s)", (frontier,))]
        frontier = [g for g in got if g not in ids]
        ids += frontier
    return ids


def _candidates(ds: dict, item_id: str, old: str, new: str, task_ids: list[str]) -> list[dict]:
    """The older decision claims that name the old choice, not yet replaced or closed, and not naming the new."""
    from .. import decision_words

    where = "i.meta->>'task' = ANY(%s)" if not decision_words.specific(old) else "TRUE"
    params: list = [ds["id"], item_id]
    if where != "TRUE":
        params.append(task_ids or ["-"])
    params.append(LOOK_BACK_DAYS)
    rows = db.rows(
        "SELECT i.id, i.title, i.said_at, i.stored_at, i.xray, i.meta FROM synapse.item i "
        "WHERE i.dataset_id = %s AND i.id <> %s AND i.deleted_at IS NULL AND i.alias_of IS NULL "
        f"AND i.xray IS NOT NULL AND {where} "
        "AND coalesce(i.said_at, i.stored_at) > now() - make_interval(days => %s) "
        "AND EXISTS (SELECT 1 FROM jsonb_array_elements(coalesce(i.xray->'claims', '[]'::jsonb)) c "
        "            WHERE c->>'k' = 'decision') "
        "ORDER BY coalesce(i.said_at, i.stored_at) DESC LIMIT 400", tuple(params))
    noted = {(r["item_id"], int(r["claim_idx"])) for r in db.rows(
        "SELECT item_id, claim_idx FROM synapse.claim_note WHERE dataset_id = %s AND item_id = ANY(%s::uuid[])",
        (ds["id"], [r["id"] for r in rows] or [item_id]))}
    out = []
    for r in rows:
        for n, c in enumerate(((r.get("xray") or {}).get("claims")) or []):
            if c.get("k") != "decision" or (str(r["id"]), n) in noted:
                continue
            words = f"{c.get('c') or ''} {c.get('q') or ''}"
            if not decision_words.mentions(words, old):
                continue
            if new and decision_words.mentions(words, new):
                continue
            out.append({"item": r, "claim": n, "text": str(c.get("c") or "")})
            if len(out) >= MOST_REPLACED:
                return out
    return out


def _said_row(ds: dict) -> dict:
    """Today's row the instant replacements hang on, made the first time one is needed. The Dreams page lists
    it among the nights, with its changes and their Undo."""
    day = datetime.now(timezone.utc).date()
    got = db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND status = %s AND started_at::date = %s "
                 "ORDER BY number DESC LIMIT 1", (ds["id"], SAID_STATUS, day))
    if got is not None:
        return got
    with db.atomic():
        db.run("SELECT pg_advisory_xact_lock(hashtext(%s))", ("dream:" + str(ds["id"]),))
        got = db.row("SELECT * FROM synapse.dream WHERE dataset_id = %s AND status = %s AND started_at::date = %s "
                     "ORDER BY number DESC LIMIT 1", (ds["id"], SAID_STATUS, day))
        if got is not None:
            return got
        number = int(db.value("SELECT coalesce(max(number), 0) + 1 FROM synapse.dream WHERE dataset_id = %s",
                              (ds["id"],)) or 1)
        return db.row(
            "INSERT INTO synapse.dream (dataset_id, number, by, status, stage, finished_at, summary) "
            "VALUES (%s, %s, 'said', %s, 'said', now(), %s) RETURNING *",
            (ds["id"], number, SAID_STATUS,
             ("Not a night: choices you replaced outright in a chat (\"X, not Y\"), marked replaced the moment "
              "you said it. Each has its Undo."))) or {}


def replace_outright(ds: dict, item_id: str, words: str, task) -> list[dict]:
    """Mark replaced every older decision claim the person's words replace outright (`decision_words.outright`),
    each a change with its Undo. Returns what was marked: [{"old": claim words, "item": id, "change": id}]."""
    from .. import decision_words
    from . import dreaming

    said = decision_words.outright(words)
    if not said:
        return []
    task_ids = family_of(task)
    today = datetime.now(timezone.utc).date().isoformat()
    marked: list[dict] = []
    row = None
    for one in said:
        for cand in _candidates(ds, item_id, one["old"], one["new"], task_ids):
            if any(m["item"] == str(cand["item"]["id"]) and m["claim"] == cand["claim"] for m in marked):
                continue
            row = row or _said_row(ds)
            if not row:
                return marked
            ch = {"kind": "superseded", "old_item": str(cand["item"]["id"]), "new_item": item_id,
                  "old_claim": cand["claim"], "new_claim": None,
                  "reason": (f"You said \"{one['said'][:160]}\", so the older choice \"{cand['text'][:120]}\" "
                             "is marked replaced.")[:400],
                  "evidence": [{"item": item_id, "quote": one["said"][:300]},
                               {"item": str(cand["item"]["id"]), "quote": cand["text"][:300]}],
                  "payload": {"old_text": cand["text"], "old_k": "decision", "new_text": one["said"][:300],
                              "new_k": "decision", "changed_on": today, "said": True,
                              "replaced": one["old"], "chosen": one["new"]},
                  "effect": {"question": f"Which was chosen, {one['new'] or 'something else'} or {one['old']}?",
                             "before": one["old"], "after": one["new"] or f"not {one['old']}"}}
            got = dreaming._insert(ds, row["id"], ch, "waiting")
            if dreaming.apply_change(ds, got, by="dream").get("ok"):
                marked.append({"old": cand["text"], "item": str(cand["item"]["id"]), "claim": cand["claim"],
                               "change": got["id"]})
    if marked:
        log.info("the person's words replaced %d older decision(s) outright: %s", len(marked),
                 "; ".join(m["old"][:80] for m in marked))
    return marked
