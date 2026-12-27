"""What a message is about, for automatic recall (`autorecall.run`): the question two small models are asked,
with the lists and the chat they read it with (`ask`), and the people, tasks, projects and topics their answer
names, matched to Synapse Master's own (`resolve`).

Moved whole out of `autorecall.py`, whose docstring says why a model reads the message, and what it costs.
What is picked is looked up in `autorecall_lookups.py`."""
from __future__ import annotations

import concurrent.futures
import logging
import re
import threading
import time
from dataclasses import dataclass, field

from . import ai, db, people, search
from .autorecall_lookups import CEILING_S, MOST_ENTITIES, Call, Entity
from .autorecall_words import _tokens_of

log = logging.getLogger("rouh.synapse.autorecall")

#: The longest message read, in characters.
MOST_CHARS = 2000
#: The models reading the message are given as long as a look-up, in seconds: a reading not back by then has
#: failed, and with neither back nothing is looked up. 2 s until 14 October 2026, when Petar said: "there seems
#: to be a time limit of 2s and then calls are failed/stop and the synapse search does not continue. Remove the
#: 2 second limit." A slow reading now only goes into the turn later (`recall_wait_ms`, `rouh/recalling.py`).
PICK_TIMEOUT_S = CEILING_S
#: Petar, 10 October 2026: "If the cost is like a fraction of a cent, let's always make both calls and take the
#: first's results." Off since 20 December 2026 (task 182, step 182-34, cut E: "The lookup on each message runs
#: without Haiku: gpt-4.1-mini alone, with Haiku only if that fails"): the second reader cost three times the
#: first ($0.0088 a message against $0.0029, 1 to 14 December) and was used only when it came back first. So the
#: second is asked only once the first has failed, answered in the wrong shape, or been silent `HEDGE_S`
#: ("Make a backup call ... switching providers is good option").
RACE = False
#: How long the first reader may be silent before the second is asked, in seconds. The first, gpt-4.1-mini,
#: answered in 5.2 s at the 99th percentile and 9.5 s at the slowest (859 readings, 6 to 20 December), so the
#: second is asked for about one message in a hundred, and at once whenever the first fails. 0.9 s until then,
#: when racing was on and this was only its fallback.
HEDGE_S = 8.0
#: People the model is shown by name, at most: those who matter most to Petar (`people.value`), with anybody
#: he has a word for. Somebody else it hears named is found by their whole name or address.
PEOPLE_SHOWN = 150
#: Turns of the conversation before the message the model reads, at most, and how much of each.
TURNS_SHOWN = 6
TURN_CHARS = 500
#: Done tasks and steps are shown to the model for this many days after they were done, beside the open ones.
DONE_DAYS = 21
#: How much somebody matters before anything links to them (`people.value`): a word of Petar's whose meaning
#: only names such people is not taken for one of them.
UNLINKED = 0.3


# --- what the message is about: one model call ----------------------------------------------------------------

PICK_INSTRUCTIONS = """You read one message ‹owner› sent to Rouh, ‹his› assistant, and say what in ‹his› memory
(Synapse Master: ‹his› mail, meetings, calendar, notes, tasks and chats) is worth looking up before Rouh
answers it: the people, tasks, projects and topics the message is actually about.

Read the message with the conversation before it and the chat it is in, so you know what it relates to.

- people: each person on the list the message means, as their ref and their name exactly as the list has
  them ("P7 Robert Smith"): by name, by ‹owner›'s own word for them, or because the conversation makes plain
  who "she" or "him" is. Somebody named who is not on the list goes in other_people, as the message writes
  them (a name or an email address); never guess a different person for them. Never ‹owner› ‹himself›.
- tasks: the code alone (98, 98-04) of each task or step on the list the message is about: by its number,
  by its title, or by what ‹owner› calls it ("the open source ideas" is a step called Ideas under a task about
  open-sourcing). The chat's own task only when the message is about its work, not for every message in it.
- projects: almost always empty. The folder of a project on the list only when the message names that
  project and is about everything in it ("what is open in Acme"). Never because a task you picked is in it.
- Rouh is the assistant the message is written to: never a person, a topic or a project because the
  message mentions Rouh or is about Rouh's own screens and features.
- topics: at most three phrases the message is about, in the message's own words or the name the thing is
  known by, two to four words where it can ("living software", "open source ideas", "speaker diarisation").
  One word only when it is a distinctive name: a product, a company, a place ("Traxxas", "Soniox",
  "Camden Market"), never a common noun ("beach", "transcription"). Never an ordinary word, a verb, words
  about the conversation itself ("define", "useless",
  "corrections", "screenshot", "noise"), or a phrase of your own making that the message does not say.
  Never a person, task or project you already picked.
- related: true only when two or more of what you picked bear on each other in this message, so that how
  they connect is worth asking. Otherwise false.

A message that needs nothing from memory (a greeting, a timer, the time, thanks, yes, go ahead, a
correction to wording or layout with nothing to look up) gets every list empty. Fewer and right is better
than more: when unsure, leave it out."""

