"""An item's X-ray: the one helper call that reads it, and what code does with the answer (D9, D82).

The call's instructions and the shape of its answer (`XRAY_INSTRUCTIONS`, `XRAY_SCHEMA`), the text it is given
(`xray_prompt`), the call itself, a long document's section by section first (`xray_call`, `sections_of`), the tier
it decided (`xray_tier`), the check that every claim's quote is in the item (`quote_check`, D10), and the X-ray
written as a passage of its own (`write_xray`, D24).

`ingest` gives the names the rest of Rouh and the other parts of storing use, as `ingest.<name>`. It imports this
module as it loads, so what this needs of another part is imported from `ingest` inside the function that uses it,
and either may be imported first.
"""
from __future__ import annotations

import hashlib
import re

from . import ai, db, mentions, numbers, people, text as tx, vectors
from .db import Json

CLAIM_KINDS = ["fact", "ask", "promise", "decision", "caveat", "disagreement", "open", "rule"]
STRENGTHS = ["strong", "moderate", "mixed", "weak"]

#: What a named thing may be (217-02): `named.py` keeps each as an item of kind `thing`.
NAMED_TYPES = ("organisation", "product", "project", "place", "event", "other")

XRAY_INSTRUCTIONS = """You read one item for Synapse, a personal memory, and return its X-ray, its judgement links, its tier, sensitivity, area and silos, any standing rules and the people its text names, in one answer.

The X-ray (never a summary):
- gist: the item's answer in one sentence, at most {words} words.
- claims: flat, one sentence each, at most {words} words, about {n} of them (at least {lo}, at most {hi}). Doubts are claims of their own. Kinds: fact, ask (someone asks someone for something), promise (someone commits to something), decision, caveat, disagreement, open (something not settled), rule (a standing instruction meant to hold for every future case, such as "from now on, copy Elena on invoices" or "always reply to her alone"; a one-off request about this piece of work is an ask, never a rule). Strength: strong, moderate, mixed or weak. Each claim has q, a quote copied word for word from the item that it rests on, short, exactly as written; a claim whose quote is not in the item is thrown away. who and to are first names, lower case. due is a date as YYYY-MM-DD or "". open is true for an ask or promise not yet done. when is the day the claim's event happens or happened, as YYYY-MM-DD, only when the item says or plainly implies it (a meeting "on Friday" in a mail dated Monday 3 March is 2025-03-07), else "". until is YYYY-MM-DD only for a fact that holds just for a while and says so (a door code for this week, staying in Sofia until Friday, a price valid to the end of the month), else "".

Judgement links: only to the numbered CANDIDATES, by their number. Types: about (the item is about that topic, person or task), follows_up (continues it without being a reply), continues (the same conversation as that earlier item, such as a reply to it or the next message between the same people on the same matter, when nothing else ties them), contradicts (says the opposite on some claim), updates (gives a new value for the very same thing a candidate said, so the candidate's statement is no longer true: a new date, a new price, a decision changed; never a newer detail, a count, a later event or another part on the same topic, which can be true beside it: that is follows_up; claim names the claim of this item that gives the new value). Strength weak, medium or strong. At most {links}. claim is the index of the claim it rests on, or -1. Do not link to a candidate merely because it shares a word.
topics: at most 2 topics the item is about; fewer is fine, and none is right when nothing lasting applies. A topic is a broad, lasting subject or area of work that many items will be about over months, the way a person would file things: such as onboarding, fundraising, hiring, legal, or a named project. Never an event, a date, a single meeting or call, a person, an organisation (people and organisations are contacts, linked on their own), a one-off piece of work, or two subjects joined in one name. EXISTING TOPICS and PROPOSED TOPICS list the names already in use: whenever one of them fits, use it with its exact name, and propose a new short name (1 to 3 words) only when none does.
topics_refused: the narrower names you considered and did not propose, each with why (such as: a single meeting, a person, an organisation, a date, two subjects). Usually short or empty.
sensitivity: normal, private, or special, with a short reason. special only for a real person's own health, money (their own accounts, pay, debts, bank or card details), legal matters (their own case, dispute or fine) or intimate life. private: personal but not special, such as private contact details, account or workspace ids, sign-ins, another person's ordinary life. normal: everything else, including technical, build and design documents, mock-ups and examples with made-up data (an invoice in a demo is not anyone's money), business pricing and work, and general research about law, health or money that is not about a real person's own case.
tier: important, normal or junk, and tier_why: one line of at most {tier_words} words, in plain English, saying what decided it, such as "Irena, a known contact, asks for approval of the logo pages for a task." important: something the owner is likely to act on or ask about later, such as a person they deal with writing about something real, a thread they are in, work on a task or project, or their own notes, rules, decisions and plans. normal: worth finding by meaning later, but not something they are likely to act on, such as general information, a message of little weight, a receipt or account notice. junk: newsletters, marketing, automatic notifications and bulk mail nobody will ask about; a junk item is never linked or searched by meaning, so choose junk only when it is clearly bulk or automatic. SIGNALS, when given, were gathered by code: facts about the item, never verdicts; weigh them with the text. When torn between two tiers, choose the higher.
rules: indexes of claims that are standing instructions.
terms: words or names the owner uses with a private meaning (a project nickname, an internal name), with what each means. Usually none.
recheck: only when EXISTING LINKS are listed: for each, keep, change (with the new type and strength) or drop.
named: the things the text names besides people (people go under people_mentioned): organisations, companies, products, services, projects, places and events with a name of their own, each once, with its name as written, its type and q, a short quote of the item where it is named, word for word. Not topics, not common nouns, not the owner's own task numbers. Usually a few; none is fine.
title: a plain title of about 3 to 10 words, in the item's own language, saying what the item is, the way a person would file it (such as "Quote for the new office chairs" or "Irena asks to move Friday's call"). Not its first words, no addresses, no quote marks.
silos: which of the owner's silos the item belongs to, each by its exact name from SILOS (the parts of their life they keep apart, with what each covers): the one it is about, several only when it is plainly about each, and an empty list when the item does not say. Decide by what it is about, never by who wrote it, and never name a silo that is not listed.
area: the broad part of the owner's life or work the item belongs to, as a short name (such as a company or client by its name, Team, Family, Home, Health, Money, or a product the owner builds). An area is what the item is about, never how it arrived or what kind of thing it is: never Email, Mail, Inbox, Messages, Chat, Tasks, Projects, Files, Documents, Attachments, Calendar, Notes or the like, even when every item so far came the same way. EXISTING AREAS lists the dataset's areas and the new names already proposed for one: choose the one that fits this item best, with its exact name, and prefer the most specific one that fits over a broad one. Propose a new short name of 1 to 3 words only when none of them fits, and leave it empty when nothing in the item says which part of the owner's life or work it belongs to.
"""
# People mentioned (4 October 2026, Q21 kept open): raw material only, see `mentions`.
XRAY_INSTRUCTIONS += mentions.INSTRUCTIONS

