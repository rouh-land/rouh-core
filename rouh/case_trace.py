"""An email case, step by step, for debugging and tuning the pipeline that carried it.

Petar, 1 October 2026, about the case page: "I want to understand each check
that is executed, what was passed to it, what was decided, and why ... I want
to be able to read original prompts ... Most of the time it is not about
making a decision, it is about debugging the workflow and improving it. Most
will be false alarms, and fine tuning is the goal. So how do we understand
what went wrong, how do we fix it, and what do I tell another run to do."

So this module puts together, for one case (`rouh/mail_cases.py`):

- **Steps.** What happened, in order: the email received, every turn of the
  model (read, do the work, check the work) with what went in and what came
  out, the code's routing of each reading rule by rule, every approval, the
  reply, the note to the owner, the re-reads and the block. Each turn is matched
  to its model requests in `llm_requests` (the case has a chat of its own, and
  every request a turn makes carries that chat and the turn's id), so the
  prompts as sent - system prompt, brief, tools - are one press away, and
  every tool the model called is listed with what came back.
- **Where it is from.** Since 1 October 2026 each turn's brief, tools and
  levels, its report and the routing are kept as they happen
  (`MailCaseTrace`). Older cases have no such rows: their turns are read back
  from the request log and their reports from the model's own `case_report`
  calls in it, which is the same thing, said so on the page.
- **A diagnosis.** Which step stopped the case, in plain words, whether it
  looks like a false alarm and why, the likely causes - a prompt too strict, a
  tool or permission missing for the level, a code bug, a data problem - with
  the files and functions behind each (`diagnose`). Since 8 October 2026 a
  false alarm told to Fix starts the run that makes the change itself
  (`rouh/case_fixes.py`).
- **The owner's notes.** False alarms and real problems with their reasons, re-runs
  and their notes, questions and answers (`MailCaseNote`), kept for tuning and
  read by `manage.py case_notes`.

Every query names the case's person and organisation (`AGENTS.md`, "Whose data
is it"); a request row is only ever read under the case's own chat.

This module is the door to all of it, with every name the rest of Rouh asks for, and holds what
reads a finished trace: the message's files, a step as text, and the Ask box. The rest is by stage:
`case_trace_collect.py` puts the steps together (`build`), from the request log
(`case_trace_requests.py`) and what each step shows (`case_trace_steps.py`);
`case_trace_checks.py` explains a route rule by rule, `case_trace_timeline.py` is the Step by step
table, `case_trace_flow.py` the chart, `case_trace_diagnosis.py` the diagnosis, and
`case_trace_words.py` the page's words.
"""
from __future__ import annotations

import json

from . import mail_attachments
from .case_trace_checks import (  # noqa: F401 - named here for the rest
    _BY, CONCLUSIONS, GROUP_OF, GROUPS, REPLY_CHECK_SINCE, _SENTENCE_END, _STOPPED_BY, _WHERE,
    _ask_tip, _clean, _conclude, every_check, _explain, _explain_ask, _explain_levels,
    _explain_message_risk, _explain_reply_risk, _grant_name, _grant_names, _group_of, grouped,
    _knock_ons, log, _name_grants, _not_allowed_then, _snippet, _why_short)
from .case_trace_collect import (  # noqa: F401 - named here for the rest
    _GOING, RUNNING, _TURN_STAGES, _add_event_steps, build, _case_rounds, _event_kind,
    _identity_line, _runs, _stage_at, _verdict)
from .case_trace_diagnosis import (  # noqa: F401 - named here for the rest
    _BLIND, _FALSE_WORDS, FILES, _UNDONE, _anomalies, _cause, diagnose, _stop, _tools_said,
    _verifier_stop)
from .case_trace_flow import (  # noqa: F401 - named here for the rest
    BAND_GAP, BAND_MIN, COL_W, DECIDED, HEAD_H, LANE_H, RAIL_H, RESTARTS, WAIT_W, attempt_end,
    attempts_on_passes, _bell, _flow, _flow_bells, _flow_links, _notes_sent, _outcome, _pass_start,
    _position_passes, _told)