#: The answer's shape, held by structured output.
PICK_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["people", "other_people", "tasks", "projects", "topics", "related"],
    "properties": {
        "people": {"type": "array", "items": {"type": "string"}},
        "other_people": {"type": "array", "items": {"type": "string"}},
        "tasks": {"type": "array", "items": {"type": "string"}},
        "projects": {"type": "array", "items": {"type": "string"}},
        "topics": {"type": "array", "items": {"type": "string"}},
        "related": {"type": "boolean"},
    },
}


@dataclass
class Reader:
    """One model asked to read the message: each of the two companies' (`ask`)."""
    model: str
    provider: str                                   # openai or anthropic
    call: "Call"                                    # its twig on the orb and its bar on the timeline
    asked: float = 0.0                              # time.monotonic()
    ms: int | None = None
    ok: bool = False
    valid: bool = False                             # back with an answer in the shape asked for
    error: str = ""
    cost: float = 0.0
    tokens_in: int = 0
    tokens_cached: int = 0
    tokens_out: int = 0
    served: str = ""                                # the model's own dated name, as it answered
    said: dict = field(default_factory=dict)
    won: bool = False                               # its answer is the one used
    agreed: bool | None = None                      # the other's answer picked the same people, tasks, projects

    def shown(self) -> dict:
        return {"model": self.model, "provider": self.provider, "ms": self.ms, "ok": self.ok and self.valid,
                "error": self.error, "won": self.won, "agreed": self.agreed, "cost": round(self.cost, 6)}


@dataclass
class Pick:
    """The models' reading of one message, for the trace, the timeline and the log: who answered first, and
    what each of them took and cost."""
    model: str = ""                                 # the one whose answer is used, or the first asked
    provider: str = ""
    ms: int = 0                                     # from asking to the answer used
    ok: bool = True
    error: str = ""
    said: dict = field(default_factory=dict)        # the answer used, as it was given
    related: bool = False
    context_ms: int = 0
    prompt_tokens: int = 0                          # the prompt's size, on the safe side (`_tokens_of`)
    mode: str = ""                                  # race (both at once) or hedge (the second when the first is slow)
    readers: list = field(default_factory=list)
    pending: list = field(default_factory=list, repr=False)   # the readers' futures, the slower still running

    @property
    def cost(self) -> float:
        return sum(r.cost for r in self.readers)

    def when_settled(self, fn) -> None:
        """Call `fn()` once every reader asked has ended, on the thread the last one ended on, or now when
        they all have: so the slower is waited for without anything being held up by it."""
        pending = list(self.pending)
        left = [len(pending)]
        lock = threading.Lock()

        def one(_f) -> None:
            with lock:
                left[0] -= 1
                last = left[0] == 0
            if last:
                fn()

        if not pending:
            fn()
        for f in pending:
            f.add_done_callback(one)

    def settle(self, until: float) -> None:
        """Wait, at most until `until` (time.monotonic()), for the slower reader, and say whether it agreed."""
        concurrent.futures.wait(self.pending, timeout=max(0.0, until - time.monotonic()))
        winner = next((r for r in self.readers if r.won), None)
        for r in self.readers:
            if winner is not None and r is not winner and r.valid:
                r.agreed = _same(r.said, winner.said)

    def shown(self) -> dict:
        return {"model": self.model, "provider": self.provider, "ms": self.ms, "ok": self.ok, "error": self.error,
                "cost": round(self.cost, 6), "related": self.related, "mode": self.mode,
                "readers": [r.shown() for r in self.readers]}


