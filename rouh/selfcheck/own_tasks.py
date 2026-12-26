"""Rouh's own checks of tasks and goals: whose chat is whose, and that none drops out of a list.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import time

from . import expect


def made_task_keeps_other_tasks_chats() -> None:
    """30 October 2026: a fork of one task's chat became a newer task's main chat.

    A run was asked for in that fork. Its landing listed the newer task's `.object.json`,
    which Rouh had saved to main meanwhile, and `conversations.adopt_made_task` read the run
    as having made that task: the fork was cut from the older task's chat and put first in the
    newer one. This builds that shape and asks the same function.
    """
    import uuid

    from rouh import conversations
    from rouh.models.objects import Chat, ChatFork, Link, Run, Task

    st = conversations.store()
    tag = uuid.uuid4().hex[:8]
    now = time.time()
    folder = f"selfcheck-{tag}/990002.made-by-another"
    made: dict[str, list[str]] = {"task": [], "chat": [], "run": []}

    def chat(title: str) -> str:
        row = st.create_chat(title=f"{title} {tag}", created_at=now - 600)
        made["chat"].append(row.id)
        st.add_message(row.id, "user", f"words in {title}")
        return row.id

    def run(from_chat: str) -> str:
        row = st.create_run(f"selfcheck run {tag}", started_at=now - 300)
        made["run"].append(row.id)
        st.add_ref("from", "run", row.id, "chat", from_chat)
        return row.id

    try:
        old = st.create_task(f"selfcheck old task {tag}", created_at=now - 900,
                             folder=f"selfcheck-{tag}/990001.the-old-one")
        made["task"].append(old.id)
        new = st.create_task(f"selfcheck new task {tag}", created_at=now - 60, folder=folder)
        made["task"].append(new.id)
        old_chat = chat("the old task's chat")
        st.attach("task", old.id, "chat", old_chat)
        new_chat = chat("the new task's own chat")
        st.attach("task", new.id, "chat", new_chat)
        fork = chat("a fork of the old task's chat")
        ChatFork.objects.create(chat_id=fork, parent_id=old_chat, at=None, created_at=now - 500)
        asked = run(fork)

        def unmoved(why: str) -> None:
            expect(st.owner_of("chat", fork) is None, f"{why}: the fork was given to a task")
            expect(ChatFork.objects.filter(chat_id=fork, cut_at__isnull=True).exists(),
                   f"{why}: the fork was cut from the old task's chat")
            mains = [c for _k, c in st.children_of("task", new.id, "chat")]
            expect(mains == [new_chat], f"{why}: the new task's chats are now {mains}")

        # The landing named only the new task's record file, which Rouh saves itself.
        got = conversations.adopt_made_task(asked, [f"workspace/{folder}/.object.json"])
        expect(got is None, "a landing that names only a task's .object.json was read as making it")
        unmoved("after a landing naming the new task's record file")
        # Even a landing with real files in the new task: the fork stays the old task's.
        got = conversations.adopt_made_task(asked, [f"{folder}/AGENTS.md"])
        expect(got is None, "a fork of another task's chat was adopted by a task the job made")
        unmoved("after a landing with files in the new task")

        # And the behaviour this must not stop: a loose chat that asked for a task is its chat.
        loose = chat("a loose chat that asked for a task")
        got = conversations.adopt_made_task(run(loose), [f"{folder}/AGENTS.md"])
        expect(got is not None and got.id == new.id,
               "a loose chat that asked for a task did not become that task's chat")
        expect(st.owner_of("chat", loose) == ("task", new.id), "the loose chat is not the new task's")
    finally:
        every = [i for ids in made.values() for i in ids]
        Link.objects.filter(src_id__in=every).delete()
        Link.objects.filter(dst_id__in=every).delete()
        ChatFork.objects.filter(chat_id__in=made["chat"]).delete()
        Chat.objects.filter(id__in=made["chat"]).delete()
        Run.objects.filter(id__in=made["run"]).delete()
        Task.objects.filter(id__in=made["task"]).delete()


def old_goal_still_listed() -> None:
    """4 November 2026: every goal disappeared from the Goals page and the goals tool.

    The goals were found by reading "every task" with `list_tasks()`, which stops at the 200
    newest rows unless told otherwise, and a goal's steps and every other task's steps are rows
    too. Once more than 200 had been made after the newest goal, none was read, and Rouh said
    the person had no goals. This makes one goal and more than 200 newer tasks after it, and
    asks the same function the page and the tool ask.
    """
    import tempfile
    import uuid

    from rouh import goals
    from rouh.models.objects import Task

    st = goals._store()
    tag = uuid.uuid4().hex[:8]
    now = time.time()
    made: list[str] = []
    real_root = goals._root
    with tempfile.TemporaryDirectory() as root:
        goals._root = lambda: root
        try:
            goal = st.create_task(f"selfcheck goal {tag}", number=990300, created_at=now - 86400,
                                  folder=f"selfcheck-{tag}/990300.an-old-goal")
            made.append(goal.id)
            Task.objects.filter(id=goal.id).update(
                meta={"tags": ["goal"], "goal": {"stage": "planned", "why": "", "chat": ""}})
            for i in range(250):
                row = st.create_task(f"selfcheck newer {tag} {i}", created_at=now - 3600 + i,
                                     folder=f"selfcheck-{tag}/990300.an-old-goal/990300-{i:03d}.s")
                made.append(row.id)
            found = {t.id for t in goals._goal_tasks()}
            expect(goal.id in found,
                   "a goal with 250 newer tasks after it is not on the goals list")
            got, why = goals.find("990300")
            expect(got is not None and got.id == goal.id,
                   f"the goal with 250 newer tasks after it cannot be found by its number: {why}")
        finally:
            goals._root = real_root
            Task.objects.filter(id__in=made).delete()


def one_thing_picker_reads() -> None:
    """8 November 2026: the focus picker on the brief had no categories, again (fr_7bfe96b7672b).

    `objectindex.index_data` reads `demo.browser_marks(person)["demo"]`, and with nobody
    reading it, as the picker asks (`one_thing.options`), the answer had no `demo` key: every
    call raised KeyError and the picker said "Your projects could not be read just now". This
    asks the task browser's data the way the picker does, and checks that a step under a step
    reaches the picker with the step above it named.
    """
    import tempfile

    from rouh import demo, objectindex, one_thing

    marks = demo.browser_marks(None)
    expect({"on", "demo", "shown"} <= set(marks),
           f"demo.browser_marks(None) answers {sorted(marks)}, without every key index_data reads")
    with tempfile.TemporaryDirectory() as root:
        data = objectindex.index_data(objectindex._store(), root)
    offered = one_thing.from_index(data)
    expect(offered.get("ok") and isinstance(offered.get("categories"), list)
           and isinstance(offered.get("tasks"), list), "the picker was not offered lists of projects")
    shaped = {"sides": [{"id": "w", "name": "Work"}],
              "categories": [{"id": "c", "name": "A project", "side": "w"}],
              "tasks": [{"id": "t", "name": "A task", "n": 7, "href": "/workspace/_task/w/7.t/", "category": "c",
                         "status": "open", "archived": False, "made": None,
                         "steps": [{"href": "/workspace/_task/w/7.t/7-01.a/", "title": "A step", "num": "7-01", "made": None,
                                    "kids": [{"href": "/workspace/_task/w/7.t/7-01.a/7-01-01.b/", "title": "A deeper step",
                                              "num": "7-01-01", "made": None, "kids": []}]}]}]}
    subs = one_thing.from_index(shaped)["tasks"][0]["subs"]
    expect([s["name"] for s in subs] == ["A step", "A deeper step"],
           f"the picker's sub tasks are {[s['name'] for s in subs]}, not every step at every depth")
    expect(subs[1]["path"] == ["A step"] and subs[1]["href"] == "/task/w/7.t/7-01.a/7-01-01.b",
           "a step under a step does not name the step above it or keep its address")
