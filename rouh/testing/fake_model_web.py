"""Standing in for Anthropic's web search and web fetch.

`web_blocks` writes the blocks a turn with a search and a page read is made of, and really reads the
page over HTTP. `web_refusal` is the rule that decides whether the request may search at all. Used by
`fake_model.build_app`, for a message that names an address or asks for the web.
"""
from __future__ import annotations

import itertools
import re
import urllib.error
import urllib.parse
import urllib.request

from .fake_model_cues import SLOW_MARK
from .fake_model_reading import last_user_text
from .fake_model_wire import _block_start, _block_stop, _input_json, _sse, _text

#: An address in what the person typed. web_fetch may only read a page whose
#: address is already in the conversation, and that is the rule here too.
URL_IN_TEXT = re.compile(r"https?://[^\s\"'<>)]+")

#: What a test asks for when it wants the web. Either an address to read or
#: these words; anything else and this server answers the way it always did.
ASKS_THE_WEB = re.compile(r"\b(search|look up|look it up|what does .* say)\b", re.I)

#: A search asked for with these words comes back with nothing, or with the
#: error Anthropic sends when it turns a search away, so both can be seen.
FINDS_NOTHING = re.compile(r"\bfinds nothing\b", re.I)
SEARCH_FAILS = re.compile(r"\bsearch fails\b", re.I)

#: Where a search asked for `SLOWLY` waits before its results come back, and
#: for how long: a real one takes a few seconds, and that is the time in which
#: the line says what is being searched for and that it is still searching.
SEARCHING = None
SEARCH_SECONDS = 4


def search_results(query: str, url: str) -> list[dict]:
    """What a search comes back with: three pages, each a title and an address.

    Shaped the way Anthropic sends them. An address the person typed is the
    first of them, so a test can put a real page there and open it from the
    line on screen.
    """
    first = url or "https://example.invalid/first"
    return [
        {"type": "web_search_result", "title": "A result", "url": first,
         "page_age": "2 days ago", "encrypted_content": "not-really-encrypted"},
        {"type": "web_search_result", "title": f"More about {query}"[:120],
         "url": "https://example.invalid/more", "page_age": None,
         "encrypted_content": "not-really-encrypted"},
        {"type": "web_search_result", "title": "A third page, with a much longer title "
                                               "than the others so it has to wrap",
         "url": "https://example.invalid/a/very/long/address/that/goes/on/and/on"
                "?so=it&has=to&be=cut&short=on&a=phone",
         "page_age": "1 week ago", "encrypted_content": "not-really-encrypted"},
    ]

#: Tool call ids have to differ from turn to turn. See web_blocks below.
_CALL_NUMBER = itertools.count(1)


def web_refusal(body: dict) -> str | None:
    """Why this request cannot search, in the words the broken Rouh used.

    Three things have to be true before Anthropic's side lets the model search
    for itself, and all three were false the day this was found:

    * web_search has to be in the request at all;
    * its ``allowed_callers`` has to include ``direct``, or it is not a tool
      the model has - it is a function inside the code execution sandbox;
    * no second code execution tool may be declared beside it, because then
      there are two sandboxes and the model reaches for the wrong one.

    None of those is enforced here for the sake of enforcing it. They are the
    difference between a search that runs and a search that comes back "network
    is unreachable", and a test has to be able to feel that difference.
    """
    tools = [t for t in (body.get("tools") or []) if isinstance(t, dict)]
    by_name = {t.get("name"): t for t in tools}
    for name in ("web_search", "web_fetch"):
        tool = by_name.get(name)
        if tool is None or "input_schema" in tool:
            return (f"I do not have {name}, so I am answering from memory and "
                    "the numbers may be out of date.")
        callers = tool.get("allowed_callers")
        if callers is not None and "direct" not in callers:
            return (f"{name} is only callable from inside the code sandbox here, "
                    "and that sandbox has no network. I am answering from memory "
                    "and the numbers may be out of date.")
    if "code_execution" in by_name:
        return ("There are two execution environments in this request, so my web "
                "tools are the sandbox's and not my own. I am answering from "
                "memory and the numbers may be out of date.")
    return None


