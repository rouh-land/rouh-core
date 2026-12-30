"""A question's evidence pack (`recall.run`): which of the walk's items go in, their own words, and the numbered
lines the answer cites.

Moved whole out of `recall.py`, which calls it and keeps every one of these names. It only reads the
database. The rules in play are numbered after the pack by `recall._rules_step`."""
from __future__ import annotations

import re

from . import ai, datasets, db, search, text as tx
from .walk import facts_of

#: The question's words a passage is matched by, at most: its rarest.
MATCH_WORDS = 16


def word_weights(terms: list[dict] | None, n_passages: int) -> list[dict]:
    """The question's rarest lexemes that some passage holds, each with its share of the question: its idf over
    the sum of theirs, so "the" and "what" weigh next to nothing and a passage holding them all scores 1."""
    held = sorted((t for t in terms or [] if int(t["df"]) > 0), key=lambda t: (int(t["df"]), t["lexeme"]))[:MATCH_WORDS]
    idfs = [search.idf(int(t["df"]), n_passages) for t in held]
    total = sum(idfs)
    return [{"lexeme": t["lexeme"], "weight": w / total} for t, w in zip(held, idfs)] if total > 0 else []


#: How well a passage `p` matches the question, 0 to 2: its closeness in meaning, scaled as the walk scales it
#: (`walk.relevance_of_cos`), and the share of the question's words it holds (`word_weights`).
_MATCH = ("(coalesce(CASE WHEN %s::halfvec IS NOT NULL AND p.vec IS NOT NULL AND p.embed_model = ANY(%s) THEN "
          "  greatest(0, least(1, (1 - (p.vec <=> %s::halfvec) - %s) / %s)) END, 0) "
          " + (SELECT coalesce(sum(t.w), 0) FROM unnest(%s::tsquery[], %s::float8[]) AS t(q, w) WHERE p.words @@ t.q))")


def _match_params(s, qvec, qmodel: str | None, weights: list[dict]) -> tuple:
    v = db.vec(qvec) if qvec is not None else None
    lo = float(s.r_low)
    return (v, list(ai.space(qmodel or "")), v, lo, max(1e-6, float(s.r_high) - lo),
            [search.tsquery_term(w["lexeme"]) for w in weights], [w["weight"] for w in weights])


def by_match(ds: dict, gathered: list[dict], s, qvec, qmodel: str | None, weights: list[dict]) -> list[dict]:
    """The walk's items, scored for the pack by how well their best passage matches the question as well as by
    the walk (`pack_match`, attempt 110). The walk's own score is mostly an item's class, its age and how it was
    reached, which is right for where to look next and less so for what to show. Junk, and what is superseded,
    replaced or expired, stays marked down."""
    share = float(s.get("pack_match", 0.0) or 0.0)
    if share <= 0 or len(gathered) < 2:
        return gathered
    got = {r["item_id"]: float(r["match"]) for r in db.rows(
        "SELECT p.item_id, max(" + _MATCH + ") AS match FROM synapse.passage p "
        "WHERE p.dataset_id = ANY(synapse.scope(%s)) AND p.item_id = ANY(%s::uuid[]) GROUP BY p.item_id",
        (*_match_params(s, qvec, qmodel, weights), ds["id"], [g["id"] for g in gathered]))}

    def match(g) -> float:
        why = g.get("prior") or {}
        down = min(1.0, float(why.get("tier_prior", 1.0)) / max(1e-6, float(s.prior_normal)))
        for k in ("superseded", "replaced_by_dreaming", "expired"):
            down *= float(why.get(k, 1.0))
        return got.get(g["id"], 0.0) * down

    top, best = max(g["score"] for g in gathered), max(match(g) for g in gathered)
    if best <= 0:
        return gathered
    return [dict(g, score=(1 - share) * g["score"] + share * top * match(g) / best) for g in gathered]


