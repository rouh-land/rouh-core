"""The genes nights built before Mutations, brought in once each (`bring_in`), and what is known of them."""
from __future__ import annotations

import logging

from .evolution_events import record
from .evolution_registering import clean_side, mutation_check
from .evolution_words import REVIEW, STATE_NAMES, _cut, _models, _now, _whose

log = logging.getLogger("rouh.evolution")

#: What Mutations knows about the genes nights 3 to 10 built, beyond the night's own row: its
#: kind (set when they were brought in, from each night's report), the sentence, where it shows,
#: how often its moment comes, and See it in use's steps (what counts as using it is its use
#: signals, in its code: `rouh/genes/signals.py`). The night's row gives the rest: what was built, Try this, what it saves, the screenshots and the report.
BROUGHT = {
    "meeting_prep": {
        "kind": "shows_up", "place": "brief", "rhythm": "weekly",
        "sentence": "Before a meeting with people from outside, the morning brief's opened meeting "
                    "and a Telegram an hour before say who is coming and the last emails with each.",
        "steps": ["A meeting with somebody from outside ‹company› is on today's or tomorrow's calendar.",
                  "Open it in the morning brief: a Before you meet box lists each outside guest.",
                  "For each: who they are from your contacts, and the last emails with them.",
                  "An hour before, one Telegram says who is coming and links to the brief."]},
    "receipts": {
        "kind": "ask_for", "place": "memory", "rhythm": "monthly",
        "sentence": "A Receipts page with every receipt and invoice in your mail, a month at a time, "
                    "and one zip of the month for the accountant.",
        "moment": "When the accountant asks for a month's receipts, open Receipts and download the month.",
        "words": "Press Receipts in the navigation's Memory group.",
        "steps": ["Press Receipts in the navigation's Memory group.",
                  "Pick a month: every receipt and invoice in your inbox and Rouh's, with amounts and PDFs.",
                  "Press Download for the accountant: one zip, every file named by date and sender.",
                  "Send the zip yourself; Rouh sends nothing."]},
    "meeting_brief": {
        "kind": "shows_up", "place": "brief", "rhythm": "weekly",
        "sentence": "Before a meeting with people from outside, one read of your mail, meetings, "
                    "Slack, contract and goals says what to do first and what to raise with whom.",
        "steps": ["A meeting with people from outside that you have emailed is coming up.",
                  "Rouh reads the mail with them, the contract or offer you have with their company and "
                  "your own company's goals, with one model call.",
                  "Open the meeting in the morning brief: what to do before it, what you promised first, "
                  "then what to raise with each person and why. Each point links to where it came from.",
                  "An hour before, it goes to Telegram, only when there is something to do or raise."]},
    "meeting_next": {
        "kind": "shows_up", "place": "decisions", "rhythm": "weekly",
        "sentence": "After each recorded meeting, the work it calls for is offered in Decisions, with "
                    "why, its task and when; Start begins a run briefed with the meeting.",
        "steps": ["A meeting is recorded in the meeting library.",
                  "Rouh reads its notes with your open tasks, and asks in Decisions under After meetings.",
                  "Each piece of work says why, the task it belongs to and when it is needed.",
                  "Start begins a run briefed with that piece and the meeting's notes; Not needed drops it."]},
    "raise_memory": {
        "kind": "invisible", "place": "brief", "rhythm": "weekly", "builds_on": "What to raise",
        "sentence": "What to raise also reads the earlier meetings with the same people, and keeps "
                    "every correction you make for every later meeting with them.",
        "steps": ["You correct something What to raise said about a company or a person.",
                  "Rouh keeps it as a fact about them and their company.",
                  "Before the next meeting with them, What to raise reads it with the mail and the "
                  "notes of earlier meetings, so you never correct the same thing twice."]},
    "mail_look": {
        "kind": "shows_up", "place": "decisions", "rhythm": "weekly",
        "sentence": "Every message held for your yes came with a second look in Decisions: which "
                    "reasons were real, and what you were really deciding.",
        "steps": ["A message was held for your yes.",
                  "Above Approve and Decline, a second look said which reasons were real.",
                  "Removed on 11 October 2026 by the rebuild of trusted contacts' mail."]},
    "answered_in_chat": {
        "kind": "shows_up", "place": "decisions", "rhythm": "weekly",
        "sentence": "A question waiting in Decisions that you already answered in a chat shows your "
                    "words, where and when, with Answer with that.",
        "steps": ["A question waits for you in Decisions.",
                  "You answered it in a chat, maybe days later and in other words.",
                  "Rouh reads it against what you said since, in the background.",
                  "In Decisions the question shows your words, the chat and when, with Answer with "
                  "that and Not this."]},
    "source_check": {
        "kind": "ask_for", "place": "pages", "rhythm": "weekly",
        "sentence": "A research page with footnotes has its sources read against what it says they "
                    "say when you press Check sources beside it, under Sources on its task's page.",
        "moment": "Before you pass a research page to someone, open its task and press Check sources beside it.",
        "words": "Open a task and press Check sources beside a page under its Sources.",
        "steps": ["Open a task: under Sources, every page in it with footnotes.",
                  "Press Check sources beside one: Rouh reads each of its sources against the "
                  "sentence the page cites it for, and nothing else is read.",
                  "Its Sources opens and fills in as it is read, with how many sources to look at.",
                  "Press a page there: each flagged source with what the page says and what the source "
                  "says; It holds keeps your word for good."]},
}


