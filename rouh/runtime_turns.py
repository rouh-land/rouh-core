"""The turns: one answer being written, and what else is put into a chat like one.

`Turn` is one answer, owned by the chat it was asked in and not by the tab that asked; `Turns` is every one
running now, by its chat, and the one way to start one. Beside them are the things that reach a chat without
being typed into it. Each part is a module of its own:

- `rouh/runtime_turns_turn.py`: a turn itself - what it holds, what was sent while it runs, its start and its
  cancel;
- `rouh/runtime_turns_answer.py`: the answer from its first moment to its last, the model picked for it, and
  the record kept of it;
- `rouh/runtime_turns_words.py`: what a turn says to the screens and aloud, the orb's core (`own_state`), and
  a card's place in the conversation (`place_card`);
- `rouh/runtime_turns_queue.py`: every turn running now, and starting one (`Turns`);
- `rouh/runtime_turns_inbox.py`: what the person did on a card (`tell_thread`, `InboxNotes`);
- `rouh/runtime_turns_pictures.py`: the pictures asked for with the picture controls (`Pictures`).

What the model does inside a turn is `rouh/brain.py`; the tab a turn is heard in is `runtime.Session`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what the parts need of the process - its tabs, its brain, its voice, its memory - is imported from
`runtime` inside the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

from .runtime_turns_inbox import inboxes_hear, InboxNotes, tell_thread  # noqa: F401
from .runtime_turns_pictures import Pictures  # noqa: F401
from .runtime_turns_queue import Turns  # noqa: F401
from .runtime_turns_turn import Turn  # noqa: F401
from .runtime_turns_words import own_state, place_card  # noqa: F401