XRAY_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "gist", "claims", "links", "topics", "topics_refused", "sensitivity", "sensitivity_why",
                 "tier", "tier_why", "rules", "terms", "recheck", "area", "silos", "named"] + list(mentions.FIELDS),
    "properties": {
        "title": {"type": "string"},
        "area": {"type": "string"},
        "silos": {"type": "array", "items": {"type": "string"}},
        "gist": {"type": "string"},
        "claims": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["c", "k", "s", "q", "who", "to", "due", "open", "when", "until"],
            "properties": {"c": {"type": "string"}, "k": {"type": "string", "enum": CLAIM_KINDS},
                           "s": {"type": "string", "enum": STRENGTHS}, "q": {"type": "string"},
                           "who": {"type": "array", "items": {"type": "string"}},
                           "to": {"type": "array", "items": {"type": "string"}},
                           "due": {"type": "string"}, "open": {"type": "boolean"},
                           "when": {"type": "string"}, "until": {"type": "string"}}}},
        "named": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "type", "q"],
            "properties": {"name": {"type": "string"}, "type": {"type": "string", "enum": list(NAMED_TYPES)},
                           "q": {"type": "string"}}}},
        "links": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["target", "type", "strength", "claim", "why"],
            "properties": {"target": {"type": "integer"},
                           "type": {"type": "string", "enum": list(numbers.JUDGEMENT_TYPES)},
                           "strength": {"type": "string", "enum": ["weak", "medium", "strong"]},
                           "claim": {"type": "integer"}, "why": {"type": "string"}}}},
        "topics": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "strength"],
            "properties": {"name": {"type": "string"},
                           "strength": {"type": "string", "enum": ["weak", "medium", "strong"]}}}},
        "topics_refused": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "why"],
            "properties": {"name": {"type": "string"}, "why": {"type": "string"}}}},
        "sensitivity": {"type": "string", "enum": ["normal", "private", "special"]},
        "sensitivity_why": {"type": "string"},
        "tier": {"type": "string", "enum": ["junk", "normal", "important"]},
        "tier_why": {"type": "string"},
        "rules": {"type": "array", "items": {"type": "integer"}},
        "terms": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["term", "meaning"],
            "properties": {"term": {"type": "string"}, "meaning": {"type": "string"}}}},
        "recheck": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["link", "verdict", "type", "strength", "why"],
            "properties": {"link": {"type": "integer"},
                           "verdict": {"type": "string", "enum": ["keep", "change", "drop"]},
                           "type": {"type": "string", "enum": list(numbers.JUDGEMENT_TYPES)},
                           "strength": {"type": "string", "enum": ["weak", "medium", "strong"]},
                           "why": {"type": "string"}}}},
        **mentions.SCHEMA,
    },
}

