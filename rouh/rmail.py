"""Rmail: the inbox of Rouh's own address, at /rmail, under Work.

Petar, 24 December 2026: "we now need an inbox. please read what https://www.hey.com/ does and do that
setup. should be accessible through WORK>Rmail". HEY's way of working, read on its own site that day, in
Rouh's words and Rouh's look:

1. **Nobody new gets in by themselves.** The first email from an address waits under New people until the
   owner lets them in or keeps them out (`decide`). The sender is never told. Either can be changed later,
   and whoever was kept out comes in with everything they wrote.
2. **Three boxes, chosen by the owner for each sender**, never guessed: Inbox, Reading (newsletters, open
   one after another) and Receipts. One conversation can be moved by itself (`act`, "move").
3. **New above, seen below**, in the Inbox only. A reply brings a conversation back up; a muted one stays
   where it is.
4. **Two piles**: Reply later, answered one after another on one page, and Set aside. **Remind me** puts a
   conversation away until a time, when it stands at the top of the Inbox; nothing runs for it, the time is
   compared as the list is read.
5. **Quiet.** A notice comes only for a sender the owner asked to be told about.
6. Private and on this side only: the owner's name for a conversation, a note on it, several merged into one.

`rouhmail.py` takes the mail in and sends the replies; this files each message into its conversation
(`file`), and answers the page (`rouh/web/rmail.py`, `rmailpage.js`). A forged letter never comes in on a
real person's yes: an address its own domain confirmed and the same address unconfirmed are two senders,
and an unconfirmed message joins a conversation only when it was with that unconfirmed sender.

What a message says is its sender's words: it is shown as plain text, no picture in it is loaded, and a
hidden one, there to tell the sender it was read, is counted and said (`trackers_in`).

Every list is a page of `PAGE` rows with its cursor, and every count is the database's.
"""
from __future__ import annotations

import asyncio
import email
import email.policy
import logging
import re
import time

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q

log = logging.getLogger("rouh.rmail")

PAGE = 40
#: New conversations drawn at once; the rest come as these are read.
NEW_MOST = 60
#: Letters open at once in Reading, and the words of each sent with the list.
LETTERS = 10
LETTER_TEXT = 6000
#: Conversations read on one page, and messages of each until all of one are asked for.
TOGETHER = 20
MESSAGES = 30
MESSAGES_ALL = 400
ACT_MOST = 200
BACK_MOST = 2 * 366 * 86400

BOXES = ("inbox", "reading", "receipts")
VIEWS = ("inbox", "reading", "receipts", "people", "kept-out", "later", "aside", "back", "files", "trash", "find", "from")
KINDS = ("pictures", "documents", "sheets", "calendar", "other")


class Refused(ValueError):
    """Something that cannot be done, in a sentence for the owner."""


def _models():
    from .models import RmailFile, RmailSender, RmailThread, RouhMailMessage

    return RmailSender, RmailThread, RmailFile, RouhMailMessage


def _me(user) -> dict:
    from . import rouhmail

    user = rouhmail._owner(user)
    return {"org_id": str(user.org_id), "user_id": str(user.pk)}


# --- what a message holds -----------------------------------------------------------------------------------

_IMG = re.compile(r"<img\b[^>]*>", re.I)
_TINY = re.compile(r"""\b(?:width|height)\s*[=:]\s*["']?\s*[01](?:px)?\s*(?=["';\s/>])|display\s*:\s*none|visibility\s*:\s*hidden""", re.I)


def trackers_in(msg) -> int:
    """Hidden pictures from elsewhere in a message's markup: loading one tells its sender it was opened."""
    n = 0
    for part in msg.walk():
        if part.get_content_type() != "text/html" or part.is_attachment():
            continue
        try:
            markup = part.get_content()
        except Exception:  # noqa: BLE001 - an unknown charset
            markup = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        n += sum(1 for tag in _IMG.findall(str(markup)[:2_000_000]) if re.search(r"https?://", tag) and _TINY.search(tag))
    return n


def kind_of(name: str, mime: str) -> str:
    name, mime = (name or "").lower(), (mime or "").lower()
    if mime.startswith("image/"):
        return "pictures"
    if "calendar" in mime or name.endswith(".ics"):
        return "calendar"
    if "spreadsheet" in mime or "excel" in mime or mime == "text/csv" or name.endswith((".csv", ".xls", ".xlsx", ".ods", ".numbers")):
        return "sheets"
    if mime.startswith("text/") or "pdf" in mime or "word" in mime or "opendocument.text" in mime or "presentation" in mime \
            or name.endswith((".pdf", ".doc", ".docx", ".odt", ".rtf", ".pages", ".md", ".ppt", ".pptx")):
        return "documents"
    return "other"


