"""The registry's tools for a trusted contact's case: what the case found, the tasks they were granted, read or
shared with them, and what their own grants let Rouh make for them.

`GrantedTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: the handlers of `case_report`,
`read_capability`, `read_granted_tasks`, `share_granted_page`, `shared_page_comments`, the Slack case's finding tool, `clockwork_for_contact`,
`remember_for_contact` and `shared_task`, which are declared in `ToolRegistry._build`. `_grants_for` and
`_granted_turn` say what the contact behind a turn may reach, or why not, and `_case_said` keeps what was done on the
case's history; the calendar's tools (`google_calendar.py`) use it too. The registry holds the settings and the
Clockwork desk (`self.timekeeper`) they read off `self`.
"""
from __future__ import annotations

import asyncio
import json
import logging

from .. import clock, mail_turn, reminders, untrusted

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")

#: The most of one file `read_granted_tasks` hands back.
GRANTED_READ_CHARS = 20000


class GrantedTools:
    """Tools a trusted contact's case may use: the handlers and what they check first."""

    async def _case_report(self, args, emit):
        """What a case's turn found, handed to `mail_cases`.

        Written to the case's row the moment it is called, so it counts
        whether or not anybody is still waiting for the turn to end.
        """
        turn = mail_turn.now()
        if turn is None or not turn.mode or turn.on_outcome is None:
            return untrusted.ours("case_report is only for a turn about an email's case.")
        try:
            said = await asyncio.to_thread(turn.on_outcome, dict(args or {}))
        except Exception as exc:  # noqa: BLE001 - said to the model, which can try again
            log.exception("case_report for case %s stumbled", turn.case_id)
            return untrusted.ours(f"That report could not be kept ({type(exc).__name__}). "
                                  "Call case_report again.")
        return untrusted.ours(said)

    def _grants_for(self, turn):
        """What the contact behind this case's turn may reach, or a refusal."""
        from .. import objects, trusted as trust

        if turn is None or not turn.mode or not turn.trusted_id:
            return None, "That is only for a turn about a trusted contact's email."
        contact = trust.TrustStore().get(turn.user_id, turn.org_id, turn.trusted_id)
        if contact is None or not contact.trusted:
            return None, "They are no longer a trusted contact, so nothing is reachable."
        from .. import slack

        if slack.on_slack(turn.message_id):
            # On Slack, only what everybody reading the answer may read too (`slack_team`).
            from .. import mail_cases, slack_team
            from ..tenancy import Identity

            case = mail_cases.CaseStore().get(turn.user_id, turn.org_id, turn.case_id)
            if case is not None:
                contact = slack_team.narrowed(Identity(user_id=turn.user_id, org_id=turn.org_id),
                                              case, contact)
        store = objects.shared_store(even_when_off=True)
        root = getattr(self.cfg, "assistant_repo", "") or ""
        if store is None or not root:
            return None, "The workspace is not open on this machine."
        from .. import mail_cases

        # The case's own task is readable in its turns whatever the levels
        # (card 1315); sharing still reaches only what the levels do.
        from ..tenancy import Identity

        return trust.Grants(store, root, contact, case_tasks=mail_cases.own_paths_of(
            turn.user_id, turn.org_id, turn.case_id),
            owner=Identity(user_id=turn.user_id, org_id=turn.org_id)), ""

    def _read_capability(self, args, emit):
        """A capability's contract and its tools as the code has them, for a case's reading."""
        import inspect

        from .. import capabilities

        found = capabilities.catalogue()
        cap = found.get(str(args.get("capability") or ""))
        if cap is None:
            return untrusted.ours("There is no such capability. They are: "
                                  + ", ".join(sorted(found.caps)) + ".")
        tools = []
        for name in cap.tools():
            spec = next((d for d in self._defs if d.get("name") == name), None)
            handler = self._handlers.get(name)
            tools.append({"tool": name,
                          "bindings": [b.as_dict() for b in cap.bindings if b.tool == name],
                          "description": (spec or {}).get("description", ""),
                          "input_schema": (spec or {}).get("input_schema", {}),
                          "documentation": (inspect.getdoc(handler) or "")[:3000]
                          if handler is not None else ""})
        body = {**cap.as_dict(), "contract_hash": capabilities.contract_hash(
            capabilities.contract(cap)), "tools": tools}
        return untrusted.ours(json.dumps(body, ensure_ascii=False, indent=1)[:20000])

    async def _read_granted_tasks(self, args, emit):
        from ..tenancy import Identity

        turn = mail_turn.now()
        grants, why = await asyncio.to_thread(self._grants_for, turn)
        if grants is None:
            return untrusted.ours(why)
        return untrusted.ours(await asyncio.to_thread(
            _granted_read, grants, args, Identity(user_id=turn.user_id, org_id=turn.org_id)))

    async def _shared_page_comments(self, args, emit):
        """The comments on the pages shared with this contact (`rouh/shared_comments.py`)."""
        from .. import shared_comments
        from ..tenancy import Identity

        turn = mail_turn.now()

        def look() -> str:
            grants, why = self._grants_for(turn)
            if grants is None:
                return why
            if getattr(grants.contact, "within", None) is not None:
                return shared_comments.OTHERS_READ
            reach = shared_comments.reach_of(Identity(user_id=turn.user_id, org_id=turn.org_id),
                                             grants.contact, grants.access, grants.root)
            return shared_comments.read(reach, args) if reach is not None else shared_comments.NOT_THEIRS

        return untrusted.ours(await asyncio.to_thread(look))

    async def _find_for_them(self, args, emit):
        from .. import mail_cases, slack, slack_team
        from ..tenancy import Identity

        turn = mail_turn.now()
        if turn is None or not turn.mode or not turn.case_id or not slack.on_slack(turn.message_id):
            return untrusted.ours("That is only for a case that came on Slack.")
        who = Identity(user_id=turn.user_id, org_id=turn.org_id)

        def look() -> str:
            case = mail_cases.CaseStore().get(turn.user_id, turn.org_id, turn.case_id)
            if case is None:
                return "The case is not there any more."
            reach = slack_team.reach_of(who, case)
            item = str(args.get("item") or "").strip()
            if item:
                return slack_team.read(who, reach, item)
            return slack_team.find(who, reach, str(args.get("words") or "").split())

        return untrusted.ours(untrusted.wrap(await asyncio.to_thread(look),
                                             untrusted.SOURCES[mail_turn.TEAM_FIND]))

    async def _share_granted_page(self, args, emit):
        from .. import pages, sharing

        turn = mail_turn.now()
        grants, why = await asyncio.to_thread(self._grants_for, turn)
        if grants is None:
            return untrusted.ours(why)
        root = getattr(self.cfg, "assistant_repo", "") or ""
        wanted = str(args.get("path") or "").strip().lstrip("/")
        if not wanted.lower().endswith(".html"):
            wanted = wanted.rstrip("/") + "/index.html"
        try:
            rel, title = await asyncio.to_thread(sharing.shareable, root, wanted)
        except (pages.Refused, OSError) as exc:
            return untrusted.ours(f"That page cannot be shared: {exc}")
        if not grants.folder_ok(rel):
            return untrusted.ours("That page is not in a task ‹owner› granted them, nor one "
                                  "done for them, so it was not shared.")
        address = grants.contact.addresses[0] if turn.sender not in grants.contact.addresses \
            else turn.sender
        said = await _share_with_guest(turn, rel, title, address)
        if turn.case_id:
            from .. import mail_cases

            await asyncio.to_thread(mail_cases.CaseStore().event, turn.user_id, turn.org_id,
                                    turn.case_id, mail_cases.WORKING,
                                    f"Shared the page {title or rel} with {address}. "
                                    f"{mail_cases.TOOL_SAID} {said}")
            await asyncio.to_thread(mail_cases.note_work, turn, "page", rel,
                                    f"The page {title or rel}, shared with them")
        return untrusted.ours(said)

    def _granted_turn(self, tool: str):
        """The case turn, and the contact, a grant's own tool may act for, or a refusal.

        Only a case's turn about a trusted contact, and only when the case put the tool
        in the turn (`mail_turn.GRANT_TOOLS`): the contact holds the grant, or the owner
        passed the ask once.
        """
        from .. import trusted as trust

        turn = mail_turn.now()
        if turn is None or not turn.mode or not turn.trusted_id:
            return None, None, "That is only for a turn about a trusted contact's email."
        if tool not in (turn.extra_tools or ()) and not (
                tool == "shared_task" and turn.task_edits):
            return None, None, ("Their grants do not cover that, so nothing was done. Say in "
                                "case_report what it would take.")
        contact = trust.TrustStore().get(turn.user_id, turn.org_id, turn.trusted_id)
        if contact is None or not contact.trusted:
            return None, None, "They are no longer a trusted contact, so nothing was done."
        return turn, contact, ""

    async def _case_said(self, turn, said: str, work: tuple = ()) -> None:
        """What a grant's tool did, on the case's history; with `work` - (kind, ref, title) -
        what the start made of an ask, its handle (`mail_cases.note_work`, MAIL.md D18)."""
        if not turn.case_id:
            return
        from .. import mail_cases

        from ..owner import say as owner_say

        # Kept on the case's history in words, the owner's name filled in.
        await asyncio.to_thread(mail_cases.CaseStore().event, turn.user_id, turn.org_id,
                                turn.case_id, mail_cases.WORKING,
                                owner_say(f"{mail_cases.TOOL_SAID} {said}", turn.user_id)[:4000])
        if work:
            await asyncio.to_thread(mail_cases.note_work, turn, *work)

    async def _clockwork_for_contact(self, args, emit):
        """Clockwork items made for a trusted contact under their Clockwork grant, and only theirs.

        Petar, 11 October 2026: a trusted contact asked Rouh to keep their plans so it could tell
        him of them in time. An item made here carries them as its owner (`Reminder.owner_contact_id`),
        and their grant reaches only items they own. Petar, 12 October 2026: Clockwork is a time
        modifier, so an item may also go to them, or do work for them, as far as their other grants
        allow; that is checked here and again each time it runs (`rouh/clockwork_grants.py`).
        """
        from types import SimpleNamespace

        from .. import clockwork_grants as cw
        from .. import grants
        from .. import mail_outbox
        from ..owner import word as owner_word
        from ..models import MailCase
        from ..tenancy import Identity

        turn, contact, why = self._granted_turn("clockwork_for_contact")
        if turn is None:
            return untrusted.ours(why)
        if self.timekeeper is None:
            return untrusted.ours("Clockwork is not set up on this machine, so nothing was "
                                  "scheduled.")
        who = Identity(user_id=str(turn.user_id), org_id=str(turn.org_id))
        action = str(args.get("action") or "list")
        first = (contact.name.split() or [contact.name])[0]
        if action == "list":
            views = await asyncio.to_thread(
                lambda: [reminders.view(r) for r in reminders.owned_by(who, contact.id)])
            if not views:
                return untrusted.ours(f"Nothing is on Clockwork for {contact.name} yet.")
            return untrusted.ours(f"On Clockwork for {contact.name}:\n"
                                  + "\n".join(reminders.line_for_model(v) for v in views))
        tree = await asyncio.to_thread(grants.tree, turn.org_id)

        async def theirs(kind: str, row=None) -> tuple[dict, str]:
            """Who it goes to, the grants it uses, its words and channel, checked against what
            they hold now; or why not."""
            old_goes = cw.goes_to(row) if row is not None else cw.OWNER
            # "petar", which a model or a stored call may still say, is "owner" now.
            said_to = owner_word(args.get("to"))
            goes = (cw.TO_WORDS.get(said_to) or (cw.OWNER if said_to == "owner" else None)) \
                if args.get("to") else old_goes
            if goes is None:
                return {}, "to is owner, them or both."
            try:
                uses = cw.clean_uses(args.get("uses"), tree) if args.get("uses") is not None \
                    else list(getattr(row, "uses", None) or [])
            except ValueError as exc:
                return {}, str(exc)
            if kind == "do" and not uses:
                uses = ["use"]
            if kind == "remind":
                uses = []
            refused = cw.refusal(contact, tree, cw.needs_of(goes, uses))
            if refused:
                return {}, refused
            message = str(args.get("message") or "").strip() if args.get("message") is not None \
                else (getattr(row, "message", "") or "")
            channel = str(args.get("channel") or "") if args.get("channel") is not None \
                else (getattr(row, "channel", "") or "")
            if channel not in ("", *cw.CHANNELS):
                return {}, "channel is email or telegram."
            if goes in (cw.CONTACT, cw.BOTH):
                if kind == "remind" and not message:
                    return {}, (f"Give message: the exact words {first} gets, written to them in "
                                "their language.")
                case = await asyncio.to_thread(lambda: MailCase.objects.filter(
                    user_id=turn.user_id, org_id=turn.org_id, id=turn.case_id or 0).first())
                try:
                    mail_outbox.item_channel(SimpleNamespace(channel=channel, title=""), case,
                                             contact)
                except ValueError as exc:
                    return {}, str(exc)
            return {"goes_to": "" if goes == cw.OWNER else goes, "uses": uses,
                    "message": message, "channel": channel}, ""

        if action == "add":
            kind = str(args.get("kind") or "remind")
            if kind not in ("remind", "do"):
                return untrusted.ours("kind is remind or do.")
            got, refused = await theirs(kind)
            if refused:
                return untrusted.ours(f"Not put on Clockwork: {refused}")
            try:
                at, moved = await asyncio.to_thread(
                    reminders.for_contact, who, contact, args.get("at") or "",
                    args.get("in_minutes"))
                row = await self.timekeeper.schedule(
                    who, what=args.get("what") or "", title=args.get("title") or "", kind=kind,
                    chat="", at=at, repeat=args.get("repeat") or "once",
                    days=args.get("days") or (), owner_contact_id=contact.id,
                    case_id=turn.case_id or None, **got)
            except ValueError as exc:
                return untrusted.ours(f"Not put on Clockwork: {exc}")
            v = reminders.view(row)
            said = (f"Put on Clockwork for {contact.name} as {row.id}: \u201c{v['title']}\u201d, "
                    f"{v['dated']}" + ("" if v["repeat"] == "once" else f", {v['repeats']}")
                    + f"{reminders.both_clocks(row, contact)}; "
                    + cw.to_said(row, contact.name, "‹owner›")
                    + (f", saying \u201c{v['message']}\u201d" if v.get("message") else "")
                    + ("" if v.get("message") and v["message"][-1:] in ".!?" else ".")
                    + (f" {moved}" if moved else ""))
            await self._case_said(turn, said, ("clockwork", row.id,
                                               f"Clockwork item {row.id}: {v['title']}"))
            return untrusted.ours(said)
        if action in ("change", "pause", "resume"):
            row = await asyncio.to_thread(reminders.one, who, args.get("id"))
            if row is None or getattr(row, "owner_contact_id", None) != contact.id:
                return untrusted.ours(f"There is no item of {contact.name}'s with the id "
                                      f"{args.get('id')}: only items made for them can be "
                                      "changed. Call action list.")
            moved = ""
            try:
                if action == "change":
                    got, refused = await theirs(str(args.get("kind") or row.kind), row)
                    if refused:
                        return untrusted.ours(f"Not changed: {refused}")
                    at = args.get("at")
                    if at or args.get("in_minutes") not in (None, ""):
                        at, moved = await asyncio.to_thread(
                            reminders.for_contact, who, contact, at or "",
                            args.get("in_minutes"))
                    row = await self.timekeeper.change(
                        who, row.id, what=args.get("what"), title=args.get("title"),
                        at=at, repeat=args.get("repeat"), days=args.get("days"), **got)
                else:
                    if action == "resume":
                        refused = cw.refusal(contact, tree, cw.needs(row))
                        if refused:
                            return untrusted.ours(f"Not resumed: {refused}")
                    row = await self.timekeeper.change(
                        who, row.id, state="paused" if action == "pause" else "on")
            except ValueError as exc:
                return untrusted.ours(f"Not changed: {exc}")
            v = reminders.view(row)
            said = (f"{contact.name}'s Clockwork item {row.id} is now: \u201c{v['title']}\u201d, "
                    + ("paused." if v["state"] == "paused" else
                       f"{v['dated']}{reminders.both_clocks(row, contact)}; "
                       + cw.to_said(row, contact.name, "‹owner›") + ".")
                    + (f" {moved}" if moved else ""))
            await self._case_said(turn, said, ("clockwork", row.id,
                                               f"Clockwork item {row.id}: {v['title']}"))
            return untrusted.ours(said)
        return untrusted.ours("action is list, add, change, pause or resume.")

    async def _remember_for_contact(self, args, emit):
        """A note a trusted contact supplied, kept in the owner's memory as theirs (Memory grant)."""
        from .. import rules

        turn, contact, why = self._granted_turn("remember_for_contact")
        if turn is None:
            return untrusted.ours(why)
        text = " ".join(str(args.get("text") or "").split()) if "\n" not in str(
            args.get("text") or "") else str(args.get("text") or "").strip()
        if not text:
            return untrusted.ours("There was nothing to keep: give the note in text.")
        address = turn.sender if turn.sender in contact.addresses else (
            contact.addresses[0] if contact.addresses else turn.sender)
        day = clock.now()
        when = f"{day.day} {day.strftime('%B %Y')}"
        head = " ".join(str(args.get("title") or "").split())[:100] or text[:80]

        def keep():
            ds = rules.master(turn.user_id, turn.org_id)
            if ds is None:
                raise ValueError("‹Owner›'s memory is not set up on this machine.")
            return rules.add_note(ds, f"From {contact.name} ({address}), {when}: {text}",
                                  title=f"From {contact.name}: {head}",
                                  by=f"contact:{contact.id}")

        try:
            got = await asyncio.to_thread(keep)
        except ValueError as exc:
            return untrusted.ours(f"Not kept: {exc}")
        said = (f"Kept in ‹owner›'s memory as from {contact.name}: "
                f"\u201c{got.get('title') or head}\u201d.")
        await self._case_said(turn, said, ("memory", got.get("id") or "",
                                           f"A note in ‹owner›'s memory: "
                                           f"{got.get('title') or head}"))
        return untrusted.ours(said)

    async def _shared_task(self, args, emit):
        """A task the owner and a trusted contact both add to.

        Petar, 11 October 2026: a trusted contact asked for "a separate task called Personal
        plans where both <the owner> and I can add things". Making one is the Shared task
        grant's: a task of the owner's in their Personal column, tagged shared and naming them in
        its meta (`trusted.shared_with_them`), and what either adds is kept in
        its `shared-notes.md`, which the saver keeps (`saving.SHARED_NOTES`).

        Adding to one is the task's own permission, never a grant (Petar, 16 October
        2026, fr_5825d8e52d0a: "If she is allowed, she should be allowed from anywhere"):
        every task they may edit (`rouh/task_access.py`) - one they started, one shared
        with them to edit - and one the owner allowed once for an ask this turn starts
        (`MailTurn.task_edits`). A task they may only read is refused, and says so.
        """
        from .. import objects, objecttree, requester_share, saving, sharing, task_access
        from .. import trusted as trust
        from ..tenancy import Identity

        turn, contact, why = self._granted_turn("shared_task")
        if turn is None:
            return untrusted.ours(why)
        store = objects.shared_store(even_when_off=True)
        root = getattr(self.cfg, "assistant_repo", "") or ""
        if store is None or not root:
            return untrusted.ours("The workspace is not open on this machine, so nothing was "
                                  "made.")
        action = str(args.get("action") or "list")
        guest = turn.sender if turn.sender in contact.addresses or \
            turn.sender in contact.telegram else (contact.addresses or contact.telegram or [""])[0]

        owner = Identity(user_id=turn.user_id, org_id=turn.org_id)
        once = {str(n).strip().lstrip("#") for n in turn.task_edits or ()}

        def theirs(*, reading: bool = False):
            """The tasks they may add to, or with `reading` those they may only read as well,
            each row with "role" saying which. Steps go with their task, so only tasks."""
            found = task_access.Access(store, root, contact, owner)
            out = []
            for ident, row in found.tree.rows.items():
                if row["type"] != "task" or \
                        found.tree.rows.get(found.tree.owner.get(ident, ""), {}).get("type") \
                        == "task":
                    continue
                level = found.level(ident)
                if task_access.at_least(level, task_access.EDIT) or \
                        found.number_of(ident) in once:
                    out.append({**row, "number": row.get("number") or found.number_of(ident),
                                "role": sharing.EDIT})
                elif reading and level == task_access.READ:
                    out.append({**row, "number": row.get("number") or found.number_of(ident),
                                "role": sharing.VIEW})
            return out

        def add_entry(folder: str, text: str) -> None:
            from pathlib import Path

            path = Path(root) / folder / saving.SHARED_NOTES
            now = clock.now()
            line = (f"- {now.day} {now.strftime('%B %Y, %H:%M')}, from {contact.name}: "
                    + " ".join(text.split()) + "\n")
            if not path.exists():
                from ..owner import say as owner_say

                # A file in the workspace: the owner's name written in, not a mark.
                path.write_text(owner_say(f"# Shared with {contact.name}\n\nWhat ‹owner› and "
                                          f"{contact.name} added, newest last.\n\n", turn.user_id),
                                encoding="utf-8")
            with path.open("a", encoding="utf-8") as f:
                f.write(line)

        if action == "list":
            rows = await asyncio.to_thread(theirs, reading=True)
            if not rows:
                return untrusted.ours(f"No task is shared with {contact.name} yet.")
            return untrusted.ours("Shared with " + contact.name + ":\n" + "\n".join(
                f"- {r.get('number') or r['id']}: {r.get('title')}"
                + (" (to read only: nothing can be added to it)"
                   if r["role"] == sharing.VIEW else "") for r in rows))
        text = str(args.get("text") or "").strip()
        if action == "add":
            wanted = str(args.get("task") or "").strip()
            rows = await asyncio.to_thread(theirs, reading=True)
            row = next((r for r in rows if wanted and (wanted == r["id"]
                                                        or wanted == str(r.get("number")))), None)
            if row is None:
                there = await asyncio.to_thread(
                    lambda: task_access.Access(store, root, contact, owner).find(wanted))
                if there:
                    return untrusted.ours(f"Task {wanted} is not one {contact.name} may change, "
                                          "so nothing was added. Name it in case_report's needs "
                                          f"as task {wanted}: Rouh asks ‹owner› to let them edit "
                                          "it.")
                return untrusted.ours(f"There is no task {wanted or '(none given)'} of theirs, "
                                      "so nothing was added. Call action list.")
            if row["role"] != sharing.EDIT:
                return untrusted.ours(f"Task {row.get('number')}, {row.get('title')}, is "
                                      f"{contact.name}'s to read only, so nothing was added. "
                                      f"Name it in case_report's needs as task "
                                      f"{row.get('number')}: Rouh asks ‹owner› to let them edit "
                                      "it.")
            if not text:
                return untrusted.ours("There was nothing to add: give it in text.")
            await asyncio.to_thread(add_entry, row.get("folder") or "", text)
            said = f"Added to task {row.get('number')}, {row.get('title')}, as from {contact.name}."
            await self._case_said(turn, said, ("task", row.get("folder") or row.get("number"),
                                               f"Task {row.get('number')}: {row.get('title')}"))
            return untrusted.ours(said)
        if action != "create":
            return untrusted.ours("action is list, create or add.")
        if "shared_task" not in (turn.extra_tools or ()):
            return untrusted.ours(f"Making a new task needs the Shared task grant, which "
                                  f"{contact.name} does not hold, so nothing was made. Say in "
                                  "case_report what it would take.")
        title = " ".join(str(args.get("title") or "").split())[:200]
        if not title:
            return untrusted.ours("Give the task a name in title.")
        if turn.case_id:
            from .. import mail_cases

            refused = await asyncio.to_thread(mail_cases.redo_task_refusal, turn)
            if refused:
                return untrusted.ours(refused)

        def make():
            tree = trust.Tree(store)
            personal = next((ident for ident, r in tree.rows.items()
                             if r["type"] == "project" and ident not in tree.owner
                             and (r.get("slug") or r.get("folder") or "").lower() == "private"),
                            "")
            try:
                made = objecttree.create(root, store, type="task", title=title, owner=personal)
            except objecttree.Refused:
                # A column that holds no task of its own: unfiled, and the filing
                # model puts it under a Personal project as it does any new task.
                made = objecttree.create(root, store, type="task", title=title)
            from .. import taskmeta

            def shared(meta):
                meta = meta or {}
                tags = [t for t in meta.get("tags") or [] if isinstance(t, str)]
                for tag in (trust.GUEST_TAG, trust.SHARED_TAG):
                    if tag not in tags:
                        tags.append(tag)
                meta.update({"tags": tags, "guest": guest, "shared_with": [contact.id]})
                return meta

            taskmeta.change_id(made["id"], shared)
            if text:
                add_entry(made["rel"], text)
            return made

        try:
            made = await asyncio.to_thread(make)
        except (objecttree.Refused, OSError) as exc:
            return untrusted.ours(f"No task was made: {exc}")
        said = (f"Made task {made.get('number')}, {title}, at {made['rel']}, shared with "
                f"{contact.name}: both ‹owner› and they can add to it.")
        # Made for them, which is kept on its row (`rouh/task_origin.py`), and shared with
        # them, whole and to edit, and its link emailed to them, once (Petar, 14 October
        # 2026; `rouh/requester_share.py`).
        from .. import task_origin
        from ..tenancy import Identity

        await asyncio.to_thread(task_origin.sweep_quietly)

        edit = await requester_share.share(Identity(user_id=turn.user_id, org_id=turn.org_id),
                                           made["rel"], root=root, contact=contact)
        if edit:
            said += " " + edit + " Say so in your reply; never read the link out."
        await self._case_said(turn, said, ("task", made["rel"],
                                           f"Task {made.get('number')}: {title}"))
        return untrusted.ours(said)


