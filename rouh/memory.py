"""What Rouh remembers between one conversation and the next.

Two different things share this file, because they have the same lifetime and
the same backup story:

- **Transcript.** Every turn of every chat - see CONVERSATION below - so a
  reload does not lose the thread, so a browser that has never been opened
  before shows the same history as every other one, and so there is something to
  read back when a delegated job finishes. There is more than one chat now: each
  is its own history and its own context window, one of them is the active one,
  and the live voice session works against whichever that is.
- **Facts.** Short standing statements the assistant chose to keep: "the bank's
  contact is Sam", "prefers metric". These are injected into the
  system prompt, so they are deliberately capped - an unbounded memory becomes
  an unbounded prompt, and then every turn gets slower and more expensive
  forever.

PostgreSQL, through Django, since 23 September 2026 (`rouh/models/memory.py`).
Until then this was SQLite in WAL mode, a file of its own beside the data,
chosen because one process wrote it and a file is easy to back up. The
database is Rouh's one database now, backed up and inspected with everything
else, and every table kept the name it had. One process still writes, and the
lock below is still what keeps a read-then-write in this module from crossing
another one.

`Memory` is one class, put together here from parts of one subject each, and everything is asked for as
`memory.<name>`: the chats and projects (`memory_chats`), a turn written down (`memory_turns`), the tries of
an exchange (`memory_tries`), a chat as the model is sent it (`memory_messages`) and as the page draws it
(`memory_transcript`, `memory_tool_lines`), a chat copied or forgotten (`memory_branches`), the costs, the
facts and the cards (`memory_costs`, `memory_facts`, `memory_cards`), and the old moves done once
(`memory_sessions`). They share `memory_rows`, how the rows are asked for, and `memory_text`, their words.
"""
from __future__ import annotations

import json
import threading
import time

from .memory_branches import Branches
from .memory_cards import Cards
from .memory_chats import Chats, MAX_TITLE  # noqa: F401 - asked for as `memory.<name>`, as are those below
from .memory_costs import Costs
from .memory_facts import Facts
from .memory_messages import drop_carried_stops, Messages, repair_history  # noqa: F401
from .memory_rows import _exchange, his_own_words, live_rows  # noqa: F401
from .memory_sessions import OldSessions
from .memory_text import _begins_a_question, _plain, _words  # noqa: F401
from .memory_tool_lines import ToolLines
from .memory_transcript import Transcript
from .memory_tries import Tries
from .memory_turns import ANSWERING, answering_in, Slot, Turns  # noqa: F401
from .models.memory import Event
from .stopping import STOP_NOTE  # noqa: F401

