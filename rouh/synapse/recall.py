"""A question, from the words asked to the answer with citations (D36 to D50, D56, D59).

1. **Understand** (D50): the answer model, with the map and the rules in front of
   it, writes the search query and its filters. It is the turn's first request;
   there is no separate planning call.
2. **Embed** the query, **search** words and meaning, fuse (D36).
3. Optionally **rerank** the top 100 with a decision model, fused as a third list (D70).
4. **Seeds**: 20, the search's best in its order (diversity, D47, is off since
   attempt 35); in a background pack about an incoming item, the fixed order
   of D56 first: open asks and promises between its sender and the owner,
   recent threads on the same subjects, the topic layers, the sender's profile.
5. **Walk** (D41 to D45, D71), frame by frame.
6. **Pack** (D46): grouped by how each item was reached, open asks and promises
   first, compact lines numbered [1], [2] for this answer only (D11, D23).
7. **Rules** (D59): every rule attached to what is in play, never searched: the account's own, and those
   for the context item, the pack's own people and tasks, and what the pack's items are in or from. Each is
   numbered after the pack, so an answer can cite the rule it follows like any item (attempt 32).
8. **Checkpoint** (D50): the answer model reads the pack and answers, opens up to
   3 raw items, or searches again; a decision model asks in shadow whether the
   pack was enough, and nothing acts on it (D72).
9. **Answer**, citing [n]; code checks every number was in the pack, and writes
   down which items were shown and which were used (D57).

Choosing the seeds (3 and 4) is in `recall_ranking.py` and building the pack (6) in `recall_pack.py`; the run,
the rules, the checkpoint and the answer are here, with every name the other two had here.
"""
from __future__ import annotations

import concurrent.futures
import re
import time

from . import ai, datasets, db, mapping, people, personrefs, search, taskrefs, text as tx, vectors
from .db import Json
from .recall_pack import (  # noqa: F401 - run's own, and names of this module's before they moved
    ABOUT_SOURCES, BARE_CHARS, FIT_SPARE, NEWER_FROM_TOP, NEWER_MOST, NOT_READ, SIDECAR, SOURCE_LIST,
    _fitted, _newer_items, _without_replaced, as_of_pack, build_pack, owner_breaks_ties, own_words, word_weights,
    wholly_replaced, with_evidence)
from .recall_ranking import (  # noqa: F401 - the same
    _asked_about, _boost_ids, _by_rank, _context_seeds, _mmr, _named_people, _seed_rerank, _silo_first,
    choose_seeds)
from .trace import Trace
from .walk import Walk, facts_of

UNDERSTAND_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["query", "kinds", "why", "map_enough"],
    "properties": {"query": {"type": "string"},
                   "kinds": {"type": "array", "items": {"type": "string"}},
                   "why": {"type": "string"},
                   "map_enough": {"type": "boolean"}},
}

UNDERSTAND_INSTRUCTIONS = (
    "Write the search query Synapse should run for this question: the words and names most likely to appear in "
    "what answers it, in the owner's own words from the map where they apply. kinds may narrow it (mail, note, "
    "doc, task, event, person, topic, layer), or be empty. map_enough is true only when the MAP alone answers "
    "the question fully and exactly (such as which areas there are, or what is active now), so no search is "
    "needed; when in doubt it is false.")

#: Without the map (`map_on` off, D85) there is nothing that could be enough without a search.
UNDERSTAND_NO_MAP = (
    "Write the search query Synapse should run for this question: the words and names most likely to appear in "
    "what answers it. kinds may narrow it (mail, note, doc, task, event, person, topic, layer), or be empty. "
    "map_enough is always false.")

ANSWER_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["action", "open", "query", "answer", "cited", "enough_why"],
    "properties": {"action": {"type": "string", "enum": ["answer", "open", "recall"]},
                   "open": {"type": "array", "items": {"type": "integer"}},
                   "query": {"type": "string"},
                   "answer": {"type": "string"},
                   "cited": {"type": "array", "items": {"type": "integer"}},
                   "enough_why": {"type": "string"}},
}

ANSWER_INSTRUCTIONS = """You are Rouh, answering {owner} from Synapse, their memory. You are given the MAP (what areas exist and what is active), the RULES that apply (always follow them), and a PACK of items found for this question, each numbered [n] for this answer only. The RULES are numbered after the pack: when what you say, or what you do, comes from a rule, cite its number like an item's.

Decide one of three things:
- answer: answer from the pack. Cite every fact with the number of the item it comes from, like [3] or [2][5]. Never cite a number that is not in the pack. Kinds in capitals (ASK, PROMISE, OPEN, CAVEAT) are doubts and asks worth saying.
- open: when the answer depends on an item's exact words, ask to open up to {raw} items' raw text by number.
- recall: when the pack is about the wrong thing or too thin, give a narrower or different search query.
The GIST and claim lines are Synapse's summary of an item and leave out exact details: links, IDs, codes, numbers, amounts, times, seats, addresses, names in lists, contract clauses. WORDS are an item's whole text; PASSAGES are only the parts of a long item that matched the question. So before you say an item does not hold something, look in its WORDS, and if it shows only PASSAGES or nothing of its own words, open it. Say that Synapse has nothing on it, citing nothing, only when neither the pack nor what you opened holds the answer.
You may open or recall at most {extra} more times; after that you must answer. Put the numbers you used in cited. enough_why says in one line why the pack was or was not enough. Plain language, no em dashes."""