from .case_trace_requests import (  # noqa: F401 - named here for the rest
    _bodies, _money, request_for, _requests, _result_text, _text_of, tool_names, turns_of)
from .case_trace_steps import (  # noqa: F401 - named here for the rest
    REPORT_FIELDS, SENT_KINDS, _annotate, _approval, files_shown, _first_route_step, _ledger_step,
    _need_said, _reply_check_view, _reply_sent, _review_call, _review_step, _review_view,
    _route_step, _sent_view)
from .case_trace_timeline import (  # noqa: F401 - named here for the rest
    _CHECKS, _STEP_NAMES, _WHO, _decided_of_report, _model_at, timeline, _word_check_rows)
from .case_trace_words import (  # noqa: F401 - named here for the rest
    GLOSSARY, MODES, PIPELINE, RULE_TIPS, RULES, RUN_ICONS, TOLD_WHAT, TONES, _clock, _first, _hm,
    _icon_tip, _risk_name, _secs, _sentence, _span, _when_short, _words)


def files_read(case, trace: dict) -> list[dict]:
    """The email's files for the case page, each with whether Rouh opened it and how that went.

    Read off the trace's own tool calls (`read_mail_attachment`), so what the
    page says is what the model really did, not what it reported.
    """
    opened: dict[str, str] = {}
    for step in trace.get("steps") or []:
        for turn in step.get("turns") or []:
            for e in turn.get("transcript") or []:
                if e.get("kind") != "call" or e.get("name") != "read_mail_attachment":
                    continue
                part = str((e.get("input") or {}).get("part") or "")
                result = str(e.get("result") or "")
                went = ("error" if e.get("error") else "unread" if
                        "is attached to the email, but" in result else "read")
                if opened.get(part) != "read":
                    opened[part] = went
    out = []
    for one in mail_attachments.kept((case.email or {}).get("attachments")):
        went = opened.get(one["part"], "")
        out.append({**one, "kind": mail_attachments.kind_said(one["type"], one["name"]),
                    "size_said": mail_attachments.size_said(one["size"]),
                    "readable": mail_attachments.readable(one),
                    "went": went,
                    "went_said": {"read": "Rouh read it",
                                  "unread": "Rouh opened it and could not read its words",
                                  "error": "Rouh tried to open it and Gmail would not give it",
                                  }.get(went, "Rouh did not open it")})
    return out


def files_went_said(files: list[dict]) -> str:
    """What Rouh did with all of an email's files, when it did the same with each."""
    if len(files) == 1:
        return files[0]["went_said"]
    return {"read": "Rouh read them",
            "unread": "Rouh opened them and could not read their words",
            "error": "Rouh tried to open them and Gmail would not give them",
            }.get(files[0]["went"], "Rouh did not open them")


