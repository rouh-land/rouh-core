"""Rouh's own check of the private sections of memory (`rouh/private_memory.py`, `rouh/private_moving.py`): that nothing
ordinary ever meets what is in one, and that its owner does once it is open.

`own.py` lists it and is what runs it; nothing here registers itself. The therapy in it is made up.
"""
from __future__ import annotations

import random

from . import Written, expect

#: New each time: on a copy of a real database PostgreSQL's samples may hold the word of an earlier reading of this file.
RARE = "zorblatt" + "".join(random.choices("bcdfghjkmnpqrtvwxz", k=6))


def _least(schema) -> object:
    """The least answer a model could give to a schema."""
    of = schema or {}
    kind = of.get("type")
    kind = kind[0] if isinstance(kind, list) else kind
    if of.get("enum"):
        return of["enum"][0]
    if kind == "object" or "properties" in of or not of:
        return {k: _least(v) for k, v in (of.get("properties") or {}).items()}
    return {"array": [], "string": "", "number": 0, "integer": 0, "boolean": False}.get(kind)


def private_therapy_is_met_by_nothing_ordinary() -> None:
    import asyncio
    import json
    import logging
    import re
    import time
    from types import SimpleNamespace
    from unittest import mock

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import db_read, encryption
    from rouh import dream_journal as dj
    from rouh import dream_knows, dream_sessions, llm
    from rouh import dream_stories as ds
    from rouh import private_memory as pm
    from rouh import private_moving as mv
    from rouh.management.commands import table_sizes
    from rouh.models import DreamJournal, LLMRequest, PrivateItem, PrivateSection
    from rouh.synapse import ai, datasets, db, dreaming, ingest, recall, search

    written = Written()

    def traces() -> list[str]:
        """Every column of every table that holds the rare word, and PostgreSQL's own samples of them."""
        return written.having(RARE) + [f"pg_stats.{r['tablename']}" for r in db.rows(
            "SELECT DISTINCT tablename FROM pg_stats WHERE concat_ws(' ', most_common_vals::text, histogram_bounds::text, most_common_elems::text) ILIKE %s", (f"%{RARE}%",))]

    def refused(sql: str) -> bool:
        try:
            got = db_read.run(sql)
        except db_read.Refused:
            return True
        return not any(re.match(r"private_|dream$|dream_(journal|way|part|picture|share|id_seq|uid_once)", str(c)) for r in got["rows"] for c in r)

    def raises(kind, run) -> bool:
        try:
            run()
        except kind:
            return True
        return False

    def sorts(**k) -> dict:
        is_ = "therapy" if "my therapist said" in k["text"] else "doubtful" if "perhaps" in k["text"] else "ordinary"
        return {"is": is_, "_model": "check", "_usage": {}, "_ms": 1, "_cost": 0.0}

    me = SimpleNamespace(org_id="check-org", user_id="904")
    memory = datasets.create(me, "check private", owner_name="Alex Example")
    key = ec.generate_private_key(ec.SECP256R1())
    public = dj._b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    asked = LLMRequest.objects.count()
    put = lambda k, title, text, source="lab", kind="note": ingest.store(  # noqa: E731
        memory, {"kind": kind, "title": title, "text": text, "source": source, "source_key": k})
    with mock.patch.object(ai, "generate", sorts), mock.patch.object(ai, "can_embed", lambda m: False), \
            mock.patch.object(pm, "_memory", lambda who: memory):
        try:
            # With no lock: kept, and not read back.
            pm.save(me, f"The {RARE} comes back whenever a deadline is near.", kind="insight", title=f"The {RARE}")
            pm.save(me, f"Ask who the {RARE} looks like.", kind="thread")
            expect(traces() == [], f"a therapist's note is readable in {traces()}")
            expect(raises(pm.NoLock, lambda: pm.find(me, "", RARE)), "earlier therapy is read back with no lock")
            # A lock: what had none is sealed for it, and this Rouh's own key opens it no more.
            row = PrivateSection.objects.get(journal__user_id=me.user_id)
            DreamJournal.objects.filter(user_id=me.user_id).update(public_key=public, proof_hash=dj._hashed("p"))
            pm.lock_made(me)
            row.refresh_from_db()
            expect(row.for_lock == public and raises(encryption.CannotOpen, lambda: encryption.box().open_(row.private_key_sealed)),
                   "a section still opens without the lock its journal was given")
            expect(raises(dj.Locked, lambda: pm.find(me, "wrong", RARE)) and raises(pm.Closed, lambda: pm.find(me, "p", RARE)),
                   "a section that is shut, or asked without the proof, was read")
            # His earlier material moves, whole; the rest stays.
            said = put("t1", f"Session about the {RARE}", f"Today my therapist said the {RARE} is my father's silence. We stay with it in therapy.")
            put("t2", "Therapist", "Dr Example, psychotherapist, +359 2 000 0000, Tuesdays at ten.")
            put("t3", "A walk", "We spoke of therapy and perhaps of more.")
            put("chat:c1", "A talk", f"Therapy today: my therapist said to name the {RARE}.", source="rouh-chat", kind="doc")
            put("chat:c1:said:9", "", f"it was the {RARE} again", source="rouh-chat", kind="chat_turn")   # kept one by one: goes with its chat
            got = mv.look(memory, row, whole=True)
            expect((got["moved"], got["doubtful"], got["stays"], got["failed"]) == (2, 1, 1, 0), f"the earlier material was sorted wrongly: {got}")
            left = db.row("SELECT array_agg(source_key ORDER BY source_key) AS k FROM synapse.item WHERE dataset_id = %s AND deleted_at IS NULL AND kind IN ('note', 'doc', 'chat_turn')", (memory["id"],))
            expect(left["k"] == ["t2", "t3"], f"what stays in ordinary memory is {left}")
            expect(not ingest.store(memory, {"kind": "note", "title": "again", "text": f"The {RARE} again", "source": "lab", "source_key": "t1"})["ok"]
                   and not put("chat:c1:said:77", "", f"and the {RARE} once more", source="rouh-chat", kind="chat_turn")["ok"],
                   "a sync, or a message of a chat that moved, brings it back")
            expect(mv.look(memory, row, whole=True)["read"] == 0, "what was sorted is read again")
            # Open: the therapist finds it, and ordinary memory still does not.
            opened = pm._unseal(key, public, pm.KEY_ABOUT, pm.state(me, "p")["sealed_key"])
            pm.open_(me, "p", opened)
            found = pm.find(me, "p", RARE)
            expect({f["kind"] for f in found} == {"insight", "thread", "moved"} and len(pm.threads(me, "p")) == 1, f"the therapist does not find it: {len(found)}")
            doubtful = pm.listing(me, "p")["doubtful"]
            expect(len(doubtful) == 1, "what it was not sure of is not listed for its owner")
            mv.sort(me, "p", doubtful[0]["id"], False)
            mv.put_back(me, "p", doubtful[0]["id"])
            expect(len(pm.listing(me, "p")["doubtful"]) == 1, "the answer that something is not therapy cannot be taken back")
            mv.sort(me, "p", doubtful[0]["id"], False)
            expect(not pm.listing(me, "p")["doubtful"] and mv.look(memory, row, whole=True)["read"] == 0, "what was sorted is listed or read again")
            expect(traces() == [], f"therapy is readable in {traces()}")
            expect(not search.containing(memory["id"], [RARE]) and not search.hybrid(memory["id"], RARE, None, asker=datasets.me(memory),
                   settings=datasets.settings(memory))["items"], "an ordinary search finds therapy")
            # A question to memory and a whole night of its dreaming: what a model is shown for either has none of it.
            shown = []
            with mock.patch.object(ai, "generate", lambda **k: shown.append(repr(k)) or {**_least(k.get("schema")), "_model": "check", "_usage": {}, "_ms": 1, "_cost": 0.0}):
                for n in range(6):
                    put(f"w{n}", f"Walk {n}", f"Alex walked with Tom Example to the lake, {n} km, and Tom said the boat is sold.")
                expect(dreaming.run(memory, by="check").get("status") == "done", "the night did not run to its end")
                recall.run(memory, f"What is the {RARE}, and what do I fear?", asker=datasets.me(memory))
            expect(shown, "neither the night nor the question showed a model anything, so this proves nothing")
            expect(not [x for x in shown if "father's silence" in x or "deadline is near" in x or "who the" in x], "a night of dreaming, or an answer, was shown therapy")
            # A locked dream's talk looks ordinary memory up before every answer, and what was said leaves no trace there.
            lines, heard = [], []

            class Ear(logging.Handler):
                def emit(self, record):
                    lines.append(record.getMessage())

            async def picks(use, **k):
                heard.append((use, k["messages"]))
                return SimpleNamespace(text=json.dumps({"people": ["Tom Example"], "topics": [f"{RARE} Boats", "boat"], "ask": [f"is the boat of Tom Example sold, or the {RARE}"]}), usage={}, model="check")

            ear, root, was = Ear(), logging.getLogger(), logging.getLogger().level
            # The question above stands in the log of questions, and PostgreSQL may take its samples of those tables at any moment.
            held, asking = {x.split(".")[1] for x in traces()}, Written()
            root.addHandler(ear)
            root.setLevel(logging.DEBUG)
            try:
                with mock.patch.object(llm, "ask", picks), mock.patch.object(llm, "refused", lambda got: False):
                    told_, _ = asyncio.run(dream_knows.found(me, {"title": "", "words": f"The {RARE} sank."}, {"turns": [{"by": "me", "said": f"The {RARE} is Tom's boat."}]}))
            finally:
                root.removeHandler(ear)
                root.setLevel(was)
            expect([u for u, _ in heard] == ["dream_recall"] and f"The {RARE} is Tom's boat." in heard[0][1], "what was just said is not what memory is asked about")
            expect(any("boat is sold" in x["what"] for x in told_), f"the therapist is not told what memory holds on it: {len(told_)}")
            left = asking.having(RARE) + [x for x in traces() if x.split(".")[1] not in held]
            expect(not left and not [x for x in lines if RARE in x], f"looking something up for a therapist leaves its words in the database or a log: {left}")
            # A job's window on the database: not the rows, not how many, however it asks.
            for sql in ("SELECT count(*) FROM private_item", 'SELECT * FROM "private_item"', r'SELECT 1 FROM U&"priv\0061te_item"', "TABLE private_mark",
                        "EXPLAIN SELECT * FROM private_item", "WITH x AS (SELECT uid FROM public.dream_part p JOIN dream d ON d.id = p.dream_id) SELECT * FROM x",
                        "SELECT relname, reltuples FROM pg_class", "SELECT pg_relation_size('private_item')",
                        "SELECT n_live_tup FROM pg_stat_user_tables WHERE relname = 'private_item'", "SELECT most_common_vals FROM pg_stats WHERE tablename = 'private_' || 'item'",
                        # Their indexes and counters say how many rows too. Asked by the first letters, so that they are always among the rows read.
                        "SELECT relname, reltuples FROM pg_class WHERE relname ~ '^(pri|dream)'", "SELECT sequencename, last_value FROM pg_sequences WHERE sequencename ~ '^(pri|dream)'",
                        "SELECT indexrelname, idx_tup_read FROM pg_stat_user_indexes WHERE indexrelname ~ '^(pri|dream)'"):
                expect(refused(sql), f"a job's query reads a private part of memory: {sql}")
            expect(db_read.run("SELECT count(*) FROM synapse.item WHERE kind = 'dream'")["rows"], "an ordinary query is refused")
            expect(any(r[0] == "dreame_connections" for r in db_read.run("SELECT relname FROM pg_class WHERE relname ~ '^dreame'")["rows"]),
                   "a table that only sounds private is kept from a job")   # the robot vacuum's
            told = [t["table"] for t in table_sizes.measure(100_000)["tables"]]   # all of them: a private one can be among the smallest
            expect("users" in told and not [t for t in told if db_read.PRIVATE.fullmatch(t)], "the sizes of private tables are told")
            # A dream: what was said about it comes in, and leaves when it is locked.
            ds.write(me, "P" * 22, {"date": "2026-12-30", "words": "A river.", "title": ""})
            pm.exploration(me, "P" * 22, f"I said: the river is the {RARE}.\n\nConcluded: let it pass.")
            pm.save(me, f"The {RARE} is water.", dream="P" * 22)
            expect({"exploration"} <= {f["kind"] for f in pm.find(me, "p", f"{RARE} river")}, "what was said about a dream is not found")
            many = len(pm.find(me, "p", RARE, 40))
            ds.lock(me, "P" * 22)
            expect(len(pm.find(me, "p", RARE, 40)) == many - 2 and not PrivateItem.objects.filter(uid="explored-" + "P" * 22).exists(),
                   "what was said about a locked dream is still read")
            expect(raises(pm.Kept, lambda: pm.save(me, "more", dream="P" * 22)), "a note about a locked dream was kept")
            # Undo: back as it was, and not moved again.
            mv.put_back(me, "p", f"was-{said['item']}")
            expect(len(search.containing(memory["id"], [RARE])) == 1 and mv.look(memory, row, whole=True)["moved"] == 0, "one put back is not back, or was moved again")
            expect(all(x["id"] != f"was-{said['item']}" for x in pm.listing(me, "p")["items"]), "one put back is still listed")
            mv.put_back(me, "p", f"was-{said['item']}")
            mv.sort(me, "p", f"was-{said['item']}", True)
            for _ in range(100):
                if not search.containing(memory["id"], [RARE]):
                    break
                time.sleep(0.1)
            expect(not search.containing(memory["id"], [RARE]) and pm.find(me, "p", RARE), "putting one back cannot be undone")
            # The therapist is told it while it is open, and not a moment longer.
            told = lambda: json.dumps(dream_sessions._told(me, "p", "", {"title": "", "words": RARE}, {"turns": [], "look": [RARE]}, None)["earlier"])  # noqa: E731
            expect(RARE in told(), "the therapist is not told what is in the open section")
            pm.close(me)
            expect(raises(pm.Closed, lambda: pm.find(me, "p", RARE)) and RARE not in told(), "it is read after it was shut")
            expect(LLMRequest.objects.count() == asked and "private_key" not in json.dumps(pm.state(me)), "the check asked a model, or a key was told")
        finally:
            DreamJournal.objects.filter(org_id="check-org", user_id="904").delete()
            db.run("DELETE FROM synapse.dataset WHERE id = %s", (memory["id"],))