def words_of(text: str) -> tuple[str, str]:
    """(what they wrote now, what they quoted under it)."""
    from .inbox import parts

    said, quoted = [], []
    for p in parts(text):
        (quoted if p["q"] else said).append(p["text"])
    if not said:
        # Nothing but a forwarded letter: that is what they sent.
        return "\n\n".join(quoted), ""
    return "\n\n".join(said), "\n\n".join(quoted)


def _preview(text: str) -> str:
    return " ".join(words_of(text)[0].split())[:220]


# --- filing a message ----------------------------------------------------------------------------------------


def _box_of(s) -> str:
    return {"yes": s.box, "no": "out"}.get(s.verdict, "people")


def file(m):
    """Put one message in its conversation, once. Its thread; the message says which it is in."""
    Sender, Thread, File, Msg = _models()
    who = {"org_id": m.org_id, "user_id": m.user_id}
    with transaction.atomic():
        # One message at a time for this owner's address: the row of the mailbox is the lock.
        from .models import RouhMailbox

        RouhMailbox.objects.select_for_update().filter(org_id=m.org_id).first()
        filed = Msg.objects.filter(pk=m.pk).values_list("thread_id", flat=True).first()
        if filed is None:
            return None
        if filed:
            return Thread.objects.filter(pk=filed).first()
        inward = m.direction == "in"
        addr = ((m.from_addr if inward else m.to_addr) or "unknown").lower()[:320]
        confirmed = m.verified if inward else True
        s, made = Sender.objects.get_or_create(
            **who, addr=addr, confirmed=confirmed,
            defaults={"name": m.from_name if inward else "", "made_at": m.made_at,
                      # The owner wrote to them first, so they are let in.
                      "verdict": "" if inward else "yes", "decided_at": 0 if inward else m.made_at})
        if inward and not made and m.from_name and m.from_name != s.name:
            Sender.objects.filter(pk=s.pk).update(name=m.from_name)
        t = _joins(m, s, who)
        if t is None:
            t = Thread(**who, sender=s, subject=m.subject, box=_box_of(s))
        t.count += 1
        t.files += len(m.files or [])
        t.trackers += m.trackers
        if m.made_at >= t.last_at:
            t.last_at, t.preview, t.answered = m.made_at, _preview(m.text), not inward
            t.unsent = False
        if inward:
            t.trashed_at = 0
            if not t.muted:
                t.new, t.back_at = True, 0
        else:
            # Answered: off the pile it waited in, and nothing new in it.
            t.new, t.back_at = False, 0
            if t.pile == "later":
                t.pile = ""
        t.save()
        Msg.objects.filter(pk=m.pk).update(thread_id=t.pk)
        m.thread_id = t.pk
        if inward and m.files:
            File.objects.bulk_create([File(**who, thread=t, message=m, part=i, name=str(f.get("name") or "file")[:200],
                                           kind=kind_of(f.get("name"), f.get("type")), size=int(f.get("size") or 0), at=m.made_at)
                                      for i, f in enumerate(m.files)])
        _refold([t.sender_id])
        return t


def _joins(m, s, who):
    """The conversation this message goes on, by the ids it answers; None for one of its own."""
    _S, Thread, _F, Msg = _models()
    ids = re.findall(r"<[^<>\s]{3,250}>", f"{m.references} {m.in_reply_to}")[-40:]
    if not ids:
        return None
    tid = (Msg.objects.filter(**who, message_id__in=ids, thread_id__gt=0).exclude(pk=m.pk)
           .order_by("-made_at").values_list("thread_id", flat=True).first())
    t = Thread.objects.filter(**who, pk=tid).select_related("sender").first() if tid else None
    if t is None or t.sender_id == s.pk or m.direction == "out":
        return t
    # Somebody else answering in it: only confirmed, not kept out, and only in one the owner let in.
    return t if s.confirmed and s.verdict != "no" and t.box in BOXES else None


def file_rest(user) -> None:
    """File what has no conversation yet: mail from before Rmail, or a message whose filing was cut off."""
    Msg = _models()[3]
    me = _me(user)
    while True:
        # bounded: 200 at a time, and none at all once everything is filed
        rest = list(Msg.objects.filter(**me, thread_id=0).defer("raw").order_by("made_at", "pk")[:200])
        for m in rest:
            if file(m) is None:
                return
        if len(rest) < 200:
            return