def own_words(ds: dict, gathered: list[dict], facts: dict, s, query: str = "", qvec=None,
              qmodel: str | None = None, weights: list[dict] | None = None) -> dict[str, str]:
    """Each pack item's own words, under its X-ray lines (D46, revised 4 October 2026).

    The X-ray keeps the gist and the claims, never an exact link, ID, card number,
    seat or clause, so an answer from X-ray lines alone says "nothing on it" about
    what the item plainly says. Best-scored items first, while `pack_words_tokens`
    lasts: a short item whole, a long one's passages that best match the question
    (meaning and words). An item with no claims already shows its text, so it only
    gets more of it. A meeting's transcript is passages of their own beside its
    text (`meetings.py`): its best ones come under its words, however short they are.
    `weights` (`word_weights`), when given, picks the passages by the question's words weighted by how rare
    each is; without it every "the" of the question counts as much as a name."""
    budget = int(s.pack_words_tokens)
    short = int(s.pack_words_short_chars)
    per_item = int(s.pack_passages_per_item)
    ids = [g["id"] for g in sorted(gathered, key=lambda g: -g["score"]) if g["id"] in facts]
    if budget <= 0 or not ids:
        return {}
    raws = {r["id"]: r for r in db.rows(
        "SELECT id, kind, length(coalesce(raw, '')) AS n, CASE WHEN length(coalesce(raw, '')) <= %s THEN raw END AS raw "
        "FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) AND id = ANY(%s::uuid[])", (short, ds["id"], ids))}
    long_ids = [i for i in ids if (raws.get(i) or {}).get("n", 0) > short or (raws.get(i) or {}).get("kind") == "meeting"]
    best: dict[str, list[dict]] = {}
    if long_ids and per_item > 0 and weights is not None:
        for r in db.rows(
                "SELECT * FROM (SELECT m.*, row_number() OVER (PARTITION BY item_id, part ORDER BY score DESC, seq) AS nth "
                " FROM (SELECT p.item_id, p.part, p.seq, p.text, " + _MATCH + " AS score FROM synapse.passage p "
                "  WHERE p.dataset_id = ANY(synapse.scope(%s)) AND p.item_id = ANY(%s::uuid[]) AND NOT p.from_xray) m) n "
                "WHERE nth <= %s ORDER BY item_id, score DESC",
                (*_match_params(s, qvec, qmodel, weights), ds["id"], long_ids, per_item)):
            best.setdefault(r["item_id"], []).append(r)
    elif long_ids and per_item > 0:
        v = db.vec(qvec) if qvec is not None else None
        got = db.rows(
            "WITH q AS (SELECT CASE WHEN numnode(plainto_tsquery('english', %s) || plainto_tsquery('simple', %s)) > 0 "
            "  THEN replace((plainto_tsquery('english', %s) || plainto_tsquery('simple', %s))::text, '&', '|')::tsquery "
            "  END AS w) "
            "SELECT p.item_id, p.part, p.seq, p.text, "
            " coalesce(CASE WHEN %s::halfvec IS NOT NULL AND p.vec IS NOT NULL AND p.embed_model = ANY(%s) "
            "   THEN 1 - (p.vec <=> %s::halfvec) END, 0) "
            " + coalesce(CASE WHEN q.w IS NOT NULL THEN ts_rank_cd(p.words, q.w) END, 0) AS score "
            "FROM synapse.passage p, q WHERE p.dataset_id = ANY(synapse.scope(%s)) AND p.item_id = ANY(%s::uuid[]) "
            "AND NOT p.from_xray ORDER BY p.item_id, score DESC",
            (query, query, query, query, v, list(ai.space(qmodel or "")), v, ds["id"], long_ids))
        for r in got:
            # Up to `per_item` of each part: a meeting's transcript is counted apart from its text.
            if sum(1 for p in best.setdefault(r["item_id"], []) if p.get("part") == r.get("part")) < per_item:
                best[r["item_id"]].append(r)
    out, used = {}, 0
    present = set(ids)
    for i in ids:
        f, r = facts[i], raws.get(i) or {}
        has_claims = bool(((f.get("xray") or {}).get("claims")))
        heard = [p for p in best.get(i) or [] if p.get("part")] if r.get("raw") is not None else []
        if r.get("raw") is not None:
            text = " ".join((r["raw"] or "").split())
            if (not text or (not has_claims and len(text) <= 900)) and not heard:
                continue
            block = "    WORDS: " + text if text and (has_claims or len(text) > 900) else ""
            if heard:
                # A meeting: what was said that best matches the question, from its transcript.
                parts = sorted(heard, key=lambda p: p["seq"] or 0)
                block += ("\n" if block else "") + (
                    f"    FROM THE TRANSCRIPT ({len(parts)} passages picked for the question):\n" +
                    "\n".join("    ... " + " ".join(p["text"].split()) + " ..." for p in parts))
        elif best.get(i):
            parts = sorted(best[i], key=lambda p: (p.get("part") or "", p["seq"] or 0))
            block = (f"    PASSAGES ({len(parts)} picked for the question, of {r['n']} characters):\n" +
                     "\n".join("    ... " + " ".join(p["text"].split()) + " ..." for p in parts))
        else:
            continue
        block = _without_replaced(block, f, present)
        cost = tx.tokens(block)
        if used + cost > budget:
            continue
        out[i] = block
        used += cost
    return out


