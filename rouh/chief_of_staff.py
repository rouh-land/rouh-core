"""Chief of Staff: when work reports back in a chat, the owner's likely next message is drafted for ‹him›.

‹owner›, 25 December 2026: "every time a tasks stops working - either completes or stops or struggles or
something else, I have to decide what to do and act on it." About fourteen pieces of work stop many times a
day, and each stop waits for ‹him›. So Rouh writes the message ‹he› would most probably send next, on ‹his›
side of the chat and plainly not sent, and ‹he› sends it, loves it, edits it, or writes ‹his› own.

This file is what a draft is and what became of it: the settings, the cases, what ‹he› did, the page in
Settings. Making one is `rouh/chief_drafter.py`: a run that uses the result, then one question that writes
the message, both apart from the worker whose result it is.

- **A draft is Rouh's words until ‹he› sends it.** It is never a message in the chat's record, so the model
  answering the chat never reads it. Sent, it is an ordinary message of ‹his›, by the same road as one ‹he›
  typed, because ‹he› pressed Send on those words.
- **A message sent for ‹him› is never ‹his› yes.** Off until ‹he› allows it, and then only so many in a row.
  It goes in as a note of Rouh's own software (`note_for`), so no turn it starts counts as the person's
  (`signups.PERSON_TURN`): money, sending, publishing, access, deleting and whatever cannot be undone still
  ask ‹him›, and a draft that touches any of those is never sent by itself (`may_send`).
- **One draft a chat.** A newer report replaces an older one's, and ‹his› own words, typed, spoken or from the
  phone, replace whatever was drafted.
- **What ‹he› thought of a draft goes to the drafter alone** (`feedback`, ‹his› ask of the same day). It is no
  message: the chat never sees it, nor the worker, and it says yes to nothing. ‹His› exact words stay with the
  draft they are about, the same moment is drafted again from them (`again_of`), and later drafts in every chat
  are written with them in front.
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
PAGE = "/anatomy/behaviour/chief-of-staff"
#: Where ‹his› choices are kept, in `user_settings`: {"on": bool, "limit": 0..3}.
SETTING = "chief_of_staff"
#: The most messages it may ever send in a row without ‹him›.
LIMIT_MOST = 3
#: How sure a draft must be before it is sent by itself.
SURE_ENOUGH = 80
#: The states with something on ‹his› side of the chat.
WAITING = ("trying", "writing", "ready")
#: What ‹he› can do with a draft on the screen, as the page names it.
CHOICES = ("sent", "loved", "edited")
#: How many of ‹his› last messages of the chat a case keeps, and how much of a report.
SAID_MOST, SAID_CHARS, REPORT_CHARS = 14, 2500, 12000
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
    r"invite|access|permission|password|sign (it|the|this|up)|contract|approve[ds]?|"
    r"delet\w*|remove (all|every)|wipe|drop the (table|database)|erase|cancel (the|my|our)|for good|irreversibl\w*)\b"
    r"|[€$£]\s?\d|плати|купи|поръчай|изпрати|прати|публикувай|изтрий|достъп|парола|договор", re.I)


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
    """{"on", "limit"} as they stand for ‹him›."""
    held = _stored(who)
    limit = held.get("limit")
    limit = limit if isinstance(limit, int) and not isinstance(limit, bool) else 0
    on = held.get("on")
    return {"on": on if isinstance(on, bool) else _on_at_first(), "limit": max(0, min(LIMIT_MOST, limit))}


def put(who, on=None, limit=None) -> dict:
    """Change either. Turning it off takes down what is being drafted."""
    held = _stored(who)
    if isinstance(on, bool):
        held["on"] = on
    if isinstance(limit, int) and not isinstance(limit, bool):
        held["limit"] = max(0, min(LIMIT_MOST, limit))
    _m().UserSetting.objects.update_or_create(
        user_id=str(who.user_id), name=SETTING,
        defaults={"org_id": str(who.org_id), "value": json.dumps(held, sort_keys=True), "updated_at": time.time()})
    return settings(who)


# --- a case -------------------------------------------------------------------------------------


def his_messages(chat: str, before: int | None = None, most: int = SAID_MOST) -> list[dict]:
    """What ‹he› said in this chat, oldest first: {"id", "text"}. Never a note, a notice, somebody else's
    words in a shared page's room, or a message sent for ‹him›."""
    from . import rooms
    from .memory import STOP_NOTE, _words

    rows = _m().TranscriptMessage.objects.filter(session_id=chat, role="user", live=True, note=False, notice=False)
    if before is not None:
        rows = rows.filter(id__lt=before)
    out = []
    for r in rows.order_by("-id").values("id", "content")[:most * 3]:
        try:
            content = json.loads(r["content"])
        except (TypeError, ValueError):
            continue
        if rooms.room_of(content) is not None:
            continue
        text = _words("user", content).strip()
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


