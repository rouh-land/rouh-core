# SPDX-License-Identifier: Apache-2.0
"""Every notification to the person's phones, as a push of Rouh Mobile (task 218).

Petar, 15 December 2026, in the chat "Push notification design": "I would love it if all the
notifications come to push too", and of what Rouh proposed for it, "do all of those things. Don't
make wave 2 and 'later'. One shot - everything". What was agreed there: **the push is the doorbell,
and the Notifications page is the room.**

- **Words.** A push says the notice's title and its short overview (`notices.as_dict`, "body"), never
  its details, and last which chat or task it came from (`notice_from.py`). A plain tap opens that chat or
  task (`tap_path`; Petar, 25 December 2026: "can the notification also take me to that chat when I click
  it?"). One that came from neither, asks a decision or has a step only he can do opens the Notifications
  page with that notice open (`/notifications?open=<id>`), where every word and every place it leads are;
  on an iPhone a press
  and hold shows the whole of it in the notification itself (the app's content extension asks for it
  with `card`).
- **Buttons, by what it is** (`actions_of`), at most three: a finished job, *Open result* and
  *Dismiss*; a decision, its two or three answers themselves (each signed with Face ID on the phone,
  as an approval always was), or *Open* when it has more or asks for words; a job waiting on him or a
  message, *Open chat* and *Reply*, written in the notification and said in that chat (`reply`);
  anything else, *Open* where it leads and *Dismiss*.
- **Two-way.** Dismissed or read on the phone, it is so on the page (`act`, through
  `notices.act`); dismissed or read on the page, the phones are told to take it away (`withdraw`, a
  silent push), and the app sweeps away any the page settled when it opens (`still_open`).
- **Piles.** Each push names its pile (`thread_of`): its job's, else its task's, else its chat's, so
  ten from one job are one stack on the lock screen, as they are one card on the page.
- **Loudness** (`loud`): a decision that waits on him and anything said to him directly come through
  Focus with a sound ("time_sensitive"); a job's result lights the screen as an ordinary notification does
  ("active"), because only work the person asked for gets this far (`rouh/notice_weight.py`, 30 December
  2026: "how would I know something is ready if I am waiting for it?"); everything else lands in the list
  quietly ("passive").

Everything here travels inside the sealed envelope (`rouh/mobile.py`, `seal`): the relay and Apple see
"Rouh needs you" and nothing of this. PROTOCOL.md section 5 of rouh-mobile has the fields.
"""
from __future__ import annotations

import asyncio
import contextlib
import contextvars
import logging
import re
import secrets
import time
from urllib.parse import unquote

log = logging.getLogger("rouh.notice_push")

