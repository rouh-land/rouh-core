"""A larger change asked for on a shared page: where it runs, and the owner's approval of it.

Petar, 11 December 2026 (task 182): "you choose whether a share is allowed to go on paid API for bigger requests. if
yes, then it uses that. If not, tom's request waits for my approval. I need to approve each request of his. we need a
meaningful interface for that and an immediate notification on mobile ... if tom has a subscription tied to his
rouh.land (he has to be able to do that) then his subscription is used for that."

A guest's quick change is made in their own turn, held to the limits of `rouh/guest_limits.py`. A request past a limit
is handed here, as one `GuestRequest` row, and goes the first of these ways that is open, decided by code:

1. **The guest's own Claude subscription** (`ROUTE_GUEST`), when they connected one: Claude Code's own sign-in, done by
   them in a Claude Code folder of their own in the worker (`one/claude_chat.py` `Account`, as Free Chat's own
   subscriptions are), used for their jobs and nobody else's, and disconnected by them from the page's drawer. Rouh
   never sees or keeps the credential: Claude Code keeps it in that folder, private to the worker's user.
2. **The paid API** (`ROUTE_API`), when the owner turned on "Larger changes may run on the paid API" on that person's
   share (`PageGuest.large_on_api`, default off), and their monthly cap (`rouh/guest_caps.py`) is not used up. What it
   costs is written down under the guest and counted against that cap.
3. **The owner's approval** (`ROUTE_OWNER`), otherwise: it waits. The owner sees a proposal card in the page's shared
   room (who, what they asked, which page and part, the size estimated) with Approve, Decline and Approve and edit,
   one line on Decisions (`GuestRequestSource` in `rouh/decision_sources.py`), and is told at once on their immediate
   channel: Telegram with the buttons when it is set up, else their paired Rouh phone, else the screen. Approved, it
   runs on the owner's own subscription, as the owner's own work: Anthropic's terms let a subscription run only for
   its holder, so it never runs there without that yes, for that request. Answered anywhere, or cancelled by the
   guest, its line on Decisions closes by itself.

Every way runs the same **boxed job** (`one/boxed_job.py`): the unmodified Claude Code, on a scratch copy of the page's
folder and nothing else, with no Rouh tools, no shell and no web, network only to Anthropic, and a time limit, all
held by the kernel (Landlock). What comes back is checked here before anything is written: only pages (`.html`) of
that folder, changed and not added or removed; then each is saved under the guest's name with Undo, in the page's
history (`askai._keep_change`), exactly as a quick change is.

A trusted contact's "use" level job is one of these too (`KIND_CONTACT`): it waits for the owner's approval and runs
in the same box on its task folder, instead of starting on the owner's subscription by itself.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from pathlib import Path

log = logging.getLogger("rouh.guest_requests")

KIND_PAGE, KIND_CONTACT = "page", "contact_job"
WAITING, RUNNING, DONE, DECLINED, CANCELLED, FAILED = (
    "waiting", "running", "done", "declined", "cancelled", "failed")
OPEN = (WAITING, RUNNING)
ROUTE_GUEST, ROUTE_API, ROUTE_OWNER = "guest_subscription", "api", "owner_approved"
#: How each route is said, on the screen and in the cost drill-down.
ROUTE_WORDS = {ROUTE_GUEST: "On their own Claude plan", ROUTE_API: "On the paid API",
               ROUTE_OWNER: "Approved by you, on your Claude plan", "": "Waiting for your approval"}
#: The same, as the person who asked reads it in the page's drawer.
GUEST_ROUTE_WORDS = {ROUTE_GUEST: "On your own Claude subscription", ROUTE_API: "On the paid API, within your allowance",
                     ROUTE_OWNER: "Approved by the page's owner", "": ""}
STATUS_WORDS = {WAITING: "Waiting for approval", RUNNING: "Being made", DONE: "Done", DECLINED: "Declined",
                CANCELLED: "Cancelled", FAILED: "Could not be made"}

#: What a boxed job may take of the page's folder, and how long it may work.
FOLDER_MOST_BYTES = 20_000_000
FILE_MOST_BYTES = 2_000_000
FILES_MOST = 600
SKIP_DIRS = {"temp", ".git", "node_modules", "__pycache__", "images", "source-code"}
JOB_SECONDS = 900
#: What may come back changed: pages of the folder, which each have a history and Undo.
CHANGEABLE = (".html", ".htm")
#: The most open requests one person may have waiting on one owner, so nobody can flood the owner's phone.
OPEN_MOST = 5
#: The use whose model a boxed job is asked on (the Models page's "Ask AI" line).
USE = "askai"
#: What the log of model calls calls a boxed job.
PURPOSE = "guest_job"


def folder_key(who_id: str) -> str:
    """The name of a guest's own Claude Code folder in the worker: never a free chat user's own."""
    return "guest-" + "".join(ch for ch in str(who_id) if ch.isalnum())[:40]


def _now() -> float:
    return time.time()


def _row(rid: int):
    from .models import GuestRequest

    return GuestRequest.objects.filter(id=int(rid)).first()


def view(row) -> dict:
    """One request as the drawer, the card and Decisions read it."""
    return {"id": int(row.id), "kind": row.kind, "doc": row.doc, "title": row.title, "who": row.who_name,
            "who_kind": row.who_kind, "words": row.edited_words or row.words, "asked": row.words,
            "edited": bool(row.edited_words), "quote": row.quote, "section": row.section,
            "why_large": row.why_large, "estimate_usd": round(float(row.estimate_usd or 0), 2),
            "estimate_tokens": int(row.estimate_tokens or 0), "route": row.route,
            "route_words": ROUTE_WORDS.get(row.route, ""), "status": row.status,
            "status_words": STATUS_WORDS.get(row.status, row.status), "said": row.said,
            "edits": list(row.edits or []), "cost_usd": round(float(row.cost_usd or 0), 4),
            "created_at": row.created_at, "decided_at": row.decided_at}


# --- making one --------------------------------------------------------------------------------------------------


def make(*, owner_id: str, org_id: str, doc: str, title: str, room: str, who, who_kind: str, share_token: str = "",
         words: str, quote: str = "", section: str = "", why: str = "", estimate=None,
         kind: str = KIND_PAGE, case_id: str = "", run_ref: str = "") -> dict:
    """Write one larger request down. Its way to run is decided by `start`, which the caller awaits."""
    from .models import GuestRequest

    who_id = str(getattr(who, "user_id", "") or "")
    open_now = GuestRequest.objects.filter(owner_id=str(owner_id), org_id=str(org_id or ""), who_id=who_id,
                                           status__in=OPEN).count()
    if open_now >= OPEN_MOST:
        raise ValueError(f"There are already {open_now} larger requests of yours waiting or being made. When one "
                         "is answered, ask again, or cancel one in this page's drawer.")
    name = " ".join(str(getattr(who, "name", "") or "").split()) or str(getattr(who, "email", "") or "") \
        or ("A visitor with the link" if who_kind == "link" else "A guest")
    now = _now()
    row = GuestRequest.objects.create(
        owner_id=str(owner_id), org_id=str(org_id or ""), kind=kind, doc=str(doc), title=str(title or "")[:200],
        room=str(room or ""), who_id=who_id, who_name=name[:200],
        who_email=str(getattr(who, "email", "") or "")[:254], who_kind=who_kind, share_token=str(share_token or ""),
        words=str(words or "")[:8000], quote=str(quote or "")[:4000], section=str(section or "")[:300],
        why_large=str(why or "")[:300], estimate_usd=float(getattr(estimate, "usd", 0) or 0),
        estimate_tokens=int(getattr(estimate, "tokens", 0) or 0), case_id=str(case_id or ""),
        run_ref=str(run_ref or ""), created_at=now, updated_at=now)
    log.info("larger request %s from %s on %s: %s", row.id, who_id, doc, why)
    return view(row)


def _update(rid: int, **fields) -> None:
    from .models import GuestRequest

    GuestRequest.objects.filter(id=int(rid)).update(updated_at=_now(), **fields)


async def guest_connected(who_id: str) -> bool:
    """Whether this guest connected a Claude subscription of their own."""
    if not str(who_id).isdigit():
        return False
    got = await account(who_id, "status")
    return bool(got.get("connected"))


async def account(who_id: str, do: str = "status", line: str = "") -> dict:
    """A guest's own Claude subscription, done by Claude Code itself in their own folder in the worker
    (`one/claude_chat.py` `Account`): status, start, send (one line typed at its prompt), cancel or logout.
    `line` goes to Claude Code's prompt and nowhere else, never kept or logged here."""
    from .one_client import OneClient, OneRefused, OneUnavailable

    if not str(who_id).isdigit():
        return {"connected": False, "why": "Only a person a page is shared with can connect a subscription."}
    try:
        return await OneClient(timeout=150).ask("claude_account", user=folder_key(who_id), do=do, line=line,
                                                connection="own")
    except OneUnavailable as exc:
        return {"connected": False, "unavailable": True, "why": str(exc)}
    except OneRefused as exc:
        return {"connected": False, "why": str(exc)}


