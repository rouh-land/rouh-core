"""What code can tell about an item, and what is decided from it: its tier (D58, D80) and its sensitivity (D60).

Code gathers the signals and decides nothing by them (`code_signals`); `signal_lines` writes them as the lines a
model reads. The tier call (`tier_call`) is for an item whose X-ray does not decide its tier (D82). Code's own
sensitivity is only what came with the item (`code_sensitivity`), the X-ray's reading then sets it
(`model_sensitivity`), and an email's files are raised to the email's level (`_raise_attachments`).

`ingest` gives the names the rest of Rouh and the other parts of storing use, as `ingest.<name>`. It imports this
module as it loads, so what this needs of another part is imported from `ingest` inside the function that uses it,
and either may be imported first.
"""
from __future__ import annotations

import re

from . import ai, datasets, db, people, text as tx
from .db import Json

SENSITIVITY_RANK = {"normal": 0, "unlabelled": 1, "private": 1, "special": 2}
SPECIAL_AREAS = ("health", "money", "legal", "finance")
BULK = re.compile(r"\b(unsubscribe|newsletter|no-?reply|noreply|do not reply|digest|promotion)\b", re.I)


def _list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [v.strip() for v in re.split(r"[;,]\s*(?![^<]*>)", value) if v.strip()]
    return [str(v).strip() for v in value if str(v).strip()]


AUTOMATIC = re.compile(r"no-?reply|newsletter|notifications?@|mailer", re.I)
SIGNAL_COUNT_CAP = 1000


def code_signals(ds: dict, kind: str, meta: dict, body: str, s, *, source: str = "",
                 source_key: str = "", item_id: str | None = None) -> dict:
    """Everything code can tell about an item for its tier call (D80). It decides nothing: these
    are facts the model weighs with the text, never verdicts. Replaced `code_tier` (D58's rules)
    on 4 October 2026."""
    me = datasets.me(ds)
    headers = meta.get("headers") if isinstance(meta.get("headers"), dict) else {}
    sender = str(meta.get("from") or "")
    s_name, s_addr = tx.address_of(sender)
    to, cc = _list(meta.get("to")), _list(meta.get("cc"))
    who = people.find_address(ds, sender) if sender else None
    w_meta = (who or {}).get("meta") or {}
    sig = {"kind": kind, "source": source, "sender_name": s_name, "sender_address": s_addr,
           "to": to, "cc": cc, "recipients": len(to) + len(cc),
           "sender_is_owner": bool(who and str(who["id"]) == str(me)),
           "sender_known_contact": bool(meta.get("known") or w_meta.get("origin") == "icloud"
                                        or w_meta.get("known") is True),
           "sender_contact": ""}
    if who:
        # Decision 8: a known contact is a person imported from the contacts, or one the owner marked known.
        sig["sender_contact"] = (who.get("title") or "") + (
            ", imported from the contacts" if w_meta.get("origin") == "icloud" else
            ", marked known" if w_meta.get("known") is True else ", met in an item")
    seen = replied = 0
    if who:
        # Counted up to SIGNAL_COUNT_CAP: the signal needs "how many, roughly", and a sender of
        # thousands of items must not cost thousands of rows on every item they send.
        seen = db.value("SELECT count(*) FROM (SELECT 1 FROM synapse.item i JOIN synapse.link l ON l.dataset_id = "
                        "i.dataset_id AND l.src = i.id AND l.type = 'from' WHERE i.dataset_id = %s AND l.dst = %s "
                        "AND i.deleted_at IS NULL AND i.id::text <> %s LIMIT %s) x",
                        (ds["id"], who["id"], str(item_id or ""), SIGNAL_COUNT_CAP)) or 0
        replied = db.value("SELECT count(*) FROM (SELECT DISTINCT i.id FROM synapse.item i JOIN synapse.link t ON "
                           "t.dataset_id = i.dataset_id AND t.src = i.id AND t.type IN ('to', 'cc') JOIN synapse.link f "
                           "ON f.dataset_id = i.dataset_id AND f.src = i.id AND f.type = 'from' WHERE i.dataset_id = %s "
                           "AND t.dst = %s AND f.dst::text = %s AND i.deleted_at IS NULL LIMIT %s) x",
                           (ds["id"], who["id"], str(me), SIGNAL_COUNT_CAP)) or 0
    sig.update({"sender_items": int(seen), "owner_replies_to_sender": int(replied),
                "sender_often_unanswered": bool(who) and int(seen) >= int(s.junk_sender_count) and not replied,
                "often_unanswered_from": int(s.junk_sender_count)})
    sig.update({"list_unsubscribe": bool(headers.get("list_unsubscribe")),
                "precedence": str(headers.get("precedence") or ""),
                "auto_submitted": str(headers.get("auto_submitted") or ""),
                "gmail_category": str(headers.get("category") or ""),
                # Where Gmail keeps it now (`gmailsync`): spam and the Bin are Gmail's own judgement.
                "gmail_folder": str((meta.get("gmail") or {}).get("folder") or "")
                if isinstance(meta.get("gmail"), dict) else ""})
    auto = AUTOMATIC.search(s_addr or "")
    sig["automatic_address"] = auto.group(0).lower() if auto else ""
    sig["bulk_words_near_top"] = sorted({m.lower() for m in BULK.findall((body or "")[:400])})
    sig.update({"starred": bool(meta.get("starred")), "task": str(meta.get("task") or ""),
                "project": str(meta.get("project") or "")})
    thread = str(meta.get("thread") or "")
    sig.update({"thread": thread, "thread_items": 0, "owner_replied_in_thread": False})
    if thread:
        sig["thread_items"] = int(db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND "
                                           "meta->>'thread' = %s AND deleted_at IS NULL AND id::text <> %s",
                                           (ds["id"], thread, str(item_id or ""))) or 0)
        sig["owner_replied_in_thread"] = bool(db.value(
            "SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND meta->>'thread' = %s AND owner = %s "
            "AND deleted_at IS NULL AND lower(split_part(coalesce(meta->>'from', ''), ' ', 1)) = %s",
            (ds["id"], thread, me, datasets.me_word(ds))))
    sig["words"] = tx.words(body)
    sig["attachments"] = int(db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND "
                                      "meta->'attached_to' ? %s AND deleted_at IS NULL",
                                      (ds["id"], source_key)) or 0) if source_key else 0
    sig["attached_to"] = ", ".join(_list(meta.get("attached_to")))
    sig["area"] = str(meta.get("area") or "")
    if meta.get("junk_because"):
        sig["rouh_junk_check"] = str(meta["junk_because"])
    return sig