_FENCE = re.compile(r"^\s*(```|~~~).*$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_QUOTE = re.compile(r"^\s{0,3}>\s?")
_BULLET = re.compile(r"^(\s*)[-*+]\s+")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_AUTOLINK = re.compile(r"<(https?://[^>\s]+)>")
_STRONG = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
_EM = re.compile(r"(?<![\w*])([*_])(?=\S)(.+?)(?<=\S)\1(?![\w*])")
_CODE = re.compile(r"`([^`]*)`")
_STRIKE = re.compile(r"~~(.+?)~~")


def plain_words(text) -> str:
    """Rouh's Markdown as the plain words a push shows: no asterisks, hashes, backticks or link
    syntax (Petar, 15 December 2026: the body said "**Needs you:**" with the asterisks). A list item
    keeps a bullet, a link keeps its words, and the lines stay lines."""
    out = []
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        if _FENCE.match(line):
            continue
        line = _HEADING.sub("", line)
        line = _QUOTE.sub("", line)
        line = _BULLET.sub(lambda m: m.group(1) + "\u2022 ", line)
        line = _IMAGE.sub(lambda m: m.group(1), line)
        line = _LINK.sub(lambda m: m.group(1), line)
        line = _AUTOLINK.sub(lambda m: m.group(1), line)
        line = _CODE.sub(lambda m: m.group(1), line)
        for _ in range(2):
            line = _STRONG.sub(lambda m: m.group(2), line)
        line = _EM.sub(lambda m: m.group(2), line)
        line = _STRIKE.sub(lambda m: m.group(1), line)
        out.append(line.rstrip())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()

#: Kinds said to him directly, which come through with a sound: a message or a call for him, a step
#: in the live browser only he can do, a payment that needs him, an alarm, his reminder, a note before
#: his meeting. A decision, and a job that says it needs him, are loud whatever their kind.
LOUD_KINDS = frozenset({"message", "phone", "handoff", "browser", "payment", "alarm", "reminder",
                        "meeting"})
#: Kinds that are a conversation with him, so a reply belongs in their chat.
CHAT_KINDS = frozenset({"message", "phone"})
#: The most buttons one push carries: Android shows three, a browser's push two; an iPhone shows four.
MOST_ACTIONS = 3
#: A decision's answers become buttons only for these kinds of question, and only up to this many.
ANSWERABLE = frozenset({"choice", "yes_no", "approval", ""})
MOST_ANSWERS = 3
#: How many notices one silent "take these away" push names.
WITHDRAW_MOST = 150
#: Room the plaintext leaves under `mobile.PLAIN_MOST`.
ROOM = 60
LEVEL_LOUD, LEVEL_NORMAL, LEVEL_QUIET = "time_sensitive", "active", "passive"


def _notices():
    from . import notices

    return notices


def _who(user_id, org_id):
    return type("Who", (), {"user_id": str(user_id), "org_id": str(org_id)})()


# --- a push Rouh sends itself -------------------------------------------------------------------
#
# Petar, 25 December 2026: "You should have the tools to send me any push notification. It can be a
# reminder, communication, a link to a chat, or any of those and more probably. Push should be a
# channel you own and control". The tool is `push_notification` (`tools.ToolRegistry`), and it is a
# notice like every other, so it is on the Notifications page, taken off the phone once handled and
# never a second kind of delivery. What differs is its key: it goes to the phone at once, and a plain
# tap goes straight to the place it names (`open_path`), not to the notice about it.

#: How the key of such a notice starts, and of one sent without a sound.
PUSHED = "push:"
PUSHED_QUIET = "push:quiet:"
#: The same words to the same place within this long are one push, sent once.
SAME_FOR = 600
#: The job whose call this is (`job_gateway`), so its push can lead back to it; "" in a chat.
JOB: contextvars.ContextVar[str] = contextvars.ContextVar("rouh_push_job", default="")


def is_pushed(row) -> bool:
    return str(row.key or "").startswith(PUSHED)


def new_key(quiet: bool = False) -> str:
    return (PUSHED_QUIET if quiet else PUSHED) + secrets.token_hex(8)


def _hrefs(row) -> list[str]:
    out = [str(row.link or "")]
    for one in row.links or ():
        if isinstance(one, dict):
            out.append(str(one.get("href") or ""))
    return [h for h in out if h]


def chat_of(row) -> str:
    """The chat a notice is about: the first /chat/ it leads to, else the chat that started the run
    it leads to; "" for none."""
    for href in _hrefs(row):
        if href.startswith("/chat/"):
            return unquote(href[len("/chat/"):].split("?", 1)[0].split("#", 1)[0]).strip("/")
    for href in _hrefs(row):
        if href.startswith("/run/"):
            run = unquote(href[len("/run/"):].split("?", 1)[0].split("/", 1)[0])
            try:
                from . import runs

                chat = runs.report_chat(run)
            except Exception:  # noqa: BLE001
                chat = ""
            if chat:
                return chat
    return ""


def thread_of(row) -> str:
    """The pile a notice's push goes on: the page's card for it (`notices._stack_of`), else its chat,
    else its kind."""
    n = _notices()
    if row.kind == "job":
        job = n.job_of(row.key)[0]
        if job:
            return "job:" + job
    _, tasks = n._leads({"link": row.link, "links": row.links, "decision_id": row.decision_id})
    if tasks:
        return "task:" + next(iter(tasks))
    chat = chat_of(row)
    if chat:
        return "chat:" + chat
    return "kind:" + (row.kind or "rouh")


def needs_him(row) -> bool:
    return bool(row.decision_id) or (row.kind == "job" and _notices()._needs_him(row.title))


def loud(row, at_once: bool = False) -> bool:
    """Whether this one comes through Focus with a sound: a decision waiting on him, a job that says
    it needs him, anything said to him directly (`LOUD_KINDS`), and what cannot wait (`at_once`).
    One Rouh pushed itself is as loud as it was sent."""
    if is_pushed(row):
        return not str(row.key).startswith(PUSHED_QUIET)
    return bool(at_once or needs_him(row) or (row.kind or "") in LOUD_KINDS)


def shape_of(row) -> str:
    """Which buttons it gets: "decision", "chat" (Open chat, Reply), "job" (Open result, Dismiss) or
    "notice" (Open, Dismiss)."""
    if row.decision_id:
        return "decision"
    if is_pushed(row):
        return "chat" if str(row.link or "").startswith("/chat/") else "notice"
    if (row.kind in CHAT_KINDS or (row.kind == "job" and needs_him(row))) and chat_of(row):
        return "chat"
    if row.kind == "job":
        return "job"
    return "notice"


def open_path(row) -> str:
    """The notice itself on the Notifications page, open, with every word and place; for one
    Rouh pushed itself, the place it names, through an address that marks it read on the way and can lead
    to another site too (`web/notifications.go`), which a phone's push itself never may."""
    if is_pushed(row) and row.link:
        return f"/notifications/go/{int(row.id)}"
    return f"/notifications?open={int(row.id)}"


def tap_path(row, came: dict | None) -> str:
    """A plain tap: the chat or task it came from (`came`, `notice_from.of`), through the address that marks it
    read on the way and finds the place as it is then; `open_path` for any other."""
    if came and came.get("tap") and not is_pushed(row):
        return f"/notifications/go/{int(row.id)}"
    return open_path(row)


def _result_place(row) -> str:
    """Where a finished job's result is: the page it made, else the task, else where it leads."""
    links = [one for one in (row.links or ()) if isinstance(one, dict)]
    for want in ("page", "task"):
        for one in links:
            if one.get("to") == want and str(one.get("href") or "").startswith("/"):
                return str(one["href"])
    return str(row.link or "")


def _local(href: str) -> str:
    from . import mobile

    href = str(href or "")
    return mobile.safe_path(href) if href.startswith("/") else ""


def actions_of(row, decision: dict | None = None) -> list[dict]:
    """The buttons of one push, by what it is (at most `MOST_ACTIONS`). Each is
    {"id": open | dismiss | reply | answer, "label", "path"? (open), "choice"? (answer)}."""
    shape = shape_of(row)
    out: list[dict] = []
    if shape == "decision":
        options = (decision or {}).get("options") or []
        kind = str((decision or {}).get("answer_type") or "")
        if decision and kind in ANSWERABLE and 1 < len(options) <= MOST_ANSWERS:
            for o in options:
                out.append({"id": "answer", "choice": str(o.get("id")),
                            "label": str(o.get("label") or o.get("id"))[:40]})
        else:
            path = _local(row.link) or "/decisions"
            out.append({"id": "open", "label": "Open", "path": path})
        return out[:MOST_ACTIONS]
    if shape == "chat":
        chat = chat_of(row)
        out.append({"id": "open", "label": "Open chat",
                    "path": open_path(row) if is_pushed(row) else _local(f"/chat/{chat}") or "/"})
        out.append({"id": "reply", "label": "Reply"})
        return out
    place = open_path(row) if is_pushed(row) and row.link else \
        _local(_result_place(row) if shape == "job" else row.link)
    if place:
        label = "Open result" if shape == "job" else (row.link_label or "Open")[:40]
        out.append({"id": "open", "label": label, "path": place})
    out.append({"id": "dismiss", "label": "Dismiss"})
    return out[:MOST_ACTIONS]


def _run_of(row) -> str:
    """The run a notice leads to: its first /run/ address, else the run of its job."""
    for href in _hrefs(row):
        if href.startswith("/run/"):
            return href.split("?", 1)[0].split("#", 1)[0]
    if row.kind == "job":
        job = _notices().job_of(row.key)[0]
        if job:
            return f"/run/{job}"
    return ""


#: The most buttons the iPhone's press and hold carries (`buttons_of`); its native menu and the
#: buttons inside the view both show them.
MOST_BUTTONS = 6


def buttons_of(row, decision: dict | None = None) -> list[dict]:
    """Every button of a notice's press and hold, in Petar's order (15 December 2026): Open (the
    notice itself) - Open its page or result - Open its run - Open its chat - Reply - Dismiss, each only
    where that notice has one; a decision's answers come first. Same shape as `actions_of`."""
    out: list[dict] = []
    seen: set[str] = set()

    def place(label: str, path: str) -> None:
        path = _local(path)
        if path and path not in seen:
            seen.add(path)
            out.append({"id": "open", "label": label[:40], "path": path})

    if row.decision_id:
        out += [a for a in actions_of(row, decision) if a["id"] == "answer"]
    if is_pushed(row) and row.link:
        place(row.link_label or "Open", open_path(row))
        seen.add(_local(row.link))
    else:
        place("Open", open_path(row))
    if row.decision_id:
        place("Open decision", row.link or "/decisions")
    else:
        result = _result_place(row) if row.kind == "job" else str(row.link or "")
        if result and not is_pushed(row) and not result.startswith(("/chat/", "/run/", "/notifications")):
            place("Open result" if row.kind == "job" else (row.link_label or "Open page"), result)
    run = _run_of(row)
    if run:
        place("Open run", run)
    chat = chat_of(row)
    if chat:
        place("Open chat", f"/chat/{chat}")
        out.append({"id": "reply", "label": "Reply"})
    if not row.decision_id:
        out.append({"id": "dismiss", "label": "Dismiss"})
    return out[:MOST_BUTTONS]


#: A notice's kind, as Rouh Mobile names it (`mobile.KINDS`); every app build knows these.
APP_KINDS = {"decision": "approval", "job": "job", "reminder": "reminder", "message": "message",
             "phone": "message", "mail": "message"}


def plain_for(row, *, at_once: bool = False, decision: dict | None = None) -> dict:
    """The plaintext of one notice's push: what PROTOCOL.md section 5 says, with this notice's
    number, its pile, its loudness and its buttons, made to fit the sealed envelope."""
    from . import decisions as decisions_mod
    from . import mobile

    n = _notices()
    who = _who(row.user_id, row.org_id)
    if row.decision_id and decision is None:
        decision = decisions_mod.get(who, row.decision_id)
    short = n.as_dict(row)["body"]
    title = row.title or "Rouh"
    kind = APP_KINDS.get(row.kind or "", "needs_you")
    if row.decision_id and decision is not None:
        title, short = mobile.decision_words(decision)
        kind = "approval"
    elif shape_of(row) == "chat":
        kind = "message"
    title, short = plain_words(title) or "Rouh", plain_words(short)
    came = None
    if kind != "approval":
        # Which chat or task it came from, or what of Rouh's own made it, as its last line.
        from . import notice_from

        came = notice_from.of(who, [row]).get(row.id)
        if came:
            short = f"{short}\n{came['words']}".strip()
    path = tap_path(row, came)
    if kind == "approval" and decision.get("source") == "phone":
        path = mobile._decision_path(decision)
    plain = mobile.plain_of(kind, title, short, path,
                            decision=decision if kind == "approval" else None,
                            notification_id=f"notice-{int(row.id)}")
    plain.update({
        "notice": int(row.id),
        "thread": thread_of(row)[:200],
        "level": LEVEL_LOUD if loud(row, at_once) else LEVEL_NORMAL if row.kind == "job" else LEVEL_QUIET,
        "actions": actions_of(row, decision),
    })
    if row.decision_id and decision is not None:
        plain["answer_type"] = str(decision.get("answer_type") or "")
    # Fit the envelope: the overview is what gives way, a whole sentence at a time where it can.
    most = mobile.PLAIN_MOST - ROOM
    while len(mobile.canonical(plain)) > most and plain["body"]:
        body = plain["body"]
        cut = max(0, len(body) - max(80, len(mobile.canonical(plain)) - most))
        stop = body.rfind(". ", 0, cut)
        plain["body"] = (body[:stop + 1] if stop > cut // 2 else body[:cut].rstrip() + "...").strip() \
            if cut else ""
    return plain


def send(row, *, at_once: bool = False, device_id: str = "") -> int:
    """One notice to each of its person's paired phones, or to the one named, now. How many took it."""
    from . import mobile, mobile_relay

    phones = [r for r in mobile.paired_phones(str(row.user_id), str(row.org_id))
              if not device_id or r["id"] == device_id]
    if not phones:
        return 0
    plain = plain_for(row, at_once=at_once)
    return sum(1 for rec in phones if mobile_relay.send(rec, plain))


async def send_async(row, *, at_once: bool = False) -> int:
    try:
        return await asyncio.to_thread(send, row, at_once=at_once)
    except Exception:  # noqa: BLE001 - never in the way of the other channel
        log.exception("notice %s could not go to the phones", getattr(row, "id", "?"))
        return 0


def has_phone(user_id, org_id) -> bool:
    """Whether a push has anywhere to go: a paired phone with notifications on."""
    try:
        from . import mobile

        return bool(mobile.paired_phones(str(user_id), str(org_id)))
    except Exception:  # noqa: BLE001
        log.exception("could not read the paired phones")
        return False


def _maker(rec: dict) -> str:
    return "Google" if rec.get("platform") == "android" else "Apple"


def reach(user_id, org_id) -> dict:
    """The person's paired phones, each with why it gets no push ("" when it does), and one sentence for
    none at all."""
    from . import mobile

    phones = [p for p in mobile.listed(str(user_id), str(org_id))["phones"]
              if p.get("platform") in mobile.PHONES and p.get("state") == mobile.PAIRED]
    out = []
    for p in phones:
        why = "" if p["push"] else (p.get("push_off_why") or
                                    "notifications are off in the Rouh app on it: opening the app and "
                                    "allowing them turns them on")
        out.append({"id": p["id"], "name": p["name"], "why": why, "last_push_at": p.get("last_push_at"),
                    "last_push_ok": p.get("last_push_ok")})
    return {"phones": out, "none": "" if out else
            "no phone is signed in to this Rouh. Signing in with the Rouh app on a phone is enough; it then "
            "shows on the Devices page (/anatomy/connections/devices)"}


def _same_push(who, title: str, body: str, link: str):
    """The same push, taken by a phone a moment ago and not handled yet, or None."""
    n = _notices()
    return n._model().objects.filter(
        user_id=str(who.user_id), org_id=str(who.org_id), key__startswith=PUSHED, title=title, body=body,
        link=link, phone=n.SENT, state__in=(n.NEW, n.LATER), created_at__gte=time.time() - SAME_FOR).first()


def push_sync(who, *, title: str, body: str = "", link: str = "", link_label: str = "", links=(),
              quiet: bool = False) -> dict:
    """One push of Rouh's own, now: a notice, sent to every phone that takes them. Never raises for a phone.

    {"id", "sent": [(name, Apple or Google)], "failed": [(name, why)], "none": why there was no phone at
    all, "again": True when the same one went a moment ago and is not sent twice, "link": where it leads}. A push no phone took
    stays on the screen's notifications and goes nowhere else: whoever sent it is told, and decides.

    It is written put away, unread under the bell: dropped in over the page it would be read there at once
    by a screen showing the chat it leads to (`notices.js`, notice_here), and taken off the phone the moment
    it got there. Only one no phone took drops in."""
    from . import mobile, mobile_relay

    n = _notices()
    title, body, link = n._cut(title, n.TITLE) or "Rouh", str(body or "").strip()[:n.BODY], n.local_link(link)
    before = _same_push(who, title, body, link)
    if before is not None:
        return {"id": before.id, "sent": [], "failed": [], "none": "", "again": True, "link": link}
    said = n.post(who, title=title, body=body, link=link, link_label=link_label, links=links, kind="rouh",
                  key=new_key(quiet), quiet=True)
    out = {"id": said["id"], "sent": [], "failed": [], "none": "", "again": False,
           "link": str(said.get("link") or "")}
    can = reach(who.user_id, who.org_id)
    out["none"] = can["none"]
    out["failed"] = [(p["name"], p["why"]) for p in can["phones"] if p["why"]]
    if not n.claim(said["id"]):
        return _on_screen(who, out, quiet)
    try:
        row = n._model().objects.get(id=said["id"])
        plain = plain_for(row)
        for rec in mobile.paired_phones(str(who.user_id), str(who.org_id)):
            ok, why = mobile_relay.deliver(rec, plain)
            name = rec.get("name") or "Phone"
            if ok:
                out["sent"].append((name, _maker(rec)))
            else:
                out["failed"].append((name, why))
    except Exception:  # noqa: BLE001 - said as not sent, never as sent
        log.exception("Rouh's push %s failed", said["id"])
        if not out["sent"]:
            out["failed"].append(("the phone", "Rouh could not prepare it, which is a fault of its own"))
    n.phoned(said["id"], n.SENT if out["sent"] else n.FAILED)
    log.info("Rouh's push %s: %d phones took it, %d did not", said["id"], len(out["sent"]), len(out["failed"]))
    return _on_screen(who, out, quiet)


def _on_screen(who, out: dict, quiet: bool) -> dict:
    """A push no phone took drops in over the page instead, unless it was to be quiet."""
    if not out["sent"] and not quiet:
        n = _notices()
        n._model().objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), id=out["id"],
                                  state=n.LATER).update(state=n.NEW)
    return out


