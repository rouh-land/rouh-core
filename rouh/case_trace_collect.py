"""An email case put together, step by step: its kept rows, events, approvals and model turns
matched to each other and set in order.

`build` is the whole trace the case page draws, with its chart (`rouh/case_trace_flow.py`), its
Step by step table (`rouh/case_trace_timeline.py`) and its diagnosis
(`rouh/case_trace_diagnosis.py`). Everybody else asks for it as `case_trace.build`.
"""
from __future__ import annotations

import re

from . import case_history as old
from . import mail_cases as mc
from .case_trace_checks import _name_grants
from .case_trace_diagnosis import _anomalies, diagnose
from .case_trace_flow import _flow
from .case_trace_requests import tool_names, turns_of
from .case_trace_steps import (_annotate, _approval, _first_route_step, _ledger_step, _reply_sent,
                               _review_step, _route_step, _sent_view, files_shown)
from .case_trace_timeline import timeline
from .case_trace_words import MODES, _clock, _icon_tip, _secs, _sentence

_TURN_STAGES = {"assessing": "assess", "working": "carry_out", "verifying": "verify"}


def _stage_at(events: list[dict], at: float) -> str:
    stage = ""
    for e in events:
        if e["at"] <= at:
            stage = e["stage"]
        else:
            break
    return stage


def _verdict(mode: str, report: dict | None) -> tuple[str, str]:
    """A turn's verdict in a word, and its colour on the page."""
    if not report:
        return "no report", "bad"
    outcome = str(report.get("outcome") or "")
    if mode == "verify":
        if report.get("verified") is True and outcome != "blocked":
            return "verified", "good"
        return f"{outcome or 'not'} · verified false", "bad"
    colour = {"done": "good", "needs_work": "good", "no_action": "good", "junk": "good",
              "waiting_on_job": RUNNING, "needs_approval": "warn", "blocked": "bad"}
    return outcome or "?", colour.get(outcome, "")


#: A step's status while it is still going: it has no verdict yet, so no colour.
#: `_runs` settles it into `run` ("running", or "done" once a later step followed).
RUNNING = "running"

#: The case's own stage while one of its turns is going, by the turn's mode.
_GOING = {"assess": mc.ASSESSING, "carry_out": mc.WORKING, "verify": mc.VERIFYING}


def _identity_line(ok: bool, said: str) -> str:
    """Gmail's check on the sender in one line: "DMARC passed", or what it saw instead."""
    said = (said or "").strip()
    if ok:
        return said[:1].upper() + said[1:] if said else "Confirmed"
    seen = re.search(r"\(([^()]*)\)\s*$", said)
    return "Not confirmed: " + (seen.group(1) if seen else said or "nothing was recorded")


def _runs(case, steps: list[dict], working: bool = False) -> None:
    """Each step's run state (not run, running, ran), and a colour only once it has a verdict.

    A step that was still going when it was written down (a re-read, a redo, your
    instruction, a job) is running only while it is the latest step and something of the
    case is really working now (D17): a case waiting for the owner, or one whose step was cut
    short, has nothing running, whatever its last step said when it was written. A turn with
    no report yet is running on the same terms, while the case is still in that turn's stage.
    """
    for i, step in enumerate(steps):
        last = i == len(steps) - 1
        step["run"] = "done"
        if step["status"] == RUNNING:
            if last and working:
                step["run"], step["status"] = "running", ""
            else:
                step["status"] = "good"
        elif (step["kind"] in _GOING and not step.get("report") and last and working
              and case.stage == _GOING[step["kind"]]):
            step["run"], step["status"], step["verdict"] = "running", "", "running"


