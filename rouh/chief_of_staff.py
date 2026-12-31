"""Mini Me: when Rouh has answered or work reports back in a chat, ‹his› likely next message is drafted for ‹him›.

‹owner›, 25 December 2026: "every time a tasks stops working - either completes or stops or struggles or
something else, I have to decide what to do and act on it." About fourteen pieces of work stop many times a
day, and each stop waits for ‹him›. So Rouh writes the message ‹he› would most probably send next, on ‹his›
side of the chat and plainly not sent, and ‹he› sends it, loves it, edits it, or writes ‹his› own. The same day
‹he› asked for it after every answer ("I would like the option to always have a drafted message. I can always ignore
it"), with a number for how good it is, and named its page Mini Me. In the code it is still `chief_of_staff`, the
name it had in the morning.

This file is what a draft is and what became of it: the settings, the cases, what ‹he› did, the page in
Settings. Making one is `rouh/chief_drafter.py`: for work, a run that uses the result, then one question that writes
the message, both apart from the worker whose result it is; for an answer in a chat, one question about the
conversation (`rouh/chief_talk.py`). How good they are is `rouh/chief_score.py`.

- **A draft is Rouh's words until ‹he› sends it.** It is never a message in the chat's record, so the model
  answering the chat never reads it. Sent, it is an ordinary message of ‹his›, by the same road as one ‹he›
  typed, because ‹he› pressed Send on those words.
- **A message sent for ‹him› is never ‹his› yes.** ‹owner›, 26 December 2026: "put an option set on default to OFF in
  settings - it posts the message instead of me if the condifence is higher than the bar." Off until ‹he› switches it on, and
  then only a draft at or above ‹his› bar (`rouh/chief_sure.py`), after `COUNT_SECONDS` in which ‹he› sees it coming and
  one press stops it, and at most `IN_A_ROW` without a word from ‹him›. It goes in as a note of Rouh's own software (`note_for`), so no turn it starts counts as the person's
  (`signups.PERSON_TURN`): money, sending, publishing, access, deleting and whatever cannot be undone still
  ask ‹him›, and a draft that touches any of those is never sent by itself (`may_send`).
- **One draft a chat.** A newer report replaces an older one's, and ‹his› own words, typed, spoken or from the
  phone, replace whatever was drafted.
- **What ‹he› thought of a draft goes to the drafter alone** (`feedback`, ‹his› ask of the same day). It is no
  message: the chat never sees it, nor the worker, and it says yes to nothing. ‹His› exact words stay with the
  draft they are about, the same moment is drafted again from them (`again_of`), and later drafts in every chat
  are written with them in front.
- **Nothing to do is an answer of its own** (`NOTHING`). ‹owner›, 26 December 2026: "when there is nothing to do, don't
  make it text to submission. Just put a label above the input. Keep feedback, correct instead of love it and no send."
  The drafter says so itself, as another outcome than a message, and it is refused while anything waits on ‹him›
  (`waits_on_him`). Such a case has no words; ‹his› Correct (`correct`) closes it, sends nothing and says yes to nothing.
- **What else ‹he› could say comes from the same drafter** (`others`). ‹owner›, 26 December 2026: "we currently have multiple
  things that do the same type of job ... all of those need to be unified in 1 feature, the mini me." So one question
  writes the draft and its other choices together, either/or or to add, and where Mini Me is on the replies an answer
  used to end with are not asked for, kept or drawn (`take_over`, `rouh/suggested_replies.py`). Pressing one only
  changes the words in the box; which ones went into ‹his› message is kept with the case (`took`).
- **Every case is kept whole** (`ChiefDraft`): what ‹he› was shown, what trying the result found, every idea
  with why it was kept or dropped, the draft, ‹his› choice, ‹his› final words, and a later undo. The notes on
  ‹his› taste (`ChiefTaste`) are only readings of single cases, each with ‹his› words it came from; the cases
  are the truth, so a better way of learning can read them all again. Nothing here claims more than that.
"""
from __future__ import annotations

import json
import logging
import re
import time

log = logging.getLogger("rouh.chief_of_staff")

GENE = "chief-of-staff"
PAGE = "/anatomy/behaviour/mini-me"
#: Where ‹his› choices are kept, in `user_settings`: {"on": bool, "when": "always" | "work", "auto": bool, "bar": 50..99}.
#: An older "limit" in there, from when it said how many in a row, turns nothing on.
SETTING = "chief_of_staff"
#: The most messages it ever sends in a row in one chat without a word from ‹him›, and for how long ‹he› sees one coming.
IN_A_ROW, COUNT_SECONDS = 3, 10.0
#: The confidence a draft needs to be sent by itself, and from which its circle is green: at first, and how far it moves.
BAR, BAR_LEAST, BAR_MOST = 95, 50, 99
#: When it drafts: after every answer in a chat, or only when work reports back.
WHEN = ("always", "work")
#: The most other choices shown beside a draft.
OTHERS_MOST = 6
#: How much of the end of a report is read for a question that only ‹he› can answer.
END_CHARS = 1200
#: The states with something on ‹his› side of the chat.
WAITING = ("trying", "writing", "ready")
#: What ‹he› can do with a draft on the screen, as the page names it.
CHOICES = ("sent", "loved", "edited", "picked")
#: The kind of a case where the drafter found nothing for ‹him› to do or say, and ‹his› press that says it was right.
NOTHING, CORRECT = "nothing", "correct"
#: The reports of work that stopped short: always ‹his› to decide about.
STOPPED = ("stalled", "needs_you", "unfinished", "cut_short")
#: How many of ‹his› last messages of the chat a case keeps, and how much of a report.
SAID_MOST, SAID_CHARS, REPORT_CHARS = 14, 2500, 12000
#: How many rows of a chat are read at a time, and at most, to find what was said among what tools gave back.
ROWS_BATCH, ROWS_MOST = 60, 900
#: The most ‹he› can say of one draft: kept whole or refused, never cut.
FEEDBACK_CHARS = 12000