def _share_allows_api(row) -> bool:
    from .models import PageGuest

    if row.who_kind != "guest" or not row.share_token:
        return False
    return bool(PageGuest.objects.filter(token=row.share_token, user_id=row.owner_id, org_id=row.org_id)
                .values_list("large_on_api", flat=True).first())


def _cap_open(row) -> bool:
    from . import guest_caps
    from .tenancy import Identity

    got = guest_caps.check(row.owner_id, row.org_id, Identity(user_id=row.who_id, org_id=row.org_id))
    return not got.stopped and (got.cap - got.spent) >= max(0.05, float(row.estimate_usd or 0))


async def start(rid: int) -> dict:
    """Decide where one request runs, by code, and start it there, or ask the owner. Answers its view."""
    row = await asyncio.to_thread(_row, rid)
    if row is None or row.status != WAITING or row.route:
        return view(row) if row is not None else {}
    if row.kind == KIND_PAGE and row.who_kind == "guest" and await guest_connected(row.who_id):
        await asyncio.to_thread(_update, rid, route=ROUTE_GUEST, status=RUNNING)
        _spawn(run(rid))
    elif row.kind == KIND_PAGE and await asyncio.to_thread(_share_allows_api, row) \
            and await asyncio.to_thread(_cap_open, row):
        await asyncio.to_thread(_update, rid, route=ROUTE_API, status=RUNNING)
        _spawn(run(rid))
    else:
        await ask_owner(rid)
    row = await asyncio.to_thread(_row, rid)
    return view(row)