def _event_kind(e: dict) -> str:
    """What one timeline event is, for grouping it into steps."""
    said, stage = e["said"], e["stage"]
    if said.startswith(mc.CaseDesk.FILES_SAID):
        return "files"
    if said.startswith(old.PREPARE_SAID):
        return "prepare"
    if said.startswith("Making it first did not get there"):
        return "prepare_failed"
    if stage == mc.NEW and said.startswith(("Email from", "Telegram message from",
                                            "Slack message from", "Message from")):
        return "received"
    if said.startswith((old.REREAD_SAID, old.REPREPARE_SAID)):
        return "reread"
    if said.startswith(mc.REDO_SAID):
        return "redo"
    if stage == mc.NEW:
        return "instruction"
    if (stage == mc.AWAITING and said.startswith("Waiting for your decision")) or \
            said.startswith("Your decision:"):
        return "asked"
    if said.startswith(("You approved", "You declined", "You decided")):
        return "decided"
    if said.startswith("Failed:"):
        return "failed"
    if stage == mc.BLOCKED or said.startswith(old.STOP_SAID):
        # Rouh stopping where it cannot go on is drawn where it stopped, as a block was; it
        # waits for the owner since 11 October 2026 (`CaseDesk._stop`).
        return "blocked"
    if said.startswith(("Replied", "The reply had already gone", "Answered on")):
        return "reply"
    if said.startswith((mc.FOLLOW_UP_SENT_SAID, mc.FOLLOW_UP_FAILED_SAID)):
        return "followup"
    if said.startswith("You were told") or said.startswith("Done; no note") or \
            said.startswith("You were sent a note") or said.startswith("No note could go"):
        return "told"
    if said.startswith("Inside what you granted") or said.startswith("Routine and inside"):
        return "routed"
    if said.startswith(("Handed to a server job", "Handed to you to decide",
                        "Sent back to be fixed", mc.LOOK_SAID)):
        return "handoff"
    if stage == mc.FOLLOW_UP or said.startswith(("Waiting for server job",
                                                 "Waiting for assistant job",
                                                 "The server job for it could not",
                                                 "The job to fix it could not")):
        return "followjob"
    if said.startswith("Only part of it could be proven"):
        return "honest"
    if said.startswith("Waiting for job") or (stage == mc.WAITING_JOB):
        return "job"
    if said.startswith("Verified:"):
        return "verified"
    if said.startswith("You asked Rouh to"):
        return "instruction"
    return ""


def _case_rounds(case, events: list, turns: list, turn_rows: list, report_rows: list,
                 trouble_rows: list, kept_since) -> list[dict]:
    """Match each kept or recovered round to its route, requests and report."""
    # Rounds: one per turn of the model. A kept turn row where there is one;
    # before those, a turn read back from the request log.
    rounds: list[dict] = []
    for i, row in enumerate(turn_rows):
        until = turn_rows[i + 1]["at"] if i + 1 < len(turn_rows) else float("inf")
        rounds.append({"mode": row["mode"], "attempt": row["attempt"], "at": row["at"],
                       "until": until, "kept": row["data"], "source": "kept"})
    for turn in turns:
        if kept_since is not None and turn["started"] >= kept_since - 1:
            continue
        stage = _stage_at(events, turn["started"])
        mode = _TURN_STAGES.get(stage, "")
        if not mode:
            continue
        rounds.append({"mode": mode, "attempt": 0, "at": turn["started"],
                       "until": float("inf"), "kept": None, "source": "log"})
    rounds.sort(key=lambda r: r["at"])
    # What an earlier reading was routed to, from what the case wrote down then.
    for r in rounds:
        if r["mode"] != "assess":
            continue
        for e in events:
            if not (r["at"] <= e["at"] < r["until"]):
                continue
            said = e["said"]
            got = ("approval" if said.startswith("Waiting for your decision") else
                   "granted" if said.startswith("Inside what you granted") else
                   "direct" if said.startswith("Routine and inside") else
                   "status" if said.startswith(old.STATUS_SAID) else
                   "nothing" if said.startswith("Nothing to do") else
                   "blocked" if e["stage"] == mc.BLOCKED else "")
            if got:
                r["route_then"] = got
                if got == "approval":
                    r["reasons_then"] = [said.removeprefix("Waiting for your decision: ")]
                break
    for r in reversed(rounds):
        if r["mode"] == "assess":
            r["last_assess"] = True
            break
    for i, r in enumerate(rounds):
        if r["source"] == "log":
            r["until"] = rounds[i + 1]["at"] if i + 1 < len(rounds) else float("inf")
    used_turns: set[str] = set()
    for r in rounds:
        r["turns"] = []
        for turn in turns:
            if turn["turn_id"] in used_turns:
                continue
            if r["at"] - 1 <= turn["started"] < r["until"]:
                r["turns"].append(turn)
                used_turns.add(turn["turn_id"])
        rep = next((t for t in report_rows if t["mode"] == r["mode"] and
                    r["at"] - 1 <= t["at"] < r["until"]), None)
        if rep is not None:
            r["report"], r["report_from"] = rep["data"].get("report"), "kept"
        else:
            kept = (case.assessment or {}).get(r["mode"])
            if kept and r["at"] - 1 <= float(kept.get("at") or 0) < r["until"]:
                r["report"], r["report_from"] = kept, "case"
            else:
                call = next((t["report_call"] for t in reversed(r["turns"])
                             if t["report_call"]), None)
                r["report"], r["report_from"] = (call, "model") if call else (None, "")
        r["trouble"] = [t["data"].get("trouble") for t in trouble_rows
                        if t["mode"] == r["mode"] and r["at"] - 1 <= t["at"] < r["until"]]

    return rounds