def _understood(**asked) -> dict:
    """The search query the model writes; an answer that cannot be used leaves the question as it was asked."""
    try:
        return ai.generate(**asked)
    except ai.Unanswered as exc:
        return {"why": str(exc)}


def _owner(ds):
    return datasets.owner_of(ds)


def rules_in_play(ds: dict, asker: str, context_item: dict | None, gathered_ids: list[str]) -> list[dict]:
    """Every rule attached to what is in play, plus the account-wide ones (D59).

    In play is the context item and what it is from, in or about, and the pack's first 40 items, each itself
    and what it is in or from. The items themselves count since attempt 32: before, only what they link to
    did, so a pack holding a contact never loaded the rule written for that contact (their default address)."""
    targets = set()
    if context_item:
        targets.add(context_item["id"])
        for l in db.rows("SELECT dst FROM synapse.link WHERE dataset_id = %s AND src = %s AND type IN ('from', 'in', 'about')",
                         (ds["id"], context_item["id"])):
            targets.add(l["dst"])
    first = [str(g) for g in gathered_ids[:40]]
    if first:
        targets |= set(first)
        for l in db.rows("SELECT DISTINCT dst FROM synapse.link WHERE dataset_id = %s AND src = ANY(%s::uuid[]) "
                         "AND type IN ('in', 'from')", (ds["id"], first)):
            targets.add(l["dst"])
    readers = search.readers_for(asker)
    rules = db.rows(
        "SELECT DISTINCT i.id, i.title, i.body, i.meta, (i.meta->>'scope') AS scope, i.stored_at FROM synapse.item i "
        "LEFT JOIN synapse.link l ON l.dataset_id = i.dataset_id AND l.src = i.id AND l.type = 'rule_for' "
        "WHERE i.dataset_id = %s AND i.kind = 'rule' AND i.deleted_at IS NULL AND "
        # A rule kept to written or spoken replies is how a turn of Rouh's replies, not an answer's (`rules.MODES`).
        "coalesce(i.meta->>'mode', '') = '' AND "
        # One turned off on the Rules page is told to nothing (`rules.set_on`).
        "coalesce(i.meta->>'off', 'false') <> 'true' AND "
        # Only a rule that reaches Synapse's answers (`rules.reach`): none with a place in a conversation's
        # prompt or a condition only a conversation turn has, and none kept to other work by its own `in`.
        "NOT i.meta ? 'place' AND (coalesce(i.meta->'when', '{}'::jsonb) - 'in') = '{}'::jsonb AND "
        "(NOT coalesce(i.meta->'when', '{}'::jsonb) ? 'in' OR i.meta->'when'->'in' ? 'synapse') AND "
        f"{search.readable_sql('i')} AND (i.meta->>'scope' = 'account' OR l.dst = ANY(%s::uuid[]))",
        (ds["id"], readers, [str(t) for t in targets] or ["00000000-0000-0000-0000-000000000000"]))
    # The account's own first, then those for something in play, each in the order they were written.
    rules.sort(key=lambda r: (r.get("scope") != "account", str(r.get("stored_at") or ""), str(r["id"])))
    names: dict = {}
    if rules:
        for t in db.rows("SELECT l.src, t.title FROM synapse.link l JOIN synapse.item t ON t.id = l.dst "
                         "WHERE l.dataset_id = %s AND l.src = ANY(%s::uuid[]) AND l.type = 'rule_for' ORDER BY t.title",
                         (ds["id"], [r["id"] for r in rules])):
            names.setdefault(t["src"], []).append(t["title"])
    return [{"id": r["id"], "text": r["body"] or r["title"], "title": r["title"],
             "account": r.get("scope") == "account",
             "for": "the whole account" if r.get("scope") == "account" else ", ".join(names.get(r["id"], []))}
            for r in rules]