def _refold(sender_ids) -> None:
    """A bundled sender's conversations stand behind one line in each box: the newest, a new one first."""
    Sender, Thread, _F, _M = _models()
    for sid, bundled in Sender.objects.filter(pk__in=set(sender_ids)).values_list("pk", "bundled"):
        mine = Thread.objects.filter(sender_id=sid)
        if not bundled:
            mine.filter(folded=True).update(folded=False)
            continue
        lying = mine.filter(trashed_at=0, pile="", back_at=0, box__in=("inbox", "receipts"))
        leads = [lead for lead in (lying.filter(box=b).order_by("-new", "-last_at", "-pk").values_list("pk", flat=True).first()
                                   for b in ("inbox", "receipts")) if lead]
        lying.exclude(pk__in=leads).filter(folded=False).update(folded=True)
        mine.filter(folded=True).exclude(pk__in=lying.exclude(pk__in=leads).values("pk")).update(folded=False)


# --- what the page shows ----------------------------------------------------------------------------------------


def counts(user) -> dict:
    """The numbers on the page and beside its name in the menu, all from the database."""
    Sender, Thread, _F, _M = _models()
    me, now = _me(user), time.time()
    live = Q(trashed_at=0) & ~Q(box__in=("people", "out"))
    got = Thread.objects.filter(**me).aggregate(
        new=Count("pk", filter=live & Q(box="inbox", new=True, back_at=0)),
        due=Count("pk", filter=live & Q(back_at__gt=0, back_at__lte=now)),
        later=Count("pk", filter=live & Q(pile="later")), aside=Count("pk", filter=live & Q(pile="aside")),
        back=Count("pk", filter=live & Q(back_at__gt=now)))
    got["people"] = _waiting(me).count()
    return got


def _waiting(me):
    Sender, Thread, _F, _M = _models()
    return Sender.objects.filter(**me, verdict="").filter(
        Exists(Thread.objects.filter(sender=OuterRef("pk"), box="people", trashed_at=0)))


def sidebar(who) -> dict:
    """The number beside Rmail in the menu (`sidebar_counts.COUNTS`)."""
    from . import rouhmail

    if not rouhmail.is_owner(who):
        return {}
    c = counts(who)
    return {"rmail": c["new"] + c["due"] + c["people"]}


def standing(user) -> dict:
    """The address and how it stands, as rouh.land last said; nothing is asked of it here."""
    from . import relay, rouhmail

    row = rouhmail.box(rouhmail._owner(user))
    state = row.state or "unasked"
    if not rouhmail.enabled():
        state = "disabled"
    elif relay.chose_connected(rouhmail._owner(user)) is not True:
        state = "alone"
    return {"state": state, "address": row.address, "said": row.said, "told": rouhmail.told(row), "standing": row.standing,
            "sending": row.sending and row.standing not in ("paused", "cut"),
            "writing": row.sending and row.send_new and row.standing not in ("paused", "cut")}


def _name(s) -> str:
    return s.name or s.addr


def _row(t, bundle=None) -> dict:
    s = t.sender
    out = {"id": t.pk, "who": _name(s), "addr": s.addr, "sender": s.pk, "confirmed": s.confirmed, "box": t.box,
           "title": t.title or t.subject or "(no subject)", "subject": t.subject, "renamed": bool(t.title),
           "preview": t.preview, "at": t.last_at, "count": t.count, "files": t.files, "trackers": t.trackers, "new": t.new,
           "muted": t.muted, "note": t.note, "pile": t.pile, "back_at": t.back_at, "answered": t.answered, "unsent": t.unsent,
           "trashed": bool(t.trashed_at)}
    if bundle:
        out["bundle"] = bundle
    return out


def _bundles(me, rows) -> dict:
    """For the lines that stand for a bundled sender: how many conversations, how many new, and which."""
    Thread = _models()[1]
    ids = {t.sender_id for t in rows if t.sender.bundled and not t.pile and not t.back_at}
    if not ids or not rows:
        return {}
    lying = Thread.objects.filter(**me, sender_id__in=ids, box=rows[0].box, trashed_at=0, pile="", back_at=0)
    out = {r["sender_id"]: {"n": r["n"], "new": r["fresh"], "ids": []} for r in
           lying.values("sender_id").annotate(n=Count("pk"), fresh=Count("pk", filter=Q(new=True)))}
    for sid, pk in lying.filter(new=True).order_by("-last_at").values_list("sender_id", "pk")[:TOGETHER * 5]:
        if len(out[sid]["ids"]) < TOGETHER:
            out[sid]["ids"].append(pk)
    return {k: v for k, v in out.items() if v["n"] > 1}