def fetch_page(url: str, timeout: float = 10.0) -> tuple[str, str]:
    """Really read the page, over HTTP. Its title and its text.

    This is the one part of this file that is not a stand-in. The bytes that
    come back here are the bytes a test put on a real web server, fetched by a
    real request, and they are what ends up on Rouh's screen. That is what
    makes "it came off the page" a thing a test can prove rather than assert.
    """
    with urllib.request.urlopen(url, timeout=timeout) as answer:
        raw = answer.read(200_000)
    text = raw.decode("utf-8", "replace")
    title = ""
    found = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if found:
        title = " ".join(found.group(1).split())
    # Tags out, whitespace collapsed: what a reader would see.
    body_text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
    body_text = " ".join(re.sub(r"<[^>]+>", " ", body_text).split())
    return title or url, body_text


def page_items(url: str, timeout: float = 10.0) -> list[str]:
    """The things a page lists, one per `<li>`, in its own order.

    What a search that turned up several pages answers with: each of them is
    one thing found at that page, so each carries that page's citation.
    """
    with urllib.request.urlopen(url, timeout=timeout) as answer:
        raw = answer.read(200_000).decode("utf-8", "replace")
    items = []
    for found in re.findall(r"<li(?:\s[^>]*)?>(.*?)</li>", raw, re.S | re.I):
        said = " ".join(re.sub(r"<[^>]+>", " ", found).split())
        if said:
            items.append(said)
    return items


#: The most things a search that turned up several pages answers with.
MOST_FOUND = 10