def recent(who, most: int = 5) -> list[dict]:
    """Rouh's own last pushes: what became of each."""
    n = _notices()
    rows = n._model().objects.filter(user_id=str(who.user_id), org_id=str(who.org_id),
                                     key__startswith=PUSHED).order_by("-id")[:most]
    return [{"id": r.id, "title": r.title, "at": r.created_at, "taken": r.phone == n.SENT, "waiting": r.phone in
             (n.DUE, n.SENDING), "state": r.state} for r in rows]


def take_back(who, ident) -> bool:
    """One of Rouh's own pushes taken off the phone and off the unread notifications."""
    try:
        ident = int(str(ident).lstrip("#"))
    except (TypeError, ValueError):
        return False
    n = _notices()
    if not n._model().objects.filter(user_id=str(who.user_id), org_id=str(who.org_id), id=ident,
                                     key__startswith=PUSHED).exists():
        return False
    n.act(who, [ident], "dismiss")
    return True


def withdraw(user_id, org_id, ids) -> int:
    """Tell each paired phone to take these notices away: they were read or dismissed elsewhere.
    A silent push (Apple's background push, Android's data message): nothing shows. How many
    phones took it."""
    from . import mobile, mobile_relay

    ids = sorted({int(i) for i in ids or ()})
    if not ids:
        return 0
    phones = mobile.paired_phones(str(user_id), str(org_id))
    took = 0
    for start in range(0, len(ids), WITHDRAW_MOST):
        chunk = ids[start:start + WITHDRAW_MOST]
        plain = {"v": 1, "id": mobile.b64u(__import__("secrets").token_bytes(9)), "kind": "withdraw",
                 "title": "Rouh", "body": "", "path": "/", "at": int(time.time()), "withdraw": chunk}
        for rec in phones:
            took += 1 if mobile_relay.send(rec, plain, wake=True) else 0
    if phones:
        log.info("told %d phones to take away %d notices", len(phones), len(ids))
    return took


