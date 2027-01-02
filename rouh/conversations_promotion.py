"""A chat that becomes a piece of numbered work.

Made one because the person asked (`promote`), or because a job the chat
started made the task (`adopt_made_task`); the task given its chat's name once
the chat has one (`name_untitled_task`); and the promotion the page is still
to be told about (`promotion_to_announce`).

Part of `conversations`; callers reach every name they use as
`conversations.<name>`.
"""
from __future__ import annotations

import logging

from django.db import IntegrityError

from . import chats as chat_titles
from . import objects
from .conversations_chats import task_of, touched
from .conversations_rows import MAX_TITLE, _project_over, is_untitled, store

log = logging.getLogger("rouh.conversations")


def slug_of(title: str) -> str:
    """A folder's slug from a title, which is `objecttree.slug_of` and nothing else.

    One rule for a folder name, in the module that writes folders.
    """
    from . import objecttree

    return objecttree.slug_of(title)


#: The task a chat was just promoted to, read once by whoever tells the page. A
#: promotion makes a task row, and the rail's Tasks list, the owner dialog and
#: what a run may be attached to are all drawn from that one message - so the
#: page has to be told. The press in the chat menu tells it itself
#: (`promote_thread` in the server); this is for the promotion that happens
#: inside a turn, when the person asks for a task out loud and the model calls
#: `make_a_task`. A flag rather than a callback because there is one reader and
#: the answer is "since you last asked".
#:
#: The task's id rather than a bare yes, because the reader does two things
#: with it now: it redraws the lists, and it files the new task under the
#: project it belongs in (`rouh/filing.py`). "" is no promotion, which reads
#: the same way the flag did.
_promoted = ""


def promotion_to_announce() -> str:
    """The task a chat was promoted to since this was last asked, or "". Clears it."""
    global _promoted
    was, _promoted = _promoted, ""
    return was


def _new_numbered_task(st: objects.ObjectStore, title: str, *,
                       project: str = "") -> objects.Task | None:
    """A numbered task, through the one create path, with its folder written out.

    `objecttree.create` is that path since stage four: it takes the next number
    off the object rows, writes the row and its owner link in one transaction,
    and then writes the folder, the `.object.json` sidecar and the AGENTS.md out
    of that row. Nothing here picks a number by looking at what is on disk.

    Where it goes. A project that is a folder in the workspace holds the new
    task inside it. One of the person's own projects for chats is not a folder
    at all, so it owns the task as a link and the folder goes to `unfiled/`,
    which is where a task nobody has filed belongs.

    A machine with no workspace on it still gets the row: a promoted
    conversation has a number whether or not there are folders anywhere.
    """
    from . import objecttree

    root = conversations._root()
    holder = st.get_project(project) if project else None
    inside = project if holder is not None and holder.folder else ""
    if root and objecttree.has_map(root):
        try:
            made = objecttree.create(root, st, type="task", title=title, owner=inside)
        except (objecttree.Refused, OSError):
            log.exception("a task folder could not be made for %r", title)
            return None
        task = st.get_task(made["id"])
    else:
        log.info("no workspace on this machine, so %r is a row and no folder", title)
        task = None
        for _try in range(4):
            try:
                task = st.create_task(title, number=st.next_task_number(), state="open")
                break
            except IntegrityError:
                log.warning("that task number was taken; trying the next")
    if task is None:
        return None
    # Owned by the project whichever way it was made: `objecttree.create` has
    # written the link already when there was a folder to make, and a row made
    # without one - a project for chats, or no workspace on this machine - is
    # given it here.
    if project and holder is not None and st.owner_of("task", task.id) is None:
        st.attach("project", project, "task", task.id)
    return task


#: What a task made from a chat nobody has named yet is called, until it is.
UNTITLED_TASK = "Untitled task"


