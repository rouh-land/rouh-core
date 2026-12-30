"""The chats as every tab sees them: the lists, the chat a tab is in, and the forks beside it.

Each part is a module of its own:

- `rouh/runtime_chats_snapshots.py`: what a page is drawn from (`chat_snapshot`, `conversation_snapshot`,
  `fork_snapshot`, `objects_snapshot`), and one chat read ahead (`chat_peek`, `chat_glance`);
- `rouh/runtime_chats_tabs.py`: where each open tab is, and telling the tabs that something has changed
  (`announce_chats`, `announce_objects`);
- `rouh/runtime_chats_switching.py`: opening, switching and leaving a chat (`open_thread`, `switch_chat`);
- `rouh/runtime_chats_places.py`: a fork closed, detached or a chat moved (`close_fork`, `detach_fork`,
  `place_chat`);
- `rouh/runtime_chats_tasks.py`: a task's chats, a chat or a card made a task, and the project a new task
  belongs in (`NewTasks`);
- `rouh/runtime_chats_names.py`: a chat's name, written in the background (`ChatNames`);
- `rouh/runtime_chats_runs.py`: a run's one sentence, written in the background (`RunSummaries`).

What the chats do once a turn in one of them is over is here (`after_a_turn`). A turn answered in a chat is
`rouh/runtime_turns.py`; what is kept of a chat is `rouh/conversations.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what the parts need of the process - its tabs, its turns, its memory - is imported from `runtime`
inside the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

import asyncio
import logging

from . import conversations
from .runtime_chats_names import ChatNames
from .runtime_chats_places import close_fork, detach_fork, place_chat  # noqa: F401
from .runtime_chats_runs import RunSummaries  # noqa: F401
from .runtime_chats_snapshots import (_answering, chat_glance, chat_is_there, chat_peek, chat_snapshot,  # noqa: F401
                                      conversation_snapshot, objects_snapshot, strip_ids, TRANSCRIPT_PAGE)
from .runtime_chats_switching import (_claude_code_line, branch_redraw, incognito_left, open_thread,  # noqa: F401
                                      switch_chat, warm_later)
from .runtime_chats_tabs import (_announce_workspace, announce_chats, announce_model_defaults,  # noqa: F401
                                 announce_objects, announce_task_chat, open_tabs, tab_mark)
from .runtime_chats_tasks import (answer_task_chat, file_card_as_step, NewTasks, promote_thread,  # noqa: F401
                                  start_task_chat)

log = logging.getLogger("rouh")


def after_a_turn(chat_id: str) -> None:
    """What the chats do when a turn in one of them finishes.

    Two things, both of which the person sees in the middle column:

    1. the list is sent again, because that chat has just moved to the top of
       it and its message count has gone up. Without this a list left open
       while somebody talks is a list of what was true when they opened it;
    2. the chat is named, if it has no name yet.

    Neither is worth an error and neither is waited for. Returns at once.
    """
    ChatNames.maybe_name(chat_id)
    # General's running summary moves on, if enough fell out of its window (`rouh/general_summary.py`).
    try:
        from . import general_summary

        general_summary.after_a_turn(chat_id)
    except Exception:  # noqa: BLE001 - never worth the turn that finished
        log.exception("General's summary could not be started")
    # The loop is looked for before the coroutine is made, not after: a
    # coroutine handed to `ensure_future` outside a loop is left never awaited,
    # which Python reports as a warning from wherever the garbage collector
    # happens to be.
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    loop.create_task(announce_chats())
    # And the objects, but only when this turn made a task: the person asked
    # for one out loud and the model called `make_a_task`, and the rail's Tasks
    # list would otherwise not show it until something else happened
    # (`conversations.promotion_to_announce`). A task made inside the project
    # the person named is already where it belongs, and `NewTasks` leaves it
    # there; one moved with `move_task` told every tab itself, at once.
    promoted = conversations.promotion_to_announce()
    if promoted:
        loop.create_task(announce_objects())
        loop.create_task(_announce_workspace())
        NewTasks.maybe_file(promoted)
