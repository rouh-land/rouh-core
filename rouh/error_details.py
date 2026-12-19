"""What went wrong, in two layers: plain words for the person, and the details for whoever helps.

Petar, 19 December 2026, on item 15 of the launch list (task 197, step 197-09, "Error messages, and
when things go wrong"): "Make errors human readable - so they work both for non-technical users but
also give useful information to technical people." Before this, Rouh said a failure in one of two
ways. Either it gave the raw words of a machine ("HTTPError: 403 ...", a Python exception), or,
since task 232's R3 and step 197-22, it gave a plain sentence and dropped the raw words. They were
kept only in the log, which a person helping from outside cannot read.

So every error the person sees is one shape:

1. **The plain words** (`message`): what happened, whether anything was lost or undone, and the one
   next thing to do. These come from the parts that already say failures plainly
   (`plain_failure.words`, `key_trouble.said`, `spending_limit.words_of`). They are never the raw
   words.
2. **The details** (`details`), folded under "Details" on the screen and copied by Copy for help:
   which service, the error's type, status and code, its own words (with any key or token taken
   out), where in Rouh it happened, when, and a short reference. The same reference is written in
   Rouh's log, so whoever reads the log finds the line in one search.

`of(exc, ...)` gives the details of an exception, `of_text(said, ...)` those of words that came back
as text, `lines(details)` the details as plain lines, and `shape(...)` both layers at once. The page
draws them with `errorTech` in `rouh/static/app/notices.js`. `refuse` (`rouh/web/common.py`) runs every
refusal of the API through `plain_refusal`, so a refusal still in raw words reaches the page as a
plain sentence with its details beside it.

Standard library only, besides Rouh's own `plain_failure`.
"""
from __future__ import annotations

import logging
import re
import secrets
from datetime import datetime, timezone

from . import plain_failure

log = logging.getLogger("rouh.errors")

#: The most of the raw words kept in the details: enough to tell one failure from another.
MOST = 600

#: What is never shown or copied, even inside the details: keys, tokens, passwords and cookies.
_SECRETS = (
    re.compile(r"\b(?:sk|rk|pk)-(?:ant-|proj-|live-|test-)?[A-Za-z0-9_\-]{12,}"),
    re.compile(r"\bxai-[A-Za-z0-9]{12,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bya29\.[0-9A-Za-z_\-.]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=\-]{8,}"),
    re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|password|passwd|"
               r"client[_-]?secret|authorization|cookie|sessionid)(\"?\s*[:=]\s*\"?)[^\s\"',;&}]+"),
    re.compile(r"(?i)(://[^/\s:@]+:)[^@\s/]+(?=@)"),
)


def scrub(text) -> str:
    """Words with every key, token, password and cookie in them replaced by ‹hidden›, on one line,
    cut to `MOST` characters."""
    text = " ".join(str(text or "").split())
    for pattern in _SECRETS:
        if pattern.groups >= 2:
            text = pattern.sub(lambda m: m.group(1) + m.group(2) + "‹hidden›", text)
        elif pattern.groups == 1:
            text = pattern.sub(lambda m: m.group(1) + "‹hidden›", text)
        else:
            text = pattern.sub("‹hidden›", text)
    return text if len(text) <= MOST else text[: MOST - 1] + "…"


