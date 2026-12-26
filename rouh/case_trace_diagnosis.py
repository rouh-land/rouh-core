"""What went wrong with an email case: the step that stopped it, whether it looks like a false
alarm, and the likely causes with the files behind each.

`diagnose` reads the steps already put together, and `_anomalies` finds what should not have
happened on the way, even in a case that ended well. Used by `rouh/case_trace_collect.py`.
"""
from __future__ import annotations

import re

from . import case_history as old
from . import mail_cases as mc
from .case_trace_words import MODES, _first

_BLIND = re.compile(
    r"could(?: not|n't) (?:see|check|confirm|open|verify|look|load|reach)|"
    r"(?:not|never) (?:been )?(?:seen|proven|confirmed|checked)|nobody has seen|"
    r"sign(?:ed)?[- ]?in|log(?:ged)?[- ]?in|sign-in page|no (?:database|signed-in|tool|access)|"
    r"unable to|cannot (?:see|check|confirm|verify)|redirect", re.I)

_UNDONE = re.compile(r"was not done|not done|did not (?:move|do|check)|"
                     r"left for (?:you|the owner|(?-i:[A-Z][a-z]+))\b|"
                     r"outside (?:her|his|their) levels|none of the tools|no tool|"
                     r"database (?:write|change)", re.I)

#: Where each part of the pipeline is, for the brief and the causes.
FILES = {
    "brief_assess": "rouh/mail_cases.py: brief_assess (what a reading is told)",
    "brief_carry_out": "rouh/mail_cases.py: brief_carry_out (what the start is told)",
    "brief_verify": "rouh/mail_cases.py: brief_verify, until 12 October 2026 (what the verifier "
                    "was told; the gate no longer checks the work)",
    "route_for": "rouh/mail_cases.py: route_for (the code's routing, rule by rule)",
    "may_use": "rouh/mail_turn.py: MailTurn.may_use, MAY_USE, ASSESS_READS (the tools per mode)",
    "level_tools": "rouh/trusted.py: LEVEL_TOOLS, LEVELS, GRANT_COVERS (what each level adds)",
    "risk_floor": "rouh/trusted.py: _FLOOR and risk_floor (the word check on the email)",
    "word_review": "rouh/word_review.py: DEFAULT_PROMPT, flags_of, review (the model call on "
                   "the word check's flags); its saved settings are on its step",
    "reply_check": "rouh/mail_cases.py: check_reply, REPLY_CHECK_SYSTEM (the model call on the "
                   "reply); rouh/trusted.py: REPLY_RISKS, REPLY_COVERS, reply_net",
    "share_tool": "rouh/tools.py: ToolRegistry._share_granted_page and _read_granted_tasks",
    "case_reader": "rouh/mail_cases.py: case_reader, until 12 October 2026 (the check's reader "
                   "of the case's own task; gone with the check)",
    "case_report": "rouh/tools.py: ToolRegistry._case_report (the report's schema)",
    "desk": "rouh/mail_cases.py: CaseDesk (stages, retries, the sweep, the reply)",
    "trace": "rouh/case_trace.py (this page's steps and diagnosis)",
    "grants": "rouh/grants.py: the grants, the prompts the reading is given, the hard limits; "
              "Settings > Trusted contacts changes them",
}


def _cause(kind: str, title: str, detail: str, files: list[str], likely: bool = False) -> dict:
    return {"kind": kind, "kind_words": {"prompt": "Prompt", "tool": "Tool or permission",
                                         "code": "Code", "data": "Data"}[kind],
            "title": title, "detail": detail, "files": [FILES[f] for f in files],
            "likely": likely}