ASK_SYSTEM = """You help ‹owner› debug and tune Rouh's email case pipeline, from the page of one case.

How the pipeline works (rouh/mail_cases.py, MAIL.md, since 11 October 2026): every message from somebody other than ‹owner› is a case, and a case runs on its ledger (rouh/mail_ledger.py): one row per ask, each with the sender's quoted words, the grant it needs ("none" for an answer alone), a hard limit it touches, its status (allowed, waiting_for_owner, approved, declined, done, failed) and its evidence. A turn reads the message (assess) and reports with case_report: each ask mapped to exactly one existing grant, a proposed new grant, or a hard limit, and the friendly words of the answer. The model decides nothing: Rouh's code judges each ask from the grants the contact holds (mail_ledger.judge): held is allowed, not held, new or a hard limit waits for ‹owner› on its own; only ‹owner› declines. No word list, topic or model check decides anything any more (the old route, word check, word review, reply check and status check are gone; old cases still show them as they ran). Since 12 October 2026 the case is an entry gate only (MAIL.md D18): the start (carry_out) starts each allowed or approved ask as ordinary work - an assistant job, a Clockwork item, a task, a note kept - with only their grants' tools, a tool with a hard-limit effect (mail_turn.EFFECTS) only for an ask ‹owner› approved with that limit, and marks it started with its handle (MailAsk.work), or done when it was done at once. The gate then sends one message through the one outbox (rouh/mail_outbox.py): the model's answer and a status part the code writes from the ledger (mail_ledger.first_email) saying what is allowed and started and what needs ‹owner› and waits; one more per batch of ‹his› decisions (mail_ledger.decided_email). After the start the case never watches, checks, fixes or follows the work: each job sends its own result for the contact (its "For <name>:" part), grouped when several finish within minutes, and a Clockwork item sends at its time. Only a need nobody decided (a grant, a hard limit, a task they may not change) comes back, onto the very ask it stopped, which then waits for ‹owner›; it is never an ask of its own (MAIL.md D29). Older cases show the old check (verify) and its fix rounds as they ran. A case at rest (done, waiting for ‹owner›, declined) is never run again by itself: only ‹owner›'s Redo, or Approve and run on Decisions, runs it. Each case has one decision listing what waits, made again whenever the ledger changes. The same request on another channel within minutes, or a forward of a message already in a case, is attached to that case.

Answer from the trace below, which is the whole record of this case: each step's brief as sent, the tools offered, every tool call and its result, every report, the routing rule by rule. Be concrete: name the step, quote the words that matter, and when ‹he› asks how to fix something name the file and function and say what to change. Most stops ‹he› looks at are false alarms; help ‹him› tell which, and why. Plain words, short paragraphs, no em dashes. If the trace does not say, say so."""


def step_text(case, s: dict) -> str:
    """One step of a case's trace as text: for the Ask box, and for a link to the step read
    inside Rouh (`rouh/rouhlinks.py`)."""
    from .mail_alerts import checker

    out = [f"## {s['id']}: {s['title']} at {s['when']} [{s.get('run')}, "
           f"{s.get('status') or 'no verdict'}]"
           + (f" verdict {s['verdict']}" if s.get("verdict") else "")]
    if s["kind"] == "received":
        out.append(f"From {case.sender_name} <{case.sender}>. {checker(case.message_id)}'s check: "
                   f"{s.get('identity_line')} ({s.get('identity_said') or '?'}).")
    if s.get("summary"):
        out.append(f"Summary: {s['summary']}")
    if s["kind"] in MODES:
        out.append(f"Model: {s.get('model')}, took {s.get('took')}, cost ${s.get('cost')}")
        if s.get("tools_offered"):
            out.append("Tools offered: " + ", ".join(s["tools_offered"]))
        if s.get("brief"):
            out.append("Brief as sent:\n" + s["brief"][:12000])
        for t in s.get("turns") or []:
            for e in t["transcript"]:
                if e["kind"] == "call":
                    out.append(f"Tool call {e['name']}: {json.dumps(e['input'])[:3000]}")
                    if e.get("result"):
                        out.append(f"  result: {e['result'][:3000]}")
                elif e["kind"] == "said":
                    out.append(f"Said: {e['text'][:2000]}")
                elif e["kind"] == "thinking":
                    out.append(f"Thought: {e['text'][:1500]}")
        if s.get("report"):
            out.append("Report: " + json.dumps(s["report"], ensure_ascii=False)[:8000])
    if s["kind"] == "route":
        out.append(f"Route: {s.get('route')} (source {s.get('source')})")
        if s.get("conclusion"):
            out.append(f"Conclusion: {s['conclusion']['value']}. {s['conclusion']['why']}")
        for t in s.get("trail") or []:
            out.append(f"  rule {t.get('rule')} ok={t.get('ok')}: {t.get('said')}")
        for c in s.get("checks") or []:
            out.append(f"  check: {c}")
        for c in s.get("reasons") or []:
            out.append(f"  reason: {c}")
        if s.get("replay"):
            out.append(f"Replayed today: {s.get('route_now')}"
                       + (f" ({s['conclusion_now']['value']}. "
                          f"{s['conclusion_now']['why']})" if s.get("conclusion_now")
                          else ""))
            for t in s["replay"]:
                out.append(f"  rule {t.get('rule')} ok={t.get('ok')}: {t.get('said')}")
    if s.get("approval"):
        out.append("Approval: " + json.dumps(s["approval"], ensure_ascii=False)[:3000])
    for one in s.get("sent") or []:
        out.append(f"{one['kind_said']}, sent {one['when']} on {one['channel']} to "
                   f"{one['to_name'] or one['to']} <{one['to']}>, "
                   + (f"message id {one['message_id']}" if one["message_id"] else "no message id")
                   + ("" if one["ok"] else f", NOT sent: {one['error']}")
                   + (f"; written down in {one['log']}" if one.get("log") else
                      "; as the case's row keeps it" if one["source"] == "case" else "")
                   + ". Word for word:\n" + one["text"])
    for line in s.get("log") or []:
        out.append(f"  {line['when']}: {line['said']}")
    return "\n".join(out)


