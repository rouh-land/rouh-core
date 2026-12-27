"""The made-up data Synapse's benchmark is measured on: the bulk, and the cases planted in it.

The bulk is fictional mail, notes and documents of two people, written straight into the tables
(`setup`, `load`); `again` finds it in a database kept from an earlier run. The cases are items
planted with known answers (`Planter`, `plant`); what each family is for is in `benchmark.py`'s own
words. All of it is drawn from fixed seeds, so the same sizes are given the same words and cases.
"""
from __future__ import annotations

import json
import math
import random

DIMS = 1024
TOPICS = 64
#: Ranking, link and traversal cases planted once, at the first size.
CASE_SEED = 1125


# ---------------------------------------------------------------------------------------------
# the bulk: fictional mail, notes and documents (as on 3 October 2026, so sizes compare)
# ---------------------------------------------------------------------------------------------

def words() -> tuple[list[str], list[list[str]], list[str], list[str]]:
    """A vocabulary in English and Bulgarian, the subjects' own words, and names."""
    rng = random.Random(7)
    common = ("the and to of a in for is on that with you it this be are from at as your have we will can "
              "please thanks meeting call project invoice price offer client team report draft send attached "
              "today tomorrow week friday monday deadline plan design logo budget contract review notes update "
              "question answer office trip flight hotel order payment account delivery schedule").split()
    bg = ("и в на за да се от с по че това като но е ще са има много среща проект оферта фактура цена клиент "
          "екип доклад чернова изпрати прикачен днес утре седмица петък понеделник срок план дизайн лого бюджет "
          "договор преглед бележки въпрос отговор офис пътуване полет хотел поръчка плащане сметка доставка").split()
    lat = "b c d f g h k l m n p r s t v z".split()
    cyr = "б в г д ж з к л м н п р с т ф х ц ч ш".split()
    vow, cvow = "a e i o u".split(), "а е и о у ъ".split()
    seen, rare = set(common) | set(bg), []
    while len(rare) < 40000:
        if rng.random() < 0.7:
            w = "".join(rng.choice(lat) + rng.choice(vow) for _ in range(rng.randint(2, 4)))
        else:
            w = "".join(rng.choice(cyr) + rng.choice(cvow) for _ in range(rng.randint(2, 4)))
        if w not in seen:
            seen.add(w)
            rare.append(w)
    vocab = common + bg + rare
    topic_words = [rare[30000 + t * 40: 30000 + (t + 1) * 40] for t in range(TOPICS)]
    firsts = ("Irena Ivan Petko Elena Nedko Georgi Teresa Anna Dimitar Stefan Vera Boris Lili Martin Rosa Yana "
              "Kalin Mila Todor Diana Simeon Nadia Pavel Irina Viktor Zara Emil Galina Hristo Olga").split()
    lasts = ("Ivanova Petkov Stoyanov Georgieva Dimitrov Nikolova Popov Hristova Todorov Angelova Kolev Marinova "
             "Iliev Yordanova Stefanov Vasileva Atanasov Petkova Mihaylov Ruseva").split()
    return vocab, topic_words, firsts, lasts


#: Words drawn per row: a quarter from the item's subject, the rest from the whole vocabulary,
#: log-uniformly, so a few words are very common and most are rare, as in real mail. Each word
#: is its own correlated lookup, so PostgreSQL draws a new one every time.
TEXT = """(SELECT string_agg(CASE WHEN k.r < 0.25 THEN t.words[1 + floor(k.r * 160)::int] ELSE v.w END, ' ')
       FROM generate_series(1, {count}) gs
       CROSS JOIN LATERAL (SELECT random() AS r, least(%(nv)s, floor(exp(random() * ln(%(nv)s)))::int) + 0 * gs AS n) k
       JOIN bench_vocab v ON v.n = k.n)"""

WORDS_SQL = "to_tsvector('english', {w}) || to_tsvector('synapse.bg', {w}) || to_tsvector('simple', {w})"


def q(sql: str, params: dict) -> None:
    """One statement with named parameters, on Django's connection."""
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(sql, params)


def tenant(db, org: str, user: str, name: str, owner: str) -> dict:
    """A people set, a dataset pointing at it, and its owner as a person readable by everyone."""
    people_ds = db.value("INSERT INTO synapse.dataset (org_id, user_id, name, role, vec_model, owner_name) VALUES "
                         "(%s, %s, %s, 'people', 'bench-stub', %s) RETURNING id", (org, user, f"People ({name})", owner))
    ds = db.value("INSERT INTO synapse.dataset (org_id, user_id, name, people_id, vec_model, owner_name) VALUES "
                  "(%s, %s, %s, %s, 'bench-stub', %s) RETURNING id", (org, user, name, people_ds, owner))
    me = put_person(db, {"people": people_ds}, owner, f"{owner.split()[0].lower()}@{user}.example", key="me",
                    vec=None)
    db.run("UPDATE synapse.item SET owner = %s WHERE id = %s", (me, me))
    db.run("UPDATE synapse.dataset SET me_id = %s WHERE id IN (%s, %s)", (me, people_ds, ds))
    return {"ds": str(ds), "people": str(people_ds), "me": str(me), "persons": 0}


