"""**meeting**, **contact_picks** and **after_meeting**: the people of a meeting, and its work.

The guests Rouh could not be sure of on LinkedIn (`rouh/meeting_people.py`), the same of the
contacts added from meetings, asked about once for them all (`rouh/meeting_contacts.py`), and
the work a meeting the person just had calls for (`rouh/meeting_next.py`).
"""
from __future__ import annotations

import re

from .. import decisions
from ..decisions import Applied, Ask, Settled
from .base import Source, _owner, hooks, log
from ..wording import w as _w


class MeetingSource(Source):
    """Guests of a meeting within a day whom Rouh could not be sure of on LinkedIn
    (`rouh/meeting_people.py`).

    Petar, 7 October 2026: every guest of a meeting is looked up ahead of time, and a guest who
    is not surely one person is never harvested. Each such guest waits on their own contact card
    for his pick; only once the meeting is within `meeting_people.ASK_WITHIN` is he asked here,
    and then once for the whole meeting, never once a guest. The profile he picks is harvested
    and kept on that contact.

    Petar, 9 October 2026: "I should have the buttons to pick which of the two. Second I should
    be able to expand them and see the rest of the information you have on them." So every
    candidate is an answer of its own ("Dirk 1"), its short line under it and the rest of what
    is kept on it folded below (`decisions.more_of`); a press keeps that one, and the question
    stays open for any other guest still waiting. An answer in his own words is read for a name
    and a number first, and whatever that cannot read is read by a model against the candidates
    (`meeting_people.read_with_model`); words that fit more than one are asked about again,
    never failed.
    """

    kind = "meeting"
    label = "Meeting guests"
    tag = "Meeting"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.keep_back("Which LinkedIn profile is a guest's is Rouh's own preparation "
                              "for a meeting; nothing ‹he› asked for stops without it.",
                              "The guest stays unresolved on their contact card.")
    can_dismiss = True
    #: An option that picks a candidate: "<number>@<person id>".
    PICK = re.compile(r"^(\d{1,2})@(.+)$")

    @staticmethod
    def _summary(c: dict) -> str:
        return " - ".join(v for v in (c.get("name"), c.get("headline"), c.get("location")) if v)

    @classmethod
    def _choices(cls, waiting: list[dict]) -> tuple[list[dict], list[dict]]:
        """The answers for the guests whose candidates all fit on the card, nearest first, with
        None of them last; and the guests left for after (asked once these are answered)."""
        from .. import meeting_people

        room = decisions.OPTIONS_MOST - 1
        firsts = [(w["name"] or "").split()[0] if (w["name"] or "").split() else "" for w in waiting]
        options, later = [], []
        for w, first in zip(waiting, firsts):
            found = w["linkedin"].get("candidates") or []
            if later or (options and len(found) > room - len(options)):
                later.append(w)
                continue
            # A first name two guests share would make two answers called the same.
            called = first if first and firsts.count(first) == 1 else (w["name"] or w["email"])
            for n, c in enumerate(found[:room - len(options)], 1):
                facts = [[k, c[f]] for k, f in (("Name on LinkedIn", "name"), ("Headline", "headline"),
                                                 ("Where", "location"), ("Profile", "url"))
                         if c.get(f)]
                facts.append(["Listed", f"Number {n} of the {len(found)} profiles LinkedIn found for {w['name']}"
                              if len(found) > 1 else f"The only profile LinkedIn found for {w['name']}"])
                options.append({"id": f"{n}@{w['pid']}"[:40], "label": f"{called} {n}",
                                "detail": cls._summary(c),
                                "more": {"facts": facts, "photo": c.get("photo") or "",
                                         "href": c.get("url") or "",
                                         "href_label": "Open the profile on LinkedIn"}})
        options.append({"id": "none", "label": "None of them",
                        "detail": "Leave them unresearched; Rouh will not ask about them again "
                                  f"for {meeting_people.AGAIN_DAYS} days."})
        return options, later

    def collect(self, who) -> list[Ask] | None:
        from .. import clock, meeting_people

        if not _owner(who):
            return []
        try:
            waiting = meeting_people.meetings_waiting(who)
        except Exception:
            log.exception("decisions: the meetings' guests could not be read")
            return None
        out = []
        for m in waiting:
            options, later = self._choices(m["waiting"])
            now = [w for w in m["waiting"] if w not in later]
            reasons = [f"{w['name']}: {w['linkedin'].get('why') or 'not sure which'}." for w in now]
            prepared = [{"label": f"{w['name']} ({w['email']}), to pick after this", "text": "\n".join(
                f"{n}. {self._summary(c)}" for n, c in enumerate(w["linkedin"].get("candidates") or [], 1))}
                for w in later]
            names = [w["name"] for w in now]
            whose = (names[0] + "'s" if len(names) == 1 else
                     ", ".join(n + "'s" for n in names[:-1]) + " and " + names[-1] + "'s")
            when = clock.moment(m["start"])
            said_when = f"{when:%A} {when:%H:%M}" if when else ""
            after = (f" {len(later)} more at this meeting after these: "
                     + ", ".join(w["name"] for w in later) + "." if later else "")
            out.append(Ask(
                source_id=m["key"], key=decisions.key_of("meeting", m["key"]),
                title=f"Who is who at “{m['title']}”",
                question=(f"Which LinkedIn profile is {whose}? Pick it below, or say which in "
                          "your own words." if len(now) == 1 else
                          f"Which LinkedIn profiles are {whose}? Pick each one below, or say which "
                          "in your own words."),
                why=("Rouh could not tell, so nothing was kept for them yet. "
                     + " ".join(reasons) + after)[:1500],
                then=("The profile you pick is read from LinkedIn and kept on their contact as "
                      "their online research, with their photo if they have none. Nothing is "
                      "sent to anybody. Each one is also on their contact card, with a Research "
                      "button a candidate."),
                context=f"Meeting · {said_when}".strip(" ·"), project="", batch="meeting",
                options=options, allow_other=True, answer_type="choice", urgency="today",
                due_at=m["start"], prepared=prepared, risk="reversible",
                yes_does=("Reads the profile you pick from LinkedIn and keeps it on "
                          + (f"{names[0]}'s contact" if len(names) == 1 else "their contacts")
                          + ". Nothing is sent to anybody."),
                wait_cost=("Rouh's preparation for the meeting has nothing on "
                           + ("them" if len(names) > 1 else names[0] if names else "them")
                           + " until you pick; the question goes when the meeting begins.")))
        return out

    def settled(self, who, row) -> Settled | None:
        return Settled(decisions.WITHDRAWN,
                       result="Nobody at the meeting waits for a pick any more, or it has begun.")

    def _meeting(self, who, row) -> dict | None:
        from .. import meeting_people

        return next((m for m in meeting_people.meetings_waiting(who) if m["key"] == row.source_id),
                    None)

    def _pressed(self, meeting: dict, choice: str) -> list:
        """The guest and the number an answer's button picks, or [] when it is not one."""
        hit = self.PICK.match(choice or "")
        if not hit:
            return []
        n = int(hit.group(1))
        for w in meeting["waiting"]:
            if (f"{n}@{w['pid']}"[:40] == choice
                    and 1 <= n <= len(w["linkedin"].get("candidates") or [])):
                return [(w, n)]
        return []

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import linkedin, meeting_people

        answer = row.answer or {}
        choice = (answer.get("choice") or [""])[0]
        words = str(answer.get("text") or "").strip()
        meeting = await asyncio.to_thread(self._meeting, who, row)
        if meeting is None:
            return Applied(True, "Nobody at that meeting waits for a pick any more.")
        asks = ""
        if choice == "none" and not words:
            picks, nones = [], list(meeting["waiting"])
        elif self._pressed(meeting, choice):
            picks, nones = self._pressed(meeting, choice), []
        elif choice and not words:
            # A button from before the candidates changed: nothing it named is waiting now.
            return Applied(False, "That profile is not one of the candidates any more.", reopen=True)
        else:
            picks, nones, unread = meeting_people.answer_words(who, meeting, words)
            if unread or not (picks or nones):
                read = await meeting_people.read_with_model(who, meeting, words)
                if read is not None:
                    picks, nones, asks = read.picks, read.nones, read.ask
                elif not (picks or nones):
                    return Applied(False, f"Rouh could not tell which profile “{words}” means: "
                                          "press the one you mean.", reopen=True)
        cfg = hooks.cfg
        apify = linkedin.Apify(getattr(cfg, "apify_api_token", "") or "",
                               getattr(cfg, "apify_url", "") or linkedin.APIFY_URL)
        said, failed = [], False
        for w, n in picks:
            url = (w["linkedin"].get("candidates") or [])[n - 1].get("url") or ""
            if not apify.ready():
                said.append(f"{w['name']}: LinkedIn research is not set up on this machine")
                failed = True
                continue
            got = await meeting_people.harvest_pick(who, apify, w["pid"], url,
                                                    meeting=meeting.get("title") or "")
            if got.get("ok"):
                said.append(f"{w['name']}: kept profile {n}")
            else:
                said.append(f"{w['name']}: {got.get('why')}")
                failed = True
        for w in nones:
            await asyncio.to_thread(meeting_people.none_of_them, who, w["pid"])
            said.append(f"{w['name']}: none of them")
        done = "; ".join(said) + "." if said else ""
        if asks:
            # Words that fit more than one: asked back, and the question stays open.
            return Applied(not failed, f"{done} {asks}".strip(), reopen=True)
        if failed:
            return Applied(False, done)
        left = await asyncio.to_thread(self._meeting, who, row)
        if left is not None:
            names = ", ".join(w["name"] for w in left["waiting"])
            return Applied(True, f"{done} Still to pick: {names}.".strip(), reopen=True)
        return Applied(True, done)

    def dismiss(self, who, row) -> str:
        return "Dismissed. They stay waiting on their contact cards."


