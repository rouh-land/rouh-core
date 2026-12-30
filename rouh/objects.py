"""The five things Rouh is made of, and the one table that joins them.

**All five are live.** Step one of this model was the storage layer with
nothing reading it. Step two made every kind of running work one type, so
`runs.py` writes and reads `run` for real - a background worker, a run of the
one program, and a sub-agent inside either - and the task list, `check_tasks`,
`one_runs`, `what_is_running` and the orb are all answered from it. Step three
moved the conversations, so a chat is a row of `chat` with its turns in
`message`, a piece of numbered work is a row of `task`, and one `owns` link
joins them, which is what replaced a thread being matched to a task by its
name (`conversations.py`). Step four made every output one type, so
`artifacts.py` writes and reads `artifact`: a card on the screen, a numbered
step in the workspace and a built `index.html` page are one kind of row with
one kind of history. Step five turned the last of them on: `owning.py` is where
the rest of Rouh reaches ownership, and `starting.py` is the one call that
makes a run.

**The database is the source of truth**: the worktrees, the logs, the branches,
the task folders, the step folders and the built pages on disk are a supportive
structure written out from it, never read back in as the truth, and where the
two disagree the row wins and what is on disk is an inbound change to
reconcile.

Three of the five are written from somewhere else on this machine, each with
exactly one writer, and `owning.sync` is where that happens: a project is a
chat folder, a chat is a conversation (`conversations.py`), and a numbered task
is a folder in the person's workspace, taken in as a row and written back out
from it. Every `create_*` here takes an `id` for that reason - the object
already has a name everything else calls it by, and minting a second one would
give us two identities to join on, which is the problem this model exists to be
rid of.

The whole of this module is behind `config.object_model_enabled`: ask
`enabled()` first. There is no second implementation behind that flag any more;
off means these tables are not read or written at all. The one exception is the
conversations, which have had nowhere else to live since step three and so open
the store whatever the flag says (`shared_store(even_when_off=True)`).

## The five objects are five objects

A project, a task, a chat, a run and an artifact each have their own table,
their own create, read, update and delete, and no foreign key to one another.
That is the whole point of the design: the thing that used to be "a card lives
inside a chat" or "a step lives inside a task" became a rule nobody could bend
when the person wanted the same card under two tasks, or a run that outlived
the conversation that started it. Here, nothing owns anything by virtue of
where it is stored.

The one exception is `run.parent_run_id`, because a sub-agent inside a run is
not a separate run that happens to be related: it is that run's own child, and
the parent's id is a column rather than a row in the link table so a run can be
walked down without a join.

## Everything else is a link

One table, `link`, holds every relationship there is:

    owns   the one relationship that is ownership
    made   run -> artifact, many to many: this run drew this
    from   run -> chat, many to one: this conversation started it
    about  anything -> task, many to many: this is about that

`owns` is special and is the invariant this module exists to protect.

**An object has at most one owner, and the database says so.** Not Python: a
partial unique index, `link_one_owner`, on `link(dst_type, dst_id)` where the
relation is `owns`. A second owner for the same object cannot be written by
this module, by a later module, by a migration or by somebody at a `psql`
prompt. Having no owner at all is legal and is what everything created here
starts as.

**Ownership points down this ranking, and two types nest inside themselves:**

    project > task > chat > run > artifact

A project may own a project, a task, a chat, a run or an artifact. A task may
own a task, a chat, a run or an artifact, and **never a project**. A chat may
own a run or an artifact, and never a chat and never a task. A run may own an
artifact, and never a chat, a task or another run: run nesting is
`parent_run_id`, not a link. An artifact owns nothing.

Those three sentences are the hierarchy the person settled on 21 September
2026, and the thing to notice is what is not in them. **There is no group
object.** Work and Personal are ordinary top-level projects, and anything at the
top with no owner is a group, because being at the top is the whole of what a
group is. How deep the nesting may go is a decision for the screen; the schema
has no opinion about depth.

**A cycle is refused rather than impossible.** While nothing could own its own
rank, every `owns` edge went from a lower number to a higher one, a walk down
strictly decreased, and no walk could return to where it began. Two types that
nest end that: three projects can be written into a ring where each owns the
next and none is under anything. So `attach` walks up from the proposed owner
before it writes an edge between two objects of the same type, in the same
transaction, and refuses the edge if the child is already above it. Every other
edge still cannot make a cycle and is not walked. The `CHECK` constraint on
`link` says the rest of the rule again in SQL - down the ranking, or a project
to a project or a task to a task, and never a thing to itself - for the sake of
whoever comes at this table with a write that did not go through Python.

## The files own the words, and this holds a copy

`content_file` is the one thing here that is not the truth. Every AGENTS.md,
every note and every built page is a file on disk, in git, written and edited
with Read, Edit, Grep and Glob, and none of that text is stored here as the
truth: what is stored is the full text and a sha256 of each file, rebuilt from
disk by `objecttree.py`, and PostgreSQL's full-text vector of that text, which
the database keeps in step with it by itself. It buys one search over
everything and makes a file that has drifted from its row something this
database can see. Delete every row of it and the rebuild puts them all back.

The other three relations are references and never ownership. A run's `from`
link to a chat says which conversation asked for it; it does not make the chat
the run's owner, and deleting the chat leaves the run exactly where it was.

## Deleting an owner deletes what it owns

Deleting a project, a task, a chat or a run deletes everything under it, all
the way down: `delete` walks the `owns` edges from the thing being deleted and
takes the whole subtree with it, in one transaction. Deleting the project Work
deletes its tasks, their chats, those chats' runs and every artifact any of
them owns.

**The walk is here and nowhere above it.** For a few hours on 22 September 2026
`conversations.delete_project` had a walk of its own, because a project taking
its chats with it was wanted before this module could do it. That is gone:
one cascade, in one transaction, for every type, rather than each caller that
wants one writing the loop again and getting a different amount of it right.

That is the person's rule, asked for on 22 September 2026 in these words:
*"We should be able to delete items of all types - chats, runs, tasks,
projects. Delete cascades if there are relationships."* It reverses what this
module did until then, which was to sweep the `owns` rows and leave the
children behind as orphans. The reason it reverses is the one the person gave:
a thing that owns another thing is where that thing lives, and tidying away a
project that still leaves forty chats loose in the database is not a delete,
it is a mess with a nicer list.

What that means in practice, and what it does not:

- **Ownership is followed. A reference never is.** `made`, `from` and `about`
  are references and hold nothing in place: deleting a chat leaves a run that
  came `from` it exactly where it was, and deleting a run leaves the artifacts
  it `made` alone unless it also owned them. Only `owns` cascades, because
  only `owns` is where something lives.
- **A run's sub-agents go with it.** `parent_run_id` is the one ownership that
  is a column rather than an edge, and it is walked with the rest: a sub-agent
  inside a run is part of that run, so deleting the run deletes it. This was
  `ON DELETE SET NULL` while an orphan was the rule; now the walk reaches
  sub-runs before the database ever has to, and the `SET NULL` is what keeps a
  row that some other path deleted from becoming an error.
- **Nothing is left pointing at nothing.** Every link row that touched
  anything in the subtree goes with it, at either end, and `sweep_links`
  answers the question "is there a link to something that is not here" for the
  whole table at once.
- **A cycle cannot spin it.** The walk carries the set of what it has already
  seen, so a ring written into the file before `attach` refused rings is a
  stop rather than a hang, and `LIMIT_CASCADE` is the second stop.

Two things still cascade in SQL, because they cannot exist alone and never
could:

- `message` belongs to its chat. A message with no chat is not a message.
- `artifact_version` belongs to its artifact. A version with no artifact is a
  body of text nobody can name.

Both are `ON DELETE CASCADE` in the schema, and the database carries them out
(`rouh/migrations/0002_database_rules.py`): Django's own models cannot say
`ON DELETE` to PostgreSQL, so the foreign keys are made there by hand and the
model fields say `DO_NOTHING` (`rouh/models/objects.py`).

`artifact_version.made_by_run` stays `ON DELETE SET NULL`: who wrote a body is
a note and never a hold, so a version whose run is deleted keeps its body and
forgets the name. It may never block a delete.

**What is on disk is the caller's to remove.** This module deletes rows. The
step folders, the built pages, the task folders in the workspace and the
worktree a run worked in are written out from these rows and are swept by
`owning.remove`, which is the one delete path the rest of Rouh calls and
which asks this one to do the rows.

## What is deliberately not here yet

**Tenancy.** Every row Rouh keeps on somebody's behalf carries an `org_id` or
a `user_id` and is queried scoped, and AGENTS.md is not negotiable about it.
These tables have neither. That was easy to defend while they were the shape
and nothing else; now that they hold real runs and real chats it is a debt, and
the columns and the scoped queries are a job of their own rather than a line to
add in passing. Nothing here may be given to a second organisation until they
land.

**A sweep.** There is none, and there is not to be one. Nothing in this
module or anywhere above it deletes an object because time passed: an orphan is
legal and is the ordinary state of most things here, so a sweep that deleted
them would be deleting the default. A chat goes when a person deletes it and at
no other moment, which is the person's own decision of 22 September 2026:
"Remove deleting chats at 90 days. No automatic removal." The clock that used
to archive a quiet chat after a month and delete it after three is gone with
it, query and all.

## Where it is kept

PostgreSQL, through Django, like everything else Rouh keeps, since 23
September 2026. The tables are the models in `rouh/models/objects.py` and keep
the names they had; the schema is Django's migrations, and nothing here creates
or alters a table any more. Until that day this was one SQLite file shared with
the rest of Rouh, in WAL mode, with a store that grew its own tables with
`ALTER TABLE` when it found a column missing and counted its one-time repairs in
the file's `user_version`. Those repairs had all run on the server's file by
the time its rows were copied across (it said `user_version = 2`), so none of
them is carried over: running them again would take off every pin the person
has put on a task since.

## Where the parts are

`ObjectStore` is put together here out of one part for each subject, and every name the rest of Rouh asks this
module for is still asked for here:

- `rouh/objects_types.py`: the objects, what is refused, and the rules that need no database;
- `rouh/objects_rows.py`: a row made into its object, and `read_once`, `holding` and `held`;
- `rouh/objects_making.py`, `objects_reading.py`, `objects_changing.py`, `objects_deleting.py`: the five made,
  read, changed and deleted;
- `rouh/objects_links.py`: ownership and the references;
- `rouh/objects_messages.py`: a chat's messages and an artifact's versions;
- `rouh/objects_content.py`: the derived index of the files' words;
- `rouh/objects_search.py`: the search over all five.

What is here is what they share: the one lock and the transaction round every write, the plumbing each of them
calls, and the one store this process uses.
"""
from __future__ import annotations

