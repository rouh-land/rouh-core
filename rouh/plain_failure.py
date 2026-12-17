"""A failure, said to the person in a plain sentence: what went wrong and what to do.

Petar, 17 December 2026, on problem R3 of task 232's map ("Raw errors in the chat"): "Fix that one".
The testers had met it 119 times: an error code, a dump of brackets and ids, a `127.0.0.1` address or
a Python exception's name where the answer should have been. Tester Hades, problem 11401: "I asked for
the time and got a dump of brackets, IDs, a localhost URL ... it never actually answered." The pick:
no raw codes, tool output or local addresses ever reach the chat as the answer; when something fails
the person gets a plain sentence of what went wrong and what to do, and a busy or overloaded model says
so within a minute instead of leaving silence or a dump.

The places that turned a failure into words each wrote what came back as it came:

- Claude Code's own failure, `API Error: 529 {"type":"error","error":{"type":"overloaded_error",...},
  "request_id":"req_..."}`, as the chat's answer and again after "Claude Code could not answer:".
- Claude Code trying again by itself, written into the answer once a try as "**Claude subscription:**
  Claude Code is trying again: overloaded_error".
- A turn that broke anywhere else in Rouh, as the exception's own words.
- A night job's failure in the morning's notice, as `ConnectError: [Errno 111] Connection refused`
  with the address it could not reach.

Each of them now asks `words` (a whole sentence) or `reason` (the clause after "because"). Both read the
raw text only to tell which failure it is; the raw text itself stays in the logs and on server_health,
which is where whoever mends it looks. Words that are already plain pass through unchanged, so a
sentence a part of Rouh wrote for the person is never replaced by a vaguer one.

Standard library only: the one program reads it too (`one/claude_chat.py`).
"""
from __future__ import annotations

import re

#: Who answered, by default: the model's company. A caller that asked something else names it.
MODEL = "Anthropic, the AI service Rouh thinks with,"

#: Marks of text written for a machine, not a person: a JSON body, a request or object id, an
#: exception's class name, an errno, a traceback, a local address, an escaped newline.
_RAW = re.compile(
    r"""\{\s*"|"\s*:\s*["{\[\d]|request_id|req_[A-Za-z0-9]{8,}|\b[a-z]+_error\b|"""
    r"""\b[A-Z][A-Za-z]+(?:Error|Exception|Timeout)\b|\[?Errno\s*-?\d+\]?|Traceback|\bFile "|"""
    r"""https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[::1\]|10\.\d|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)|"""
    r"""\\n|<untrusted-content-|\bAPI Error\b|run /login\b|(?:stopped|exited) with (?:exit )?code -?\d+|\d+\s*tokens?\s*>|\bHTTP(?:\s+Error)?\s*\d{3}\b|\b(?:status|code)\s*[:=]?\s*\d{3}\b""",
    re.I,
)

#: What each kind of failure is, as a clause after "because", and what to do about it. In order: the
#: first that matches says it. `{who}` is the service that failed.
_KINDS: tuple[tuple[re.Pattern, str, str], ...] = (
    (re.compile(r"overloaded|\b529\b|too busy", re.I),
     "{who} is too busy to answer right now", "Nothing is wrong on your side: ask again in a minute."),
    (re.compile(r"rate.?limit|too many requests|\b429\b", re.I),
     "{who} asked Rouh to slow down: too many requests at once", "Nothing is wrong on your side: ask again in a minute."),
    (re.compile(r"credit balance|billing|payment required|\b402\b", re.I),
     "{who} turned the request away because of a billing problem on the account",
     "Check the account's billing, then ask again."),
    (re.compile(r"invalid.{0,12}(?:api.?)?key|authentication|unauthori[sz]ed|\b401\b|/login|not signed in|"
                r"oauth token|token (?:has )?expired", re.I),
     "{who} did not accept Rouh's sign-in or key",
     "Sign it in again, or check the key, under Settings (Anatomy), Connections, then ask again."),
    (re.compile(r"permission|forbidden|\b403\b", re.I),
     "{who} would not let Rouh do that", "Check what the key or sign-in is allowed, under Settings (Anatomy), Connections."),
    (re.compile(r"prompt is too long|input is too long|context (?:window|length)|too many tokens", re.I),
     "the conversation is longer than the model can read at once",
     "Start a side chat, or a new chat, with only what is needed."),
    (re.compile(r"not.?found_error|model[^.]{0,40}not (?:found|available)|unknown model|invalid model", re.I),
     "the model picked for this is not available", "Pick another under Settings (Anatomy), Behaviour, Models."),
    (re.compile(r"timed? ?out|timeout|deadline exceeded|took too long", re.I),
     "{who} took too long to answer", "Ask again; if it keeps happening, it is busy, so try again in a few minutes."),
    (re.compile(r"connect(?:ion)?(?:error| error| refused| reset| failed| closed| lost| aborted)|"
                r"econn(?:refused|reset)|errno\s*-?\d+|name or service not known|getaddrinfo|"
                r"temporary failure in name resolution|network is unreachable|no route to host|"
                r"server disconnected|remote ?protocol|broken pipe|eof occurred|ssl", re.I),
     "{who} could not be reached", "Check the internet connection, then ask again in a minute."),
    (re.compile(r"\b5\d\d\b|server.?error|internal error|api_error|bad gateway|service unavailable", re.I),
     "{who} had a problem on its side", "Nothing is wrong on your side: ask again in a minute."),
)


def looks_raw(text: str) -> bool:
    """Whether these words were written for a machine rather than a person."""
    return bool(_RAW.search(str(text or "")))


def kind(text: str) -> int | None:
    """Which of the known failures this is (an index into `_KINDS`), or None."""
    text = str(text or "")
    for i, (pattern, _, _) in enumerate(_KINDS):
        if pattern.search(text):
            return i
    return None


def reason(text: str, who: str = MODEL) -> str:
    """The failure as a short clause ("Anthropic is too busy to answer right now"), or "" when it is
    none of the known ones. Never the raw words."""
    found = kind(text)
    return _KINDS[found][1].format(who=who) if found is not None else ""


def busy(text: str) -> bool:
    """Whether this failure is the model being busy or slowed down: waited out, not mended."""
    found = kind(text)
    return found is not None and found in (0, 1, len(_KINDS) - 1)


def _sentence(text: str) -> str:
    """Words as a sentence: a capital first and a stop at the end."""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?)*" else text + "."


def words(text: str, *, who: str = MODEL) -> str:
    """The failure in one or two plain sentences: what went wrong and what to do.

    Words that are already plain come back as they are. Raw ones that are none of the known failures
    become a sentence that says so without them."""
    text = " ".join(str(text or "").split())
    found = kind(text)
    if found is not None and (looks_raw(text) or not text):
        clause, todo = _KINDS[found][1], _KINDS[found][2]
        clause = clause.format(who=who)
        return f"{clause[0].upper()}{clause[1:]}. {todo}"
    if text and not looks_raw(text):
        return _sentence(text)
    if found is not None:
        clause, todo = _KINDS[found][1].format(who=who), _KINDS[found][2]
        return f"{clause[0].upper()}{clause[1:]}. {todo}"
    return ("Something went wrong part way, and it did not say what in words. "
            "Send your message again; if it keeps happening, the details are in Rouh's log.")


__all__ = ["MODEL", "busy", "kind", "looks_raw", "reason", "words"]
