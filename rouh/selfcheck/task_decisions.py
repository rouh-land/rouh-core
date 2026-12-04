"""A decision the person made is what every chat of its task is told, and a maybe or a question is not one.

Petar, 4 December 2026: in one chat he said "we are ordering the ax42, not the ax102". Twenty minutes later a
side chat forked off the task answered from the task's files, which still said AX102, then misread "we are not
getting the ax102" and wrote into the task's record that the choice was reopened. These checks are that
morning turned into cases, with made-up names (a "Larkspur L42" and "L102"), on the check's own database and a
workspace of its own, and with no model: what decides the answer is what the chat is told, and that is code
(`rouh/task_decisions.py`, `rouh/synapse/said.py`, `rouh/decision_words.py`, `synapse.recall.owner_breaks_ties`).

- a decision said in one chat, then a side chat of the same task asked something else: the side chat is told
  the L42 is the choice and the L102 decision is replaced, and the L102's price is still a fact;
- a decision changed twice (L102, then L42, then L52): only the newest is current, both older ones replaced;
- a "maybe" and a question ("do you think we can use the L42?") replace nothing and are not decisions;
- a side chat opened before the decision was made is told the decision all the same;
- the person's own words go above a document only where the two contradict, never anywhere else;
- a decision said in a task's chat with its record left alone is flagged for the task's next turn, and the
  flag goes once the record changes.
"""
from __future__ import annotations

import os
import tempfile
import time
import uuid
from pathlib import Path

from . import check, expect

_WORLD: dict = {}


def _world() -> dict:
    """One person, their memory, and a workspace of the check's own, made once."""
    if _WORLD:
        return _WORLD
    from rouh import accounts, conversations, tenancy
    from rouh.models import User
    from rouh.synapse import db, people

    name = "check-decider"
    if not User.objects.filter(username=name).exists():
        t = tenancy.Tenancy()
        t.add_organisation("CHECK DECISIONS", "org-check-decisions")
        accounts.add_user(name, f"pw-{name}-Example-123", org_id="org-check-decisions")
    user = User.objects.get(username=name)
    ds = db.row("INSERT INTO synapse.dataset (org_id, user_id, name, about, owner_name, role, master) "
                "VALUES (%s, %s, %s, '', 'Dana', 'data', false) RETURNING *",
                ("org-check-decisions", str(user.pk), f"Check decisions {uuid.uuid4().hex[:6]}"))
    people.me(ds)
    root = Path(os.environ.get("ROUH_CHECK_DATA") or tempfile.mkdtemp(prefix="rouh-check-ws-")) / "decisions-ws"
    root.mkdir(parents=True, exist_ok=True)
    conversations._root = lambda: str(root)  # the check's own workspace, for this process only
    conversations.ensure_chat(conversations.GENERAL)  # every new chat is written down as General's
    _WORLD.update(ds=ds, root=root, user=user)
    return _WORLD


def _task(title: str) -> tuple:
    """A task with a folder, an AGENTS.md that says the old choice, and its chat."""
    from rouh import conversations

    w = _world()
    st = conversations.store()
    number = st.next_task_number()
    folder = f"work/servers/{number:02d}.{title.lower().replace(' ', '-')}"
    (w["root"] / folder).mkdir(parents=True, exist_ok=True)
    (w["root"] / folder / "AGENTS.md").write_text(
        f"# {title}\n\n## Where this stands\n\nDECISION: rent the Larkspur L102 for the price tool.\n"
        "Open: the order is not placed yet.\n\n## What was delivered\n\nA comparison of three servers.\n",
        encoding="utf-8")
    task = st.create_task(title, number=number, folder=folder)
    chat = conversations.new_chat(f"{title} chat")
    st.attach("task", task.id, "chat", chat)
    return task, chat


def _document(task, *, claims: list[dict], title: str = "Server comparison", days_ago: float = 2) -> str:
    """A document of the task, as a job wrote it, with its X-ray's claims."""
    from rouh.synapse import db, ingest
    from rouh.synapse.db import Json

    w = _world()
    got = ingest.store(w["ds"], {"kind": "doc", "source": "rouh-file", "source_key": f"file:{uuid.uuid4().hex}",
                                 "title": f"{task.title}: {title}", "text": " ".join(c["q"] for c in claims),
                                 "task": str(task.id), "attached_to": [f"task:{task.id}"],
                                 "said_at": time.time() - days_ago * 86400})
    expect(got.get("ok"), f"the document could not be stored: {got}")
    full = [{"c": c["c"], "k": c["k"], "s": "strong", "q": c["q"], "who": [], "to": [], "due": "", "open": False}
            for c in claims]
    db.run("UPDATE synapse.item SET xray = %s::jsonb WHERE id = %s", (Json({"claims": full}), got["item"]))
    return str(got["item"])