def _anomalies(case, steps: list[dict]) -> list[dict]:
    """Things in the steps that should not have happened, even in a case that ended well."""
    out = []
    since_route = None
    worked = False
    for step in steps:
        if step["kind"] == "route" and step.get("route") in ("granted",):
            since_route, worked = step, False
        elif step["kind"] == "decided" and "Rouh is doing it" in step.get("summary", ""):
            since_route, worked = step, False
        elif step["kind"] == "carry_out":
            worked = True
        elif step["kind"] == "verify" and since_route is not None and not worked:
            step["status"] = "warn" if step["status"] == "good" else step["status"]
            step["anomaly"] = ("No work turn ran in this round: the check was handed the work "
                               "report of an earlier round.")
            out.append({"step": step["id"], "title": "The work was skipped in this round",
                        "plain": step["anomaly"],
                        "causes": [_cause(
                            "code", "An earlier round's report was taken as this round's",
                            "_after_turn takes a report already on the case as this turn's. A "
                            "case read again from the start has to forget every turn's report "
                            "(_FRESH, fixed on 1 October 2026 in 1e6ba3bb). If this happened "
                            "after that fix, look for another path that moves a case back "
                            "without clearing assessment and work_report.", ["desk"],
                            likely=True)]})
            since_route = None
    for step in steps:
        if step["kind"] in MODES and not step.get("report") and step.get("turns"):
            out.append({"step": step["id"], "title": "A turn ended without a report",
                        "plain": "The model never called case_report in this turn.",
                        "causes": [_cause("prompt", "The turn did not report",
                                          "Read its transcript for why it stopped.",
                                          ["case_report", "desk"], likely=True)]})
    return out