def _yes(v) -> str:
    return "yes" if v else "no"


def signal_lines(sig: dict, title: str = "", said_at=None) -> str:
    """The signals as compact lines (D11), the way the tier call reads them."""
    s = sig
    if s.get("sender_address") or s.get("sender_name"):
        sender = (f"{s.get('sender_name')} <{s.get('sender_address')}>" if s.get("sender_address")
                  else s.get("sender_name"))
        about = ("the owner" if s.get("sender_is_owner") else
                 "known contact" + (f" ({s['sender_contact']})" if s.get("sender_contact") else "")
                 if s.get("sender_known_contact") else
                 "not a known contact" + (f" ({s['sender_contact']})" if s.get("sender_contact") else ""))
        sender_line = f"from: {sender} · {about}"
    else:
        sender_line = "from: no sender (added by the owner, not received)"
    lines = [f"kind: {s.get('kind')} · source: {s.get('source') or 'unknown'}"
             + (f" · said {tx.short_date(said_at)}" if said_at else ""),
             sender_line,
             f"to: {', '.join(s.get('to') or []) or 'none'} · cc: {', '.join(s.get('cc') or []) or 'none'}"
             f" · {s.get('recipients', 0)} recipients"]
    if s.get("sender_address") or s.get("sender_name"):
        lines.append(f"sender history: {s.get('sender_items', 0)} earlier items from them, the owner wrote to them "
                     f"{s.get('owner_replies_to_sender', 0)} times"
                     + (f" · often unanswered ({s.get('often_unanswered_from')} or more with no reply)"
                        if s.get("sender_often_unanswered") else ""))
    bulk = [b for b in ("List-Unsubscribe" if s.get("list_unsubscribe") else "",
                        f"precedence {s['precedence']}" if s.get("precedence") else "",
                        f"auto-submitted {s['auto_submitted']}" if s.get("auto_submitted") else "") if b]
    lines.append(f"headers: {', '.join(bulk) or 'none bulk'} · gmail category: {s.get('gmail_category') or 'none'}"
                 + (f" · gmail folder: {s['gmail_folder']}" if s.get("gmail_folder") else ""))
    lines.append(f"automatic-looking address: {s.get('automatic_address') or 'no'} · bulk words near the top: "
                 f"{', '.join(s.get('bulk_words_near_top') or []) or 'none'}")
    lines.append(f"starred: {_yes(s.get('starred'))} · task: {s.get('task') or 'none'} · "
                 f"project: {s.get('project') or 'none'} · area: {s.get('area') or 'none'}")
    n = s.get("thread_items", 0) + 1
    lines.append(f"thread: {n} item{'s' if n != 1 else ''}, the owner replied in it: "
                 f"{_yes(s.get('owner_replied_in_thread'))}" if s.get("thread") else "thread: none")
    lines.append(f"size: {s.get('words', 0)} words, {s.get('attachments', 0)} attachments"
                 + (f" · it is an attachment of {s['attached_to']}" if s.get("attached_to") else ""))
    if s.get("rouh_junk_check"):
        lines.append(f"rouh junk check: {s['rouh_junk_check']}")
    if title:
        lines.append(f"title: {title}")
    return "\n".join(lines)