def begin(who, chat: str, report_id: int, *, run_id: str, title: str, report: str, reported: str,
          files=(), trying: bool = False, sha: str = "", page: str = ""):
    """A new case for a report just put in the chat. Whatever was waiting there for an older one gives way."""
    now = time.time()
    M = _m()
    M.ChiefDraft.objects.filter(**_whose(who), chat_id=chat, state__in=WAITING).update(
        state="superseded", acted_at=now)
    shown = {"title": title[:200], "report": report[:REPORT_CHARS], "files": [str(f) for f in files or ()][:40],
             "sha": str(sha or "")[:40], "page": str(page or "")[:300], "said": his_messages(chat)}
    return M.ChiefDraft.objects.create(**_whose(who), chat_id=chat, report_id=int(report_id), run_id=str(run_id or ""),
                                       reported=str(reported or ""), state="trying" if trying else "writing",
                                       shown=shown, created_at=now)


def waiting(chat: str) -> dict | None:
    """What stands on ‹his› side of this chat now, as the page draws it, or None."""
    row = (_m().ChiefDraft.objects.filter(chat_id=chat, state__in=WAITING).order_by("-id").first())
    return drawn(row) if row is not None else None


def drafted_under(chat: str, reports: list[int]) -> set[int]:
    """Which of these reports a finished draft stood under, waiting still or acted on: their suggested replies are
    not offered beside it. A draft that failed or was not ready leaves them."""
    if not reports:
        return set()
    try:
        return set(_m().ChiefDraft.objects.filter(chat_id=chat, report_id__in=reports, ready_at__gt=0)  # bounded: the reports on screen
                   .values_list("report_id", flat=True))
    except Exception:  # noqa: BLE001 - the replies are kept
        log.exception("which reports of %s were drafted for could not be read", chat)
        return set()


def drawn(row) -> dict:
    """{"id", "report", "state", "text"?, "about"?, "again"?}: `about` is how many minutes the wait usually takes,
    `again` that it is written once more, from what ‹he› thought of the last one."""
    out = {"id": int(row.id), "report": int(row.report_id), "state": row.state}
    if row.again_of:
        out["again"] = True
    if row.state == "ready":
        out["text"] = row.draft
    else:
        out["about"] = usual_minutes(row)
    return out


