"""The words automatic recall gives a chat (`autorecall.block`): one line for each item found, near-duplicates
left out and as many as fit, in one labelled block with its untrusted box.

Moved whole out of `autorecall.py`, which keeps the names the turn and a job's brief use (`rouh/recalling.py`,
`jobmemory.py`). It only reads the database."""
from __future__ import annotations

import re

from . import db, text as tx
from .autorecall_ranking import NOISE

#: The most its lines may cost, in tokens.
TOKENS = 1500
#: How much of an item a line shows when no model has read it into a gist yet, in characters.
SNIPPET_CHARS = 220

#: What the turn is told about the block, in the cached part of the system prompt (`brain.SYSTEM`).
# What the turn is told about the block is the rule "background-memory" on the Rules page, a rule of the
# person's like any (`rouh/rules.py`), while recall is on. Until 21 October 2026 it was `PROMPT`, here.

LABEL = ("Background memory - retrieved automatically from Synapse Master for this message, before you read "
         "it. It may or may not be relevant.")
LATE_LABEL = ("More background memory - retrieved automatically from Synapse Master for the person's last message, "
              "back after your reply to it had begun. It may or may not be relevant.")
CARRIED_LABEL = ("Background memory for the person's previous message in this chat - retrieved automatically from "
                 "Synapse Master, back only after that answer had ended. It may or may not be relevant.")
SOURCE = "Synapse Master, Rouh's memory, which quotes mail, pages, chats and calendar invitations written by others"


def _dupe_key(item: dict) -> str:
    """Two items a reader would call the same thing: the same title once Re:, Fwd: and the like are off it
    (an email and its forward, a calendar series' other days, a chat and the card it drew)."""
    title = re.sub(r"^\s*((re|fwd?|fw|aw|tr|chat|card)\s*:\s*)+", "", str(item.get("title") or ""), flags=re.I)
    # A task's notes file is the task, as its own item already says it.
    title = re.sub(r":\s*AGENTS\.md$", "", title)
    return tx.norm(title)


def _tokens_of(text: str) -> int:
    """Tokens a line costs, on the safe side: two characters a token. Synapse's word rule (`text.tokens`) counted
    a block of these lines at 1,200 where Anthropic's own counter said 2,281 (9 October 2026): an item's id, an
    address or a date is one word and a dozen tokens, and these lines are full of them."""
    return max(tx.tokens(text), (len(text) + 1) // 2)


def _line(item: dict) -> str:
    meta = item.get("meta") or {}
    if item.get("kind") == "vocabulary":
        from .. import vocabulary

        return (f"- vocabulary, {vocabulary.DEFINITION}: "
                + vocabulary.line({"term": meta.get("term") or item.get("title") or "",
                                   "meaning": meta.get("meaning") or "", "aliases": meta.get("aliases") or []})[2:]
                + f" (id {item['id']})")
    head = f"{item.get('kind') or 'item'}, {tx.item_date(item) or 'no date'}"
    who = tx._people(meta)
    if who:
        head += f", {who}"
    gist = str((item.get("xray") or {}).get("gist") or "").strip()
    if not gist:
        words = " ".join(str(item.get("start") or "").split())
        if item.get("kind") == "person":
            # Who somebody is, without their phone numbers or what research found on the web about them.
            words = re.sub(r"\bPhone:\s*[^A-Za-z]*", "", words.split("Online research:")[0]).strip()
        title = str(item.get("title") or "")
        if words.startswith(title):
            words = words[len(title):].strip()
        gist = words[:SNIPPET_CHARS] + ("..." if len(words) > SNIPPET_CHARS else "")
    line = f"- {head}: \"{item.get('title') or '(untitled)'}\" (id {item['id']})"
    return line + (f": {gist}" if gist else "") + _noted(item)


def _noted(item: dict) -> str:
    """What newer items changed in this one, after its line (217-02): a replaced fact and a closed ask say so,
    so the background block never hands an old value or a done ask as current."""
    notes = item.get("_notes") or {}
    if not notes:
        return ""
    claims = (item.get("xray") or {}).get("claims") or []
    out = []
    for i, n in sorted(notes.items()):
        what = str(claims[i].get("c") or "")[:120] if 0 <= i < len(claims) else ""
        day = f" on {n['changed_on']}" if n.get("changed_on") else ""
        by = f' by "{str(n.get("by_title") or "")[:60]}" (id {n.get("by_item")})' if n.get("by_item") else ""
        if n.get("note") == "replaced":
            out.append(f"no longer current{day}{by}: {what}")
        elif n.get("note") == "closed":
            out.append(f"done{day}{by}: {what}")
    return (" [" + "; ".join(out[:3]) + "]") if out else ""


def lines(ds: dict, ids: list[str], *, skip=(), budget: int = TOKENS,
          about: list | None = None) -> tuple[list[str], list[str], int]:
    """The lines for these items, best first, while they fit `budget` tokens, near-duplicates and `skip` left
    out. Returns the lines, the ids they are for, and the tokens they cost; `about`, when given, is filled with
    each shown item's id, kind and title, for the message's timeline."""
    ids = [i for i in ids if i not in set(skip)]
    if not ids:
        return [], [], 0
    rows = {r["id"]: r for r in db.rows(
        "SELECT id, kind, title, source_key, said_at, meta, xray, left(coalesce(body, raw, ''), 600) AS start "
        "FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) AND id = ANY(%s::uuid[]) AND deleted_at IS NULL",
        (ds["id"], ids))}
    from . import dreaming

    dreaming.annotate(ds["id"], rows)
    out, shown, used, keys = [], [], 0, set()
    for i in ids:
        item = rows.get(i)
        if not item or NOISE.search(str(item.get("source_key") or "")):
            continue
        if tx.item_expired(item):
            continue  # a temporary fact whose time has passed (217-02)
        key = _dupe_key(item)
        if key and key in keys:
            continue
        line = _line(item)
        cost = _tokens_of(line)
        if used + cost > budget:
            if out:
                break
            continue
        keys.add(key)
        out.append(line)
        shown.append(i)
        used += cost
        if about is not None:
            about.append({"id": i, "kind": item.get("kind") or "", "title": str(item.get("title") or "")[:160]})
    return out, shown, used


def block(ds: dict, got: dict, *, skip=(), label: str = LABEL, budget: int = TOKENS) -> dict:
    """The block for the turn, `{"text", "shown", "items", "tokens"}`, at most `budget` with its label and its
    box; text "" when nothing came back. `items` is each shown item's id, kind and title."""
    from .. import untrusted

    said = got.get("vocabulary") or []
    looked = "; ".join(([("your vocabulary: " + ", ".join(f'"{e["term"]}"' for e in said))] if said else [])
                       + [e.label for e in got["entities"]])
    connect = " and how they connect" if got.get("connect") else ""
    head = f"{label} Looked up: {looked}{connect}.\n"
    frame = _tokens_of(head + untrusted.wrap("x", SOURCE))
    about: list[dict] = []
    found, shown, used = lines(ds, got.get("items") or [], skip=skip, budget=budget - frame, about=about)
    if not found:
        return {"text": "", "shown": [], "items": [], "tokens": 0}
    text = head + untrusted.wrap("\n".join(found), SOURCE)
    return {"text": text, "shown": shown, "items": about, "tokens": _tokens_of(text)}
