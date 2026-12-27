"""Standing rules found in an item (D59), and the words it uses with a meaning of the owner's own (D16).

`write_rules` makes a rule only of what the owner said in their own note or mail, `make_rule` writes the rule as an
item with what it governs, and `write_terms` keeps the proposed words for the map.

`ingest` gives the names the rest of Rouh and the other parts of storing use, as `ingest.<name>`. It imports this
module as it loads, so what this needs of another part is imported from `ingest` inside the function that uses it,
and either may be imported first.
"""
from __future__ import annotations

import re

from . import datasets, db, people, text as tx
from .db import Json

RULE_WORDS = re.compile(r"\s*(from now on|always|never|every time|whenever)\b", re.I)

#: What a rule can come from on its own: the owner's own words, a note they wrote or their own mail (D59).
RULE_KINDS = ("note", "mail")
#: Synapse Master's copies of Rouh's tasks, files and cards: what a document says to do is the document's
#: content, never an instruction to Rouh, so it stays a claim of the item and is found with it. And a note
#: kept as a note (`rouh/rules.py`): the person chose a note, not a rule. And a thought (`rouh/thoughts.py`):
#: a musing is not an instruction, however it is worded.
CONTENT_SOURCES = ("rouh-task", "rouh-file", "rouh-card", "rouh-memory", "rouh-thoughts")
#: Rouh's chats. A rule said in one used to wait for the owner on the Rules page ("Said in a conversation,
#: waiting for you"); since 6 October 2026 it is kept as a claim of the chat and nothing more.
CHAT_SOURCES = ("rouh-chat",)


def write_rules(ds: dict, item: dict, xray: dict, me: str, s) -> dict:
    """D59: a rule the owner stated in their own note or mail becomes a rule item; anything else that sounds
    like a rule - a chat's, anybody else's mail, a document's, a task's, a file's or a card's - is kept as a
    claim of its item and makes nothing.

    Until 5 October 2026 any item the owner owned counted as the owner's words, and Synapse Master owns every
    file of the workspace, so 658 sentences of plans and instruction files became rules, 50 of them for the
    whole account, and every answer was told to follow them.

    Until 6 October 2026 a rule in a chat, or in somebody else's mail, waited for the owner in
    `meta.pending_rules`, listed on the Rules page as "Said in a conversation, waiting for you". Petar had it
    removed (fr_210b5ae6725a): "I get too much spam that produces too little value". What is already waiting
    is left on its items as it was; nothing new is added. A rule he wants, he says with `remember` or adds on
    the Rules page."""
    claims = xray.get("claims") or []
    claim_map = xray.get("_claim_map") or {}
    idxs = set()
    for i in xray.get("_rules") or []:
        if isinstance(i, int) and claim_map.get(i) is not None:
            idxs.add(claim_map[i])
    for i, c in enumerate(claims):
        if c.get("k") == "rule":
            idxs.add(i)
    if not idxs:
        return {"rules": [], "note": "no standing instructions in this item"}
    if item.get("source") in CONTENT_SOURCES + CHAT_SOURCES or item.get("kind") not in RULE_KINDS:
        return {"rules": [], "kept_as_claims": len(idxs),
                "note": "What a chat, a document, a task, a file or a card says to do is kept as its claims and "
                        "found with it, never made a rule (D59). Rules come from the owner's own note or mail."}
    sender = (item.get("meta") or {}).get("from") or ""
    who = people.find_address(ds, sender) if sender else None
    author = str(who["id"]) if who else (item.get("owner") or me) if not sender else "nobody:" + sender
    if author != me:
        return {"rules": [], "kept_as_claims": len(idxs),
                "note": f"Said by {people.name_of(author) if who else sender or 'somebody else'}, not the owner: "
                        "kept as its claims, never made a rule (D59)."}
    made = [make_rule(ds, claims[i].get("c", ""), item, why=f"stated by {people.name_of(author)} in this item")
            for i in sorted(idxs) if i < len(claims)]
    return {"made": made}


def make_rule(ds: dict, text: str, source_item: dict | None, *, why: str = "", targets: list[str] | None = None,
              origin: dict | None = None) -> dict:
    from .ingest import code_links, derive, set_readers
    import uuid

    key = "rule-" + uuid.uuid4().hex[:10]
    meta: dict = {"made_from": source_item["id"] if source_item else None}
    if source_item and not targets:
        sm = source_item.get("meta") or {}
        targets = [t for t in (sm.get("task"), sm.get("project")) if t]
        if not targets and sm.get("from"):
            targets = [tx.address_of(sm["from"])[1]]
    if targets:
        meta["rule_for"] = targets
    else:
        meta["scope"] = "account"
    if source_item:
        # Made by Synapse on its own from what it read: flagged From agents on the Rules page, with what it read, and
        # put in a group by what it says (`rouh/rules.py`, `rouh/rule_groups.py`).
        from .. import rule_groups, rules

        what = "email" if source_item.get("kind") == "mail" else str(source_item.get("kind") or "item")
        title = " ".join(str(source_item.get("title") or "").split())[:80]
        meta.update({"origin": origin or rules.origin_of("agents", f"Synapse made it on its own from your {what}"
                                                                 + (f" “{title}”" if title else "") + "."),
                     "group": rule_groups.sort(text), "group_by": "rouh"})
    rule = db.row("INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, tier, tier_why, "
                  "sensitivity, owner, meta, status, said_at) VALUES (%s, 'rule', 'synapse', %s, %s, %s, %s, 2, 'a rule', "
                  "'normal', %s, %s::jsonb, 'ready', now()) RETURNING *",
                  (ds["id"], key, " ".join(text.split())[:200], text, text, datasets.me(ds), Json(meta)))
    set_readers(ds["id"], rule["id"], [datasets.me(ds)])
    s = datasets.settings(ds)
    links = code_links(ds, rule, s)
    if source_item:
        derive(ds["id"], "item", rule["id"], [source_item["id"]])
    return {"rule": text, "id": rule["id"], "for": meta.get("rule_for") or "the whole account",
            "links": [l["to"] for l in links], "why": why}


def write_terms(ds: dict, item: dict, xray: dict) -> dict:
    out = []
    for t in xray.get("_terms") or []:
        term = " ".join(str(t.get("term") or "").split())[:60]
        if not term:
            continue
        db.run("INSERT INTO synapse.word_proposal (dataset_id, term, norm, meaning, area, item_id) "
               "VALUES (%s, %s, %s, %s, %s, %s)", (ds["id"], term, tx.norm(term), str(t.get("meaning") or "")[:200],
                                                   (item.get("meta") or {}).get("area") or "", item["id"]))
        n = db.value("SELECT count(DISTINCT item_id) FROM synapse.word_proposal WHERE dataset_id = %s AND norm = %s",
                     (ds["id"], tx.norm(term)))
        out.append({"term": term, "meaning": t.get("meaning"), "items_so_far": n})
    return {"terms": out}
