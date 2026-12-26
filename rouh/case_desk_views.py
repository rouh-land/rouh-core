"""What the pages draw of a case: the case page, its work, what waits, and the Approvals queue.

`Views` is one part of `mail_cases.CaseDesk`, which owns the store and the ledger's judging it
reads with. It makes the case page's parts (`view`, `work_view`, `held_view` and its cards), the
stamp that says when that page has to be drawn again (`page_stamp`), and the queue
(`queue`). `rouh/web/trusted.py` serves them. Everything here only reads, and nothing sends.
"""
from __future__ import annotations

import contextlib
import json
import logging

from . import case_files, case_state, task_access
from . import mail_ledger as ledger
from . import mail_outbox as outbox
from . import telegram_guests as tgg
from .case_desk_words import (CHANNELS, MAIL_SOURCE, _noun, _reply_subject, _stamp, case_path,
                              channel_of, first_name)
from .case_desk_work import _job_status, files_of
from .case_state import (AWAITING, BLOCKED, DONE, IN_FLIGHT, JUNK_KEPT, JUNK_SPAM, JUNKED, MERGED,
                         RESTING, STAGE_WORDS)
from .chat_apps import APPS

#: The case desk's own log, whichever of its files a line is written from.
log = logging.getLogger("rouh.mail_cases")

#: The rounds of fixing an old case's work got, and where each was made, before the gate model
#: (D18): its page still says so. Nothing sends work back any more.
MAX_FIX_ROUNDS = 2
WORKSPACE, SERVER = "workspace", "server"