class ContactPicksSource(MeetingSource):
    """The contacts added from his meetings whom Rouh could not be sure of on LinkedIn, asked
    about once for them all (`rouh/meeting_contacts.py`).

    Petar, 22 October 2026, of the guests added to his contacts and looked up on LinkedIn: "Only
    if many contacts end up waiting for a pick, put one single decision for Petar listing them,
    not one per person." So each such contact waits on their own card for his pick, as a
    meeting's guest does, and once `meeting_contacts.MANY_WAITING` of them wait, one question
    lists them all, with their candidates as the meeting's question has them; it stays open
    while any of them still waits. Somebody a meeting within a day already asks about is left to
    that meeting's question. There is no None of them for everybody at once: his words say who
    is none of them ("Elena none").
    """

    kind = "contact_picks"
    label = "Contacts to pick on LinkedIn"
    tag = "Contacts"
    KEY = "contacts"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.let_through("‹Owner› asked on 22 October 2026 for one question listing the "
                                "contacts that wait for ‹his› pick of their LinkedIn profile, once "
                                "many of them do.")

    def _waiting(self, who) -> list[dict]:
        from .. import meeting_contacts, meeting_people

        asked = {w["pid"] for m in meeting_people.meetings_waiting(who) for w in m["waiting"]}
        return [w for w in meeting_contacts.waiting_for_pick(who) if w["pid"] not in asked]

    def _meeting(self, who, row) -> dict | None:
        waiting = self._waiting(who)
        return {"key": self.KEY, "title": "", "start": 0, "waiting": waiting} if waiting else None

    def collect(self, who) -> list[Ask] | None:
        from .. import meeting_contacts

        if not _owner(who):
            return []
        try:
            waiting = self._waiting(who)
        except Exception:
            log.exception("decisions: the contacts waiting for a LinkedIn pick could not be read")
            return None
        if not waiting:
            return []
        from ..models import Decision

        # Once asked, it is asked until nobody waits, however few are left.
        open_now = Decision.objects.filter(user_id=str(who.user_id), org_id=str(who.org_id or ""),
                                           source=self.kind, source_id=self.KEY,
                                           status__in=decisions.WAITING).exists()
        if len(waiting) < meeting_contacts.MANY_WAITING and not open_now:
            return []
        options, later = self._choices(waiting)
        options = [o for o in options if o["id"] != "none"]
        now = [w for w in waiting if w not in later]
        prepared = [{"label": f"{w['name']} ({w['email']}), to pick after these", "text": "\n".join(
            f"{n}. {self._summary(c)}" for n, c in enumerate(w["linkedin"].get("candidates") or [], 1))}
            for w in later]
        names = ", ".join(w["name"] for w in waiting)
        n = len(waiting)
        return [Ask(
            source_id=self.KEY, key=decisions.key_of(self.kind, self.KEY),
            title=f"Which LinkedIn profile is theirs: {n} contact{'s' if n != 1 else ''} from your meetings",
            question=("Which LinkedIn profile is each of them? Pick below, or say which in your own "
                      "words, such as “Sam 2, Elena none”."),
            why=(f"Rouh could not be sure of {n} of the people it added from your meetings: {names}. "
                 + " ".join(f"{w['name']}: {w['linkedin'].get('why') or 'not sure which'}." for w in now))[:1500],
            then=("The profile you pick is read from LinkedIn and kept on their contact as their "
                  "online research, with their photo if they have none. Nothing is sent to anybody "
                  "and nothing is written to iCloud."),
            context="Contacts from your meetings", project="", batch="contacts",
            options=options, allow_other=True, answer_type="choice", urgency="whenever",
            prepared=prepared, risk="reversible",
            yes_does="Reads the profile you pick from LinkedIn and keeps it on their contact in Rouh. "
                     "Nothing is sent to anybody.",
            wait_cost="Nothing waits on it: they stay unresearched, each with the candidates on their "
                      "contact card.")]

    def settled(self, who, row) -> Settled | None:
        return Settled(decisions.WITHDRAWN, result="No contact waits for a pick any more.")


