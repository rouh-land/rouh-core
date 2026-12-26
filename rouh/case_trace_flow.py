"""The swim-lane chart of an email case: a lane for each stage, a dot for each step, the passes
behind them, the lines between them and the bells of the notes the owner was sent.

`_flow` works out where everything goes and what it says, for `rouh/case_trace_collect.py`;
`attempts_on_passes` and `attempt_end` say for the case page which attempt each pass belongs to
and how an earlier one ended.
"""
from __future__ import annotations

import re
import time

from . import case_history as old
from . import mail_cases as mc
from .case_trace_words import (MODES, PIPELINE, TOLD_WHAT, _clock, _hm, _icon_tip, _span,
                               _when_short, _words)

#: Steps that start the case over rather than run in a stage: each begins a pass.
RESTARTS = ("reread", "redo", "instruction")

#: The chart's geometry, in pixels: a lane's height, the pass headers above the
#: lanes, a step's column, the column of a step that waited on the owner, a pass's
#: narrowest band, the gap between bands, and the rail of notes under the lanes.
LANE_H, HEAD_H, COL_W, WAIT_W, BAND_MIN, BAND_GAP, RAIL_H = 30, 58, 30, 96, 132, 6, 66


def _pass_start(step: dict, before: list[dict]) -> tuple[str, str]:
    """What started a pass, in a few words, and in full, from the step that started it."""
    said = " ".join(str(step.get("summary") or "").split())
    kind = step["kind"]
    if kind == "received":
        what = mc.CHANNELS.get(step.get("channel") or "email", ("Message",))[0]
        return f"{what} arrived", f"The {what.lower()} arrived, and its case was opened."
    if kind == "redo":
        lapsed = any(str(l.get("said", "")).startswith("The approval expired")
                     for s in before[-1:] for l in s.get("log") or [])
        said = said if said.startswith("Redo") else "Redo: " + said
        told = re.search(r"with your instructions: (.+?)\. Attempt \d+ is kept", said)
        short = "Redo after your decision lapsed" if lapsed else "Redo"
        if told:
            short += ": " + _words(told.group(1))
        return short, said
    if said.startswith(old.REREAD_SAID):
        who = re.search(r"what (.+?) may do", said)
        return f"You changed what {who.group(1) if who else 'they'} may do", said
    if said.startswith(old.REPREPARE_SAID):
        return "Read again to make it first", said
    told = re.match(r"You gave Rouh further instructions: (.+)", said)
    if told:
        return "You told Rouh: " + _words(told.group(1)), said
    again = re.match(r"You asked Rouh to ([^:.(]+)(.*)$", said)
    if again:
        what, note = again.group(1).strip(), again.group(2).strip().removeprefix(":").strip()
        note = note.removesuffix(".").removeprefix("(").removesuffix(")")
        what = "Try again" if what == "look at it again" else "You asked Rouh to " + what
        return what + (": " + _words(note) if note else ""), said
    if said.startswith("You let Rouh read your inbox"):
        return "You let Rouh read your inbox", said
    return _words(said, 8) or step.get("title") or "Started again", said


def _outcome(step: dict) -> str:
    """A step's outcome in a few words, for its dot's hover."""
    kind = step["kind"]
    if kind == "received":
        return step.get("identity_line") or "received"
    if kind in MODES:
        return step.get("verdict") or "no report"
    if kind == "word_review":
        return _words(step.get("summary") or "word review", 10)
    if kind == "route":
        c = step.get("conclusion") or {}
        return (c.get("value") or step.get("route") or "?").lower()
    if kind == "approval":
        a = step.get("approval") or {}
        return {"pending": "waiting on you", "approved": "approved", "declined": "declined",
                "instructed": "you gave instructions", "superseded": "withdrawn",
                "dismissed": "dismissed",
                "expired": "lapsed"}.get(a.get("status", ""), a.get("status") or "asked you")
    return _words(step.get("summary") or step.get("title") or "", 8)