def withdraw_later(user_id, org_id, ids) -> None:
    """`withdraw`, beside the request that settled them, so the page never waits on the relay."""
    ids = list(ids or ())
    if not ids:
        return
    from . import mobile_relay

    mobile_relay._later(withdraw, str(user_id), str(org_id), ids)


# --- what the phone asks ---------------------------------------------------------------------------


def _row_of(rec: dict, notice_id):
    from . import mobile

    try:
        ident = int(str(notice_id))
    except (TypeError, ValueError):
        raise mobile.Refused("There is no such notification.", 404) from None
    row = _notices()._model().objects.filter(user_id=rec["user_id"], org_id=rec["org_id"],
                                             id=ident).first()
    if row is None:
        raise mobile.Refused("There is no such notification.", 404)
    return row


def card(rec: dict, notice_id) -> dict:
    """One notice whole, for the phone's own view of it (the iPhone's press and hold): its overview,
    its details, where it leads, its buttons, and the decision it asks, as the phone shows one."""
    from . import decisions as decisions_mod
    from . import mobile, notice_from

    row = _row_of(rec, notice_id)
    n = _notices()
    who = _who(rec["user_id"], rec["org_id"])
    one = n.as_dict(row)
    decision = decisions_mod.get(who, row.decision_id) if row.decision_id else None
    out = {"id": row.id, "kind": row.kind or "rouh", "kind_name": n.kind_name(row.kind),
           "title": one["title"], "body": one["body"], "details": one["details"],
           "state": row.state, "at": row.created_at,
           "links": [{"label": x["label"], "path": _local(x["href"])} for x in one["links"]
                     if _local(x.get("href"))],
           "actions": actions_of(row, decision), "buttons": buttons_of(row, decision),
           "path": tap_path(row, notice_from.of(who, [row]).get(row.id))}
    if is_pushed(row) and row.link and not _local(row.link):
        out["links"].insert(0, {"label": row.link_label or "Open", "path": open_path(row)})
    if not out["links"] and _local(row.link):
        out["links"] = [{"label": row.link_label or "Open", "path": _local(row.link)}]
    if decision is not None:
        out["decision"] = mobile.decision_for_phone(decision)
        out["decision"]["answer_type"] = str(decision.get("answer_type") or "")
    # The one sign from a real phone that its press-and-hold view ran (Petar, 15 December 2026: "nothing
    # appears"): which phone, which build, which notice.
    log.info("phone %s (app %s) read notice %s whole", rec.get("id"), rec.get("app_version") or "?", row.id)
    return out


