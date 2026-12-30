"""A conversation is a row, a numbered task owns it, and the folder is written out.

A thread used to be matched to a piece of numbered work by its name. A chat
carried a string - `tasks/30.jarvis` - and thread "30 Rouh" and the folder
`tasks/30.jarvis` were secretly the same thing because the two names lined up.
Nothing joined them: rename the folder and the thread was about nothing,
number a second thread the same way and two rows both claimed to be task 30.

That is gone. A conversation is a row in `objects.chat`, a piece of numbered
work is a row in `objects.task`, and what ties the two together is one row in
`objects.link` with `rel='owns'` on it. There is no name matching left anywhere
in this repository, and none may come back: the database says which chat is
task 30, and the partial unique index `link_one_owner` says it can only ever be
one of them.

The two kinds of conversation
-----------------------------

**Owned.** A chat a task owns. It has a number, it is what the person means
when they say "thirty", and what is drawn in it belongs to that task. A card
becomes one of that task's numbered steps when the person asks for it and not
before (`artifacts.file_as_step`).

**Loose.** Everything else, and most conversations are this: one question, one
answer, done. A loose chat has no owner, no number and **no folder on disk at
all**. It lives in a plain list ordered by when it was last used, and it
never appears among the numbered work. That is the whole point of this step -
a person who asks fifty small questions a week must not end up with fifty
numbered tasks - and it is why nothing here writes a folder for a chat until
the moment it is promoted.

A loose chat is promoted when the person says so, and at no other moment.
Nothing on this machine numbers a conversation by itself: not the model, not a
run started in it, not a card drawn in it. Promotion takes the next number,
keeps every message, and carries what the chat owns with it.

That is the person's own rule, given on 22 September 2026: "tasks should be
created out of chats only when I ask for it, never automatically". Until then
a run started in a loose chat numbered it (`promote_for_run`, deleted with that
rule), and a card drawn in a chat a task owned was written into that task as
its next numbered step (`artifacts.draw`, which now files nothing). Both are
gone rather than made quieter, because a thing that numbers work without being
asked is the thing being removed. What is kept is every way of asking: the item
in the chat menu, the `make_a_task` tool when they say so out loud, and the
button on a card that is not on the record yet.

The two clocks
--------------

A chat carries two times, and they answer different questions.

`last_spoke` is when anything was last **said** here, and only a turn moves
it.

`last_activity` is when the person last **used** this chat, and it is the order
the list is drawn in. A turn moves it, and so does every edit to the chat:
giving it a title, filing it under a project, keeping it, making it a task.
Opening a chat and reading it moves neither. That is the whole of what was
asked for - "the last time I used (not just opened) should be on top" - and
`touched` is the one doorway that moves it.

They are two because they answer two questions. Renaming a chat is using it,
so it goes to the top of the list; it is not saying anything in it, so
`last_spoke` is untouched.

Nothing deletes a chat
----------------------

A conversation goes when a person deletes it, and at no other moment. There is
no expiry clock, no archiving on a clock and no sweep, and none is to come
back: the person decided this on 22 September 2026, in these words - "Remove
deleting chats at 90 days. No automatic removal."

What was here until then: a loose, unpinned chat carried an `expires_at`,
thirty days of quiet archived it and ninety deleted it, messages and all, and
`ChatSweep` in the server ran that every six hours. All of it is gone - the
column, the query behind it (`objects.expiring`), the sweep and its schedule -
rather than left switched off, because a clock that is only disabled is a clock
somebody turns back on.

Keeping a chat (`pin`) is still here and still means "this one matters"; what
it no longer means is protection from a clock, because there is nothing left to
be protected from.

The database is the source of truth
-----------------------------------

The person decided this on 21 September 2026 and it governs everything here.
A task's number, its slug, its title and its state are columns of its row. The
folder `tasks/NN.slug` in the workspace is **written out from that row**, the
way a worktree is written out from a run: it is a supportive structure for
everything that reads the workspace with grep and git, and it is never read
back in as the truth.

Where the two disagree the row wins, and what is on disk is an inbound change
to reconcile rather than an override:

- a folder that no row knows about is a task somebody made by hand, and it is
  **taken in** as a row of its own
- a folder somebody renamed hands its
  change to the row, which is then the truth again
- a row whose folder is missing has the folder written out again

`reconcile` is all three, it runs whenever the tasks are asked for, and it says
in the log what it took in.

Where the turns live
--------------------

A chat's own record of what was said is `objects.message`: one row per turn,
`(chat_id, seq, role, body)`, the words and nothing else. It belongs to the
chat, it travels with it when it is promoted, and it is deleted with it - that
is the only cascade a chat has.

That is not the same thing as the tape the model is replayed from, which stays
in `memory.messages` and holds what a record has no business holding: the tool
calls, the results, the tries behind a question that was asked four times, the
blocks a screenshot arrived as. One write path writes both (`memory.add_message`
calls `add_turn`), so the record cannot drift from the transcript.

Where the code is
-----------------

Every name the rest of Rouh uses is reached here, as `conversations.<name>`,
and each subject has a module of its own: the row the page reads
(`conversations_rows`), the chats (`conversations_chats`), what is not written
down yet (`conversations_drafts`), the tasks' list and the chat each task opens
(`conversations_pages`), a chat becoming a task (`conversations_promotion`), a
task's folder on disk (`conversations_folders`), the rows and the workspace
brought back together (`conversations_reconcile`) and the steps inside it
(`conversations_steps`), the projects (`conversations_projects`), and what was
there before (`conversations_taking_in`). Where the person's workspace is
(`_root`) is kept here, and all of them ask it here.
"""
from __future__ import annotations

import os

from .config import config
from .conversations_chats import (  # noqa: F401
    STANDING, add_turn, all_chats, chat, ensure_chat, folder_of, fresh, make, mark_unread, new_chat,
    opening, pin, rename, retitle, set_project, standing, task_by_folder, task_of, touched)
from .conversations_drafts import draft, draft_choice, draft_row, fresh_id, open_draft  # noqa: F401
from .conversations_folders import write_out  # noqa: F401
from .conversations_pages import (  # noqa: F401
    _chat_of, answer_for_task, answering_chat, chat_for_page, open_for_task, start_for_task, tasks)
from .conversations_projects import new_project, project, projects, rename_project  # noqa: F401
from .conversations_promotion import (  # noqa: F401
    adopt_made_task, name_untitled_task, promote, promotion_to_announce)
from .conversations_reconcile import reconcile  # noqa: F401
from .conversations_rows import (  # noqa: F401
    GENERAL, MAX_PROJECT_NAME, MAX_TITLE, UNTITLED, _unnumbered, is_untitled, project_of, store)
from .conversations_taking_in import take_in_chat, take_in_project  # noqa: F401


def _root() -> str:
    """The person's workspace, or "" when this machine has no copy of it."""
    root = config.assistant_repo or ""
    return root if root and os.path.isdir(root) else ""