class AfterMeetingSource(Source):
    """The work a meeting he just had calls for, which Rouh can start (`rouh/meeting_next.py`).

    Night 6 of the nightly feature run, 9 October 2026 (task 94, I-073): once a meeting's notes
    reach his memory from the meeting library, one model call says which work it calls for
    that Rouh can do by itself, at most three pieces, each with why. One question for the
    meeting holds them as its items: Start all, Not needed, or each on its own. Start begins a
    run of his assistant briefed with the meeting's notes, filed in the task named; nothing is
    sent to anybody. Behind the switch `meeting_next`: off, nothing is asked.
    """

    kind = "after_meeting"
    label = "After meetings"
    tag = "After a meeting"

    def gate(self, who, ask):
        from .. import decision_gate as gate

        return gate.keep_back("Work Rouh could start after a meeting is a suggestion, not work "
                              "‹he› asked for that stopped.",
                              "Nothing is started.")
    can_dismiss = True

    def _waiting(self, who) -> list[tuple[str, dict, list[dict]]] | None:
        from .. import meeting_next

        if not _owner(who):
            return []
        try:
            if not meeting_next.on(who):
                return []
            said = meeting_next.answered(who)
            out = []
            for mid, one in meeting_next.made(who).items():
                waiting = [w for w in one.get("work") or [] if w.get("id") not in (said.get(mid) or {})]
                if waiting:
                    out.append((mid, one, waiting))
            return out
        except Exception:
            log.exception("decisions: the work after meetings could not be read")
            return None

    @staticmethod
    def _item(work: dict) -> dict:
        task = (f"{_w("In task ")}{work['task']}, {work['task_title']}." if work.get("task")
                else _w("In a new task of its own."))
        day = datetime_at(work["by"]) if work.get("by") else None
        by = f" Needed by {_day_words(day)}." if day else ""
        return {"id": work["id"], "label": work["do"],
                "detail": f"{task}{by} What the run is told: {work['brief']}"[:1200],
                "why": work.get("why") or ""}

    def collect(self, who) -> list[Ask] | None:
        from .. import clock

        waiting = self._waiting(who)
        if waiting is None:
            return None
        out = []
        for mid, one, work in waiting:
            n = len(work)
            title = one.get("title") or "the meeting"
            when = clock.moment(one.get("end") or 0)
            said_when = f"{when:%A %-d %B, %H:%M}" if when else ""
            soonest = min((w["by"] for w in work if w.get("by")), default="")
            out.append(Ask(
                source_id=mid, key=decisions.key_of("after_meeting", mid, one.get("version"),
                                                    *[w["id"] + w["do"] for w in one.get("work") or []]),
                title=f"After “{title}”: {n} piece{'s' if n != 1 else ''} of work Rouh can start",
                question=(f"Rouh read the notes of “{title}”. Should it start "
                          + ("this?" if n == 1 else "these? Start all, or decide each one.")),
                why=(work[0].get("why") or "" if n == 1 else
                     "Read from the meeting's notes, which Mutations already shows you; each piece "
                     "of work below says why the meeting calls for it.")[:1500],
                then=("Start begins a run of your assistant, already briefed with the meeting's notes, "
                      f"{_w("that writes what it makes into the task named; it comes back to that task's chat. ")}"
                      "Nothing is sent to anybody: anything for somebody else is a draft for you. "
                      "Not needed drops it."),
                link=(f"/synapse/{one['dataset']}/item/{mid}" if one.get("dataset") else ""),
                context=f"Meeting · {said_when}".strip(" ·"), project="", batch="after_meeting",
                options=[{"id": "start", "label": f"Start all {n}" if n > 1 else "Start it",
                          "each": "Start",
                          "detail": "Start a run for each, briefed with the meeting's notes."
                          if n > 1 else "Start a run for it, briefed with the meeting's notes."},
                         {"id": "skip", "label": "Not needed", "each": "Not needed",
                          "detail": "Drop it; nothing is started." if n == 1
                          else "Drop them all; nothing is started."}],
                allow_other=False, answer_type="choice", urgency="today", risk="reversible",
                due_at=(datetime_at(soonest) if soonest else None),
                items=[self._item(w) for w in work] if n > 1 else [],
                prepared=([{"label": work[0]["do"], "text": self._item(work[0])["detail"]}]
                          if n == 1 else []),
                asked_at=one.get("at"),
                history=[{"at": one.get("at") or 0, "kind": "raised",
                          "detail": f"Read from the meeting's notes by {one.get('model') or 'the model'}."}],
                yes_does=(f"Starts {'a run' if n == 1 else f'{n} runs'} of your assistant, briefed "
                          "with the meeting's notes: "
                          + "; ".join(str(w.get("do") or "").rstrip(".") for w in work[:3])
                          + ". Nothing is sent to anybody."),
                wait_cost="Nothing starts until you answer."))
        return out

    def settled(self, who, row) -> Settled | None:
        from .. import meeting_next

        try:
            if not meeting_next.on(who):
                return Settled(decisions.WITHDRAWN, result="Its switch, meeting_next, is off.")
            one = meeting_next.made(who).get(str(row.source_id))
            said = meeting_next.answered(who).get(str(row.source_id)) or {}
        except Exception:
            return None
        if one is None:
            return Settled(decisions.WITHDRAWN, result="The meeting is no longer read.")
        if all(w.get("id") in said for w in one.get("work") or []):
            started = sum(1 for v in said.values() if v.get("said") == "start")
            return Settled(decisions.APPLIED, said="Every piece decided",
                           result=f"Every piece of work decided: {started} started.")
        return Settled(decisions.WITHDRAWN, result="It asks this again with what is left.")

    async def apply(self, who, row, channel: str) -> Applied:
        import asyncio

        from .. import meeting_next

        answer = row.answer or {}
        each = dict(answer.get("items") or {})
        work = await asyncio.to_thread(meeting_next.left, who, row.source_id)
        if not each:
            choice = (answer.get("choice") or [""])[0]
            each = {w["id"]: choice for w in work}
        if not each or any(v not in ("start", "skip") for v in each.values()):
            return Applied(False, "Start, or Not needed.")
        by_id = {w["id"]: w for w in work}
        started, skipped, failed, gone = [], 0, [], 0
        for item, verdict in each.items():
            w = by_id.get(item)
            if w is None:
                gone += 1
                continue
            if verdict == "skip":
                await asyncio.to_thread(meeting_next.mark, who, row.source_id, item, "skip")
                skipped += 1
                continue
            got = await meeting_next.start(who, row.source_id, w)
            if got.get("ok"):
                await asyncio.to_thread(meeting_next.mark, who, row.source_id, item, "start",
                                        run=got.get("run") or "")
                started.append(f"“{w['do']}”" + (f" (run {got['run']})" if got.get("run") else ""))
            else:
                failed.append(f"“{w['do']}”: {got.get('why')}")
        said = []
        if started:
            said.append("Started " + ", ".join(started))
        if skipped:
            said.append(f"{skipped} not needed")
        if gone:
            said.append(f"{gone} already decided")
        if failed:
            said.append("could not start " + "; ".join(failed))
        result = ("; ".join(said) or "Nothing was done") + "."
        rest = await asyncio.to_thread(meeting_next.left, who, row.source_id)
        return Applied(not failed, result, reopen=bool(rest))

    def dismiss(self, who, row) -> str:
        from .. import meeting_next

        for w in meeting_next.left(who, row.source_id):
            meeting_next.mark(who, row.source_id, w["id"], "skip", why="dismissed")
        return "Dismissed: nothing from that meeting is started."


def _day_words(at: float) -> str:
    from .. import clock

    when = clock.moment(at)
    return f"{when:%A} {when.day} {when:%B}" if when else ""


def datetime_at(day: str) -> float | None:
    """The end of a day (YYYY-MM-DD) on the person's clock, as a moment."""
    from datetime import datetime

    from .. import clock

    try:
        got = datetime.strptime(day, "%Y-%m-%d").replace(hour=23, minute=59)
    except ValueError:
        return None
    return got.replace(tzinfo=clock.zone()).timestamp()