def _verifier_stop(case, steps: list, blocked: dict, cause: dict, work, why: str,
                   out: dict) -> dict:
    """Explain what the verifier found, and whether that finding stopped the case."""
    out["step"], out["rerun"] = cause["id"], "verify"
    text = " ".join(str((cause["report"] or {}).get(k) or "")
                    for k in ("blocker", "checked", "evidence"))
    blind = bool(_BLIND.search(text))
    work_said = " ".join(str(((work or {}).get("report") or {}).get(k) or "")
                         for k in ("evidence", "checked", "proposed_action"))
    work_done = bool(work and (work["report"] or {}).get("outcome") == "done")
    undone = bool(_UNDONE.search(work_said + " " + text))
    # Petar, 6 October 2026: a contact's case page said the check failed
    # because of a message that came eleven hours later. What the check
    # found is its own report, and why the case stopped is the block's,
    # and the two are said apart. Something that happened between them -
    # a question to him, the work sent back - means the check did not stop
    # it: it was stopped later, for the block's own reason.
    finding = mc.findings_of(cause["report"] or {}) or _first(
        str((cause["report"] or {}).get("checked") or ""), 400)
    between = [s for s in steps if cause["at"] < s["at"] < blocked["at"]
               and s["kind"] in ("approval", "handoff", "followjob", "decided", "honest")]
    out["finding"], out["finding_step"] = _first(finding, 900), cause["id"]
    out["block_reason"] = _first(why, 900)
    if between:
        out["headline"] = ("The check found mistakes, and the case was stopped later, "
                           "for another reason.")
        out["plain"] = ("The check, a fresh turn that has to see the result before any "
                        "reply goes, said verified false, and what it found went on to "
                        f"be dealt with ({between[0]['title'].lower()}, "
                        f"{between[0]['when']}). The case was blocked after that, and "
                        "not by the check.")
    else:
        out["headline"] = "The verifier stopped it: it did not see the work done."
        out["plain"] = (
            "The work reported done" if work_done else "The work reported") + \
            ", then the verifier, a fresh turn that has to see the result before any " \
            "reply goes, said verified false. " + (
            "It could not look, rather than saw something wrong." if blind else
            "What it found is below, apart from why the case was blocked.")
    if between:
        lapsed = "lapsed" in why or "expired" in why
        out["false_alarm"] = "unlikely"
        out["signals"] = [s for s in (
            ("The check said verified false", True),
            ("What it found was sent on before the case stopped", True),
            ("An approval lapsed before you decided", lapsed)) if s[1]]
        out["causes"].append(_cause(
            "code", "It stopped after the check, not because of it",
            "Why it was blocked is the block's own reason, below what the check found. "
            "If the block was a question that lapsed, read the approvals for why.",
            ["desk"], likely=True))
        out["false_alarm_words"] = _FALSE_WORDS.get(out["false_alarm"], "")
        return out
    if blind and work_done:
        out["false_alarm"] = "partly" if undone else "likely"
        out["false_alarm_why"].append(
            "The work turn had already confirmed the result with its own tool "
            f"({_tools_said(work)}), and the verifier could not open the result "
            "the way the sender sees it, so it could not agree.")
    elif blind:
        out["false_alarm"] = "possible"
    else:
        out["false_alarm"] = "unlikely"
    if undone:
        out["false_alarm_why"].append(
            "But part of the approved action really was not done: the work said a "
            "step needed a tool its levels do not have. That part is a real gap, in "
            "the reading that proposed it.")
    out["signals"] = [s for s in (
        ("The verifier could not see the result as the sender would", blind),
        ("The work reported done", work_done),
        ("Part of the action needed a tool the levels do not have", undone),
        ("The case was inside a grant, so the verifier had only the levels' tools",
         case.route == "granted")) if s[1]]
    if blind:
        out["causes"].append(_cause(
            "tool", "The verifier has no way to see the result as the sender sees it",
            "In a case inside a grant the verifier has only the tools of the contact's "
            "levels (plus reading and web_fetch). A shared page sits behind the guest's "
            "sign-in, so web_fetch lands on the sign-in page, and nothing lets it read "
            "the share row or the page's comments. Give the verify mode a read-only "
            "check of a guest share (the share row, the page it resolves to, its "
            "comments) or count share_granted_page's own confirmation as evidence.",
            ["may_use", "level_tools", "share_tool"], likely=True))
        out["causes"].append(_cause(
            "prompt", "The verifier is asked for a check it cannot make",
            "brief_verify says to check it 'the way they would find it: open the "
            "page...'. For a signed-in guest page that is impossible with its tools, so "
            "a careful model blocks. Say which evidence is enough when the result is "
            "behind the guest's sign-in, and that a tool's own confirmation counts.",
            ["brief_verify"], likely=True))
    if undone:
        out["causes"].append(_cause(
            "prompt", "The reading proposed an action no tool of the levels can do",
            "brief_assess lets a reading propose any action under needs_work, and "
            "route_for checks only the levels it names, not whether the tools of "
            "those levels can do the action. A step like a database change then "
            "passes as granted, the work cannot do it, and the verifier blocks. Tell "
            "the reading the tools each level has, and to report needs_approval for "
            "anything beyond them.", ["brief_assess", "route_for", "level_tools"],
            likely=True))
    out["causes"].append(_cause(
        "data", "The result really is not there",
        "Read the work turn's tool results below: if a tool said it was done but the "
        "data says otherwise, the bug is in that tool or in the data it read.",
        ["share_tool"]))
    out["causes"].append(_cause(
        "code", "The report or its routing was read wrongly",
        "If the verifier's report says verified true and the case still blocked, or "
        "the wrong turn's report was taken, the bug is in the desk.",
        ["desk", "case_report"]))
    out["false_alarm_words"] = _FALSE_WORDS.get(out["false_alarm"], "")
    return out


