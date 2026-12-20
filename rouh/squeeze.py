"""Rouh's answers, compressed on their way out when the browser can read them so.

20 December 2026, looking for where the time of Petar's slow pages went: since 11 December Petar
reaches his Rouh through the relay (`pepe.rouh.is`), which passes answers on as they are, and the
edge that compressed them (`encode zstd gzip`, deploy/stack/compose.yml) is off. So every answer
crossed the internet whole: a step's page 4.7 MB, the General chat's cards 650 KB, Mutations
480 KB. Text compresses to a fifth or less.

So an answer is compressed with gzip here when all of these hold:

- the browser said it reads gzip (``Accept-Encoding``);
- it is text a page reads (HTML, JSON, CSS, JavaScript, SVG, plain text), and nothing has encoded
  it already;
- it is not a stream of events (`text/event-stream`), which goes as it is, untouched; every other
  answer's pieces are held until the last and compressed together (up to `MOST`);
- it is at least `SMALLEST` bytes: below that the saving is not worth the time.

A large body is compressed on a thread, so the server's loop never waits on it.
"""
from __future__ import annotations

import asyncio
import gzip

#: The smallest answer worth compressing, in bytes.
SMALLEST = 16 * 1024
#: Bodies over this are compressed on a thread.
ON_A_THREAD = 256 * 1024
#: gzip's level: quick, and most of the saving.
LEVEL = 5

_TEXT = (b"text/", b"application/json", b"application/javascript", b"application/x-javascript",
         b"image/svg+xml", b"application/xml", b"application/manifest+json")


def _accepts_gzip(scope) -> bool:
    for name, value in scope.get("headers") or ():
        if name == b"accept-encoding":
            return b"gzip" in value.lower()
    return False


def _worth(headers) -> bool:
    kind = b""
    for name, value in headers:
        low = name.lower()
        if low == b"content-encoding":
            return False
        if low == b"content-type":
            kind = value.lower()
    if kind.startswith(b"text/event-stream"):
        # Events as they come: never held back for a body.
        return False
    return any(kind.startswith(t) for t in _TEXT)


#: The most held back to be compressed; past it the answer goes as it is.
MOST = 32 * 1024 * 1024


def wrap(app):
    """The ASGI app, with its whole text answers compressed for a browser that reads gzip.

    Django hands even a whole answer over in pieces of 64 KB, so the pieces of a text answer are
    held and compressed together once the last has come; an answer past `MOST` is sent as it is,
    from the pieces held. Event streams are never held (`_worth`)."""

    async def squeezed(scope, receive, send):
        if scope.get("type") != "http" or scope.get("method") == "HEAD" or not _accepts_gzip(scope):
            return await app(scope, receive, send)
        held: dict = {}

        async def as_it_is() -> None:
            start, parts = held.pop("start"), held.pop("parts", [])
            await send(start)
            for i, part in enumerate(parts):
                await send({"type": "http.response.body", "body": part, "more_body": True})

        async def sending(message):
            kind = message.get("type")
            if kind == "http.response.start":
                status = int(message.get("status") or 0)
                if status == 200 and _worth(message.get("headers") or []):
                    held["start"] = message
                    held["parts"] = []
                    held["size"] = 0
                    return
                return await send(message)
            if kind != "http.response.body" or "start" not in held:
                return await send(message)
            body = message.get("body") or b""
            held["parts"].append(body)
            held["size"] += len(body)
            if message.get("more_body"):
                if held["size"] > MOST:
                    await as_it_is()
                return
            whole = b"".join(held["parts"])
            start = held.pop("start")
            held.pop("parts", None)
            if len(whole) < SMALLEST:
                await send(start)
                return await send({**message, "body": whole})
            if len(whole) > ON_A_THREAD:
                packed = await asyncio.to_thread(gzip.compress, whole, LEVEL, mtime=0)
            else:
                packed = gzip.compress(whole, LEVEL, mtime=0)
            headers = [(n, v) for n, v in (start.get("headers") or [])
                       if n.lower() not in (b"content-length", b"etag")]
            vary = [v for n, v in headers if n.lower() == b"vary"]
            headers = [(n, v) for n, v in headers if n.lower() != b"vary"]
            said = b", ".join(vary + [b"Accept-Encoding"]) if vary else b"Accept-Encoding"
            headers += [(b"content-encoding", b"gzip"), (b"content-length", str(len(packed)).encode()),
                        (b"vary", said)]
            await send({**start, "headers": headers})
            return await send({**message, "body": packed})

        return await app(scope, receive, sending)

    return squeezed