def run(ds: dict, question: str, *, asker: str | None = None, context_item_id: str | None = None,
        mode: str = "live", override: dict | None = None, by: str = "page", label: str = "",
        answer: bool = True, query_id: str | None = None, engaged: bool = True, silo: str = "",
        understand: bool | None = None, handed: bool = False) -> dict:
    """One question, all of it written down. Returns the query row's id and what it found.

    `answer` has Synapse's own answer model answer it, through the checkpoint (the Synapse chat and the lab).
    `understand` has the answer model write the search query first; with Synapse's answer unless said.
    `handed` is for a model that reads the pack itself (`synapse_query` in Rouh's other chats, the benchmark's
    retrieval passes): the pack is fitted to `handed_tokens`, the rules for what it found counted in, and
    `handed_text` is what that model is given (24 October 2026).

    `silo` (a silo's key) puts that silo's items first among the seeds and leaves the rest after them
    (`_silo_first`); an asker limited to some silos (`in:<keys>:<id>`, `rouh/silos.py`) reads only those,
    and gets no map, which names areas of every silo."""
    from .. import silos

    s = datasets.settings(ds, override)
    owner = _owner(ds)
    asker = people.asker_id(ds, asker)
    limit = silos.split(asker)[0]
    limited = "" if limit is None else (silos.said(ds["user_id"], ds["org_id"], limit) if limit else "no silo")
    prefer = silo if silo in silos.keys(ds["user_id"], ds["org_id"]) else ""
    people.ensure_values(ds)
    question = " ".join((question or "").split())[:2000]
    ctx = None
    if context_item_id:
        from .ingest import get_item
        ctx = get_item(ds["id"], context_item_id)
    mode = "background" if mode == "background" else "live"
    trace = Trace(ds["id"], "query", f"Question: {question[:120]}", by=by)
    if query_id:
        db.run("UPDATE synapse.query SET trace_id = %s WHERE id = %s", (trace.id, query_id))
    else:
        query_id = db.value(
            "INSERT INTO synapse.query (dataset_id, question, context_item, asker, mode, by, label, settings, trace_id, engaged) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s) RETURNING id",
            (ds["id"], question, ctx["id"] if ctx else None, asker, mode, by, label, Json(override or {}), trace.id,
             engaged))
    began = time.time()
    result: dict = {"query": query_id, "trace": trace.id}
    try:
        with trace.step("map_rules", "The map and the account-wide rules, loaded before anything (D14, D59)"
                        if s.map_on else "No map: the map is switched off for this question (D85)") as st:
            map_text = mapping.text_for(ds, asker) if s.map_on and not limited else ""
            st.data.update({"map": map_text if s.map_on and not limited else
                            ("(none: the asker is limited to " + limited + ")" if limited else "(off, D85)"),
                            "map_tokens": tx.tokens(map_text), "limited_to": limited, "silo_first": prefer,
                            "map_on": bool(s.map_on), "asker": asker,
                            "asker_name": people.name_of(asker),
                            "context": {"id": ctx["id"], "title": ctx["title"]} if ctx else None, "mode": mode})
        search_query = question
        map_enough = False
        tasks = None
        if understand is None:
            understand = answer
        if understand:
            with trace.step("understand", "The model writes the search query (D50, step 1)") as st:
                ctx_line = ""
                if ctx:
                    ctx_line = "\nCONTEXT ITEM (the question is asked about it):\n" + tx.compact("c", ctx, raw_chars=1500)
                got = _understood(model=s.answer_model, name="understand", purpose="understand", trace=trace, owner=owner,
                                  items=[ctx["id"]] if ctx else [],
                                  schema=UNDERSTAND_SCHEMA,
                                  instructions=UNDERSTAND_INSTRUCTIONS if map_text else UNDERSTAND_NO_MAP,
                                  text=(f"MAP:\n{map_text}\n\n" if map_text else "") + f"QUESTION: {question}{ctx_line}",
                                  max_tokens=600)
                search_query = (got.get("query") or question).strip() or question
                # The rewrite helps a question that names nothing ("which of my calendars has Rouh been given")
                # and loses the anchor of one that does ("what's going on with 58", "Who is Sam?"), so a
                # question that names a task by number or a person is searched as asked (attempt 46).
                if s.plain_when_named and search_query != question:
                    readers = search.readers_for(asker)
                    tasks = taskrefs.resolve(ds, question, readers) if s.task_numbers else []
                    names = [] if tasks else personrefs.names_someone(ds, question, readers=readers,
                                                                      me=people.me(ds))
                    if tasks or names:
                        st.data.update({"rewrite": search_query, "as_asked_because": (
                            "it names task " + ", ".join(str(x["number"]) for x in tasks)) if tasks
                            else "it names " + ", ".join(names[:5])})
                        search_query = question
                # The map alone answers it: no search when `map_skip_search` allows it, and the checkpoint can
                # still search if it was wrong (D85). The model's verdict is kept on the step either way.
                said_enough = bool(map_text) and bool(got.get("map_enough")) and not ctx
                # Only an answer can come from the map alone; a model reading the pack itself gets a search.
                map_enough = said_enough and bool(s.map_skip_search) and answer
                st.data.update({"query": search_query, "kinds": got.get("kinds") or [], "why": got.get("why"),
                                "model": got.get("_model"), "map_said_enough": said_enough,
                                "map_enough": map_enough})
        if map_enough:
            result.update(_map_only(ds, query_id, trace, search_query, s))
            rules_text, numbered = _rules_step(ds, asker, ctx, [], s, trace, start=1)
            result["pack"]["items"].extend(numbered)
            db.run("UPDATE synapse.query SET pack = %s::jsonb WHERE id = %s", (Json(result["pack"]), query_id))
            answer_out = _checkpoint_and_answer(ds, question, ctx, s, trace, owner, asker, map_text,
                                                rules_text, result["pack"], result.pop("walked"), query_id)
            result["answer"] = answer_out
            return _finish(ds, query_id, trace, s, mode, began, result, answer_out, engaged)
        pack_began = time.time()
        # A task or step the question names by its number (`taskrefs`): no search can match "seventy" to task
        # 70, so its number and title join the search query, and with them its files, steps, cards and chats are
        # found by words and meaning like anything else.
        named = tasks if tasks is not None else (
            taskrefs.resolve(ds, question, search.readers_for(asker)) if s.task_numbers else [])
        if named:
            search_query = f"{search_query} ({'; '.join(taskrefs.label(x) for x in named)})"
        # The item a live question is asked about (the mail being handled, the item open in the Synapse chat) is
        # its first seed, and its title joins the search query, so "what does she want" starts from that mail
        # (attempt 44). A background recall has its own fixed order for it (D56, `_context_seeds`).
        asked_about = _asked_about(ds, ctx, asker) if ctx and mode != "background" and s.context_first else None
        if asked_about and asked_about.get("title"):
            search_query = f"{search_query} ({asked_about['title']})"
        with trace.step("embed_query", "The query's vector (D37)") as st:
            got_q = vectors.query(ds, search_query, trace=trace, owner=owner)
            qvec, qmodel = got_q["vec"], got_q["model"]
            st.data.update({"model": qmodel, "dims": len(qvec or []),
                            "sample": [round(x, 4) for x in (qvec or [])[:8]]})
            if qvec is None:
                st.data["words_only"] = got_q["why"]
        from . import when as when_

        span = when_.window(question) if s.get("time_phrases", True) else None
        as_of = when_.as_of(question) if s.get("time_phrases", True) else None
        history = bool(as_of) or (when_.asks_history(question) if s.get("time_phrases", True) else False)
        named_ids, things = [], []
        if s.get("named_things", True):
            from . import named as named_

            named_ids, things = named_.ranked(ds["id"], question)
        with trace.step("search", "Hybrid search: words and meaning, fused by rank (D36, D38)") as st:
            found = search.hybrid(ds["id"], search_query, qvec, asker=asker, settings=s,
                                  exclude_kinds=[], depth=int(s.list_depth), model=qmodel, window=span,
                                  named=named_ids)
            if things:
                st.data["named_things"] = {"things": [t["norm"] for t in things], "items": len(named_ids)}
            if span or as_of:
                st.data["time"] = {"said": (span or {}).get("said"),
                                   "since": str((span or {}).get("since") or "") or None,
                                   "before": str((span or {}).get("before") or "") or None,
                                   "as_of": str(as_of) if as_of else None, "in_time": found.get("in_time")}
            trace.call(kind="db", purpose="hybrid_search", backend="postgresql", ms=found["ms"])
            fused = found["items"]
            details = facts_of(ds["id"], [f["item_id"] for f in fused[:int(s.rerank_candidates)]])
            st.data.update({"query": search_query, "words_query": found["query_words"], "words": found["words"],
                            "meaning": found["meaning"], "fused": len(fused), "k": s.rrf_k, "db_ms": found["ms"],
                            "top": [{"id": f["item_id"], "title": (details.get(f["item_id"]) or {}).get("title"),
                                     "kind": (details.get(f["item_id"]) or {}).get("kind"), "rrf": round(f["rrf"], 5),
                                     "ranks": f["ranks"], "scores": f["scores"]} for f in fused[:40]],
                            "asker_readers": search.readers_for(asker), "terms": found.get("terms"),
                            "checked": found.get("checked"), "dropped": found.get("dropped"),
                            "recent": found.get("recent"), "ef_search": found.get("ef_search"),
                            "named_tasks": [{"id": x["id"], "title": x["title"], "number": x["number"],
                                             "words": x["words"]} for x in named]})
        their = []
        if fused and (int(s.person_mails) > 0 or int(s.person_named_mails) > 0):
            with trace.step("named_people", "People the question names, and their own mails as seeds") as st:
                info = _named_people(ds, question, fused, details, s, qvec, qmodel, asker)
                their = info["mails"]
                st.data.update(info)
        if prefer and fused:
            with trace.step("silo_first", f"The {silos.said(ds['user_id'], ds['org_id'], [prefer])} silo first, "
                            "the rest after it") as st:
                fused, info = _silo_first(ds, fused, prefer)
                st.data.update(info)
        if s.seed_rerank and fused:
            with trace.step("rerank", "Seed rerank by a decision model, fused as a third list (D70)") as st:
                fused, info = _seed_rerank(ds, search_query, fused, s, trace, owner)
                st.data.update(info)
        with trace.step("seeds", "Seeds chosen with diversity (D42, D47)") as st:
            seeds = choose_seeds(ds, ctx, mode=mode, s=s, fused=fused, their=their, named=named, asked_about=asked_about,
                                 qvec=qvec, qmodel=qmodel, asker=asker, st=st)
        boost = _boost_ids(ds, ctx)
        with trace.step("walk", "The budgeted best-first walk (D41 to D45)") as st:
            rare = search.rare_lexemes(found.get("lexemes") or [], int(found.get("n_passages") or 0),
                                       int(s.walk_words_df)) if float(s.walk_words) > 0 else []
            w = Walk(ds, search_query, qvec, asker=asker, s=s, mode=mode, trace=trace, owner=owner, boost_ids=boost,
                     qmodel=qmodel, rare=rare)
            if w.ahead > 1:
                # What the search step has just read of its best items is not read again.
                w.facts.update(details)
            w.seed(seeds)
            walked = w.run()
            trace.call(kind="db", purpose="walk_lookups", backend="postgresql", ms=walked["db_ms"])
            st.data.update({k: walked[k] for k in ("stop", "tokens", "budget", "expansions", "db_ms", "ms")})
            st.data["rare_words"] = rare
            st.data["gathered"] = len(walked["gathered"])
            st.data["frames"] = len(walked["frames"])
            st.data["decisions"] = walked["decisions"]
        with trace.step("pack", "The pack: grouped, open asks first, numbered for this answer (D46, D11, D23)") as st:
            gathered, left_out = with_evidence(ds, walked["gathered"], question)
            fit = 0
            if handed and int(s.handed_tokens) > 0:
                # The rules for what it found are handed with it and never cut, so the pack makes room for them.
                theirs = [r for r in rules_in_play(ds, asker, ctx, [g["id"] for g in gathered]) if not r["account"]]
                fit = max(1, int(s.handed_tokens) - HANDED_HEAD - sum(tx.handed(_rule_line(99, r)) + 1 for r in theirs))
            pack = build_pack(ds, gathered, walked["titles"], s=s, query=search_query, qvec=qvec,
                              qmodel=qmodel, asker=asker, fit=fit, as_of=as_of, history=history,
                              weights=word_weights(found.get("lexemes"), int(found.get("n_passages") or 0))
                              if float(s.get("pack_match", 0.0) or 0.0) > 0 else None)
            st.data.update({"items": len(pack["items"]), "tokens": pack["tokens"], "handed": pack["handed"],
                            "fit": fit or None, "text": pack["text"], "left_out": left_out})
            if fit:
                # What the walk gathered before the pack was fitted, so a measure can tell an item never found
                # from one found and cut (task 85, item 3).
                pack["gathered"] = [g["id"] for g in gathered]
        ms_pack = int((time.time() - pack_began) * 1000)
        in_pack = [it["id"] for it in pack["items"]] if fit else [g["id"] for g in gathered]
        rules_text, numbered = _rules_step(ds, asker, ctx, in_pack, s, trace, start=len(pack["items"]) + 1)
        # The rules are numbered after the pack and listed with its items, so a citation of one is checked like
        # any other; the pack's text is unchanged, since the rules are told to the answer under RULES.
        pack["items"].extend(numbered)
        db.run("UPDATE synapse.query SET walk = %s::jsonb, pack = %s::jsonb, ms_pack = %s WHERE id = %s",
               (Json({"frames": walked["frames"], "stop": walked["stop"], "titles": walked["titles"],
                      "seeds": seeds, "budget": walked["budget"], "tokens": walked["tokens"],
                      "expansions": walked["expansions"], "decisions": walked["decisions"]}),
                Json(pack), ms_pack, query_id))
        result.update({"pack": pack, "ms_pack": ms_pack, "stop": walked["stop"]})
        answer_out = {}
        if answer:
            answer_out = _checkpoint_and_answer(ds, question, ctx, s, trace, owner, asker, map_text, rules_text, pack,
                                                walked, query_id)
            result["answer"] = answer_out
        return _finish(ds, query_id, trace, s, mode, began, result, answer_out, engaged)
    except Exception as exc:
        db.run("UPDATE synapse.query SET status = 'failed', answer = %s::jsonb WHERE id = %s",
               (Json({"error": f"{type(exc).__name__}: {exc}"}), query_id))
        trace.finish("failed", error=f"{type(exc).__name__}: {exc}")
        raise