#: What became of a decision Rouh asked for, by its approval's status
#: (`CaseStore.settle` and `CaseStore.void` are the only writers): the bell's
#: colour, and what it says. Superseded and expired were never decided by
#: the owner: a newer email in the thread, a new proposal, the contact's permissions
#: or a file changing, or Redo; why_invalid says which. Expired is history only:
#: the 48-hour limit approvals had until 8 October 2026, whose lapses were all
#: dismissed that day (migration 0106).
DECIDED = {
    "pending": ("wait", "Waiting on you"),
    "approved": ("approved", "You approved it"),
    "declined": ("declined", "You declined it"),
    "instructed": ("instructed", "You told Rouh to do something else"),
    "superseded": ("void", "It stopped holding before you decided"),
    "expired": ("void", "It ran out of time, under the old 48-hour limit"),
    "dismissed": ("void", "Dismissed"),
}


def _notes_sent(case) -> list[str]:
    """Every note that reached the owner's phone about this email, word for word, oldest first.

    The mail log keeps them one after another (`CaseDesk._seen`, `MailAlerts.happened`).
    """
    from .models import MailAlertSeen

    row = (MailAlertSeen.objects.filter(user_id=case.user_id, org_id=case.org_id,
                                        message_id=case.message_id).values("note").first())
    return [n.strip() for n in ((row or {}).get("note") or "").split("\n\n") if n.strip()]


def _told(case, steps: list[dict]) -> list[dict]:
    """The notes Rouh sent the owner about the case, as the case wrote them down.

    It asks him by Telegram when a decision waits (`CaseDesk._awaiting`), tells
    him once at the end (`_notify`), and when the case stops (`_block`, which
    writes no event of its own: its note is found in the mail log). A note that
    could not go is kept too, with why.
    """
    notes = _notes_sent(case)
    asks = [n for n in notes if n.startswith("Rouh needs your decision")]
    ends = [n for n in notes if n.startswith("Rouh finished")]
    stops = [n for n in notes if n.startswith("Rouh could not finish")]
    out: list[dict] = []
    approval = None
    for step in steps:
        kind, said = step["kind"], " ".join(str(step.get("summary") or "").split())
        if kind == "approval":
            approval = step
        if kind == "notify":
            ask = said.startswith(("You were sent a note with the link to decide",
                                   "No note could go to your phone"))
            if not ask and not said.startswith(("You were told", "Done; no note")):
                continue
            went = said.startswith(("You were sent a note", "You were told"))
            pool = asks if ask else ends
            text = pool.pop(0) if went and pool else (
                case.notified_text if went and not ask and not pool else "")
            out.append({"id": step["id"], "kind": "ask" if ask else "done", "at": step["at"],
                        "went": went, "why_not": "" if went else said.split(": ", 1)[-1],
                        "text": text, "approval": approval if ask else None,
                        "step": step["id"], "mark": True})
        elif kind == "blocked":
            why = said[:100]
            text = next((n for n in stops if n.split("'s email: ", 1)[-1][:100] == why[:100]
                         or n.split("'s email: ", 1)[-1].startswith(why[:60])), None)
            if text is None:
                continue
            stops.remove(text)
            out.append({"id": "told-" + step["id"], "kind": "stop", "at": step["at"],
                        "went": True, "why_not": "", "text": text, "approval": None,
                        "step": step["id"], "about": step["id"], "mark": False})
    return out