#: The first words of a message sent for ‹him›, as the chat's record holds it. What comes after the first
#: blank line of the rest is the message itself (`sent_for`).
MARK = "[Rouh's software: sent for ‹owner› by Rouh, not by ‹him›."
_SENT_FOR = re.compile(r"^\[Rouh's software: sent for [^\n]*\]\n\n(?P<said>.+)\Z", re.S)

#: Words that keep a draft from being sent by itself, whatever the drafter said of it: money, sending or
#: publishing to people, access, deleting, and what cannot be undone. English and Bulgarian. It only ever
#: holds a draft back for ‹him›, so a false find costs one press.
_ASKS_HIM = re.compile(
    r"\b(pay|paid|payment|buy|purchase|order (it|this|that|one|the)|book (it|this|that|the)|refund|invoice|subscri\w*|"
    r"upgrade the plan|price|card|\d+\s?(eur|usd|euros?|dollars?|leva)|send (it|this|that|them|him|her|an?|the)|"
    r"e-?mail|reply to|post (it|this|that)|publish\w*|announce|tweet|share (it|this|that|with)|"
    r"invite|access|permissions?|password|sign (it|the|this|up)|contract|approv\w*|allow\w*|grant\w*|(un)?restricted|"
    r"tokens?|api key|transfer|charge|spend\w*|budget|decision|"
    r"delet\w*|remove (all|every)|wipe|drop the (table|database)|erase|cancel (the|my|our)|for good|irreversibl\w*)\b"
    r"|[€$£]\s?\d|плат[ие]|плащ|купи|куп[уя]|поръч|изпра[тщ]|прат[ия]|пращ|публикув|изтри|достъп|парол|договор|одобр|разреш|"
    r"превед|превод на|отмен|сподел|покан", re.I)
#: A draft that only says yes: what it says yes to is in what Rouh asked, not in its own words.
_YES = re.compile(r"^\W*(yes|yeah|yep|ok(ay)?|sure|go( ahead| on|\b)|do (it|that|both)|both|all of|the (first|second|third|last)|"
                  r"option|approved|confirmed|agreed|fine|perfect|great|да|добре|давай|ок|става|направи|съгласен)\b", re.I)


_PANEL = re.compile(r"\n\n\(Said in the Rouh side panel of my Chrome.*\Z", re.S)


def _m():
    from . import models

    return models


def _whose(who) -> dict:
    return {"org_id": str(who.org_id), "user_id": str(who.user_id)}


def owner():
    """The owner this Rouh belongs to, as every row is keyed, or None. Its chats are all ‹his›."""
    from . import relay
    from .tenancy import Tenancy

    try:
        user = relay.owner()
        return Tenancy().identity_of(str(user.pk)) if user is not None else None
    except Exception:  # noqa: BLE001 - nobody known: nothing is drafted
        log.exception("the owner could not be read")
        return None


def is_owner(who) -> bool:
    me = owner()
    return bool(me and who and str(getattr(who, "user_id", "")) == str(me.user_id))


# --- settings ---------------------------------------------------------------------------------


def _stored(who) -> dict:
    held = _m().UserSetting.objects.filter(**_whose(who), name=SETTING).values_list("value", flat=True).first()
    try:
        value = json.loads(held) if held else {}
    except (TypeError, ValueError):
        value = {}
    return value if isinstance(value, dict) else {}


def _on_at_first() -> bool:
    """On for the Creator Rouh's owner, who asked for it; off everywhere else until switched on."""
    from . import lean

    try:
        return lean.preset() == "creator"
    except Exception:  # noqa: BLE001 - not known is off
        return False


def settings(who) -> dict:
    """{"on", "when", "auto", "bar"} as they stand for ‹him›."""
    held = _stored(who)
    bar = held.get("bar")
    bar = bar if isinstance(bar, int) and not isinstance(bar, bool) else BAR
    on = held.get("on")
    return {"on": on if isinstance(on, bool) else _on_at_first(), "when": "work" if held.get("when") == "work" else "always",
            "auto": held.get("auto") is True, "bar": max(BAR_LEAST, min(BAR_MOST, bar))}


def put(who, on=None, when=None, auto=None, bar=None) -> dict:
    """Change any. Turning it off takes down what is being drafted."""
    held = _stored(who)
    if isinstance(on, bool):
        held["on"] = on
    if when in WHEN:
        held["when"], held["on"] = when, True
    if isinstance(auto, bool):
        held["auto"] = auto
    if isinstance(bar, int) and not isinstance(bar, bool):
        held["bar"] = max(BAR_LEAST, min(BAR_MOST, bar))
    _keep(who, held)
    take_over(who)
    return settings(who)


def _keep(who, held: dict) -> None:
    _m().UserSetting.objects.update_or_create(
        user_id=str(who.user_id), name=SETTING,
        defaults={"org_id": str(who.org_id), "value": json.dumps(held, sort_keys=True), "updated_at": time.time()})