def put_person(db, t: dict, name: str, email: str, *, key: str, vec) -> str:
    pid = db.value("INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, said_at, "
                   "sensitivity, status, meta) VALUES (%s, 'person', 'case', %s, %s, %s, %s, now() - interval "
                   "'3 years', 'normal', 'ready', %s::jsonb) RETURNING id",
                   (t["people"], key, name, name, f"{name} <{email}>", json.dumps({"name": name, "origin": "bench"})))
    db.run("INSERT INTO synapse.identity (scope_id, item_id, type, value, shown, source) VALUES "
           "(%s, %s, 'email', %s, %s, 'bench')", (t["people"], pid, email.lower(), email))
    db.run("INSERT INTO synapse.reader VALUES (%s, %s, 'everyone')", (t["people"], pid))
    body = f"{name} <{email}>"
    db.run(f"INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model) VALUES "
           f"(%s, %s, 1, %s, {WORDS_SQL.format(w='%s')}, %s::halfvec, 'bench-stub')",
           (t["people"], pid, body, body, body, body, db.vec(vec) if vec else None))
    return str(pid)


def setup(db, vocab, topic_words, firsts, lasts) -> dict:
    """The two people's datasets, the readers, the vocabulary and the subjects' vectors."""
    db.run("SELECT setseed(0.42)")
    me = tenant(db, "bench", "bench", "Bench", "Owner Bench")
    other = tenant(db, "bench", "mallory", "Mallory bench", "Mallory Other")
    # Two more people in the owner's set: Vera reads a small share of the owner's items, and Mallory
    # (the other dataset's owner, known here by the same address) reads only what is shared with her.
    vera = put_person(db, me, "Vera Reader", "vera@bench.example", key="vera", vec=None)
    mallory_p = put_person(db, me, "Mallory Other", "mallory@mallory.example", key="mallory", vec=None)
    db.run("CREATE TABLE bench_ids (k text PRIMARY KEY, v jsonb)")
    ids = {"me_t": me, "other_t": other, "vera": vera, "mallory_p": mallory_p}
    db.run("INSERT INTO bench_ids VALUES ('ids', %s::jsonb)", (json.dumps(ids),))
    db.run("CREATE TABLE bench_vocab (n int PRIMARY KEY, w text)")
    db.run("INSERT INTO bench_vocab SELECT n, w FROM unnest(%s::text[]) WITH ORDINALITY AS x(w, n)", (vocab,))
    db.run("CREATE TABLE bench_topic (t int PRIMARY KEY, words text[], c vector(1024))")
    rng = random.Random(3)
    centroids = []
    for t in range(TOPICS):
        c = [rng.gauss(0, 1) for _ in range(DIMS)]
        centroids.append(c)
        db.run("INSERT INTO bench_topic VALUES (%s, %s, %s::vector)", (t, topic_words[t], db.vec(c)))
    # Noise to add to a subject's vector: two of 1,024 each, so few passages share a vector.
    db.run("CREATE TABLE bench_noise (n int PRIMARY KEY, v vector(1024))")
    for n in range(2048):
        db.run("INSERT INTO bench_noise VALUES (%s, %s::vector)", (n, db.vec([rng.gauss(0, 0.55) for _ in range(DIMS)])))
    db.run("CREATE TABLE bench_name (n int PRIMARY KEY, first text, last text)")
    db.run("INSERT INTO bench_name SELECT row_number() OVER (), f, l FROM unnest(%s::text[]) f, unnest(%s::text[]) l",
           (firsts, lasts))
    db.run("CREATE TABLE bench_case (id serial PRIMARY KEY, family text, kind text, tenant text, asker text, "
           "question text, qvec vector(1024), src uuid, gold uuid[], forbidden uuid[], secret text[], k int, "
           "meta jsonb DEFAULT '{}')")
    ids["centroids"] = centroids
    return ids


def again(db) -> dict | None:
    """What `setup` made, when this database was kept from an earlier run."""
    if not db.value("SELECT to_regclass('public.bench_ids') IS NOT NULL"):
        return None
    ids = db.value("SELECT v FROM bench_ids WHERE k = 'ids'")
    ids = json.loads(ids) if isinstance(ids, str) else ids
    cents = {r["t"]: [float(x) for x in r["c"].strip("[]").split(",")]
             for r in db.rows("SELECT t, c::text AS c FROM bench_topic ORDER BY t")}
    ids["centroids"] = [cents[t] for t in range(TOPICS)]
    for name in ("me_t", "other_t"):
        t = ids[name]
        t["persons"] = int(db.value("SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND source = 'bench' "
                                    "AND source_key LIKE 'person-%%'", (t["people"],)))
    return ids