import contextlib
import logging
import threading

from django.db import DatabaseError, transaction
from django.db.models import F
from django.db.models.functions import Greatest

from .config import config
from .models import objects as tables
# The vocabulary lives beside the columns it constrains, in the models, so the
# CHECK constraints the migration made and the checks the store makes are
# one list and cannot drift apart. It is named here again so that every caller
# that has always said `objects.KINDS` or `objects.OWNS` still can.
from .models.objects import (AGENTS, ARTIFACT_KINDS, KINDS, NESTS, OWNS, POLICIES, RANK,  # noqa: F401
                             RETIRED_POLICIES, RUN_KINDS, STATUS_STATE, policy_now)
from .objects_changing import Changing
from .objects_content import Content
from .objects_deleting import Deleting
from .objects_links import Links
from .objects_making import Making
from .objects_messages import Children
from .objects_reading import Reading
from .objects_rows import (_READ_NOW, _TABLE, _seen_one, _vals, held, holding, holding_now,  # noqa: F401
                           read_once)
from .objects_search import (_SEARCH_ROW, UNSEARCHED, Searching, _at, _every, asked_as, indexable,  # noqa: F401
                             near_matches, ranked, snippet_of)
from .objects_types import (STOPPED, UNSET, Artifact, ArtifactVersion, Chat, Refused, Run, Task,  # noqa: F401
                            _kind, _text, _Unset, may_own, number_said)