#: What the X-ray call decides beside the X-ray itself (D82): its tier, sensitivity, area and, since 12 October
#: 2026, its silos (`rouh/silos.py`). `xray_instructions(False)` and `xray_schema(False)` ask without them, which
#: only the benchmark of 4 October 2026 does, to measure what asking for them adds.
ATTRIBUTE_FIELDS = ("tier", "tier_why", "sensitivity", "sensitivity_why", "area", "silos")
XRAY_TIER = {"junk": 0, "normal": 1, "important": 2}


def xray_instructions(attributes: bool = True, people: bool = True) -> str:
    """`people=False` leaves out the people mentioned, which only the measurement of 4 October 2026 does."""
    text = XRAY_INSTRUCTIONS
    if not people:
        text = "\n".join(line for line in text.split("\n") if not line.startswith(mentions.FIELDS))
        text = text.replace(" and the people its text names,", ",")
    if attributes:
        return text
    lines = [line for line in text.split("\n") if not line.startswith(("tier:", "sensitivity:", "area:", "silos:"))]
    return "\n".join(lines).replace(", its tier, sensitivity, area and silos,", "")


def xray_schema(attributes: bool = True, people: bool = True) -> dict:
    drop = (ATTRIBUTE_FIELDS if not attributes else ()) + (mentions.FIELDS if not people else ())
    if not drop:
        return XRAY_SCHEMA
    return {**XRAY_SCHEMA, "required": [k for k in XRAY_SCHEMA["required"] if k not in drop],
            "properties": {k: v for k, v in XRAY_SCHEMA["properties"].items() if k not in drop}}


def one_call(item: dict, s) -> dict:
    """Which of the item's attributes its X-ray call decides (D82), worked out by code before any call.

    An item gets an X-ray when it is not a person or a topic and has at least `xray_min_words` words.
    Its tier and sensitivity then come from that one call, unless Tune switches the separate calls
    back on to compare. An item with no X-ray keeps the tier call (D80) and the suggestions (D75)."""
    n_words = tx.words(item.get("body") or "")
    gets = item["kind"] not in ("person", "topic", "thing") and n_words >= int(s.xray_min_words)
    return {"gets_xray": gets, "tier": gets and not s.xray_split_tier,
            "sensitivity": gets and not s.xray_split_sensitivity}


