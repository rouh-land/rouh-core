"""Automatic recall: what Synapse Master holds about what Petar's message is about, before Rouh answers it.

Petar, by voice, 6 October 2026: before the model answers a message of his, Rouh looks up in Master the
people, tasks, projects and topics the message is about, and puts what it finds into that turn as quiet
background, so Rouh remembers everything without talking about everything. Until 10 October code picked them.

Petar, by voice, 10 October 2026: "I definitely don't want answers to be limited to 2.5 seconds. At the very
least, we can do better than that ... I want you to visualize the background calls and the parallel calls,
and see in 2.5 seconds whether they returned results or timed out." And: "I think Clockwork should also use
the synapse and consider the fact that I may be emailing you and asking you for a task myself." So since that
day nothing a look-up finds is dropped at a deadline: the turn's first request waits for it up to
`recall_wait_ms`, the look-ups run on to `CEILING_S`, and what comes back later goes into the turn's next
request or the next message in the chat (`rouh/recalling.py`, which also draws each message's timeline).

Petar, 10 October 2026, after a screenshot of recall on "Add to the open source ideas the following: we should
define our own term for living software. That would help vitality", where the code had picked "define" and
"vitality", missed "living software", "open source ideas" and task 98, and the connection walk brought 24 items,
"Canine reshaping" and an unrelated person among them: "It really has no concept what I am trying to do and what it
relates to. I feel like it is useless adds noise and we should have an LLM call instead." Then: "I see no reason
to leave code - it contributes nothing if we have an LLM call... skip it." So since that day a model, not code,
reads the message, and there is no code to fall back on: when both models fail or are late, nothing is looked
up.

- **What it is about** (`ask`, `resolve`), read by two small models of two companies at the same moment, the
  first answer in the right shape used: Synapse's decision backend's model and automatic recall's second reader,
  each the one the Models page has for it (GPT-4.1 Mini and Haiku 4.5 to start with), each with structured
  output, the same prompt, and `PICK_TIMEOUT_S` to answer. Petar, 10 October 2026: "Make a backup call ...
  switching providers is good option", then "If the cost is like a fraction of a cent, let's always make both
  calls and take the first's results"; both together cost under a cent a message (below), so `RACE` was on until
  20 December 2026, when Petar cut the second reader to a fallback (task 182, cut E): now the second is asked only
  once the first has failed or been silent `HEDGE_S`. The slower is never waited
  for, and never stopped: Petar, 14 October 2026, "don't stop the second one, let it finish even if the rest of
  the flow is triggered. We want to keep the logs and later do evaluations." It runs on to its own end, and
  only then is the recall recorded, with both readings whole, which came first, and how long each took
  (`record`). Each reader is given
  the message; the chat's title, its task when it is a task's, and its last `TURNS_SHOWN` turns, so it
  knows what the message relates to; Master's `PEOPLE_SHOWN` people who matter most, with Petar's own words for
  them from the Rules page (a nickname for a family member, say); the projects; and the open and waiting tasks and
  steps, and those done in the last `DONE_DAYS`, by code and title (`_lists`, the same for a minute, so the
  provider's prompt cache holds it). It answers with people (a ref and the name, the ref taken only with its
  name), people it heard named who are not on the list, task codes, project folders, at most three topics
  as the phrases the person is talking about ("living software", "open source ideas"), and whether two or
  more of them bear on each other. Nothing at all for a greeting, a timer, the time, yes, go ahead. A project
  counts only when the message names it.
- **What is run**, in parallel: one find per thing picked, each holding what was picked (`search.mentioning`
  for a person, their name or address or a link to them; a task's own item and files and a project's tasks
  by folder; `search.containing` for a topic's whole phrase), and, only when the model says they bear on
  each other, one background-mode `synapse_query` asking how they connect, with no answer model, of whose
  pack only `CONNECT_MOST` items count, each scored at least `CONNECT_FROM` and holding one of the things
  picked.

- **As whom**: the asker is the dataset's own person, Petar, and only on his own words: a turn he started
  with them (`signups.PERSON_TURN`, typed, spoken or sent from his own Telegram); a Clockwork reminder or
  scheduled work of his coming due, on its title and words (`WORDS`, set by `timekeeper.deliver`); and an
  email from one of his own addresses that Gmail's Authentication-Results passed (SPF, DKIM or DMARC), on its
  subject and body (`mail_turn.MailTurn.recall_words`, set by `mail_alerts.MailAlerts.handle`). Never in a
  turn a job's report, the heartbeat or anybody else's email started, so never with the permissions of
  somebody whose mail is being handled.
- **How long**: the two models have `PICK_TIMEOUT_S` (the ceiling) to read the message, and the look-ups
  start the moment the first answers, however long it took; a reading not back by then has failed, and with
  neither back nothing is looked up (2 s until 14 October 2026). The turn's first request waits
  for the look-ups at most `recall_wait_ms` (a number of Master's, `WAIT_S` to start with) from the moment the
  message came; they run on to `CEILING_S`, and one not back by then is failed. Nothing that fails ever
  reaches the turn as an error.
- **How much**: at most `TOKENS` tokens of lines, best first (an item two things picked share, then what the
  connection walk found, then each thing's own nearest to now), near-duplicates dropped (the same item twice,
  a forward of an email already in, a calendar series' other days).
- **Where it goes**: one labelled block after the clock (`brain.Brain._system`), its lines in the untrusted
  box (`untrusted.wrap`) because they quote mail and pages; the standing rule about using it is the built-in rule "background-memory" on the Rules page.
  What comes back after the first request goes after the tool results of the turn's next request, or into
  the next message's block, labelled as such (`LATE_LABEL`, `CARRIED_LABEL`).
- **What is kept**: a `recall` trace in Master's Activity (the lab's first tab) with the model's reading (what
  it answered, its time and cost) and every look-up, when it started and ended, what it found and where that
  went; a line in Rouh's log; on the orb a twig for each model's reading (the one used ends "answered first")
  and one per look-up on the turn's line; and under the message in the chat, its timeline, with what was
  picked, who answered first and how long each took (`rouh/recalling.py`).
- **Its switch** is `memory_recall` (`rouh/switches.py`, Evolution, Mutations, under Other switches).

Measured before it landed (10 October 2026), on a copy of live Master with the real model and Voyage: the
48 recall traces in Master's Activity, 9 to 10 October, replayed through the model with each message's own
chat as it stood before it, two passes:

- **What it picked** for the screenshot's message: task 98-04 Ideas and "living software", against "define"
  and "vitality"; 5 items in the turn (the Ideas step and its notes, the "Living software naming" chat, the
  task above it, and one chat about recall itself) against 10 that were not about it. Over the 48: 261 items
  against 410 (5.4 against 8.5 a message), 43,430 tokens against 59,333, the connection walk adding at most 3
  where it added up to 24. "hi", "set a timer for ten minutes", "yes go ahead", "what time is it" and
  "thanks" picked nothing.
- **How long**: the model's own time p50 1.29 s, p95 1.62 s, over 2 s in 1 of 96 calls (3.1 s; the first of
  a cold cache 2.0 s), against about 0.1 s for the code; the finds after it 0.13 s at most; the connection
  walk p50 1.7 s. The whole recall, to its last look-up, p50 2.9 s and p95 3.6 s, against 1.6 s and 2.5 s,
  all inside the first request's wait (`recall_wait_ms`, then 6 s), so the first request goes about 1.3 s later
  at the median than it did.
- **What it costs**, gpt-4.1-mini alone: about 4,400 tokens in and 40 out a message, 84% of them read from
  OpenAI's prompt cache (`prompt_cache_key`), $0.67 a thousand messages ($1.80 a thousand with no cache).

Then both readers, raced, on the same 49 messages twice against live Master, read-only (98 readings):

- **gpt-4.1-mini (OpenAI)**: p50 1.28 s, p95 1.77 s, over 2 s 4 times (5.2 s at worst); $0.00059 a message
  on average, $0.00071 at the 95th ($0.59 a thousand), 94% of its input from the cache; answered first 91
  times.
- **Haiku 4.5 (Anthropic)**: p50 1.88 s, p95 2.36 s, over 2 s 26 times; $0.00115 a message on average,
  $0.00151 at the 95th ($1.15 a thousand), 93% from the cache (marked `cache_control`; its prompt of about
  6,000 tokens is over Haiku's 4,096-token minimum), $0.0071 for the one that writes the cache; answered first
  7 times.
- **Both**: $0.0017 a message on average, $0.0022 at the 95th ($1.73 a thousand). At list prices and the 95th
  percentile prompt (4,774 and 6,038 tokens) with no cache at all, and Haiku writing its cache, $0.0020 +
  $0.0079 = $0.0099: under a cent even then, so `RACE`, both at once on every message.
- **The first answer**: p50 1.28 s, p95 1.69 s, over 2 s once in 98 (2.2 s), against 4 for gpt-4.1-mini
  alone. A hedge at 0.9 s would have asked Haiku for 94 of the 98 anyway.
- **Agreement**: the two picked the same people, tasks and projects 35 times in 98; topics are phrased freely
  and not compared. The answer used is whichever came first.

Reading the message and matching what it names (`ask`, `resolve`) are in `autorecall_understanding.py`, the
look-ups in `autorecall_lookups.py`, their order in `autorecall_ranking.py` and the block's lines in
`autorecall_words.py`; the run, its record, the wait and the switch are here.
"""
from __future__ import annotations

