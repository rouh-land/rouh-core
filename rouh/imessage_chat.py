"""iMessage: the owner writing to Rouh's own Apple ID, and Rouh answering there and sending when asked.

Petar, 5 December 2026: "can you please integrate imessage. I hear openclaw and hermes have imessage
integration and I want to be on par with them." `rouh/chat_apps.py` has what Discord, Signal, WhatsApp and
iMessage share; this is iMessage's own side.

**Where iMessage is spoken.** Only a Mac speaks iMessage, and Rouh runs on Linux. So, as OpenClaw and Hermes
do, Rouh talks to a BlueBubbles server (https://bluebubbles.app, free and open source) running on a Mac that
is signed in to Messages with an Apple ID of Rouh's own. The owner gives its address and password on Anatomy,
Connections, iMessage; nothing of Apple's is built into Rouh's images, and every call goes to that address
only, with the password as BlueBubbles asks for it (`?password=`). `docs/imessage.md` is the whole set-up on
the Mac, step by step.

**Rouh's own Apple ID, never the owner's.** A Mac signed in as the owner would hand Rouh every message anybody
sends them, and the owner writing to Rouh would be writing to themselves. The check refuses a Mac whose
iMessage account is one of the owner's own addresses.

**Hearing a message.** BlueBubbles posts each new message to Rouh's webhook (`ROUTE`, under Rouh's public
address, with a token of its own in the address), which the check registers on the Mac by itself. BlueBubbles
signs nothing, so a post is only a nudge: the token must match, and then the message is read back from the
Mac by its id (`message`), with the password, and only what the Mac says is used. A post somebody made up
names a message the Mac does not have, and nothing happens. Besides the webhook, the Mac is asked for anything
newer every `EVERY` seconds (every `EVERY_ALONE` when Rouh has no public address and so no webhook), so a
message that came while Rouh was restarting is still answered. Each message is taken once, by its id
(`app_state`).

**Who may talk.** Apple vouches for the phone number or address a message came from. The owner's own numbers
and addresses, typed on the page, are the owner; one the owner linked to a trusted contact is that contact's;
anybody else's message is dropped, written in the log as which handle and never what it said. Only direct
messages are read: a group chat is passed over, as on Signal.

**What it does, matched to OpenClaw's and Hermes's BlueBubbles channels:** direct messages both ways; the
owner and linked trusted contacts only, everybody else dropped (their allowlist); "typing..." while Rouh works
and the message marked read (with BlueBubbles' Private API on); long answers split; `send_imessage`, the tool
that writes to anybody on the owner's say-so, through the same gates as every send; and its undo, Apple's own
Undo Send within two minutes (Private API, macOS 13 or later). Pictures and voice notes are not read yet,
as on the other apps: the sender is told so.
"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import logging
import re
import secrets
import time
import uuid

import httpx

log = logging.getLogger("rouh.imessage_chat")

APP = "imessage"
ADDRESS_NAME = "ROUH_IMESSAGE_URL"
PASSWORD_NAME = "ROUH_IMESSAGE_PASSWORD"
OWNER_NAME = "ROUH_IMESSAGE_OWNER"
HOOK_NAME = "ROUH_IMESSAGE_HOOK_TOKEN"
ACCOUNT_NAME = "ROUH_IMESSAGE_ACCOUNT"
#: Where BlueBubbles posts each new message, under Rouh's public address; open, with a token in the address.
ROUTE = "/hooks/imessage"
#: How often the Mac is asked for anything newer, in seconds: beside the webhook, and with none.
EVERY = 30.0
EVERY_ALONE = 4.0
#: iMessage takes long messages; this keeps each part readable on a phone.
LIMIT = 4000
#: The most of a webhook body read.
MOST_BODY = 2_000_000
#: How many message ids are kept as taken.
SEEN = 400
#: Apple lets a message be unsent for two minutes after it went.
UNSEND_SECONDS = 120.0
HELLO = "Rouh is connected to iMessage. Write here any time and Rouh answers."


class Refused(ValueError):
    """What was typed cannot work, in words the page shows."""


class NotSent(RuntimeError):
    """The Mac would not take it, or could not be reached."""


def clean_address(text) -> str:
    url = str(text or "").strip().rstrip("/")
    if url and not re.match(r"https?://", url):
        url = "https://" + url if "." in url.split(":")[0] else "http://" + url
    if not re.fullmatch(r"https?://[A-Za-z0-9.\-_:\[\]]+(/[A-Za-z0-9._\-/]*)?", url):
        return ""
    return url


def clean_handle(text) -> str:
    """A phone number as +digits, or an Apple ID address in small letters; or "" when it is neither."""
    from . import chat_apps

    raw = str(text or "").strip()
    if raw.lower().startswith(("tel:", "mailto:")):
        raw = raw.split(":", 1)[1]
    if "@" in raw:
        mail = raw.lower()
        return mail if re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[a-z]{2,}", mail) else ""
    return chat_apps.clean_number(raw)


def clean_handles(text) -> list[str]:
    """Several handles, separated by commas, spaces or new lines; each kept once, in order."""
    out: list[str] = []
    for part in re.split(r"[,;\n]+|\s{2,}", str(text or "")):
        got = clean_handle(part)
        if not got and part.strip() and "@" not in part:
            # "+44 7700 900123" has single spaces inside: try it whole first, then word by word.
            got = clean_handle(part.strip())
        if got and got not in out:
            out.append(got)
    return out


def chat_guid(handle: str) -> str:
    """The chat BlueBubbles sends a direct message to one person in."""
    return f"iMessage;-;{handle}"


def handle_of_chat(guid: str) -> str:
    """The person a direct chat is with, or "" for a group chat or anything else."""
    parts = str(guid or "").split(";")
    if len(parts) == 3 and parts[1] == "-":
        return clean_handle(parts[2])
    return ""


class BlueBubbles:
    """The BlueBubbles server on the Mac, at one address, with its password."""

    def __init__(self, address: str, password: str, *, timeout: float = 20.0) -> None:
        self.address = address.rstrip("/")
        self._password = password
        self.timeout = timeout
        #: Whether the Mac has BlueBubbles' Private API on: typing, read, unsend and new chats need it.
        self.private_api: bool | None = None

    async def call(self, method: str, path: str, *, body: dict | None = None, params: dict | None = None):
        query = dict(params or {})
        query["password"] = self._password
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                r = await client.request(method, self.address + path, json=body, params=query)
        except httpx.HTTPError as exc:
            raise NotSent(f"the Mac could not be reached at its address ({type(exc).__name__})") from None
        try:
            got = r.json() if r.content else {}
        except ValueError:
            got = {}
        if r.status_code >= 400:
            said = ""
            if isinstance(got, dict):
                err = got.get("error")
                said = str((err or {}).get("message") if isinstance(err, dict) else err or got.get("message") or "")
            exc = NotSent(f"BlueBubbles answered {r.status_code}" + (f": {said[:200]}" if said else ""))
            exc.status = r.status_code      # type: ignore[attr-defined]
            exc.said = said                 # type: ignore[attr-defined]
            raise exc
        return got.get("data") if isinstance(got, dict) and "data" in got else got

    async def ping(self) -> None:
        await self.call("GET", "/api/v1/ping")

    async def info(self) -> dict:
        got = await self.call("GET", "/api/v1/server/info")
        got = got if isinstance(got, dict) else {}
        self.private_api = bool(got.get("private_api"))
        return got

    async def uses_private_api(self) -> bool:
        if self.private_api is None:
            with contextlib.suppress(NotSent):
                await self.info()
        return bool(self.private_api)

    async def message(self, guid: str) -> dict:
        try:
            got = await self.call("GET", f"/api/v1/message/{guid}", params={"with": "chats,attachment"})
        except NotSent as exc:
            if getattr(exc, "status", 0) != 400:
                raise
            got = await self.call("GET", f"/api/v1/message/{guid}")
        return got if isinstance(got, dict) else {}

    async def newer(self, after_ms: int, limit: int = 50) -> list[dict]:
        got = await self.call("POST", "/api/v1/message/query", body={
            "limit": limit, "offset": 0, "sort": "ASC", "after": int(after_ms),
            "with": ["chat", "attachment"]})
        return [m for m in got if isinstance(m, dict)] if isinstance(got, list) else []

    async def typing(self, chat: str, on: bool = True) -> None:
        if not await self.uses_private_api():
            return
        with contextlib.suppress(NotSent):
            await self.call("POST" if on else "DELETE", f"/api/v1/chat/{chat}/typing")

    async def read(self, chat: str) -> None:
        if not await self.uses_private_api():
            return
        with contextlib.suppress(NotSent):
            await self.call("POST", f"/api/v1/chat/{chat}/read")

    async def _send_one(self, handle: str, chat: str, text: str, private: bool) -> str:
        body = {"chatGuid": chat, "tempGuid": f"rouh-{uuid.uuid4()}", "message": text,
                "method": "private-api" if private else "apple-script"}
        try:
            got = await self.call("POST", "/api/v1/message/text", body=body)
        except NotSent as exc:
            # Nobody has written in this chat yet: start it, which sends the message too.
            if not handle or getattr(exc, "status", 0) not in (400, 404, 500):
                raise
            got = await self.call("POST", "/api/v1/chat/new", body={
                "addresses": [handle], "message": text, "service": "iMessage",
                "tempGuid": body["tempGuid"], "method": body["method"]})
            if isinstance(got, dict) and isinstance(got.get("messages"), list) and got["messages"]:
                got = got["messages"][-1]
        return str((got or {}).get("guid") or "") if isinstance(got, dict) else ""

    async def send_message(self, to: str, text: str) -> list[str]:
        """Text to a chat (its guid) or to a person (a number or an address), split to fit: the ids that went."""
        from . import telegram as tg

        handle = "" if ";" in to else clean_handle(to)
        chat = to if ";" in to else chat_guid(handle or to)
        if not handle:
            handle = handle_of_chat(chat)
        private = await self.uses_private_api()
        out = []
        for part in tg.split(text, LIMIT):
            out.append(await self._send_one(handle, chat, part, private))
        return out

    async def unsend(self, guid: str) -> None:
        await self.call("POST", f"/api/v1/message/{guid}/unsend", body={"partIndex": 0})

    async def hooks(self) -> list[dict]:
        got = await self.call("GET", "/api/v1/webhook")
        return [h for h in got if isinstance(h, dict)] if isinstance(got, list) else []

    async def add_hook(self, url: str) -> None:
        await self.call("POST", "/api/v1/webhook", body={"url": url, "events": ["new-message"]})

    async def drop_hook(self, ident) -> None:
        await self.call("DELETE", f"/api/v1/webhook/{ident}")


def hook_address(token: str) -> str:
    """The address BlueBubbles posts to, with the token in it; "" when Rouh has no public address."""
    from .config import config

    public = (config.public_url or "").rstrip("/")
    return f"{public}{ROUTE}?token={token}" if public and token else ""


async def _put_hook(bb: BlueBubbles, token: str) -> str:
    """Rouh's webhook on the Mac, once: an older one of Rouh's own, with another token, taken off. What
    happened, in words for the check."""
    url = hook_address(token)
    if not url:
        return "Rouh has no public address, so it asks the Mac for new messages every few seconds instead"
    base = url.split("?", 1)[0]
    try:
        have = await bb.hooks()
        for one in have:
            there = str(one.get("url") or "")
            if there.split("?", 1)[0] == base and there != url and one.get("id") is not None:
                with contextlib.suppress(NotSent):
                    await bb.drop_hook(one["id"])
        if not any(str(h.get("url") or "") == url for h in have):
            await bb.add_hook(url)
    except NotSent as exc:
        log.warning("imessage: the webhook could not be put on the Mac (%s); reading every %.0fs instead",
                    exc, EVERY_ALONE)
        return ("the Mac would not take Rouh's webhook, so Rouh asks it for new messages every few seconds "
                "instead (add the webhook by hand in BlueBubbles, API & Webhooks, for answers at once)")
    return "the Mac posts each new message to Rouh at once"


async def check(v: dict) -> tuple[dict, str]:
    """Whether BlueBubbles answers at this address with this password, is signed in to iMessage as somebody
    other than the owner, and can write to the owner; and Rouh's webhook put on it."""
    address = clean_address(v.get(ADDRESS_NAME))
    password = str(v.get(PASSWORD_NAME) or "").strip()
    owners = clean_handles(v.get(OWNER_NAME))
    token = re.sub(r"[^A-Za-z0-9_\-]", "", str(v.get(HOOK_NAME) or "")) or secrets.token_urlsafe(24)
    if not address:
        raise Refused("Give the BlueBubbles server's address, such as https://imac.example.ts.net:1234.")
    if not password:
        raise Refused("Give the BlueBubbles server's password, from its Settings on the Mac.")
    if not owners:
        raise Refused("Give your own iPhone number with its country code, and your Apple ID address if you "
                      "send iMessages from it too, separated by commas.")
    bb = BlueBubbles(address, password, timeout=12.0)
    try:
        await bb.ping()
        info = await bb.info()
    except NotSent as exc:
        if getattr(exc, "status", 0) in (401, 403):
            raise Refused("BlueBubbles did not take that password. Copy it again from its Settings on the "
                          "Mac.") from None
        raise Refused("BlueBubbles did not answer at that address. Check the Mac is awake, the server is "
                      "running, and this address reaches it from the internet.") from None
    account = clean_handle(info.get("detected_imessage") or info.get("detected_icloud") or "")
    if account and account in owners:
        raise Refused("That Mac is signed in to iMessage with your own Apple ID. Sign Messages there in with an "
                      "Apple ID of Rouh's own, so your messages to Rouh reach it and other people's to you do not.")
    try:
        await bb.send_message(owners[0], HELLO)
    except NotSent as exc:
        raise Refused(f"The Mac could not write to {owners[0]} on iMessage ({exc}).") from None
    hooked = await _put_hook(bb, token)
    private = "with" if bb.private_api else "without"
    said = (f"The Mac{' (' + account + ')' if account else ''} wrote to {owners[0]} on iMessage, {private} "
            f"BlueBubbles' Private API; {hooked}")
    return ({**v, ADDRESS_NAME: address, PASSWORD_NAME: password, OWNER_NAME: ", ".join(owners),
             HOOK_NAME: token, ACCOUNT_NAME: account}, said)