# --- the tables, and what each one is for ---------------------------------
#
# They are the models in `rouh/models/memory.py`, made and changed by
# Django's migrations in PostgreSQL. Until 23 September 2026 they were SQLite
# tables this module made for itself with `CREATE TABLE IF NOT EXISTS` and
# grew with `ALTER TABLE` whenever it found a column missing, and the notes
# below were written beside those statements. The tables kept their names
# across the move, so every note still reads true.
#
# None of them has a foreign key the database enforces, on purpose. SQLite
# never enforced the ones they declared - this module never switched
# `foreign_keys` on - and the code below was written against that: a
# transcript row outlives the legacy `sessions` row it names.
#
# `sessions`:
#
# What a chat was until 21 September 2026, when the conversations moved onto
# `objects.chat` and the task that owns one became a row in the link table
# rather than a folder name written into this one.
#
# Nothing reads it now. It is kept, unwritten, as what the move was made from:
# every row of it was taken in with its id, its title and its turns, and a
# file that has been through that move still holds the before as well as the
# after. Every row of `messages` below still names one of its ids, which is
# why the table itself stays rather than being dropped.
#
# **Nothing may start writing it again.** A chat is a row of `objects.chat`,
# `rouh/conversations.py` is the only module that writes one, and what a
# chat drew is an `artifact` its id owns (`rouh/artifacts.py`).
#
# `task` (a column of the table above):
#
# The workspace task this chat is, as a folder under the workspace root:
# "tasks/30.jarvis". Empty for a chat that is about nothing filed yet.
#
# A chat with one of these is not a chat *about* that task, it is that
# task: picking it in the rail is picking the task, the canvas opens on
# it, and a card drawn by a turn asked in it is written into that task
# folder as its next numbered step. There is no second object to
# drift from the first, which is the whole reason the column is here.
#
# `unread` (a column of the table above):
#
# Whether this thread has something in it the person has not seen.
#
# A turn is answered by the server and belongs to the thread it was asked
# in, not to whatever the screen happens to be showing, so an answer can
# land in a thread nobody is looking at. This is the quiet sign that it
# did: set when a turn finishes anywhere but the thread on screen, and
# cleared the moment that thread is opened. It is never spoken and it
# never takes the view back; it is a dot in the rail and nothing more.
#
# `chat_folders`:
#
# A chat's folder, and the folders themselves, as they were before step three.
# Nothing writes either any more: a project is a row of `project` and which
# one a chat is in is an `owns` link (`conversations.py`). This is read once,
# by the migration that takes them over, and is kept only for a database that
# has not been through it.
#
# `app_state`:
#
# Small standing facts about the page itself rather than about the person:
# which chat is the active one, and whether the one-time fold below has run.
#
# `messages`: every turn of every chat, as the Anthropic content blocks it was
# sent as, JSON in a text column.
#
# `root` (a column of the table above):
#
# Which exchange of the conversation this row belongs to, and which try.
#
# An exchange is one question and the answer to it, and it can be asked
# more than once: the person presses retry, or edits what they asked and
# sends it again. `root` is the id of the question the exchange began
# with, and every row written while answering it - the question, the
# answer, the tool calls and their results - carries the same one. Each
# try is a `version`, and exactly one version of an exchange is `live`:
# the one the conversation is, the one the page draws and the one the
# model is sent. The others are kept, and stepping back to one is what
# the arrows under a message do (`pick_version`).
#
# Since 4 November 2026 a try is also a branch of the conversation:
# `follows` on a try's first row is the first row of the try of the
# exchange before it that it was asked after, and `picked` is the try the
# person chose. `live` is the path through that tree the choices pick, so
# what was said after an old try stays with it (`_relive`).
#
# Null for every row written before the column existed. A null means
# "this row is its own exchange", which is exactly what the conversation
# was before there was anything to version, so nothing has to be
# rewritten: `COALESCE(root, id)` is the exchange of any row, and it is
# what everything here orders by.
#
# `facts`: short standing statements, capped at `MAX_FACTS` (`remember`).
#
# `screen_cards`:
#
# **The screen, as it was kept before the object model.** Every row here was
# migrated into an `artifact` with its number - card 37 became `card-37` -
# and `rouh/artifacts.py` is what writes and reads the screen now. The table
# is left exactly as it was found: it is what the migration reads, once, on
# each start, and a record nobody has to trust to nothing having gone wrong.
# With `object_model_enabled` off, this is the screen again and everything
# below works as it always did.
#
# `after_message_id` (a column of the table above):
#
# The message this card came after: the assistant turn whose tool call
# drew it. The transcript is one stream of messages and cards in the
# order they happened, and this is what puts a card back in its place in
# that stream after a reload. It is an ordering fact and nothing more:
# what the card holds is in `spec` and is never copied into `messages`.
#
# Null for every card drawn before this column existed, and for a card
# drawn in a chat that has nothing said in it yet. A null falls back to
# ordering by `ts`, which is what the page did before there was a column
# to ask.
#
# `events`: something worth a line in the record that is not a turn (`log`).
#
# `spend`:
#
# What each turn cost, in tokens and in money. One row per turn, written when
# it ends (`rouh/costs.py`).
#
# Kept rather than counted in memory because the question people ask is "what
# has this been costing me", which is a question about last week as much as
# about this minute, and because a restart must not make the answer zero.
#
# `open_turns`:
#
# A turn that has started and has not finished. One row per chat, written the
# moment a turn begins and deleted the moment it ends, however it ends.
#
# It exists for the restart. A turn cut short by the process going away used
# to leave nothing at all: the half-written answer was never stored, the
# dangling tool call was quietly dropped on the next read of the history, and
# what the person saw was a question they had asked and no reply, ever, with
# nothing anywhere saying why. A row left here after a restart is that turn,
# and `mark_interrupted` turns it into a sentence in the transcript.


class Memory(OldSessions, Chats, Turns, Tries, Messages, ToolLines, Transcript, Branches, Costs, Facts, Cards):
    def __init__(self, path: str | None = None):
        """The transcript, the facts and the rest, in Rouh's one database.

        `path` was the SQLite file until 23 September 2026. It is accepted and
        ignored, so a caller written before the move still works while it is
        changed: the database is Django's to open now, and the schema is its
        migrations' to make, so there is nothing here to create or to grow.
        """
        self._lock = threading.Lock()
        #: What answering an exchange again changed, by (chat, exchange), until the
        #: turn doing it is over (`took_branch`).
        self._branched: dict = {}
        self._fold_into_one_conversation()
        self._move_the_chats_onto_the_object_model()

    # --- events -------------------------------------------------------------

    def log(self, kind: str, detail) -> None:
        with self._lock:
            Event.objects.create(
                ts=time.time(), kind=kind,
                detail=json.dumps(detail) if not isinstance(detail, str) else detail)