import concurrent.futures
import contextvars
import json
import logging
import threading
import time

from . import db, numbers, people, search
from .autorecall_lookups import (
    _POOL, CEILING_S, CONNECT_FROM, Call, Entity, Lookups, _connect, _in_thread, _look_up, _vocabulary, question,
)
from .autorecall_understanding import MOST_CHARS, PICK_TIMEOUT_S, Pick, PickFailed, ask, resolve
from .autorecall_words import (  # noqa: F401 - the block's, which `recalling`, `slack_team` and `jobmemory` read here
    CARRIED_LABEL, LATE_LABEL, TOKENS, block, lines,
)

log = logging.getLogger("rouh.synapse.autorecall")

SWITCH = "memory_recall"
TITLE = ("Automatic memory recall: before Rouh answers you, a small model reads what your message is about, "
         "and the people, tasks and topics it picks are looked up in Synapse Master")

#: How long the turn's first request waits for the look-ups at most, from the moment the message came, in
#: seconds, until a dataset says otherwise (`recall_wait_ms`, `wait_seconds`).
WAIT_S = int(numbers.BY_KEY["recall_wait_ms"].value) / 1000.0
#: Where recall used to be cut off, until 10 October 2026: a marker on each message's timeline.
OLD_BUDGET_S = 2.5
#: Words to recall on in a turn a note of Rouh's started, as the person's own: a Clockwork reminder or
#: scheduled work of theirs coming due (`timekeeper.deliver`). Empty everywhere else.
WORDS: contextvars.ContextVar[str] = contextvars.ContextVar("recall_words", default="")


