"""The registry's Clockwork schedule tools: making something happen at a time, once or on a repeat, listing what is
set, and changing, pausing or cancelling it.

`ClockworkScheduleTools` is one of the parts `ClockworkTools` (`clockwork.py`) is made of: `_schedule_tools`
declares its tools through the registry's `_own`, and the handlers those tools run follow it. The registry holds
what they read off `self`: the timekeeper, the memory and the phone. `_clock_who`, whose schedule and goals these
are, is what the goal tools (`clockwork_goals.py`) ask as well, through `self`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import re

from .. import clock, heartbeat, mail_turn, protected, reminders


class ClockworkScheduleTools:
    """Tools for things done at a time (`rouh/reminders.py`): declared, then run."""

    def _schedule_tools(self) -> None:
        """Scheduling something, listing what is scheduled, and changing it."""
        days = {"type": "array", "items": {"type": "string", "enum": list(reminders.DAYS)},
                "description": "weekly: the days, such as [\"mon\", \"thu\"]. The day of "
                               "the first time when left out."}
        about_rouh = {"type": "boolean",
                      "description": "true when it is about Rouh itself - its code, features, genes, "
                                     "tests or upkeep - rather than the person's own life and work. "
                                     "One that is and repeats is left out of the morning brief. Left "
                                     "out, it is true in a chat of a task in Rouh's own column and "
                                     "false anywhere else."}
        repeat = {"type": "string", "enum": list(reminders.REPEATS),
                  "description": "once (the default), daily, weekdays (Monday to Friday), "
                                 "weekly (on days), or monthly (on the day of the month of "
                                 "the first time)."}
        self._own(
            "schedule",
            "Make something happen at a time, once or on a repeat: remind the person of "
            "something, or do a piece of work then and tell them what you found. Use it "
            "for \"remind me on Friday at nine to call the dentist\", \"in twenty minutes "
            "tell me to take the washing out\", \"every weekday at 8:30 tell me what is in "
            "my calendar\", \"every Monday morning look through my inbox for anything "
            "still waiting on me\".\n\n"
            "Every one has a `title`, one short line the list and the morning brief show, "
            "and `what`, the description with everything else, which the list shows "
            "under the title. kind remind: at the time you are handed both and remind "
            "them. kind do: at the time you are handed both as an instruction and "
            "do it with your tools, then say what you found; when there is nothing new "
            "you stay quiet. A scheduled turn runs with nobody watching. It may do "
            "whatever the person would ask of you - send mail as Rouh, change the "
            "calendar, share, publish - except three things: money and commitments "
            "(paying, buying, booking, submitting or signing up: it gets those ready and "
            "hands them over, except a purchase the person's own words here ask for, which "
            "it finishes), deleting anything for good, and changing Rouh itself, its "
            "rules or its permissions. Everything it did outside Rouh is said with what "
            "it found.\n\n"
            "It is said in this chat, and sent to the person's phone, where pressing it opens this chat, or "
            "the task, page, decision or site `what` names for it to open. Give the time as "
            "`at`, a date and time on the person's own clock, the one your prompt gives the time "
            "on, such as 2026-10-02T09:00 (the first time, for "
            "a repeat), or as `in_minutes`. Work the date out from today's date in your "
            "prompt, never from an earlier message. A time already past is refused, never "
            "kept or dropped quietly; for a repeat it starts at its next time and the answer "
            "says so. A rough part of the day is its usual time: "
            + reminders.parts_of_day() + ". Clockwork, the page that was called Reminders, "
            "lists everything scheduled, and it opens on their screen when you add one. Say "
            "back when it will happen, in words.",
            {
                "type": "object",
                "properties": {
                    "title": {"type": "string",
                              "description": "One line, at most 60 characters, that says on its "
                                             "own what this is about: someone reading it a month "
                                             "later, having forgotten all about it, knows at once "
                                             "what it is. Name the person, the thing and the "
                                             "action ('Watch Sam Rivera's LinkedIn for a "
                                             "new role at Acme'), never shorthand, a fragment, "
                                             "a link, a tool's name or the time."},
                    "what": {"type": "string",
                             "description": "The description: everything the title does not "
                                            "say - links, names, conditions, what to do in each "
                                            "case, the baseline to compare with. remind: what "
                                            "they want reminded of, in full. do: the whole "
                                            "instruction. Empty when the title says it all, "
                                            "as for 'Call the dentist'."},
                    "kind": {"type": "string", "enum": ["remind", "do"],
                             "description": "remind (the default) or do."},
                    "at": {"type": "string",
                           "description": "When, on the person's clock: 2026-10-02T09:00, or 09:00 "
                                          "for the next nine o'clock."},
                    "in_minutes": {"type": "number",
                                   "description": "Instead of at: this many minutes from now."},
                    "repeat": repeat,
                    "days": days,
                    "about_rouh": about_rouh,
                },
                "required": ["title"],
            },
            self._schedule, area="reminders",
            brief="Make something happen at a time, once or on a repeat",
        )
        self._own(
            "upcoming",
            "Everything on Clockwork, the person's page of what is set for a time - reminders, "
            "scheduled work, goal steps set for a time and Rouh's own nightly jobs - with each "
            "one's id, the date and time it is next due and how it repeats, and the ones "
            "already said. Use it for \"what reminders do I have\", \"what is coming up\", "
            "\"what is on Clockwork\", and to find the id change_scheduled needs. Every time "
            "in it carries its date: an older answer of this tool in the conversation is out "
            "of date, so call it again rather than reading one. show puts Clockwork on their "
            "screen as well.",
            {"type": "object",
             "properties": {"show": {"type": "boolean",
                                     "description": "Open Clockwork on the screen."}}},
            self._upcoming, area="reminders",
            brief="Everything on Clockwork",
        )
        self._own(
            "change_scheduled",
            "Change, pause, resume or cancel something scheduled, by its id from "
            "upcoming: \"move the dentist to ten\", \"stop the Monday inbox check\", "
            "\"pause it while I am away\". change takes any of title, what, at, in_minutes, "
            "repeat, days and about_rouh; a title or a description left out stays as it is. A time already "
            "past is refused. Before moving something because its day looks wrong, call "
            "upcoming and compare its date with today's date in your prompt. A goal's step "
            "set for a time is moved with goal_step.",
            {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "action": {"type": "string",
                               "enum": ["change", "pause", "resume", "cancel"]},
                    "title": {"type": "string",
                              "description": "Its one line, as schedule's title."},
                    "what": {"type": "string",
                             "description": "Its description, as schedule's what."},
                    "at": {"type": "string"},
                    "in_minutes": {"type": "number"},
                    "repeat": repeat,
                    "days": days,
                    "about_rouh": about_rouh,
                },
                "required": ["id", "action"],
            },
            self._change_scheduled, area="reminders",
            brief="Change, pause, resume or cancel something scheduled",
        )

    async def _clock_who(self):
        from ..tenancy import Tenancy, speaker

        return speaker() or await asyncio.to_thread(Tenancy().only_person)

    async def _words_that_asked(self) -> list[str]:
        """The person's own words in this chat, oldest first, to keep on what they just had
        scheduled or changed (`reminders.asked_of`); none in a turn they did not start - one
        something scheduled started, a heartbeat beat, an email being handled - where nothing
        they said asked for it."""
        from ..tools import _his_own_words

        if protected.away() or heartbeat.held() or mail_turn.CURRENT.get() is not None:
            return []
        said = await asyncio.to_thread(_his_own_words, self.memory.answering_chat(),
                                       most=reminders.ASKED_MOST)
        return list(reversed(said))

    async def _phone_said(self, who) -> str:
        from .. import notice_push

        push = await asyncio.to_thread(notice_push.has_phone, who.user_id, who.org_id)
        return (", and sent to their phone" + (" as a push" if push else "")
                if push or self.telegram.configured()
                else "; the phone is not set up on this machine, so only here")

    async def _schedule(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Clockwork is not set up on this machine, so nothing can be scheduled."
        kind = str(args.get("kind") or "remind")
        if kind not in ("remind", "do"):
            return "kind is remind or do."
        try:
            # The time asked for, read again here only to say so when a repeat
            # whose first time has passed was started at its next one instead.
            asked = reminders.moment_of(args.get("at") or "", args.get("in_minutes"))
            row = await self.timekeeper.schedule(
                who, what=args.get("what") or "", title=args.get("title") or "", kind=kind,
                chat=self.memory.answering_chat() or "", at=args.get("at") or "",
                in_minutes=args.get("in_minutes"), repeat=args.get("repeat") or "once",
                days=args.get("days") or (), asked=await self._words_that_asked(),
                about_rouh=args["about_rouh"] if isinstance(args.get("about_rouh"), bool) else None)
        except ValueError as exc:
            return f"Not scheduled: {exc}"
        v = reminders.view(row)
        if not reminders.unattended():
            await emit({"type": "clock_shown", "view": "reminders", "id": row.id,
                        "said": v["when"]})
        how = "remind them" if kind == "remind" else "do it and say what you found"
        rep = "" if v["repeat"] == "once" else f", then {_lower_first(v['repeats'])}"
        moved = ""
        if row.next_at and row.next_at - asked.timestamp() > 60:
            moved = (f" The first time you gave, {reminders.dated(asked)}, had already passed, "
                     "so it starts at its next time instead: say so.")
        # The answer says it is set, plainly and with its time (Petar, 23 November 2026, review 52 of
        # the Guide, problem 361: Rouh's answer gave the person no sign the reminder was made).
        # Its date and not "tomorrow": this result stays in the chat for days (`reminders.dated`).
        sure = ("Done, I will remind you on " if kind == "remind" else "Done, I will do it and tell you on ") + \
            re.sub(r" \d{4} at ", " at ", v["dated"])
        return (f"Scheduled as {row.id}: {how}, {v['dated']}{rep}.{moved} It is on "
                f"Clockwork, now on their screen. At the time it is said in this chat"
                f"{await self._phone_said(who)}. Confirm it to them first, in one short plain sentence "
                f"with its day and time, such as: {sure}.")

    async def _upcoming(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Clockwork is not set up on this machine."

        def listed():
            views = [reminders.view(r) for r in reminders.rows(who)]
            live = sorted((v for v in views if v["state"] != "done"),
                          key=lambda v: (v["state"] != "on", v["next_at"] or 9e18))
            done = sorted((v for v in views if v["state"] == "done"),
                          key=lambda v: -(v["last_at"] or 0))[:5]
            return live, done

        live, done = await asyncio.to_thread(listed)
        if args.get("show") and not reminders.unattended():
            await emit({"type": "clock_shown", "view": "reminders"})
        if not live and not done:
            return f"Nothing is on Clockwork, as of {reminders.dated(clock.now())}."
        # Dated, because this answer stays in the conversation for days (`reminders.dated`).
        out = [f"Clockwork, as of {reminders.dated(clock.now())}:"]
        if live:
            out.append("Scheduled:\n" + "\n".join(reminders.line_for_model(v) for v in live))
        if done:
            out.append("Already said:\n" + "\n".join(reminders.line_for_model(v) for v in done))
        return "\n\n".join(out)

    async def _change_scheduled(self, args, emit):
        who = await self._clock_who()
        if self.timekeeper is None or who is None:
            return "Clockwork is not set up on this machine."
        action = str(args.get("action") or "")
        row = await asyncio.to_thread(reminders.one, who, args.get("id"))
        if row is None:
            return f"There is nothing scheduled with the id {args.get('id')}. Call upcoming."
        try:
            if action == "cancel":
                await self.timekeeper.drop(who, row.id)
                return f"Cancelled {row.id}: {reminders.title_of(row)}."
            if action in ("pause", "resume"):
                row = await self.timekeeper.change(
                    who, row.id, state="paused" if action == "pause" else "on")
            elif action == "change":
                row = await self.timekeeper.change(
                    who, row.id, what=args.get("what"), title=args.get("title"), at=args.get("at"),
                    in_minutes=args.get("in_minutes"), repeat=args.get("repeat"),
                    days=args.get("days"), asked=await self._words_that_asked(),
                    about_rouh=args["about_rouh"] if isinstance(args.get("about_rouh"), bool) else None)
            else:
                return "action is change, pause, resume or cancel."
        except ValueError as exc:
            return f"Not changed: {exc}"
        v = reminders.view(row)
        if not reminders.unattended():
            thing = "your reminder" if row.kind == "remind" else "the scheduled work"
            await emit({"type": "clock_shown", "view": "reminders", "id": row.id,
                        "what": f"Rouh changed {thing} \u201c" + v["title"] + "\u201d in Clockwork."})
        if v["state"] == "paused":
            return f"Paused {row.id}: {v['title']}. Nothing is said until it is resumed."
        rep = "" if v["repeat"] == "once" else f", then {_lower_first(v['repeats'])}"
        return f"{row.id} is now: {v['title']}, {v['dated']}{rep}."


def _lower_first(text: str) -> str:
    """"Every Monday at 09:00" in the middle of a sentence: "every Monday at 09:00"."""
    return text[:1].lower() + text[1:] if text else text