def trace_for_model(case, trace: dict) -> str:
    """The case's trace as text for the Ask box: everything but the system prompt itself."""
    email = case.email or {}
    head = [f"Case {case.key}: email from {case.sender_name} <{case.sender}>.",
            "Where it is now, from its ledger judged now: "
            + str(trace["diagnosis"].get("headline") or case.stage),
            f"Subject: {email.get('subject') or ''}", "Email body:",
            (email.get("body") or "")[:8000],
            "Files attached: " + ("; ".join(mail_attachments.line(f) for f in mail_attachments
                                            .kept(email.get("attachments")))
                                 or ("none" if "attachments" in email else
                                     "not recorded (a case from before 2 October 2026)")),
            "",
            "Diagnosis drawn by the page: " + json.dumps(
                {k: trace["diagnosis"].get(k) for k in ("headline", "plain", "false_alarm",
                                                        "false_alarm_why")},
                ensure_ascii=False)]
    notes = [f"- {n['when']} {n['kind']} {n['step']}: {n['text']}"
             + (f"\n  answer: {n['answer'][:1500]}" if n.get("answer") else "")
             for n in trace["notes"]]
    return "\n".join(head + ["", "# Steps"] + [step_text(case, s) for s in trace["steps"]]
                     + (["", "# ‹owner›'s notes on this case"] + notes if notes else []))


async def answer(cfg, who, case, trace: dict, question: str) -> str:
    """The owner's question about the case, answered with its whole trace in front of the model."""
    from . import llm

    body = trace_for_model(case, trace)
    earlier = [n for n in trace["notes"] if n["kind"] == "question" and n.get("answer")][-4:]
    messages = []
    for n in earlier:
        messages += [{"role": "user", "content": n["text"]},
                     {"role": "assistant", "content": n["answer"]}]
    messages.append({"role": "user", "content": question})
    # The trace rides in front of the first question, kept in the prompt cache,
    # so a second question about the same case is cheap.
    messages[0] = {"role": "user", "content": [
        {"type": "text", "text": "The case's trace:\n\n" + body,
         "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": messages[0]["content"]}]}
    # Either company's model, the one the Models page has for this (`rouh/llm.py`).
    try:
        got = await llm.ask("case_ask", system=ASK_SYSTEM, messages=messages, max_tokens=4000,
                            who=who, org_id=case.org_id, cfg=cfg, subject=f"mail case {case.id}",
                            read_only=True)
    except llm.Cannot as exc:
        raise RuntimeError(f"Rouh cannot answer here: {exc}.") from None
    return got.text.strip().replace("\u2014", "-") or "(no answer came back)"
