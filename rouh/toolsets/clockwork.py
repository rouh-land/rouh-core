"""The registry's Clockwork tools: things done at a time, goals, the heartbeat with its quests, money and
shipping, and the emails background jobs queued.

`ClockworkTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of, and is itself made of four, each
a module with its tools' declarations and the handlers they run side by side: `clockwork_schedule.py`,
`clockwork_goals.py`, `clockwork_heartbeat.py` and `clockwork_buying.py`. The registry calls `_clock_tools` and
`_heartbeat_tools` in its own order (`ToolRegistry._build`), they declare the four parts' tools in the order the
model is told them, and the registry holds everything the handlers read off `self`: the timekeeper, the memory,
the connected Google account and the phone. The emails background jobs queued are here.
"""
from __future__ import annotations

import asyncio

from .. import outbox, runs, untrusted
from .clockwork_buying import ClockworkBuyingTools
from .clockwork_goals import ClockworkGoalTools
from .clockwork_heartbeat import ClockworkHeartbeatTools
from .clockwork_schedule import ClockworkScheduleTools


class ClockworkTools(ClockworkScheduleTools, ClockworkGoalTools, ClockworkHeartbeatTools, ClockworkBuyingTools):
    """Tools for what happens at a time, or by itself: declared, then run."""

    # --- the order the parts' tools are declared in -------------------------------

    def _clock_tools(self) -> None:
        """Doing something at a time, and working out and doing a goal.

        Petar, 26 September 2026, answering task 60: "please implement 1 and 4";
        and on 27 September, of goals: "mostly about designing the plan and
        action and analyzing difficulties and who will do them and how". Seven
        tools in one area of the catalogue, every one of them through the
        timekeeper, which is also what Clockwork (the Reminders page until
        8 October 2026) and the Goals page use.
        """
        self._schedule_tools()
        self._goal_tools()

    def _heartbeat_tools(self) -> None:
        """The heartbeat's own tools, offered only inside a beat; the owner's control of it, of the
        quests it carries, and of Payments.

        Petar, 5 October 2026: "Heartbeat is the functionality you have to have in general.
        It has nothing to do with the money project/experiment." So `heartbeat` is the
        heartbeat alone, `quest` the quests it carries (`rouh/quests.py`; `long_work` is its old
        name, kept so a call made under it still works), and
        `payments` and `stripe` the card vault and Stripe (`rouh/payments.py`). What a beat
        may do besides these is decided in `heartbeat.check`, not here.
        """
        self._quest_tools()
        self._buying_tools()
        self._beat_tools()

    # --- what background jobs queued for the person to be emailed ------------

    def _outbox_tool(self) -> None:
        """The worker outbox, from Rouh's side: see what is waiting, and say what became of it.

        A background job cannot send mail, so it queues the text with
        `notify_owner` and the note comes back attached to its report
        (`rouh/outbox.py`). This is how Rouh drains that queue. It never sends
        anything itself: sending is `send_mail`, as it has always been, after
        the person has heard who it goes to and said yes. And it is the one
        place a note's address is decided - the person's own, never anything a
        job wrote.
        """
        self._own(
            "worker_outbox",
            "Emails background jobs have queued for the person. A job cannot send mail, "
            "so when it is asked to email them it queues the text here, and the note "
            "comes back with its report. action list shows what is waiting and the "
            "address a note goes to, which is always the person's own and never one a "
            "job wrote. Nothing here sends anything: say who it goes to and the gist, "
            "ask, and only on their yes send it with send_mail to that address, then "
            "call this with action sent, the note's id and the message id send_mail "
            "gave. action dismissed is for a note they do not want sent.",
            {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["list", "sent", "dismissed"],
                        "description": ("list what is waiting; sent once send_mail has sent "
                                        "one; dismissed for one they do not want."),
                    },
                    "note_id": {"type": "integer",
                                "description": "Which note, for sent and dismissed."},
                    "message_id": {"type": "string",
                                   "description": "For sent: the message id send_mail gave."},
                    "job": {"type": "string",
                            "description": "For list: only this job's notes."},
                },
                "required": ["action"],
            },
            self._worker_outbox,
            brief="Emails background jobs queued for the person",
        )

    async def _worker_outbox(self, args, emit):
        """List the waiting notes, or mark one sent or dismissed. Rouh's words throughout.

        Each note's body inside it is boxed as a job's words (`outbox.describe`),
        and the rest is this machine speaking, so it is handed back as `ours`.
        """
        ours = untrusted.ours
        action = str(args.get("action") or "list").strip().lower()
        address, where = await asyncio.to_thread(outbox.recipient_for, self.memory,
                                                 self.google)
        if action == "list":
            notes = await asyncio.to_thread(outbox.pending, str(args.get("job") or "").strip())
            titles = {}
            for job in {n["job"] for n in notes}:
                row = await asyncio.to_thread(runs.get, job)
                if row is not None:
                    titles[job] = row.title
            return ours(outbox.describe(notes, address, where, titles=titles))
        if action not in ("sent", "dismissed"):
            return ours("The action is list, sent or dismissed.")
        try:
            note_id = int(args.get("note_id"))
        except (TypeError, ValueError):
            return ours("Say which note, by the id the job's report or the list gave it.")
        if action == "dismissed":
            try:
                await asyncio.to_thread(outbox.mark, note_id, "dismissed")
            except outbox.Refused as exc:
                return ours(str(exc))
            return ours(f"Note {note_id} is dismissed: it will not be sent, and it is no "
                        "longer waiting.")
        message_id = str(args.get("message_id") or "").strip()
        if not address:
            return ours("No address for the person is on record, so no note can have gone "
                        "to them. Ask them for theirs and remember it first.")
        went_to = self._sent_mail.get(message_id) if message_id else None
        if went_to is None:
            return ours(f"send_mail has not sent a message with the id {message_id or '(none)'} "
                        f"from here, so note {note_id} is still waiting. Send it with send_mail "
                        f"to {address}, then pass the message id it gives.")
        if address.lower() not in {a.lower() for a in outbox.addresses_in(went_to)}:
            return ours(f"That message went to {went_to}, not to {address}, the person's own "
                        f"address, which is the only place a note goes. Note {note_id} is not "
                        "marked sent.")
        try:
            await asyncio.to_thread(outbox.mark, note_id, "sent", message_id)
        except outbox.Refused as exc:
            return ours(str(exc))
        return ours(f"Note {note_id} is marked sent: message {message_id}, to {address}.")