def _bell(note: dict, now: float) -> dict:
    """One note as its bell: status, the words under it, its hover and its card."""
    title = {"ask": "Asked you", "done": "Done", "stop": "Stopped"}[note["kind"]]
    step = note["approval"] or {}
    a = step.get("approval") or {}
    status, decision = ("told", "")
    decided, why, waited = "", "", ""
    if note["kind"] == "ask":
        status, decision = DECIDED.get(a.get("status", ""), ("void", a.get("status") or ""))
        if a.get("status") in ("approved", "declined", "instructed") and a.get("decided_at"):
            decided = a.get("decided") or ""
            waited = _span(a["decided_at"] - (a.get("asked_at") or note["at"]))
        elif a.get("status") == "pending":
            waited = _span(now - (a.get("asked_at") or note["at"]))
        why = a.get("why_invalid") or ""
    where = ("Your phone, by Telegram" if note["went"] else
             "Nothing reached your phone: " + (note["why_not"] or "it could not be sent"))
    line = f"{title}, {_when_short(note['at'])}, " + ("by Telegram" if note["went"] else
                                                       "not sent: " + note["why_not"])
    if decision:
        line += ". " + decision + (f" {_hm(a.get('decided_at'))}" if decided else "") + \
            (f", after {waited}" if decided and waited else "") + \
            (f", {waited} so far" if status == "wait" and waited else "") + \
            (f": {why}" if status == "void" and why else "")
    return {"id": note["id"], "kind": note["kind"], "status": status, "title": title,
            "label": f"{title}, {_hm(note['at'])}", "hover": line, "when": _clock(note["at"]),
            "went": note["went"], "where": where, "text": note["text"],
            "decision": decision, "decided": decided, "why": why, "waited": waited,
            "instruction": a.get("instruction") or "", "ask_step": step.get("id", ""),
            "step": note["step"], "mark": note["mark"],
            "title_long": {"ask": "Asked you to decide", "done": "Told you it was done",
                           "stop": "Told you it stopped"}[note["kind"]]}


def _position_passes(passes: list, waiting: bool, current: str) -> float:
    """Place each pass and its dots, allowing a wider column for a wait."""
    x = 0
    for p in passes:
        offsets, inner = [], 0.0
        for dot in p["dots"]:
            offsets.append(inner)
            inner += WAIT_W if dot.get("wait") else COL_W
        width = max(inner + 2 * 10 + (12 if p["dots"] and p["dots"][-1].get("wait") else 0),
                    BAND_MIN)
        first = x + (width - inner) / 2
        for dot, off in zip(p["dots"], offsets):
            dot["x"] = round(first + off + COL_W / 2, 1)
            dot["y"] = HEAD_H + dot["lane"] * LANE_H + LANE_H / 2
            dot["slot_end"] = round(first + off + (WAIT_W if dot.get("wait") else COL_W), 1)
        p.update(x=x, width=width, right=x + width, now=p is passes[-1],
                 waiting=waiting and p is passes[-1], current=p["start"] == current)
        x += width + BAND_GAP
    width = max(x - BAND_GAP, 0)

    return width


def _flow_links(steps: list, passes: list, dots: list) -> tuple[list, list, dict]:
    """Draw waits and the links that explain restarts, reviews and failed checks."""
    segs, waits = [], []
    by_step = {s["id"]: s for s in steps}

    def curve(x1, y1, x2, y2) -> str:
        mid = round((x1 + x2) / 2, 1)
        return f"M{x1} {y1} C{mid} {y1} {mid} {y2} {x2} {y2}"

    for i, a in enumerate(dots):
        b = dots[i + 1] if i + 1 < len(dots) else None
        start = a["x"]
        if a.get("wait"):
            if b is None or a["wait"]["open"]:
                end = passes[a["pass"] - 1]["right"] - 6
            elif b["pass"] == a["pass"] and b["lane"] == a["lane"]:
                end = b["x"] - 10
            else:
                end = a["slot_end"] - 8
            waits.append({"d": f"M{a['x'] + 10} {a['y']} H{end}", "open": a["wait"]["open"],
                          "label": a["wait"]["label"], "x": a["x"] + 12,
                          "y": a["y"] - 9})
            start = end
        if b is None:
            continue
        kind, why = "", ""
        if b["pass"] != a["pass"]:
            kind, why = "restart", passes[b["pass"] - 1]["said"]
        elif b["lane"] < a["lane"] and by_step[a["step"]]["kind"] == "word_review":
            # The word review's verdicts go back to the route, which runs again.
            kind = "review " + (by_step[a["step"]].get("status") or "warn")
            why = "Back to the route with the word review's verdicts: " + _words(
                by_step[a["step"]].get("summary") or "", 14)
        elif b["lane"] < a["lane"]:
            # Sent back: a check in this pass failed before the climb.
            mine = [by_step[d["step"]] for d in passes[a["pass"] - 1]["dots"]
                    if d["n"] <= a["n"]]
            failed = next((s for s in reversed(mine) if s["status"] == "bad" and
                           s["kind"] in ("verify", "prepare_failed", "followjob")), None)
            if failed is not None:
                kind = "back"
                if by_step[a["step"]]["kind"] in ("handoff", "followjob"):
                    why = "Checked again after it was handed on, because the check failed"
                elif failed["kind"] == "verify":
                    why = "The check sent it back: " + _words(
                        failed.get("said_out") or failed.get("verdict"), 14)
                elif failed["kind"] == "prepare_failed":
                    why = "Making it first failed, so it came back to you"
                else:
                    why = "The server job did not do it"
        if start != a["x"] and b["y"] == a["y"] and not kind:
            continue  # The wait itself reaches the next dot.
        segs.append({"d": curve(start, a["y"], b["x"], b["y"]), "kind": kind, "why": why})

    return segs, waits, by_step