def run(ds: dict, text: str, *, chat_id: str = "", look: Lookups | None = None, say=None,
        ceiling: float = CEILING_S, timeout: float | None = None) -> dict:
    """The model's reading of one message, then its look-ups, every one run to its end or to `ceiling` seconds,
    with everything measured.

    `chat_id` is the chat the message is in, whose title, task and last turns the model reads it with. `look`
    is where it is all kept as it goes, for whoever reads it before this returns. `say(event, call)` is told as
    the model's reading and each look-up starts and ends, and `say("named", None)` once the model has answered.
    Returns `{"entities", "calls", "items": [ids best first], "hits", "connect", "ms", "names_ms", "why",
    "pick"}`. When both models fail or are not back in `PICK_TIMEOUT_S` (`timeout`), nothing is looked up. A
    look-up not back by the ceiling has failed, and its call says so."""
    began = time.monotonic()
    look = look if look is not None else Lookups()
    me = people.me(ds)
    # Somebody limited to some of the person's silos reads only those (`rouh/silos.py`).
    from .. import silos

    asked_as = silos.asker(silos.limit_now(), me)
    readers = search.readers_for(asked_as)
    _vocabulary(ds, text, look, say, readers)
    from . import datasets

    model = str(datasets.settings(ds).recall_first_model)
    ents: list[Entity] = []
    try:
        got, lists, look.pick = ask(ds, text, chat_id=chat_id, me=me, timeout=timeout, say=say,
                                    calls=look.pick_calls)
        look.pick.related = bool(got.get("related"))
        ents = resolve(ds, got, lists, text=text, me=me, readers=readers)
        if not ents:
            look.why = "the message is about nothing to look up"
    except PickFailed as exc:
        look.pick = exc.pick
        look.why = "neither model could read the message, so nothing was looked up"
        log.info("recall: %s (%s)", look.why, exc.pick.error)
    except Exception as exc:  # noqa: BLE001 - a reading that cannot be used looks nothing up
        log.exception("recall: the models' reading could not be used")
        look.pick = look.pick or Pick(model=model, ok=False, error=f"{type(exc).__name__}: {exc}"[:300])
        look.why = "the models' reading could not be used, so nothing was looked up"
    look.names_ms = int((time.monotonic() - began) * 1000)
    look.entities = ents
    look.named = True
    if say:
        say("named", None)
    if not ents:
        out = look.found()
        out["ms"] = look.names_ms
        return out
    jobs: list[concurrent.futures.Future] = []

    def start(call: Call, fn, *args) -> None:
        with look.lock:
            look.calls.append(call)
        if say:
            say("start", call)
        jobs.append(_POOL.submit(_in_thread, call, say, look, fn, *args))

    for n, e in enumerate(ents):
        start(Call(f"{n}", "synapse_find", f"Recalling {e.label}", time.monotonic()), _look_up, ds, e, readers)
    # How they connect only when the model says they bear on each other: a walk between unrelated things
    # wanders, and what it wanders to is noise in the turn.
    if len(ents) >= 2 and look.pick is not None and look.pick.related:
        start(Call(f"{len(ents)}", "synapse_query", f"Recalling how {question(ents).rsplit(':', 1)[0]} connect",
                   time.monotonic()), _connect, ds, ents, asked_as)
    concurrent.futures.wait(jobs, timeout=max(0.0, began + ceiling - time.monotonic()))
    for call in list(look.calls):
        if not call.ended:
            call.end(say, False, f"not back in {ceiling:g} s")
    out = look.found()
    out["ms"] = int((time.monotonic() - began) * 1000)
    return out