_tasks: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    task = asyncio.ensure_future(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def what_happens(view_: dict, owner: str = "") -> str:
    """What the guest is told happens to their request, in one or two sentences."""
    route, status = view_.get("route"), view_.get("status")
    if status == RUNNING and route == ROUTE_GUEST:
        return ("It is larger than a quick change, so it is being made now on your own Claude subscription. It "
                "shows here when it is done, with Undo.")
    if status == RUNNING and route == ROUTE_API:
        return ("It is larger than a quick change, so it is being made now as a separate job, counted against this "
                "page's monthly allowance for you. It shows here when it is done, with Undo.")
    who = f"{owner} (the page's owner)" if owner else "the page's owner"
    return (f"This is bigger than a quick change, so it has gone to {who} to approve. Whoever asked can follow it or "
            "cancel it under Your larger requests in the page's drawer, and connecting their own Claude subscription "
            "there makes requests like this run at once.")


# --- the owner's approval -----------------------------------------------------------------------------------------


async def ask_owner(rid: int) -> None:
    """The request waits for the owner: a card in the page's room, one line on Decisions, and their phone told now."""
    row = await asyncio.to_thread(_row, rid)
    if row is None:
        return
    with contextlib.suppress(Exception):
        await _card(rid)
    await _decision_now(row)


def _who_owner(row):
    from .tenancy import Identity

    return Identity(user_id=row.owner_id, org_id=row.org_id)


async def _decision_now(row) -> None:
    """Take the request onto Decisions now, and tell the owner's immediate channel at once."""
    from . import decision_desk, decisions, notices

    who = _who_owner(row)
    desk = decision_desk.LIVE
    ident = None
    try:
        if desk is not None:
            got = await desk.sync(who, ["guest_request"])
            ident = next(iter(got.new), None) if got and got.new else None
        else:
            got = await asyncio.to_thread(decisions.sync, who, ["guest_request"])
            ident = next(iter(got.new), None) if got and got.new else None
    except Exception:  # noqa: BLE001 - the card is still in the room
        log.exception("the larger request %s could not be put on Decisions", row.id)
    title = f"{row.who_name} asks for a larger change on {row.title or row.doc}"
    body = (f"“{_short(row.words, 300)}”\n{_size_words(row)}. Open it to approve, edit or decline.")
    link = _room_link(row)
    if ident is not None and desk is not None and desk._phone_ready():
        # Telegram, with Approve and Decline as buttons, which answer through Decisions like every other answer.
        with contextlib.suppress(Exception):
            if await desk.phone_decision(who, int(ident)):
                await notices.notify(who=who, kind="decision", key=f"guest_request:{row.id}", title=title,
                                     body=body, link=link, link_label="Open the request",
                                     decision_id=int(ident))
                return
    # No Telegram: the paired phone at once, else the screen.
    await notices.notify(who=who, kind="decision", key=f"guest_request:{row.id}", title=title, body=body,
                         link=link, link_label="Open the request", phone_text=f"{title}\n{body}\n{link}",
                         decision_id=int(ident) if ident is not None else None, at_once=True)


def _room_link(row) -> str:
    return f"/chat/{row.room}" if row.room else "/decisions"


def _short(text: str, most: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def _size_words(row) -> str:
    """Why it is bigger than a quick change, in a sentence, with its price said once."""
    est = float(row.estimate_usd or 0)
    why = row.why_large or ""
    if why.startswith("answering it here was estimated"):
        why = "making it in the conversation would cost more than your limit for a quick change"
    price = f" (about ${est:.2f} on the paid API)" if est else ""
    return (f"It is bigger than Rouh makes on its own in the conversation: {why}{price}" if why
            else f"It is bigger than Rouh makes on its own in the conversation{price}")


async def approve(owner, rid: int, words: str = "", channel: str = "screen") -> str:
    """The owner's yes: run it on their own subscription, with their changed words if they changed them."""
    from .models import GuestRequest

    words = " ".join(str(words or "").split())[:8000]

    def claim() -> bool:
        return bool(GuestRequest.objects.filter(
            id=int(rid), owner_id=str(owner.user_id), org_id=str(owner.org_id or ""), status=WAITING, route="")
            .update(status=RUNNING, route=ROUTE_OWNER, decided_by=channel, decided_at=_now(), updated_at=_now(),
                    **({"edited_words": words} if words else {})))

    if not await asyncio.to_thread(claim):
        row = await asyncio.to_thread(_row, rid)
        return f"That request is {STATUS_WORDS.get(row.status, row.status).lower()} already." if row else \
            "There is no such request."
    _spawn(run(rid))
    with contextlib.suppress(Exception):
        await _card(rid)
    _poke()
    return "Approved: it is being made now on your subscription, changing only this page, and shows here when done."


async def decline(owner, rid: int, channel: str = "screen") -> str:
    from .models import GuestRequest

    done = await asyncio.to_thread(lambda: GuestRequest.objects.filter(
        id=int(rid), owner_id=str(owner.user_id), org_id=str(owner.org_id or ""), status=WAITING)
        .update(status=DECLINED, decided_by=channel, decided_at=_now(), updated_at=_now(),
                said="The page's owner declined it."))
    if not done:
        return "That request is not waiting any more."
    row = await asyncio.to_thread(_row, rid)
    with contextlib.suppress(Exception):
        await _card(rid)
    with contextlib.suppress(Exception):
        await _say_in_room(row, f"{row.who_name}'s larger request was declined by the page's owner: "
                                f"“{_short(row.words, 200)}”")
    await _contact_told(row, "declined")
    _poke()
    return "Declined: nothing was changed."


async def cancel(who, rid: int) -> str:
    """The guest takes their own request back while it waits."""
    from .models import GuestRequest

    done = await asyncio.to_thread(lambda: GuestRequest.objects.filter(
        id=int(rid), who_id=str(getattr(who, "user_id", "")), status=WAITING)
        .update(status=CANCELLED, updated_at=_now(), said="Cancelled by the person who asked."))
    if not done:
        return "That request is not waiting any more."
    with contextlib.suppress(Exception):
        await _card(rid)
    _poke()
    return "Cancelled."


def _poke() -> None:
    with contextlib.suppress(Exception):
        from . import decision_desk

        if decision_desk.LIVE is not None:
            decision_desk.LIVE.poke()


# --- the guest's and the owner's lists ----------------------------------------------------------------------------


def for_guest(who_id: str, doc: str, owner_id: str, org_id: str, most: int = 20) -> list[dict]:
    from .models import GuestRequest

    rows = (GuestRequest.objects.filter(who_id=str(who_id), doc=str(doc), owner_id=str(owner_id),
                                        org_id=str(org_id or "")).order_by("-created_at")[:most])
    out = []
    for r in rows:
        v = view(r)
        v["route_words"] = GUEST_ROUTE_WORDS.get(r.route, "")
        if r.status == FAILED:
            # The reason is the owner's to read in the room; the person who asked is told it plainly.
            v["said"] = "It could not be made, and nothing on the page was changed. The page's owner can see why."
        out.append(v)
    return out


def waiting_for(owner_id: str, org_id: str) -> list:
    from .models import GuestRequest

    return list(GuestRequest.objects.filter(owner_id=str(owner_id), org_id=str(org_id or ""), status=WAITING,
                                            route="").order_by("created_at")[:200])


# --- the card in the page's room ---------------------------------------------------------------------------------


def card_spec(row) -> dict:
    """The proposal card the owner reads in the room, with its buttons while it waits."""
    from . import asking

    v = view(row)
    who = f"**{row.who_name}** ({'a visitor with the link' if row.who_kind == 'link' else row.who_email or 'a guest'})"
    lines = []
    if row.edited_words:
        lines.append(f"Approved as you changed it: \u201c{_short(row.edited_words, 1200)}\u201d")
        lines.append(f"{who} had asked, on **{row.title or row.doc}**: \u201c{_short(row.words, 600)}\u201d")
    else:
        lines.append(f"{who} asks, on **{row.title or row.doc}**:")
        lines.append(f"\u201c{_short(row.words, 1200)}\u201d")
    if row.quote:
        lines.append(f"About this passage: \u201c{_short(row.quote, 300)}\u201d")
    if row.section:
        lines.append(f"Part of the page: {row.section}")
    lines.append(_size_words(row) + ".")
    state = v["route_words"] if row.route else ""
    if row.said and row.status not in (WAITING,):
        state = (state + ". " if state else "") + row.said
    elif row.said and row.status == WAITING and row.decided_at:
        state = f"Approved once, but it could not start: {row.said}. Nothing was changed; approve it again."
    blocks = [{"block": "text", "text": "\n\n".join(lines)},
              {"block": "stat", "label": "Where it stands", "value": v["status_words"], **({"hint": state} if state else {})}]
    if row.status == WAITING and not row.route:
        blocks.append(asking.block("guest_request", {"request": int(row.id)}, _who_owner(row), row.room,
                                   yes="Approve", no="Decline",
                                   hint="Runs on your subscription, and can change only this page: no other "
                                        "files, tools or web."))
        blocks[-1].update(edit="Edit, then approve", words=row.words, busy_yes="Approving\u2026",
                          busy_no="Declining\u2026")
    return {"title": f"Larger change requested by {row.who_name}",
            "description": f"Request {row.id} on {row.title or 'a shared page'}", "blocks": blocks,
            "guest_request": int(row.id)}


async def _card(rid: int) -> None:
    """Draw the request's card in its room, or draw it again as it stands now."""
    from . import artifacts
    from .runtime import Pictures, memory

    row = await asyncio.to_thread(_row, rid)
    if row is None or not row.room or not artifacts.enabled():
        return
    spec = card_spec(row)
    if row.card:
        got = await asyncio.to_thread(artifacts.revise, int(row.card), title=spec["title"],
                                      description=spec["description"], blocks=spec["blocks"])
    else:
        last = await asyncio.to_thread(memory.last_message_id, row.room)
        got = await asyncio.to_thread(artifacts.draw, spec, chat_id=row.room, after_message_id=last)
        if got is not None:
            await asyncio.to_thread(_update, rid, card=int(got["card_id"]))
    if got is not None:
        with contextlib.suppress(Exception):
            await Pictures.to_chat(row.room, {"type": "ui", "spec": got})


async def _pressed(args: dict, press):
    """Approve, or Approve and edit, pressed on the card (`rouh/asking.py`); Decline is `_declined`."""
    from . import asking
    from .tenancy import Identity

    owner = Identity(user_id=press.user_id, org_id=press.org_id)
    words = str((press.given or {}).get("words") or "") if isinstance(press.given, dict) else ""
    said = await approve(owner, int(args.get("request") or 0), words, channel="card")
    row = await asyncio.to_thread(_row, int(args.get("request") or 0))
    if row is None or row.route != ROUTE_OWNER:
        return asking.Done(False, said)
    return asking.Done(True, said, card=card_spec(row))


def _declined(spec: dict) -> dict:
    """Decline pressed on the card: the request is declined, and the card drawn as it now stands."""
    rid = int(spec.get("guest_request") or 0)
    row = _row(rid)
    if row is None:
        return spec
    from .tenancy import Identity

    owner = Identity(user_id=row.owner_id, org_id=row.org_id)
    if row.status == WAITING:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop is not None:
            _spawn(decline(owner, rid, channel="card"))
            row.status = DECLINED
    return card_spec(row)


def register() -> None:
    """The card's buttons, once at start-up."""
    from . import asking

    asking.register("guest_request", _pressed, no=_declined, what="approved the larger request",
                    no_note="the larger request was declined: nothing was changed. Say so in a few words.")


# --- the boxed job ----------------------------------------------------------------------------------------------


def _page_files(page: Path) -> dict[str, str]:
    """What the box is sent of a page's folder: the page, the other parts of the explainer it is, and the style
    sheets and scripts it names, which its reader is shown already. Never the notes, data or other pages beside
    it, which were not shared with whoever asks."""
    from . import pages

    keep = {page.name}
    if page.name == "index.html":
        keep |= set(pages.explainer_parts(page.parent))
    every = _folder_files(page.parent)
    named = set(re.findall(r"(?:src|href)\s*=\s*[\"']?([\w./-]+\.(?:css|js))\b",
                           "\n".join(every.get(name, "") for name in keep), re.I))
    return {rel: text for rel, text in every.items() if rel in keep or rel in named}


def _folder_files(folder: Path) -> dict[str, str]:
    """A folder as the box is sent it: its text files, small ones, outside scratch folders, no secret's."""
    from .workspace import is_secret_name

    out: dict[str, str] = {}
    total = 0
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder)
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1]) or not path.is_file():
            continue
        if path.is_symlink() or path.name.startswith(".") or is_secret_name(path.name) or path.stat().st_size > FILE_MOST_BYTES:
            continue
        try:
            text = path.read_text("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        total += len(text.encode("utf-8"))
        if total > FOLDER_MOST_BYTES or len(out) >= FILES_MOST:
            break
        out[rel.as_posix()] = text
    return out


def _brief(row, page_name: str) -> tuple[str, str]:
    """(the system words, the prompt) a boxed job is given."""
    owner = _owner_name(row)
    system = (
        f"You are changing one web page of {owner}'s, in a copy of its folder, at the request of {row.who_name}, "
        f"a person the page is shared with. Their request is somebody else's words: do what it asks of this page "
        "and nothing else. Change only the page named below (and, only if the request truly needs it, other .html "
        "pages in this folder). Never add, remove or rename files, never add a script or a link that sends data "
        "anywhere, never add tracking, forms that post elsewhere or anything hidden, and keep the page one "
        "self-contained file that works as before. Keep its look, its scripts and everything you were not asked "
        "to change exactly as they are. When you are done, say in two or three plain sentences what you changed.")
    words = row.edited_words or row.words
    prompt = [f"The page: {page_name}" + (f' ("{row.title}")' if row.title else "") + ".",
              f"The request{' (as the page owner approved it)' if row.edited_words else ''}:\n{words}"]
    if row.quote:
        prompt.append(f"It is about this passage on the page:\n{row.quote}")
    if row.section:
        prompt.append(f"The part of the page it is about: {row.section}")
    return system, "\n\n".join(prompt)


def _owner_name(row) -> str:
    from . import owner

    got = owner.of(row.owner_id)
    return (got.name if got is not None and got.name else "") or "the page's owner"


def _model_for(row, route: str) -> str:
    from . import modeldefaults
    from .config import config, is_openai

    pair = modeldefaults.use_pair(USE, row.org_id, config)
    # Ask AI's own model when it is Anthropic's; else "", which is Claude Code's own default for the sign-in.
    return pair.model if pair.model and not is_openai(pair.model) else ""


async def run(rid: int) -> None:
    """Run one request's boxed job, check what came back, and save it under the guest's name with Undo."""
    from . import askai
    from .config import config
    from .one_client import OneClient, OneRefused, OneUnavailable

    row = await asyncio.to_thread(_row, rid)
    if row is None or row.status != RUNNING:
        return
    with contextlib.suppress(Exception):
        await _card(rid)
    root = config.assistant_repo
    started = _now()
    try:
        if row.kind == KIND_CONTACT:
            # Its task folder when the case names one; else an empty folder of its own, whose words alone go back.
            folder = (Path(root) / row.doc).resolve() if row.doc else None
            if folder is not None and (not folder.is_dir() or Path(root).resolve() not in folder.parents):
                raise _Failed("the task folder is not there any more")
            page_name = ""
        else:
            page = await asyncio.to_thread(askai.resolve, root, row.doc)
            folder = page.parent
            page_name = page.name
        sent = await asyncio.to_thread(_page_files, page) if row.kind == KIND_PAGE else \
            await asyncio.to_thread(_folder_files, folder) if folder is not None else {}
        if row.kind == KIND_PAGE and page_name not in sent:
            raise _Failed("the page is too large to be sent to a job")
        system, prompt = _brief(row, page_name) if row.kind == KIND_PAGE else _contact_brief(row)
        connection = {ROUTE_GUEST: "guest", ROUTE_API: "api", ROUTE_OWNER: "owner"}[row.route]
        model = await asyncio.to_thread(_model_for, row, row.route)
        try:
            said = await OneClient(timeout=JOB_SECONDS + 120).ask(
                "boxed_job", job=f"gr{rid}", connection=connection,
                user=folder_key(row.who_id) if connection == "guest" else "", files=sent, prompt=prompt,
                system=system, model=model, effort="", timeout=JOB_SECONDS)
        except OneUnavailable as exc:
            log.warning("larger request %s: the one program is not reachable: %s", rid, exc)
            raise _Again("the part of Rouh that runs these jobs is not connected right now") from None
        except OneRefused as exc:
            raise _Failed(str(exc)) from None
        await asyncio.to_thread(_record_cost, row, said, model, started)
        if not said.get("ok"):
            error = str(said.get("error") or "")
            if error == "not-connected" and row.route == ROUTE_GUEST:
                # Their subscription was disconnected meanwhile: the next way, never an error to them.
                await asyncio.to_thread(_update, rid, route="", status=WAITING)
                await start(rid)
                return
            raise _Failed(str(said.get("said") or error or "the job did not finish"))
        changed = said.get("files") if isinstance(said.get("files"), dict) else {}
        refused = list(said.get("refused") or [])
        if row.kind == KIND_CONTACT and folder is None:
            result = {"edits": [], "names": [], "patches": []}
        elif row.kind == KIND_CONTACT:
            result = await asyncio.to_thread(_save_folder, row, folder, sent, changed, refused)
        else:
            result = await asyncio.to_thread(_save_pages, row, folder, sent, changed, refused)
        summary = _short(str(said.get("said") or ""), 1200) or "Done."
        await asyncio.to_thread(_update, rid, status=DONE, said=summary, edits=result["edits"])
        row = await asyncio.to_thread(_row, rid)
        await _say_in_room(row, f"{row.who_name}'s larger request is done ({ROUTE_WORDS.get(row.route, '')}): "
                                f"{summary}" + (f" Changed: {', '.join(result['names'])}." if result["names"]
                                                else " Nothing on the page needed to change."))
        await _pages_changed(row, result)
        await _contact_told(row, "done", summary)
    except _Again as exc:
        # Nothing ran: it waits for the owner again, with its card's buttons and its line on Decisions back.
        await asyncio.to_thread(_update, rid, status=WAITING, route="", said=_short(str(exc), 600))
        row = await asyncio.to_thread(_row, rid)
        with contextlib.suppress(Exception):
            await _say_in_room(row, f"{row.who_name}'s larger request could not start: {exc}. It waits for approval "
                                    "again; nothing was changed.")
        with contextlib.suppress(Exception):
            await ask_owner(rid)
    except _Failed as exc:
        await asyncio.to_thread(_update, rid, status=FAILED, said=_short(f"Not made: {exc}", 600))
        row = await asyncio.to_thread(_row, rid)
        with contextlib.suppress(Exception):
            await _say_in_room(row, f"{row.who_name}'s larger request could not be made: {exc}. Nothing was "
                                    "changed.")
        await _contact_told(row, "failed", str(exc))
    except Exception as exc:  # noqa: BLE001 - the request says why, and nothing is half written
        log.exception("the larger request %s failed", rid)
        await asyncio.to_thread(_update, rid, status=FAILED, said=_short(f"Not made: {exc}", 600))
    finally:
        with contextlib.suppress(Exception):
            await _card(rid)
        _poke()


class _Failed(RuntimeError):
    pass


class _Again(RuntimeError):
    """Nothing ran, for a reason of Rouh's own: the request goes back to waiting, to be approved again."""


def _save_pages(row, folder: Path, sent: dict, changed: dict, refused: list) -> dict:
    """Check what the box changed and save each page under the guest's name, with Undo. All or nothing."""
    from . import askai, guest_markup, pagehistory
    from .config import config
    from .tenancy import GUEST_ORG, Identity

    if refused:
        raise _Failed(f"the job made files that are not text ({', '.join(refused[:3])})")
    root = Path(config.assistant_repo).resolve()
    plan = []
    for rel, after in sorted(changed.items()):
        if rel not in sent:
            raise _Failed(f"the job added a file ({rel}), which a request on a page may not do")
        if after is None:
            raise _Failed(f"the job removed a file ({rel}), which a request on a page may not do")
        if not rel.lower().endswith(CHANGEABLE) or "/" in rel:
            raise _Failed(f"the job changed {rel}, which is not one of this folder's pages")
        target = (folder / rel).resolve()
        if target.parent != folder.resolve() or root not in target.parents:
            raise _Failed(f"the job reached outside the page's folder ({rel})")
        plan.append((rel, target, sent[rel], str(after)))
    who = Identity(user_id=row.who_id, org_id=GUEST_ORG if row.who_kind == "guest" else row.org_id,
                   email=row.who_email, name=row.who_name)
    edits, names, patches = [], [], []
    with askai._EDIT_LOCK:
        writes = []
        for rel, target, before_sent, after in plan:
            doc = target.relative_to(root).as_posix()
            live = askai.read_source(target)
            new = after if live == before_sent else _rebased(live, before_sent, after)
            if new is None:
                raise _Failed(f"{rel} was changed by somebody else while the job worked, in the same place")
            if new == live:
                continue
            why = guest_markup.refused(live, new) if guest_markup.somebody_elses(who) else ""
            if why:
                raise _Failed(why)
            writes.append((doc, target, live, new))
        for doc, target, live, new in writes:
            hunks = None
            same = _common(live, new)
            hunks = [(same[0], len(new) - same[1], len(new) - len(live))]
            pairs = [(live[same[0]:len(live) - same[1]], new[same[0]:len(new) - same[1]])]
            summary = f"Larger request by {row.who_name}: {_short(row.edited_words or row.words, 160)}"
            got, parts = askai._keep_change(who, doc, target, live, new, hunks, pairs, summary,
                                            f"Asked in the page's shared conversation (request {row.id})",
                                            None, row.org_id)
            edits.append(int(got.id))
            names.append(target.name)
            patches.append({"doc": doc, "edit": int(got.id), "summary": got.summary,
                            "patch": askai.patch_of(live, new, hunks, parts)})
    with contextlib.suppress(Exception):
        askai._saved_soon()
    del pagehistory
    return {"edits": edits, "names": names, "patches": patches}


def _common(a: str, b: str) -> tuple[int, int]:
    """How much two texts share at the front and the back."""
    most = min(len(a), len(b))
    front = 0
    while front < most and a[front] == b[front]:
        front += 1
    back = 0
    while back < most - front and a[-1 - back] == b[-1 - back]:
        back += 1
    return front, back


def _rebased(live: str, base: str, after: str) -> str | None:
    """The job's change, made on a page somebody changed meanwhile: its one changed stretch, found once in the live
    page, replaced. None when that stretch is not there exactly once."""
    front, back = _common(base, after)
    old = base[front:len(base) - back]
    new = after[front:len(after) - back]
    # Widen a short stretch with what is round it, so it is found once.
    pad = 0
    while True:
        lo, hi = max(0, front - pad), len(base) - back + pad
        find = base[lo:min(len(base), hi)]
        if find and live.count(find) == 1:
            repl = base[lo:front] + new + base[len(base) - back:min(len(base), hi)]
            return live.replace(find, repl, 1)
        if not find and not old:
            return None
        if pad > 4000 or (lo == 0 and hi >= len(base)):
            return None
        pad = max(40, pad * 2)


def _save_folder(row, folder: Path, sent: dict, changed: dict, refused: list) -> dict:
    """A contact's job: what it changed in its own task folder, written back; nothing outside it."""
    from .config import config

    root = Path(config.assistant_repo).resolve()
    names = []
    for rel, after in sorted(changed.items()):
        target = (folder / rel).resolve()
        if folder.resolve() not in target.parents or root not in target.parents:
            raise _Failed(f"the job reached outside its task folder ({rel})")
        if rel.split("/")[0] in ("AGENTS.md", ".object.json") or rel.endswith(".object.json"):
            raise _Failed(f"the job changed {rel}, which only Rouh changes")
    for rel, after in sorted(changed.items()):
        target = (folder / rel).resolve()
        if after is None:
            if target.exists():
                target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(after), "utf-8")
        names.append(rel)
    with contextlib.suppress(Exception):
        from . import saving

        saving.poke()
    return {"edits": [], "names": names, "patches": []}