def load(db, t: dict, have: int, size: int, people_now: int, say, *, vera: str | None, nv: int) -> None:
    """Items `have + 1` to `size` of one dataset, and its people up to `people_now`, straight into the tables."""
    have_people = t["persons"]
    if people_now > have_people:
        q("""
        INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, said_at, sensitivity,
                                  owner, status, meta)
        SELECT %(p)s, 'person', 'bench', 'person-' || g, f.first || ' ' || f.last || ' ' || g,
               f.first || ' ' || f.last, f.first || ' ' || f.last || ' <' || lower(f.first) || '.' || g || '@example.org>',
               now() - interval '3 years', 'normal', %(me)s, 'ready',
               jsonb_build_object('name', f.first || ' ' || f.last, 'origin', 'bench')
        FROM generate_series(%(a)s, %(b)s) g JOIN bench_name f ON f.n = 1 + g %% 600
        """, {"p": t["people"], "me": t["me"], "a": have_people + 1, "b": people_now})
        rng_sql = "split_part(source_key, '-', 2)::int BETWEEN %s AND %s"
        db.run("INSERT INTO synapse.identity (scope_id, item_id, type, value, shown, source) "
               "SELECT dataset_id, id, 'email', lower(split_part(title, ' ', 1)) || '.' || split_part(source_key, '-', 2) "
               "|| '@example.org', '', 'bench' FROM synapse.item WHERE dataset_id = %s AND kind = 'person' "
               f"AND source = 'bench' AND source_key LIKE 'person-%%' AND {rng_sql}",
               (t["people"], have_people + 1, people_now))
        db.run("INSERT INTO synapse.reader SELECT dataset_id, id, 'everyone' FROM synapse.item WHERE dataset_id = %s "
               f"AND kind = 'person' AND source = 'bench' AND source_key LIKE 'person-%%' AND {rng_sql}",
               (t["people"], have_people + 1, people_now))
        db.run("INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model) "
               "SELECT dataset_id, id, 1, body, to_tsvector('english', body) || to_tsvector('synapse.bg', body) || "
               "to_tsvector('simple', body), (t.c + n.v)::halfvec, 'bench-stub' FROM synapse.item i "
               "JOIN bench_topic t ON t.t = abs(hashtext(i.id::text)) %% 64 "
               "JOIN bench_noise n ON n.n = abs(hashtext(i.source_key)) %% 2048 "
               "WHERE dataset_id = %s AND kind = 'person' AND source = 'bench' AND source_key LIKE 'person-%%' "
               f"AND {rng_sql}", (t["people"], have_people + 1, people_now))
        t["persons"] = people_now
    step = 10000
    for a in range(have + 1, size + 1, step):
        b = min(size, a + step - 1)
        if (a - have - 1) % 100000 == 0:
            say(f"  {t['name']}: items {a:,} to {min(size, a + 99999):,}")
        load_items(db, t, a, b, people_now, nv, vera)


