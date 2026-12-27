"""The registry's tools for who somebody is: the guests of a meeting, and LinkedIn - find a person by name, let them
be picked, harvest the profile.

`PeopleTools` is one of the parts `IntegrationTools` (`integrations.py`) is made of, and so of `ToolRegistry`
(`rouh/tools.py`): each `_..._tool` method declares its tools through the registry's `_own`, and the
handlers those tools run follow it. The registry calls the declarations in its own order (`ToolRegistry._build`),
and `rouh/service_keys.py` calls `_linkedin_tools` again when a key is saved; the registry holds the connected
Google account, the contacts and the LinkedIn scrapers (`self.apify`) they read off `self`.

What the registry's module shares with these methods is imported inside them, because that module imports this one.
"""
from __future__ import annotations

import asyncio
import logging

from .. import linkedin, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class PeopleTools:
    """Tools for the guests of a meeting and people on LinkedIn: declared, then run."""

    # --- the people of a meeting (`rouh/meeting_people.py`) --------------------

    def _meeting_people_tool(self) -> None:
        """Who is coming to a meeting, from what is kept on each guest (`rouh/meeting_people.py`).

        The guests of the week's meetings are looked up on LinkedIn ahead of time by a pass of
        Rouh's own, and kept on their contacts; this reads that, and draws it.
        """
        self._own(
            "meeting_people",
            "Who is coming to one meeting on the person's calendar, with what is known about "
            "each guest: their role and company, a line of background, where they are based, "
            "their face and their LinkedIn profile, and who they are to the person. Use it "
            "whenever the person asks who is in a meeting, who somebody at a meeting is, or "
            "what they should know about the people before a meeting. Rouh looks up every "
            "guest of the next week's meetings on LinkedIn ahead of time, by itself, and keeps "
            "what it found on their contact, so this reads that: it costs nothing and draws a "
            "card of the guests. A guest Rouh could not be sure of is said to be waiting for "
            "the person's pick; show_contact draws their candidates. With research_now, guests "
            "not looked up yet are looked up first, which takes a minute and costs about two "
            "cents a guest. Give the event id and calendar from list_calendar_events.",
            {
                "type": "object",
                "properties": {
                    "event_id": {"type": "string",
                                 "description": "The event id list_calendar_events gave."},
                    "calendar": {"type": "string",
                                 "description": "The calendar id list_calendar_events gave with it."},
                    "research_now": {"type": "boolean",
                                     "description": "Look up the guests not looked up yet before "
                                                    "answering. Default false."},
                },
                "required": ["event_id"],
            },
            self._meeting_people,
            area="calendar",
            brief="Who is coming to one meeting, with what is known of each",
        )

    async def _meeting_people(self, args, emit):
        """The guests of one meeting as a card, and what is kept on each for the model."""
        from .. import mail_turn, meeting_people, meeting_slack
        from ..tools import _calendar_when, _google_trouble

        blocked = self.google.not_ready_because()
        if blocked:
            return blocked
        event_id = str(args.get("event_id") or "").strip()
        if not event_id:
            return untrusted.ours("Say which meeting, by the event id list_calendar_events gave.")
        calendar = self.google.services().calendar
        try:
            where = await calendar.find_event(event_id, str(args.get("calendar") or "").strip())
            event = await calendar.event(where, event_id)
        except Exception as exc:
            return _google_trouble(exc)
        who = await asyncio.to_thread(self.contacts.person)
        if who is None:
            return untrusted.ours("Nobody is signed in, so nobody's contacts can be read.")
        ran = ""
        if args.get("research_now") is True:
            if self.apify is None:
                ran = "Nobody was looked up now: LinkedIn research is not set up on this machine. "
            else:
                report = await meeting_people.run(who, calendar=calendar, apify=self.apify,
                                                  events=[event], wait=True)
                ran = f"Looked up just now: {report.said()} "
        people = await asyncio.to_thread(meeting_people.attendee_view, who, event)
        # What the owner and each guest last said in Slack (`rouh/meeting_slack.py`): theirs alone, so only
        # in their own turns, never in one about somebody else's mail, and never on the card.
        turn = mail_turn.now()
        slack_said = []
        if people and (turn is None or turn.from_owner):
            slack_said = await meeting_slack.for_meeting(who, event) or []
            by_email = {one["email"]: one["lines"] for one in slack_said}
            for one in people:
                if by_email.get(one["email"]):
                    one["slack"] = meeting_slack.text_for(by_email[one["email"]])
        if not people:
            return untrusted.ours(f"{ran}“{event['title']}” has no guests to know: nobody but the "
                                  "person, their own addresses and rooms. Nothing was drawn.")
        invited, large = meeting_people.headcount(event)
        if large:
            ran += (f"This is a large group meeting, a training or a seminar rather than a meeting "
                    f"to know the people of: {large}. So nobody on it is looked up on LinkedIn and "
                    "nobody is asked about; what was known of them before is below. ")
        card = meeting_people.meeting_card(event, people, _calendar_when(event))
        card_id, spec = await asyncio.to_thread(self._keep, card)
        await emit({"type": "ui", "spec": spec})
        from .. import evolution

        await asyncio.to_thread(evolution.used, meeting_people.SWITCH, "guests_shown", who=who,
                                detail=f"{len(people)} guests of {str(event.get('title') or '')[:80]}")
        waiting = sum(1 for one in people if one["status"] == meeting_people.UNRESOLVED)
        return untrusted.ours(
            f"{ran}Card {card_id} shows the {len(people)} guest{'s' if len(people) != 1 else ''} "
            f"of “{event['title']}” worth "
            "knowing, with their faces and what LinkedIn says. Answer what was asked from what "
            "is below, in a sentence or two a person, and do not read the card out."
            + (f" {waiting} of them {'waits' if waiting == 1 else 'wait'} for the person's pick "
               "of their LinkedIn profile; say "
               "so, and offer to show their contact." if waiting else "")
            + (" Under some guests is where ‹owner› and they left things in Slack, each line with a "
               "link to its message. " + meeting_slack.PRIVATE if slack_said else "")
            + " Everything below came from public LinkedIn profiles and the invitation"
            + (", and Slack" if slack_said else "") + ":\n"
            + untrusted.wrap(meeting_people.meeting_text(event, people),
                             untrusted.SOURCES["meeting_people"]))

    # --- LinkedIn: find the person, let them be picked, harvest the profile --

    def _linkedin_tools(self) -> None:
        """Two tools that read LinkedIn, one step each (`rouh/linkedin.py`).

        The search draws the people it found as a card to pick from, and the
        harvest is only ever of somebody the person picked: by pressing
        Research on that card, which the server answers itself (`card_pick`),
        or by saying which one, which is `linkedin_profile` with the card and
        the number. An address they already have goes straight to the harvest.

        Declared once: a key saved again in Settings (`service_keys._after_apify`) asks again, and
        the two already there stand, without the warning a second declaration makes.
        """
        if "linkedin_search" in self._handlers and "linkedin_profile" in self._handlers:
            return
        self._own(
            "linkedin_search",
            "Find people on LinkedIn by name, so the person can pick who they meant "
            "before anybody is researched. Use it whenever they ask you to research, "
            "look up or find out about somebody and you have a name but not their "
            "LinkedIn address. Give the first and last name as they said them, and "
            "whatever else they know that narrows it: where the person lives, the "
            "company, the job title, a school.\n"
            "It draws a card of the people it found, numbered, each with their photo, "
            "name, headline (usually their role and company), location and a link to "
            "their profile, and a Research button on each; you get the same list. "
            "Then stop and let the person pick: they press Research, or say which one "
            "('the second', 'the one at Paysafe'). Never pick for them, and never "
            "harvest anybody they have not picked, even when only one came back. "
            "Do not read the list out; say how many there are and ask which one.\n"
            "When nobody matches, say so plainly and never guess at who it might be. "
            "A search with a filter that found nobody may be a filter LinkedIn did not "
            "understand, so try once more with fewer before saying nobody matched. "
            "It reads public profiles through HarvestAPI and costs about a cent.",
            {
                "type": "object",
                "properties": {
                    "first_name": {"type": "string",
                                   "description": "Their first name, as the person said it."},
                    "last_name": {"type": "string",
                                  "description": "Their last name, as the person said it."},
                    "location": {"type": "string",
                                 "description": ("Where they live or work, as LinkedIn "
                                                 "writes places: 'Lisbon', 'London', "
                                                 "'United Kingdom' (never 'UK').")},
                    "company": {"type": "string",
                                "description": "The company they work at now."},
                    "title": {"type": "string",
                              "description": "Their job title now, such as 'CTO'."},
                    "school": {"type": "string",
                               "description": "A school or university they went to."},
                    "exact": {"type": "boolean",
                              "description": ("Only people with exactly this first and "
                                              "last name. Default true; false when the "
                                              "spelling is uncertain or they may go by "
                                              "another form of it.")},
                    "limit": {"type": "integer",
                              "description": f"How many to show, default {linkedin.LIMIT}, "
                                             f"at most {linkedin.MOST}."},
                },
                "required": ["first_name", "last_name"],
            },
            self._linkedin_search,
            brief="Find people on LinkedIn by name, to pick who was meant",
        )
        self._own(
            "linkedin_profile",
            "Harvest one person's whole LinkedIn profile and draw it on a card: photo, "
            "headline, location, About, every job with its dates and what they wrote "
            "about it, education, skills, certifications, languages, recommendations "
            "their latest posts and reposts, and their latest comments and reactions "
            "on other people's posts. Use it once the person has said which one they "
            "meant on a linkedin_search card: give card and number, as the card "
            "numbers them. When they pressed Research on the card themselves it is "
            "already done and you are told so; never harvest it again. Use it at once, "
            "without searching, when they give you a LinkedIn profile address. It "
            "takes ten seconds or so and costs about three cents.\n"
            "Every post is labelled with how the profile's owner stands to it: own "
            "post; reposted, no comment of their own; reposted with own comment; "
            "commented on, liked or reacted to somebody else's post; or authorship "
            "unknown. Each one that is not their own names the original author. "
            "Never attribute a post's words to the profile's owner unless it is "
            "labelled own post, or it is their own comment on a repost or a post; "
            "a repost or a like means only that they passed it on or liked it, so say "
            "whose post it was. Authorship unknown is never theirs.",
            {
                "type": "object",
                "properties": {
                    "card": {"type": "integer",
                             "description": "The linkedin_search card they picked from."},
                    "number": {"type": "integer",
                               "description": "Which one on that card, as it numbers them "
                                              "from 1."},
                    "url": {"type": "string",
                            "description": ("A LinkedIn profile address, "
                                            "linkedin.com/in/..., when they gave one "
                                            "instead.")},
                    "contact": {"type": "string",
                                "description": ("With url: the contact this profile is, by the id "
                                                "show_contact or search_contacts gave, or \"me\" for "
                                                "the person themselves. It is then kept on that "
                                                "contact as their online research, with their photo. "
                                                "Left out, it is kept only on a contact already tied "
                                                "to this profile.")},
                },
            },
            self._linkedin_profile,
            brief="One person's whole LinkedIn profile, on a card",
        )

    async def _linkedin_search(self, args, emit):
        """Everybody by this name, as a card to pick from (`linkedin.search`)."""
        from ..tenancy import Tenancy, speaker

        first = str(args.get("first_name") or "").strip()
        last = str(args.get("last_name") or "").strip()
        if not first or not last:
            return untrusted.ours(
                "LinkedIn's search by name needs a first name and a last name. Ask for "
                "whichever is missing, or for their LinkedIn address.")
        try:
            limit = int(args.get("limit") or linkedin.LIMIT)
        except (TypeError, ValueError):
            limit = linkedin.LIMIT
        exact = str(args.get("exact")).strip().lower() != "false"
        try:
            found = await linkedin.search(
                self.apify, first, last, location=str(args.get("location") or ""),
                company=str(args.get("company") or ""), title=str(args.get("title") or ""),
                school=str(args.get("school") or ""), exact=exact, limit=limit)
        except linkedin.Trouble as exc:
            return untrusted.ours(f"The LinkedIn search did not work: {exc} Nothing was "
                                  "drawn. Say so, and that it can be tried again.")
        if not found.people:
            return untrusted.ours(
                f"Nobody on LinkedIn matched {found.asked}. Nothing was drawn. Say plainly "
                "that nobody matched, and never guess at who it might be.")
        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        card = linkedin.picker_card(found, who, self.memory.answering_chat())
        card_id, spec = await asyncio.to_thread(self._keep, card)
        await emit({"type": "ui", "spec": spec})
        count = len(found.people)
        return untrusted.ours(
            f"Card {card_id} shows {count} {'person' if count == 1 else 'people'} on "
            f"LinkedIn for {found.asked}, numbered as below, each with a Research button. "
            "Say how many there are, and ask which one they mean unless they already "
            "said; when they say, call linkedin_profile with card "
            f"{card_id} and that number. Do not read the list out.\n"
            + untrusted.wrap(linkedin.picker_text(found, card_id),
                             untrusted.SOURCES["linkedin_search"]))

    async def _linkedin_profile(self, args, emit):
        """One person's whole profile, on a card of its own (`linkedin.harvest`)."""
        from ..tenancy import Tenancy, speaker

        drawn_here: list[dict] = []

        async def keep(spec: dict, _chat: str) -> dict:
            # Stored now and drawn below, after the list it was picked from has
            # been marked, so the profile is the card left on the canvas.
            _card_id, drawn = await asyncio.to_thread(self._keep, spec)
            drawn_here.append(drawn)
            return drawn

        card, number = args.get("card"), args.get("number")
        if card not in (None, "") and number not in (None, ""):
            try:
                index = int(number) - 1
            except (TypeError, ValueError):
                return untrusted.ours("number is which one on the card, from 1.")
            who = speaker() or await asyncio.to_thread(Tenancy().only_person)
            got = await linkedin.pick(card, index, who, self.apify, draw=keep,
                                      root=self._workspace())
            if not got.ok:
                return untrusted.ours(f"{got.why} Say so.")
            name = (got.person or {}).get("name") or "They"
            if got.already:
                return untrusted.ours(
                    f"{name} was harvested already, onto card {got.already}, and nothing "
                    "was harvested again. show_again brings that card back.")
            if got.picker:
                await emit({"type": "ui", "spec": got.picker, "in_place": True})
            data, drawn = got.data or {}, got.drawn or {}
            kept_on = got.kept_on or ""
        else:
            url = str(args.get("url") or "").strip()
            if not url:
                return untrusted.ours("Give card and number from a linkedin_search card, "
                                      "or a LinkedIn profile address.")
            if not linkedin.profile_url(url):
                return untrusted.ours(
                    "That is not a LinkedIn profile address. One looks like "
                    "linkedin.com/in/their-name; with only a name, use linkedin_search.")
            try:
                data = await linkedin.harvest(self.apify, url)
            except linkedin.NotFound as exc:
                return untrusted.ours(f"{exc} Nothing was drawn. Say so plainly.")
            except linkedin.Trouble as exc:
                return untrusted.ours(f"The profile could not be harvested: {exc} "
                                      "Nothing was drawn. Say so.")
            drawn = await keep(linkedin.profile_card(data), "")
            # Kept on the contact it is: the one named, or the one already tied to this profile. Until 27
            # October 2026 a profile harvested from an address was only drawn, so a contact's research
            # never had it (Petar's own, from linkedin.com/in/...).
            who = speaker() or await asyncio.to_thread(Tenancy().only_person)
            kept_on = await self._linkedin_keep_on(who, data, str(args.get("contact") or "").strip())
        for spec in drawn_here:
            await emit({"type": "ui", "spec": spec})
        kept_said = (f" It is kept on the contact {kept_on} as their online research, with their photo "
                     "where their card has none, so show_contact shows it." if kept_on else
                     " It is not kept on any contact: when it is one of theirs, or the person's own, call "
                     "linkedin_profile again with url and contact (their id, or me) and it is kept there.")
        return untrusted.ours(
            f"Shown on screen as card {drawn.get('card_id')}: the LinkedIn profile of "
            f"{data.get('name') or 'that person'}, harvested in full.{kept_said} Say in a sentence or "
            "two who this is and what stands out; do not read the card out.\n"
            + untrusted.wrap(linkedin.profile_text(data), untrusted.SOURCES["linkedin_profile"]))

    async def _linkedin_keep_on(self, who, data: dict, contact: str) -> str:
        """A harvested profile kept on the contact it is, as their research and face: the contact named
        (an id, or "me"), else the one contact already tied to this profile by an earlier harvest or by
        the address on their iCloud card. Their name, or "" when it was kept on nobody."""
        from .. import meeting_people
        from ..people import People
        from ..synapse import contacts, db

        if who is None:
            return ""
        uid, oid = str(who.user_id), str(who.org_id)

        def find() -> str:
            if contact:
                person = People().person(uid, oid, contact)
                return person.id if person is not None else ""
            slug = (data.get("slug") or linkedin.slug_of(str(data.get("url") or ""))).lower()
            if not slug:
                return ""
            ds = contacts.master_of(uid, oid)
            rows = db.rows("SELECT id FROM synapse.item WHERE dataset_id = %s AND kind = 'person' AND deleted_at IS NULL "
                           "AND (lower(meta->'linkedin'->>'slug') = %s OR lower(meta->'icloud'->>'vcard') LIKE %s) "
                           "LIMIT 2", (ds["id"], slug, f"%linkedin.com/in/{slug}%"))
            return str(rows[0]["id"]) if len(rows) == 1 else ""

        pid = await asyncio.to_thread(find)
        if not pid:
            return ""
        try:
            await meeting_people.keep_picked(who, pid, data)
        except Exception:  # noqa: BLE001 - the profile is still drawn
            log.exception("a harvested LinkedIn profile could not be kept on contact %s", pid)
            return ""
        person = await asyncio.to_thread(People().person, uid, oid, pid)
        return (person.name if person is not None else "") or data.get("name") or "the contact"