def _flow_bells(case, steps: list, dots: list, before: dict, by_step: dict,
                now: float) -> tuple[float, list]:
    """Place each notification under its step and mark the card that belongs to it."""
    # The rail: a bell for every note, under the step it was about.
    rail_top = HEAD_H + len(PIPELINE) * LANE_H + 8
    bell_y = rail_top + 20
    dot_of = {d["step"]: d for d in dots}
    bells, taken, ends = [], {}, [-1e9, -1e9]
    for note in _told(case, steps):
        about = note.get("about") or (note["approval"] or {}).get("id") or \
            before.get(note["id"], "")
        dot = dot_of.get(about) or (dots[-1] if dots else None)
        if dot is None:
            continue
        bell = _bell(note, now)
        nudge = taken.get(dot["step"], 0)
        taken[dot["step"]] = nudge + 1
        bell.update(x=round(dot["x"] + nudge * 14, 1), y=bell_y, about=dot["step"],
                    from_y=dot["y"] + 10, current=False)
        half = len(bell["label"]) * 2.9 + 4
        row = 0 if bell["x"] - half > ends[0] + 4 else 1 if bell["x"] - half > ends[1] + 4 else 0
        ends[row] = bell["x"] + half
        bell["label_y"] = bell_y + 24 + row * 13
        bells.append(bell)
        if bell["id"] in by_step:
            by_step[bell["id"]]["bell"] = True  # Its card is the bell's, not a step's.

    return rail_top, bells