def usual_minutes(row) -> int:
    """How long a wait like this one has been taking, in whole minutes: the middle of the last nine."""
    rows = _m().ChiefDraft.objects.filter(org_id=row.org_id, user_id=row.user_id, ready_at__gt=0)
    tried = row.state == "trying"
    rows = rows.exclude(try_run="") if tried else rows
    took = sorted((r - (c if tried else (t or c))) for c, t, r in
                  rows.order_by("-id").values_list("created_at", "tried_at", "ready_at")[:9])
    return max(1, round(took[len(took) // 2] / 60)) if took else (6 if tried else 1)


def moved_on(chat: str, text: str, pick: dict | None = None) -> dict | None:
    """‹He› said something in this chat. The case waiting there is closed with what ‹he› did, and handed back
    as {"id", "choice", "try_run"}; None when nothing was waiting.

    `pick` is the page's: {"draft": id, "choice": "sent" | "loved" | "edited"} when it was the draft that was
    sent. A press on a draft that has gone since (another device, an older copy of the page) is only ‹his›
    words, and closes nothing it did not come from."""
    text = str(text or "").strip()
    if not chat or not text:
        return None
    M = _m()
    row = M.ChiefDraft.objects.filter(chat_id=chat, state__in=WAITING).order_by("-id").first()
    if row is None:
        return None
    choice = "own" if row.state == "ready" else "before"
    if isinstance(pick, dict) and row.state == "ready":
        try:
            same = int(pick.get("draft") or 0) == int(row.id)
        except (TypeError, ValueError):
            same = False
        if same and pick.get("choice") in CHOICES:
            choice = str(pick["choice"])
            if choice == "edited" and text == row.draft.strip():
                choice = "sent"
            elif choice != "edited" and text != row.draft.strip():
                choice = "edited"
    done = M.ChiefDraft.objects.filter(id=row.id, state=row.state).update(
        state="acted", choice=choice, final_words=text[:20000], acted_at=time.time())
    return {"id": int(row.id), "choice": choice, "try_run": row.try_run} if done else None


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
        row.feedback_at, row.read_at = now, 0
        if waiting_still:
            row.state, row.choice, row.acted_at = "acted", "feedback", now
        row.save(update_fields=["feedback", "feedback_at", "read_at", "state", "choice", "acted_at"])
        if not waiting_still or not settings(who)["on"]:
            return {"chat": row.chat_id, "again": 0}
        new = M.ChiefDraft.objects.create(
            **_whose(who), chat_id=row.chat_id, report_id=row.report_id, run_id=row.run_id, reported=row.reported,
            state="writing", shown=row.shown, found=row.found, again_of=row.id, created_at=now)
    return {"chat": row.chat_id, "again": int(new.id)}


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
    {"draft", "said"}, `said` when ‹he› has given feedback on it."""
    texts = {str(r.get("text") or "") for r in rows if r.get("sent_for")}
    if not texts:
        return
    held = {text.strip(): {"draft": int(i), "said": bool(at)} for i, text, at in
            _m().ChiefDraft.objects.filter(chat_id=chat, state="auto", draft__in=texts)  # bounded: the messages on screen
            .order_by("id").values_list("id", "draft", "feedback_at")}
    for r in rows:
        if r.get("sent_for") and str(r.get("text") or "") in held:
            r["chief_sent"] = held[str(r["text"])]


def undone(chat: str, words: str, draft_id: int) -> None:
    """A later message of ‹his› took back what an earlier one of this chat asked for."""
    _m().ChiefDraft.objects.filter(id=draft_id, chat_id=chat, undone_at=0).update(
        undone_at=time.time(), undone_words=str(words or "")[:4000])


def edited_later(chat: str, message_id: int, new: str) -> None:
    """‹He› went back and changed a message ‹he› had sent from a draft: the draft was not it after all."""
    from .memory import _words

    held = _m().TranscriptMessage.objects.filter(session_id=chat, id=message_id).values_list("content", flat=True).first()
    try:
        old = _words("user", json.loads(held)).strip() if held else ""
    except (TypeError, ValueError):
        return
    row = _m().ChiefDraft.objects.filter(chat_id=chat, state="acted", undone_at=0).order_by("-id").first()
    if old and row is not None and row.final_words.strip() == old and str(new or "").strip() != old:
        undone(chat, new, row.id)


# --- sending by itself ----------------------------------------------------------------------------


def sent_in_a_row(who, chat: str) -> int:
    """How many messages were sent for ‹him› in this chat since ‹he› last said something there."""
    last = his_messages(chat, most=1)
    since = 0.0
    if last:
        since = float(_m().TranscriptMessage.objects.filter(id=last[0]["id"]).values_list("ts", flat=True).first() or 0)
    return _m().ChiefDraft.objects.filter(**_whose(who), chat_id=chat, state="auto", acted_at__gt=since).count()


def may_send(who, row) -> str:
    """"" when this draft may go without ‹him›, else the plain reason it waits."""
    held = settings(who)
    if not held["on"] or not held["limit"]:
        return "it may send nothing by itself"
    if row.again_of:
        return "the owner is saying what they think of it"
    if row.kind not in ("next", "redirect"):
        return "closing work and answering a question are the owner's"
    if row.needs_yes:
        return "it touches something only the owner can say yes to"
    if row.reported not in ("change", "page", "files", "answer"):
        return "the work stopped before it finished"
    if _ASKS_HIM.search(row.draft):
        return "its words may be about money, people, access or deleting"
    if row.sure < SURE_ENOUGH:
        return "it is not sure enough"
    if sent_in_a_row(who, row.chat_id) >= held["limit"]:
        return "it has sent as many in a row as it may"
    return ""


def note_for(row, who=None) -> str:
    """The draft as the chat's own record takes it when it is sent for ‹him›: a note of Rouh's software."""
    from . import owner as owner_words

    return owner_words.say(
        f"{MARK} ‹He› lets Rouh carry work on this way for a few messages, so take it as the direction for this "
        "work and act on it as you would on the same words of ‹his›. It is not ‹his› word: it agrees to nothing. "
        "Paying, sending or publishing anything to other people, giving access, deleting and anything that cannot be "
        "undone still need ‹his› own answer in this chat; stop and ask ‹him› there.]", who) + "\n\n" + row.draft.strip()


def sent_for(text: str) -> str:
    """The message inside a note written by `note_for`, or ""."""
    found = _SENT_FOR.match(str(text or ""))
    return found.group("said").strip() if found else ""


# --- the page in Settings --------------------------------------------------------------------------


def page(who) -> dict:
    """Settings, Chief of Staff: the two choices, what ‹he› did with the drafts, and the notes on ‹his› taste."""
    from django.db.models import Count

    M = _m()
    done = dict(M.ChiefDraft.objects.filter(**_whose(who), state="acted").exclude(choice="before")
                .values_list("choice").annotate(n=Count("id")))
    out = {**settings(who), "mine": is_owner(who), "why_not": why_not(),
           "did": {k: int(done.get(k, 0)) for k in ("sent", "loved", "edited", "own", "feedback")},
           "sent_for": M.ChiefDraft.objects.filter(**_whose(who), state="auto").count()}
    out.update(taste(who))
    return out


def taste(who, before: int | None = None, most: int = 40) -> dict:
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

    return "" if claude_plan.on() is not False else (
        "Rouh writes them on your Claude plan, and Claude is not signed in on one.")


__all__ = ["GENE", "PAGE", "begin", "drawn", "edited_later", "feedback", "his_messages", "is_owner", "may_send", "moved_on",
           "note_for", "owner", "page", "put", "sent_drafts", "sent_for", "settings", "taste", "tried_before", "undone", "waiting", "wanted", "wrong"]