def hook_ok(token: str) -> bool:
    """Whether a post to the webhook carries this Rouh's token."""
    from . import service_keys

    want = service_keys.value(HOOK_NAME)
    return bool(want) and bool(token) and hmac.compare_digest(str(token), want)


def incoming_of(m: dict):
    """One message as the Mac has it, as the hub takes it; or None for what is not a direct message to
    Rouh with something in it (Rouh's own, a tapback, a group chat, an edit)."""
    from . import chat_apps

    if not isinstance(m, dict) or m.get("isFromMe"):
        return None
    if m.get("associatedMessageGuid") or m.get("associatedMessageType") not in (None, 0, "", "0"):
        return None                                         # a tapback on another message
    chats = [c for c in m.get("chats") or [] if isinstance(c, dict)]
    chat = str((chats[0] if chats else {}).get("guid") or "")
    handle = clean_handle(((m.get("handle") or {}).get("address")) if isinstance(m.get("handle"), dict) else "")
    if chat and not handle_of_chat(chat):
        log.warning("imessage: a message in a group chat, from %s, was ignored: only direct messages are read",
                    handle or "somebody")
        return None
    if not handle:
        handle = handle_of_chat(chat)
    if not handle:
        log.warning("imessage: a message from a handle that is no number and no address was ignored")
        return None
    text = str(m.get("text") or "").replace("￼", "").strip()
    files = len(m.get("attachments") or [])
    if not text and not files:
        return None
    stamp = int(m.get("dateCreated") or 0)
    return chat_apps.Incoming(app=APP, ident=handle, name="", text=text, message_id=str(m.get("guid") or ""),
                              at=(stamp / 1000.0) if stamp else time.time(), files=files,
                              where=chat or chat_guid(handle))