def in_charge() -> bool:
    """Whether Mini Me writes the suggestions on this Rouh, so nothing else does (`rouh/suggested_replies.py`)."""
    who = owner()
    try:
        return who is not None and settings(who)["on"]
    except Exception:  # noqa: BLE001 - not known: the answer's own suggestions stay
        log.exception("whether Mini Me is on could not be read")
        return False


def take_over(who) -> None:
    """The rules that ask an answer for suggestions of its own, turned off on the Rules page while Mini Me is on and on
    again when it is turned off. Which ones it was that did it is kept with ‹his› choices (`replies_off`), so a rule
    ‹he› turns on or off ‹himself› afterwards stays as ‹he› left it. Never raises."""
    from . import rules, suggested_replies

    try:
        held, on = _stored(who), settings(who)["on"]
        if on and not held.get("since"):
            # From when on what Rouh reads of other people's words in a chat is noted (`outside_read`).
            held["since"] = time.time()
            _keep(who, held)
        done = held.get("replies_off")
        if not on and done is None:
            return
        ds = rules.master(str(who.user_id), str(who.org_id))
        if ds is None:
            return
        done = done if isinstance(done, list) else []
        # One that came later, with newer defaults, is taken over as well.
        refs = [r for r in (f"r:{r['id']}" for r in rules.rules(ds) if suggested_replies.is_rule(r)) if r not in done] if on else done
        for ref in refs:
            rules.set_on(ds, str(who.org_id), ref, not on, by="Mini Me")
        if on:
            held["replies_off"] = done + refs
        else:
            held.pop("replies_off", None)
        if refs or not on:
            _keep(who, held)
    except Exception:  # noqa: BLE001 - looked at again at the next start
        log.exception("the rule for suggested replies could not be handed over")


def replaced_rules(ds: dict) -> set[str]:
    """The rules, by id, that are off in this Master only because Mini Me is on (`take_over`)."""
    held = _m().UserSetting.objects.filter(org_id=str(ds["org_id"]), user_id=str(ds["user_id"]), name=SETTING) \
        .values_list("value", flat=True).first()
    try:
        refs = json.loads(held).get("replies_off") if held else None
    except (TypeError, ValueError, AttributeError):
        refs = None
    return {str(ref).partition(":")[2] for ref in refs or []}


# --- a case -------------------------------------------------------------------------------------


def _rows(chat: str, *names: str):
    """The rows of a chat, newest first, a batch at a time and at most `ROWS_MOST`, without the ones that only
    carry what a tool gave back: those are kept as the person's too, and one answer can hold a hundred of them."""
    rows = (_m().TranscriptMessage.objects.filter(session_id=chat, live=True)
            .exclude(role="user", content__contains='"type": "tool_result"').order_by("-id"))
    last, seen = None, 0
    while seen < ROWS_MOST:
        batch = list((rows if last is None else rows.filter(id__lt=last)).values("id", "role", *names)[:ROWS_BATCH])
        yield from batch
        if len(batch) < ROWS_BATCH:
            return
        last, seen = batch[-1]["id"], seen + len(batch)


def his_own(text: str) -> str:
    """‹His› words alone: what the Chrome side panel adds under them about the open tabs is its own
    (`panel_chats._with_tab`, `_with_tabs`)."""
    return _PANEL.sub("", str(text or "")).strip()


def his_messages(chat: str, before: int | None = None, most: int = SAID_MOST) -> list[dict]:
    """What ‹he› said in this chat, oldest first: {"id", "text"}. Never a note, a notice, somebody else's
    words in a shared page's room, or a message sent for ‹him›."""
    from . import rooms
    from .memory import STOP_NOTE, _words

    out = []
    for r in _rows(chat, "content", "note", "notice"):
        if r["role"] != "user" or r["note"] or r["notice"] or (before is not None and r["id"] >= before):
            continue
        try:
            content = json.loads(r["content"])
        except (TypeError, ValueError):
            continue
        if rooms.room_of(content) is not None:
            continue
        text = his_own(_words("user", content))
        if not text or text == STOP_NOTE:
            continue
        out.append({"id": int(r["id"]), "text": text[:SAID_CHARS]})
        if len(out) >= most:
            break
    return out[::-1]


def wanted(chat: str) -> object | None:
    """Whose draft a report in this chat would be, or None when none is made here: it is off, the chat is an
    incognito one or a page's room other people write in, or ‹he› never said anything in it."""
    from . import incognito, rooms

    who = owner()
    if who is None or not chat or not settings(who)["on"]:
        return None
    if incognito.quiet(chat) or rooms.is_room(chat, who.user_id, who.org_id):
        return None
    return who if his_messages(chat, most=1) else None


