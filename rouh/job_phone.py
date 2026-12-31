"""What a finished job ended with, sent to the owner's phone with a link to open it.

Petar, 29 September 2026, from the Gene therapy board (fr_17965f7d38c7): "I would
love it if a finished job sends me the link to view in telegram message." He
was reading a finished step's page when he wrote it.

The first cut, 4d3ac43, sent only for a job that made a page, and on 30
September he said "this is still not working": every job that finished after
it was a change to Rouh, or files with no page, so nothing ever went. So every
job Rouh reports now sends one message, and each has a link:

* **A page** links to the page itself, ``/task/<its path>``, the address he
  had open.
* **Anything else that finished** - files with no page, an answer, a change to
  Rouh's own code, with whether it is live - links to the job's own screen,
  ``/run/<id>``, where its result and everything it said are.
* **A job that stopped and needs him** - its work could not be put on main, or
  it ended with work never saved - says so, and links to its run too.

Not sent, because each already reaches him another way or is not a result: a
goal step's run (its goal says it), a step handed to the live browser (Rouh
takes it up in General), a collision for him to decide (`ConflictFeed` in
`rouh/runtime.py` sends that to the phone already), and a job being written
again. Only jobs Rouh reports at all come here, which is jobs Rouh started.
A report that stays on its run rather than being said in General is still
sent, because the phone is where he is when he is away from the screen.

**A job that simply finished is no longer sent, unless the setting says so.**
Petar, 6 October 2026: "I think it is time to stop notifying me on telegram
when a run is completed/done." So the "Done" message - a page, files, an
answer, a change to Rouh that is live - goes only where ``ROUH_PHONE_DONE_JOBS``
is set (`config.phone_done_jobs`, off by default), and the Metabolism page is where a
finished job is seen. "Needs you" is unchanged and always sent: a job that
stopped on him, ended unfinished, or landed a change that is not live.

**And the chat it was asked in.** Petar, 12 October 2026: "when the run
completes the chat receives the report and the notification has a link to the
chat too." A run started from a conversation, General included
(`runs.report_chat`), ends every message with that chat's address, last, so a
reply to it on the phone goes on in that chat (`telegram_chat._CHAT_LINK`), and
its notice on the screen opens that chat (`Lander._phone`).

**Once per result, whatever happens.** The claim is a row in ``app_state``
written before anything is sent, keyed on the job and its result (the commit, or
what it was and the job's closing words), so a second report of the same stop or a
restart of Rouh part way cannot send it twice. A follow-up that ends with something
new is a new result and sends again. Until 22 December 2026 "it needs you" was keyed
on the job alone: run 5e75b4bc, carried on twice after one, had both later reports
dropped, and Petar had to ask in the chat what had become of it.

**The screen first.** Since 10 October 2026 (fr_8f09d161935f) each of these is a
notice on his screen before it is a message (`rouh/notices.py`), and goes to the
phone only if he leaves it there; a finished job is a notice even with the
setting off, and then never reaches the phone (`Lander._phone`).

**A message that does not go never undoes the job.** It is logged, as a
warning with the reason Telegram gave, and the report carries on. Nothing here
raises. The bot, its token and the chat are `rouh/telegram.py`'s, set on the
server in its secrets file, and nothing here reads them; a machine with no bot
logs one line and sends nothing.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from urllib.parse import quote

from . import run_report

log = logging.getLogger("rouh.job_phone")

#: The start of the ``app_state`` key that says a message went (or was tried)
#: for one result of one job.
CLAIM = "phone_told:"

#: Claims older than this never said whether their message was kept (`kept`): 25 December 2026, 19:00 UTC.
KEPT_SINCE = 1798225200

#: How much of the job's own words go in the message: a line or two, for a
#: phone's notification and the top of the chat.
SUMMARY = 280


def page_link(public_url: str, page: str) -> str:
    """Rouh's address for a workspace page, from outside this machine.

    ``/task/<path>`` opens the page inside Rouh, in the task browser, which is
    the address Petar had open when he asked for this. Behind the sign-in like
    every address Rouh serves, which a phone that has used Rouh is already past.
    """
    base = str(public_url or "").rstrip("/")
    return f"{base}/task/{quote(str(page).strip('/'), safe='/')}" if base and page else ""


def run_link(public_url: str, run_id: str) -> str:
    """Rouh's address for a run's own screen (`addressing.KINDS`)."""
    base = str(public_url or "").rstrip("/")
    return f"{base}/run/{quote(str(run_id), safe='')}" if base and run_id else ""


def _short(text: str, limit: int | None = SUMMARY) -> str:
    """`text` on one line, cut at `limit`; with no limit, all of it, line breaks and all."""
    if limit is None:
        return re.sub(r"\n{3,}", "\n\n", str(text or "")).strip()
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return text


def chat_link(public_url: str, chat: str) -> str:
    """Rouh's address for a conversation, the chat a run was started from (`run_report`)."""
    base = str(public_url or "").rstrip("/")
    return f"{base}/chat/{quote(str(chat), safe='')}" if base and chat else ""