class Listener:
    """The webhook's nudges and a slower look for anything newer, each message handed to the hub once."""

    def __init__(self, hub) -> None:
        self.hub = hub
        self.task: asyncio.Task | None = None
        self._tasks: set[asyncio.Task] = set()
        self._lock = asyncio.Lock()

    def start(self) -> None:
        if self.task is None or self.task.done():
            self.task = asyncio.get_running_loop().create_task(self._loop())

    async def stop(self) -> None:
        task, self.task = self.task, None
        for one in [task, *self._tasks]:
            if one is not None and not one.done():
                one.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await one

    @staticmethod
    def client() -> BlueBubbles | None:
        from . import service_keys

        address, password = service_keys.value(ADDRESS_NAME), service_keys.value(PASSWORD_NAME)
        return BlueBubbles(address, password) if address and password else None

    # --- the webhook --------------------------------------------------------------------

    def posted(self, payload: dict) -> bool:
        """One post to the webhook, its token already checked: the message it names read back from the Mac
        in the background, so BlueBubbles is answered at once. Whether there was one to read."""
        from . import chat_apps

        if not isinstance(payload, dict) or payload.get("type") != "new-message":
            return False
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        guid = str(data.get("guid") or "")
        if not re.fullmatch(r"[A-Za-z0-9:;_\-+.@]{6,120}", guid) or data.get("isFromMe"):
            return False
        chat_apps.status(APP, listening=True, trouble="")
        task = asyncio.get_running_loop().create_task(self._from_hook(guid))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return True

    async def _from_hook(self, guid: str) -> None:
        try:
            bb = self.client()
            if bb is None:
                return
            # Only what the Mac itself says about the message counts: the post is just a nudge.
            m = await bb.message(guid)
            await self._take(m)
        except asyncio.CancelledError:
            raise
        except NotSent as exc:
            log.warning("imessage: a message the webhook named could not be read from the Mac (%s)", exc)
        except Exception:  # noqa: BLE001 - one message must never stop the next
            log.exception("imessage: a message could not be taken")

    # --- the look for anything newer ----------------------------------------------------

    async def _loop(self) -> None:
        from . import chat_apps

        misses = 0
        while True:
            try:
                bb = self.client()
                owner = await asyncio.to_thread(chat_apps.owner_idents, APP)
                if bb is None or not owner:
                    chat_apps.status(APP, listening=False)
                    await asyncio.sleep(chat_apps.IDLE_SECONDS)
                    continue
                await self._round(bb)
                chat_apps.status(APP, listening=True, trouble="")
                misses = 0
                await asyncio.sleep(EVERY if hook_address("x") else EVERY_ALONE)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - waited out
                misses += 1
                wait = chat_apps.BACKOFF[min(misses, len(chat_apps.BACKOFF)) - 1]
                said = str(exc) if isinstance(exc, NotSent) else type(exc).__name__
                chat_apps.status(APP, listening=False, trouble=said)
                if misses == 1 or misses % 10 == 0:
                    log.warning("imessage: the Mac could not be asked for messages (%s); trying again in %.0fs",
                                said, wait)
                await asyncio.sleep(wait)

    async def _round(self, bb: BlueBubbles) -> None:
        from . import chat_apps

        key = f"{chat_apps.STATE}{APP}:after"
        try:
            after = int(await asyncio.to_thread(chat_apps.state, key) or 0)
        except ValueError:
            after = 0
        if not after:
            # The first look: from now on, never the Mac's whole history.
            await asyncio.to_thread(chat_apps.set_state, key, str(int(time.time() * 1000)))
            return
        newest = after
        for m in await bb.newer(after):
            newest = max(newest, int(m.get("dateCreated") or 0))
            await self._take(m)
        if newest != after:
            await asyncio.to_thread(chat_apps.set_state, key, str(newest))

    # --- taking one ---------------------------------------------------------------------

    async def _take(self, m: dict) -> None:
        from . import chat_apps

        incoming = incoming_of(m)
        if incoming is None or not incoming.message_id:
            return
        key = f"{chat_apps.STATE}{APP}:seen"
        async with self._lock:
            # Once: the webhook and the look both see a message.
            seen = (await asyncio.to_thread(chat_apps.state, key)).split()
            if incoming.message_id in seen:
                return
            await asyncio.to_thread(chat_apps.set_state, key, " ".join((seen + [incoming.message_id])[-SEEN:]))
        await self.hub.take(incoming, self)

    async def say(self, incoming, text: str) -> None:
        bb = self.client()
        if bb is not None:
            await bb.typing(incoming.where, on=False)
            await bb.send_message(incoming.where, text)

    async def typing(self, incoming) -> None:
        bb = self.client()
        if bb is not None:
            await bb.read(incoming.where)
            await bb.typing(incoming.where)