def _things(got: dict) -> tuple:
    people_ = sorted(str(p).split(" ", 1)[0] for p in got.get("people") or [])
    tasks = sorted(m.group(0) for m in (re.search(r"\d+(?:-\d+)*", str(t)) for t in got.get("tasks") or []) if m)
    return (people_, sorted(people.norm_name(p) for p in got.get("other_people") or []), tasks,
            sorted(str(p).strip("/") for p in got.get("projects") or []))


def _same(a: dict, b: dict) -> bool:
    """Whether two readings looked up the same people, tasks and projects (topics are phrased freely)."""
    return _things(a) == _things(b)


def _valid(got) -> bool:
    return isinstance(got, dict) and all(isinstance(got.get(k), list) for k in
                                         ("people", "other_people", "tasks", "projects", "topics")) \
        and isinstance(got.get("related"), bool)


_LISTS: dict[str, tuple[float, dict]] = {}


def _word_person(scope: str, w: dict) -> str | None:
    """Who an entry of the owner's vocabulary means: the person it is about, else a person called by the word
    itself (a family nickname), else one
    whose address the meaning holds (Bo's bo@example.com), else the one called by the meaning's first name, when
    there is one who matters more than a contact nothing links to."""
    own = next((str(c["id"]) for c in w.get("context") or [] if c.get("type") == "person" and c.get("id")), "")
    if own:
        return own
    term, meaning = str(w.get("term") or "").strip(), str(w.get("meaning") or "")
    pid = _best(scope, people.find_all(scope, "name", people.norm_name(term)))
    for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", meaning):
        pid = pid or people.find(scope, "email", e.lower())
    if not pid:
        head = re.split(r"[,;(]", meaning, maxsplit=1)[0]
        pid = _best(scope, people.find_all(scope, "name", people.norm_name(head)), sure=False)
    return pid


def _best(scope: str, pids: list[str], *, sure: bool = True) -> str | None:
    """Of several people a name could be, the one who matters most (`people.value`); with `sure` off, nobody
    who matters no more than a contact nothing links to."""
    if not pids:
        return None
    rows = db.rows("SELECT id, meta FROM synapse.item WHERE dataset_id = %s AND id = ANY(%s::uuid[])", (scope, pids))
    if not rows:
        return None
    value = lambda r: float((r["meta"] if isinstance(r["meta"], dict) else {}).get("value") or 0)  # noqa: E731
    best = max(rows, key=value)
    if not sure and value(best) <= UNLINKED:
        return None
    return best["id"]


def _code_key(code: str) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in code.split("-"))


def _tasks_listed() -> list[dict]:
    """Rouh's open and waiting tasks and steps, and those done in the last `DONE_DAYS`, each with its code
    (98, 98-04) and title, in the order of their codes. A task that has no code cannot be named by one."""
    from .. import searching
    from ..models import Task

    since = time.time() - DONE_DAYS * 86400
    out = []
    # bounded: six short columns, at most once a minute (`_lists`): 0.14 s for 20,000 made-up tasks
    for t in Task.objects.filter(archived_at__isnull=True).values("id", "number", "title", "state", "folder",
                                                                   "closed_at"):
        if t["state"] == "done" and (t["closed_at"] or 0) < since:
            continue
        code = str(t["number"]) if t["number"] is not None else searching.number_of_folder(t["folder"] or "")
        if code:
            out.append({**t, "code": code})
    return sorted(out, key=lambda t: _code_key(t["code"]))