#: Room kept in `handed_tokens` for the line `synapse_query` puts above the pack, and the labels around it.
HANDED_HEAD = 120
RULES_HEAD = "Rules for what it found (always follow them; cite by number):"


def _rule_line(n, r) -> str:
    """One rule as it is numbered: a rule written in lines or a list keeps them, each set in under its number."""
    return f"[{n}] " + str(r["text"]).replace("\n", "\n    ") + f" (for {r['for']})"


def handed_text(pack: dict) -> str:
    """What a model reading a question's pack itself is handed: the pack's lines, numbered, and the rules for
    what it found, numbered after them. The account's own rules are in every turn already, so not here."""
    text = str(pack.get("text") or "")
    theirs = [it["lines"] for it in pack.get("items") or [] if it.get("kind") == "rule" and not it.get("account")]
    return (text or "nothing") + (("\n" + RULES_HEAD + "\n" + "\n".join(theirs)) if theirs else "")


def _rules_step(ds, asker, ctx, gathered_ids, s, trace, *, start: int) -> tuple[str, list[dict]]:
    """The rules in play as the answer is told them, numbered from `start`, and each as a pack item."""
    with trace.step("rules", "Rules attached to what is in play, always loaded and numbered after the pack (D59)") as st:
        rules = rules_in_play(ds, asker, ctx, gathered_ids)
        lines, items = [], []
        for k, r in enumerate(rules):
            n = start + k
            line = _rule_line(n, r)
            lines.append(line)
            items.append({"n": n, "id": r["id"], "title": " ".join(str(r["title"] or r["text"]).split())[:120],
                          "kind": "rule", "score": 0.0, "group": "rules in play", "path": [],
                          "route": "a rule for the whole account" if r["account"] else f"a rule for {r['for']}",
                          "account": r["account"], "lines": line, "tokens": tx.tokens(line)})
        rules_text = "\n".join(lines)
        st.data.update({"rules": rules, "tokens": tx.tokens(rules_text), "numbered_from": start,
                        "budget": int(s.rules_account_tokens) + int(s.rules_item_tokens),
                        "over_budget": tx.tokens(rules_text) > int(s.rules_account_tokens) + int(s.rules_item_tokens),
                        "note": "Never searched, ranked, decayed or cut. Over budget, nothing is dropped; the "
                                "owner is asked to merge some."})
    return rules_text, items