async def send_to_contact(ident: str, text: str) -> str:
    """For the one outbox only (`mail_outbox._chat_app`): text to a trusted contact's handle."""
    bb = Listener.client()
    if bb is None:
        raise NotSent("iMessage is not set up on this Rouh.")
    ids = await bb.send_message(ident, text)
    return f"imessage:{ident}:{ids[-1] if ids else ''}"


# --- send_imessage, the tool ---------------------------------------------------------------

def _best_handle(card: dict) -> tuple[str, str]:
    """The number or address of a contact card a message to them goes to, and its label: a mobile number
    first, then any number, then an address."""
    phones = [p for p in card.get("phones") or [] if isinstance(p, dict) and clean_handle(p.get("number"))]

    def mobile(p):
        return bool(re.search(r"mobile|iphone|cell|моб", str(p.get("label") or ""), re.I))

    phones.sort(key=lambda p: not mobile(p))
    if phones:
        return clean_handle(phones[0]["number"]), str(phones[0].get("label") or "phone")
    for e in card.get("emails") or []:
        got = clean_handle((e or {}).get("address") if isinstance(e, dict) else e)
        if got:
            return got, "address"
    return "", ""


def find_recipient(who, to: str) -> tuple[str, str]:
    """Whom a message goes to: (the handle, how to say them). A number or an address is itself; a name is
    looked up in the owner's contacts, and must find exactly one person with a number or an address.
    ValueError says why not, in words for the model."""
    handle = clean_handle(to)
    if handle:
        return handle, handle
    name = str(to or "").strip()
    if not name:
        raise ValueError("Say who it goes to: a name from the contacts, a phone number or an address.")
    from .synapse.sources import contacts

    found = contacts.search(str(who.user_id), str(who.org_id), name, 5) if who is not None else []
    usable = [(c, *_best_handle(c)) for c in found]
    usable = [u for u in usable if u[1]]
    if not usable:
        raise ValueError(f"No contact called {name} has a phone number or an address to send an iMessage to. "
                         "Give the number itself.")
    exact = [u for u in usable if str(u[0].get("name") or "").strip().lower() == name.lower()]
    if len(exact) == 1:
        usable = exact
    if len(usable) > 1:
        names = ", ".join(str(u[0].get("name") or "?") for u in usable[:5])
        raise ValueError(f"Several contacts match {name}: {names}. Say which, by full name or number.")
    card, got, label = usable[0]
    return got, f"{card.get('name') or name} ({label} {got})"