def _rows(me, threads) -> list[dict]:
    b = _bundles(me, threads)
    return [_row(t, b.get(t.sender_id) if not t.pile and not t.back_at else None) for t in threads]


def _after(q, after: str, field: str = "last_at"):
    """The rows under a cursor, `<time>_<id>`, newest first."""
    m = re.fullmatch(r"(\d{1,12}(?:\.\d{1,12})?)_(\d{1,18})", str(after or ""))
    if m:
        at, pk = float(m.group(1)), int(m.group(2))
        q = q.filter(Q(**{f"{field}__lt": at}) | Q(**{field: at, "pk__lt": pk}))
    return q.order_by(f"-{field}", "-pk")


def _page(q, after: str, most: int = PAGE, field: str = "last_at"):
    got = list(_after(q, after, field)[:most + 1])
    more = f"{getattr(got[most - 1], field)!r}_{got[most - 1].pk}" if len(got) > most else ""
    return got[:most], more


def listing(user, view: str = "inbox", *, after: str = "", q: str = "", kind: str = "", sender=None) -> dict:
    """One view of the page: how the address stands, the counts, and its rows."""
    if view not in VIEWS:
        raise Refused("There is no such list in Rmail.")
    Sender, Thread, File, Msg = _models()
    file_rest(user)
    me, now = _me(user), time.time()
    out = {"view": view, **standing(user), "counts": counts(user), "rows": [], "more": ""}
    out["any"] = Thread.objects.filter(**me).exists()
    base = Thread.objects.filter(**me).select_related("sender")
    live = base.filter(trashed_at=0).exclude(box__in=("people", "out"))
    if view == "people":
        page, out["more"] = _page(_waiting(me), after, 20, "made_at")
        out["rows"] = _people(me, page)
    elif view == "kept-out":
        page, out["more"] = _page(Sender.objects.filter(**me, verdict="no"), after, PAGE, "decided_at")
        out["rows"] = _people(me, page)
    elif view == "files":
        out.update(_files(me, after, kind))
    elif view == "inbox":
        box = live.filter(box="inbox", folded=False)
        if not after:
            out["waiting"] = _people(me, _page(_waiting(me), "", 3, "made_at")[0])
            out["due"] = _rows(me, list(live.filter(back_at__gt=0, back_at__lte=now).order_by("-back_at")[:NEW_MOST]))
            out["fresh"] = _rows(me, list(box.filter(new=True, back_at=0).order_by("-last_at", "-pk")[:NEW_MOST]))
        page, out["more"] = _page(box.filter(new=False, pile="", back_at=0), after)
        out["rows"] = _rows(me, page)
    elif view in ("reading", "receipts"):
        most = LETTERS if view == "reading" else PAGE
        page, out["more"] = _page(live.filter(box=view, folded=False, pile="", back_at=0), after, most)
        out["rows"] = _rows(me, page)
        if view == "reading":
            _letters(me, out["rows"])
    elif view in ("later", "aside"):
        page, out["more"] = _page(live.filter(pile=view), after, PAGE, "pile_at")
        out["rows"] = [_row(t) for t in page]
    elif view == "back":
        out["rows"] = [_row(t) for t in live.filter(back_at__gt=now).order_by("back_at")[:200]]
    elif view == "trash":
        page, out["more"] = _page(base.filter(trashed_at__gt=0), after, PAGE, "trashed_at")
        out["rows"] = [_row(t) for t in page]
    elif view == "find":
        out["q"] = " ".join(str(q or "").split())[:200]
        if out["q"]:
            page, out["more"] = _page(_found(base.exclude(box="out"), me, out["q"]), after)
            out["rows"] = [_row(t) for t in page]
    elif view == "from":
        s = Sender.objects.filter(**me, pk=_int(sender)).first()
        if s is None:
            raise Refused("There is no such sender in Rmail.")
        out["person"] = _person(s)
        page, out["more"] = _page(base.filter(sender=s, trashed_at=0), after)
        out["rows"] = [_row(t) for t in page]
        out["total"] = base.filter(sender=s, trashed_at=0).count()
    return out


def _int(v) -> int:
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return 0
    return n if 0 < n < 2 ** 62 else 0


def _found(q, me, words: str):
    """Conversations that hold every one of the words: in the subject, the sender, the note, a file's name or a message."""
    _S, _T, File, Msg = _models()
    for w in words.split()[:6]:
        said = Msg.objects.filter(**me, thread_id=OuterRef("pk"), text__icontains=w)
        file_ = File.objects.filter(**me, thread=OuterRef("pk"), name__icontains=w)
        q = q.filter(Exists(file_) | Q(title__icontains=w) | Q(subject__icontains=w) | Q(note__icontains=w) | Q(sender__name__icontains=w)
                     | Q(sender__addr__icontains=w) | Exists(said))
    return q