def conversation(chat: str, most: int) -> dict | None:
    """The end of a chat as ‹he› reads it, when the last word in it is Rouh's: {"report_id", "first", "report",
    "talk": [{"who": "you" | "rouh", "text"}], "since", "files"}, `talk` being the `most` messages before that answer. None when
    there is nothing to reply to. `first` is the first row of the answer, which may be several, `since` when the oldest of
    it was said, and `files` whether any came with a file."""
    from . import rooms
    from .attachments import markers_in
    from . import plan_lines
    from .memory import STOP_NOTE, _words
    from .suggested_replies import split

    groups: list[dict] = []
    since, files = time.time(), False
    for r in _rows(chat, "content", "note", "notice", "ts"):
        if r["role"] not in ("user", "assistant") or (r["role"] == "user" and (r["note"] or r["notice"])):
            continue
        try:
            content = json.loads(r["content"])
        except (TypeError, ValueError):
            continue
        if rooms.room_of(content) is not None:
            continue
        if r["role"] == "assistant":
            content = plan_lines.split(content)[0]
        text = split(_words(r["role"], content))[0].strip()
        if r["role"] == "user":
            text = his_own(text)
        if not text or text == STOP_NOTE:
            continue
        by = "you" if r["role"] == "user" else "rouh"
        if groups and groups[-1]["who"] == by == "rouh":
            # One answer written in several rows, between its tools.
            groups[-1]["text"] = text + "\n\n" + groups[-1]["text"]
            groups[-1]["first"] = int(r["id"])
        else:
            if len(groups) > most:
                break
            groups.append({"who": by, "text": text, "id": int(r["id"]), "first": int(r["id"])})
        since, files = min(since, float(r["ts"] or 0)), files or bool(markers_in(content))
    if len(groups) < 2 or groups[0]["who"] != "rouh":
        return None
    return {"report_id": groups[0]["id"], "first": groups[0]["first"], "report": groups[0]["text"][-REPORT_CHARS:],
            "since": since, "files": files,
            "talk": [{"who": g["who"], "text": g["text"][:6000]} for g in groups[1:most + 1]][::-1]}


def begin(who, chat: str, report_id: int, *, run_id: str = "", title: str, report: str, reported: str,
          files=(), trying: bool = False, sha: str = "", page: str = "", talk=None, since: float = 0, with_files: bool = False):
    """A new case for a report just put in the chat, or for an answer of Rouh's (`talk`, the conversation before
    it). Whatever was waiting there for an older one gives way."""
    now = time.time()
    M = _m()
    M.ChiefDraft.objects.filter(**_whose(who), chat_id=chat, state__in=WAITING).update(
        state="superseded", acted_at=now)
    shown = {"title": title[:200], "report": report[:REPORT_CHARS], "files": [str(f) for f in files or ()][:40],
             "sha": str(sha or "")[:40], "page": str(page or "")[:300]}
    if talk is None:
        shown["said"] = his_messages(chat)
    else:
        shown.update(talk=talk, said=first_said(chat), since=since, with_files=with_files)
    return M.ChiefDraft.objects.create(**_whose(who), chat_id=chat, report_id=int(report_id), run_id=str(run_id or ""),
                                       reported=str(reported or ""), state="trying" if trying else "writing",
                                       shown=shown, moment="work" if talk is None else "talk",
                                       created_at=now)


def first_said(chat: str) -> list[dict]:
    """How ‹he› began this chat, as `his_messages` says one."""
    from . import rooms
    from .memory import _words

    for r in (_m().TranscriptMessage.objects.filter(session_id=chat, role="user", live=True, note=False, notice=False)
              .exclude(content__contains='"type": "tool_result"').order_by("id").values("id", "content")[:3]):
        try:
            content = json.loads(r["content"])
        except (TypeError, ValueError):
            continue
        text = "" if rooms.room_of(content) is not None else his_own(_words("user", content))
        if text:
            return [{"id": int(r["id"]), "text": text[:SAID_CHARS]}]
    return []


_NEEDS = re.compile(r"^\W{0,6}needs you\W{0,6}(?P<what>.*)$", re.I)


def waits_on_him(row) -> str:
    """What plainly waits on ‹him› in the report of this case, in a few words, or "": work that stopped short, or a
    "Needs you" that names anything but nothing (`run_report.REPORT_SHAPE`; a finished report has none). While there is any, a case is never one with
    nothing to do, whatever the drafter thought."""
    if row.reported in STOPPED:
        return "the work stopped before it finished"
    for line in str((row.shown or {}).get("report") or "").splitlines():
        found = _NEEDS.match(line.strip())
        if found and not re.match(r"nothing\b", found.group("what").strip(), re.I):
            return " ".join(line.split())[:300]
    return ""


def said_in(shown: dict) -> list[dict]:
    """What ‹he› had said in the chat, from a case of either kind, oldest first."""
    talk = [m for m in shown.get("talk") or [] if m.get("who") == "you"]
    first = [m for m in shown.get("said") or [] if not talk or str(m.get("text")) != str(talk[0].get("text"))]
    return [*first, *talk]


def waiting(chat: str) -> dict | None:
    """What stands on ‹his› side of this chat now, as the page draws it, or None."""
    row = (_m().ChiefDraft.objects.filter(chat_id=chat, state__in=WAITING).order_by("-id").first())
    return drawn(row) if row is not None else None


def drafted_under(chat: str, reports: list[int]) -> set[int]:
    """Which of these reports were answered with their draft: their suggested replies are over. Everywhere else they
    are read back, and the page keeps them out of sight only while a draft stands there (app/chief.js)."""
    from django.db.models import Q

    if not reports:
        return set()
    try:
        return set(_m().ChiefDraft.objects.filter(chat_id=chat, report_id__in=reports).filter(
            Q(state="auto") | Q(state="acted", choice__in=CHOICES))  # bounded: the reports on screen
                   .values_list("report_id", flat=True))
    except Exception:  # noqa: BLE001 - the replies are kept
        log.exception("which reports of %s were drafted for could not be read", chat)
        return set()