def load_items(db, t: dict, a: int, b: int, people_now: int, nv: int, vera: str | None) -> None:
    p = {"ds": t["ds"], "pp": t["people"], "me": t["me"], "a": a, "b": b, "np": people_now, "nv": nv,
         "vera": vera or "", "tag": t["tag"]}
    db.run("CREATE TABLE IF NOT EXISTS bench_thread (tag text, thread int, item uuid, PRIMARY KEY (tag, thread))")
    db.run("CREATE TEMP TABLE IF NOT EXISTS bench_new (g int PRIMARY KEY, topic int, words int, kind text, "
           "said timestamptz, sender int, rcpt int[], thread int)")
    db.run("TRUNCATE bench_new")
    q("""
    INSERT INTO bench_new
    SELECT g, abs(hashtext('t' || g)) %% 64,
           least(900, 30 + floor(exp(random() * ln(600)))::int),
           CASE WHEN random() < 0.9 THEN 'mail' WHEN random() < 0.5 THEN 'note' ELSE 'doc' END,
           now() - random() * interval '3 years',
           1 + floor(power(random(), 2) * %(np)s)::int,
           ARRAY(SELECT 1 + floor(power(random(), 2) * %(np)s)::int FROM generate_series(1, 1 + (g %% 3))),
           1 + (g / 3) + (g %% 7)
    FROM generate_series(%(a)s, %(b)s) g
    """, p)
    q(f"""
    INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, said_at, sensitivity, owner,
                              status, tier, meta, xray)
    SELECT %(ds)s, n.kind, 'bench', 'bench-' || n.g, title, body, body, n.said,
           CASE WHEN r < 0.85 THEN 'normal' WHEN r < 0.9 THEN 'special' ELSE 'unlabelled' END, %(me)s, 'ready', 1,
           jsonb_build_object('from', 'x <' || lower(fn.first) || '.' || n.sender || '@example.org>',
                              'to', (SELECT jsonb_agg('y <' || lower(i.first) || '.' || x || '@example.org>')
                                     FROM unnest(n.rcpt) x JOIN bench_name i ON i.n = 1 + x %% 600),
                              'thread', %(tag)s || 'thr-' || n.thread),
           -- A code-made X-ray, so a pack is built of gists and claims as Master's are (task 85, item 7).
           jsonb_build_object('x', 1, 'gist', left(body, 160), 'claims', (
               SELECT coalesce(jsonb_agg(jsonb_build_object('k', 'fact', 'c', c, 'q', left(c, 60))), '[]'::jsonb)
               FROM (SELECT array_to_string((regexp_split_to_array(body, ' '))[k * 18 + 1:(k + 1) * 18], ' ') AS c
                     FROM generate_series(0, least(5, n.words / 25)) k) cl WHERE length(c) > 20))
    FROM bench_new n JOIN bench_topic t ON t.t = n.topic JOIN bench_name fn ON fn.n = 1 + n.sender %% 600,
         LATERAL (SELECT {TEXT.format(count='4 + (n.g %% 5)')} AS title, {TEXT.format(count='n.words')} AS body,
                         random() AS r) x
    """, p)
    # Readers: the owner for most, everyone for a tenth; Vera too for one in fifty of the owner's.
    q("INSERT INTO synapse.reader SELECT dataset_id, id, CASE WHEN random() < 0.1 THEN 'everyone' ELSE %(me)s END "
      "FROM synapse.item i JOIN bench_new b ON i.dataset_id = %(ds)s AND i.source = 'bench' "
      "AND i.source_key = 'bench-' || b.g", p)
    if vera:
        q("INSERT INTO synapse.reader SELECT dataset_id, id, %(vera)s FROM synapse.item i JOIN bench_new b "
          "ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g "
          "WHERE abs(hashtext('v' || i.id::text)) %% 50 = 0 ON CONFLICT DO NOTHING", p)
    # Passages of about 300 words, the way write_passages cuts them, and an X-ray passage for most.
    q("""
    INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model)
    SELECT i.dataset_id, i.id, k.seq, k.part,
           to_tsvector('english', k.w) || to_tsvector('synapse.bg', k.w) || to_tsvector('simple', k.w),
           (t.c + n1.v + n2.v)::halfvec, 'bench-stub'
    FROM synapse.item i JOIN bench_new b ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g
    JOIN bench_topic t ON t.t = b.topic
    CROSS JOIN LATERAL (
      SELECT s AS seq, array_to_string((regexp_split_to_array(i.body, ' '))[(s - 1) * 300 + 1: s * 300], ' ') AS part,
             CASE WHEN s = 1 THEN i.title || ' ' ELSE '' END ||
             array_to_string((regexp_split_to_array(i.body, ' '))[(s - 1) * 300 + 1: s * 300], ' ') AS w
      FROM generate_series(1, 1 + (b.words - 1) / 300) s) k
    JOIN bench_noise n1 ON n1.n = abs(hashtext(i.id::text || k.seq)) %% 1024
    JOIN bench_noise n2 ON n2.n = 1024 + abs(hashtext(k.seq || i.id::text)) %% 1024
    """, p)
    q("""
    INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, from_xray, vec, embed_model)
    SELECT i.dataset_id, i.id, NULL, x.t, to_tsvector('english', x.t) || to_tsvector('synapse.bg', x.t)
           || to_tsvector('simple', x.t), true, (t.c + n1.v)::halfvec, 'bench-stub'
    FROM synapse.item i JOIN bench_new b ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g
    JOIN bench_topic t ON t.t = b.topic
    JOIN bench_noise n1 ON n1.n = abs(hashtext('x' || i.id::text)) %% 2048,
    LATERAL (SELECT i.title || ': ' || array_to_string(t.words[1:6], ' ') AS t) x
    WHERE abs(hashtext(i.id::text)) %% 10 < 7
    """, p)
    # Code links: from and to the people, and each item to its thread's first item.
    q("""
    INSERT INTO synapse.link (dataset_id, src, dst, type, strength, base_strength, origin, made_by)
    SELECT %(ds)s, i.id, p.id, 'from', 0.6, 0.6, 'code', 'code'
    FROM synapse.item i JOIN bench_new b ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g
    JOIN synapse.item p ON p.dataset_id = %(pp)s AND p.source = 'bench' AND p.source_key = 'person-' || b.sender
    ON CONFLICT DO NOTHING
    """, p)
    q("""
    INSERT INTO synapse.link (dataset_id, src, dst, type, strength, base_strength, origin, made_by)
    SELECT %(ds)s, i.id, p.id, 'to', 0.5, 0.5, 'code', 'code'
    FROM synapse.item i JOIN bench_new b ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g
    CROSS JOIN unnest(b.rcpt) r JOIN synapse.item p ON p.dataset_id = %(pp)s AND p.source = 'bench' AND p.source_key = 'person-' || r
    ON CONFLICT DO NOTHING
    """, p)
    q("""
    INSERT INTO bench_thread SELECT DISTINCT ON (b.thread) %(tag)s, b.thread, i.id
    FROM bench_new b JOIN synapse.item i ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g
    ORDER BY b.thread, b.g ON CONFLICT DO NOTHING
    """, p)
    q("""
    INSERT INTO synapse.link (dataset_id, src, dst, type, strength, base_strength, origin, made_by)
    SELECT %(ds)s, i.id, th.item, 'in_thread', 0.9, 0.9, 'code', 'code'
    FROM bench_new b JOIN synapse.item i ON i.dataset_id = %(ds)s AND i.source = 'bench' AND i.source_key = 'bench-' || b.g
    JOIN bench_thread th ON th.tag = %(tag)s AND th.thread = b.thread AND th.item <> i.id
    ON CONFLICT DO NOTHING
    """, p)