def _person(s) -> dict:
    return {"id": s.pk, "name": _name(s), "addr": s.addr, "confirmed": s.confirmed, "verdict": s.verdict, "box": s.box,
            "bundled": s.bundled, "notify": s.notify, "made_at": s.made_at, "decided_at": s.decided_at}


def _people(me, senders) -> list[dict]:
    """Senders with the newest of what each wrote, and how many."""
    Thread = _models()[1]
    ids = [s.pk for s in senders]
    if not ids:
        return []
    mine = Thread.objects.filter(**me, sender_id__in=ids, trashed_at=0)
    n = dict(mine.values_list("sender_id").annotate(n=Count("pk")))
    last = {t.sender_id: t for t in mine.order_by("sender_id", "-last_at").distinct("sender_id")}
    out = []
    for s in senders:
        t = last.get(s.pk)
        out.append({**_person(s), "n": n.get(s.pk, 0), "thread": t.pk if t else 0,
                    "title": (t.title or t.subject or "(no subject)") if t else "", "preview": t.preview if t else "",
                    "at": t.last_at if t else s.made_at})
    return out


def _letters(me, rows) -> None:
    """The words of each letter in Reading, with the list, so it is open as it is drawn."""
    Msg = _models()[3]
    ids = [r["id"] for r in rows]
    if not ids:
        return
    # bounded: one message for each of the 10 letters on the page
    newest = {m.thread_id: m for m in Msg.objects.filter(**me, thread_id__in=ids).defer("raw")
              .order_by("thread_id", "-made_at", "-pk").distinct("thread_id")}
    for r in rows:
        said = words_of(newest[r["id"]].text)[0] if r["id"] in newest else ""
        r["text"], r["cut"] = said[:LETTER_TEXT], len(said) > LETTER_TEXT


def _files(me, after: str, kind: str) -> dict:
    File = _models()[2]
    mine = File.objects.filter(**me, thread__trashed_at=0).exclude(thread__box__in=("people", "out"))
    kinds = dict(mine.values_list("kind").annotate(n=Count("pk")))
    if kind in KINDS:
        mine = mine.filter(kind=kind)
    page, more = _page(mine.select_related("thread__sender"), after, PAGE, "at")
    return {"kinds": kinds, "kind": kind if kind in KINDS else "", "more": more,
            "rows": [{"id": f.pk, "message": f.message_id, "part": f.part, "name": f.name, "kind": f.kind, "size": f.size, "at": f.at,
                      "thread": f.thread_id, "title": f.thread.title or f.thread.subject or "(no subject)", "who": _name(f.thread.sender)}
                     for f in page]}


def threads(user, ids, *, whole: bool = False) -> dict:
    """Conversations with their messages, oldest first, in the order asked for."""
    _S, Thread, _F, Msg = _models()
    file_rest(user)
    me = _me(user)
    want = [n for n in dict.fromkeys(_int(i) for i in ids) if n][:TOGETHER]
    found = {t.pk: t for t in Thread.objects.filter(**me, pk__in=want).select_related("sender")}
    if not found:
        raise Refused("That conversation is not here any more.")
    held: dict[int, list] = {pk: [] for pk in found}
    most = MESSAGES_ALL if whole else MESSAGES
    for m in Msg.objects.filter(**me, thread_id__in=list(found)).defer("raw").order_by("-made_at", "-pk")[:MESSAGES_ALL * 2]:
        if len(held[m.thread_id]) < most:
            held[m.thread_id].append(m)
    st = standing(user)
    from . import rouhmail, rouhmail_cases

    waits = rouhmail_cases.waiting_in(me, list(found))
    itself = rouhmail_cases.by_itself(me, [m.pk for msgs in held.values() for m in msgs if m.direction == "out"])
    mailbox = rouhmail.box(rouhmail._owner(user))
    out = []
    for pk in want:
        t = found.get(pk)
        if t is None:
            continue
        msgs = held[pk]
        to = next((m for m in msgs if m.direction == "in"), None)
        out.append({**_row(t), "person": _person(t.sender), "earlier": max(0, t.count - len(msgs)),
                    "messages": [{**_message(m), "rouh": m.pk in itself} for m in reversed(msgs)] + waits.get(pk, []), "no_reply": _why_not(st, t, to),
                    "reply_to": (to.from_name or to.from_addr) if to else "",
                    "reply_from": rouhmail._from(mailbox, to) if to else ""})
    return {"threads": out, "counts": counts(user), **st}