def _said(chat: str, words: str, *, ago: float = 0) -> dict:
    """The person's message, kept as it is sent."""
    from rouh.synapse import said

    w = _world()
    got = said.keep(w["ds"], chat, words, at=time.time() - ago)
    expect(got.get("ok"), f"the person's message could not be kept: {got}")
    return got


def _notes(item_id: str) -> list[dict]:
    from rouh.synapse import db

    return db.rows("SELECT claim_idx, note FROM synapse.claim_note WHERE item_id = %s ORDER BY claim_idx", (item_id,))


L102 = [{"c": "Rent the Larkspur L102 for the price tool", "k": "decision", "q": "DECISION: rent the Larkspur L102"},
        {"c": "The Larkspur L102 costs 120 euros a month", "k": "fact", "q": "The L102 costs 120 euros a month"}]


@check("task_decisions", "a side chat is told the decision made in another chat",
       "after \"we are ordering the L42, not the L102\" in one chat, a side chat of the same task asked something "
       "else is told the L42 is the choice and the L102 decision is replaced, and the L102's price stays a fact",
       needs_db=True)
def side_chat_after() -> None:
    from rouh import forks, task_decisions

    task, chat = _task("Price tool server")
    doc = _document(task, claims=L102)
    # Said in the chat of another task, as Petar's was ("Hetzner Robot Automation").
    _other, other_chat = _task("Server automation")
    got = _said(other_chat, "we are ordering the L42, not the L102")
    expect(len(got.get("replaced") or []) == 1, f"the L102 decision was not marked replaced: {got.get('replaced')}")
    expect([n["note"] for n in _notes(doc)] == ["replaced"], f"the claims' notes are {_notes(doc)}: the price must stay")
    side = forks.make(chat)
    expect(side, "the task's chat could not be forked")
    told = task_decisions.block(side, ds=_world()["ds"])
    expect("REPLACED, NOT CURRENT" in told and "L102" in told and "L42, not the L102" in told,
           f"the side chat is not told the L102 was replaced by the person's words:\n{told}")
    current = told.split("DECISIONS IN MEMORY NOTHING HAS REPLACED")[-1] if "NOTHING HAS REPLACED" in told else ""
    expect("Rent the Larkspur L102" not in current, f"the L102 is still told as current:\n{told}")
    # Its Undo, as the Dreams page presses it, puts the L102 decision back exactly.
    from rouh.synapse import datasets, dreaming, search

    ds = _world()["ds"]
    change = dreaming.change_row(ds, got["replaced"][0]["change"], search.readers_for(datasets.me(ds)))
    expect(change is not None and change["state"] == "applied", f"the change is not there to undo: {change}")
    expect(dreaming.undo_change(ds, change, by="check").get("ok"), "the change could not be undone")
    expect(not _notes(doc), f"Undo left the L102 decision marked: {_notes(doc)}")
    back = task_decisions.block(side, ds=ds)
    expect("REPLACED, NOT CURRENT" not in back, f"after Undo the side chat is still told it was replaced:\n{back}")
    print("      the side chat was told:\n        " + told.replace("\n", "\n        "))


@check("task_decisions", "a decision changed twice leaves only the newest current",
       "L102, then \"the L42, not the L102\", then \"the L52 instead of the L42\": both older choices are "
       "replaced and the newest is what the task's chat is told", needs_db=True)
def changed_twice() -> None:
    from rouh import task_decisions
    from rouh.synapse import db
    from rouh.synapse.db import Json

    task, chat = _task("Render farm")
    doc = _document(task, claims=L102)
    first = _said(chat, "we are ordering the L42, not the L102", ago=120)
    # The X-ray of the person's message, as the model's part writes it: its own decision claim.
    db.run("UPDATE synapse.item SET xray = %s::jsonb WHERE id = %s", (Json({"claims": [
        {"c": "Order the Larkspur L42", "k": "decision", "s": "strong", "q": "we are ordering the L42",
         "who": [], "to": [], "due": "", "open": False}]}), first["item"]))
    second = _said(chat, "Use the L52 instead of the L42.")
    expect(_notes(doc) and _notes(doc)[0]["note"] == "replaced", "the L102 decision is not replaced")
    expect([n["note"] for n in _notes(first["item"])] == ["replaced"],
           f"the L42 decision was not replaced by the L52: {second.get('replaced')}")
    from rouh.synapse import said

    again = said.keep(_world()["ds"], chat, "Use the L52 instead of the L42.")
    expect(not again.get("ok"), f"the same message asked again was kept twice: {again}")
    told = task_decisions.block(chat, ds=_world()["ds"])
    newest = told.split("THE PERSON'S OWN WORDS THAT DECIDED SOMETHING")[-1].strip().splitlines()
    expect(len(newest) > 1 and "L52" in newest[1], f"the newest decision is not first:\n{told}")


@check("task_decisions", "a maybe or a question decides nothing",
       "\"do you think we can use the L42?\" and \"maybe the L42 instead of the L102\" replace nothing, are not "
       "decisions, and leave the record unflagged", needs_db=True)