def _map_only(ds, query_id, trace, search_query, s) -> dict:
    """A question the map alone answers (D85): no vector, no search, no walk, an empty pack. The checkpoint
    still sees the map and can search again (its recall action) when the map was not enough after all."""
    walked = {"gathered": [], "titles": {}, "frames": [], "stop": "the map answered it, so nothing was searched",
              "tokens": 0, "budget": int(s.budget_live), "expansions": 0, "decisions": []}
    said = ("Nothing was searched: the question looked answerable from the MAP alone. Answer from the MAP, citing "
            "nothing, or recall with a search query if the MAP does not answer it.")
    pack = {"items": [], "text": said, "tokens": tx.tokens(said)}
    with trace.step("search", "No search: the map alone answers it (D85)") as st:
        st.data.update({"query": search_query, "skipped": True,
                        "note": "The model that writes the search query said the map alone answers the question, so "
                                "nothing was searched. If the answer step finds the map was not enough, it searches "
                                "with its recall action, which shows as a checkpoint below."})
    db.run("UPDATE synapse.query SET walk = %s::jsonb, pack = %s::jsonb, ms_pack = 0 WHERE id = %s",
           (Json({**walked, "seeds": [], "skipped": True}), Json(pack), query_id))
    return {"pack": pack, "walked": walked, "ms_pack": 0, "stop": walked["stop"], "search_skipped": True}