class Views:
    """The reading half of the case desk: what its pages show, made from the rows and the ledger."""

    # --- the pages -----------------------------------------------------------------------

    def view(self, who, key: str) -> dict | None:
        """Everything the case page draws, for its own person only."""
        from . import case_dry_run, grants

        case = self.store.by_key(who.user_id, who.org_id, key)
        if case is None:
            return None
        from . import decisions

        contact = self.contact_of(who, case)
        tree = grants.tree(who.org_id)
        # Every ask as a run would take it now, never as an earlier step left it (D14, D15).
        asks = self._rejudged(who, case, contact, tree)
        gone = [a for a in self._asks(who, case.id, every=True) if a.gone]
        report = (case.assessment or {}).get("assess") or {}
        decision = self.store.decision(who.user_id, who.org_id, case.id)
        asked = (decisions.for_source(who, MAIL_SOURCE, str(decision.id)) or None) \
            if decision is not None else None
        state = self.state_of(who, case, contact=contact, tree=tree, asks=asks, decision=asked)
        merged_into = None
        if case.merged_into_id:
            target = self.store.get(who.user_id, who.org_id, case.merged_into_id)
            if target is not None:
                merged_into = {"key": target.key, "name": target.sender_name,
                               "subject": target.subject, "path": case_path(target.key)}
        arrivals = [{**a, "path": case_path(a.get("key") or "")} for a in case.arrivals or []
                    if isinstance(a, dict)]
        earlier = []
        for one in self.store.attempts_before(who.user_id, who.org_id, case.id):
            snap = one.snapshot or {}
            earlier.append({
                "number": one.number, "started": _stamp(one.started_at),
                "ended": _stamp(one.ended_at), "superseded_by": one.superseded_by,
                "started_at": float(one.started_at or 0), "ended_at": float(one.ended_at or 0),
                "end_stage": one.end_stage,
                "end_words": STAGE_WORDS.get(one.end_stage, one.end_stage),
                "blocker": snap.get("blocker") or "", "outcome": snap.get("outcome") or "",
                "route": snap.get("route") or "", "instruction": snap.get("instruction") or "",
                "redo_instruction": one.redo_instruction, "effects": [], "approvals": [],
                "lapsed": False, "withdrawn": False,
                "events": [{**e, "when": _stamp(e["at"])} for e in
                           self.store.events(who.user_id, who.org_id, case.id)
                           if one.started_at - 0.001 <= e["at"] <= one.ended_at]})
        carried = files_of(case)
        return {
            "case": case, "key": case.key, "stage": state.stage,
            "stage_words": state.words, "state_class": state.tone, "why_line": state.line,
            "state": state, "next": state.action, "waits_on": state.waits_on,
            "working": state.working, "decision_row": asked,
            "ledger": [{**self._ask_view(a, tree, case), "work_now": self.work_view(who, a)}
                       for a in asks],
            "ledger_gone": [self._ask_view(a, tree, case) for a in gone],
            "counts": ledger.counts(asks),
            "junk": case.stage in JUNKED, "closed": case.stage in RESTING,
            "merged_into": merged_into, "arrivals": arrivals,
            "channel": channel_of(case),
            "kind": CHANNELS.get(channel_of(case), ("Message",))[0], "noun": _noun(case),
            "from_said": ((case.email or {}).get("telegram_account") or case.sender)
            if tgg.on_telegram(case) else ((case.email or {}).get("slack_account") or case.sender)
            if channel_of(case) == "slack" else ((case.email or {}).get("app_account") or case.sender)
            if channel_of(case) in APPS else case.sender,
            "email": case.email or {}, "contact": contact,
            # Each grant once, by its name: the paths repeated every level above it.
            "contact_levels": sorted({tree.name(k) for k in tree.given(contact)},
                                     key=str.lower) if contact is not None else [],
            "implicit": bool(contact is not None and contact.implicit),
            # Closed as the owner's own email after all (`CaseStore.owners_own`): never a stranger's.
            "owners_own": case.route == "owner",
            "summary": report.get("summary") or "",
            "addressed_to_rouh": bool(report.get("addressed_to_rouh")),
            "approval": decision,
            "held": self.held_view(who, case, contact, decision, asks=asks, tree=tree),
            "events": [{**e, "when": _stamp(e["at"]), "words": STAGE_WORDS.get(e["stage"],
                                                                                e["stage"])}
                       for e in self.store.events(who.user_id, who.org_id, case.id)],
            "messages": outbox.views(who.user_id, who.org_id, case.id),
            "work_report": case.work_report or {},
            "chat_link": f"/chat/{case.chat_id}" if case.chat_id else "",
            "received": _stamp(case.created_at), "attempt_no": case.attempt_no,
            "redo": self.redo_state(who, case), "earlier_attempts": earlier,
            "follow": _follow_view(case),
            "reply_sent": case.sent_reply or "",
            "reply_subject": _reply_subject(case),
            "reply_files": [case_files.preview(f, case.key) for f in carried],
            "sent_files": [{**f, "said": case_files.said([f]), "url": case_files.link(case.key, f)}
                           for f in carried] if case.replied_at else [],
            "dry_runs": case_dry_run.views(who, case),
            "zone": getattr(contact, "zone", "") if contact is not None else "",
        }

    def _ask_view(self, a: ledger.Ask, tree, case) -> dict:
        from . import capabilities

        cap = capabilities.catalogue().get(a.capability) if a.capability else None
        grant = (tree.path_said(a.grant) if a.grant and a.grant != ledger.NONE else
                 f"Permission to edit task {a.task}" if a.task else
                 "Only an answer" if a.grant == ledger.NONE else
                 "Nothing Rouh has does it" if a.capability == ledger.UNSUPPORTED else
                 f"A grant: {cap.name}" if cap is not None else
                 f"New grant: {(a.new_grant or {}).get('name') or '?'}")
        if a.grant and a.grant != ledger.NONE and a.also:
            grant += " and " + " and ".join(
                tree.name(tree.resolve("communicate" if o == ledger.NONE else o) or o)
                for o in a.also)
        return {**a.as_dict(), "named": a.named,
                "words": ledger.WORDS.get(a.status, a.status),
                "tone": ledger.TONES.get(a.status, ""),
                "grant_said": grant,
                "limit_said": grants_limits_said(a.hard_limit),
                # A hard limit a grant can lift is said with that grant (D24).
                "lift_said": (f"{grant}, which lifts a hard limit: "
                              f"{grants_limits_said(a.hard_limit)}"
                              if a.hard_limit and grants_liftable(a.hard_limit)
                              and (a.grant or a.proposal or (a.new_grant or {}).get("lifts"))
                              else ""),
                "evidence_said": [e for e in a.evidence if isinstance(e, dict)],
                "choice_said": ledger.CHOICES.get(a.choice, ("",))[0]}

    #: A job's word in the run register (`runs.status_of`), as a started ask's work says it.
    JOB_WORDS = {"queued": ("Queued, waiting its turn", "busy"), "starting": ("Starting", "busy"), "running": ("Running", "busy"),
                 "saving": ("Saving its work", "busy"), "idle": ("Idle at its prompt", "warn"),
                 "waiting": ("Stopped to ask a question", "warn"), "done": ("Finished", "good"),
                 "failed": ("Failed", "bad"), "lost": ("Lost", "bad"), "killed": ("Stopped", "bad")}

    def work_view(self, who, a: ledger.Ask) -> list[dict]:
        """Each piece of work a started ask was started as, with a link to it and where it
        stands now, read from the work itself: the run register for a job, Clockwork for an
        item, the task list for a task (D18). Nothing of it is kept on the case."""
        from . import reminders

        out = []
        for h in a.work or []:
            kind, ref = str(h.get("kind") or ""), str(h.get("ref") or "")
            one = {"kind": kind, "ref": ref, "title": str(h.get("title") or ref or kind),
                   "href": "", "now": "", "tone": ""}
            try:
                if kind == "job" and ref:
                    word = _job_status(ref)
                    one["href"] = f"/run/{ref}"
                    one["now"], one["tone"] = self.JOB_WORDS.get(
                        word or "", ((word or "not in the run register").capitalize(), "warn"))
                elif kind == "clockwork" and ref:
                    row = reminders.one(who, ref)
                    one["href"] = "/clockwork"
                    if row is None:
                        one["now"], one["tone"] = "Not on Clockwork any more", "warn"
                    else:
                        v = reminders.view(row)
                        if v["state"] == "done":
                            one["now"], one["tone"] = (f"Done, last {v.get('last_dated')}"
                                                       if v.get("last_dated") else "Done"), "good"
                        elif v["state"] == "paused":
                            one["now"], one["tone"] = ("Stopped: " + v["stopped_why"]
                                                       if v.get("stopped_why") else "Paused"), \
                                "warn"
                        else:
                            one["now"], one["tone"] = f"On, next {v.get('dated')}", "busy"
                elif kind == "task" and ref:
                    from .models import Task

                    row = Task.objects.filter(folder=ref.strip("/")).first() if "/" in ref \
                        else Task.objects.filter(number=int(ref)).first() if ref.isdigit() \
                        else None
                    if row is not None:
                        one["href"] = "/task/" + row.folder
                        one["now"] = {"done": "Done", "waiting": "Waiting"}.get(
                            row.state, "Open") + (f", {row.status.replace('-', ' ')}"
                                                  if row.status else "")
                        one["tone"] = {"done": "good", "waiting": "warn"}.get(row.state, "busy")
                    else:
                        one["now"], one["tone"] = "Not in the task list", "warn"
                elif kind == "memory":
                    one["href"], one["now"], one["tone"] = "/rules", "Kept", "good"
                elif kind == "page":
                    one["href"], one["now"], one["tone"] = "/task/" + ref, "Shared", "good"
            except Exception:  # noqa: BLE001 - one piece of work that cannot be read is said so
                log.exception("the work %s %s of case ask %s could not be read", kind, ref,
                              a.ident)
                one["now"], one["tone"] = "Could not be read just now", "warn"
            out.append(one)
        return out

    def page_stamp(self, who, key: str) -> dict | None:
        """What the case page asks every few seconds: a short stamp of everything it draws that
        moves - the stage, the ledger, the events, the decisions, the messages, the contact's
        grants, its tests and fixes - and whether anything is still going."""
        import hashlib

        from .models import MailApproval

        case = self.store.by_key(who.user_id, who.org_id, key)
        if case is None:
            return None
        events = self.store.events(who.user_id, who.org_id, case.id)
        # bounded: the decisions of one case
        approvals = list(MailApproval.objects.filter(
            user_id=who.user_id, org_id=who.org_id, case_id=case.id).order_by("id").values_list(
            "id", "status", "decided_at", "answers"))
        asks = [(a.ident, a.status, a.choice, len(a.evidence))
                for a in self._asks(who, case.id, every=True)]
        sent = [(r.id, r.state) for r in outbox.rows(who.user_id, who.org_id, case.id)]
        contact = self.contact_of(who, case)
        tests, fixes = [], []
        with contextlib.suppress(Exception):
            from . import case_dry_run

            tests = [(t["id"], t["state"], len(t["steps"]), t["ended"])
                     for t in case_dry_run.views(who, case)]
        with contextlib.suppress(Exception):
            from . import case_fixes

            fixes = [(f.id, f.active, f.state, f.outcome, f.phase, f.phase_at, f.undo_state,
                      f.rerun_at, getattr(f, "verdict", ""), (f.summary or {}).get("outcome"))
                     for f in case_fixes.of_case(who, case.id)]
        held = None
        with contextlib.suppress(Exception):
            from . import grants

            held = sorted(grants.tree(who.org_id).held(contact)) if contact is not None else []
        # Where it is as the page says it, from what is live now: a job that ends or a grant
        # that changes moves the page though no row of the case did (D14, D17).
        state = self.state_of(who, case, contact=contact)
        now = [state.stage, state.words, state.line, state.working, state.waits_on,
               (state.action or {}).get("label"), (state.action or {}).get("decision"),
               [a.possible for a in state.asks], sorted(self.live_of(case).jobs.items()),
               # Where each started ask's work stands, so the page moves when a job ends.
               [[w["now"] for w in self.work_view(who, a)] for a in state.asks if a.work],
               len(case.results or [])]
        parts = [case.stage, case.updated_at, case.attempt_no, case.replied_at, len(events),
                 events[-1]["at"] if events else 0, approvals, asks, sent,
                 contact.snapshot() if contact is not None else None, held, tests, fixes, now]
        stamp = hashlib.sha256(json.dumps(parts, default=str, sort_keys=True).encode())
        going = (state.working or case.stage in IN_FLIGHT or
                 any(t[1] == "running" for t in tests) or any(f[1] for f in fixes))
        return {"stamp": stamp.hexdigest()[:20], "live": bool(going), "stage": case.stage}

    def held_view(self, who, case, contact, approval=None, *, asks=None, tree=None
                  ) -> dict | None:
        """What waits for the owner on this case, as its page draws the decision: one box per grant,
        each with how to set the grant up when it is new, and what the contact gets - Give
        permanently, Allow once, Decline, I'll see to it - saved the moment it is pressed, and
        Test grants and Redo at the end (Petar, 11 October 2026)."""
        from . import decisions, grants

        tree = tree or grants.tree(who.org_id)
        # Judged now, as the page is drawn (D14), whoever draws it.
        asks = asks if asks is not None else self._rejudged(who, case, contact, tree)
        mine = ledger.needs_owner(asks)
        chosen = [a for a in ledger.live(asks) if a.choice]
        if not mine and not chosen:
            return None
        if not any(a.status in (ledger.WAITING, ledger.FAILED) or
                   (a.choice and a.status != ledger.DONE) for a in ledger.live(asks)):
            return None
        setups = self._setups(who, case.id)
        people = self.trust.all(who.user_id, who.org_id)
        holders = {n.key: [c.name for c in people if tree.holds(c, n.key)] for n in tree.live()}
        name = contact.name if contact is not None else case.sender_name
        listed = bool(contact is not None and not contact.implicit and contact.trusted)
        # Which calendars each calendar grant given them reaches (`grants.calendars_of`): a
        # calendar grant is given one calendar at a time here too (Petar, 16 October 2026).
        reach = grants.calendars_of(who.user_id, who.org_id, contact.id) if listed else {}
        tasks = self._task_levels(who, contact, asks) or {}
        out = []
        for a in ledger.live(asks):
            # What a choice can move: an ask that waits or failed, or one already chosen for.
            # An ask that goes as it is (an answer, or one a grant she holds covers) has
            # nothing to choose and waits only for the Redo.
            if a.status not in (ledger.WAITING, ledger.FAILED) and not (
                    a.choice and a.status != ledger.DONE):
                continue
            if case_state.goes_as_it_is(a) or (a.status == ledger.FAILED and a.possible):
                # They hold what it needs now - the grant, or the edit permission of its task
                # - or a run does it: there is nothing to give them, so no box and no buttons
                # for it (Petar, 16 October 2026, D29). A covered ask that failed as often as it
                # is tried has nothing to give either: Redo tries it again (D34).
                continue
            level = (tasks.get(a.task) or {}).get("level") or "" if a.task else ""
            want = task_access.READ if a.task_needs == "read" else task_access.EDIT
            if a.task_needs == ledger.DECIDE:
                want = task_access.DECIDE
            if a.task and not a.hard_limit and not task_access.at_least(level, want):
                # Letting them edit a task: a permission of the task, never a grant (D28),
                # asked only while they may not edit it.
                one = tasks.get(a.task) or {}
                grant = {"key": f"task:{a.task}", "state": "task", "kind": "task",
                         "name": f"Task {a.task}", "canonical": f"Task {a.task}",
                         "title": one.get("title") or "", "level": one.get("level") or "",
                         "task": a.task, "set_up": False, "holders": [], "path": [],
                         "tools": [], "affects": [], "label": f"Task {a.task}"}
                # Decide is given on their page, never from a message (D35).
                options = ([ledger.GRANT] if listed and a.task_needs != ledger.DECIDE else []) + \
                    [ledger.ONCE, ledger.DECLINE, ledger.MINE]
                out.append({"id": a.ident, "n": a.n, "ask": a.quote, "label": a.label,
                            "named": a.named, "status": a.status, "possible": a.possible,
                            "words": ledger.WORDS[a.status], "tone": ledger.TONES[a.status],
                            "why": a.why, "grant": grant, "choice": a.choice,
                            "choice_said": ledger.CHOICES.get(a.choice, ("",))[0],
                            "options": [{"key": o, "label": ledger.CHOICES[o][0],
                                         "said": ledger.CHOICES[o][1], "off": False,
                                         "chosen": a.choice == o} for o in options]})
                continue
            if not a.proposal and a.choice and listed and a.capability and not a.task:
                # Chosen for already: the grant it would take is still what the box shows.
                from . import capabilities

                cap = capabilities.catalogue().get(a.capability)
                if cap is not None and cap.grantable and (
                        not a.grant or a.grant not in capability_grants_held(contact, tree)):
                    a = ledger.Ask(**{**a.as_dict(), "proposal": capabilities.propose(
                        cap, contact.id, a.scope, a.values)})
            if a.proposal or a.capability == ledger.UNSUPPORTED or (
                    a.capability and not a.grant and not a.hard_limit and not a.task):
                # A grant Rouh's code proposes as data, or nothing Rouh has that does it
                # (CAPABILITIES.md): its own box, worded by code from its fields.
                card = self._proposal_card(who, contact, a)
                options = (([ledger.GRANT] if listed and card["state"] == "proposal" else [])
                           + ([ledger.ONCE] if card["state"] != "unsupported" else [])
                           + [ledger.DECLINE, ledger.MINE])
                out.append({"id": a.ident, "n": a.n, "ask": a.quote, "label": a.label,
                            "named": a.named, "status": a.status, "possible": a.possible,
                            "words": ledger.WORDS[a.status], "tone": ledger.TONES[a.status],
                            "why": a.why, "grant": card, "choice": a.choice,
                            "choice_said": ledger.CHOICES.get(a.choice, ("",))[0],
                            "options": [{"key": o, "label": ledger.CHOICES[o][0],
                                         "said": ledger.CHOICES[o][1], "off": False,
                                         "chosen": a.choice == o} for o in options]})
                continue
            key = (setups.get(a.ident) or {}).get("grant") or (
                a.grant if a.grant and a.grant != ledger.NONE else "")
            lift = bool(a.hard_limit and grants.liftable(a.hard_limit))
            state = ("limit" if a.hard_limit and not lift else "exists" if key else "new")
            node = tree.nodes.get(tree.resolve(key)) if key else None
            grant = {"key": key, "state": state,
                     "name": (node.name if node is not None else
                              (a.new_grant or {}).get("name") or "A new grant"),
                     "title": (node.title_said if node is not None else
                               (a.new_grant or {}).get("title") or ""),
                     "description": (node.description if node is not None else
                                     (a.new_grant or {}).get("description") or ""),
                     "prompt": (node.prompt if node is not None else
                                (a.new_grant or {}).get("prompt")
                                or (a.new_grant or {}).get("prompt_addition") or ""),
                     "parent": tree.name(tree.parent_of(key)) if key and tree.parent_of(key)
                     else "",
                     "suggestion": (a.new_grant or {}).get("suggestion") or "independent",
                     "target": (a.new_grant or {}).get("target") or "",
                     "holders": holders.get(tree.resolve(key), []) if key else [],
                     "limit": grants_limits_said(a.hard_limit),
                     "lifts": grants_limits_said(a.hard_limit) if lift else "",
                     "set_up": setups.get(a.ident) is not None}
            by_calendar = (grants.reaches_calendars(tree, tree.resolve(key)) if key else
                           grants.CALENDAR_LIMIT in (a.hard_limit,
                                                     str((a.new_grant or {}).get("lifts") or "")))
            held_now = bool(key) and tree.resolve(key) in reach
            grant.update(by_calendar=by_calendar, calendars_held=held_now,
                         calendars_now=reach.get(tree.resolve(key)) if held_now else [])
            grant.update(self._grant_card(tree, grant, a, (setups.get(a.ident) or {}).get(
                "made") or "", holders))
            grant["label"] = (f"Hard limit: {grant['limit']}" if state == "limit" else
                              f"{grant['name']} exists" if state == "exists" else
                              f"{grant['name']}: new")
            options = ([ledger.GRANT] if listed and state != "limit" else []) + \
                [ledger.ONCE, ledger.DECLINE, ledger.MINE]
            out.append({"id": a.ident, "n": a.n, "ask": a.quote, "label": a.label,
                        "named": a.named, "status": a.status, "possible": a.possible,
                        "words": ledger.WORDS[a.status],
                        "tone": ledger.TONES[a.status],
                        "why": a.why, "grant": grant, "choice": a.choice,
                        "choice_said": ledger.CHOICES.get(a.choice, ("",))[0],
                        "options": [{"key": o, "label": ledger.CHOICES[o][0],
                                     "said": ledger.CHOICES[o][1],
                                     "off": o == ledger.GRANT and state == "new"
                                     and not grant["set_up"],
                                     "chosen": a.choice == o} for o in options]})
        boxes = []
        for one in out:
            label = one["grant"]["key"] or one["grant"]["name"] + one["id"] * \
                (one["grant"]["state"] != "exists")
            box = next((b for b in boxes if b["key"] == label), None)
            if box is None:
                box = {"key": label, "grant": one["grant"], "asks": [], "n": len(boxes) + 1}
                boxes.append(box)
            box["asks"].append(one)
        for box in boxes:
            box["waiting"] = any(o["status"] == ledger.WAITING or
                                 (o["status"] == ledger.FAILED and not o["possible"])
                                 for o in box["asks"])
            box["choice"] = box["asks"][0]["choice"] if len({o["choice"] for o in box["asks"]}) \
                == 1 else ""
            box["options"] = box["asks"][0]["options"]
        from . import capabilities

        found = capabilities.catalogue()
        # Only grants a capability in code names can be given: one made from words allows
        # nothing (CAPABILITIES.md).
        listed_grants = [{**g, "label": g["name"] + (
            f" (in {g['path'].rsplit(' > ', 1)[0]})" if " > " in g["path"] else ""),
            "holders": holders.get(g["key"], [])} for g in tree.as_list()
            if found.by_legacy(g["key"]) or tree.lifts(g["key"])]
        found = decisions.for_source(who, MAIL_SOURCE, str(approval.id)) or {} \
            if approval is not None else {}
        return {"approval": approval, "asks": out, "boxes": boxes,
                "waiting": sum(1 for o in out if o["status"] == ledger.WAITING or
                               (o["status"] == ledger.FAILED and not o["possible"])),
                "approved": sum(1 for o in out if o["status"] == ledger.APPROVED),
                "ready": sum(1 for o in out if o["possible"]),
                # What a run would do now, judged as the page is drawn: never a test kept
                # from before the grants or the ledger changed (D14).
                "test": self.grants_now(who, case, asks=asks, contact=contact, tree=tree),
                "redo": self.redo_state(who, case),
                "grants": listed_grants,
                "parents": [g for g in listed_grants if g["holding"] != grants.INBOX],
                "name": name, "first": first_name(name) or name, "listed": listed,
                "decision": found,
                "answered_elsewhere": found.get("status") in ("answered", "applying")}

    def _proposal_card(self, who, contact, a: ledger.Ask) -> dict:
        """The box of an ask Rouh's code proposed a grant for, as the case page draws it: the one
        sentence that gives it, made from its fields; those fields, with what each may be, so the
        owner can narrow it; what it lets Rouh do and its contract version behind the (i); and the
        last time he declined the same, with his reason (CAPABILITIES.md). `state` "proposal",
        or "unsupported" when nothing Rouh has does it."""
        from . import capabilities, capability_grants

        found = capabilities.catalogue()
        base = {"key": f"cap:{a.ident}", "kind": "proposal", "state": "proposal", "name": "",
                "canonical": "", "title": "", "description": "", "prompt": "", "holders": [],
                "affects": [], "path": [], "tools": [], "limit": grants_limits_said(a.hard_limit),
                "label": "", "set_up": False}
        if a.capability == ledger.UNSUPPORTED or not a.proposal:
            cap = found.get(a.capability) if a.capability != ledger.UNSUPPORTED else None
            return {**base, "kind": "unsupported", "state": "unsupported",
                    "name": cap.name if cap else "Nothing Rouh has does this",
                    "canonical": cap.name if cap else "",
                    "label": "Unsupported"}
        cap = found.caps.get(a.proposal.get("capability") or "")
        if cap is None:
            return {**base, "kind": "unsupported", "state": "unsupported",
                    "name": "Nothing Rouh has does this", "label": "Unsupported"}
        shown, problems = capability_grants.prepared(a.proposal, contact)
        first = first_name(contact.name) if contact is not None else "them"
        declined = capability_grants.declined_before(who.user_id, who.org_id,
                                                     getattr(contact, "id", 0), cap.id)
        return {**base, "name": cap.name, "canonical": cap.name, "label": cap.name,
                "capability": cap.id, "version": cap.version, "resource": cap.resource,
                "fields": capabilities.canonical(a.proposal),
                "wording": shown.get("wording") or capabilities.wording(a.proposal, cap, first),
                "digest": shown.get("digest") or "", "problems": problems,
                "effects": capabilities.effects_said(cap), "about": cap.about,
                "lifts": grants_limits_said(a.hard_limit) if a.hard_limit else "",
                "constraints": [{"name": c.name, **c.as_dict(),
                                 "values": [{"key": k, "said": v} for k, v in c.values]}
                                for c in cap.constraints],
                "by_calendar": cap.resource == "calendar",
                "declined": ({"at": declined["ended_at"], "reason": declined["reason"],
                              "wording": declined["wording"]} if declined else None)}

    @staticmethod
    def _grant_card(tree, grant: dict, a, made: str, holders: dict) -> dict:
        """What the case page says about the grant an ask needs, so it can be decided on sight
        (Petar, 15 October 2026, fr_bfda0e144e7c: "its name, canonical name (you would create,
        or the one we are expanding), description in general what this grant would be showing
        normally, if it is under another grant or not"). `kind` is what happens to it: "new"
        (made on its own), "sub" (made under another), "expand" (an existing grant widened),
        "exists" (there already), "made" (set up from this case; `made` says how) or "limit"
        (no grant lifts it). `canonical` is the name of the grant that ends up covering the ask,
        `path` the grants above it, `tools` what it lets Rouh use, `prompt` and `addition` its
        words for the reading: what it says now, or would be made with, and what would be
        added; and for a proposal `why_new`, why no grant there is covers it, and `nearest`,
        the grant that comes closest."""
        from . import grants

        state, key = grant["state"], grant["key"]
        new = dict(a.new_grant or {})
        target = str(new.get("target") or "")
        node_of = (lambda k: tree.nodes.get(tree.resolve(k)) if k else None)
        path_of = (lambda k: [tree.name(x) for x in reversed(tree.above(tree.resolve(k)))]
                   if k else [])
        out = {"made": made, "proposed": "", "addition": "", "tools_from": "",
               "prompt_kind": "", "path": [], "tools": [], "affects": [], "why_new": "",
               "nearest": "", "inbox": False}
        if state == "limit":
            return {**out, "kind": "limit", "canonical": ""}
        if state == "exists":
            node = node_of(key)
            kind = "made" if grant["set_up"] else "exists"
            tools = list(tree.tools_of(key))
            own = tuple(node.tools) if node is not None else ()
            return {**out, "kind": kind, "canonical": grant["name"], "path": path_of(key),
                    "inbox": node is not None and node.holding == grants.INBOX,
                    "tools": tools,
                    "tools_from": tree.name(tree.parent_of(key)) if tools and not own else "",
                    "prompt_kind": "now", "affects": holders.get(tree.resolve(key), [])}
        # A proposal in words, from before grants were data (CAPABILITIES.md): nothing is made
        # from words now, so it is allowed once, given a grant there is, or not.
        if not str(new.get("lifts") or ""):
            return {**out, "kind": "once", "canonical": "", "title": "", "description": "",
                    "prompt": ""}
        nearest = tree.resolve(str(new.get("nearest") or ""))
        out.update(why_new=" ".join(str(new.get("why_not") or "").split()),
                   nearest=tree.name(nearest) if nearest and node_of(nearest) is not None
                   and nearest != tree.resolve(target) else "")
        lifts = str(new.get("lifts") or "")
        suggestion = grant["suggestion"] if not lifts else "independent"
        if suggestion == "merge_into" and node_of(target) is not None:
            node = node_of(target)
            return {**out, "kind": "expand", "canonical": node.name,
                    "inbox": node.holding == grants.INBOX,
                    "proposed": grant["name"], "path": path_of(target),
                    "title": node.title_said, "description": node.description,
                    "prompt": node.prompt, "prompt_kind": "now",
                    "addition": str(new.get("prompt_addition") or new.get("prompt") or ""),
                    "tools": list(tree.tools_of(target)),
                    "affects": holders.get(tree.resolve(target), [])}
        if suggestion == "sub_grant_of" and node_of(target) is not None:
            return {**out, "kind": "sub", "canonical": grant["name"],
                    "path": path_of(target) + [tree.name(target)], "prompt_kind": "new",
                    "tools": list(tree.tools_of(target)), "tools_from": tree.name(target),
                    "affects": holders.get(tree.resolve(target), [])}
        if not lifts and ledger.one_off(new):
            # One case's sentence, no grant: allow it once, or give a grant there is or a new
            # category (Petar, 18 October 2026, fr_aa3ca23c06f7). Nothing of it is proposed.
            return {**out, "kind": "once", "canonical": "", "title": "", "description": "",
                    "prompt": ""}
        return {**out, "kind": "new", "canonical": grant["name"], "prompt_kind": "new",
                "tools": list((grants.LIFTS.get(lifts) or {}).get("tools") or [])}

    def queue(self, who) -> dict:
        """The cases page: those waiting for the owner in their group's queue, and the rest after."""
        cases = self.store.listing(who.user_id, who.org_id)
        people = {t.id: t for t in self.trust.all(who.user_id, who.org_id)}
        queues: dict[str, list] = {}
        recent = []
        from . import grants

        tree = grants.tree(who.org_id)
        for case in cases:
            contact = people.get(case.contact_id or 0)
            row = {"key": case.key, "who": case.sender_name, "address": case.sender,
                   "subject": case.subject, "stage": case.stage,
                   "stage_words": STAGE_WORDS.get(case.stage, case.stage),
                   "when": _stamp(case.created_at), "blocker": "", "outcome": case.outcome,
                   "pill": ("good" if case.stage in (DONE, JUNK_SPAM, MERGED) else
                            "bad" if case.stage == BLOCKED else
                            "warn" if case.stage in (AWAITING, JUNK_KEPT) else "busy")}
            if case.stage == AWAITING or case.stage in IN_FLIGHT:
                # What waits or works, as its own page says it now (D14, D17).
                state = self.state_of(who, case, contact=self.contact_of(who, case), tree=tree)
                row.update(stage=state.stage, stage_words=state.words, outcome=state.line,
                           pill=state.tone or "busy")
            if case.stage == AWAITING:
                name = (contact.group_name if contact and contact.group_name else
                        "Not on your Trusted contacts" if not case.contact_id else "No group")
                queues.setdefault(name, []).append(row)
            else:
                recent.append(row)
        ordered = sorted(queues.items(), key=lambda kv: (
            kv[0] in ("No group", "Not on your Trusted contacts"), kv[0].lower()))
        return {"queues": [{"name": k, "rows": v} for k, v in ordered],
                "waiting": sum(len(v) for v in queues.values()), "recent": recent[:50]}