def xray_prompt(ds: dict, item: dict, candidates: list[dict], older: list[dict], s, *, content: str, target: int,
                hi: int, editing: dict | None = None, signals: str = "", attributes: bool = True,
                people: bool = True) -> dict:
    """The X-ray call's instructions and text, as `xray_call` sends them (and the benchmark of 4 October
    2026). `signals` are code's tier signals (D80), given when this call decides the tier (D82)."""
    from .ingest import _candidate_line, _item_head, area_line, area_list, silos_line, topic_choices

    shown = topic_choices(ds["id"], item["id"], s)
    lines = [_candidate_line(i + 1, c["item"]) for i, c in enumerate(candidates)]
    base = len(candidates)
    for j, c in enumerate(older):
        lines.append(f"[{base + j + 1}] an older claim in \"{c['title']}\": {tx.claim_line(c['claim'])}")
    existing = ""
    if editing and editing.get("links"):
        existing = "\n\nEXISTING LINKS (re-check each):\n" + "\n".join(
            f"[L{i + 1}] {l['type']} {l['dst_title'] or l['dst_kind']} (strength {l['strength']:.2f})"
            for i, l in enumerate(editing["links"]))
    areas = area_list(ds["id"], item["id"], s) if attributes else []
    rules = source_rules_for(s, item.get("source") or "")
    if rules:
        signals = (signals + "\n" if signals else "") + (
            "OWNER'S RULES FOR ITEMS FROM THIS SOURCE (follow them for tier: an item a skip rule covers is junk; "
            "an item a keep rule covers is at least normal):\n" + "\n".join(f"- {r}" for r in rules))
    text = ((f"SIGNALS:\n{signals}\n\n" if signals else "") +
            f"ITEM ({_item_head(item)}):\n{content}\n\nCANDIDATES:\n" + ("\n".join(lines) or "none") +
            "\n\nEXISTING TOPICS: " + ("; ".join(t["name"] for t in shown["topics"]) or "none") +
            "\n\nPROPOSED TOPICS (not topics yet): " + ("; ".join(t["name"] for t in shown["proposals"]) or "none") +
            ("\n\nEXISTING AREAS: " + ("; ".join(area_line(a) for a in areas) or "none yet") if attributes else "")
            + ("\n\nSILOS: " + silos_line(ds) if attributes else "")
            + existing)
    instructions = xray_instructions(attributes, people).format(
        words=s.claim_words, n=target, lo=int(s.claims_min), hi=hi, links=int(s.judgement_links_max),
        tier_words=int(s.tier_reason_words), me=owner_first_name(ds))
    return {"instructions": instructions, "text": text, "shown": shown, "areas": areas,
            "schema": xray_schema(attributes, people)}


#: The words the owner may use for a source in `source_rules`, and the sources they mean (217-02).
SOURCE_WORDS = {
    "mail": ("gmail", "mail"), "email": ("gmail", "mail"), "gmail": ("gmail",),
    "calendar": ("gcal",), "gcal": ("gcal",), "files": ("rouh-file",), "file": ("rouh-file",),
    "workspace": ("rouh-file",), "chats": ("rouh-chat",), "chat": ("rouh-chat",), "cards": ("rouh-card",),
    "tasks": ("rouh-task",), "slack": ("slack",), "meetings": ("meeting-library",),
    "contacts": ("icloud",), "jobs": ("jobs",), "notes": ("rouh-memory", "lab"), "thoughts": ("rouh-thoughts",),
}


def source_rules_for(s, source: str) -> list[str]:
    """The owner's keep and skip rules for one source (`source_rules`), each as they wrote it, without its
    source word; "all:" or "everything:" rules go to every source."""
    out = []
    src = str(source or "").strip().lower()
    for line in str(s.get("source_rules", "") or "").splitlines():
        head, sep, rule = line.partition(":")
        if not sep or not rule.strip():
            continue
        word = head.strip().lower()
        if word in ("all", "every source", "everything") or src in SOURCE_WORDS.get(word, (word,)):
            out.append(" ".join(rule.split())[:300])
    return out[:12]


def owner_first_name(ds: dict) -> str:
    """The owner as the people-mentioned instructions name them: only counted when named (Q21)."""
    return (people.owner_name_of(ds).split() or ["the owner"])[0]