def _links(link: str, chat: str) -> list[str]:
    """The foot of a message: where its result is, and then the chat it was asked in.

    The chat last, on a line of its own, because a reply on the phone to a message
    ending in a chat's address goes on in that chat (`telegram_chat._CHAT_LINK`).
    """
    lines = [x for x in (link, chat) if x]
    if len(lines) == 2:
        lines[1] = f"Its chat: {lines[1]}"
    return ["", *lines] if lines else []


def page_text(title: str, summary: str, link: str, *, whole: bool = False,
              chat: str = "", head: str = "✅ Done") -> str:
    """The message for a job that finished: a page, files, an answer or a change.

    `whole` keeps every word of `summary`: the notice on the screen says all of it when it
    is opened, and only the phone is held to a line or two. `chat` is the address of the
    conversation it was started from, which its report went into, or "".
    """
    lines = [f"{head}: {_short(title, 120) or 'a job'}"]
    said = _short(summary, None if whole else SUMMARY)
    if said:
        lines.append(said)
    return "\n".join(lines + _links(link, chat))


def stuck_text(title: str, why: str, link: str, *, whole: bool = False,
               chat: str = "") -> str:
    """The message for a job that stopped and needs the person. As in `page_text`."""
    lines = [f"⚠️ Needs you: {_short(title, 120) or 'a job'}"]
    said = _short(why, None if whole else SUMMARY)
    if said:
        lines.append(said)
    return "\n".join(lines + _links(link, chat))


def waiting_text(title: str, why: str, link: str, *, whole: bool = False,
                 chat: str = "", head: str = "Saved, not live yet", mark: str = "⏳") -> str:
    """The message for a job whose work is finished and on its way, with nothing for the person to
    do: saved and not live yet, or not saved yet and being saved again by itself. Never "Needs you"
    (Petar, 9 December 2026, after run 2ff454c3 was reported as needing him while it was live).
    As in `page_text`."""
    lines = [f"{mark} {head}: {_short(title, 120) or 'a job'}"]
    said = _short(why, None if whole else SUMMARY)
    if said:
        lines.append(said)
    return "\n".join(lines + _links(link, chat))


def stopped_text(title: str, why: str, link: str, *, whole: bool = False,
                 chat: str = "", head: str = "⏹ Stopped") -> str:
    """The message for a job that stopped before it finished, with nothing for the person
    to do about it but know (`one_jobs.cut_short`). As in `page_text`."""
    lines = [f"{head}: {_short(title, 120) or 'a job'}"]
    said = _short(why, None if whole else SUMMARY)
    if said:
        lines.append(said)
    return "\n".join(lines + _links(link, chat))


def _said(text: str) -> str:
    return hashlib.sha256(str(text or "").strip().encode("utf-8")).hexdigest()[:12]