def _why_not(st: dict, t, to) -> str:
    """Why this one cannot be answered; "" when it can."""
    if to is None:
        return "Nobody has written in this one yet."
    if t.box == "people":
        return "Let them in first, then you can answer."
    if t.box == "out":
        return "You keep this sender out. Let them in to answer."
    if not to.verified:
        return f"{to.from_addr.partition('@')[2] or 'Their domain'} did not confirm that this came from them, so Rouh does not answer it."
    if st["state"] != "ready":
        return "Rouh's address is not on, so nothing can be sent."
    if not st["sending"]:
        return st["said"] or "Replies are not switched on yet at rouh.land."
    return ""


def _message(m) -> dict:
    said, quoted = words_of(m.text)
    return {"id": m.pk, "out": m.direction == "out", "from": m.from_addr, "name": m.from_name or m.from_addr, "to": m.to_addr,
            "at": m.made_at, "text": said, "quoted": quoted, "confirmed": m.verified, "trackers": m.trackers, "state": m.state,
            "why": m.why, "files": [{"part": i, "name": f.get("name"), "size": f.get("size"), "kind": kind_of(f.get("name"), f.get("type"))}
                                    for i, f in enumerate(m.files or [])]}


def attachment(user, message_id, part) -> tuple[str, bytes]:
    """One file of a message that came in: its name and its bytes."""
    Msg = _models()[3]
    m = Msg.objects.filter(**_me(user), pk=_int(message_id), direction="in").first()
    if m is None or not m.raw:
        raise Refused("That file is not here.")
    msg = email.message_from_bytes(bytes(m.raw), policy=email.policy.default)
    for i, p in enumerate(msg.iter_attachments()):
        if str(i) == str(part):
            data = p.get_payload(decode=True)
            if data is None:
                # An email attached to an email.
                data = b"".join(x.as_bytes() for x in p.get_payload()) if p.is_multipart() else b""
            return str(p.get_filename() or "file")[:200], data
    raise Refused("That file is not here.")


# --- what the owner does -----------------------------------------------------------------------------------------

#: What Undo puts back, and nothing else.
KEPT = ("box", "moved", "new", "muted", "pile", "pile_at", "back_at", "trashed_at", "title", "note")


def act(user, ids, do: str, *, to: str = "", at=0, text: str = "", was=None, lines: bool = False) -> dict:
    """One thing done to one or more conversations; with `lines`, to all that stand behind each line of a list,
    which for a bundled sender is every one of theirs in that box. Answers what each was, for Undo, and the counts."""
    _S, Thread, _F, Msg = _models()
    me, now = _me(user), time.time()
    if do == "undo":
        return _undo(user, me, was)
    want = [n for n in dict.fromkeys(_int(i) for i in ids or []) if n][:ACT_MOST]
    with transaction.atomic():
        found = list(Thread.objects.select_for_update(of=("self",)).filter(**me, pk__in=want).select_related("sender"))
        if not found:
            raise Refused("That conversation is not here any more.")
        if lines and do not in ("rename", "note"):
            leads = [t for t in found if t.sender.bundled and not t.folded and not t.pile and not t.back_at]
            behind = Q(pk__in=[])
            for t in leads:
                behind |= Q(sender_id=t.sender_id, box=t.box)
            found += list(Thread.objects.select_for_update().filter(**me, folded=True).filter(behind).order_by("-last_at")[:ACT_MOST])
        before = [{"id": t.pk, **{k: getattr(t, k) for k in KEPT}} for t in found]
        q = Thread.objects.filter(pk__in=[t.pk for t in found])
        mine = q.exclude(box__in=("people", "out"))
        if do == "seen":
            q.update(new=False)
            q.filter(back_at__gt=0, back_at__lte=now).update(back_at=0)
            Msg.objects.filter(**me, thread_id__in=[t.pk for t in found], direction="in", read_at=0).update(read_at=now)
        elif do == "new":
            mine.update(new=True, back_at=0)
        elif do in ("later", "aside"):
            mine.update(pile=do, pile_at=now, new=False, back_at=0)
        elif do == "done":
            q.update(pile="")
        elif do == "back":
            try:
                when = float(at)
            except (TypeError, ValueError):
                when = 0
            if not now < when < now + BACK_MOST:
                raise Refused("Pick a time that is still to come, within two years.")
            mine.update(back_at=when, pile="", new=False)
        elif do == "now":
            q.update(back_at=0)
        elif do == "move":
            if to not in BOXES:
                raise Refused("Say where: Inbox, Reading or Receipts.")
            mine.exclude(box="inbox").update(new=False)
            mine.update(box=to, moved=True)
        elif do in ("mute", "unmute"):
            q.update(muted=do == "mute")
            if do == "mute":
                q.update(new=False)
        elif do == "trash":
            q.update(trashed_at=now, pile="", back_at=0, new=False)
        elif do == "restore":
            q.update(trashed_at=0)
        elif do in ("rename", "note"):
            if len(found) != 1:
                raise Refused("One conversation at a time.")
            q.update(**({"title": " ".join(str(text or "").split())[:300]} if do == "rename" else {"note": str(text or "").strip()[:2000]}))
        elif do == "merge":
            return _merge(user, me, found, text)
        else:
            raise Refused("Rmail does not know that action.")
        _refold([t.sender_id for t in found])
    return {"was": before, "counts": counts(user)}