log = logging.getLogger("rouh.objects")


# `RANK` is the ranking ownership points down, `NESTS` the two types that nest
# inside themselves, `KINDS` what may appear at either end of a link, `OWNS`
# and `RELS` the four relations, and the rest the words each column may hold:
# all of them are in `rouh/models/objects.py`, with what they mean. The
# hierarchy they describe - Work and Personal as ordinary top-level projects,
# no group object, a project owning a project and a task a task - is the one
# the person settled on 21 September 2026.


def news_since() -> float:
    """The moment from which something finishing is news: when the person's
    account was made. 0.0 when there is no account yet.

    **Never looked at is not the same as not seen.** A mark of 0 says the
    person has not opened a thing, and that is true of everything on the day
    they arrive: the workspace they were given, with every page already
    written in it and every task already waiting or done. Read as "finished
    after they last looked", each of those was news, so a person who had
    signed in for the first time and pressed nothing had a red dot on the
    Tasks tab counting fifty-one tasks - "a red dot before I have done
    anything" (a new user, relayed by Petar on 24 September 2026). What had
    happened before they had an account is how things were when they came,
    not something that happened to them, so a dot only ever counts what
    finished after this moment as well as after the last look.

    The rows here are one person's (see Tenancy in this module's notes), so
    that person is this install's first account. When the rows carry a
    `user_id` this becomes that user's own account and nothing else changes.
    """
    from .models.accounts import User

    try:
        first = (User.objects.filter(is_active=True).order_by("date_joined")
                 .values_list("date_joined", flat=True).first())
    except DatabaseError:
        log.exception("could not read when the first account was made")
        return 0.0
    return first.timestamp() if first else 0.0