def _flow(case, steps: list[dict]) -> dict:
    """The swim-lane chart: one lane per stage, one dot per step, the passes behind them.

    Time runs left to right, one column per step in the order they happened.
    A step that starts the case over (`RESTARTS`) is no dot but the head of a
    new pass. A line joins the dots; where it climbs back to an earlier lane
    the case looped, and the segment says why: started over (a restart), or
    sent back by a check that failed in that pass. A climb with neither is the
    case's ordinary path (made first, then asked), drawn plain. A wait on
    the owner is a flat dotted stretch in Your decision, as long as it waited, and
    every note sent to them is a bell on the rail under the lanes, under the
    step it was about (Petar, 2 October 2026: a note is not a stage, and a
    lane for them made the case look as if it told him before it worked).
    """
    now = time.time()
    order = [key for key, _n, _w in PIPELINE]
    lane_of = {key: i for i, key in enumerate(order)}
    passes: list[dict] = []
    dots: list[dict] = []
    before: dict[str, str] = {}
    by_id = {s["id"]: s for s in steps}
    for n, step in enumerate(steps, 1):
        step["n"] = n
        if step["kind"] in RESTARTS or not passes:
            short, full = _pass_start(step, steps[:n - 1])
            passes.append({"n": len(passes) + 1, "start": step["id"], "label": short,
                           "said": full, "when": _when_short(step["at"]), "dots": []})
            if step["kind"] in RESTARTS:
                continue
        if step["kind"] == "notify":
            before[step["id"]] = dots[-1]["step"] if dots else ""
            continue
        if step["kind"] == "decided":
            # One dot per decision (Petar, 2 October 2026): his answer is the ask's
            # own dot, its card holds both, and the wait runs on from it.
            ask = next((d for d in reversed(passes[-1]["dots"]) if d.get("approval")), None)
            if ask is not None and not ask.get("decided"):
                ask["decided"] = step["id"]
                by_id[ask["step"]]["decision_step"] = step
                step["merged_into"] = ask["step"]
                continue
        lane = lane_of.get(step["stage"])
        if step["kind"] == "files" and dots and dots[-1]["lane"] == lane_of["verify"]:
            lane = lane_of["verify"]
        if lane is None:  # Blocked, and anything else with no stage: where it stopped.
            lane = dots[-1]["lane"] if dots else 0
        dot = {"step": step["id"], "n": n, "lane": lane, "pass": len(passes),
               "run": step["run"], "status": step["status"], "at": step["at"],
               "counts": step["kind"] != "blocked", "tip": step.get("icon_tip", ""),
               "label": f"{n} {'Blocked' if step['kind'] == 'blocked' else PIPELINE[lane][1]}: "
                        f"{_outcome(step)}"}
        if step["kind"] == "approval" and step.get("approval"):
            a = step["approval"]
            dot["approval"] = a
            tone, words = DECIDED.get(a["status"], ("void", a["status"]))
            dot["status"] = {"wait": "warn", "approved": "good", "declined": "bad",
                             "instructed": "info"}.get(tone, "")
            dot["asking"] = tone == "wait"
            dot["label"] = f"{n} Your decision: {words}" + (
                f": {a['why_invalid'].rstrip('.')}" if tone == "void" and a.get("why_invalid")
                else "")
            dot["tip"] = _icon_tip(step["run"], dot["status"])
        dots.append(dot)
        passes[-1]["dots"].append(dot)

    # How long each ask waited on the owner: to their decision, to whatever took its
    # place, or, while they have not decided, until now.
    for i, dot in enumerate(dots):
        a = dot.get("approval")
        if not a:
            continue
        asked = a.get("asked_at") or dot["at"]
        nxt = dots[i + 1] if i + 1 < len(dots) else None
        if a["status"] == "pending":
            dot["wait"] = {"open": True, "label": f"waiting {_span(now - asked)}"}
        else:
            end = a.get("decided_at") or (nxt["at"] if nxt else 0)
            if end and end > asked:
                dot["wait"] = {"open": False, "label": f"waited {_span(end - asked)}"}

    # Where the case is now: the decision it waits on, or else its latest step.
    waiting = case.stage == mc.AWAITING
    current = dots[-1]["step"] if dots else ""
    if waiting:
        current = next((d["step"] for d in reversed(dots) if d.get("approval")), current)

    width = _position_passes(passes, waiting, current)

    segs, waits, by_step = _flow_links(steps, passes, dots)

    rail_top, bells = _flow_bells(case, steps, dots, before, by_step, now)

    lanes = []
    for i, (key, name, what) in enumerate(PIPELINE):
        mine = [d for d in dots if d["lane"] == i]
        lanes.append({"key": key, "name": name, "what": what,
                      "count": sum(1 for d in mine if d["counts"]),
                      "step": mine[-1]["step"] if mine else "",
                      "y": HEAD_H + i * LANE_H, "mid": HEAD_H + i * LANE_H + LANE_H / 2})
    return {"lanes": lanes, "passes": passes, "dots": dots, "segs": segs, "waits": waits,
            "bells": bells, "told_what": TOLD_WHAT, "rail_top": rail_top,
            "current": current, "waiting": waiting, "width": width,
            "height": rail_top + RAIL_H, "head": HEAD_H, "lane_h": LANE_H}