def _undo(user, me, was) -> dict:
    Thread = _models()[1]
    kinds = {"box": str, "pile": str, "title": str, "note": str, "moved": bool, "new": bool, "muted": bool,
             "pile_at": float, "back_at": float, "trashed_at": float}
    touched = []
    with transaction.atomic():
        for w in list(was or [])[:ACT_MOST]:
            if not isinstance(w, dict):
                continue
            t = Thread.objects.select_for_update().filter(**me, pk=_int(w.get("id"))).first()
            if t is None:
                continue
            try:
                back = {k: kinds[k](w[k]) for k in KEPT if k in w}
            except (TypeError, ValueError):
                raise Refused("That could not be undone.") from None
            # Never past the owner's decision on the sender, whatever the page sent.
            if back.get("box") not in BOXES or t.box not in BOXES:
                back.pop("box", None)
            if back.get("pile") not in ("", "later", "aside"):
                back.pop("pile", None)
            for k, v in back.items():
                setattr(t, k, v)
            t.save(update_fields=list(back) or None)
            touched.append(t.sender_id)
        _refold(touched)
    return {"was": [], "counts": counts(user)}


def _merge(user, me, found, title: str) -> dict:
    """Several conversations as one, for the owner only. It cannot be taken apart again."""
    _S, Thread, File, Msg = _models()
    if len(found) < 2:
        raise Refused("Pick two or more conversations to merge.")
    if any(t.box in ("people", "out") for t in found):
        raise Refused("Let everybody in these in first.")
    if len({t.sender.confirmed for t in found}) > 1:
        raise Refused("One of these senders is not confirmed, so it stays by itself.")
    keep = max(found, key=lambda t: (t.last_at, t.pk))
    rest = [t for t in found if t.pk != keep.pk]
    gone = [t.pk for t in rest]
    Msg.objects.filter(**me, thread_id__in=gone).update(thread_id=keep.pk)
    File.objects.filter(**me, thread_id__in=gone).update(thread=keep)
    keep.title = " ".join(str(title or "").split())[:300] or max(found, key=lambda t: t.count).title or keep.title
    keep.count, keep.files, keep.trackers = (sum(getattr(t, k) for t in found) for k in ("count", "files", "trackers"))
    keep.new = any(t.new for t in found)
    keep.note = "\n".join(t.note for t in found if t.note)[:2000]
    keep.save()
    Thread.objects.filter(pk__in=gone).delete()
    _refold([t.sender_id for t in found])
    return {"was": [], "id": keep.pk, "counts": counts(user)}


def decide(user, sender, *, verdict=None, box=None, bundled=None, notify=None) -> dict:
    """The owner's word on a sender: in or out, where their mail goes, all on one line, told or quiet."""
    Sender, Thread, _F, _M = _models()
    me, now = _me(user), time.time()
    with transaction.atomic():
        s = Sender.objects.select_for_update().filter(**me, pk=_int(sender)).first()
        if s is None:
            raise Refused("There is no such sender in Rmail.")
        before = {"verdict": s.verdict, "box": s.box, "bundled": s.bundled, "notify": s.notify}
        old = _box_of(s)
        if verdict is not None:
            if verdict not in ("", "yes", "no"):
                raise Refused("Say yes or no.")
            s.verdict, s.decided_at = verdict, now
        if box is not None:
            if box not in BOXES:
                raise Refused("Say where: Inbox, Reading or Receipts.")
            s.box = box
        if bundled is not None:
            s.bundled = bool(bundled)
        if notify is not None:
            s.notify = bool(notify)
        s.save()
        goes = _box_of(s)
        if goes != old:
            q = Thread.objects.filter(**me, sender=s)
            if goes in BOXES and old in BOXES:
                # One the owner moved by itself stays where they put it.
                q = q.filter(moved=False)
                q.exclude(box="inbox").update(new=False)
            if goes not in BOXES:
                q.update(pile="", back_at=0, moved=False)
            q.update(box=goes)
        _refold([s.pk])
    return {"person": _person(s), "was": before, "counts": counts(user)}