def record(ds: dict, text: str, got: dict, made: dict, *, chat_id: str = "", bars: list[dict] | None = None,
           why: str = "") -> str | None:
    """The recall in Master's Activity, as a trace of its own, and one line in Rouh's log. Written once the
    turn is over and every look-up has ended, never in anybody's way. The trace's id back, or None.

    `made` is what went into the turns: `{"shown": [ids], "tokens", "text", "items": [{"id", "title", "when"}]}`.
    `bars` is each look-up as the message's timeline draws it (`recalling.MessageMemory.timeline`): its start
    and end from the moment the message came, its items, and its outcome - `in_time` (back for the turn's first
    request), `empty` (back with nothing), `late` (into the turn's next request), `carried` (kept for the next
    message in the chat) or `failed`."""
    from .trace import Trace

    calls = got.get("calls") or []
    bars = bars or []
    outcome = {b["id"]: b.get("outcome") for b in bars}
    pick: Pick | None = got.get("pick")
    if pick is not None:
        # The slower reader is never waited for by the turn; here, after it, for whether it agreed. It has
        # `PICK_TIMEOUT_S` from when it was asked; `recalling.MessageMemory` calls this once it has ended
        # (`Pick.when_settled`), so this wait is for anybody else calling it.
        asked = [r.asked for r in pick.readers if r.asked]
        pick.settle((max(asked) if asked else time.monotonic()) + PICK_TIMEOUT_S + 0.5)
    readers = "; ".join(f"{r.model} {r.ms if r.ms is not None else '-'} ms"
                        + (" first" if r.won else "") + ("" if r.valid else f" failed ({r.error})")
                        + ("" if r.agreed is None else " agreed" if r.agreed else " disagreed")
                        + f" ${r.cost:.5f}" for r in (pick.readers if pick else []))
    log.info("recall for %s: %d ms (read by %s in %d ms: %s), %d looked up (%s); %d items, %d tokens%s", chat_id,
             got.get("ms", 0), pick.model if pick and pick.ok else "nobody", pick.ms if pick else 0, readers or "-",
             len(got.get("entities") or []),
             "; ".join(f"{c.what[len('Recalling '):]}: {c.ms if c.ms is not None else '-'} ms, {c.count}, "
                       f"{outcome.get(c.id) or ('ok' if c.ok else 'failed')}"
                       + ("" if c.ok else f" ({c.error})") for c in calls) or got.get("why", ""),
             len(made.get("shown") or []), made.get("tokens", 0), f" ({why})" if why else "")
    if pick is None:
        return None
    # Each reading whole, the slower too, for evaluating the two readers against each other later.
    first = min((r.asked for r in pick.readers if r.asked), default=0.0)
    for r in pick.readers:
        if not r.asked:
            continue
        log.info("recall reading for %s by %s (%s, %s): %s, started at %d ms, %s ms, $%.5f%s, answer %s", chat_id,
                 r.model, r.provider, r.call.id,
                 "used, answered first" if r.won else "not used, answered second" if r.valid else "failed",
                 int((r.asked - first) * 1000), r.ms if r.ms is not None else "-", r.cost,
                 f" ({r.error})" if not r.valid else " agreed" if r.agreed else " disagreed" if r.agreed is False else "",
                 json.dumps(r.said, ensure_ascii=False, separators=(",", ":")) if r.said else "-")
    try:
        t = Trace(ds["id"], "recall", f"Automatic recall: {text[:110]}", by="rouh")
        with t.step("picked", "What the message is about, read by two models of two companies at once, the first "
                              "answer used: people, tasks, projects, topics, and whether they bear on each other") as st:
            st.data.update({"message": text[:MOST_CHARS], "ms": got.get("names_ms"), "model": pick.model,
                            "provider": pick.provider, "model_ms": pick.ms, "mode": pick.mode,
                            "context_ms": pick.context_ms, "ok": pick.ok, "error": pick.error,
                            "prompt_tokens": pick.prompt_tokens, "answer": pick.said, "related": pick.related,
                            "readers": [{**r.shown(), "call": r.call.id, "served": r.served, "answer": r.said,
                                         "tokens_in": r.tokens_in,
                                         "tokens_cached": r.tokens_cached, "tokens_out": r.tokens_out,
                                         "start_ms": None if not r.asked else int((r.asked - min(
                                             x.asked for x in pick.readers if x.asked)) * 1000)}
                                        for r in pick.readers],
                            "chat": chat_id, "entities": [
                {"kind": e.kind, "label": e.label, "words": e.words, "phrases": e.phrases, "person": e.person,
                 "item": e.item, "folder": e.folder} for e in got.get("entities") or []]})
            for r in pick.readers:
                if r.asked:
                    t.call(kind="generate", purpose="recall_pick", backend=r.provider, model=r.model,
                           version=r.served, ms=r.ms, tokens_in=r.tokens_in, tokens_out=r.tokens_out, cost=r.cost,
                           ok=r.valid, error=r.error)
        with t.step("look_ups", "One find per thing named, and how they connect, in parallel, each to its end") as st:
            st.data.update({"calls": [{"tool": c.tool, "what": c.what, "ms": c.ms, "items": c.count, "ok": c.ok,
                                       "error": c.error, **{k: b[k] for b in bars if b["id"] == c.id
                                                            for k in ("start_ms", "end_ms", "outcome")}}
                                      for c in calls],
                            "seeds": [b for b in bars if b["id"] == "seeds"],
                            "connect_query": (got.get("connect") or {}).get("query"),
                            "connect_trace": (got.get("connect") or {}).get("trace"),
                            "connect_walked": (got.get("connect") or {}).get("walked"),
                            "connect_kept": (got.get("connect") or {}).get("ids"),
                            "connect_from": CONNECT_FROM})
        with t.step("block", "What went into the turns, best first, near-duplicates out: in the first request, "
                             "after the tools of a later one, or with the next message") as st:
            st.data.update({"items": made.get("shown") or [], "tokens": made.get("tokens", 0),
                            "budget": TOKENS, "used": bool(made.get("shown")), "text": made.get("text", ""),
                            "where": made.get("items") or []})
        t.finish("done", ms_total=got.get("ms"), items=len(made.get("shown") or []), tokens=made.get("tokens", 0))
        # The recall's own time, not the few milliseconds writing it down took.
        db.run("UPDATE synapse.trace SET ms = %s WHERE id = %s", (int(got.get("ms") or 0), t.id))
        return str(t.id)
    except Exception:  # noqa: BLE001 - the record is never worth a failure anywhere else
        log.exception("recall: its trace could not be written")
        return None


#: `recall_wait_ms` as the last recall read it, for a turn whose recall has not read its dataset yet.
_wait = {"s": WAIT_S}


def wait_seconds(ds: dict | None = None) -> float:
    """How long the turn's first request waits for recall: the dataset's `recall_wait_ms`, remembered for the
    next turn, or the last one read when no dataset is given."""
    if ds is not None:
        from . import datasets

        try:
            _wait["s"] = max(0, int(datasets.settings(ds).recall_wait_ms)) / 1000.0
        except Exception:  # noqa: BLE001 - a number that cannot be read is the last one that could
            log.exception("recall: its wait could not be read")
    return _wait["s"]


def on(org_id) -> bool:
    from .. import switches

    return switches.on(SWITCH, org_id)


_registered: set[str] = set()
_lock = threading.Lock()


def register(org_id: str) -> None:
    """The switch, under Other switches in Evolution, Mutations, the first time this process recalls for an organisation."""
    with _lock:
        if org_id in _registered:
            return
        _registered.add(org_id)
    try:
        from .. import switches

        switches.register(SWITCH, TITLE, org_id=org_id)
    except Exception:  # noqa: BLE001
        log.exception("recall: its switch could not be registered")