def attempts_on_passes(flow: dict, steps: list[dict], earlier: list[dict], attempt_no: int,
                       events: list[dict]) -> list[dict]:
    """Each pass of the chart told which attempt it belongs to, and the events grouped by pass.

    Petar, 2 October 2026: the Earlier attempts section is gone, and what only
    it showed - how an attempt ended, the instructions it carried and was
    redone with, and what reached anybody outside - is a pass's summary, opened
    from its header on the chart (`pass-<n>`, and `attempt-<n>` for the first
    pass of an attempt, so old links still land). An attempt ends when Redo
    starts the next, so a pass belongs to the attempt that was open when it
    began; Redo's own pass starts the new one. Returns the events in their
    order, in runs of one pass each, for the Logs section.
    """
    by_id = {s["id"]: s for s in steps}
    ends = sorted(float(a.get("ended_at") or 0) for a in earlier)
    info = {a["number"]: a for a in earlier}

    def attempt_at(at: float, redo: bool = False) -> int:
        # Redo's step is written as the attempt it ends is frozen: it opens the next.
        return 1 + sum(1 for end in ends if end and at >= end - (1.0 if redo else 0.0))

    passes = flow.get("passes") or []
    for i, p in enumerate(passes):
        start = by_id.get(p["start"]) or {}
        n = min(attempt_at(start.get("at") or 0, start.get("kind") == "redo"), attempt_no)
        before = passes[i - 1]["attempt"] if i else 0
        p.update(attempt=n, card=f"pass-{p['n']}", first_of_attempt=n != before,
                 anchor=f"attempt-{n}" if n != before else "", earlier=info.get(n),
                 steps_n=len(p["dots"]),
                 span=(_when_short(p["dots"][0]["at"]) + (
                     f" - {_when_short(p['dots'][-1]['at'])}" if len(p["dots"]) > 1 else "")
                       if p["dots"] else ""))
    for i, p in enumerate(passes):
        nxt = passes[i + 1] if i + 1 < len(passes) else None
        p["last_of_attempt"] = nxt is None or nxt["attempt"] != p["attempt"]
        a = p["earlier"]
        hover = f"Pass {p['n']}, attempt {p['attempt']}: {p['label']}"
        if a and p["last_of_attempt"]:
            hover += f". Attempt {a['number']} ended: {attempt_end(a, short=True)}"
        elif not a:
            hover += ". The current attempt"
        p["hover"] = hover + ". Tap for its summary."

    groups: list[dict] = []
    starts = [((by_id.get(p["start"]) or {}).get("at") or 0, p) for p in passes]
    for e in events:
        at = e.get("at") or 0
        mine = next((p for t, p in reversed(starts) if at >= t - 0.001), None) or \
            (passes[0] if passes else None)
        key = mine["n"] if mine else 0
        if not groups or groups[-1]["pass"] != key:
            groups.append({"pass": key, "card": mine["card"] if mine else "",
                           "label": mine["label"] if mine else "",
                           "attempt": mine["attempt"] if mine else attempt_no,
                           "superseded": bool(mine and mine["earlier"]), "events": []})
        groups[-1]["events"].append(e)
    return groups


def attempt_end(a: dict, short: bool = False) -> str:
    """How an earlier attempt ended, in words, as the old Earlier attempts section said it."""
    if a.get("blocker"):
        return "blocked" if short else a["blocker"]
    if a.get("lapsed"):
        return "decision lapsed" if short else \
            "Waiting for your decision, which was not made in time."
    if a.get("withdrawn"):
        return "decision withdrawn by Redo" if short else \
            "Waiting for your decision, which you withdrew by pressing Redo; nothing was done on it."
    words = a.get("outcome") or a.get("end_words") or ""
    return str(a.get("end_words") or words).lower() if short else words