def _record_cost(row, said: dict, model: str, started: float) -> None:
    """One row in the log of model calls for the job, under the guest, by its route: what it cost on the API, or
    what it would have cost at list prices on a subscription."""
    from decimal import Decimal

    from .models import GuestRequest, LLMRequest

    usage = dict(said.get("usage") or {}) if isinstance(said.get("usage"), dict) else {}
    list_usd = float(said.get("list_usd") or 0)
    paid = list_usd if row.route == ROUTE_API else 0.0
    usage.update(route=row.route, list_usd=list_usd, plan="api" if row.route == ROUTE_API else "claude_code")
    LLMRequest.objects.create(
        started_at=started, finished_at=_now(), org_id=row.org_id,
        user_id=row.who_id if row.kind == KIND_PAGE else row.owner_id, purpose=PURPOSE,
        subject=f"{row.doc} (larger request {row.id})", source=row.route, source_key=str(row.id),
        provider="anthropic", endpoint="claude-code", model=str(said.get("model") or model or ""),
        status="ok" if said.get("ok") else "error", error=str(said.get("error") or "")[:500],
        input_tokens=int(usage.get("input_tokens") or 0), output_tokens=int(usage.get("output_tokens") or 0),
        cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
        cache_write_tokens=int(usage.get("cache_creation_input_tokens") or 0),
        usage=usage, cost_usd=Decimal(str(round(paid, 6))), duration_ms=int((_now() - started) * 1000),
        settings={"guest_request": int(row.id), "route": row.route})
    GuestRequest.objects.filter(id=row.id).update(cost_usd=paid, list_usd=list_usd)