#: A long document's section, about this many tokens (D8).
SECTION_TOKENS = 2000
#: What a section's reading says beyond its gist and claims, kept on the X-ray so an unchanged section's reading
#: is whole when it is taken again: the people and things it names (`mentions.merge`, `_named`).
SECTION_KEPT = ("named", "people_mentioned", "unattributed_identifiers")


def section_hash(part: str) -> str:
    """A section's words, as one short key: the same words give the same key."""
    return hashlib.sha256(" ".join(part.split()).encode("utf-8")).hexdigest()[:20]


def _ends_here(unit: str) -> bool:
    """Whether a section may end after this paragraph, decided by its own words (one in three), so the same
    paragraph ends a section in every version of the document."""
    return int(hashlib.sha256(" ".join(unit.split()).encode("utf-8")).hexdigest()[:8], 16) % 3 == 0


def sections_of(body: str, size: int = SECTION_TOKENS) -> list[str]:
    """A long document cut into sections of about `size` tokens, at paragraphs, where each cut is placed by the
    paragraphs themselves rather than by a running count from the top (task 182, step 182-36). A section ends
    before a heading or after a paragraph `_ends_here` picks, once it holds half of `size`, and always before it
    would pass one and a half times `size`; a paragraph longer than `size` is cut at sentences on its own. So an
    edit (a paragraph added at the top of an `AGENTS.md`, say) changes the sections around it only: the cuts
    after it fall where they fell before, and those sections are not read again (`xray_call`). Until then a
    long file was cut every 2,000 tokens from the top, and every section was read again on every change."""
    units: list[str] = []
    for para in (p.strip() for p in re.split(r"\n\s*\n", body or "")):
        if not para:
            continue
        units.extend(tx.passages(para, size, 0) if tx.tokens(para) > size else [para])
    out: list[str] = []
    now: list[str] = []
    held = 0
    for u in units:
        n = tx.tokens(u) + 1
        if now and (held + n > size * 1.5 or (u.lstrip().startswith("#") and held >= size / 2)):
            out.append("\n\n".join(now))
            now, held = [], 0
        now.append(u)
        held += n
        if held >= size / 2 and _ends_here(u):
            out.append("\n\n".join(now))
            now, held = [], 0
    if now:
        out.append("\n\n".join(now))
    return out


#: What a reading may write as its answer, beside its thinking's own room (`ai.THINKING_ROOM`): a ceiling, never a
#: target, and only what is written is paid for. The longest seen over 2,900 real readings on 28 December 2026 was
#: about 11,000 with its thinking; at 6,000 for both, one in five had no room to finish.
ANSWER_ROOM = 12000
#: The most characters read in one go. An item of fewer than `long_doc_words` words was read only as far as its
#: 16,000th character until 29 December 2026, and what came after was never read at all; past this many it is read
#: section by section like any long document.
WHOLE_CHARS = 32000
#: A text of fewer characters than this is not cut further when its reading runs out of room.
PART_LEAST = 1200


def joined(answers: list[dict]) -> dict:
    """The answers over the parts of one text as one answer: every fact once, in the order of the text."""
    out: dict = {"gist": " ".join(g for g in ((a.get("gist") or "").strip() for a in answers) if g),
                 "claims": without_repeats([c for a in answers for c in a.get("claims") or []])}
    named, seen = [], set()
    for n in (n for a in answers for n in a.get("named") or []):
        key = tx.norm(str(n.get("name") or ""))
        if key and key not in seen:
            seen.add(key)
            named.append(n)
    out["named"] = named
    out.update(mentions.merge(answers))
    return out


def without_repeats(claims: list[dict]) -> list[dict]:
    """These claims without any that says again what an earlier one said: the same words, or the same quote with
    the same kind."""
    said, quoted = set(), set()
    out = []
    for c in claims:
        words, quote = tx.norm(c.get("c") or ""), (tx.norm(c.get("q") or ""), c.get("k"))
        again = words in said or (quote[0] and quote in quoted)
        said.add(words)
        quoted.add(quote)
        if not again:
            out.append(c)
    return out