TIER_INSTRUCTIONS = """You decide the tier of one item in Synapse, the personal memory of {owner}. Your tier decides what happens to it:

2, important: what {owner} is likely to act on or ask about later: a person he deals with writing to him about something real, a thread he is in, work on a task or project, his own notes, rules, decisions and plans.
1, normal: worth finding by meaning later, but not something he is likely to act on: general information, a personal or work message of little weight, a receipt or account notice he may need to look up.
0, junk: newsletters, marketing, automatic notifications and bulk mail nobody will ask about. A tier 0 item is still found by its exact words, but it is never embedded, never read and never linked, so a wrong 0 is costly: choose 0 only when the item is clearly bulk or automatic.

SIGNALS were gathered by code. They are facts about the item, never verdicts: weigh them with the text. When torn between two tiers, choose the higher one.
Answer with tier (0, 1 or 2) and why: one line of at most {words} words, in plain English, saying what decided it, such as "Irena, a known contact, asks {owner} to approve the logo pages for a task." Never use an em dash."""

TIER_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["tier", "why"],
               "properties": {"tier": {"type": "string", "enum": ["0", "1", "2"]}, "why": {"type": "string"}}}

#: The fallback's question when the helper model cannot answer: a decision model picks a tier and says
#: what the item is, which is the nearest it comes to a reason (D80).
TIER_OPTIONS = ["2, important: something the owner is likely to act on or ask about",
                "1, normal: worth finding later, not important",
                "0, junk: bulk, marketing or an automatic notification"]
WHAT_OPTIONS = ["a message from a person to the owner", "the owner's own note, rule, task or plan",
                "a personal or work message from someone not yet known", "a receipt, order or account notice",
                "a newsletter or marketing", "an automatic notification", "none of these"]


def _cap(text: str, tokens: int) -> str:
    """The first `tokens` of a text, by the spec's rule of thumb of 1.3 tokens a word."""
    words = (text or "").split()
    keep = max(1, int(tokens / 1.3))
    return " ".join(words[:keep]) + (" [cut]" if len(words) > keep else "")


