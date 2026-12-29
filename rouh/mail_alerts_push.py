"""Google's note that a watched inbox changed: its address, what it says, and its token kept secret.

Pub/Sub posts to `PUSH_ROUTE` followed by the organisation's token, `read_push` takes the mailbox out
of what it posted, and `HidePushTokens` keeps that token, which is the whole credential, out of the
log (`rouh/project/asgi.py` puts it there).

One of the parts of `rouh/mail_alerts.py`.
"""
from __future__ import annotations

import json
import logging
import re

#: Where Google's Pub/Sub posts a note. The token follows it.
PUSH_ROUTE = "/hooks/gmail/"

# --- the push address in the log ----------------------------------------------------------

#: The Stripe webhook's address carries a token the same way (`rouh/payments.py`), hidden alike.
STRIPE_ROUTE = "/hooks/stripe/"
_TOKEN_IN_PATH = re.compile("(" + re.escape(PUSH_ROUTE) + "|" + re.escape(STRIPE_ROUTE)
                            + r")[^/?#\s\"]+")


def hide_token(text: str) -> str:
    """The same text with any push address's token blanked out."""
    return _TOKEN_IN_PATH.sub(r"\1(token)", text)


class HidePushTokens(logging.Filter):
    """Keep the push address's token out of the log, which others on the machine read.

    The same shape as `password_reset.HideResetTokens`: uvicorn's line for every
    request carries the path among its arguments, so they are rewritten before
    the line is formatted.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and any(
                isinstance(one, str) and (PUSH_ROUTE in one or STRIPE_ROUTE in one)
                for one in args):
            record.args = tuple(hide_token(one) if isinstance(one, str) else one
                                for one in args)
        elif isinstance(record.msg, str) and (PUSH_ROUTE in record.msg
                                              or STRIPE_ROUTE in record.msg):
            record.msg = hide_token(record.msg)
        return True


def read_push(body: dict) -> tuple[str, str] | None:
    """The mailbox and history id out of a Pub/Sub push, or None when it has neither.

    Pub/Sub wraps what Gmail published as base64 in `message.data`, and Gmail
    published `{"emailAddress": ..., "historyId": ...}`.
    """
    import base64

    message = (body or {}).get("message") if isinstance(body, dict) else None
    data = (message or {}).get("data") if isinstance(message, dict) else None
    if not isinstance(data, str) or not data:
        return None
    padded = data.strip() + "=" * (-len(data.strip()) % 4)
    inner = None
    # Standard base64 is what Pub/Sub sends; the URL-safe alphabet is accepted
    # as well, because nothing is lost by it.
    for decode in (lambda s: base64.b64decode(s, validate=True), base64.urlsafe_b64decode):
        try:
            inner = json.loads(decode(padded))
            break
        except (ValueError, TypeError):
            continue
    if not isinstance(inner, dict):
        return None
    address = str(inner.get("emailAddress") or "").strip()
    history = str(inner.get("historyId") or "").strip()
    if not address:
        return None
    return address, history