def promote(chat_id: str, *, title: str = "", why: str = "asked",
            project: str = "") -> dict | None:
    """Make a loose conversation a piece of numbered work. Its task, or None.

    What happens is one row and one link: a task takes the next number, and it
    is given this chat to own. Nothing is copied and nothing is moved - the
    messages are the chat's own and the chat is the same chat - so a promotion
    cannot lose a word of what was said.

    Whatever the chat owns stays the chat's, and therefore comes with it. What
    was filed under a project moves too: the project is given the task instead,
    because ownership points down `project > task > chat` and the chat's one
    owner is now the task.

    `project` is the id of a project the person named as they asked - "put
    those in a new task, part of Acme" - and it wins over whatever the chat
    was filed under, because it is the later and the plainer thing they said.
    The task is then made inside that project's folder from the first moment,
    `work/acme/61.team-messaging`, rather than in `unfiled/` and moved there
    afterwards (`filing.find` is how a name becomes the id).

    A chat that a task already owns is already promoted, and its task is
    handed back rather than a second one being made.
    """
    from . import artifacts

    st = store()
    row = st.get_chat(chat_id)
    if row is None:
        return None
    already = task_of(chat_id)
    if already is not None:
        return _task_row(already)
    named = " ".join((title or ("" if is_untitled(row.title) else row.title)
                      or "").split())
    # The picture at the front of a chat's title is for a list to be scanned
    # by; a task is named by its number and its words.
    while named and chat_titles.is_emoji(named[0]):
        named = named[1:].strip()
    named = named or UNTITLED_TASK
    named_by_person = bool(project)
    project = project or _project_over(st, "chat", chat_id)
    task = _new_numbered_task(st, named[:MAX_TITLE], project=project or "")
    if task is None:
        log.error("no task could be made for chat %s", chat_id)
        return None
    if named_by_person:
        # Where it goes was said, so the model that files what nobody placed
        # is never asked about this one (`filing.placed_by_person`).
        from . import filing

        filing.placed_by_person(task.id)
    number = task.number
    st.attach("task", task.id, "chat", chat_id)
    # A fork asked to be a task stops being a fork: its head names the task
    # and not the chat it came off, and closing it can never leave that chat
    # beside the task's page. Petar, 4 October 2026 (fr_3702d01d197d): "where
    # I started this task from has little relevance or importance"
    # (`forks.cut`).
    from . import forks

    forks.cut(chat_id)
    # Saying a conversation is work is the largest edit there is to one, so it
    # goes to the top of the list like any other.
    touched(chat_id)
    # Filed, never moved: said in the chat itself, never in General (`signposts.filed`).
    from . import signposts

    signposts.filed(chat_id, f"{w("task ")}{number}", title=task.title)
    root = conversations._root()
    # And what it drew comes with it: every card the chat owned is given to the
    # task and written out as one of its numbered steps. That is the half of
    # "it keeps what it had" that lives in the other module, and it is why a
    # conversation that turns out to be work does not leave its cards behind
    # (`rouh/artifacts.py`).
    if artifacts.enabled():
        try:
            artifacts.promote(chat_id, task.folder, root)
        except Exception:
            log.exception("the cards of %s could not be moved to %s",
                          chat_id, task.folder)
    global _promoted
    _promoted = task.id
    log.info("chat %s promoted to task %s (%s), because the person %s",
             chat_id, number, task.folder, why)
    return _task_row(task)


#: How long before a run began a task may have been made and still count as
#: the run's: the run row is written a breath after the job is handed over.
_MADE_SLACK = 5.0

#: The files Rouh writes and saves into an object's folder itself, which say
#: nothing about who made what is in it (`adopt_made_task`).
_SIDECARS = frozenset({".object.json"})


