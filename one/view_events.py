"""What each entry of the list does to the runs, the questions and the devices.

:class:`EventHandlers` has one ``_on_<kind>`` method for every kind of entry
that changes what anyone can look at; :meth:`one.views.Views.apply` finds it by
the entry's kind and calls it. The dictionaries the handlers change belong to
:class:`one.views.Views`, and there is no other copy of them.

It is made of parts, each in a file of its own and all on the one instance: a
run's start, end and place (one/view_events_runs.py), what its agent said and
did (one/view_events_agent.py), its checkout and its landing
(one/view_events_checkout.py), the questions (one/view_events_questions.py) and
the paired devices (one/view_events_devices.py). This file keeps what every
part about a run uses.

The words for the states a run goes through and the judgement of how one
ended are in one/view_events_words.py. The handlers use them, and the rest of
the program imports them from :mod:`one.views`, which finds them here.
"""
from __future__ import annotations

from typing import Any

from .view_events_agent import AgentEvents
from .view_events_checkout import CheckoutEvents
from .view_events_devices import DeviceEvents
from .view_events_questions import QuestionEvents
from .view_events_runs import RunEvents
from .view_events_words import (API_ERROR, BY_ITSELF, ENDED, OPEN, OVER_COST,  # noqa: F401 - still found here
                                OVER_MEMORY, REAPED, SESSION_TITLE, STATES, STOPPING, between_turns,
                                cut_off, delivered, ended_state, signalled, still_waiting, stopped, stopped_short,
                                work_left)


class EventHandlers(RunEvents, AgentEvents, CheckoutEvents, QuestionEvents, DeviceEvents):
    """The part of :class:`one.views.Views` that takes one entry of the list in."""

    def _run(self, entry: dict[str, Any]) -> dict[str, Any] | None:
        return self.runs.get(entry.get("run") or "")