def _finish(ds, query_id, trace, s, mode, began, result, answer_out, engaged) -> dict:
    with trace.step("use", "What was shown and what was used, for learning (D57)") as st:
        cited = set(answer_out.get("cited_ids") or [])
        all_items = answer_out.get("pack_items") or result["pack"]["items"]
        for rank, it in enumerate(all_items, start=1):
            db.run("INSERT INTO synapse.use (dataset_id, query_id, item_id, shown, cited, rank, path, engaged) "
                   "VALUES (%s, %s, %s, true, %s, %s, %s::jsonb, %s)",
                   (ds["id"], query_id, it["id"], it["id"] in cited, rank,
                    Json([p.get("link") for p in it.get("path") or [] if p.get("link")]), engaged))
        st.data.update({"shown": len(all_items), "cited": len(cited), "engaged": engaged,
                        "note": "Learning counts only questions a person asked, never background packs or "
                                "evaluation runs (D57)."})
    total = int((time.time() - began) * 1000)
    expires = None
    if mode == "background":
        expires = int(s.pack_days)
    db.run("UPDATE synapse.query SET status = 'done', ms_total = %s, cost_usd = %s, answer = %s::jsonb, "
           "expires_at = CASE WHEN %s::int IS NULL THEN NULL ELSE now() + make_interval(days => %s::int) END "
           "WHERE id = %s", (total, round(trace.cost, 6), Json(answer_out), expires, expires, query_id))
    trace.finish("done", ms_pack=result.get("ms_pack"), ms_total=total, items=len(result["pack"]["items"]),
                 cited=len(answer_out.get("cited_ids") or []))
    result.update({"ms_total": total, "cost": trace.cost})
    return result