def reply(user, thread, text: str) -> dict:
    """Answer the last message somebody else wrote in a conversation, through `rouhmail.reply`."""
    from . import rouhmail

    _S, Thread, _F, Msg = _models()
    me = _me(user)
    t = Thread.objects.filter(**me, pk=_int(thread)).select_related("sender").first()
    if t is None:
        raise Refused("That conversation is not here any more.")
    to = Msg.objects.filter(**me, thread_id=t.pk, direction="in").defer("raw").order_by("-made_at", "-pk").first()
    if to is None or t.box in ("people", "out") or not to.verified:
        raise Refused(_why_not(standing(user), t, to))
    try:
        rouhmail.reply(user, to.pk, text)
    except rouhmail.Refused as exc:
        raise Refused(str(exc)) from None
    return threads(user, [t.pk])


def not_sent(user, remote_ids) -> None:
    """Replies that rouh.land could not send: their conversations stand under New again, and say so."""
    _S, Thread, _F, Msg = _models()
    me = _me(user)
    # bounded: the replies one look at rouh.land settled, 100 at most
    late = list(Msg.objects.filter(**me, direction="out", remote_id__in=remote_ids).values_list("thread_id", "made_at")[:100])
    for tid, at in late:
        t = Thread.objects.filter(**me, pk=tid, last_at__lte=at).first()
        if t is not None:
            Thread.objects.filter(pk=t.pk).update(unsent=True, new=True, back_at=0)
            _refold([t.sender_id])


def write(user, to: str, subject: str, text: str) -> dict:
    """A new email the owner wrote and pressed Send on, through `rouhmail.write`; its conversation."""
    from . import rouhmail

    to = str(to or "").strip()
    if not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+", to):
        raise Refused("Write one email address, such as name@example.com.")
    if not str(text or "").strip():
        raise Refused("Write the message first.")
    try:
        out = rouhmail.write(user, to, " ".join(str(subject or "").split())[:300], str(text))
    except rouhmail.Refused as exc:
        raise Refused(str(exc)) from None
    _S, Thread, _F, Msg = _models()
    tid = Msg.objects.filter(**_me(user), pk=out["id"]).values_list("thread_id", flat=True).first() or 0
    t = Thread.objects.filter(**_me(user), pk=tid).select_related("sender").first()
    if t is not None and not t.sender.verdict:
        # Somebody who waited at the door: writing to them lets them in.
        decide(user, t.sender_id, verdict="yes")
    return {"id": tid, "counts": counts(user)}


# --- telling -------------------------------------------------------------------------------------------------------


def tell(user, messages) -> None:
    """New mail came: a notice for each sender the owner asked to be told about, and the open pages read again.
    From the mail's own thread; never raises."""
    from . import rouhmail

    Thread = _models()[1]
    try:
        ids = {m.thread_id for m in messages if m.thread_id}
        by = {t.pk: t for t in Thread.objects.filter(pk__in=ids, sender__notify=True, sender__verdict="yes", muted=False,
                                                     trashed_at=0).select_related("sender")}
        for m in messages[-10:]:
            t = by.get(m.thread_id)
            if t is not None:
                rouhmail._notice(user, title=f"New mail from {m.from_name or m.from_addr}", body=t.title or m.subject or "(no subject)",
                                 key=f"rouhmail:{m.remote_id}", link=f"/rmail/t/{t.pk}", link_label="Rmail")
    except Exception:  # noqa: BLE001 - the mail is kept whether or not it is told
        log.exception("rmail: new mail could not be told")
    if rouhmail._LOOP is not None:
        asyncio.run_coroutine_threadsafe(moved(user), rouhmail._LOOP)


async def moved(user) -> None:
    """Every open tab of the owner's: the mail changed, so the number in the menu and an open Rmail follow."""
    from . import rouhmail, runtime

    try:
        def go():
            who = runtime.tenancy.current(rouhmail._owner(user))
            return who, sidebar(who).get("rmail", 0)

        who, n = await asyncio.to_thread(go)
        await runtime.push_person(who, {"type": "rmail", "count": n})
    except Exception:  # noqa: BLE001 - a page that missed it reads the list when opened
        log.exception("rmail: the open tabs could not be told")