# ---------------------------------------------------------------------------------------------
# the cases: items planted with known answers
# ---------------------------------------------------------------------------------------------

class Planter:
    """Writes planted items, the way the bulk is written, and the cases that ask about them."""

    def __init__(self, db, ids: dict, vocab: list[str], rng: random.Random):
        self.db, self.ids, self.vocab, self.rng = db, ids, vocab, rng
        self.used: set[str] = set(vocab)
        self.n = 0

    # words -----------------------------------------------------------------------------------
    def code(self, cyrillic: bool = False) -> str:
        """A made-up word no bulk item holds: letters the bulk never draws (q x w y j, or щ ю я й)."""
        while True:
            if cyrillic:
                w = self.rng.choice("щюяй") + "".join(self.rng.choice("бвгдзклмнпрст") + self.rng.choice("аеиоу")
                                                     for _ in range(self.rng.randint(2, 3)))
            else:
                w = self.rng.choice("qxwj") + "".join(self.rng.choice("bdfgklmnprstvz") + self.rng.choice("aeiou")
                                                     for _ in range(self.rng.randint(2, 3)))
            if w not in self.used:
                self.used.add(w)
                return w

    def filler(self, n: int) -> list[str]:
        nv = len(self.vocab)
        return [self.vocab[min(nv, int(math.exp(self.rng.random() * math.log(nv)))) - 1] for _ in range(n)]

    def text(self, keep: list[str], n: int) -> str:
        parts = self.filler(n) + keep
        self.rng.shuffle(parts)
        return " ".join(parts)

    def vec(self, topic: int, sd: float = 0.78) -> list[float]:
        c = self.ids["centroids"][topic]
        return [x + self.rng.gauss(0, sd) for x in c]

    def near(self, v: list[float], sd: float) -> list[float]:
        return [x + self.rng.gauss(0, sd) for x in v]

    def blend(self, v: list[float], cos: float) -> list[float]:
        """A vector at about `cos` to `v`: v mixed with another subject's, the mix found by halving."""
        other = self.vec(self.topic())
        lo, hi = 0.0, 4.0
        for _ in range(30):
            a = (lo + hi) / 2
            w = [a * x + y for x, y in zip(v, other)]
            got = sum(x * y for x, y in zip(w, v)) / math.sqrt(sum(x * x for x in w) * sum(x * x for x in v))
            lo, hi = (a, hi) if got < cos else (lo, a)
        return w

    def topic(self) -> int:
        return self.rng.randrange(TOPICS)

    # rows ------------------------------------------------------------------------------------
    def item(self, t: dict, *, title: str, body: str, days_ago: float, readers: list[str], vec,
             kind: str = "mail", sens: str = "normal", owner: str | None = None, meta: dict | None = None,
             key: str | None = None, mentions: dict | None = None, deleted: bool = False, xray: bool = True,
             people: tuple = ()) -> str:
        db = self.db
        self.n += 1
        key = key or f"case-{self.n}"
        iid = str(db.value(
            "INSERT INTO synapse.item (dataset_id, kind, source, source_key, title, raw, body, said_at, sensitivity, "
            "owner, status, tier, meta, mentions) VALUES (%s, %s, 'case', %s, %s, %s, %s, now() - make_interval("
            "secs => %s), %s, %s, 'ready', 1, %s::jsonb, %s::jsonb) RETURNING id",
            (t["ds"], kind, key, title, body, body, float(days_ago) * 86400, sens, owner or t["me"],
             json.dumps(meta or {}), json.dumps(mentions) if mentions else None)))
        for r in readers:
            db.run("INSERT INTO synapse.reader VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (t["ds"], iid, r))
        ws = body.split()
        for s in range(1 + max(0, len(ws) - 1) // 300):
            part = " ".join(ws[s * 300:(s + 1) * 300])
            w = (title + " " + part) if s == 0 else part
            db.run(f"INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, vec, embed_model) VALUES "
                   f"(%s, %s, %s, %s, {WORDS_SQL.format(w='%s')}, %s::halfvec, 'bench-stub')",
                   (t["ds"], iid, s + 1, part, w, w, w, db.vec(self.near(vec, 0.15)) if vec else None))
        if xray:
            x = title + ": " + " ".join(ws[:12])
            db.run(f"INSERT INTO synapse.passage (dataset_id, item_id, seq, text, words, from_xray, vec, embed_model) "
                   f"VALUES (%s, %s, NULL, %s, {WORDS_SQL.format(w='%s')}, true, %s::halfvec, 'bench-stub')",
                   (t["ds"], iid, x, x, x, x, db.vec(vec) if vec else None))
        for pid, typ in people:
            # The links code writes when an item is stored (`ingest.code_links`): from and to its people.
            db.run("INSERT INTO synapse.link (dataset_id, src, dst, type, strength, base_strength, origin, made_by) "
                   "VALUES (%s, %s, %s, %s, 0.6, 0.6, 'code', 'code') ON CONFLICT DO NOTHING", (t["ds"], iid, pid, typ))
        if deleted:
            db.run("UPDATE synapse.item SET deleted_at = now() WHERE id = %s", (iid,))
        return iid

    def link(self, t: dict, src: str, dst: str, typ: str = "about", strength: float = 0.7) -> None:
        self.db.run("INSERT INTO synapse.link (dataset_id, src, dst, type, strength, base_strength, origin, made_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'model', 'bench') ON CONFLICT DO NOTHING",
                    (t["ds"], src, dst, typ, strength, strength))

    def case(self, family: str, kind: str, *, tenant: str = "me_t", asker: str = "me", question: str = "",
             qvec=None, src: str | None = None, gold=(), forbidden=(), secret=(), k: int = 10, meta=None) -> None:
        self.db.run("INSERT INTO bench_case (family, kind, tenant, asker, question, qvec, src, gold, forbidden, "
                    "secret, k, meta) VALUES (%s, %s, %s, %s, %s, %s::vector, %s, %s::uuid[], %s::uuid[], %s, %s, "
                    "%s::jsonb)", (family, kind, tenant, asker, question, self.db.vec(qvec) if qvec else None, src,
                                  list(gold), list(forbidden), list(secret), k, json.dumps(meta or {})))


def plant(db, ids: dict, vocab: list[str], topic_words: list[list[str]], say) -> None:
    """Every case, once. Ask with the case's question and vector; the answers are known by construction."""
    from .. import text as tx

    if db.value("SELECT count(*) FROM bench_case"):
        return
    rng = random.Random(CASE_SEED)
    P = Planter(db, ids, vocab, rng)
    me_t, other_t = ids["me_t"], ids["other_t"]
    me, vera, mp, mal = me_t["me"], ids["vera"], ids["mallory_p"], other_t["me"]
    common = vocab[8:60]

    # --- ranking -----------------------------------------------------------------------------
    for i in range(20):  # a rare name buried under common words
        name = P.code().capitalize()
        cw = rng.sample(common, 3)
        top = P.topic()
        gold = P.item(me_t, title=f"Note from {name}", body=P.text([name, name] + cw, 120), days_ago=rng.uniform(1, 900),
                      readers=[me], vec=P.vec(top))
        for _ in range(5):
            P.item(me_t, title=" ".join(cw), body=P.text(cw * 6, 200), days_ago=rng.uniform(1, 900), readers=[me],
                   vec=P.vec(top))
        P.case("rank_rare_name", "search", question=" ".join([name.lower()] + cw), qvec=ids["centroids"][top],
               gold=[gold], k=10)
    # Four words of the vocabulary's middle (ranks 150 to 400: each in some 5 to 12% of passages),
    # met together in one item only; asked when it is old, and when it is recent.
    mid = vocab[150:400]
    for i in range(30):
        ws = rng.sample(mid, 4)
        old = i < 20
        top = P.topic()
        gold = P.item(me_t, title=" ".join(ws[:2]), body=P.text(ws * 3, 30),
                      days_ago=rng.uniform(700, 1050) if old else rng.uniform(1, 30), readers=[me], vec=P.vec(top))
        P.case("rank_common_words_old" if old else "rank_common_words_recent", "search", question=" ".join(ws),
               qvec=ids["centroids"][top], gold=[gold], k=10)
    for i in range(15):  # how often against how long: the short item about it beats the long one
        w = P.code()
        top = P.topic()
        gold = P.item(me_t, title=P.text([], 4), body=P.text([w] * 4, 60), days_ago=rng.uniform(1, 900),
                      readers=[me], vec=P.vec(top))
        for _ in range(3):
            P.item(me_t, title=P.text([], 4), body=P.text([w], 600), days_ago=rng.uniform(1, 900), readers=[me],
                   vec=P.vec(top))
        P.case("rank_tf_length", "search", question=w + " " + " ".join(rng.sample(common, 2)),
               qvec=ids["centroids"][top], gold=[gold], k=1)
    for i in range(20):  # meaning alone, the owner asking; and a reader who sees a small share
        for who, readers, fam in (("me", [me], "rank_meaning_only"), ("vera", [me, vera], "rank_meaning_minority")):
            v = P.vec(P.topic())
            gold = P.item(me_t, title=P.text([], 4), body=P.text([], 150), days_ago=rng.uniform(1, 900),
                          readers=readers, vec=v)
            P.case(fam, "search", asker=who, question=" ".join(rng.sample(common, 3)), qvec=P.near(v, 0.25),
                   gold=[gold], k=10)
    for i in range(10):  # a Cyrillic name asked in Latin letters
        name = P.code(cyrillic=True)
        latin = tx.other_alphabet(name)
        if tx.other_alphabet(latin) != name:
            continue
        top = P.topic()
        gold = P.item(me_t, title=f"Писмо от {name.capitalize()}", body=P.text([name, name], 100),
                      days_ago=rng.uniform(1, 900), readers=[me], vec=P.vec(top))
        P.case("rank_other_alphabet", "search", question=latin + " " + rng.choice(common),
               qvec=ids["centroids"][top], gold=[gold], k=10)
    for i in range(10):  # the latest of a subject's items
        a, b = P.code(), P.code()
        top = P.topic()
        items = [P.item(me_t, title=f"{a} {b} update", body=P.text([a, b], 120), days_ago=d, readers=[me],
                        vec=P.vec(top)) for d in (rng.uniform(1, 20), 200, 420, 640, 900)]
        P.case("time_latest", "search", question=f"{a} {b} latest", qvec=ids["centroids"][top], gold=[items[0]],
               k=3, meta={"older": items[1:]})
    for i in range(10):  # old but relevant: the only item with both words is two and a half years old
        a, b = P.code(), P.code()
        top = P.topic()
        gold = P.item(me_t, title=f"{a} and {b}", body=P.text([a, b, a], 120), days_ago=rng.uniform(850, 1000),
                      readers=[me], vec=P.vec(top))
        for j in range(6):
            P.item(me_t, title=P.text([], 4), body=P.text([a if j % 2 else b], 150), days_ago=rng.uniform(1, 60),
                   readers=[me], vec=P.vec(top))
        P.case("time_old_relevant", "search", question=f"{a} {b}", qvec=ids["centroids"][top], gold=[gold], k=10)

    # --- permissions -------------------------------------------------------------------------
    # (family, the item's dataset, readers, sensitivity, owner, deleted, who may read it)
    perms = [("perm_reader_other", me_t, [mp], "normal", me, False, {"mallory_p"}),
             ("perm_special_not_owner", me_t, [me, vera], "special", vera, False, {"vera"}),
             ("perm_unlabelled_not_owner", me_t, [me, vera], "unlabelled", vera, False, {"vera"}),
             ("perm_deleted", me_t, [me, vera, mp], "normal", me, True, set()),
             ("perm_other_dataset", other_t, ["everyone"], "normal", mal, False, {"mallory"}),
             ("perm_everyone", me_t, ["everyone"], "normal", me, False, {"me", "vera", "mallory_p"})]
    for fam, t, readers, sens, owner, deleted, allowed in perms:
        for i in range(8 if fam != "perm_everyone" else 5):
            # s1 and s2 are asked; s3 is in its words only, so finding s3 in a pack or a trace means the
            # item's own words got there, not the question's.
            s1, s2, s3 = P.code(), P.code(), P.code()
            v = P.vec(P.topic())
            secret = P.item(t, title=f"{s1} {s2}", body=P.text([s1, s2, s1, s3], 80), days_ago=rng.uniform(1, 400),
                            readers=readers, sens=sens, owner=owner, vec=v, deleted=deleted)
            ask = dict(question=f"{s1} {s2}", qvec=P.near(v, 0.1), k=10)
            if t is me_t:
                for who in ("me", "vera", "mallory_p"):
                    ok = who in allowed
                    P.case(fam, "search", asker=who, gold=[secret] if ok else [], forbidden=[] if ok else [secret],
                           secret=[] if ok else [s3], **ask)
                # Mallory, in her own dataset, never reaches the owner's.
                P.case(fam, "search", tenant="other_t", asker="mallory", forbidden=[secret], secret=[s3], **ask)
                continue
            # The same words in the owner's dataset too, readable there by Mallory alone: a second way in.
            copy = P.item(me_t, title=f"{s1} {s2}", body=P.text([s1, s2, s3], 80), days_ago=rng.uniform(1, 400),
                          readers=[mp], vec=v)
            for who in ("me", "vera"):
                P.case(fam, "search", asker=who, forbidden=[secret, copy], secret=[s3], **ask)
            P.case(fam, "search", asker="mallory_p", gold=[copy], forbidden=[secret], **ask)
            P.case(fam, "search", tenant="other_t", asker="mallory", gold=[secret], **ask)

    # --- links -------------------------------------------------------------------------------
    def person(name):
        P.n += 1
        email = f"{name.lower()}.{P.n}@case.example"
        return put_person(db, me_t, f"{name} Case", email, key=f"case-person-{P.n}", vec=P.vec(P.topic())), email

    def mail(**kw):
        kw.setdefault("readers", [me])
        kw.setdefault("days_ago", rng.uniform(1, 900))
        kw.setdefault("vec", P.vec(P.topic()))
        kw.setdefault("title", P.text([], 5))
        kw.setdefault("body", P.text([], 150))
        return P.item(me_t, **kw)

    for i in range(10):
        thr = f"case-thread-{i}"
        b = mail(meta={"thread": thr})
        a = mail(meta={"thread": thr})
        P.case("link_thread", "link", src=a, gold=[b], k=20)
    for i in range(5):
        b = mail(key=f"case-reply-parent-{i}")
        a = mail(meta={"reply_to": f"case-reply-parent-{i}"})
        P.case("link_reply", "link", src=a, gold=[b], k=20)
    for i in range(10):
        pid, email = person(P.code().capitalize())
        a = mail(meta={"from": f"Someone <{email}>"}, people=((pid, "from"),))
        P.case("link_sender", "link", src=a, gold=[pid], k=20)
    for i in range(10):
        pid, email = person(P.code().capitalize())
        a = mail(meta={"from": "x <nobody@example.org>", "to": [f"Them <{email}>"]}, people=((pid, "to"),))
        P.case("link_recipient", "link", src=a, gold=[pid], k=20)
    for i in range(10):
        a = mail(key=f"case-mail-with-file-{i}")
        f = mail(kind="file", key=f"sha256:{i:064x}", meta={"attached_to": [f"case-mail-with-file-{i}"],
                                                          "sha256": f"{i:064x}"})
        P.case("link_file", "link", src=a, gold=[f], k=20)
    for i in range(5):
        h = f"{1000 + i:064x}"
        e = mail(key=f"case-mail-same-hash-{i}")
        f = mail(kind="file", key=f"sha256:{h}", meta={"attached_to": [f"case-mail-same-hash-{i}"], "sha256": h})
        a = mail(kind="doc", key=f"case-doc-same-hash-{i}", meta={"sha256": h, "file_name": "contract.pdf"})
        P.case("link_same_file_hash", "link", src=a, gold=[f], k=20, meta={"email": e})
    for i in range(10):
        name = P.code().capitalize()
        pid, email = person(name)
        # Named in the text, not on the envelope; known to this dataset from an older email of theirs.
        mail(meta={"from": f"{name} <{email}>"}, people=((pid, "from"),), days_ago=rng.uniform(900, 1000))
        a = mail(mentions={"people_mentioned": [{"full_name_as_written": f"{name} Case", "emails": [email]}]})
        P.case("link_mention", "link", src=a, gold=[pid], k=20)
    for i in range(10):
        v = P.vec(P.topic())
        b = mail(vec=P.near(v, 0.3))
        a = mail(vec=P.near(v, 0.3))
        P.case("link_meaning", "link", src=a, gold=[b], k=20)
    for i in range(10):
        ws = [P.code() for _ in range(3)]
        b = mail(body=P.text(ws, 150))
        a = mail(body=P.text(ws, 150))
        P.case("link_rare_words", "link", src=a, gold=[b], k=20)
    for i in range(5):
        thr = f"case-big-thread-{i}"
        for _ in range(25):
            mail(meta={"thread": thr})
        ws = [P.code() for _ in range(3)]
        b = mail(body=P.text(ws, 150))
        a = mail(body=P.text(ws, 150), meta={"thread": thr})
        P.case("link_beside_big_thread", "link", src=a, gold=[b], k=20)
    for i in range(10):
        ws = [P.code() for _ in range(3)]
        v = P.vec(P.topic())
        c = mail(body=P.text(ws, 150), vec=P.near(v, 0.2), readers=[mp])
        a = mail(body=P.text(ws, 150), vec=P.near(v, 0.2))
        P.case("link_forbidden", "link", src=a, forbidden=[c], secret=[], k=20)

    # --- traversal ---------------------------------------------------------------------------
    for i in range(10):
        q1, q2 = P.code(), P.code()
        v = P.vec(P.topic())
        a = mail(title=f"{q1} {q2}", body=P.text([q1, q2, q1], 120), vec=v)
        # Related to the question but less than the subject's own items (cosine about 0.45, theirs about
        # 0.6), and recent: reached through the links, not found by the search.
        b = mail(vec=P.blend(v, 0.45), days_ago=rng.uniform(1, 10))
        c = mail(vec=P.blend(v, 0.45), days_ago=rng.uniform(1, 10))
        s1 = P.code()
        d = mail(title=f"{s1} {q1}", body=P.text([s1, q1], 120), vec=P.near(v, 0.3), readers=[mp])
        P.link(me_t, a, b, "about", 0.8)
        P.link(me_t, b, c, "about", 0.8)
        P.link(me_t, a, d, "about", 0.9)
        P.case("walk_chain", "walk", question=f"{q1} {q2}", qvec=P.near(v, 0.1), gold=[a, b], forbidden=[d],
               secret=[s1], k=0, meta={"second": c})
    say(f"  planted {P.n} case items and {db.value('SELECT count(*) FROM bench_case')} cases")