def _lists(ds: dict, me: str) -> dict:
    """What the model is shown of Master and the workspace, the same for every message for a minute, so
    the provider's prompt cache holds it: the people who matter most with the owner's words for them, the
    projects, and the tasks. `{"text", "people": {ref: id}, "tasks": {code: row}, "projects": {folder: name}}`."""
    key = str(ds["id"])
    got = _LISTS.get(key)
    if got and time.time() - got[0] < 60:
        return got[1]
    from .. import keeping, vocabulary

    scope = people.home_id(ds)
    rows = db.rows("SELECT id, title, meta->>'organisation' AS org FROM synapse.item WHERE dataset_id = %s "
                   "AND kind = 'person' AND deleted_at IS NULL AND id <> %s::uuid "
                   "ORDER BY coalesce((meta->>'value')::float, 0) DESC, id LIMIT %s", (scope, me, PEOPLE_SHOWN))
    calls: dict[str, list[str]] = {}
    words = []
    for w in vocabulary.entries(ds):
        pid = _word_person(scope, w)
        if pid and pid != me:
            calls.setdefault(pid, []).extend(vocabulary.names(w))
            if all(r["id"] != pid for r in rows):
                row = _person_row(scope, pid)
                if row:
                    rows.append({"id": row["id"], "title": row["title"], "org": (row["meta"] or {}).get("organisation")})
            words.append(vocabulary.line(w))
    refs, names, lines = {}, {}, []
    for n, r in enumerate(rows, 1):
        ref = f"P{n}"
        refs[ref] = r["id"]
        names[r["id"]] = " ".join(str(r["title"] or "").split())
        line = f"{ref} {names[r['id']]}"
        if r.get("org"):
            line += f" ({' '.join(str(r['org']).split())[:60]})"
        if calls.get(r["id"]):
            line += " - ‹owner› calls them " + " and ".join(f"\"{c}\"" for c in calls[r["id"]])
        lines.append(line)
    projects = {p["folder"]: p["name"] for p in keeping.projects_now().values() if p.get("folder") and p.get("name")}
    tasks = {t["code"]: t for t in _tasks_listed()}
    task_lines = [f"{c} {' '.join(str(t['title']).split())}" + (" (done)" if t["state"] == "done" else
                                                               " (waiting)" if t["state"] == "waiting" else "")
                  for c, t in tasks.items()]
    text = ("\n\nPEOPLE (the ones who matter most to ‹owner›; ref, name, organisation):\n" + "\n".join(lines) +
            ("\n\n‹owner›'S OWN WORDS FOR PEOPLE (‹his› vocabulary):\n" + "\n".join(words) if words else "") +
            "\n\nPROJECTS (folder: name):\n" + "\n".join(f"{f}: {n}" for f, n in sorted(projects.items())) +
            "\n\nTASKS AND STEPS (code, title; open unless it says otherwise):\n" + "\n".join(task_lines))
    out = {"text": text, "people": refs, "names": names, "calls": calls, "tasks": tasks, "projects": projects}
    _LISTS[key] = (time.time(), out)
    return out


def _chat_said(chat_id: str, text: str) -> str:
    """The chat the message is in, for the model: its title, its task, and the turns before the message."""
    if not chat_id:
        return ""
    from .. import conversations, searching
    from ..models import objects as tables

    parts = []
    try:
        chat = conversations.store().get_chat(chat_id)
        task = conversations.task_of(chat_id)
    except Exception:  # noqa: BLE001 - a chat that cannot be read is a message read alone
        log.exception("recall: the chat %s could not be read", chat_id)
        return ""
    if chat is not None and chat.title:
        parts.append(f"THE CHAT: \"{chat.title}\"")
    if task is not None:
        code = str(task.number) if task.number is not None else searching.number_of_folder(task.folder or "")
        parts.append(f"THE CHAT IS THE TASK'S: {code} {task.title}".strip())
    rows = list(tables.ChatMessage.objects.filter(chat_id=chat_id).order_by("-seq")
                .values("role", "body")[:TURNS_SHOWN + 1])[::-1]
    if rows and rows[-1]["role"] == "user" and " ".join(str(rows[-1]["body"]).split()) == " ".join(text.split()):
        rows = rows[:-1]
    rows = rows[-TURNS_SHOWN:]
    if rows:
        turns = []
        for r in rows:
            body = " ".join(str(r["body"] or "").split())
            body = body[:TURN_CHARS] + ("..." if len(body) > TURN_CHARS else "")
            turns.append(f"{'‹owner›' if r['role'] == 'user' else 'Rouh'}: {body}")
        parts.append("THE CONVERSATION BEFORE THE MESSAGE (oldest first):\n" + "\n".join(turns))
    return "\n\n".join(parts)