def capability_grants_held(contact, tree) -> set:
    from . import capability_grants

    return capability_grants.held_keys(contact, tree)


def grants_limits_said(limit: str) -> str:
    from . import grants

    return grants.limits_said([limit]) if limit else ""


def grants_liftable(limit: str) -> bool:
    from . import grants

    return grants.liftable(limit)


def _follow_view(case) -> dict | None:
    """The corrections a case handed on, for its page: what, why, who has it, where it is."""
    follow = case.follow_up or {}
    if not follow.get("steps"):
        return None
    state = str(follow.get("state") or "")
    words = {"running": "The job fixing it is running.",
             "done": "The job finished its work, and the work was checked again with what it "
                     "reported.",
             "failed": "Not done: " + (str(follow.get("trouble") or "") or "the job failed") + "."
             }.get(state, state)
    jobs = [j for j in follow.get("jobs") or [] if isinstance(j, dict) and j.get("id")]
    wheres = {j.get("where") for j in jobs} or {WORKSPACE}
    who = ("An assistant job in your workspace" if wheres == {WORKSPACE} else
           "A server job, with admin rights" if wheres == {SERVER} else
           "An assistant job in your workspace and a server job")
    job = str(follow.get("job_id") or "")
    # Each job as the run register has it this instant, never as the case wrote it down when
    # it started it (D17): "running", "idle, waiting at its prompt", or "ended".
    now = {j["id"]: case_state.job_said(_job_status(str(j["id"]))) for j in jobs}
    if state == "running" and now and not any(w == "running" or w.startswith("saving")
                                              for w in now.values()):
        state = "stopped"
        words = ("Its job is not running now: " + "; ".join(
            f"job {j} is {w}" for j, w in now.items()) + ". Rouh takes what it reported and "
            "checks the work again within a minute.")
    return {"steps": follow.get("steps") or [], "who": who,
            "round": int(follow.get("round") or 1), "rounds": MAX_FIX_ROUNDS,
            "findings": str(follow.get("findings") or ""),
            "jobs": [{"id": j["id"], "link": f"/run/{j['id']}", "now": now.get(j["id"], ""),
                      "where": "your workspace" if j.get("where") == WORKSPACE else "the server"}
                     for j in jobs],
            "job": job, "job_link": f"/run/{job}" if job else "",
            "state": state, "state_words": words,
            "label": {"running": "Running", "done": "Done", "failed": "Not done",
                      "stopped": "Not running"}.get(state, state),
            "pill": {"running": "busy", "done": "good", "failed": "bad",
                     "stopped": "warn"}.get(state, ""),
            "report": str(follow.get("report") or ""),
            "when": _stamp(float(follow.get("at") or 0))}