def drawn(row) -> dict:
    """{"id", "report", "state", "text"?, "nothing"?, "about"?, "again"?, "others"?, "score"?, "of"?}: `nothing` says there is
    no text because there is nothing for ‹him› to do or say. `about` is how many minutes
    the wait usually takes when work is tried first, `again` that it is written once more, from what ‹he› thought of
    the last one. `sure` is how likely ‹he› is to send this one as it stands, over `sure_of` cases, and `bar` from where that is
    enough; `sends_in` the seconds until it goes by itself, `waits` why it does not although it is sure enough. `others` is what else ‹he› could say, {"mode": "one" | "many", "options": [text]}; `score` how good the drafts have been, null before anything is known, over `of` replies."""
    out = {"id": int(row.id), "report": int(row.report_id), "state": row.state}
    if row.again_of:
        out["again"] = True
    if row.state == "ready":
        from . import chief_score

        out["text"] = row.draft
        if row.kind == NOTHING:
            out["nothing"] = True
        elif (row.others or {}).get("options"):
            out["others"] = row.others
        now = chief_score.accuracy(_Whose(row.org_id, row.user_id))
        out["score"], out["of"] = now["score"], now["n"]
        whose = _Whose(row.org_id, row.user_id)
        held = settings(whose)
        if row.confidence is None:
            # From before there was one: worked out now, and kept, so it never changes under ‹his› eyes.
            from . import chief_sure

            told = chief_sure.now(whose, row)
            type(row).objects.filter(id=row.id, confidence__isnull=True).update(**told)
            row.confidence, row.confidence_of = told["confidence"], told["confidence_of"]
        out["sure"], out["sure_of"], out["bar"] = row.confidence, row.confidence_of, held["bar"]
        if held["auto"] and row.confidence >= held["bar"] and row.kind != NOTHING:
            if row.send_at and not row.held:
                out["sends_in"] = max(1, round(row.send_at - time.time()))
            elif not row.held:
                out["waits"] = never_sent(row.kind, row.draft, row.needs_yes, row.reported, (row.shown or {}).get("report") or "",
                                          row.outside) or may_send(whose, row)
    elif row.moment == "work":
        out["about"] = usual_minutes(row)
    return out


class _Whose:
    """Whose a row is, where only the row is at hand."""

    def __init__(self, org_id: str, user_id: str) -> None:
        self.org_id, self.user_id = org_id, user_id