def _checkpoint_and_answer(ds, question, ctx, s, trace, owner, asker, map_text, rules_text, pack, walked, query_id):
    items = list(pack["items"])
    by_n = {it["n"]: it for it in items}
    opened_text: list[str] = []
    more_items: list[dict] = []
    rounds = []
    extra_left = int(s.extra_recalls)
    shadow_future = None
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)

    def shadow(pack_text, pack_items):
        from django.db import connection
        try:
            facts = facts_of(ds["id"], [i["id"] for i in pack_items])
            ceiling = "normal"
            rank = {"normal": 0, "private": 1, "unlabelled": 1, "special": 2}
            for f in facts.values():
                if rank.get(f.get("sensitivity"), 1) > rank.get(ceiling, 0):
                    ceiling = f.get("sensitivity")
            return ai.decide("checkpoint_shadow", f"QUESTION: {question}\n\nPACK:\n{pack_text[:24000]}",
                             [ai.Noul("enough", "Is what is in this pack enough to answer the question?")],
                             ceiling=ceiling, settings=s, trace=trace, items=[i["id"] for i in pack_items], owner=owner)
        finally:
            connection.close()
    if ai.backend_for("checkpoint_shadow", s) != "off":
        shadow_future = pool.submit(shadow, pack["text"], items)
    final = {}
    for round_no in range(int(s.extra_recalls) + 2):
        must = extra_left <= 0
        ctx_line = ("\n\nCONTEXT ITEM:\n" + tx.compact("c", ctx, raw_chars=2000)) if ctx else ""
        text = (f"MAP:\n{map_text}\n\nRULES:\n{rules_text or 'none'}\n\nQUESTION (asked by {datasets.principal(people.name_of(asker))}): {question}{ctx_line}"
                f"\n\nPACK:\n{pack['text'] if round_no == 0 else _pack_text(items)}" +
                ("\n\nOPENED RAW ITEMS:\n" + "\n\n".join(opened_text) if opened_text else "") +
                ("\n\nYou must answer now." if must else ""))
        with trace.step("checkpoint" if round_no == 0 else f"checkpoint_{round_no + 1}",
                        "The checkpoint: answer, open raw items, or search again (D50)" if round_no == 0 else
                        f"Checkpoint again, round {round_no + 1} (D50)") as st:
            got = ai.generate(model=s.answer_model, name="answer", purpose="answer", trace=trace, owner=owner,
                              items=[i["id"] for i in items], schema=ANSWER_SCHEMA, max_tokens=3000,
                              instructions=ANSWER_INSTRUCTIONS.format(owner=people.owner_name_of(ds) or "the owner",
                                                                      raw=int(s.raw_open_max), extra=max(0, extra_left)),
                              text=text)
            action = got.get("action") if not must else "answer"
            st.data.update({"action": action, "model": got.get("_model"), "enough_why": got.get("enough_why"),
                            "open": got.get("open"), "query": got.get("query")})
            rounds.append({"action": action, "why": got.get("enough_why")})
            if action == "open" and got.get("open"):
                for n in (got.get("open") or [])[:int(s.raw_open_max)]:
                    it = by_n.get(int(n))
                    if not it:
                        continue
                    row = db.row("SELECT raw, title FROM synapse.item WHERE dataset_id = %s AND id = %s", (ds["id"], it["id"]))
                    raw = (row or {}).get("raw") or ""
                    cut = " ".join(raw.split()[:int(int(s.raw_open_tokens) / 1.3)])
                    opened_text.append(f"[{n}] {row.get('title') if row else ''}:\n{cut}")
                st.data["opened"] = [int(n) for n in (got.get("open") or [])[:int(s.raw_open_max)]]
                extra_left -= 1
                continue
            if action == "recall" and got.get("query"):
                extra_left -= 1
                q2 = got["query"]
                got_q2 = vectors.query(ds, q2, trace=trace, owner=owner)
                qvec2 = got_q2["vec"]
                found = search.hybrid(ds["id"], q2, qvec2, asker=asker, settings=s, depth=int(s.list_depth),
                                      exclude_ids=[i["id"] for i in items], model=got_q2["model"])
                fb = max((f["rrf"] for f in found["items"][:int(s.seeds)]), default=1.0) or 1.0
                w = Walk(ds, q2, qvec2, asker=asker, s=s, mode="live", trace=trace, owner=owner, qmodel=got_q2["model"],
                         budget=int(s.budget_live) * 2)
                w.gathered_ids = {i["id"] for i in items}
                w.seed([{"id": f["item_id"], "R": f["rrf"] / fb, "why": "search again"} for f in found["items"][:int(s.seeds)]])
                more = w.run()
                extra = build_pack(ds, more["gathered"], more["titles"], start=len(items) + 1, s=s, query=q2,
                                   qvec=qvec2, qmodel=got_q2["model"], asker=asker)
                items.extend(extra["items"])
                for it in extra["items"]:
                    by_n[it["n"]] = it
                st.data.update({"searched_again": q2, "added": len(extra["items"]), "stop": more["stop"],
                                "budget": int(s.budget_live) * 2})
                more_items.extend(extra["items"])
                more_text = "\n".join(i["lines"] for i in more_items)
                db.run("UPDATE synapse.query SET pack = jsonb_set(pack, '{more}', %s::jsonb) WHERE id = %s",
                       (Json({"items": more_items, "text": more_text, "tokens": tx.tokens(more_text)}), query_id))
                continue
            final = got
            break
    words = final.get("answer") or ""
    cited_n = set(int(n) for n in final.get("cited") or [])
    cited_n |= {int(n) for n in re.findall(r"\[(\d+)\]", words)}
    valid = {n for n in cited_n if n in by_n}
    invalid = sorted(cited_n - valid)
    with trace.step("answer", "The answer, its citations checked by code (D23)") as st:
        st.data.update({"answer": words, "cited": sorted(valid), "not_in_pack": invalid,
                        "used": [{"n": n, "title": by_n[n]["title"], "id": by_n[n]["id"]} for n in sorted(valid)],
                        "rounds": rounds})
    shadow_out = None
    if shadow_future is not None:
        with trace.step("checkpoint_shadow", "Checkpoint shadow: a decision model's guess, logged only (D72)") as st:
            try:
                got = shadow_future.result(timeout=60)
                a = (got.get("answers") or {}).get("enough") or {}
                did = rounds[0]["action"] if rounds else "answer"
                shadow_out = {"p_enough": a.get("p_yes"), "backend": got.get("backend"), "why": got.get("why"),
                              "fallback": got.get("fallback"), "main_model_did": did,
                              "would_act": (a.get("p_yes") is not None and
                                            ((1 - a["p_yes"]) >= float(s.checkpoint_act)))}
                st.data.update(shadow_out)
            except Exception as exc:  # noqa: BLE001
                st.data["error"] = str(exc)
    pool.shutdown(wait=False)
    return {"text": words, "cited": sorted(valid), "not_in_pack": invalid,
            "cited_ids": [by_n[n]["id"] for n in sorted(valid)],
            "used": [{"n": n, "title": by_n[n]["title"], "id": by_n[n]["id"]} for n in sorted(valid)],
            "rounds": rounds, "shadow": shadow_out, "pack_items": [{"n": i["n"], "id": i["id"], "title": i["title"],
                                                                    "path": i.get("path")} for i in items]}