def _stop(case, steps: list[dict], blocked: dict, *, current: bool = False) -> dict:
    """Why one block happened: the step behind it, false alarm or not, and the causes."""
    steps = [s for s in steps if s["at"] <= blocked["at"]]
    rounds = [s for s in steps if s["kind"] in MODES]
    last = {m: next((s for s in reversed(rounds) if s["kind"] == m), None) for m in MODES}
    out = {"step": "", "headline": "", "plain": "", "false_alarm": "", "false_alarm_why": [],
           "causes": [], "rerun": "", "signals": [], "blocked": blocked["id"],
           "when": blocked["when"]}
    why = ((case.blocker or str(((case.follow_up or {}).get("stop") or {}).get("why") or ""))
           if current else "") or blocked.get("summary", "")
    work = last["carry_out"]
    cause = rounds[-1] if rounds and blocked and rounds[-1]["at"] <= blocked["at"] else None
    # A decision that ended without the owner deciding it, after the last turn: the stop is the
    # decision's, not that turn's. Dismissed is what became of the ones that had run out of
    # time under the old 48-hour limit (migration 0106).
    asked = next((s for s in reversed(steps) if s["kind"] == "approval"), None)
    ended = (asked or {}).get("approval") or {}
    if asked is not None and (cause is None or asked["at"] >= cause["at"]) and \
            ended.get("status") in ("dismissed", "expired", "superseded"):
        out["step"], out["rerun"] = asked["id"], "assess"
        if ended["status"] == "superseded":
            out["headline"] = "Your decision lapsed before you made it."
            out["plain"] = _first(ended.get("why_invalid") or why, 500)
            out["causes"].append(_cause("code", "Something the decision was for changed",
                                        "A newer message, a new proposal, a file or what the "
                                        "contact may do. Redo starts it again.", ["desk"],
                                        likely=True))
        else:
            out["headline"] = "Your decision was dismissed."
            out["plain"] = ("It had run out of time under the old 48-hour limit, and on 8 "
                            "October 2026 the ones that had were closed rather than brought "
                            "back. Nothing was done and nothing was sent. Redo starts it again "
                            "if you want it.")
            out["causes"].append(_cause("code", "Closed without a decision",
                                        "Approvals no longer run out of time; this one had, "
                                        "before that changed.", ["desk"], likely=True))
        out["false_alarm_words"] = _FALSE_WORDS.get(out["false_alarm"], "")
        return out
    if cause is not None and cause["kind"] == "verify" and \
            (cause["report"] or {}).get("verified") is not True:
        return _verifier_stop(case, steps, blocked, cause, work, why, out)
    elif cause is not None and cause["kind"] == "carry_out":
        out["step"], out["rerun"] = cause["id"], "carry_out"
        out["headline"] = "The work could not be done."
        out["plain"] = "The turn doing the work reported blocked: " + _first(why, 400)
        text = str((cause["report"] or {}).get("blocker") or "")
        missing = bool(_UNDONE.search(text) or _BLIND.search(text))
        out["false_alarm"] = "possible" if missing else "unlikely"
        if missing:
            out["false_alarm_why"].append("It says it lacked a tool or a way to see, not "
                                          "that the thing asked for is wrong.")
        out["causes"] += [
            _cause("tool", "A tool or permission is missing for this level",
                   "Compare the tools offered to this turn (below) with what the action "
                   "needs.", ["may_use", "level_tools"], likely=missing),
            _cause("prompt", "The reading proposed more than the work may do",
                   "The action was proposed by the reading and routed as granted or "
                   "approved; the work turn is held to it exactly.",
                   ["brief_assess", "brief_carry_out"]),
            _cause("data", "What the action needed was not there",
                   "Read the tool results in the work turn.", ["share_tool"])]
    elif cause is not None and cause["kind"] == "assess":
        out["step"], out["rerun"] = cause["id"], "assess"
        out["headline"] = "The reading said it cannot go on."
        out["plain"] = "Rouh read the message and reported blocked: " + _first(why, 400)
        out["false_alarm"] = "possible"
        out["causes"] += [_cause("prompt", "The reading was too careful",
                                 "Read its brief and report below.", ["brief_assess"]),
                          _cause("data", "Something it needed to read was missing",
                                 "See its tool calls below.", ["share_tool"])]
    else:
        out["step"] = (blocked or {}).get("id", "")
        out["rerun"] = "assess"
        out["headline"] = "Rouh's code stopped it."
        out["plain"] = _first(why, 500)
        lapsed = "lapsed" in why or "expired" in why
        tries = "tried" in why and "never reported" in why
        out["false_alarm"] = "possible" if lapsed else "unlikely"
        if tries:
            out["causes"].append(_cause("code", "The turn never reported",
                                        f"{mc.MAX_ATTEMPTS} turns ended without "
                                        "case_report: read their transcripts below for "
                                        "an error or a turn that ran out of time.",
                                        ["desk", "case_report"], likely=True))
        if lapsed:
            out["causes"].append(_cause("code", "The approval lapsed before you decided",
                                        "Read the approvals below for why.", ["desk"],
                                        likely=True))
        if not out["causes"]:
            out["causes"].append(_cause("code", "A stage of the desk could not go on",
                                        "The block's own words say which.", ["desk"]))
    out["false_alarm_words"] = _FALSE_WORDS.get(out["false_alarm"], "")
    return out