def enabled() -> bool:
    """Whether anything may read or write this store.

    Off by default, and nothing asks yet: no route, no tool and no page. The
    first caller of this module asks this first, and does what it did before
    when the answer is no.
    """
    return bool(config.object_model_enabled)


class ObjectStore(Making, Reading, Changing, Deleting, Links, Children, Content, Searching):
    """The five objects, their two children, and the one table that joins them.

    PostgreSQL, through Django's ORM, with one lock around every write, which
    is the shape every other store in Rouh has. The lock is what keeps two
    writes in this process from racing over a read they both depend on - the
    next `seq` of a chat, the next version of an artifact, the walk up an
    ownership chain before an edge is written - and every write is one
    transaction, so a refusal half way through leaves nothing behind. Reads
    take no lock: every thread has a connection of its own, and PostgreSQL
    hands each of them what was committed.

    The foreign keys, their cascades and the ownership ranking are the
    database's, made by the migration (`rouh/migrations/0002_database_rules.py`).
    Nothing here makes or changes a table.
    """

    def __init__(self, db_path: str | None = None) -> None:
        # It used to be handed the SQLite file. There is one database now,
        # Django's, so the argument means nothing and is accepted so that a
        # caller written before the move still works.
        del db_path
        self._lock = threading.RLock()
        #: Whether words can be searched for through an index rather than by
        #: reading every file. It was a question until 23 September 2026 - a
        #: build of SQLite without FTS5 compiled in had no index - and it is
        #: always yes now: every PostgreSQL has full-text search, and the
        #: vector is a column of `content_file` the database keeps by itself.
        self.searchable = True
        self._fill_in_last_activity()

    def _fill_in_last_activity(self) -> None:
        """Give every chat that has no `last_activity` a sensible one.

        The newest thing said in it, falling back to when it was made - which
        is exactly what `last_spoke` already is, because `spoke` is the only
        thing that has ever moved it and `create_chat` starts it at the moment
        the chat was made. `max` of the two because an imported row is free to
        disagree, and a chat cannot sensibly have been used before it existed.

        Kept from the SQLite file, where it filled in the rows written before
        the column existed, because it is a repair and not a migration: it is
        idempotent, one statement that matches nothing once every row has a
        value, and it is what puts right a row that was copied across with a
        0 in it.
        """
        with self._writing():
            tables.Chat.objects.filter(last_activity__lte=0).update(
                last_activity=Greatest(F("last_spoke"), F("created_at")))

    def close(self) -> None:
        """Nothing to let go of any more.

        A SQLite file was held open by the store until 23 September 2026. The
        connections are Django's now, one per thread, and they belong to
        whoever else in that thread is using the database too, so this does
        not close them. It is kept because a check of somebody's own calls it.
        """

    # --- the plumbing -------------------------------------------------------

    @contextlib.contextmanager
    def _writing(self):
        """The lock, and a transaction that is committed or rolled back.

        Every write goes through here. A statement that fails - a duplicate
        `seq`, a second owner, an upward link - rolls back everything the
        write had done before it, so a refusal costs nothing and leaves
        nothing. Called inside a transaction a caller already has, it is a
        savepoint of that one, and a refusal here rolls back only this write.
        """
        seen = _READ_NOW.get()
        if seen is not None:
            # A write inside a `read_once` makes what it read stale: read again from here.
            seen.clear()
        with self._lock, transaction.atomic():
            yield

    def _one(self, kind: str, obj_id: str):
        seen = _READ_NOW.get()
        if seen is not None:
            return _seen_one(seen, _kind(kind), obj_id)
        return _vals(_TABLE[_kind(kind)].objects.filter(id=obj_id)).first()

    def _set(self, kind: str, obj_id: str, fields: dict) -> bool:
        """Write whichever columns were actually given. True if a row changed."""
        _kind(kind)
        given = {name: _text(value) for name, value in fields.items()
                 if not isinstance(value, _Unset)}
        if not given:
            return False
        with self._writing():
            return _TABLE[kind].objects.filter(id=obj_id).update(**given) > 0

    def _there(self, kind: str, obj_id: str) -> bool:
        """Whether that object is here."""
        return _TABLE[_kind(kind)].objects.filter(id=obj_id).exists()

    def _must_be_there(self, kind: str, obj_id: str) -> None:
        """A link to something that is not here is a typo, and says so.

        The link table has no foreign keys - it cannot, with five tables at
        either end - so this is what stands in for one. Without it a mistyped
        id is a row nobody ever notices.
        """
        if not self._there(kind, obj_id):
            raise Refused(f"there is no {kind} {obj_id!r}")