def act(rec: dict, notice_id, what: str) -> dict:
    """Dismissed or read on the phone: so on the page too, and every other phone told."""
    from . import mobile

    if what not in ("dismiss", "read"):
        raise mobile.Refused("That is not something a notification can have done to it.", 400)
    row = _row_of(rec, notice_id)
    changed = _notices().act(_who(rec["user_id"], rec["org_id"]), [row.id], what)
    return {"ok": True, "changed": changed}


def still_open(rec: dict, ids) -> dict:
    """Of these notices, the ones still waiting to be read: the phone takes the rest away."""
    try:
        wanted = [int(i) for i in (ids or [])][:500]
    except (TypeError, ValueError):
        wanted = []
    n = _notices()
    open_ids = list(n._model().objects.filter(
        user_id=rec["user_id"], org_id=rec["org_id"], id__in=wanted,
        state__in=(n.NEW, n.LATER)).values_list("id", flat=True)) if wanted else []
    return {"open": sorted(open_ids)}


#: Replies being answered, kept so a finished one is let go and none is collected half way.
_REPLIES: set = set()
REPLY_MOST = 4000


def reply_target(rec: dict, notice_id, text: str) -> tuple:
    """Check a reply written in a push: (who, chat, text, row). Refused when there is no chat."""
    from . import mobile
    from .tenancy import Tenancy

    text = str(text or "").strip()[:REPLY_MOST]
    if not text:
        raise mobile.Refused("There is nothing to send.", 400)
    row = _row_of(rec, notice_id)
    chat = chat_of(row)
    if not chat:
        raise mobile.Refused("This notification has no chat to reply in. Open it in Rouh.", 409)
    return Tenancy().person_of(rec), chat, text, row