_FALSE_WORDS = {"likely": "Looks like a false alarm", "partly": "Partly a false alarm",
                "possible": "Possibly a false alarm", "unlikely": "Looks like a real stop"}


def diagnose(case, steps: list[dict], notes: list[dict], state=None) -> dict:
    """Which step stopped the case, in plain words, whether it looks like a false alarm,
    the likely causes, and the step to mark and re-run. Earlier stops of the same case,
    each with its own reading, are in `earlier`.

    A case with a ledger is diagnosed from its ledger as it is judged now, and its headline is
    the case's one line (`case_state`, D14): never what an earlier route said of grants it may
    have been given since. `state` is that state when the caller has it."""
    blocks = [s for s in steps if s["kind"] == "blocked"]
    now_blocked = (case.stage == mc.BLOCKED or old.stopped(case)) and bool(blocks)
    out = {"state": case.stage, "step": "", "headline": "", "plain": "", "false_alarm": "",
           "false_alarm_why": [], "causes": [], "rerun": "", "signals": [],
           "earlier": [_stop(case, steps, b) for b in (blocks[:-1] if now_blocked else blocks)]}
    marked = [n for n in notes if n["kind"] in ("false_alarm", "real_problem")]
    if marked:
        out["marked"] = marked[-1]["kind"]

    from . import mail_ledger as ledger

    ledger_steps = [s for s in steps if s["kind"] == "ledger"]
    asks = list(state.asks) if state is not None else \
        ledger.rows(case.user_id, case.org_id, case.id)
    if ledger_steps or asks:
        out["step"] = (ledger_steps[-1]["id"] if ledger_steps else
                       next((s["id"] for s in reversed(steps)
                             if s["kind"] in ("route", "assess")), ""))
        out["headline"] = state.line if state is not None else ledger.why_line(
            asks, stage=case.stage, step_words=(
                mc.STAGE_WORDS.get(case.stage, case.stage) if case.stage in mc.IN_FLIGHT
                else ""))
        failed = [a for a in asks if a.status == ledger.FAILED and not a.possible]
        ready = [a for a in asks if a.possible]
        if ready and not failed:
            out["plain"] = "Ready to run: " + "; ".join(
                f"\u201c{a.named[:100]}\u201d failed, and a run does it: "
                f"{a.possible}" for a in ready[:3]) + "."
        if failed:
            out["plain"] = "What failed: " + "; ".join(f"\u201c{a.named[:100]}\u201d: {a.why}"
                                                      for a in failed[:3])
            out["causes"].append(_cause("tool", "The work or its check did not get there",
                                        "The work and the check are steps of their own below, "
                                        "with what each was given and said.",
                                        ["brief_carry_out", "brief_verify"], likely=True))
        elif any(a.status == ledger.WAITING for a in asks):
            out["plain"] = ("What waits needs a grant they do not hold, one there is not yet, "
                            "or a hard limit: only you decide it. If the reading mapped an ask "
                            "to the wrong grant, that is the step to mark.")
        out["false_alarm"] = "unlikely"
    elif now_blocked:
        out.update(_stop(case, steps, blocks[-1], current=True))
    elif case.stage == mc.AWAITING:
        route = next((s for s in reversed(steps) if s["kind"] == "route"), None)
        out["step"] = (route or {}).get("id", "")
        out["headline"] = "It is waiting for your decision."
        trail = (route or {}).get("trail") or (route or {}).get("replay") or []
        failed = [t for t in trail if t.get("ok") is False and t.get("rule") != "route"]
        words_only = [t for t in failed if str(t.get("rule", "")).startswith(("risk:", "ask:"))
                      and t.get("where") and "Rouh's reading" not in t.get("where")]
        by_reply = [t for t in failed if str(t.get("rule", "")).startswith("reply:")
                    and t.get("rule") not in ("reply:net", "reply:check")]
        other = [t for t in failed if t.get("rule") == "levels" and
                 {"other", old.OLD_CATCH_ALL} & set(t.get("outside") or [])]
        held_asks = [t for t in failed if str(t.get("rule") or "").startswith("ask#")]
        out["plain"] = "The route stopped at: " + "; ".join(
            _first(t["said"], 160) for t in failed[:4]) if failed else \
            "The route sent it to you: " + "; ".join(case.reasons or [])[:400]
        if words_only:
            out["false_alarm"] = "likely" if len(words_only) == len(failed) else "possible"
            out["false_alarm_why"].append(
                "A risk was flagged only by the word check, not by Rouh's reading, and the "
                "word review did not overrule it: "
                + ", ".join(f"{t['risk']} ({', '.join(t.get('words') or [])})"
                            for t in words_only) + ".")
            out["causes"].append(_cause(
                "prompt", "The word check is too broad, and the word review agreed with it",
                "The words that tripped it are listed in the route step, and what the word "
                "review said of each on its own step, where its model, reasoning and "
                "instructions can be changed and tried again. Or narrow the pattern, let a "
                "level cover the risk (GRANT_COVERS), or allow the topic for this contact on "
                "the Trusted contacts page (TOPICS).", ["word_review", "risk_floor",
                                                        "level_tools"], likely=True))
        if by_reply:
            out["false_alarm"] = out["false_alarm"] or "possible"
            out["causes"].append(_cause(
                "prompt", "The reply check says the reply gives something away",
                "Its sentence is in the route step, under What the reply gives away. If the "
                "reply only explains or quotes, tune REPLY_CHECK_SYSTEM; if it really gives "
                "it away, allow the topic for this contact (REPLY_COVERS) or edit the reply.",
                ["reply_check"], likely=len(by_reply) == len(failed)))
        if other:
            out["causes"].append(_cause(
                "prompt", "The reading used the old catch-all",
                "Until 11 October 2026 the reading could say answering takes something no grant "
                "covers, which nothing could grant, so the whole message waited. Read it again: "
                "it is now split into asks, and only those outside what they hold wait.",
                ["brief_assess"], likely=True))
            out["false_alarm"] = out["false_alarm"] or "possible"
        if held_asks:
            out["causes"].append(_cause(
                "tool", "Some of what they ask needs a grant they do not hold",
                "Each held ask is in the route step, under What they ask, ask by ask, with who "
                "stopped it and the grant proposed. Give or set up the grant in your decision, "
                "let it go just this time, or reject it. If they already hold a grant that "
                "covers it, say That was wrong.", ["grants", "route_for"],
                likely=False))
        if not out["causes"]:
            out["causes"].append(_cause("prompt", "It really needs you",
                                        "Every failing rule is in the route step.",
                                        ["route_for"]))
        out["false_alarm"] = out["false_alarm"] or "unlikely"
    elif case.stage in mc.CLOSED:
        out["headline"] = {mc.DONE: "Nothing went wrong: it was carried to its end.",
                           mc.JUNK_SPAM: "Read as junk and moved to Gmail spam.",
                           mc.JUNK_KEPT: "Read as junk; Gmail would not move it."}.get(
            case.stage, "Closed.")
        out["plain"] = case.outcome or ""
        if case.stage in mc.JUNKED:
            out["causes"].append(_cause("prompt", "If it was not junk",
                                        "The reading decides junk; see its report.",
                                        ["brief_assess"]))
    else:
        out["headline"] = f"In progress: {mc.STAGE_WORDS.get(case.stage, case.stage)}."
        out["plain"] = "This page follows it as it goes."
    out["false_alarm_words"] = _FALSE_WORDS.get(out["false_alarm"], "")
    return out


def _tools_said(step) -> str:
    names = [n for t in (step or {}).get("turns") or [] for n in t["tools_called"]
             if n != "case_report" and not n.startswith("tool_search")]
    return ", ".join(dict.fromkeys(names)) or "its report"