def _add_event_steps(case, events: list, approvals: list, file_rows: list,
                     sent_rows: list, steps: list, add) -> None:
    """Render the approvals and events between model rounds as their own steps."""
    # Approvals, and the events between the turns, as steps of their own.
    by_asked = {round(a.asked_at): a for a in approvals}
    for e in events:
        kind = _event_kind(e)
        if kind == "received":
            continue
        if kind == "asked":
            approval = next((a for a in approvals if abs(a.asked_at - e["at"]) < 5), None) \
                or by_asked.get(round(e["at"]))
            add("approval", e["at"], stage="approval", title="Asked you",
                status={"pending": "warn", "approved": "good", "declined": "bad",
                        "instructed": "info"}.get(getattr(approval, "status", ""), ""),
                summary=e["said"].removeprefix("Waiting for your decision: "),
                approval=_approval(approval, case.key) if approval else None,
                files=_approval(approval, case.key)["files"] if approval else [])
        elif kind == "files":
            row = min((t for t in file_rows), key=lambda t: abs(t["at"] - e["at"]),
                      default=None)
            add("files", e["at"], stage="carry_out", title="Files for the reply",
                status="good", summary=e["said"].removeprefix(mc.CaseDesk.FILES_SAID)
                .lstrip(", ").capitalize().rstrip("."),
                files=files_shown((row or {}).get("data", {}).get("files") or [], case.key))
        elif kind == "prepare":
            add("prepare", e["at"], stage="carry_out", title="Made first, then asked",
                status=RUNNING, summary=_sentence(e["said"].removeprefix(old.PREPARE_SAID)))
        elif kind == "prepare_failed":
            add("prepare_failed", e["at"], stage="carry_out", title="Making it first failed",
                status="bad", summary=e["said"])
        elif kind == "reread":
            add("reread", e["at"], stage="reread", title="Re-read", status=RUNNING,
                summary=e["said"])
        elif kind == "redo":
            add("redo", e["at"], stage="redo", title="Redo: a fresh attempt", status=RUNNING,
                summary=e["said"].removeprefix(mc.REDO_SAID).strip())
        elif kind == "instruction":
            add("instruction", e["at"], stage="instruction", title="You asked again",
                status=RUNNING, summary=e["said"])
        elif kind == "decided":
            add("decided", e["at"], stage="approval", title="You decided", status="good",
                summary=e["said"])
        elif kind == "job":
            add("job", e["at"], stage="job", title="Job", status=RUNNING, summary=e["said"])
        elif kind == "handoff":
            add("handoff", e["at"], stage="handoff", title="Handed on", status="warn",
                summary=e["said"])
        elif kind == "followjob":
            bad = "not done" in e["said"] or "could not be started" in e["said"]
            add("followjob", e["at"], stage="handoff",
                title="Read-back job" if "reads the work back" in e["said"] else
                "Fix job" if "assistant job" in e["said"] or "to fix it" in e["said"]
                else "Server job",
                status="bad" if bad else RUNNING, summary=e["said"])
        elif kind == "honest":
            add("honest", e["at"], stage="reply", title="Only what was proven",
                status="warn", summary=e["said"])
        elif kind == "reply":
            add("reply", e["at"], stage="reply", title="Reply", status="good",
                summary=e["said"], files=files_shown(case.approved_files or [], case.key),
                sent=_reply_sent(case, e, sent_rows))
        elif kind == "followup":
            add("followup", e["at"], stage="reply", title="Follow-up",
                status="bad" if e["said"].startswith(mc.FOLLOW_UP_FAILED_SAID) else "good",
                summary=e["said"].split(": \"", 1)[0] + ".")
        elif kind == "told":
            add("notify", e["at"], stage="notify", title="Told you",
                status="good" if not e["said"].startswith(("Done; no note", "No note")) else
                "warn", summary=e["said"])
        elif kind == "failed":
            add("failed", e["at"], stage="blocked", title="Failed, waits for your Redo",
                status="bad", summary=e["said"].removeprefix("Failed:").strip())
        elif kind == "blocked":
            held = e["said"].startswith(old.STOP_SAID)
            add("blocked", e["at"], stage="blocked",
                title="Stopped, waits for you" if held else "Blocked",
                status="warn" if held else "bad",
                summary=e["said"].removeprefix(old.STOP_SAID).removeprefix("Blocked: ").strip())
        else:
            steps.append({"kind": "_event", "at": e["at"], "event": e})