def read_in_parts(text: str, ask) -> dict:
    """`ask(text)`, and when the model runs out of room even on its second try (`ai.generate`), the text cut in
    two, each part read by itself (and cut again if need be), and the answers joined. Any other failure, or a text
    too short to cut, is raised."""
    try:
        return ask(text)
    except ai.Unanswered as exc:
        parts = halves(text) if exc.why == "cut" else []
        if not parts:
            raise
        return joined([read_in_parts(p, ask) for p in parts])


def halves(text: str) -> list[str]:
    """A text cut in about two at a paragraph, else at a line, a sentence, a space, or anywhere; [] for one too
    short to cut."""
    if len(text) < PART_LEAST:
        return []
    middle = len(text) // 2
    for at in (r"\n\s*\n", r"\n", r"(?<=[.!?])\s+", r"\s+"):
        cuts = [m.end() for m in re.finditer(at, text) if len(text) * 0.2 < m.end() < len(text) * 0.8]
        if cuts:
            cut = min(cuts, key=lambda c: abs(c - middle))
            break
    else:
        cut = middle
    return [p for p in (text[:cut].strip(), text[cut:].strip()) if p]


def no_longer_than(parts: list[str], most: int = WHOLE_CHARS) -> list[str]:
    """These parts, with any of more than `most` characters cut until none is: words are what `sections_of` counts,
    and a table or a line of code can be one very long word."""
    out = []
    for p in parts:
        out.extend(no_longer_than(halves(p), most) if len(p) > most else [p])
    return out