def _without_replaced(block: str, f: dict, present: set) -> str:
    """An item's own words with the sentence each replaced claim rests on left out (217-02), when the item that
    replaced it is in the pack: the old value never reaches the answer through the quoted words either."""
    notes = f.get("_notes") or {}
    claims = (f.get("xray") or {}).get("claims") or []
    for i, n in notes.items():
        if n.get("note") != "replaced" or str(n.get("by_item")) not in present or not (0 <= i < len(claims)):
            continue
        q = " ".join(str(claims[i].get("q") or "").split())
        if len(q) < 6 or q not in block:
            continue
        # The whole sentence the quote is in, from the last sentence end or label before it to the next end.
        at = block.index(q)
        starts = [block.rfind(mark, 0, at) + len(mark) for mark in (". ", "\n", "WORDS: ", "... ", "? ", "! ")
                  if block.rfind(mark, 0, at) >= 0]
        start = max(starts) if starts else 0
        ends = [e + 1 for e in (block.find(". ", at + len(q)), block.find("\n", at + len(q))) if e >= 0]
        end = min(ends) if ends else len(block)
        block = block[:start] + "[a sentence a newer item replaced]" + block[end:]
    return block


#: How many newer items a pack brings in because they replaced a claim of an item in it (D93), and from how
#: many of its best-scored items: a replaced claim of an item far down the pack is not worth another item's room.
NEWER_MOST = 5
NEWER_FROM_TOP = 5


def _newer_items(ds: dict, gathered: list[dict], facts: dict, principals: list[str] | None) -> list[dict]:
    """Items not in the pack that a night of dreaming says replaced a claim of one that is, and that the asker
    may read: brought in just after the item they replaced, so the current value is there to cite."""
    have = {g["id"] for g in gathered}
    score = {g["id"]: g["score"] for g in gathered}
    top = {g["id"] for g in sorted(gathered, key=lambda g: -g["score"])[:NEWER_FROM_TOP]}
    wanted: dict[str, float] = {}
    for item_id, f in facts.items():
        if item_id not in top:
            continue
        for n in (f.get("_notes") or {}).values():
            by = str(n.get("by_item") or "")
            if n.get("note") == "replaced" and by and by not in have:
                wanted[by] = max(wanted.get(by, 0.0), float(score.get(item_id, 0.0)))
    if not wanted:
        return []
    ok = {r["id"] for r in db.rows(
        "SELECT id FROM synapse.item i WHERE i.dataset_id = ANY(synapse.scope(%s)) AND i.id = ANY(%s::uuid[]) "
        "AND i.deleted_at IS NULL AND " + search.readable_sql("i"),
        (ds["id"], list(wanted), principals or search.readers_for(datasets.me(ds))))}
    ranked = sorted((i for i in wanted if i in ok), key=lambda i: -wanted[i])[:NEWER_MOST]
    return [{"id": i, "branch": "__newer__", "score": wanted[i] * 0.999, "path": []} for i in ranked]


