"""Synapse makes its vectors with no Voyage key: voyage-4-nano on the machine itself.

Petar, 20 December 2026: "Build nano as the default and benchmark it", so that a new Rouh needs no
Voyage signup and no key (`rouh/synapse/localembed.py`). These hold it, with a stand-in for the
model so nothing is fetched and no network is used:

- with no Voyage key a `voyage-4` dataset's questions and passages are made by voyage-4-nano, with a
  key by Voyage's servers, and a dataset's own choice is kept; a model of another space is never
  swapped in;
- a local embedding is the model's recipe (its prompt before the text, cut to 1,024 numbers, unit
  length, in the order asked) and is written down like every model call, provider `local`, at no
  cost;
- search compares a question with every vector of its space, voyage-4's and voyage-4-nano's, and
  never with another model's;
- Tune's move of a dataset to voyage-4-nano finishes even when passages are stored by voyage-4-nano
  during it, and keeps the old vectors to put back;
- a test of memory never takes a search by words alone for a measurement, while a chat is still answered by it
  (2 January 2027: Voyage refused the key, and the night was called a fall in recall).
"""
from __future__ import annotations

import time
import uuid

from . import check, expect


class _Stand:
    """A stand-in for the model: one token per character, and 2,048 numbers saying which text it was."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def tokenize(self, texts):
        self.seen.extend(texts)
        return [[ord(c) % 5000 for c in t] for t in texts]

    def forward(self, batch, dims):
        out = []
        for ids in batch:
            v = [0.0] * 2048
            v[0], v[1], v[2] = float(len(ids)), float(sum(ids) % 97 + 1), 3.0
            v[1500] = 1000.0                 # past 1,024: must be cut away before the length is made one
            out.append(v[:dims])
        return out


class _Keys:
    def __init__(self, voyage: str, local: bool = True) -> None:
        self.voyage, self.local = voyage, local

    def __enter__(self):
        from rouh.config import config

        self.was = (config.voyage_api_key, config.local_embed)
        config.voyage_api_key, config.local_embed = self.voyage, self.local
        return self

    def __exit__(self, *exc):
        from rouh.config import config

        config.voyage_api_key, config.local_embed = self.was


@check("local_embed", "with no Voyage key, voyage-4-nano makes the vectors",
       "a voyage-4 dataset's questions and passages are made on the machine with no key and by Voyage with one, "
       "a dataset's own choice is kept, and no model of another space is ever swapped in")
def who_embeds() -> None:
    from rouh.synapse import ai

    with _Keys(""):
        for kind in ("query", "document"):
            expect(ai.embedder("voyage-4", kind) == "voyage-4-nano",
                   f"with no key a {kind} is made by {ai.embedder('voyage-4', kind)}, not voyage-4-nano")
        expect(ai.embedder("voyage-4", "query", "voyage-4") == "voyage-4-nano",
               "with no key a choice of hosted voyage-4 is not carried by the machine's own model")
    with _Keys("k"):
        expect(ai.embedder("voyage-4", "query") == "voyage-4", "with a key, auto does not ask Voyage")
        expect(ai.embedder("voyage-4", "query", "voyage-4-nano") == "voyage-4-nano",
               "a dataset that chose voyage-4-nano for its questions is not given it")
        expect(ai.embedder("voyage-4-nano", "document") == "voyage-4", "with a key, auto does not ask Voyage")
    with _Keys("", local=False):
        expect(not ai.can_embed(ai.embedder("voyage-4", "query")),
               "with no key and the local model turned off, something still claims to embed")
    for kind in ("query", "document"):
        expect(ai.embedder("text-embedding-3-large", kind, "voyage-4-nano") == "text-embedding-3-large",
               "an OpenAI dataset was given a Voyage model, whose numbers mean nothing to its own")
    expect(set(ai.space("voyage-4")) == {"voyage-4", "voyage-4-nano"} and ai.space("text-embedding-3-large")
           == ("text-embedding-3-large",), "the spaces are not voyage-4 with voyage-4-nano, and every other alone")
    expect(not ai.is_voyage("voyage-4-nano") and ai.is_voyage("voyage-4"),
           "voyage-4-nano would be sent to Voyage's servers")


@check("local_embed", "a local embedding is the model's, and written down at no cost",
       "the model's prompt goes before the text, each vector is cut to 1,024 numbers and made unit length, in the "
       "order asked, and the call is a row of llm_requests, provider local, cost 0", needs_db=True)
def embeds_and_is_logged() -> None:
    from rouh import llmlog
    from rouh.models.llmlog import LLMRequest
    from rouh.synapse import ai, localembed

    stand = _Stand()
    purpose = "selfcheck_local_" + uuid.uuid4().hex[:8]
    texts = ["a longer text about the board meeting on Thursday", "short", "Кратък текст на български"]
    with localembed.using(stand):
        got = ai.embed(texts, model="voyage-4-nano", purpose=purpose, input_type="query")
        docs = ai.embed(["stored"], model="voyage-4-nano", purpose=purpose, input_type="document")
    expect(len(got) == 3 and all(len(v) == ai.EMBED_DIMS for v in got + docs),
           f"came back {len(got)} vectors of {[len(v) for v in got]} numbers")
    expect(all(abs(sum(x * x for x in v) - 1.0) < 1e-6 for v in got + docs), "a vector is not unit length")
    expect(all(abs(v[2] / v[0] - 3.0 / (len(localembed.PROMPTS['query']) + len(t))) < 1e-9 for v, t in zip(got, texts)),
           "the vectors are not in the order the texts were asked, or a number past 1,024 was counted")
    expect(stand.seen[:3] == [localembed.PROMPTS["query"] + t for t in texts]
           and stand.seen[3] == localembed.PROMPTS["document"] + "stored",
           "the model's prompts were not put before the texts")
    llmlog.WRITER.flush(10.0)
    rows = []
    for _ in range(50):
        rows = list(LLMRequest.objects.filter(purpose="synapse_" + purpose).values(
            "provider", "model", "cost_usd", "input_tokens", "status"))
        if len(rows) >= 2:
            break
        time.sleep(0.2)
    expect(len(rows) == 2, f"{len(rows)} rows of llm_requests for two local embeddings")
    expect(all(r["provider"] == "local" and r["model"] == "voyage-4-nano" for r in rows),
           f"written down as {[(r['provider'], r['model']) for r in rows]}")
    expect(all(r["cost_usd"] is not None and float(r["cost_usd"]) == 0.0 for r in rows),
           f"priced at {[r['cost_usd'] for r in rows]}, not nothing")
    expect(sum(r["input_tokens"] for r in rows) == sum(len(t) for t in stand.seen),
           "the tokens the model read are not the ones written down")


@check("local_embed", "search compares a question with its whole space",
       "a question made by voyage-4-nano finds passages Voyage embedded and its own, and never another model's",
       needs_db=True)
def one_space() -> None:
    from rouh.synapse import db, search

    org, user = str(uuid.uuid4()), str(uuid.uuid4())
    ds = db.value("INSERT INTO synapse.dataset (org_id, user_id, name, vec_model, owner_name) VALUES "
                  "(%s, %s, 'Self-check: one space', 'voyage-4', 'A. Tester') RETURNING id", (org, user))
    try:
        vec = [1.0] + [0.0] * 1023
        items = {}
        for model in ("voyage-4", "voyage-4-nano", "text-embedding-3-large"):
            item = db.value("INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, "
                            "said_at, sensitivity, status) VALUES (%s, 'note', 'selfcheck', %s, %s, 'x', 'x', now(), "
                            "'normal', 'ready') RETURNING id", (ds, model, model))
            db.run("INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model) "
                   "VALUES (%s, %s, 1, 'x', to_tsvector('simple', 'x'), %s::halfvec, %s)", (ds, item, db.vec(vec), model))
            items[model] = str(item)
        got = search.cosines(str(ds), list(items.values()), vec, "voyage-4-nano")
        expect({str(k) for k in got} == {items["voyage-4"], items["voyage-4-nano"]},
               f"a voyage-4-nano question was compared with {sorted(got)} of {items}")
        got = search.cosines(str(ds), list(items.values()), vec, None)
        expect({str(k) for k in got} == {items["voyage-4"], items["voyage-4-nano"]},
               "with no model said, the dataset's whole space was not compared")
    finally:
        db.run("DELETE FROM synapse.dataset WHERE id = %s", (ds,))


@check("local_embed", "a move to voyage-4-nano finishes with passages stored during it",
       "Tune's move of a voyage-4 dataset to voyage-4-nano stages every passage, keeps one stored during the move "
       "by voyage-4-nano as it is, checks, and switches, keeping the old vectors to put back", needs_db=True)
def move_to_nano() -> None:
    from rouh.synapse import db, localembed, vectors

    org, user = str(uuid.uuid4()), str(uuid.uuid4())
    ds = db.row("INSERT INTO synapse.dataset (org_id, user_id, name, vec_model, owner_name) VALUES "
                "(%s, %s, 'Self-check: move to nano', 'voyage-4', 'A. Tester') RETURNING *", (org, user))
    try:
        def passage(text: str, model: str) -> int:
            item = db.value("INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, "
                            "said_at, sensitivity, status) VALUES (%s, 'note', 'selfcheck', %s, '', %s, %s, now(), "
                            "'normal', 'ready') RETURNING id", (ds["id"], uuid.uuid4().hex, text, text))
            vec = [0.0] * 1024
            vec[len(text) % 1024] = 1.0
            return db.value("INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model) "
                            "VALUES (%s, %s, 1, %s, to_tsvector('simple', %s), %s::halfvec, %s) "
                            "RETURNING id", (ds["id"], item, text, text, db.vec(vec), model))
        texts = ["The board meeting moved to Thursday at ten in the morning, in the Sofia office.",
                 "The invoice for the server in November came from the hosting company on the first.",
                 "Pick up the brochures from the printer before Friday; they are paid for already, in full.",
                 "Rhys has a football match on Saturday at the school ground, starting at nine o'clock."]
        old = [passage(t, "voyage-4") for t in texts]
        with _Keys("k"), localembed.using(_Stand()):
            started = vectors.start(ds, "voyage-4-nano", by="selfcheck")
            expect(started.get("ok"), f"the move did not start: {started}")
            # Stored during the move by the model it moves to: nothing for the move to do with it.
            during = passage("A note stored while the move was under way, made by the machine's own model.",
                             "voyage-4-nano")
            for _ in range(5):
                if (vectors._move(ds["id"]).get("state")) != "moving":
                    break
                vectors.work(ds, seconds=5)
        move = vectors._move(ds["id"])
        expect(move.get("state") == "switched", f"the move ended {move.get('state')}: {move.get('error') or move}")
        rows = {r["id"]: r for r in db.rows("SELECT id, embed_model, prev_model, vec_prev IS NOT NULL AS kept "
                                             "FROM synapse.passage WHERE dataset_id = %s", (ds["id"],))}
        expect(all(rows[p]["embed_model"] == "voyage-4-nano" and rows[p]["kept"] and rows[p]["prev_model"] == "voyage-4"
                   for p in old), "a moved passage is not voyage-4-nano's, or its old vector was not kept")
        expect(rows[during]["embed_model"] == "voyage-4-nano" and not rows[during]["kept"],
               "the passage stored during the move was made again or lost")
        expect(db.value("SELECT vec_model FROM synapse.dataset WHERE id = %s", (ds["id"],)) == "voyage-4-nano",
               "the dataset does not say its vectors are voyage-4-nano's")
    finally:
        db.run("DELETE FROM synapse.job WHERE dataset_id = %s", (ds["id"],))
        db.run("DELETE FROM synapse.dataset WHERE id = %s", (ds["id"],))


@check("local_embed", "a test of memory never measures a search by words alone",
       "when Voyage refuses the key a chat is still answered by words, a question a test asks fails and says why, the "
       "test is asked with voyage-4-nano instead, and trouble that may pass is raised, never stood in for", needs_db=True)
def measured_by_meaning() -> None:
    import concurrent.futures

    from rouh.synapse import ai, db, localembed, vectors

    ds = db.row("INSERT INTO synapse.dataset (org_id, user_id, name, vec_model, owner_name) VALUES "
                "(%s, %s, 'Self-check: measured by meaning', 'voyage-4', 'A. Tester') RETURNING *",
                (str(uuid.uuid4()), str(uuid.uuid4())))
    was, status = ai.embed, [403]

    def embed(texts, *, model, **kw):
        if model == "voyage-4":
            raise ai.VoyageError(f"Voyage AI answered {status[0]}: no", status[0])
        return was(texts, model=model, **kw)

    def asked() -> str:
        try:
            return "a vector" if vectors.query(ds, "where was it held")["vec"] else "words"
        except vectors.NoVector as exc:
            return str(exc)

    ai.embed = embed
    try:
        with _Keys("k"), localembed.using(_Stand()), concurrent.futures.ThreadPoolExecutor(1) as chat:
            expect(asked() == "words", "a chat is not answered by words when Voyage refuses the key")
            with vectors.needed():
                expect("403" in asked(), "a test's question went on without its vector, or did not say why")
                expect(chat.submit(asked).result() == "words", "a test made a chat beside it fail")
            with vectors.needed(ds["id"]):
                expect("403" in chat.submit(asked).result(), "a test's other threads went on without the vector")
            expect(asked() == "words", "a chat after the test is not answered by words")
            instead, why = vectors.stand_in(ds)
            expect(instead == "voyage-4-nano" and "403" in why, f"a refused key was stood in for by {instead!r}: {why}")
            with vectors.needed(), vectors.lab_choice(ds["id"], queries=instead):
                expect(asked() == "a vector", "the stand-in made no vector")
            status[0] = 503
            try:
                expect(False, f"trouble that may pass was stood in for: {vectors.stand_in(ds)}")
            except ai.VoyageError:
                pass
    finally:
        ai.embed = was
        db.run("DELETE FROM synapse.dataset WHERE id = %s", (ds["id"],))