def tier_call(ds: dict, item: dict, sig: dict, s, trace, owner) -> dict:
    """The tier call (D80): a model reads the signals and the text and decides the tier, with a reason.

    The helper model answers it, because it writes a reason. If it cannot, a decision model is asked
    through `ai.decide` (its backend, cost cap and fallback as for every decision point). If neither
    answers, the item is tier 1, with why. Never 0 without a model having said so."""
    who = people.owner_name_of(ds) or "the owner"
    words = int(s.tier_reason_words)
    shown = signal_lines(sig, item.get("title") or "", item.get("said_at")) + "\n---\n" + \
        _cap(" ".join((item.get("body") or "").split()), int(s.tier_text_tokens))
    out = {"read": shown, "tried": []}
    try:
        got = ai.generate(model=s.helper_model, name="tier_call", purpose="tier", trace=trace, items=[item["id"]],
                          owner=owner, instructions=TIER_INSTRUCTIONS.format(owner=who, words=words),
                          text="SIGNALS:\n" + shown, schema=TIER_SCHEMA, max_tokens=2000)
        tier = int(str(got.get("tier")))
        if tier not in (0, 1, 2):
            raise ValueError(f"the model answered tier {got.get('tier')!r}")
        why = " ".join(str(got.get("why") or "").replace(chr(0x2014), " - ").split())
        why_words = why.split()
        why = " ".join(why_words[:words + 10]) if why else "the model gave no reason"
        out.update({"tier": tier, "why": why, "by": "model", "backend": "openai", "model": got.get("_model"),
                    "cost": got.get("_cost", 0.0), "ms": got.get("_ms", 0)})
        out["tried"].append({"by": "helper model", "model": got.get("_model"), "ok": True})
        return out
    except ai.PlanBusy:
        # It waits for the owner's plan: the fallback below is paid for by use (task 182).
        raise
    except Exception as exc:  # noqa: BLE001 - the fallback below says why
        out["tried"].append({"by": "helper model", "model": s.helper_model, "ok": False,
                             "error": f"{type(exc).__name__}: {exc}"[:300]})
    got = ai.decide("tier", "SIGNALS:\n" + shown, [
        ai.Choice("tier", f"Which tier should this item be in, for {who}?", TIER_OPTIONS),
        ai.Choice("what", "What is this?", WHAT_OPTIONS)],
        ceiling=item["sensitivity"] if item["sensitivity"] != "unlabelled" else "private",
        settings=s, trace=trace, items=[item["id"]], owner=owner)
    out["decision"] = got
    a, b = got["answers"].get("tier"), got["answers"].get("what")
    if a:
        pick, conf = a["pick"], a["confidence"]
        tier = 2 - TIER_OPTIONS.index(pick)
        what = f"{b['pick']} ({b['confidence']:.2f}); " if b else ""
        out.update({"backend": got.get("backend"), "model": got.get("model"), "cost": got.get("cost", 0.0),
                    "ms": got.get("ms", 0)})
        out["tried"].append({"by": "decision model", "backend": got.get("backend"), "ok": True})
        if conf >= float(s.tier_fallback_confidence) or tier == 1:
            out.update({"tier": tier, "by": "decision",
                        "why": f"{what}a decision model, which writes no reason, picked tier {tier} at {conf:.2f}"})
        else:
            out.update({"tier": 1, "by": "decision",
                        "why": f"{what}a decision model leaned to tier {tier} at only {conf:.2f}, under "
                               f"{s.tier_fallback_confidence}, so tier 1"})
        return out
    out["tried"].append({"by": "decision model", "backend": got.get("backend"), "ok": False,
                         "error": got.get("fallback") or "no answer"})
    out.update({"tier": 1, "by": "none", "backend": "", "model": "", "cost": got.get("cost", 0.0) or 0.0,
                "why": "no model could make the tier call, so tier 1 until it is asked again: "
                       + "; ".join(t.get("error", "") for t in out["tried"] if not t.get("ok"))[:400]})
    return out


def code_sensitivity(payload: dict, meta: dict) -> tuple[str, str]:
    """Sensitivity as code knows it when the item is stored: only what came with it.

    Code never guesses it from words: a word list flagged so much that its flags were
    ignored (Petar, 3 October 2026). The model sets it when it reads the item (the
    X-ray call). Until then the item is unlabelled, which is kept off hosted decision
    models and shown to nobody but its owner, like a special item."""
    said = str(payload.get("sensitivity") or "").lower()
    if said in ("normal", "private", "special"):
        return said, "given with the item"
    area = str(meta.get("area") or "").lower()
    if area in SPECIAL_AREAS:
        return "special", f"in the {area} area, given with the item"
    return "unlabelled", ("not given with the item, so it waits for the model to read it; until then it "
                          "is kept off hosted models and shown only to its owner")