def _granted_read(grants, args, owner=None) -> str:
    """What `read_granted_tasks` answers, all within what the contact may reach."""
    from pathlib import Path

    tasks = grants.tasks()
    page = str(args.get("page") or "").strip()
    pages_list = _shared_pages(grants, owner)
    if page:
        return _shared_page(grants, owner, page)
    if not tasks and pages_list:
        return ("‹Owner› has granted them no tasks. " + pages_list)
    if not tasks and getattr(grants.contact, "within", None) is not None:
        return ("No task may be read here: others read this answer too, and none of the tasks they "
                "may read is one every one of them may read.")
    if not tasks:
        return "‹Owner› has granted them no tasks."
    asked = str(args.get("task") or "").strip().lstrip("#")
    if not asked:
        return "The tasks they may read:\n" + "\n".join(
            f"- {t['number'] or t['id']}: {t['title']}"
            + (" (done for them)" if t["guest"] else " (this email's own task)" if t["case"]
               else "")
            + (", theirs to edit as well: add to it with shared_task" if t.get("edit") else ", read only")
            for t in tasks) + (f"\n{pages_list}" if pages_list else "")
    found = next((t for t in tasks if asked in (str(t["number"] or ""), t["id"])), None)
    if found is None and getattr(grants.contact, "within", None) is not None:
        return (f"Task {asked} may not be read here: not everybody who reads this answer may read it. "
                "The ones that may: " + ", ".join(str(t["number"] or t["id"]) for t in tasks) + ".")
    if found is None:
        return (f"Task {asked} is not one they may read. The ones they may: "
                + ", ".join(str(t["number"] or t["id"]) for t in tasks) + ".")
    root = Path(grants.root)
    folder = root / found["folder"]
    path = str(args.get("path") or "").strip().lstrip("/")
    if path:
        rel = f"{found['folder']}/{path}"
        target = (root / rel).resolve()
        if not grants.folder_ok(rel, read=True) or \
                not target.is_relative_to(folder.resolve()) \
                or not target.is_file() or not _readable(Path(path)):
            return f"There is no {path} in task {asked} that they may read."
        if target.suffix.lower() not in (".md", ".txt", ".html", ".json", ".csv"):
            return f"{path} is not a text file."
        text = target.read_text("utf-8", errors="replace")
        if target.suffix.lower() == ".html":
            from .. import sharing

            text = sharing.readable_text(text, True)
        cut = len(text) > GRANTED_READ_CHARS
        return (f"{rel}:\n\n{text[:GRANTED_READ_CHARS]}"
                + ("\n\n[... cut short]" if cut else ""))
    notes = ""
    for name in ("AGENTS.md", "CLAUDE.md"):
        if (folder / name).is_file():
            notes = (folder / name).read_text("utf-8", errors="replace")[:GRANTED_READ_CHARS]
            break
    files = []
    for one in sorted(folder.rglob("*")):
        if one.is_file() and one.suffix.lower() in (".md", ".html", ".txt", ".csv", ".json") \
                and _readable(one.relative_to(folder)):
            files.append(str(one.relative_to(folder)))
    return (f"Task {found['number'] or found['id']}: {found['title']} ({found['folder']})\n\n"
            + (notes or "(no notes)") + "\n\nFiles in it:\n"
            + ("\n".join(f"- {f}" for f in files[:200]) or "(none)"))