def message_for(job_id: str, title: str, summary: str, result: dict,
                public_url: str, *, done: bool = False,
                whole: bool = False, chat: str = "",
                words: str = "") -> tuple[str, str] | None:
    """What goes to the phone for this report: ``(what, text)``, or None.

    ``what`` names the result, for the once-only claim; ``text`` is the
    message. `result` is the report's own, as `Lander` and `OneLander` leave
    it, and its ``kind`` says which of the three messages it is. `done` is
    whether a job that simply finished is sent at all
    (`config.phone_done_jobs`); a job that needs him is sent either way.
    `whole` is the same message with every word of the job's own kept, for the
    notice on the screen. `chat` is the conversation the run was started from
    (`runs.report_chat`), whose address goes at the foot of every message, so
    the report it put there is a press away. `words` is everything the job closed
    with, which is what tells one report of a job from its next; `summary` when
    not given.
    """
    turn = _said(words or summary)
    kind = str(result.get("kind") or "")
    run = run_link(public_url, job_id)
    talk = chat_link(public_url, chat)
    if kind == "page" and result.get("page"):
        if not done:
            return None
        page = str(result["page"])
        return f"page:{turn}:{page}", page_text(title, summary, page_link(public_url, page) or run, whole=whole,
                                         chat=talk)
    if kind in ("needs_you", "unfinished"):
        why = str(result.get("reason") or "")
        return f"stuck:{turn}", stuck_text(title, why or summary, run, whole=whole, chat=talk)
    if kind == "saving_again":
        return f"saving:{turn}", waiting_text(title, str(result.get("reason") or summary), run, whole=whole,
                                      chat=talk, head="Not saved yet")
    if kind == "cut_short":
        return f"stopped:{turn}", stopped_text(title, str(result.get("reason") or summary), run,
                                       whole=whole, chat=talk,
                                       head="⏹ Did not start" if result.get("never_started") else "⏹ Stopped")
    if kind == "failed":
        # Until 30 December 2026 this was said in its chat and nowhere else, to somebody waiting for it.
        return f"failed:{turn}", stopped_text(title, str(result.get("reason") or summary), run,
                                              whole=whole, chat=talk, head="⚠️ Failed")
    if kind == "stalled" and done:
        # In its chat like any other report, and never on the phone, as before.
        return f"stalled:{turn}", stopped_text(title, str(result.get("reason") or summary), run,
                                               whole=whole, chat=talk)
    if kind == "conflict" and done and talk and summary:
        # The collision is asked of the person in one place (`ConflictFeed` in runtime.py), and that
        # is not the job's report: what it did still goes into the chat it was asked in.
        lines = [f"⏳ Finished, not saved yet: {_short(title, 120) or 'a job'}",
                 _short(summary, None if whole else SUMMARY)]
        return f"conflict:{turn}", "\n".join(lines + _links(run, talk))
    if kind == "change":
        sha = str(result.get("sha") or "")[:7]
        if not result.get("live"):
            why = ("It is saved; it did not go live: "
                   f"{run_report.no_commits(result.get('deployed') or '') or 'it was not deployed'}. "
                   "It goes live with the next deploy.")
            return f"change:{sha}", waiting_text(title, why, run, whole=whole, chat=talk, mark="⚠️")
        if not done:
            return None
        # Live in words, never its commit (Petar, 4 December 2026).
        said = summary if re.search(r"\blive\b", summary or "", re.I) else " ".join(
            x for x in (summary, "It is live.") if x)
        return f"change:{sha}", page_text(title, said, run, whole=whole, chat=talk)
    if kind in ("files", "answer"):
        if not done:
            return None
        which = str(result.get("sha") or "")[:12] or turn
        # An update of Rouh that stopped part way ended its run in order and is not done
        # (26 December 2026: "Done: Update Rouh to ..." over "26 of 75 changes came in").
        return f"{kind}:{which}", page_text(title, summary, run, whole=whole, chat=talk,
                                            **({"head": "⚠️ Not finished"} if result.get("short") else {}))
    return None