#: Rouh's own bookkeeping beside a workspace's files: what a task or a page is, never what it says.
SIDECAR = re.compile(r"(^|/)(\.object\.json|[^/]*\.xray\.json|_tasks\.md)$")
#: A page's list of the pages it read: worth a place only when the question is about sources.
SOURCE_LIST = re.compile(r"(^|/)sources\.(json|md)$")
ABOUT_SOURCES = re.compile(r"\b(sources?|links?|urls?|references?|footnotes?|cit(?:e|ed|es|ing|ations?))\b", re.I)
#: A file Synapse could not read, which it describes by its name and size alone (`master._file_words`).
NOT_READ = re.compile(r"(?s)^(?:[^\n]*\n\s*)?A (?:picture|file): [^\n]*Its contents are not read as words\.\s*$")


def with_evidence(ds: dict, gathered: list[dict], question: str) -> tuple[list[dict], list[dict]]:
    """The walk's items that have something to read, and those left out, each with why: a picture or file
    Synapse could not read, which is only its name and size; Rouh's sidecars (`.object.json`, a page's
    `.xray.json`, `_tasks.md`); and a page's list of sources, unless the question is about sources. An item
    with words of its own, a caption, or text read from a picture stays, and the walk still went through
    every one (24 October 2026)."""
    if not gathered:
        return gathered, []
    rows = {r["id"]: r for r in db.rows(
        "SELECT id, kind, source_key, CASE WHEN kind = 'file' THEN left(coalesce(body, raw, ''), 600) END AS start, "
        "meta->>'caption' AS caption FROM synapse.item WHERE dataset_id = ANY(synapse.scope(%s)) "
        "AND id = ANY(%s::uuid[])", (ds["id"], [g["id"] for g in gathered]))}
    sources_asked = bool(ABOUT_SOURCES.search(question or ""))
    kept, out = [], []
    for g in gathered:
        r = rows.get(g["id"]) or {}
        key = str(r.get("source_key") or "")
        why = ""
        if r.get("kind") == "file" and not r.get("caption") and NOT_READ.match(str(r.get("start") or "")):
            why = "a file Synapse could not read: only its name and size"
        elif key.startswith("file:") and SIDECAR.search(key):
            why = "Rouh's own bookkeeping beside the files"
        elif key.startswith("file:") and SOURCE_LIST.search(key) and not sources_asked:
            why = "a page's list of sources, and the question is not about sources"
        if why:
            out.append({"id": g["id"], "key": key, "why": why})
        else:
            kept.append(g)
    return kept, out


#: Room kept for the line that heads a group of the pack and the line breaks, in handed tokens per item.
FIT_SPARE = 4
#: What an item no model has read shows of its text when it goes in without its own words, in characters.
BARE_CHARS = 300


def _fitted(gathered: list[dict], facts: dict, fit: int, line_of, levels: tuple = (1,),
            whole_top: int = 0) -> tuple[set, dict]:
    """Which items go in, and how much of each (`line_of(g, level)`, 0 the least), so the pack stays within
    `fit` handed tokens. First every item at level 0, best-scored first, while they fit; then, for each of
    `levels` in turn, best first, each item still at 0 raised to it while that fits. On the benchmark this
    kept far more of the gold at a budget than giving each item its words in turn (24 October 2026), and more
    again when level 0 is an item's gist and first claims, and the best items get their own words before the
    others get the rest of their claims (attempt 40). The best item always goes in. Returns the items kept
    and, for each, the level it got."""
    ranked = [g for g in sorted(gathered, key=lambda g: -g["score"]) if g["id"] in facts]
    keep, used, heads, cost_at, level = [], 0, set(), {}, {}
    # The best `whole_top` items whole first (`handed_whole_top`, task 85, item 3), each while it fits.
    top = levels[0] if levels else 0
    for g in ranked[:whole_top] if top else []:
        head = tx.handed("FOUND THROUGH: " + str(g["branch"])[:60])
        cost_at[g["id"]] = tx.handed(line_of(g, 0))
        cost = tx.handed(line_of(g, top)) + FIT_SPARE + head
        if keep and used + cost > fit:
            continue
        keep.append(g)
        used += cost
        heads.add(g["branch"])
        level[g["id"]] = top
    for g in ranked:
        if g["id"] in level:
            continue
        head = 0 if g["branch"] in heads else tx.handed("FOUND THROUGH: " + str(g["branch"])[:60])
        cost_at[g["id"]] = tx.handed(line_of(g, 0))
        cost = cost_at[g["id"]] + FIT_SPARE + head
        if keep and used + cost > fit:
            continue
        keep.append(g)
        used += cost
        heads.add(g["branch"])
        level[g["id"]] = 0
    for target in levels:
        for g in keep:
            if level[g["id"]]:
                continue
            more = tx.handed(line_of(g, target)) - cost_at[g["id"]]
            if more <= 0 or used + more <= fit:
                used += max(0, more)
                level[g["id"]] = target
    return {g["id"] for g in keep}, level