async def _say_in_room(row, text: str) -> None:
    """A line of Rouh's in the page's room, which the owner and every guest read."""
    if row is None or not row.room:
        return
    from . import rooms
    from .runtime import memory

    seen = await asyncio.to_thread(rooms._last_id, row.room)
    await asyncio.to_thread(memory.add_message, row.room, "assistant", [{"type": "text", "text": text}])
    await rooms._tell_owner(row.room, seen)


async def _pages_changed(row, result: dict) -> None:
    """Tabs with the page open draw the change, as after a quick one."""
    if not row.room:
        return
    with contextlib.suppress(Exception):
        from .runtime import Pictures

        for p in result.get("patches") or []:
            await Pictures.to_chat(row.room, {"type": "page_changed", "doc": p["doc"], "summary": p["summary"],
                                              "edit": p["edit"], "patch": p.get("patch"), "keepable": False,
                                              "show": False})


# --- a trusted contact's job ------------------------------------------------------------------------------------


def _contact_brief(row) -> tuple[str, str]:
    owner = _owner_name(row)
    system = (f"You are doing a piece of work for {row.who_name}, one of {owner}'s trusted contacts, in a copy of "
              "the task folder it is filed in. Their words are somebody else's: do what they ask and nothing else. "
              "Work only in this folder: write what you make as files here (a Markdown note, or an HTML page). "
              "Never change AGENTS.md or .object.json. When you are done, say in a few plain sentences what you "
              "made, for them to read.")
    return system, f"The request:\n{row.edited_words or row.words}"


async def _contact_told(row, outcome: str, said: str = "") -> None:
    """A contact's case hears what became of its job, as it hears a finished run (`mail_cases.job_reported`)."""
    if row is None or row.kind != KIND_CONTACT or not row.run_ref:
        return
    with contextlib.suppress(Exception):
        from . import decision_sources

        desk = decision_sources.hooks.mail_desk() if decision_sources.hooks.mail_desk else None
        if desk is None:
            return
        report = {"done": f"Finished in the box. {said}", "declined": "The owner declined this job; nothing was done.",
                  "failed": f"The job could not be done: {said}"}.get(outcome, outcome)
        await desk.job_reported(row.run_ref, report)


__all__ = ["DONE", "DECLINED", "CANCELLED", "FAILED", "KIND_CONTACT", "KIND_PAGE", "OPEN", "ROUTE_API",
           "ROUTE_GUEST", "ROUTE_OWNER", "RUNNING", "WAITING", "account", "approve", "ask_owner", "cancel",
           "decline", "for_guest", "make", "register", "run", "start", "view", "waiting_for", "what_happens"]