def xray_call(ds: dict, item: dict, candidates: list[dict], older: list[dict], s, trace, owner,
              *, editing: dict | None = None, signals: str = "") -> tuple[dict, dict]:
    from .ingest import area_line, model_sensitivity

    body = item.get("body") or ""
    n_words = tx.words(body)
    target = max(int(s.claims_min), min(int(s.claims_max), int(round(n_words / max(1, int(s.claims_per_words))))))
    sections, section_people = [], []

    def ask_part(part: str, label: str) -> dict:
        # Its own use on the Models page (217-02), and only what a section's reading is used for: its gist,
        # claims, people and named things, never the item's tier, sensitivity, area or silos.
        return ai.generate(
            model=s.section_model, name="section_xray", purpose="xray_section", trace=trace, items=[item["id"]],
            owner=owner, instructions=xray_instructions(attributes=False).format(
                words=s.claim_words, n=int(s.claims_max), lo=2, hi=int(s.claims_max), links=0,
                tier_words=int(s.tier_reason_words), me=owner_first_name(ds)),
            text=f"ITEM SECTION {label}:\n{part}\n\nCANDIDATES: none",
            schema=xray_schema(attributes=False), max_tokens=ANSWER_ROOM)

    def read_sections(parts: list[str]) -> str:
        """Every part X-rayed by itself; the text the whole is then read from."""
        # Never one left blank by a reading that failed (`reread.py`): only one that said it holds nothing.
        before = {x["h"]: x for x in (editing or {}).get("sections") or [] if isinstance(x, dict) and x.get("h")
                  and (x.get("gist") or x.get("claims") or x.get("nothing"))}
        for i, part in enumerate(parts):
            h = section_hash(part)
            was = before.get(h)
            if was is not None:
                sections.append({"n": i + 1, "gist": was.get("gist", ""), "claims": was.get("claims") or [], "h": h,
                                 **{k: was[k] for k in (*SECTION_KEPT, "nothing") if was.get(k)}, "kept": True})
                section_people.append({k: was.get(k) or [] for k in SECTION_KEPT})
                continue
            got = read_in_parts(part, lambda t, i=i: ask_part(t, f"{i + 1} of {len(parts)}"))
            sections.append({"n": i + 1, "gist": got.get("gist", ""), "claims": got.get("claims") or [], "h": h,
                             **{k: got[k] for k in SECTION_KEPT if got.get(k)},
                             **({} if got.get("gist") or got.get("claims") else {"nothing": True})})
            section_people.append(got)
        doc_text = "\n".join(f"Section {x['n']}: {x['gist']}" for x in sections)
        return f"DOCUMENT (in {len(parts)} sections), section gists:\n{doc_text}\n\nBEGINNING:\n{body[:6000]}"

    def ask_whole(content: str) -> tuple[dict, dict]:
        asked = xray_prompt(ds, item, candidates, older, s, content=content, target=target,
                            hi=int(s.claims_max) if not sections else int(s.doc_claims_max), editing=editing,
                            signals=signals)
        return asked, ai.generate(model=s.helper_model, name="xray", purpose="xray", trace=trace,
                                  items=[item["id"]] + [c["item_id"] for c in candidates], owner=owner,
                                  instructions=asked["instructions"], text=asked["text"], schema=XRAY_SCHEMA,
                                  max_tokens=ANSWER_ROOM)

    split = False
    if n_words > int(s.long_doc_words) or len(body) > WHOLE_CHARS:
        # A long document: X-rayed per section, then once as a whole (D8). A section an edit left as it was is
        # not read again: its reading is taken from the X-ray before (`sections_of`, task 182, step 182-36).
        content = read_sections(no_longer_than(sections_of(body, SECTION_TOKENS)))
        target = int(s.doc_claims_max)
    else:
        content = body
    try:
        asked, got = ask_whole(content)
    except ai.Unanswered as exc:
        parts = halves(body) if exc.why == "cut" and not sections else []
        if not parts:
            raise
        # Out of room twice over the whole text: its parts are read by themselves, and the whole from what they
        # said. The facts are the parts', every one of them, below: the last reading would pick a few of them and
        # say them again in other words.
        split, target = True, int(s.doc_claims_max)
        asked, got = ask_whole(read_sections(parts))
    if split:
        got["claims"] = without_repeats([c for x in sections for c in x["claims"]]) or got.get("claims") or []
    shown, areas, text, instructions = asked["shown"], asked["areas"], asked["text"], asked["instructions"]
    xray = {"x": 1, "gist": got.get("gist", ""), "claims": got.get("claims") or [],
            "about": [t["name"] for t in got.get("topics") or []], "said_at": str(item.get("said_at") or ""),
            "_links": got.get("links") or [], "_topics": got.get("topics") or [],
            "_topics_refused": got.get("topics_refused") or [], "_topics_shown": shown, "_rules": got.get("rules") or [],
            "_terms": got.get("terms") or [], "_recheck": got.get("recheck") or [],
            "_model_tier": got.get("tier"), "_tier_why": got.get("tier_why", ""), "_title": got.get("title", ""),
            "_sens": got.get("sensitivity"), "_sens_why": got.get("sensitivity_why", ""), "_model": got.get("_model"),
            "_area": got.get("area", ""), "_silos": got.get("silos"), "_areas_shown": areas,
            "_cost": got.get("_cost", 0.0), "_ms": got.get("_ms", 0),
            "_named": [n for x in section_people + [got] for n in (x.get("named") or [])]}
    if not xray["gist"].strip() and not xray["claims"]:
        # Read, and the answer whole, but nothing in it to keep: said on the item, so it is never taken for one whose
        # reading failed (`reread.py`), and it goes by its own name.
        xray["nothing"] = True
        xray["gist"] = (item.get("title") or "").strip() or tx.first_sentence(body, int(s.claim_words))
    # People its text names (Q21 open): checked and kept as data, never linked or made into anyone.
    xray["_mentions"] = mentions.check(item.get("raw") or body, mentions.merge(section_people + [got]),
                                       model=got.get("_model") or s.helper_model)
    if sections:
        xray["sections"] = sections
    out = {"model": got.get("_model"), "asked_claims": target, "candidates_shown": len(candidates),
           "sections": len(sections), "split_for_room": split, "sections_kept": sum(1 for x in sections if x.get("kept")),
           "areas_shown": [area_line(a) for a in areas],
           "topics_shown": [t["name"] for t in shown["topics"]],
           "proposals_shown": [t["name"] for t in shown["proposals"]],
           "older_claims_shown": len(older), "prompt_chars": len(text) + len(instructions),
           "signals_shown": bool(signals),
           "answer": {k: v for k, v in got.items() if not k.startswith("_")}}
    out["sensitivity"] = model_sensitivity(item, got)
    out["people_mentioned"] = xray["_mentions"]
    return xray, out