def claim(job_id: str, what: str) -> bool:
    """Take the one message this job has for `what`. True the first time only.

    Written before the message is sent, so two reports racing each other, or a
    Rouh restarted between the two, cannot both send it.
    """
    from django.db import IntegrityError, transaction

    from .models.memory import AppState

    key = f"{CLAIM}{job_id}:{what}"[:500]
    try:
        with transaction.atomic():
            AppState.objects.create(key=key, value=str(int(time.time())))
    except IntegrityError:
        return False
    return True


def keep(job_id: str, what: str, words: str) -> None:
    """Write on a job's claim that its message is in its chat, and which words it was (`kept`)."""
    from .models.memory import AppState

    try:
        AppState.objects.filter(key=f"{CLAIM}{job_id}:{what}"[:500]).update(value=f"kept {words}")
    except Exception:  # noqa: BLE001 - it is in the chat all the same
        log.exception("job %s: could not write down that its message is in its chat", job_id)


def kept(job_id: str, what: str) -> str | None:
    """The mark `keep` left on a claimed message, "" for one said before there were marks, and
    None for one claimed and never put in its chat.

    `claim` is taken before the message is said, so a Rouh stopped between the two leaves a claim
    with nothing in the chat. This tells that from a message said whole, so the report made again
    after the restart puts it there, and never a second time. A doubt is taken as said."""
    from .models.memory import AppState

    try:
        value = str(AppState.objects.filter(key=f"{CLAIM}{job_id}:{what}"[:500])
                    .values_list("value", flat=True).first() or "")
    except Exception:  # noqa: BLE001 - a doubt is taken as said
        log.exception("job %s: could not tell whether its message is in its chat", job_id)
        return ""
    if value.startswith("kept "):
        return value[5:]
    return None if value.isdigit() and int(value) >= KEPT_SINCE else ""


def told(job_id: str) -> bool:
    """Whether anything of this job's report was ever said: its one message (`claim`) or its
    report (`one_jobs.OneLander.report`, which claims ``reported`` once it has drawn or said it).
    False when it cannot be read, so a doubt is told rather than kept quiet."""
    from .models.memory import AppState

    try:
        return AppState.objects.filter(key__startswith=f"{CLAIM}{job_id}:").exists()
    except Exception:  # noqa: BLE001 - a doubt is told
        log.exception("could not read whether job %s was reported", job_id)
        return False


async def send(telegram, job_id: str, what: str, text: str) -> str:
    """Send `text` for this job's `what` once. Says what became of it, never raises.

    One of "sent", "already" (it went, or was tried, before), "not set up" and
    "failed". The job is finished whichever it is.
    """
    if telegram is None or not job_id:
        return "not set up"
    try:
        if not telegram.configured():
            log.info("job %s finished; no Telegram bot on this machine, so nothing was sent",
                     job_id)
            return "not set up"
        if not await asyncio.to_thread(claim, job_id, what):
            log.info("job %s: its message for %s went already", job_id, what)
            return "already"
    except Exception:
        log.exception("job %s: could not tell whether its message had gone, so it was not "
                      "sent", job_id)
        return "failed"
    from .telegram import NotSent, NotSetUp

    try:
        await telegram.send(text)
    except NotSetUp:
        log.info("job %s finished; Telegram is not set up, so nothing was sent", job_id)
        return "not set up"
    except NotSent as exc:
        # The job is done either way; the message is what did not happen.
        log.warning("job %s finished, but its Telegram message did not go: %s", job_id, exc)
        return "failed"
    except Exception as exc:
        log.warning("job %s finished, but its Telegram message did not go: %s: %s",
                    job_id, type(exc).__name__, exc)
        return "failed"
    log.info("job %s: sent to the owner's phone, about %s", job_id, what)
    return "sent"