def wholly_replaced(f: dict, present: set) -> bool:
    """Every claim of this item was replaced by an item that is in the pack too."""
    claims = (f.get("xray") or {}).get("claims") or []
    notes = f.get("_notes") or {}
    if not claims or len(notes) < len(claims):
        return False
    return all((notes.get(i) or {}).get("note") == "replaced" and str((notes.get(i) or {}).get("by_item")) in present
               for i in range(len(claims)))


def as_of_pack(ds: dict, gathered: list[dict], facts: dict, moment) -> list[dict]:
    """The pack as the memory stood at `moment` (`when.as_of`, 217-02).

    An item changed since is shown from the version that was current then: the earliest version saved after
    the moment holds what the item said until that change (`synapse.item_version`). A note made after the
    moment is not shown (it was not replaced yet)."""
    ids = [g["id"] for g in gathered]
    if not ids:
        return gathered
    versions = {r["item_id"]: r for r in db.rows(
        "SELECT DISTINCT ON (v.item_id) v.item_id, v.title, v.raw, v.meta, v.xray, v.version, v.made_at "
        "FROM synapse.item_version v WHERE v.dataset_id = ANY(synapse.scope(%s)) AND v.item_id = ANY(%s::uuid[]) "
        "AND v.made_at > %s ORDER BY v.item_id, v.made_at", (ds["id"], ids, moment))}
    for item_id, f in facts.items():
        v = versions.get(item_id)
        if v is not None:
            f["xray"] = v.get("xray") or {}
            f["title"] = v.get("title") or f.get("title")
            f["_as_of_version"] = v.get("version")
            f.pop("_notes", None)
        notes = f.get("_notes") or {}
        if notes:
            kept = {i: n for i, n in notes.items() if not n.get("changed_on") or str(n["changed_on"]) <= moment.date().isoformat()}
            if kept:
                f["_notes"] = kept
            else:
                f.pop("_notes", None)

    # Nothing is left out for being dated after the moment: a file's date is when it was last saved, so the
    # page that tells how things stood before a change is often dated the day of the change itself (measured
    # 4 December 2026: "before the fix on 28 November" lost its only answer that way).
    return gathered