def _status(exc) -> int | None:
    for attr in ("status_code", "status", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and 100 <= value < 600:
            return value
    value = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(value, int):
        return value
    resp = getattr(exc, "resp", None)        # googleapiclient's HttpError
    value = getattr(resp, "status", None)
    return int(value) if isinstance(value, int) or (isinstance(value, str) and value.isdigit()) else None


def _code(exc) -> str:
    """The service's own word for the failure ("overloaded_error", "insufficient_quota"), or ""."""
    for attr in ("type", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, str) and value and len(value) < 80:
            return value
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        inner = body.get("error") if isinstance(body.get("error"), dict) else body
        for key in ("type", "code"):
            if isinstance(inner.get(key), str) and inner[key]:
                return inner[key][:80]
    return ""


def _words(exc) -> str:
    """What the failure said about itself, out of whatever envelope it came in."""
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        inner = body.get("error") if isinstance(body.get("error"), dict) else body
        said = inner.get("message") or inner.get("detail") or inner.get("error")
        if isinstance(said, str) and said:
            return said
    said = getattr(exc, "message", None)
    if isinstance(said, str) and said:
        return said
    return str(exc) or type(exc).__name__


def _request_id(exc) -> str:
    rid = getattr(exc, "request_id", None)
    if isinstance(rid, str) and rid:
        return rid
    headers = getattr(getattr(exc, "response", None), "headers", None)
    if headers is not None:
        try:
            for name in ("request-id", "x-request-id", "openai-request-id", "cf-ray"):
                value = headers.get(name)
                if value:
                    return str(value)[:80]
        except Exception:  # noqa: BLE001 - a header that cannot be read is no header
            return ""
    return ""


def _new_ref() -> str:
    return secrets.token_hex(4)


def _done(found: dict, *, where: str, service: str) -> dict:
    found = {k: v for k, v in found.items() if v not in (None, "")}
    found["at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    found["ref"] = _new_ref()
    # The same reference in the log, so the line is found in one search.
    log.info("error ref %s, where %s, service %s: %s %s %s", found["ref"], where or "-", service or "-",
             found.get("error", ""), found.get("status", ""), found.get("said", ""))
    return found


def of(exc: BaseException | None, *, service: str = "", where: str = "", said: str = "") -> dict:
    """The details of one failure, for whoever helps: never shown first, always folded.

    `service` is who failed ("Anthropic", "Google", "Rouh's server"), `where` the part of Rouh it
    happened in ("chat answer", "archiving a run"), `said` words to use in place of the exception's."""
    if exc is None:
        return of_text(said, service=service, where=where)
    return _done({
        "service": service,
        "where": where,
        "error": type(exc).__name__,
        # A failure inside a stream that had already answered 200 carries that 200, which says nothing.
        "status": st if (st := _status(exc)) and st >= 400 else None,
        "code": _code(exc),
        "said": scrub(said or _words(exc)),
        "request_id": _request_id(exc),
    }, where=where, service=service)


def of_text(said: str, *, service: str = "", where: str = "", status: int | None = None) -> dict:
    """The details of a failure that came back only as words."""
    return _done({"service": service, "where": where, "status": status, "said": scrub(said)},
                 where=where, service=service)


#: Each field of the details, by the name it is shown with, in the order shown.
LABELS = (("service", "Service"), ("where", "Where in Rouh"), ("error", "Error type"), ("status", "Status"),
          ("code", "Code"), ("said", "What it said"), ("request_id", "Request id"), ("at", "When"),
          ("ref", "Reference in Rouh's log"))


def lines(details: dict | None) -> list[str]:
    """The details as "Label: value" lines, in a fixed order."""
    if not details:
        return []
    return [f"{label}: {details[key]}" for key, label in LABELS if details.get(key) not in (None, "")]


def plain_words(exc_or_text, *, who: str = "Rouh") -> str:
    """The failure in plain words: a sentence already plain stays as it is, raw words become what
    they mean and what to do (`plain_failure.words`)."""
    text = exc_or_text if isinstance(exc_or_text, str) else _words(exc_or_text)
    return plain_failure.words(str(text)[:MOST], who=who)


def shape(exc: BaseException | None = None, *, message: str = "", service: str = "", where: str = "",
          said: str = "") -> dict:
    """Both layers at once: ``{"message": plain words, "details": {...}}``. `message` is the plain
    sentence when the caller already has one; otherwise it is worked out from the failure."""
    details = of(exc, service=service, where=where, said=said)
    if not message:
        message = plain_words(said or exc or "", who=service or "Rouh")
    return {"message": message, "details": details}


def plain_refusal(message: str, *, where: str = "") -> tuple[str, dict | None]:  # noqa: C901
    """A refusal's words, as the page is sent them: plain words stay as they are, with no details;
    raw ones become plain words and their details. (`rouh/web/common.py`, `refuse`)"""
    text = str(message or "")
    if not plain_failure.looks_raw(text):
        return text, None
    details = of_text(text, service="Rouh's server", where=where)
    # "It could not be saved here: [Errno 13] ...": the plain words before the machine's are kept.
    head, sep, _ = text.partition(": ")
    if sep and len(head.split()) >= 3 and not plain_failure.looks_raw(head):
        return f"{head.rstrip('.')}. {AGAIN}", details
    # Only the failures that mean the same wherever they happen are named; a refused key or a missing
    # model is a model's, and here could be anything's.
    found = plain_failure.kind(text)
    if found is not None and found in _ANYWHERE:
        return plain_failure.words(text[:MOST], who="The service Rouh asked"), details
    # Nothing tells what it was: say so, that it was not done, and where the details are.
    return UNKNOWN, details


#: Which of `plain_failure`'s kinds read the same in any refusal: busy, slowed down, too slow, not
#: reached, a problem on the other side.
_ANYWHERE = {i for i, (_, clause, _) in enumerate(plain_failure._KINDS)
             if any(w in clause for w in ("too busy", "slow down", "took too long", "could not be reached",
                                          "problem on its side"))}

#: What to do after a refusal whose plain words say what failed.
AGAIN = "Try again; if it happens again, tell whoever helps you with Rouh."


#: A failure inside Rouh that its words do not explain: it was refused, so nothing was done.
UNKNOWN = ("Something went wrong inside Rouh, so that was not done. Try again; if it happens again, "
           "tell whoever helps you with Rouh.")


__all__ = ["LABELS", "MOST", "lines", "of", "of_text", "plain_refusal", "plain_words", "scrub", "shape"]