def _readable(inside) -> bool:
    """Whether a file at this place in a task they may read is one the list of its files shows: never source
    material, a hidden file or folder, or a name secrets are kept under."""
    from ..workspace import is_secret_name

    return not any(p.startswith(".") or p == "source-code" or is_secret_name(p) for p in inside.parts)


def _pages_reach(grants, owner):
    """The pages shared with them by themselves (`shared_comments.Reach`), or None."""
    from .. import shared_comments

    return shared_comments.reach_of(owner, grants.contact, grants.access, grants.root) if owner is not None else None


def _shared_pages(grants, owner) -> str:
    """The pages shared with them one by one, which are in no task of theirs, as a list; "" for none."""
    reach = _pages_reach(grants, owner)
    rows = [(rel, title) for rel in sorted(grants.access.pages) if not grants.folder_ok(rel, read=True)
            and (title := reach._title(rel)) is not None] if reach is not None else []  # noqa: SLF001
    return ("Pages shared with them by themselves, read with page:\n" + "\n".join(
        f"- {rel}: {title}" for rel, title in rows[:60])
        + (f"\n- and {len(rows) - 60} more; their link names one" if len(rows) > 60 else "")) if rows else ""


def _shared_page(grants, owner, asked: str) -> str:
    """One page shared with them, by its path or the link they were sent, as its words."""
    from pathlib import Path

    from .. import page_comments, sharing

    reach = _pages_reach(grants, owner)
    rel = reach.named(asked) if reach is not None else ""
    if reach is not None and not rel:
        # A page of a task they may only read, named by its path.
        try:
            named = page_comments.page_of(grants.root, asked)
        except page_comments.Refused:
            named = ""
        rel = named if named and grants.folder_ok(named, read=True) and _readable(Path(named)) else ""
    if not rel:
        return ("That is not a page shared with them, so it cannot be read here. Call this with nothing for what "
                "is.")
    text = sharing.readable_text((Path(grants.root) / rel).read_text("utf-8", errors="replace"), True)
    return f"{rel}:\n\n{text[:GRANTED_READ_CHARS]}" + ("\n\n[... cut short]" if len(text) > GRANTED_READ_CHARS else "")


async def _share_with_guest(turn, rel: str, title: str, address: str) -> str:
    """Share one page with the contact's exact address and send them its letter."""
    from .. import sharing
    from ..models import User
    from ..web import guests as web_guests

    who = await asyncio.to_thread(_identity_of, turn.user_id, turn.org_id)
    owner = await asyncio.to_thread(
        lambda: web_guests._owner_name(User.objects.get(pk=turn.user_id)))
    try:
        # Shared already, and its letter went: a retry or a check does it
        # again, and nothing is sent twice.
        told = await web_guests.share_and_tell(who, owner, rel, title, address, sharing.VIEW,
                                               again=False)
    except ValueError as exc:
        return f"It was not shared: {exc}"
    if told.already:
        return (f"{title or rel} was already shared with {address}, and its letter had "
                "gone; nothing was sent again. The link they have works.")
    if told.trouble:
        return f"Shared {title or rel} with {address}, but the letter did not go: {told.trouble}"
    return (f"Shared {title or rel} with {address}; a letter with the link is on its way. "
            "Mention in the reply that the link comes in a separate letter.")


def _identity_of(user_id: str, org_id: str):
    from ..tenancy import Identity

    return Identity(user_id=user_id, org_id=org_id)