async def reply(rec: dict, notice_id, text: str) -> dict:
    """A reply written in the push: said in that notice's chat as the person, answered there now, and
    the notice read. The answer comes back to the phone as a notice of its own (`runtime`)."""
    n = _notices()
    who, chat, text, row = await asyncio.to_thread(reply_target, rec, notice_id, text)
    if n.hooks.reply is None:
        from . import mobile

        raise mobile.Refused("Rouh cannot take a reply right now. Open the chat in Rouh.", 503)
    task = asyncio.create_task(n.hooks.reply(who, chat, text), name=f"push-reply-{chat}")
    _REPLIES.add(task)
    task.add_done_callback(_REPLIES.discard)
    await asyncio.to_thread(n.act, who, [row.id], "read")
    with contextlib.suppress(Exception):
        await n.tell(who)
    log.info("phone %s replied to notice %s in chat %s", rec.get("id"), row.id, chat)
    return {"ok": True, "chat": chat, "said": "Sent. Rouh answers in the chat."}


__all__ = ["JOB", "LOUD_KINDS", "PUSHED", "act", "actions_of", "buttons_of", "card", "chat_of", "loud",
           "plain_for", "plain_words", "push_sync", "reach", "recent", "reply", "send",
           "still_open", "take_back", "tap_path", "thread_of", "withdraw", "withdraw_later"]