# ---------------------------------------------------------------------------
# The one store this process uses
# ---------------------------------------------------------------------------
#
# One store, made on first use, shared by everything that reads or writes these
# tables. The house shape is one process writing through one lock, and two
# stores is two locks that know nothing about each other, which is a way of
# having a race nobody can see in the code.

_shared_lock = threading.Lock()
_shared: ObjectStore | None = None


def shared_store(*, even_when_off: bool = False) -> ObjectStore | None:
    """The store, or None when the model is off or the database will not answer.

    None rather than an exception: every caller has something else to do when
    the answer is no, and a store that cannot be opened must never be the
    reason a tool call or a page fails.

    `even_when_off` is for the conversations, and for them only. The flag turns
    the runs and the artifacts back onto the paths they were on before, and
    both of those still have one; a conversation has not had one since step
    three, so hiding this store from it would hide the person's chats rather
    than fall back to anything (`rouh/conversations.py`).
    """
    global _shared
    if not (enabled() or even_when_off):
        return None
    with _shared_lock:
        if _shared is not None:
            return _shared
        try:
            store = ObjectStore()
        except Exception:                                    # pragma: no cover
            log.exception("the object store would not open; carrying on without it")
            _shared = None
            return None
        _shared = store
        return _shared


def close_shared() -> None:
    """Forget the store, so the next caller makes a new one.

    A check of somebody's own, and a test world, need this. There is no file to
    let go of any more: the database connections are Django's.
    """
    global _shared
    with _shared_lock:
        if _shared is not None:
            try:
                _shared.close()
            except Exception:                                # pragma: no cover
                pass
        _shared = None