def adopt_made_task(run_id: str, files) -> objects.Task | None:
    """The chat that asked for a job becomes the chat of the task the job made.

    Petar, 13 October 2026 (fr_b662c3fe9778): he forked General and asked
    "research that in a new acme task". Rouh started a job, the job made
    task 107, and the fork was left loose: task 107's page had no chat, and
    the chat he asked in was nowhere he could find it from the task. A chat
    that asks for a task is that task's chat, whether the chat is made the
    task (`promote`) or a job it started makes it, so this does what promote
    does with a task that already exists: the task owns the chat, and a fork
    is cut from the chat it came off (`forks.cut`). Its cards stay the
    chat's, so a job's report is never filed as one of the task's steps.

    Only a task the job made: a top-level task under a project, made after the
    job began, with a file of the job's landed work inside its folder. Exactly
    one such task, or nothing is done. It becomes the task's own conversation
    even when another chat was started in the task meanwhile. And only a chat
    that is nobody's yet and is the person's to ask in: never General, never a
    heartbeat's, never a chat an email was handled in. The task, or None when
    nothing changed.
    """
    from . import chatkinds, forks, runs
    from .models import MailAlertSeen
    from .models.objects import Link as LinkRow
    from .models.objects import Task as TaskRow

    st = store()
    run = st.get_run(run_id) if run_id else None
    chat_id = runs.chat_of(run_id) if run is not None else ""
    if not chat_id or chatkinds.of_heartbeat(chat_id):
        return None
    owner = st.owner_of("chat", chat_id)
    if owner is not None and owner[0] != "project":
        return None
    if MailAlertSeen.objects.filter(chat_id=chat_id).exists():
        return None
    # Every folder a landed file is inside, read as a task's folder. A run
    # in Rouh's own checkout writes `workspace/work/...`, one in the
    # workspace itself `work/...`.
    #
    # Not a sidecar, though. Every new task's `.object.json` is saved to main
    # by Rouh itself the moment the task is made (`saving`), so a list that
    # holds somebody else's landing as well as the run's own - land.sh's did,
    # for a run replayed over newer work, until 30 October 2026 - names the
    # folder of a task this run never touched. On 30 October 2026 a run asked
    # for in a fork of one task's chat was taken that way to have made a newer
    # task, and the fork became the newer task's chat. A task a run made has
    # the run's own files in it: its AGENTS.md, its first step.
    folders: set[str] = set()
    for path in files or []:
        path = str(path or "").strip().strip("/")
        if path.startswith("workspace/"):
            path = path[len("workspace/"):]
        if path.rsplit("/", 1)[-1] in _SIDECARS:
            continue
        parts = path.split("/")[:-1]
        folders.update("/".join(parts[:n]) for n in range(1, len(parts) + 1))
    if not folders:
        return None
    since = float(run.started_at or 0) - _MADE_SLACK

    def made() -> list[objects.Task]:
        ids = TaskRow.objects.filter(folder__in=folders, created_at__gte=since) \
            .values_list("id", flat=True)
        found = [st.get_task(i) for i in ids]
        return [t for t in found if t is not None and t.archived_at is None
                and (st.owner_of("task", t.id) or ("", ""))[0] != "task"]

    tasks = made()
    if not tasks:
        # The landed folder may not be taken in yet.
        reconcile()
        tasks = made()
    if len(tasks) != 1:
        if tasks:
            log.info("run %s made %d tasks; chat %s is left where it is",
                     run_id, len(tasks), chat_id)
        return None
    task = tasks[0]
    # A fork of a chat the task already owns is in the task already, through
    # that chat, and stays its fork. Petar, 28 October 2026 (fr_9e2edc201502):
    # he asked for task 154 in a fork, detached the chat above it into task 154
    # while the job ran, and when the job landed the fork was cut from it and
    # put first, so the task's own conversation, the one General links to,
    # was no longer its main chat. Only what the person moved is moved.
    above = [c for c in forks.came_from(chat_id) if c != chat_id]
    if any(st.owner_of("chat", c) == ("task", task.id) for c in above):
        log.info("chat %s asked for run %s, which made task %s, and is a fork of "
                 "a chat in that task already: it is left a fork", chat_id, run_id,
                 task.number)
        return None
    # And a fork of another task's chat is that task's conversation, never the
    # new one's. 3 November 2026: a run was asked for in a fork of one task's
    # chat; its landing was read as having made a newer task, and the fork
    # became the newer task's main chat, ahead of the chat that really asked
    # for it. Whatever a landing's list of files says, a
    # chat that hangs off a task's chat stays with that task: the person can
    # still move it on purpose (`promote`, `owning.detach_fork_into`).
    elsewhere = next((owner for owner in (st.owner_of("chat", c) for c in above)
                      if owner is not None and owner[0] == "task"), None)
    if elsewhere is not None:
        other = st.get_task(elsewhere[1])
        log.warning("chat %s asked for run %s, which seems to have made task %s, but it "
                    "is a fork of task %s's chat: it stays that task's fork", chat_id,
                    run_id, task.number, other.number if other is not None else elsewhere[1])
        return None
    st.attach("task", task.id, "chat", chat_id)
    # And it is the task's own conversation, the one opening the task brings
    # back (`_chat_of`, the oldest link), even when somebody has started
    # another in the task while the job ran: this one asked for the task.
    # Petar's task 107 had a second chat eight minutes after he asked.
    LinkRow.objects.filter(rel="owns", dst_type="chat", dst_id=chat_id) \
        .update(created_at=task.created_at)
    forks.cut(chat_id)
    touched(chat_id)
    # Filed, never moved: said in the chat itself, never in General (`signposts.filed`).
    from . import signposts

    signposts.filed(chat_id, f"{w("task ")}{task.number}", title=task.title)
    log.info("chat %s asked for run %s, which made task %s (%s): it is that task's chat",
             chat_id, run_id, task.number, task.folder)
    return task


def name_untitled_task(chat_id: str, title: str) -> dict | None:
    """Give the task this chat is its chat's new name, if the task has none yet.

    A chat is named from its first exchange in the breath after that turn
    (`ChatNames`), and a turn can make its chat a task before that. On 28
    September 2026 Petar forked General, asked for the fork to be made a task,
    and the model did it at once: the fork had no name, so the task was
    "Untitled task" at `work/sales/68.untitled-task`, and four seconds later the
    chat was named "Company pricing offer" - but the task never heard, and stayed
    Untitled until a job was asked to rename it. So the chat's name becomes the
    task's, once, and only over the stand-in name: a task somebody named keeps
    its name. The folder keeps its own name, as any rename does (`owning.rename`).
    Answers what `owning.rename` answers, or None when nothing was renamed.
    """
    task = task_of(chat_id)
    if task is None or task.title != UNTITLED_TASK:
        return None
    named = " ".join(str(title or "").split())
    while named and chat_titles.is_emoji(named[0]):
        named = named[1:].strip()
    if not named or is_untitled(named):
        return None
    from . import owning

    done = owning.rename("task", task.id, named[:MAX_TITLE])
    if done.get("ok"):
        log.info("task %s was %s, and is named %r after its chat", task.number,
                 UNTITLED_TASK, named)
    return done


def _task_row(task: objects.Task) -> dict:
    return {"id": task.id, "rel": task.folder, "number": task.number,
            "name": task.title, "slug": task.slug, "state": task.state,
            "status": task.status}


# What this module reads from the others, imported last: every function above reads
# these only when it is called, so `conversations` and its modules load in either order.
# `_root` is read off `conversations` each time, so whoever puts another there is heard here.
from . import conversations  # noqa: E402
from .conversations_reconcile import reconcile  # noqa: E402
from .wording import w