def _pack_text(items: list[dict]) -> str:
    """The pack's lines, without the rules, which the answer is told under RULES."""
    return "\n".join(i["lines"] for i in items if i.get("kind") != "rule")


def why_item(ds: dict, query_id: str, item_id: str) -> dict:
    """Why an item was or was not in a question's pack: its path, or where it fell out."""
    q = db.row("SELECT * FROM synapse.query WHERE dataset_id = %s AND id = %s", (ds["id"], query_id))
    if not q:
        return {"ok": False, "why": "no such question"}
    from .ingest import get_in_scope
    item = get_in_scope(ds, item_id) or {}
    out = {"item": item.get("title"), "question": q["question"], "asker": q["asker"],
           "asker_name": people.name_of(q["asker"])}
    pack = q.get("pack") or {}
    inside = [i for i in (pack.get("items") or []) + ((pack.get("more") or {}).get("items") or []) if i["id"] == item_id]
    if inside:
        it = inside[0]
        out.update({"in_pack": True, "n": it["n"], "group": it.get("group"), "score": it.get("score"),
                    "route": it.get("route") or "a search seed", "cited": item_id in ((q.get("answer") or {}).get("cited_ids") or [])})
    else:
        out["in_pack"] = False
    readable = db.value(f"SELECT count(*) FROM synapse.item i WHERE i.dataset_id = ANY(synapse.scope(%s)) AND i.id = %s "
                        f"AND {search.readable_rule_sql('i')}",
                        (ds["id"], item_id, search.readers_for(q["asker"]), search.readers_for(q["asker"])))
    if not readable:
        rd = db.value("SELECT array_agg(principal) FROM synapse.reader WHERE item_id = %s", (item_id,)) or []
        out["reason"] = (f"{people.name_of(q['asker'])} may not read it: its readers are "
                         f"{', '.join(people.name_of(r) for r in rd)}"
                         f"{' and it is special' if item.get('sensitivity') == 'special' else ''}"
                         f"{' and no model has read it yet' if item.get('sensitivity') == 'unlabelled' else ''} (D38, D60).")
        return out
    if item.get("kind") == "rule":
        out["reason"] = ("Rules are never searched; they load whenever what they govern is in play, and are numbered "
                         "after the pack (D59).")
        return out
    frames = (q.get("walk") or {}).get("frames") or []
    seen_as = []
    for fr in frames:
        if fr.get("kind") == "seeds":
            for sd in fr.get("seeds") or []:
                if sd["id"] == item_id:
                    seen_as.append({"frame": 0, "as": "seed", "score": sd["score"]})
        for nb in fr.get("neighbours") or []:
            if nb["id"] == item_id:
                seen_as.append({"frame": fr["n"], "as": "neighbour", "score": nb["score"], "kept": nb["kept"],
                                "why": nb["why"], "R": nb["R"], "P": nb["P"], "H": nb["H"], "pi": nb["pi"],
                                "link": nb.get("link")})
    out["seen"] = seen_as
    if not out.get("in_pack"):
        stop = (q.get("walk") or {}).get("stop")
        if not seen_as:
            out["reason"] = ("Search did not rank it among the seeds and no link from anything the walk opened "
                             f"reached it before the walk stopped ({stop}).")
        else:
            last = seen_as[-1]
            out["reason"] = (f"The walk reached it (score {last['score']}) but "
                             + (f"did not queue it: {last['why']}." if not last.get("kept") else
                                f"stopped before taking it out of the queue: {stop}."))
    return out