def _manifest_side(switch: str) -> dict:
    """What a gene's manifest says it touches, as an original gene's lists, when it has one."""
    from . import genes

    for m in genes.GENES:
        if m.get("switch") == switch:
            t = m.get("touches") or {}
            return {"does": m.get("title", ""), "changes": list(t.get("tables") or []),
                    "jobs": list(t.get("jobs") or []), "accounts": list(t.get("accounts") or []),
                    "reads": [], "sends": []}
    return {}


def _state_of_night(night, switch_row) -> tuple[str, str]:
    """Where a night's gene goes in Mutations, and why: from Petar's answer and its switch."""
    if night.verdict == "rejected":
        return "removed", "Rejected and undone"
    if night.switch and switch_row is None:
        return "removed", "Its code was taken out; it has no switch any more"
    if night.verdict == "accepted":
        return "kept", "Accepted before Mutations"
    if switch_row is not None and not switch_row.on and (switch_row.changed_by or "").startswith(
            "registered off"):
        # Asked about with nightly_decision after Mutations came: a candidate, off until kept.
        return "candidate", "Built, off until you keep it"
    if switch_row is not None and not switch_row.on:
        by = switch_row.changed_by or ""
        why = ("Turned off for now, in your words" if night.verdict == "other"
               else "Switched off in Settings, with no words" if by == "Settings"
               else f"Switched off ({by})" if by else "Switched off")
        return "off", why
    if night.verdict == "other":
        return "review_on", "Answered in your own words, still on"
    return "review_on", "On since it was deployed, not answered"


def bring_in(who) -> int:
    """The genes nights built before Mutations, brought in once each. Never changes a gene
    that is already there, so it can run any number of times. Returns how many it added."""
    m = _models()
    # bounded: the ids of the nights already brought in, one short column, one person's
    have = set(m.MutationsGene.objects.filter(**_whose(who)).exclude(night_id__isnull=True)
               .values_list("night_id", flat=True))
    added = 0
    # bounded: one row a night, one person's
    for night in m.NightlyFeatureNight.objects.filter(**_whose(who)).order_by("number"):
        if night.id in have or not night.feature:
            continue
        switch_row = (m.FeatureSwitch.objects.filter(org_id=str(who.org_id), name=night.switch).first()
                      if night.switch else None)
        state, why = _state_of_night(night, switch_row)
        if state in REVIEW:
            # Since 18 October 2026 a gene with no answer is on, on trial.
            state, why = "trial", "On by default, on trial"
            if night.switch:
                from . import switches

                switches.set_on(night.switch, True, by="Mutations: on by default, on trial",
                                org_id=str(who.org_id))
        known = BROUGHT.get(night.switch, {})
        original = _manifest_side(night.switch) or {"does": night.built}
        if not original.get("does"):
            original["does"] = night.built
        now = _now()
        g = m.MutationsGene.objects.create(
            **_whose(who), key=f"night-{night.number}", night_id=night.id, night=night.number,
            source="night", name=_cut(night.feature, 160), kind=known.get("kind", ""),
            kind_by="brought in" if known.get("kind") else "",
            sentence=known.get("sentence") or _cut(night.built, 400),
            moment=known.get("moment", ""), words=known.get("words") or _cut(night.try_it, 400),
            place=known.get("place", ""), builds_on=known.get("builds_on", ""),
            rhythm=known.get("rhythm", "weekly"), switch=night.switch or "",
            original=clean_side(original), observed={},
            checked=mutation_check(original, {}),
            screenshots=list(night.screenshots or []),
            steps=known.get("steps", []), report=night.report or "", saves=_cut(night.saves, 800),
            state=state, verdict=why, released_at=now, made_at=night.asked_at or night.started_at,
            updated_at=now, answered_at=night.decided_at,
            trial_started_at=now if state == "trial" else None)
        record(g, "brought_in", by="rouh", at=now,
               detail=f"Built by night {night.number} (run {night.run_id or 'unknown'}). "
                      f"Brought into Mutations as {STATE_NAMES[state].lower()}: {why}.")
        added += 1
    if added:
        log.info("brought %s nights' genes into Mutations for %s/%s", added, who.org_id, who.user_id)
    return added


def night_in_mutations(who, number) -> bool:
    """Whether a night's genes are kept by Mutations, which then asks about them instead of the
    night's own question (`decision_sources.NightlySource`)."""
    return _models().MutationsGene.objects.filter(**_whose(who), night=int(number)).exists()