def build(case, store: mc.CaseStore | None = None, contact_now=None,
          working: bool | None = None, state=None) -> dict:
    """Every step of one case, matched to its model calls, with a diagnosis. For the page.
    `working` is whether anything of the case is really working this instant
    (`CaseDesk.live_of`); without it, only a case at a step in flight can be. `state` is the
    case's one state (`CaseDesk.state_of`), which the diagnosis says when it is given."""
    store = store or mc.CaseStore()
    uid, oid = case.user_id, case.org_id
    _name_grants(oid)
    events = store.events(uid, oid, case.id)
    traces = store.traces(uid, oid, case.id)
    approvals = store.approvals(uid, oid, case.id)
    notes = store.notes(uid, oid, case.id)
    every_turn = turns_of(case)
    # Taken first, from a copy: the steps below explain the kept rows in place, and the
    # Step by step table shows them only as they were kept.
    import copy

    kept_steps = timeline(copy.deepcopy(traces), every_turn)
    # The reply check is a model call of its own, not a turn: shown in the
    # route it fed (`_route_step`), never taken for a round's turn.
    turns = [t for t in every_turn if t["purpose"] not in ("reply_check", old.REVIEW_PURPOSE)]
    check_turns = [t for t in every_turn if t["purpose"] == "reply_check"]
    check_rows = [t for t in traces if t["kind"] == "reply_check"]
    # The word review is a model call of its own too, and a step of its own.
    review_turns = [t for t in every_turn if t["purpose"] == old.REVIEW_PURPOSE]
    review_rows = [t for t in traces if t["kind"] == "word_review" and t["mode"] != "trial"]
    first_rows = [t for t in traces if t["kind"] == "route_first"]
    trial_rows = [t for t in traces if t["kind"] == "word_review" and t["mode"] == "trial"]
    turn_rows = [t for t in traces if t["kind"] == "turn"]
    report_rows = [t for t in traces if t["kind"] == "report"]
    route_rows = [t for t in traces if t["kind"] == "route"]
    trouble_rows = [t for t in traces if t["kind"] == "trouble"]
    file_rows = [t for t in traces if t["kind"] == "files"]
    sent_rows = [t for t in traces if t["kind"] == "sent"]
    ledger_rows = [t for t in traces if t["kind"] == "ledger"]
    kept_since = turn_rows[0]["at"] if turn_rows else None

    rounds = _case_rounds(case, events, turns, turn_rows, report_rows, trouble_rows,
                          kept_since)

    steps: list[dict] = []
    counts: dict[str, int] = {}

    def add(kind: str, at: float, **fields) -> dict:
        counts[kind] = counts.get(kind, 0) + 1
        step = {"id": f"{kind}-{counts[kind]}", "kind": kind, "at": at, "when": _clock(at),
                "log": [], **fields}
        steps.append(step)
        return step

    email = case.email or {}
    add("received", case.created_at - 0.01, stage="received", title="Received",
        status=("good" if case.identity_ok else "bad" if case.route == "refused" else "warn"),
        email=email, channel=mc.channel_of(case), identity_ok=case.identity_ok,
        identity_said=case.identity_said, identity_line=_identity_line(case.identity_ok, case.identity_said))

    for r in rounds:
        mode = r["mode"]
        name, what = MODES.get(mode, (mode, ""))
        verdict, colour = _verdict(mode, r.get("report"))
        turn0 = r["turns"][0] if r["turns"] else None
        kept = r.get("kept") or {}
        brief = kept.get("brief") or (turn0["brief"] if turn0 else "")
        ended = max((t["ended"] for t in r["turns"]), default=r["at"])
        tools_offered = tool_names(turn0["tools_piece"]) if turn0 else []
        report = r.get("report") or {}
        step = add(mode, r["at"], stage=mode, title=name, what=what, status=colour,
                   verdict=verdict, attempt=r.get("attempt") or 0, source=r["source"],
                   brief=brief, kept=kept, report=report, report_from=r.get("report_from"),
                   turns=r["turns"], tools_offered=tools_offered,
                   took=_secs(ended - (turn0["started"] if turn0 else r["at"])),
                   cost=round(sum(t["cost"] for t in r["turns"]), 4),
                   model=(turn0 or {}).get("model", ""),
                   trouble=r.get("trouble") or [],
                   summary=str(report.get("summary") or "").strip())
        step["said_out"] = (str(report.get("blocker") or "") if report.get("outcome") ==
                            "blocked" or report.get("verified") is False else
                            str(report.get("evidence") or report.get("checked") or ""))
        if mode == "assess" and report:
            route_row = next((t for t in route_rows if r["at"] - 1 <= t["at"] < r["until"]),
                             None)
            # Routed the moment the report came: kept with it, or else just after
            # the request that made it, which is the turn's last.
            last_call = (r["turns"][-1]["calls"][-1]["at"] if r["turns"] and
                         r["turns"][-1]["calls"] else ended)
            check_row = next((t for t in check_rows if t["mode"] == "assess" and
                              r["at"] - 1 <= t["at"] < r["until"]), None)
            review_row = next((t for t in review_rows if t["mode"] == "assess" and
                               r["at"] - 1 <= t["at"] < r["until"]), None)
            first_row = next((t for t in first_rows if t["mode"] == "assess" and
                              r["at"] - 1 <= t["at"] < r["until"]), None)
            route_at = float(report.get("at") or last_call) + 0.001
            # With a word review: the route's first pass, the review, and the
            # route it went back to, each a step (Petar, 3 October 2026).
            if review_row is not None and first_row is not None:
                add("route", route_at - 0.0008, stage="route", title="Route",
                    **_first_route_step(case, report, first_row, contact_now,
                                        check_row=check_row, check_turns=check_turns))
            if review_row is not None:
                add("word_review", route_at - 0.0005, stage="word_review", title="Word review",
                    **_review_step(review_row, review_turns, trial_rows))
            final = _route_step(case, report, route_row, contact_now, r,
                                check_row=check_row, check_turns=check_turns,
                                review_row=review_row)
            if review_row is not None and first_row is not None:
                final["summary"] = final["summary"] or ("Back from the word review: the "
                                                        "route again, with its verdicts.")
                final["reply_check"] = None     # shown on the first pass, where it ran
                final["second_pass"] = True
            add("route", route_at, stage="route", title="Route", **final)
        if mode == "assess":
            row = next((t for t in ledger_rows if r["at"] - 1 <= t["at"] < r["until"]), None)
            if row is not None:
                add("ledger", float(row["at"]), stage="route", title="The ledger",
                    **_ledger_step(row, case))

    _add_event_steps(case, events, approvals, file_rows, sent_rows, steps, add)
    steps.sort(key=lambda s: (s["at"], 0 if s["kind"] != "_event" else 1))
    # Loose events belong to the step they happened in.
    out: list[dict] = []
    for step in steps:
        if step["kind"] == "_event":
            # A line its step's head already says word for word is not said twice.
            if out and " ".join(step["event"]["said"].split()) != " ".join(
                    str(out[-1].get("summary") or "").split()):
                out[-1]["log"].append({"when": _clock(step["event"]["at"]),
                                       "said": step["event"]["said"]})
            continue
        out.append(step)
    for step in out:
        step["note_count"] = sum(1 for n in notes if n["step"] == step["id"])
    # Every other message to the sender, word for word, on the step it went in.
    shown = {(one["message_id"], one["text"]) for step in out for one in step.get("sent") or []}
    for row in sent_rows:
        d = row.get("data") or {}
        if d.get("message_id") and (d.get("message_id"), d.get("text") or "") in shown:
            continue
        held = [step for step in out if step["at"] <= row["at"] + 0.5]
        if held:
            held[-1].setdefault("sent", []).append(_sent_view(row))

    _runs(case, out, case.stage in mc.IN_FLIGHT if working is None else working)
    for step in out:
        _annotate(step)
    anomalies = _anomalies(case, out)
    for step in out:
        step["icon_tip"] = _icon_tip(step["run"], step["status"])
    flow = _flow(case, out)
    diagnosis = diagnose(case, out, notes, state)
    diagnosis["anomalies"] = anomalies
    if anomalies and not diagnosis.get("step"):
        diagnosis["step"] = anomalies[0]["step"]
        diagnosis["headline"] = ("It ended, but a step went wrong on the way: "
                                 + anomalies[0]["title"].rstrip(".").lower() + ".")
        diagnosis["causes"] = anomalies[0]["causes"] + diagnosis["causes"]
    return {"steps": out, "flow": flow, "diagnosis": diagnosis,
            "timeline": kept_steps,
            "notes": [{**n, "when": _clock(n["at"])} for n in notes],
            "kept_since": _clock(kept_since) if kept_since else "",
            "cost": round(sum(t["cost"] for t in every_turn), 4),
            "requests": sum(len(t["calls"]) for t in every_turn)}