def usual_minutes(row) -> int:
    """How long a wait like this one has been taking, in whole minutes: the middle of the last nine."""
    rows = _m().ChiefDraft.objects.filter(org_id=row.org_id, user_id=row.user_id, ready_at__gt=0, moment="work")
    tried = row.state == "trying"
    rows = rows.exclude(try_run="") if tried else rows
    took = sorted((r - (c if tried else (t or c))) for c, t, r in
                  rows.order_by("-id").values_list("created_at", "tried_at", "ready_at")[:9])
    return max(1, round(took[len(took) // 2] / 60)) if took else (6 if tried else 1)


def files_said(records) -> list[dict]:
    """The files of a message as a case keeps them: {"name", "kind"}, never what is in them."""
    return [{"name": str(f.get("name") or "")[:200], "kind": str(f.get("kind") or "file")[:20]}
            for f in list(records or [])[:20] if isinstance(f, dict)]


def moved_on(chat: str, text: str, pick: dict | None = None, files=(), saw: dict | None = None) -> dict | None:
    """‹He› said something in this chat. The case waiting there is closed with what ‹he› did, and handed back
    as {"id", "choice", "try_run"}; None when nothing was waiting.

    `pick` is the page's: {"draft": id, "choice": "sent" | "loved" | "edited" | "picked", "took": [n]} when it was the draft
    that was sent, changed or added to, `took` being the other choices that are in the words, by their place in `others`:
    with any the case is "picked", also when ‹he› changed or loved it; without a pick, the words are ‹his› own, whatever they say. A press on a draft that has
    gone since (another device, an older copy of the page) is only ‹his› words, and closes nothing it did not come from.

    `files` are the records of what ‹he› attached. They change nothing about the choice or the score; a message that is
    only files answers the draft with nothing to compare (`file`).

    `saw` is the page's too, {"draft": id, "late": bool}: whether ‹he› was already writing when the draft came. A late one
    in the words is one ‹he› added to them (`added`); a late one that is not came too late, or was not wanted. Without it
    nothing is known of either, and nothing is guessed."""
    text = his_own(text)
    files = files_said(files)
    if not chat or not (text or files):
        return None
    M = _m()
    row = M.ChiefDraft.objects.filter(chat_id=chat, state__in=WAITING).order_by("-id").first()
    if row is None:
        return None
    took: list[int] = []
    choice = "before" if row.state != "ready" else "own" if text else "file"
    nothing = row.kind == NOTHING
    if isinstance(pick, dict) and row.state == "ready" and text and not nothing:
        try:
            same = int(pick.get("draft") or 0) == int(row.id)
        except (TypeError, ValueError):
            same = False
        if same and pick.get("choice") in CHOICES:
            choice = str(pick["choice"])
            options = len((row.others or {}).get("options") or [])
            took = sorted({i for i in pick.get("took") or [] if isinstance(i, int) and 0 <= i < options})
            if took:
                choice = "picked"
            if choice in ("edited", "picked") and text == row.draft.strip():
                choice, took = "sent", []
            elif choice in ("sent", "loved") and text != row.draft.strip():
                choice = "edited"
    late = None
    if isinstance(saw, dict) and row.state == "ready" and not nothing and isinstance(saw.get("late"), bool) and str(saw.get("draft")) == str(row.id):
        late = saw["late"]
    done = M.ChiefDraft.objects.filter(id=row.id, state=row.state).update(
        took=took, came_late=late, added=bool(late) and choice in CHOICES,
        state="acted", choice=choice, final_words=text[:20000], files=files, acted_at=time.time())
    return {"id": int(row.id), "choice": choice, "try_run": row.try_run} if done else None


def passed_by(since: float, most: int = 20) -> list[int]:
    """Drafts that gave way to a newer one although ‹he› had answered in between: a message that came in by a way
    nobody told the draft of. Each is closed with those words, as if they had been heard, and handed back by id."""
    from django.db.models import Q

    from .attachments import markers_in
    from .memory import _words

    M = _m()
    rows = list(M.ChiefDraft.objects.filter(state="superseded", choice="", ready_at__gt=0, feedback_at=0, acted_at__gt=since)
                .exclude(~Q(kind=NOTHING), draft="").order_by("-id").values("id", "chat_id", "ready_at", "acted_at")[:most])
    done = []
    for r in rows:
        said = (M.TranscriptMessage.objects.filter(session_id=r["chat_id"], role="user", live=True, note=False, notice=False,
                                                   ts__gt=r["ready_at"], ts__lt=r["acted_at"])
                .exclude(content__contains='"type": "tool_result"').order_by("id").values("content", "ts").first())
        try:
            content = json.loads(said["content"]) if said else ""
            text = his_own(_words("user", content)) if said else ""
        except (TypeError, ValueError):
            text = ""
        if text and M.ChiefDraft.objects.filter(id=r["id"], state="superseded").update(
                state="acted", choice="own", final_words=text[:20000], files=files_said(markers_in(content)), acted_at=said["ts"]):
            done.append(int(r["id"]))
    return done


def feedback(who, draft_id: int, words: str) -> dict | None:
    """‹He› said what ‹he› thought of a draft: {"chat", "again": the new case's id, 0 when none is written}, or None
    when there is no such draft of ‹his›.

    A draft still waiting closes with it, and the same moment is drafted again from the same report and the same
    try. Of one that is over (sent for ‹him›, or replaced while ‹he› was writing this) only the words are kept."""
    from django.db import transaction

    words = str(words or "").strip()[:FEEDBACK_CHARS]
    M = _m()
    now = time.time()
    with transaction.atomic():
        row = M.ChiefDraft.objects.select_for_update().filter(**_whose(who), id=int(draft_id), ready_at__gt=0).first()
        if row is None or not words:
            return None
        waiting_still = row.state == "ready"
        row.feedback = f"{row.feedback}\n\n{words}" if row.feedback else words
        row.feedback_at, row.read_at, row.scored_at, row.scored_by = now, 0, 0, ""
        if waiting_still:
            row.state, row.choice, row.acted_at = "acted", "feedback", now
        row.save(update_fields=["feedback", "feedback_at", "read_at", "scored_at", "scored_by", "state", "choice", "acted_at"])
        if not waiting_still or not settings(who)["on"]:
            return {"chat": row.chat_id, "again": 0}
        new = M.ChiefDraft.objects.create(
            **_whose(who), chat_id=row.chat_id, report_id=row.report_id, run_id=row.run_id, reported=row.reported,
            state="writing", shown=row.shown, found=row.found, moment=row.moment, again_of=row.id, created_at=now)
    return {"chat": row.chat_id, "again": int(new.id)}


def correct(who, draft_id: int) -> str | None:
    """‹He› pressed Correct: there was nothing for ‹him› to do. The case closes; the chat it is in is handed back, or None
    when no such case waits. It is no message, starts nothing, and is ‹his› yes to nothing but that."""
    rows = _m().ChiefDraft.objects.filter(**_whose(who), id=int(draft_id), state="ready", kind=NOTHING)
    chat = rows.values_list("chat_id", flat=True).first()
    return chat if chat and rows.update(state="acted", choice=CORRECT, acted_at=time.time()) else None


def tried_before(row) -> list:
    """The drafts of this same moment ‹he› gave feedback on, oldest first."""
    out, at = [], int(row.again_of or 0)
    while at and len(out) < 12:
        old = _m().ChiefDraft.objects.filter(org_id=row.org_id, user_id=row.user_id, id=at).first()
        if old is None:
            break
        out.append(old)
        at = int(old.again_of or 0)
    return out[::-1]


def sent_drafts(chat: str, rows: list[dict]) -> None:
    """Each message sent for ‹him› among these rows of the chat gets the draft it was, as `chief_sent`:
    {"draft", "said", "auto"}, `said` when ‹he› has given feedback on it, `auto` while more may be sent by themselves."""
    texts = {str(r.get("text") or "") for r in rows if r.get("sent_for")}
    if not texts:
        return
    who = owner()
    now = settings(who) if who is not None else {}
    still = bool(now.get("on") and now.get("auto"))
    held = {text.strip(): {"draft": int(i), "said": bool(at), "auto": still} for i, text, at in
            _m().ChiefDraft.objects.filter(chat_id=chat, state="auto", draft__in=texts)  # bounded: the messages on screen
            .order_by("id").values_list("id", "draft", "feedback_at")}
    for r in rows:
        if r.get("sent_for") and str(r.get("text") or "") in held:
            r["chief_sent"] = held[str(r["text"])]


def only_choices(row) -> bool:
    """Whether every line ‹he› sent was written by the drafter, at least one of them beside the draft and not in it."""
    options = (row.others or {}).get("options") or []
    if row.choice != "picked" or not row.took:
        return False
    ours = {line.strip() for text in [row.draft, *(options[i] for i in row.took if 0 <= i < len(options))]
            for line in text.splitlines()}
    return all(line.strip() in ours for line in row.final_words.splitlines())


def undone(chat: str, words: str, draft_id: int) -> None:
    """A later message of ‹his› took back what an earlier one of this chat asked for. One that Mini Me had sent by itself is a
    miss with that, in both numbers: until then nothing was known of it."""
    from . import chief_score

    M, now = _m(), time.time()
    M.ChiefDraft.objects.filter(id=draft_id, chat_id=chat, undone_at=0).update(undone_at=now, undone_words=str(words or "")[:4000])
    M.ChiefDraft.objects.filter(id=draft_id, chat_id=chat, state="auto", feedback_at=0).update(
        score=0, score_points=[], score_why="You took back what it said.", scored_by=chief_score.MEASURE, scored_at=now)


def edited_later(chat: str, message_id: int, new: str) -> None:
    """‹He› went back and changed a message ‹he› had sent from a draft: the draft was not it after all."""
    from .memory import _words

    held = _m().TranscriptMessage.objects.filter(session_id=chat, id=message_id).values_list("content", flat=True).first()
    try:
        old = _words("user", json.loads(held)).strip() if held else ""
    except (TypeError, ValueError):
        return
    row = _m().ChiefDraft.objects.filter(chat_id=chat, state="acted", undone_at=0).exclude(choice=CORRECT).order_by("-id").first()
    if old and row is not None and row.final_words.strip() == old and str(new or "").strip() != old:
        undone(chat, new, row.id)
        # So it is scored on what ‹he› came to say, and read again for what the draft missed.
        _m().ChiefDraft.objects.filter(id=row.id).update(
            final_words=str(new or "")[:20000], choice="edited" if row.choice in ("sent", "loved") else row.choice,
            score=None, scored_by="", scored_at=0, read_at=0, missed="", missed_why="")


# --- sending by itself ----------------------------------------------------------------------------


def sent_in_a_row(who, chat: str) -> int:
    """How many messages were sent for ‹him› in this chat since ‹he› last said something there."""
    last = his_messages(chat, most=1)
    since = 0.0
    if last:
        since = float(_m().TranscriptMessage.objects.filter(id=last[0]["id"]).values_list("ts", flat=True).first() or 0)
    return _m().ChiefDraft.objects.filter(**_whose(who), chat_id=chat, state="auto", acted_at__gt=since).count()


def never_sent(kind: str, draft: str, needs_yes, reported: str, report: str, outside: bool) -> str:
    """Why this draft is ‹his› to send whatever ‹he› allowed, or "", as the page says it. From what it says and what it
    answers alone; that a turn it starts can do none of these things is held apart from this (`rouh/chief_guess.py`)."""
    if kind == NOTHING or not str(draft or "").strip():
        return "There is nothing to send."
    if needs_yes:
        return "It touches something only you can say yes to."
    if reported in STOPPED:
        return "The work stopped before it finished, so what happens next is yours."
    if reported == "answer":
        return "The work was reading for you, so its words may come from other people."
    if outside:
        return "It follows something somebody else wrote."
    end = str(report or "")[-END_CHARS:]
    asked = [q for q in re.findall(r"[^.?!\n]*\?", end)] + [line for line in end.splitlines() if _NEEDS.match(line.strip())]
    if _ASKS_HIM.search(draft) or any(_ASKS_HIM.search(q) for q in asked) or (
            (kind == "answer" or _YES.match(draft)) and _ASKS_HIM.search(end)):
        return "It may be about money, other people, access, deleting or a decision."
    return ""


def may_send(who, row) -> str:
    """"" when this draft may go without ‹him› now, else the plain reason it waits."""
    held = settings(who)
    if not held["on"] or not held["auto"]:
        return "You have not let it send anything."
    if row.confidence is None or row.confidence < held["bar"]:
        return "It is not sure enough."
    if row.held:
        return "You stopped it."
    if row.again_of:
        return "You are saying what you think of it."
    why = never_sent(row.kind, row.draft, row.needs_yes, row.reported, (row.shown or {}).get("report") or "", row.outside)
    if why:
        return why
    if _read_outside(who, row):
        return "Rouh read something here that somebody else wrote."
    if _chat_now(row.chat_id).get("writing_at"):
        return "You have something of your own in the message box."
    if sent_in_a_row(who, row.chat_id) >= IN_A_ROW:
        return f"It has sent {IN_A_ROW} in a row without a word from you."
    return ""


def _chat_now(chat: str) -> dict:
    return _m().ChiefChat.objects.filter(chat_id=chat).values("outside_at", "writing_at").first() or {}


def _read_outside(who, row) -> bool:
    """Whether somebody else's words may be in what this draft was written from: Rouh read some while what the drafter was
    given was said, a file came with it, or it is from before that was kept track of. For finished work: the run read some
    through Rouh."""
    from . import untrusted

    shown = row.shown or {}
    if row.moment == "work":
        return _m().JobRequest.objects.filter(job_id=row.run_id, tool__in=list(untrusted.SOURCES)).exists() if row.run_id else False
    since = float(shown.get("since") or 0)
    return bool(not since or shown.get("with_files") or since < float(_stored(who).get("since") or time.time())
                or float(_chat_now(row.chat_id).get("outside_at") or 0) >= since)


def _mark(chat: str, **fields) -> None:
    who = owner()
    if chat and who is not None and settings(who)["on"]:
        _m().ChiefChat.objects.update_or_create(chat_id=chat, defaults={**_whose(who), **fields})


def outside_read(chat: str) -> None:
    """Rouh read something in this chat that somebody else wrote: a mail, a web page, a file. Never raises."""
    try:
        _mark(chat, outside_at=time.time())
    except Exception:  # noqa: BLE001 - the tool's answer matters more
        log.exception("what was read in %s could not be noted", chat)


def writing(chat: str, on: bool) -> None:
    """‹He› has words or files of ‹his› own in the box of this chat, or has none any more. It is kept, so nothing is sent over
    them after the page is closed either."""
    if on:
        _mark(chat, writing_at=time.time())
    else:
        _m().ChiefChat.objects.filter(chat_id=chat, writing_at__gt=0).update(writing_at=0)


def hold(who, draft_id: int) -> str | None:
    """‹He› touched this draft or pressed Stop: it is ‹his› to send now, for good. The chat it is in, or None when it is gone."""
    rows = _m().ChiefDraft.objects.filter(**_whose(who), id=int(draft_id), state="ready")
    chat = rows.values_list("chat_id", flat=True).first()
    return chat if chat and rows.update(held=True, send_at=0) else None


def unchecked(chat: str) -> list:
    """The messages Mini Me sent by itself in this chat that ‹he› has not spoken after yet, oldest first."""
    return list(_m().ChiefDraft.objects.filter(chat_id=chat, state="auto", read_at=0, feedback_at=0, undone_at=0,
                                               acted_at__gt=time.time() - 2 * 86400).order_by("-id")[:IN_A_ROW])[::-1]


def note_for(row, who=None) -> str:
    """The draft as the chat's own record takes it when it is sent for ‹him›: a note of Rouh's software."""
    from . import owner as owner_words

    return owner_words.say(
        f"{MARK} Mini Me drafts ‹his› next message and was sure enough of this one, so take it as the direction for this "
        "chat and act on it as far as it goes. It is not ‹his› word: it agrees to nothing. "
        "Paying, sending or publishing anything to other people, giving access, deleting and anything that cannot be "
        "undone still need ‹his› own answer in this chat; stop and ask ‹him› there.]", who) + "\n\n" + row.draft.strip()


def sent_for(text: str) -> str:
    """The message inside a note written by `note_for`, or ""."""
    found = _SENT_FOR.match(str(text or ""))
    return found.group("said").strip() if found else ""


# --- the page in Settings --------------------------------------------------------------------------


def page(who) -> dict:
    """Settings, Behaviour, Mini Me: the choices, how good the drafts are and where they fail, the newest cases, and
    the notes on ‹his› taste."""
    from . import chief_score, chief_sure

    out = {**settings(who), "mine": is_owner(who), "why_not": why_not(), **chief_score.numbers(who), "sure": chief_sure.page(who),
           "cases": chief_score.cases(who),
           "sent_for": _m().ChiefDraft.objects.filter(**_whose(who), state="auto").count()}
    out.update(taste(who))
    return out


def taste(who, before: int | None = None, most: int = 6) -> dict:
    """The notes, newest first, a page at a time: {"notes", "total", "more"}."""
    M = _m()
    rows = M.ChiefTaste.objects.filter(**_whose(who))
    total = rows.count()
    if before:
        rows = rows.filter(id__lt=int(before))
    got = list(rows.order_by("-id")[:most + 1])
    more, got = len(got) > most, got[:most]
    titles = dict(M.Chat.objects.filter(id__in={r.chat_id for r in got}).values_list("id", "title"))
    return {"total": total, "more": more, "notes": [
        {"id": int(r.id), "text": r.text, "quote": r.quote, "chat": r.chat_id if r.chat_id in titles else "",
         "title": titles.get(r.chat_id) or "", "wrong": r.wrong_at > 0} for r in got]}


def wrong(who, note_id: int, is_wrong: bool) -> bool:
    """‹He› says a note is wrong, or takes that back."""
    return bool(_m().ChiefTaste.objects.filter(**_whose(who), id=int(note_id)).update(
        wrong_at=time.time() if is_wrong else 0))


def why_not() -> str:
    """Why no draft can be written here now, in plain words, or "". Drafts are only ever made on the Claude plan
    already paid for, never on a key that costs per use."""
    from . import claude_plan

    from .chief_drafter import Desk

    if claude_plan.on() is False:
        return "Rouh writes them on your Claude plan, and Claude is not signed in on one."
    if time.time() < Desk.billed_until:
        return "Your Claude plan is used up for now, and Rouh writes them on nothing that costs extra."
    return ""


__all__ = ["CORRECT", "GENE", "NOTHING", "PAGE", "begin", "conversation", "correct", "drawn", "edited_later", "feedback", "his_messages", "in_charge", "is_owner", "hold", "may_send", "moved_on", "never_sent", "outside_read",
           "note_for", "said_in", "owner", "page", "put", "replaced_rules", "only_choices", "sent_drafts", "sent_for", "settings", "take_over", "taste", "tried_before", "undone", "waiting", "waits_on_him", "wanted", "writing", "wrong"]