def maybe_is_not() -> None:
    from rouh import decision_words, task_decisions

    task, chat = _task("Backup box")
    doc = _document(task, claims=L102)
    for words in ("do you think we can use the L42?", "maybe the L42 instead of the L102",
                  "would each Rouh get its own Linux?", "should we go with the L42 rather than the L102"):
        expect(not decision_words.decides(words) and not decision_words.outright(words),
               f"\"{words}\" is read as a decision")
        got = _said(chat, words)
        expect(not got.get("replaced"), f"\"{words}\" replaced {got.get('replaced')}")
    expect(not _notes(doc), f"a question marked the L102 decision: {_notes(doc)}")
    expect(task_decisions.turn_started(chat, "do you think we can use the L42?") is None,
           "a question is checked as a decision against the task's record")
    for words, want in (("we are ordering the ax42, not the ax102", ("ax42", "ax102")),
                        ("order it - ax42, not ax102", ("ax42", "ax102")),
                        ("we are not getting the ax102", ("", "ax102"))):
        got = decision_words.outright(words)
        expect(got and (got[0]["new"], got[0]["old"]) == want, f"\"{words}\" is read as {got}")


@check("task_decisions", "a side chat opened before the decision is told it",
       "a fork of the task's chat made before the decision was said is told the decision on its next message",
       needs_db=True)
def side_chat_before() -> None:
    from rouh import forks, task_decisions

    task, chat = _task("Mail relay")
    _document(task, claims=L102)
    side = forks.make(chat)
    expect(side, "the task's chat could not be forked")
    before = task_decisions.block(side, ds=_world()["ds"])
    expect("Larkspur L102" in before and "REPLACED, NOT CURRENT" not in before, f"before the decision it says:\n{before}")
    _said(chat, "we are ordering the L42, not the L102")
    after = task_decisions.block(side, ds=_world()["ds"])
    expect("REPLACED, NOT CURRENT" in after and "L42, not the L102" in after,
           f"the side chat made earlier is not told the decision:\n{after}")


@check("task_decisions", "the person's words go first only against what they contradict",
       "in a pack, the person's message rises above a document only when the two are linked as contradicting; "
       "with no such link nothing moves", needs_db=True)
def tie_break_only() -> None:
    from rouh.synapse import ingest, recall

    task, chat = _task("Edge cache")
    doc = _document(task, claims=L102)
    mine = str(_said(chat, "we are ordering the L42, not the L102 server for this")["item"])
    other = _document(task, claims=[{"c": "The cache runs on Debian", "k": "fact", "q": "runs on Debian"}],
                      title="Setup notes")
    ds = _world()["ds"]
    gathered = [{"id": doc, "score": 0.9}, {"id": other, "score": 0.8}, {"id": mine, "score": 0.5}]
    same = recall.owner_breaks_ties(ds, gathered)
    expect([g["score"] for g in same] == [0.9, 0.8, 0.5], f"with no contradiction the scores moved: {same}")
    ingest.add_link(ds["id"], mine, doc, "contradicts", 0.8, origin="model")
    moved = {g["id"]: g["score"] for g in recall.owner_breaks_ties(ds, gathered)}
    expect(moved[mine] > moved[doc], f"the person's words are still below what they contradict: {moved}")
    expect(moved[other] == 0.8 and moved[doc] == 0.9, f"something else moved: {moved}")


@check("task_decisions", "a decision left out of the task's record is flagged, and the flag goes when it is written",
       "a decision said in a task's chat with its AGENTS.md left as it was is told to the task's next turn as not "
       "yet in its record; once the file changes it is not", needs_db=True)
def record_flag() -> None:
    from rouh import task_decisions

    task, chat = _task("Status page")
    task_decisions.turn_started(chat, "we are ordering the L42, not the L102")
    task_decisions.turn_ended(chat, grace=0)
    told = task_decisions.block(chat, ds=_world()["ds"])
    expect("NOT YET IN THE TASK'S RECORD" in told and "L42, not the L102" in told,
           f"the decision left out of the record is not flagged:\n{told}")
    path = task_decisions.record_path(task)
    path.write_text(path.read_text(encoding="utf-8").replace(
        "DECISION: rent the Larkspur L102", "DECISION: the Larkspur L42 (\"we are ordering the L42, not the L102\")"),
        encoding="utf-8")
    after = task_decisions.block(chat, ds=_world()["ds"])
    expect("NOT YET IN THE TASK'S RECORD" not in after, f"the flag stayed after the record was written:\n{after}")
    expect("Larkspur L42" in after, f"Where this stands is not read from the record as it is now:\n{after}")
    task_decisions.turn_started(chat, "we are ordering the L42, not the L102")
    path.write_text(path.read_text(encoding="utf-8") + "\nOrdered.\n", encoding="utf-8")
    task_decisions.turn_ended(chat, grace=0)
    expect("NOT YET" not in task_decisions.block(chat, ds=_world()["ds"]),
           "a turn that updated the record was flagged")