async def send_for_owner(who, to: str, text: str) -> dict:
    """A message the owner asked Rouh to send, to anybody, from Rouh's Apple ID. {to, said, ids, undo}."""
    from . import sentlog

    bb = Listener.client()
    if bb is None:
        raise NotSent("iMessage is not set up on this Rouh: ‹owner› sets it up on Anatomy, Connections, iMessage "
                      "(/anatomy/connections/imessage).")
    handle, said = await asyncio.to_thread(find_recipient, who, to)
    ids = await bb.send_message(handle, text)
    with contextlib.suppress(Exception):
        sentlog.record(channel="imessage", to=said, text=text, message_id=ids[-1] if ids else "")
    undo = None
    if bb.private_api and any(ids):
        undo = {"kind": "imessage", "do": "unsend", "ids": [i for i in ids if i], "to": said,
                "at": time.time()}
    return {"to": handle, "said": said, "ids": ids, "undo": undo, "parts": len(ids)}


async def unsend(step: dict) -> list[str]:
    """What Rouh sent on iMessage, unsent with Apple's Undo Send, for What Rouh did (`unrestricted.undo`)."""
    if time.time() - float(step.get("at") or 0) > UNSEND_SECONDS:
        raise RuntimeError("Apple lets a message be unsent only within two minutes of sending it, and that "
                           "has passed")
    bb = Listener.client()
    if bb is None:
        raise RuntimeError("iMessage is not set up any more")
    try:
        for guid in step.get("ids") or []:
            await bb.unsend(str(guid))
    except NotSent as exc:
        raise RuntimeError(f"the Mac would not unsend it ({exc})") from None
    return [f"the iMessage Rouh sent to {step.get('to') or 'them'} is unsent"]