_ASKERS = concurrent.futures.ThreadPoolExecutor(max_workers=16, thread_name_prefix="recall-pick")

def readers_of(s) -> list[tuple[str, str]]:
    """The two models asked to read a message, `(model, provider)`: automatic recall's first and second
    readers, each the one the Models page has for it (`numbers.MODEL_USES`).
    Until 18 October 2026 a second reader of the same company as the first was swapped for the other
    company's; nothing is swapped now (Petar: "Whatever we select here should be the one called"), and
    the Models page says the two are best of two companies."""
    first, second = str(s.recall_first_model), str(s.recall_second_model)
    return [(first, ai.backend_of(first)), (second, ai.backend_of(second))]


def ask(ds: dict, text: str, *, chat_id: str = "", me: str, timeout: float | None = None, say=None,
        calls: list | None = None, race: bool | None = None) -> tuple[dict, dict, Pick]:
    """The models' reading of the message: `(the answer used, the lists they were shown, the Pick)`.

    Two models of two companies are asked the same thing (`readers_of`). With `race` (`RACE`, since both
    together cost well under a cent a message), both at the same moment; otherwise the second only once the
    first has failed or been silent `HEDGE_S`. The first answer in the right shape is used; the other is never
    stopped, and runs on to its own end or `timeout`, so the trace and the log keep its answer too, how long it
    took and whether it agreed (`Pick.settle`, `record`). Each is a twig and a
    bar (`say`, and `calls`, where their `Call`s are kept). Raises PickFailed when neither has answered by
    `timeout`; the Pick says how each went either way."""
    from . import datasets

    began = time.monotonic()
    timeout = PICK_TIMEOUT_S if timeout is None else timeout
    race = RACE if race is None else race
    s = datasets.settings(ds)
    pick = Pick(mode="race" if race else "hedge")
    lists = _lists(ds, me)
    said = _chat_said(chat_id, text)
    pick.context_ms = int((time.monotonic() - began) * 1000)
    instructions = PICK_INSTRUCTIONS + lists["text"]
    words = (said + "\n\n" if said else "") + "THE MESSAGE:\n" + text[:MOST_CHARS]
    pick.prompt_tokens = _tokens_of(instructions + words)
    asked = time.monotonic()
    deadline = asked + timeout
    owner = datasets.owner_of(ds)
    for n, (model, provider) in enumerate(readers_of(s)):
        call = Call(f"pick{n}", "recall_pick", f"Reading the message with {model}", 0.0)
        pick.readers.append(Reader(model=model, provider=provider, call=call))
        if calls is not None:
            calls.append(call)
    pick.model, pick.provider = pick.readers[0].model, pick.readers[0].provider
    done = threading.Event()
    claim = threading.Lock()
    closed = []                       # set once the answer is chosen, or none came in time

    def read(r: Reader) -> None:
        try:
            got = ai.generate(model=r.model, instructions=instructions, text=words, schema=PICK_SCHEMA,
                              name="recall_pick", purpose="recall_pick", owner=owner, max_tokens=400,
                              cache_key=f"recall-pick-{ds['id']}", timeout=max(0.05, deadline - time.monotonic()))
        except Exception as exc:  # noqa: BLE001 - the other reader may still answer
            r.ms = int((time.monotonic() - r.asked) * 1000)
            r.error = (f"not back in {timeout:g} s" if isinstance(exc, TimeoutError)
                       else f"{type(exc).__name__}: {exc}"[:300])
            r.call.end(say, False, r.error)
            done.set()
            return
        r.ms = int((time.monotonic() - r.asked) * 1000)
        usage = got.pop("_usage", {}) or {}
        r.cost = float(got.pop("_cost", 0) or 0)
        r.served = str(got.pop("_model", "") or r.model)
        got.pop("_ms", None)
        r.tokens_in = sum(int(usage.get(k, 0) or 0) for k in
                          ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        r.tokens_cached = int(usage.get("cache_read_input_tokens", 0) or 0)
        r.tokens_out = int(usage.get("output_tokens", 0) or 0)
        r.ok, r.said, r.valid = True, got, _valid(got)
        if not r.valid:
            r.error = "its answer was not in the shape asked for"
        r.call.count = sum(len(got.get(k) or []) for k in ("people", "other_people", "tasks", "projects", "topics")) \
            if r.valid else 0
        # The first answer in the right shape is the one used, claimed the moment it is back, so its twig says so.
        with claim:
            if r.valid and not closed:
                closed.append(r)
                r.won = r.call.won = True
        r.call.end(say, r.valid, r.error)
        done.set()

    def start(r: Reader) -> None:
        r.asked = r.call.started = time.monotonic()
        if say:
            say("start", r.call)
        pick.pending.append(_ASKERS.submit(read, r))

    start(pick.readers[0])
    if race:
        start(pick.readers[1])
    winner = None
    while winner is None:
        left = deadline - time.monotonic()
        if left <= 0:
            break
        second_waiting = not pick.readers[1].asked
        first = pick.readers[0]
        if second_waiting and (first.call.ended and not first.valid
                               or time.monotonic() - asked >= HEDGE_S):
            start(pick.readers[1])
            continue
        done.wait(min(left, max(0.01, asked + HEDGE_S - time.monotonic())) if second_waiting else left)
        done.clear()
        winner = next((r for r in pick.readers if r.won), None)
        if winner is None and all(r.call.ended for r in pick.readers if r.asked) and not second_waiting:
            break
    with claim:
        winner = next((r for r in pick.readers if r.won), None)
        closed.append(None)
    for r in pick.readers:
        if r.asked and not r.call.ended and winner is None:
            r.error = f"not back in {timeout:g} s"
            r.call.end(say, False, r.error)
    if winner is None:
        pick.ok = False
        pick.ms = int((time.monotonic() - asked) * 1000)
        pick.error = "; ".join(f"{r.model}: {r.error or 'not asked'}" for r in pick.readers)
        raise PickFailed(pick)
    pick.model, pick.provider, pick.ms, pick.said = winner.model, winner.provider, winner.ms or 0, winner.said
    return dict(winner.said), lists, pick


class PickFailed(RuntimeError):
    def __init__(self, pick: Pick) -> None:
        super().__init__(pick.error)
        self.pick = pick


def _person_named(scope: str, said: str, me: str) -> str | None:
    """Somebody the model heard named who is not on its list: by address, else by whole name."""
    said = said.strip()
    if "@" in said:
        return people.find(scope, "email", said.lower())
    norm = people.norm_name(said)
    pid = _best(scope, [p for p in people.find_all(scope, "name", norm) if p != me])
    if pid or not norm or " " in norm:
        return pid
    # A first name alone: whoever of those who have it matters more than a contact nothing links to.
    rows = db.rows("SELECT DISTINCT x.item_id FROM synapse.identity x JOIN synapse.item i ON i.dataset_id = x.scope_id "
                   "AND i.id = x.item_id WHERE x.scope_id = %s AND x.type = 'name' AND x.value LIKE %s AND "
                   "i.kind = 'person' AND i.deleted_at IS NULL LIMIT 60", (scope, norm.replace("%", "") + " %"))
    return _best(scope, [r["item_id"] for r in rows if r["item_id"] != me], sure=False)


def _task_item(ds: dict, row: dict, readers: list[str]) -> str | None:
    """A Rouh task's own item in Master."""
    keys = [f"task:{row['id']}"] + ([f"task:task-{row['number']}"] if row.get("number") is not None else [])
    got = db.row("SELECT i.id FROM synapse.item i WHERE i.dataset_id = ANY(synapse.scope(%s)) AND i.kind = 'task' "
                 "AND i.source_key = ANY(%s) AND i.deleted_at IS NULL AND " + search.readable_sql("i") +
                 " ORDER BY i.stored_at DESC LIMIT 1", (ds["id"], keys, readers))
    return got["id"] if got else None


def resolve(ds: dict, got: dict, lists: dict, *, text: str = "", me: str, readers: list[str]) -> list[Entity]:
    """What the model picked, as things to look up, people first, at most `MOST_ENTITIES`. A ref, code or
    folder the lists do not have is something the model made up, and is left out."""
    scope = people.home_id(ds)
    out: list[Entity] = []
    seen: set[str] = set()

    def person(pid: str | None, said: str = "") -> None:
        if pid and pid != me and pid not in seen:
            e = _person_entity(scope, pid, said)
            if e:
                seen.add(pid)
                out.append(e)

    for picked in got.get("people") or []:
        ref, _, name = str(picked).strip().partition(" ")
        pid = lists["people"].get(ref)
        # A ref is taken only with the name the list gave it: a model can copy the number of the line beside the
        # right one ("Nicole" came back as another person's ref, 10 October 2026). Otherwise the name is looked up alone.
        if pid and name and people.norm_name(name) not in {people.norm_name(n) for n in
                                                            [lists["names"].get(pid, ""), *lists["calls"].get(pid, [])]}:
            pid = None
        if not pid:
            person(_person_named(scope, name or ref, me), name or ref)
            continue
        # Called by the owner's own word for them in the message, they are labelled by it: Bo (Robert Smith).
        said = next((w for w in lists["calls"].get(pid, []) if w and re.search(
            rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I)), "")
        person(pid, said)
    for said in got.get("other_people") or []:
        person(_person_named(scope, str(said), me), str(said).strip())
    for code in got.get("tasks") or []:
        # The code, wherever the model put its title too: "98-04 Ideas", "task 98".
        found = re.search(r"\d+(?:-\d+)*", str(code))
        row = lists["tasks"].get(found.group(0)) if found else None
        if found and row is None:     # 98-4 for 98-04
            row = next((t for c, t in lists["tasks"].items() if _code_key(c) == _code_key(found.group(0))), None)
        if not row or row["id"] in seen:
            continue
        seen.add(row["id"])
        title = " ".join(str(row["title"]).split())
        out.append(Entity("task", f"{row['code']} {title}", f"task {row['code']}: {title}",
                          item=_task_item(ds, row, readers), said=row["code"], folder=row["folder"] or ""))
    for folder in got.get("projects") or []:
        folder = str(folder).strip().strip("/")
        name = lists["projects"].get(folder)
        # Only a project the message names: picked for a task in it, or for the name the person is talking to
        # (Rouh), it brought that project's newest tasks, which were about something else (10 October 2026).
        if name and not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I):
            continue
        if name and folder not in seen:
            seen.add(folder)
            out.append(Entity("project", name, f"the {name} project", said=name, folder=folder))
    for phrase in (got.get("topics") or [])[:3]:
        phrase = " ".join(str(phrase).split()).strip(" \"'.,;:")
        if len(phrase) >= 3 and phrase.lower() not in seen:
            seen.add(phrase.lower())
            out.append(Entity("topic", f"\"{phrase}\"", phrase, words=[phrase], said=phrase))
    return out[:MOST_ENTITIES]


def _person_row(scope: str, pid: str) -> dict | None:
    return db.row("SELECT id, title, meta FROM synapse.item WHERE dataset_id = %s AND id = %s::uuid "
                  "AND kind = 'person' AND deleted_at IS NULL", (scope, pid))


def _emails(scope: str, pids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if pids:
        for r in db.rows("SELECT item_id, value FROM synapse.identity WHERE scope_id = %s AND type = 'email' "
                         "AND item_id = ANY(%s::uuid[]) ORDER BY made_at", (scope, pids)):
            out.setdefault(r["item_id"], []).append(r["value"])
    return out


def _person_entity(scope: str, pid: str, said: str = "") -> Entity | None:
    row = _person_row(scope, pid)
    if not row:
        return None
    name = " ".join(str(row["title"] or "").split())
    emails = _emails(scope, [pid]).get(pid, [])
    phrases = ([name] if len(name.split()) >= 2 else []) + emails[:3]
    said = said or name
    label = said if people.norm_name(said) == people.norm_name(name) else f"{said} ({name})"
    return Entity("person", label, name, phrases=phrases, person=pid, item=pid, said=said)