def xray_tier(xray: dict, s) -> dict:
    """The tier the X-ray call decided (D82), with its reason, as the tier call's answer is shaped (D80)."""
    said = xray.get("_model_tier")
    words = int(s.tier_reason_words)
    why = " ".join(str(xray.get("_tier_why") or "").replace(chr(0x2014), " - ").split())
    why = " ".join(why.split()[:words + 10]) if why else "the model gave no reason"
    if said not in XRAY_TIER:
        return {"tier": 1, "said": said or "", "by": "none", "model": xray.get("_model") or "",
                "why": f"the X-ray call gave no tier ({said!r}), so tier 1 until it is asked again"}
    return {"tier": XRAY_TIER[said], "said": said, "why": why, "by": "xray_call", "backend": "openai",
            "model": xray.get("_model") or s.helper_model}


def quote_check(item: dict, xray: dict, s) -> tuple[dict, dict]:
    raw = item.get("raw") or ""
    kept, dropped = [], []
    for c in xray.get("claims") or []:
        if tx.quote_found(c.get("q", ""), raw):
            kept.append(c)
        else:
            dropped.append(c)
    total = len(kept) + len(dropped)
    rejected = bool(total) and len(dropped) > total * float(s.quote_reject_share)
    info = {"claims": total, "kept": len(kept), "dropped": [{"c": c.get("c"), "q": c.get("q")} for c in dropped],
            "rejected": rejected,
            "rule": f"over {int(float(s.quote_reject_share) * 100)}% failing rejects the X-ray"}
    # Claims keep their index into the kept list; links name claims by that index.
    index_map, n = {}, 0
    for i, c in enumerate(xray.get("claims") or []):
        if c in kept:
            index_map[i] = n
            n += 1
    xray["_claim_map"] = index_map
    if rejected:
        xray["claims"] = []
        xray["rejected"] = f"{len(dropped)} of {total} quotes were not in the item, so it falls back to raw (D10)"
    else:
        xray["claims"] = kept
    xray["dropped"] = len(dropped)
    return xray, info


def write_xray(ds: dict, item: dict, xray: dict, s, trace, owner) -> dict:
    from .ingest import _now

    stored = {k: v for k, v in xray.items() if not k.startswith("_")}
    by = {"model": xray.get("_model") or s.helper_model, "asked": s.helper_model, "at": _now().isoformat(),
          "purpose": "xray", "cost": None}
    db.run("UPDATE synapse.item SET xray = %s::jsonb, xray_by = %s::jsonb, xray_dropped = %s WHERE id = %s",
           (Json(stored), Json(by), int(xray.get("dropped") or 0), item["id"]))
    db.run("DELETE FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND from_xray", (ds["id"], item["id"]))
    if not stored.get("claims") and not stored.get("gist"):
        return {"passage": False}
    joined = (stored.get("gist") or "") + "\n" + "\n".join(tx.claim_line(c) for c in stored.get("claims") or [])
    # The X-ray passage sits beside the text pieces, marked by from_xray and with no seq.
    db.run("INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, from_xray) VALUES "
           "(%s, %s, NULL, %s, to_tsvector('english', %s) || to_tsvector('synapse.bg', %s) || "
           "to_tsvector('simple', %s), true)", (ds["id"], item["id"], joined, joined, joined, joined))
    passage = db.value("SELECT id FROM synapse.passage WHERE dataset_id = %s AND item_id = %s AND from_xray",
                       (ds["id"], item["id"]))
    vectors.store(ds, [{"id": passage, "text": joined}], trace=trace, purpose="embed_xray", items=[item["id"]],
                  owner=owner)
    return {"passage": True, "text": joined, "model": by["model"]}