def owner_breaks_ties(ds: dict, gathered: list[dict]) -> list[dict]:
    """Where two items in the pack actually contradict each other, the person's own words go above Rouh's.

    Petar, 4 December 2026: his "we are ordering the ax42, not the ax102" ranked seventh, below four of a task's
    documents that Rouh's jobs had written saying "DECISION: rent the AX102". He agreed to this narrowed: no
    boost of the person's words anywhere else, only this tie-break. Two items contradict when one's X-ray says
    it contradicts or updates the other (a judgement link, `ingest.write_judgement_links`) or a night of dreaming
    showed the two as a contradiction. The person's own words are a message of theirs kept as it was sent
    (`said.py`); the other side is anything else. The person's item takes a score just above the other's, and
    nothing else moves."""
    from . import said

    ids = [str(g["id"]) for g in gathered]
    if len(ids) < 2:
        return gathered
    pairs = db.rows(
        "SELECT src::text AS a, dst::text AS b FROM synapse.link WHERE dataset_id = ANY(synapse.scope(%s)) "
        "AND type IN ('contradicts', 'updates') AND src = ANY(%s::uuid[]) AND dst = ANY(%s::uuid[]) "
        "UNION SELECT old_item::text, new_item::text FROM synapse.dream_change WHERE dataset_id = %s "
        "AND kind = 'contradiction' AND state = 'shown' AND old_item = ANY(%s::uuid[]) AND new_item = ANY(%s::uuid[])",
        (ds["id"], ids, ids, ds["id"], ids, ids))
    if not pairs:
        return gathered
    involved = sorted({p["a"] for p in pairs} | {p["b"] for p in pairs})
    mine = {str(r["id"]) for r in db.rows(
        "SELECT id FROM synapse.item WHERE id = ANY(%s::uuid[]) AND source_key LIKE %s",
        (involved, "%" + said.SAID + "%"))}
    if not mine:
        return gathered
    score = {str(g["id"]): float(g["score"]) for g in gathered}
    raise_to: dict[str, float] = {}
    for p in pairs:
        for own, other in ((p["a"], p["b"]), (p["b"], p["a"])):
            if own in mine and other not in mine and score.get(own, 0.0) <= score.get(other, 0.0):
                raise_to[own] = max(raise_to.get(own, 0.0), score[other] * 1.0001 + 1e-9)
    if not raise_to:
        return gathered
    return [dict(g, score=raise_to[str(g["id"])], tie_break="the person's own words, against a contradicting item")
            if str(g["id"]) in raise_to else g for g in gathered]