def _given_why(payload: dict, code_why: str) -> dict:
    why = {"code": code_why}
    said = str(payload.get("sensitivity") or "").lower()
    if said in ("normal", "private", "special"):
        why["given"] = said
    return why


def _raise_attachments(item: dict, level: str) -> None:
    """An email's files are never below the email's own sensitivity: once its level is known,
    a file attached to it that is lower, or not labelled yet, is raised to it."""
    if level not in ("normal", "private", "special") or not item.get("source_key"):
        return
    for f in db.rows("SELECT id, sensitivity, sensitivity_why FROM synapse.item WHERE dataset_id = %s AND "
                     "meta->'attached_to' ? %s AND deleted_at IS NULL", (item.get("dataset_id"), item["source_key"])):
        if f["sensitivity"] != "unlabelled" and SENSITIVITY_RANK.get(f["sensitivity"], 0) >= SENSITIVITY_RANK[level]:
            continue
        why = dict(f.get("sensitivity_why") or {})
        why.update({"given": level, "code": f"raised to the level of the email it is attached to, {item.get('title')}"})
        db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
               (level, Json(why), f["id"]))


def _ceiling(sens_values) -> str:
    worst = "normal"
    for v in sens_values:
        if SENSITIVITY_RANK.get(v, 1) > SENSITIVITY_RANK.get(worst, 0):
            worst = v
    return worst


def _item_head(item: dict) -> str:
    meta = item.get("meta") or {}
    bits = [f"kind {item['kind']}", f"said {tx.item_date(item)}"]
    if meta.get("from"):
        bits.append(f"from {meta['from']}")
    if meta.get("to"):
        bits.append(f"to {', '.join(_list(meta['to']))}")
    if meta.get("cc"):
        bits.append(f"cc {', '.join(_list(meta['cc']))}")
    if item.get("title"):
        bits.append(f'subject "{item["title"]}"')
    return ", ".join(bits)


def model_sensitivity(item: dict, got: dict) -> dict:
    """The X-ray's sensitivity decides the item's level (D60), unless a person gave one with the item.

    What can only raise it still does: a level given with the item (the model may raise it, never
    lower it), an owner-set area in health, money, legal or finance, and this run's sensitivity
    suggestions (D75). A model-set area raises it afterwards (`_raise_for_area`)."""
    from .ingest import area_by

    said = got.get("sensitivity")
    before = item.get("sensitivity") or "unlabelled"
    why = dict(item.get("sensitivity_why") or {})
    if said not in ("normal", "private", "special"):
        return {"before": before, "after": before, "set_by": "", "why": "the model gave no sensitivity, so it stays"}
    floor, held = [said], []
    given = why.get("given")
    if given in ("normal", "private", "special"):
        floor.append(given)
        held.append(f"{given}, given with the item")
    meta = item.get("meta") or {}
    area = str(meta.get("area") or "").lower()
    if area in SPECIAL_AREAS and area_by(item) == "owner":
        floor.append("special")
        held.append(f"special, in the {area} area the owner set")
    if ((why.get("decision") or {}).get("flagged")):
        floor.append("special")
        held.append("special, raised by the sensitivity suggestions (D75)")
    final = _ceiling(floor)
    model_why = got.get("sensitivity_why", "")
    why.pop("helper", None)
    why["model"] = f"{said}: {model_why}" if model_why else said
    if given == final:
        why["set_by"] = "given with the item" + ("" if said == final else f", above the model's {said}")
    elif final == said:
        why["set_by"] = "the model, when it read the item"
    else:
        why["set_by"] = f"raised above the model's {said}: " + "; ".join(h for h in held if h.startswith(final))
    db.run("UPDATE synapse.item SET sensitivity = %s, sensitivity_why = %s::jsonb WHERE id = %s",
           (final, Json(why), item["id"]))
    item["sensitivity"], item["sensitivity_why"] = final, why
    _raise_attachments(item, final)
    return {"before": before, "after": final, "the_model_said": said, "model_why": model_why,
            "set_by": why["set_by"]}
