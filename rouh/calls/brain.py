"""The call brain: one per Rouh, fed by every vendor (spec, "Rouh side: the call brain").

A vendor turns the caller's speech into text and Rouh's text into speech; everything between is here.
Adapters only translate their wire format into three calls: `start` when the call connects, `reply`
for each thing the caller says (Rouh's words come back as they are written, so the first are spoken
before the rest exist), `interrupted` when the caller speaks over Rouh, and `finish` when it ends.

**Who may get what is decided here, in code, never by the model.** At the start the caller's number
is matched: one of the owner's own numbers is the owner; a number the owner linked to a trusted
contact is that contact; anybody else is a stranger. What the model is told is built from that, so a
stranger's call holds nothing private for the model to say. A caller id can be faked, so until the
grant-checked look-ups of milestone 3 (with a check that the caller is who the number says), every
caller - the owner included - can only leave a message: nothing private is in the call's context.

**The model** is the one the Models page gives the "phone" use, through the LLM service
(`llm.ask`). It speaks plain words and asks for a tool with a mark Rouh strips before anything is
spoken: `[[message: the gist]]` takes a message, `[[end]]` ends the call politely. Each tool runs
Rouh's own code; the model never grants anything itself.

**Fallback.** When the model does not start answering within `FALLBACK_AFTER` seconds, or fails,
the caller hears `FALLBACK` and the call record says so.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field

from . import record

log = logging.getLogger("rouh.calls.brain")

USE = "phone"
FALLBACK_AFTER = 8.0
FALLBACK = "Sorry, I'm having trouble on my side. I'll make sure the message gets through."
MAX_WORDS = 160
HISTORY_TURNS = 24
SILENCE_PROMPT = "Are you still there?"

#: The tools a caller of each kind may have run for them. Milestone 2: messages only.
TOOLS = {"owner": ("message", "end"), "trusted": ("message", "name", "end"),
         "stranger": ("message", "name", "end")}

MARK = re.compile(r"\[\[\s*([a-z_]+)\s*(?::\s*(.*?))?\s*\]\]", re.S)


@dataclass
class Session:
    call_id: str
    org_id: str
    user_id: str
    caller: dict
    direction: str
    owner_name: str
    lab: bool = False
    history: list = field(default_factory=list)
    ending: bool = False
    finished: bool = False
    spoken_any: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


SESSIONS: dict[str, Session] = {}


# --- who is calling -----------------------------------------------------------------------

def identify(org_id: str, number: str) -> dict:
    """The caller, matched by number: {"kind": "owner"|"trusted"|"stranger", "name", "contact_id"}."""
    n = record.clean_number(number)
    if not n:
        return {"kind": "stranger", "name": "", "contact_id": ""}
    row = record.setup(org_id)
    owners = {record.clean_number(x) for x in (row.owner_numbers or [])}
    try:
        from rouh import chat_apps

        for app in ("signal", "whatsapp", "imessage"):
            owners.update(record.clean_number(x) for x in chat_apps.owner_idents(app))
    except Exception:  # noqa: BLE001 - the apps unset: only the page's numbers
        log.debug("the owner's app numbers could not be read", exc_info=True)
    if n in owners:
        return {"kind": "owner", "name": "", "contact_id": ""}
    try:
        from rouh.models import ChatAppLink

        link = (ChatAppLink.objects.select_related("contact")
                .filter(org_id=str(org_id), ident=n, contact__trusted=True).first())
        if link is not None:
            return {"kind": "trusted", "name": link.contact.name or "", "contact_id": str(link.contact_id)}
    except Exception:  # noqa: BLE001
        log.debug("trusted contacts could not be read", exc_info=True)
    return {"kind": "stranger", "name": "", "contact_id": ""}


def owner_name(user_id: str) -> str:
    from rouh import owner

    found = owner.of(user_id) if user_id else None
    return (found.name if found else "") or "the owner"


def greeting(org_id: str, caller: dict, owner: str, direction: str = "inbound") -> str:
    row = record.setup(org_id)
    if direction == "outbound":
        return f"Hello, this is Rouh, an AI assistant calling for {owner}."
    if caller.get("kind") == "owner":
        return f"Hi {owner}, it's Rouh. What can I do?"
    if row.greeting:
        return row.greeting.replace("{owner}", owner)
    name = caller.get("name", "").split(" ")[0] if caller.get("kind") == "trusted" else ""
    hi = f"Hi {name}, " if name else "Hello, "
    return f"{hi}this is Rouh, {owner}'s AI assistant. {owner} can't take the call right now. How can I help?"


# --- what the model is told ---------------------------------------------------------------

def system_for(s: Session) -> str:
    kind = s.caller.get("kind", "stranger")
    who = {"owner": f"{s.owner_name} themself, calling their own assistant",
           "trusted": f"{s.caller.get('name') or 'a trusted contact'}, somebody {s.owner_name} knows",
           "stranger": "somebody Rouh does not know"}[kind]
    tools = TOOLS.get(kind, ("message", "end"))
    lines = [
        f"You are Rouh, {s.owner_name}'s AI assistant, on a phone call. You are speaking, not writing: "
        "everything you write is read aloud by a voice.",
        f"The caller is {who}.",
        "Say it plainly if asked: you are an AI assistant.",
        "Keep every answer to one or two short sentences. No lists, no markdown, no emoji, no links. "
        "Say numbers and times the way a person says them.",
        f"You know nothing about {s.owner_name}'s schedule, whereabouts, contacts or business, and you "
        "never guess or promise anything on their behalf: no bookings, no commitments, no money. If asked, "
        f"say you can't share that and offer to take a message for {s.owner_name}.",
        "Tools: you run one by writing its mark anywhere in your answer; the caller never hears a mark.",
    ]
    if "message" in tools:
        lines.append("[[message: who is calling, how to reach them, and what it is about, in one or two "
                     "sentences]] - takes a message for "
                     f"{s.owner_name}. Ask for their name and what it is about first if you don't know, "
                     "then take it, then tell them it will be passed on.")
    if "name" in tools:
        lines.append("[[name: the name the caller gave, and their company if they said one]] - once they say "
                     "who they are. It is shown as what they said, never as checked.")
    if "end" in tools:
        lines.append("[[end]] - ends the call after what you say with it. Use it once the caller is done, "
                     "with a short goodbye.")
    lines.append(f"The caller's number is {s.caller.get('number') or 'withheld'}.")
    return "\n".join(lines)


class Marks:
    """Strips tool marks from words as they stream, keeping each mark whole for after."""

    def __init__(self) -> None:
        self.held = ""
        self.found: list[tuple[str, str]] = []

    def feed(self, text: str) -> str:
        self.held += text
        out = ""
        while True:
            i = self.held.find("[[")
            if i < 0:
                # A lone "[" at the end may be a mark's start.
                if self.held.endswith("["):
                    out, self.held = out + self.held[:-1], "["
                else:
                    out, self.held = out + self.held, ""
                return out
            out += self.held[:i]
            j = self.held.find("]]", i)
            if j < 0:
                self.held = self.held[i:]
                return out
            m = MARK.fullmatch(self.held[i:j + 2])
            if m:
                self.found.append((m.group(1), (m.group(2) or "").strip()))
            self.held = self.held[j + 2:]

    def rest(self) -> str:
        left, self.held = self.held, ""
        return "" if left.startswith("[[") else left


# --- the call -----------------------------------------------------------------------------

async def start(*, org_id: str, user_id: str, call_id: str, caller: dict, direction: str = "inbound",
                lab: bool = False) -> Session:
    name = await asyncio.to_thread(owner_name, user_id)
    s = Session(call_id=call_id, org_id=org_id, user_id=user_id, caller=caller, direction=direction,
                owner_name=name, lab=lab)
    SESSIONS[call_id] = s
    return s


async def session(call_id: str) -> Session | None:
    """The live session, or one made again from the record (a restart, or a second vendor socket)."""
    s = SESSIONS.get(call_id)
    if s is not None:
        return s
    row = await asyncio.to_thread(record.call, call_id)
    if row is None or row.ended_at:
        return None
    caller = {"kind": row.caller_kind, "name": row.caller_name, "contact_id": row.contact_id,
              "number": row.from_number if row.direction == "inbound" else row.to_number}
    s = await start(org_id=row.org_id, user_id=row.user_id, call_id=call_id, caller=caller,
                    direction=row.direction, lab=row.lab)
    for line in row.transcript or []:
        s.history.append({"role": "user" if line.get("who") == "caller" else "assistant",
                          "content": line.get("text") or ""})
    return s


def said_first(s: Session, words: str) -> None:
    """The greeting the vendor speaks, as the first thing Rouh said."""
    s.history.append({"role": "assistant", "content": words})
    record.add_line(s.call_id, "rouh", words)


async def reply(call_id: str, said: str, send, *, heard_at: float | None = None) -> dict:
    """Answer what the caller said. `send(text, last)` is awaited with each piece to speak, in order.

    Gives back {"end": bool, "fallback": bool}."""
    s = await session(call_id)
    if s is None:
        await send("Sorry, this call can't go on. Goodbye.", True)
        return {"end": True, "fallback": True}
    async with s.lock:
        return await _reply(s, said, send, heard_at or time.monotonic())


async def _reply(s: Session, said: str, send, began: float) -> dict:
    from rouh import llm

    said = (said or "").strip()
    await asyncio.to_thread(record.add_line, s.call_id, "caller", said)
    s.history.append({"role": "user", "content": said or "(silence)"})
    messages = _messages(s)
    queue: asyncio.Queue = asyncio.Queue()
    marks = Marks()
    spoken: list[str] = []
    first_at: list[float] = []

    def on_text(piece: str) -> None:
        queue.put_nowait(piece)

    async def speak() -> None:
        while True:
            piece = await queue.get()
            if piece is None:
                break
            out = marks.feed(piece)
            if out:
                if not first_at:
                    first_at.append(time.monotonic())
                spoken.append(out)
                await send(out, False)

    speaker = asyncio.create_task(speak())
    fallback = False
    try:
        asking = llm.ask(USE, system=system_for(s), messages=messages, max_tokens=MAX_WORDS * 2,
                         org_id=s.org_id, purpose=USE, session_id=s.call_id,
                         subject="a phone call", on_text=on_text)
        task = asyncio.ensure_future(asking)
        # The fallback comes when nothing has been said in time, not when the whole answer is slow.
        deadline = time.monotonic() + FALLBACK_AFTER
        while not task.done():
            await asyncio.wait({task}, timeout=0.1)
            if not task.done() and not spoken and not first_at and time.monotonic() > deadline:
                task.cancel()
                raise TimeoutError("the model did not start answering in time")
        task.result()
    except Exception as exc:  # noqa: BLE001 - a call never goes silent
        fallback = True
        log.warning("phone call %s: the brain failed (%s)", s.call_id, type(exc).__name__)
        await asyncio.to_thread(record.add_error, s.call_id, f"brain: {type(exc).__name__}")
    queue.put_nowait(None)
    await speaker
    tail = marks.rest()
    if tail and not fallback:
        spoken.append(tail)
        await send(tail, False)
    text = "".join(spoken).strip()
    if fallback and not text:
        text = FALLBACK
        await send(FALLBACK, False)
        await asyncio.to_thread(record.add_action, s.call_id, "fallback", line=FALLBACK)
    if first_at or text:
        ms = int(((first_at[0] if first_at else time.monotonic()) - began) * 1000)
        await asyncio.to_thread(record.add_latency, s.call_id, ms, first=not s.spoken_any)
        s.spoken_any = True
    s.history.append({"role": "assistant", "content": text})
    await asyncio.to_thread(record.add_line, s.call_id, "rouh", text)
    end = await _act(s, marks.found)
    await send("", True)
    return {"end": end, "fallback": fallback}


def _messages(s: Session) -> list:
    """The conversation as the model reads it: alternating, starting with the caller."""
    out: list = []
    for m in s.history[-HISTORY_TURNS:]:
        if out and out[-1]["role"] == m["role"]:
            out[-1] = {"role": m["role"], "content": out[-1]["content"] + "\n" + m["content"]}
        else:
            out.append(dict(m))
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out or [{"role": "user", "content": "(the caller is silent)"}]


async def _act(s: Session, found: list) -> bool:
    """Run the tools the model asked for, each only if this caller may have it. True to end the call."""
    allowed = TOOLS.get(s.caller.get("kind", "stranger"), ())
    end = False
    for name, arg in found:
        if name not in allowed:
            await asyncio.to_thread(record.add_action, s.call_id, "refused", tool=name)
            continue
        if name == "message":
            await asyncio.to_thread(record.add_action, s.call_id, "message", gist=arg[:600],
                                    number=s.caller.get("number", ""))
        elif name == "name" and arg:
            await asyncio.to_thread(record.add_action, s.call_id, "name", said=arg[:120])
        elif name == "end":
            end = True
            await asyncio.to_thread(record.add_action, s.call_id, "end")
    if end:
        s.ending = True
    return end


async def interrupted(call_id: str, heard: str) -> None:
    s = SESSIONS.get(call_id)
    if s is not None and s.history and s.history[-1]["role"] == "assistant":
        s.history[-1]["content"] = (heard or "").strip() + " (cut off by the caller)"
    await asyncio.to_thread(record.cut_last, call_id, heard)
    await asyncio.to_thread(record.add_action, call_id, "interrupted", heard=(heard or "")[:300])


async def finish(call_id: str, *, outcome: str = "", duration_s: int | None = None) -> None:
    """The call is over: its record closed and the owner told, once."""
    s = SESSIONS.pop(call_id, None)
    if s is not None:
        s.finished = True
    row = await asyncio.to_thread(record.call, call_id)
    if row is None:
        return
    fields: dict = {}
    if not row.ended_at:
        fields["ended_at"] = time.time()
    if duration_s is not None:
        fields["duration_s"] = int(duration_s)
    actions = row.actions or []
    messages = [a for a in actions if a.get("kind") == "message"]
    if not row.outcome or row.outcome in ("live", "answered"):
        fields["outcome"] = (outcome if outcome and outcome != "answered" else
                             "message" if messages else
                             "fallback" if any(a.get("kind") == "fallback" for a in actions) else
                             outcome or ("answered" if row.transcript else "missed"))
    if not row.summary:
        fields["summary"] = _summary(row, messages)
    if fields:
        await asyncio.to_thread(record.change, call_id, **fields)
    if not row.told_owner and (row.transcript or messages):
        await _tell(row, messages, fields.get("summary") or row.summary)


def _who(row) -> str:
    if row.caller_kind == "owner":
        return "You"
    said = record.said_name(row)
    return row.caller_name or (f"{said} ({row.from_number or 'withheld'})" if said else "") \
        or row.from_number or "A withheld number"


def _summary(row, messages) -> str:
    if messages:
        return f"{_who(row)} left a message: {messages[-1].get('gist', '')}"[:600]
    n = sum(1 for line in (row.transcript or []) if line.get("who") == "caller")
    return f"{_who(row)} called; {n} thing{'s' if n != 1 else ''} said, no message left."


async def _tell(row, messages, summary: str) -> None:
    """The owner told on their usual channel: who called and what happened, with the call's page.
    A lab call is never sent to the owner: it only marks what it would have said."""
    await asyncio.to_thread(record.change, row.call_id, told_owner=True)
    if row.lab:
        return
    from rouh import notices
    from rouh.tenancy import Tenancy

    try:
        who = Tenancy().identity_of(row.user_id) if row.user_id else None
    except Exception:  # noqa: BLE001
        who = None
    title = (f"{_who(row)} left a message by phone" if messages else f"{_who(row)} called Rouh's number")
    link = f"{record.PAGE}/{row.call_id}"
    # The title says who; the body is the message itself, so the number is said once.
    body = (messages[-1].get("gist") or summary) if messages else summary
    await notices.notify(title=title, body=body, link=link, link_label="Open the call", kind="phone",
                         key=f"phone:{row.call_id}", phone_text=f"{title}: {body}", who=who)