def web_blocks(body: dict, first: int = 0):
    """The blocks a real turn with a search and a page read is made of.

    Yields SSE bytes, and `SEARCHING` where the stream is to wait, and returns
    nothing when the request is not about the web. A refusal comes back as
    plain text with no tool calls at all, because that is what a Rouh without
    working web tools does: it talks from memory.

    What it says off a page is cited to that page, in the shapes the real API
    uses, which is what Rouh numbers its footnotes from (`rouh/citing.py`).
    One address is read with web_fetch and quoted; several are a search that
    turned them all up, answered with the things they list, each cited to its
    own page.

    `first` is the index the first block takes: 1 when a thinking block went
    out before them, as it does in front of everything in a real reply.
    """
    said = last_user_text(body)
    urls = URL_IN_TEXT.findall(said)
    if not urls and not ASKS_THE_WEB.search(said):
        return

    refusal = web_refusal(body)
    if refusal:
        yield _block_start(first, {"type": "text", "text": ""})
        yield _sse("content_block_delta", {
            "type": "content_block_delta", "index": first,
            "delta": {"type": "text_delta", "text": refusal}})
        yield _block_stop(first)
        return

    index = first
    query = " ".join(said.split())[:120]
    # A new id for every call, and the new part at the end. The tree keeps a
    # call by the last ten characters of its id (`tree._short_tool_id`), and it
    # will not reopen one that has already closed. A fixed id therefore drew no
    # twigs at all on a second turn, and two ids that differed only near the
    # front drew the search and the page read as one twig.
    search_id = f"srvtoolu_websearch{next(_CALL_NUMBER):06d}"
    yield _block_start(index, {"type": "server_tool_use", "id": search_id,
                               "name": "web_search", "input": {},
                               "caller": {"type": "direct"}})
    yield _input_json(index, {"query": query})
    yield _block_stop(index)
    index += 1
    if SLOW_MARK in said:
        yield SEARCHING

    url = urls[0] if urls else ""
    nothing = FINDS_NOTHING.search(said)
    turned_away = SEARCH_FAILS.search(said)
    if len(urls) > 1 and not (nothing or turned_away):
        # Several pages named: a search that turned all of them up, and an
        # answer made of the things they list, each cited to its own page
        # with the address and title the result carried - which is how the
        # real API cites a search result.
        found = []
        for one in urls:
            try:
                title, _ = fetch_page(one)
                items = page_items(one)
            except (urllib.error.URLError, OSError, ValueError):
                title, items = one, []
            found.append((one, title, items))
        yield _block_start(index, {
            "type": "web_search_tool_result", "tool_use_id": search_id,
            "content": [{"type": "web_search_result", "title": title, "url": one,
                         "page_age": None, "encrypted_content": "not-really-encrypted"}
                        for one, title, _ in found]})
        yield _block_stop(index)
        index += 1
        listed = [(one, title, item) for one, title, items in found for item in items]
        listed = listed[:MOST_FOUND]
        yield from _text(index, f"Here are {len(listed)} things I found:\n\n")
        index += 1
        for n, (one, title, item) in enumerate(listed, 1):
            yield from _text(index, f"{n}. ")
            index += 1
            yield from _text(index, item, {
                "type": "web_search_result_location", "url": one, "title": title,
                "cited_text": item, "encrypted_index": f"not-really-{n}"})
            index += 1
            yield from _text(index, "\n")
            index += 1
        return

    yield _block_start(index, {
        "type": "web_search_tool_result", "tool_use_id": search_id,
        "content": ({"type": "web_search_tool_result_error",
                     "error_code": "too_many_requests"} if turned_away
                    else [] if nothing else search_results(query, url))})
    yield _block_stop(index)
    index += 1

    if nothing or turned_away:
        said_back = (f"The search for {query} was turned away." if turned_away
                     else f"The search for {query} found nothing.")
        yield _block_start(index, {"type": "text", "text": ""})
        yield _sse("content_block_delta", {
            "type": "content_block_delta", "index": index,
            "delta": {"type": "text_delta", "text": said_back}})
        yield _block_stop(index)
        return

    if not url:
        yield _block_start(index, {"type": "text", "text": ""})
        yield _sse("content_block_delta", {
            "type": "content_block_delta", "index": index,
            "delta": {"type": "text_delta", "text": f"I searched for {query}."}})
        yield _block_stop(index)
        return

    fetch_id = f"srvtoolu_webfetch{next(_CALL_NUMBER):06d}"
    yield _block_start(index, {"type": "server_tool_use", "id": fetch_id,
                               "name": "web_fetch", "input": {},
                               "caller": {"type": "direct"}})
    yield _input_json(index, {"url": url})
    yield _block_stop(index)
    index += 1

    # A name in the tool's `blocked_domains` is refused at once and never
    # fetched, as the real API does (checked 6 October 2026): Rouh's own names
    # are there (`rouh/rouhlinks.py`).
    blocked = next((t.get("blocked_domains") or [] for t in body.get("tools") or []
                    if isinstance(t, dict) and t.get("name") == "web_fetch"), [])
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    try:
        if any(host == b or host.endswith("." + b) for b in blocked):
            title, page, failed, code = url, "", "the domain is blocked", "url_not_allowed"
        else:
            title, page = fetch_page(url)
            failed, code = "", ""
    except (urllib.error.URLError, OSError, ValueError) as exc:
        title, page, failed = url, "", f"the page could not be read ({exc})"
        # What the real fetcher says when the site turns it away or does not
        # answer, which is what a page that refuses this server's plain HTTP
        # client is standing in for (`rouh/fetchfallback.py` reads it again
        # in a browser). Anything else is the fetcher's own failure.
        code = ("url_not_accessible" if isinstance(exc, urllib.error.URLError)
                else "unavailable")

    if failed:
        yield _block_start(index, {
            "type": "web_fetch_tool_result", "tool_use_id": fetch_id,
            "content": {"type": "web_fetch_tool_result_error",
                        "error_code": code}})
        yield _block_stop(index)
        index += 1
        answer = f"I could not read {url}: {failed}."
    else:
        yield _block_start(index, {
            "type": "web_fetch_tool_result", "tool_use_id": fetch_id,
            "content": {"type": "web_fetch_result", "url": url,
                        "retrieved_at": None,
                        "content": {"type": "document", "title": title,
                                    "source": {"type": "text", "media_type": "text/plain",
                                               "data": page[:100_000]}}}})
        yield _block_stop(index)
        index += 1
        # Said out of the page's own bytes, so a sentence on screen that names
        # what the page says cannot have come from anywhere else. And cited to
        # the page the way the real API cites a fetched one: by the document's
        # title, with no address of its own.
        yield from _text(index, f"{title} says: ")
        index += 1
        quoted = page[:600]
        # A page with no title of its own is cited with a null title, as the
        # real API cites one (the appcast of 16 November 2026).
        yield from _text(index, quoted, {
            "type": "char_location", "cited_text": quoted, "document_index": 0,
            "document_title": None if title == url else title, "start_char_index": 0,
            "end_char_index": len(quoted)})
        return

    yield from _text(index, answer)