def build_pack(ds: dict, gathered: list[dict], titles: dict, start: int = 1, *, s=None, query: str = "",
               qvec=None, qmodel: str | None = None, asker: str | None = None, fit: int = 0,
               as_of=None, history: bool = False, weights: list[dict] | None = None) -> dict:
    """D46: grouped by how each item was reached, open asks and promises first.

    A night of dreaming's notes are read for the asker (D86, `dreaming.annotate`): a claim replaced by an item
    in the pack is reduced to a marker naming it, and the newer item is brought in when it is not there; a
    closed ask is never under OPEN ASKS AND PROMISES; a duplicate kept as an alias is left out when its
    canonical item is in the pack. `fit`, when given, is the most handed tokens the pack's text may come to
    (`_fitted`): the best-scored items, some without their own words or with only their first claims, and
    none cut in the middle. `weights` (`word_weights`), when given with `fit`, chooses what goes in, and which
    passages of it, by how well the words match the question too (`by_match`)."""
    from . import dreaming

    principals = search.readers_for(asker) if asker else None
    if not fit or s is None:
        weights = None
    if weights is not None:
        gathered = by_match(ds, gathered, s, qvec, qmodel, weights)
    facts = facts_of(ds["id"], [g["id"] for g in gathered])
    dreaming.annotate(ds["id"], facts, principals)
    if as_of is not None:
        # The memory as it stood then (217-02): each item from the version kept then, no later notes, nothing
        # made after it, and no newer item brought in.
        gathered = as_of_pack(ds, gathered, facts, as_of)
    newer = [] if as_of is not None else _newer_items(ds, gathered, facts, principals)
    if newer:
        more = facts_of(ds["id"], [g["id"] for g in newer])
        dreaming.annotate(ds["id"], more, principals)
        facts.update(more)
        gathered = list(gathered) + newer
        titles = dict(titles, __newer__="a newer item that replaced a claim above (a night of dreaming)")
    present = {g["id"] for g in gathered}
    gathered = [g for g in gathered if not (facts.get(g["id"], {}).get("alias_of")
                                            and str(facts[g["id"]]["alias_of"]) in present)]
    if not history and (s is None or s.get("leave_out_replaced", True)):
        # Which fact is current, everywhere (217-02): an item every claim of which a newer item in the pack
        # replaced says nothing current, so it is left out, unless the question asks what used to be.
        gathered = [g for g in gathered if not wholly_replaced(facts.get(g["id"]) or {}, present)]
    if not history:
        # A temporary fact whose time has passed is left out too (217-02): kept, never deleted, and back for a
        # question about the past.
        gathered = [g for g in gathered if not tx.item_expired(facts.get(g["id"]) or {})]
    gathered = owner_breaks_ties(ds, gathered)
    words = own_words(ds, gathered, facts, s, query, qvec, qmodel, weights) if s is not None else {}

    first_claims = int(getattr(s, "handed_first_claims", 0) or 0) if s is not None else 0

    asked = tx.question_stems(query) if first_claims else set()

    def line_of(n, g, refs, level=2):
        """An item's lines: whole (level 2), with its own words; or, to fit a budget, without them (1), and with
        no more of an item no model has read than `BARE_CHARS` of its text; or less again (0), only its first
        `handed_first_claims` claims (attempt 40)."""
        f, extra = facts[g["id"]], words.get(g["id"]) if level >= 2 else None
        if level <= 0 and first_claims:
            return tx.compact(n, f, raw_chars=BARE_CHARS, refs=refs, claims_at_most=first_claims,
                              claims_for=asked)
        if level <= 1:
            return tx.compact(n, f, raw_chars=BARE_CHARS, refs=refs)
        if extra and extra.startswith("    WORDS:") and not (f.get("xray") or {}).get("claims"):
            return tx.compact(n, f, raw_chars=int(s.pack_words_short_chars), refs=refs)
        return tx.compact(n, f, refs=refs) + ("\n" + extra if extra else "")

    level: dict = {}
    if fit:
        def sized(g, at):
            # Without first claims, level 0 is an item with all its claims, as until attempt 40.
            return line_of(99, g, {}, at if first_claims or at else 1)
        keep, level = _fitted(gathered, facts, int(fit), sized, levels=(2, 1) if first_claims else (2,),
                              whole_top=int(getattr(s, "handed_whole_top", 0) or 0))
        if not first_claims:
            level = {k: v or 1 for k, v in level.items()}
        gathered = [g for g in gathered if g["id"] in keep]

    def has_open(it):
        notes = it.get("_notes") or {}
        return any(tx.is_open(c, notes.get(i)) for i, c in enumerate((it.get("xray") or {}).get("claims") or []))
    # First the order and the numbers, so a line can name the item that replaced or closed one of its claims.
    order: list[tuple[str, dict]] = []
    first = [g for g in gathered if g["id"] in facts and has_open(facts[g["id"]])]
    for g in sorted(first, key=lambda x: -x["score"]):
        order.append(("OPEN ASKS AND PROMISES", g))
    done = {g["id"] for _, g in order}
    groups: dict[str, list[dict]] = {}
    for g in gathered:
        groups.setdefault(g["branch"], []).append(g)
    ranked = sorted(groups.items(), key=lambda kv: -max(x["score"] for x in kv[1]))
    for branch, members in ranked:
        for g in sorted(members, key=lambda x: -x["score"]):
            if g["id"] not in done and g["id"] in facts:
                order.append((f"FOUND THROUGH: {titles.get(branch, 'a seed')}", g))
                done.add(g["id"])
    refs = {g["id"]: start + k for k, (_, g) in enumerate(order)}

    items, blocks, head_now = [], [], None
    for head, g in order:
        if head != head_now:
            blocks.append(head)
            head_now = head
        n, f = refs[g["id"]], facts[g["id"]]
        line = line_of(n, g, refs, level.get(g["id"], 2))
        blocks.append(line)
        entry = {"n": n, "id": g["id"], "title": f["title"], "kind": f["kind"], "score": round(g["score"], 5),
                 "group": "open asks and promises" if head.startswith("OPEN") else titles.get(g["branch"], ""),
                 "path": g["path"], "lines": line, "tokens": tx.tokens(line)}
        if not head.startswith("OPEN"):
            entry["route"] = (" → ".join([titles.get(p["from"], "")[:40] + f" ({p['type']})" for p in g["path"]])
                              if g["path"] else "a search seed")
        if f.get("_notes"):
            entry["dream_notes"] = {str(i): {"note": x["note"], "by": refs.get(str(x.get("by_item") or ""))}
                                    for i, x in f["_notes"].items()}
        items.append(entry)
    text = "\n".join(blocks)
    return {"items": items, "text": text, "tokens": tx.tokens(text), "handed": tx.handed(text)}
