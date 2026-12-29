"""What somebody else's change to a shared page may never put into it.

A page the owner shared to be changed is opened by the owner too, inside Rouh, where the page's own script
may ask Rouh to do things in ‹his› name: keep its settings, start work on its comments, open a chat. So a
script put there by the person it was shared with would act as the owner, and a link to a file beside the
page would hand that file to its readers (Petar, 29 December 2026: "think about not closing this specific
gap but also other similar gaps").

`refused(before, after)` compares the page as it was with the page as it would be, and says why the change
is not made when it holds something of these it did not hold before:

- a script, an event handler, a `javascript:` address, a frame, a form, a `base`, a `link` or a redirect;
- the name of a file beside the page (a picture, a download, a style sheet), which is the owner's to share.

Words inside a page's own script, such as the text of a card, may change, and its numbers; its code may
not. Only what is new is refused: what the owner's page already has stays. Every change goes through the one
place a change is written (`askai._keep_change`), whoever's model or typing made it. No database, no model.
"""
from __future__ import annotations

import html
import re
from collections import Counter

#: Elements that run, load or send something, or change what the page's addresses mean.
_ACTIVE = re.compile(r"<\s*(?:iframe|frame|frameset|object|embed|applet|form|base|link|portal|meta|"
                     r"foreignobject|animate|animatemotion|animatetransform|set|handler)\b[^>]*>?", re.I)
_SCRIPT = re.compile(r"<\s*script\b(?P<tag>[^>]*)>(?P<code>.*?)(?:<\s*/\s*script\b[^>]*>|\Z)", re.I | re.S)
_ON = re.compile(r"[\s/\"'<]on[a-z]{3,}\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]*)", re.I)
_JS = re.compile(r"(?:java|vb)script:|data:(?:text/html|image/svg|application/xhtml|text/xml)")
#: An address in an attribute or a style sheet.
_ATTR = re.compile(r"[\s/\"'<](?:src|href|srcset|poster|data|background|xlink:href|action|formaction|srcdoc)"
                   r"\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>\"']+))", re.I)
_URL = re.compile(r"url\(\s*[\"']?([^\"')]*)|@import\s+[\"']([^\"']*)", re.I)
_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:", re.I)

WHY = ("Nothing was changed: a page shared with somebody may have its words, pictures by their web address, look "
       "and layout changed by them, but never {what}. Only the page's owner adds that.")


def _new(before, after) -> list[str]:
    """What `after` holds more of than `before` does."""
    return list((Counter(after) - Counter(before)).elements())


def _plain(text: str) -> str:
    """Text as an address is read: its entities said, and the spaces and controls a browser drops gone."""
    return re.sub(r"[\x00-\x20]", "", html.unescape(html.unescape(text))).lower()


def _split(code: str) -> tuple[str, list[str]]:
    """A script as its code, every plain string in it cut out and every number a 0, and those strings in
    order. A template string that holds code, and comments, stay code."""
    out: list[str] = []
    words: list[str] = []
    i, n = 0, len(code)
    while i < n:
        c = code[i]
        if code.startswith("//", i) or code.startswith("/*", i):
            end = code.find("\n" if code[i + 1] == "/" else "*/", i + 2)
            end = n if end < 0 else end + (0 if code[i + 1] == "/" else 2)
            out.append(code[i:end])
            i = end
            continue
        if c in "\"'`":
            j = i + 1
            while j < n and code[j] != c and (c == "`" or code[j] != "\n"):
                j += 2 if code[j] == "\\" else 1
            body = code[i + 1:j]
            if j >= n or code[j] != c or (c == "`" and "${" in body):
                out.append(code[i:j + 1])
            else:
                out.append(c + c)
                words.append(body)
            i = j + 1
            continue
        out.append(c)
        i += 1
    return re.sub(r"(?<![\w$.])\d+(?:\.\d+)?", "0", "".join(out)), words


#: What a string of a script may not gain: what would make it markup or code, or a message to Rouh's own page.
_LOADED = ("<", ">", "`", "\\", "${", "&#", "rouh-")
#: Names a page's script gives an element or a property, which a string may not be turned into: a "div" it
#: makes that became a "script" would run the words put in it.
_NAMES = re.compile(r"on[a-z]{3,}|script|iframe|frame|object|embed|base|link|meta|form|src|srcdoc|srcset|href|action|"
                    r"formaction|innerhtml|outerhtml|insertadjacenthtml|eval|function|constructor|__proto__|"
                    r"postmessage|parent|top|opener", re.I)


def _loaded(was: str, now: str) -> bool:
    """Whether a script's string became more than other words."""
    if any(now.lower().count(mark) > was.lower().count(mark) for mark in _LOADED):
        return True
    return bool(_NAMES.fullmatch(now.strip()) or len(_JS.findall(_plain(now))) > len(_JS.findall(_plain(was)))
                or re.search(r"\bon[a-z]{3,}\s*=", now, re.I))


def _script_changed(was: str, now: str) -> bool:
    """Whether more than the words and the numbers of a script changed."""
    code_was, words_was = _split(was)
    code_now, words_now = _split(now)
    if code_was != code_now or len(words_was) != len(words_now):
        return True
    return any(_loaded(a, b) for a, b in zip(words_was, words_now) if a != b)


def _files(text: str) -> list[str]:
    """The files beside the page it names: every address with no scheme that is not a place in the page or an
    address of the site."""
    out = []
    found = [next((g for g in m.groups() if g is not None), "") for m in _ATTR.finditer(text)]
    for one in found + [m.group(1) or m.group(2) or "" for m in _URL.finditer(html.unescape(text))]:
        for ref in re.split(r",\s+|\s+\d+(?:\.\d+)?[wx]\s*,?\s*", html.unescape(one)):
            ref = re.sub(r"[\t\r\n]", "", ref).strip()
            if ref and ref[0] not in "#/?\\" and not _SCHEME.match(ref):
                out.append(ref.split("#")[0].split("?")[0])
    return out


def refused(before: str, after: str) -> str:
    """Why somebody else's change of a page from `before` to `after` is not made, or ""."""
    scripts_was = [(m["tag"], m["code"]) for m in _SCRIPT.finditer(before)]
    scripts_now = [(m["tag"], m["code"]) for m in _SCRIPT.finditer(after)]
    if len(scripts_now) > len(scripts_was) or len(re.findall(r"<\s*/?\s*script", after, re.I)) > \
            len(re.findall(r"<\s*/?\s*script", before, re.I)):
        return WHY.format(what="a script")
    gone, new = _new(scripts_now, scripts_was), _new(scripts_was, scripts_now)
    for (tag_was, code_was), (tag_now, code_now) in zip(gone, new):
        if tag_was != tag_now or _script_changed(code_was, code_now):
            return WHY.format(what="the code of its script, only the words and numbers in it")
    # Outside the scripts, whose words may say anything.
    out_was, out_now = _SCRIPT.sub("<x>", before), _SCRIPT.sub("<x>", after)
    if _new(_ACTIVE.findall(out_was), _ACTIVE.findall(out_now)):
        return WHY.format(what="a frame, a form, a redirect or anything else that loads or sends")
    if _new(_ON.findall(out_was), _ON.findall(out_now)):
        return WHY.format(what="something that runs when it is pressed or loaded")
    if len(_JS.findall(_plain(out_now))) > len(_JS.findall(_plain(out_was))):
        return WHY.format(what="an address that runs a script")
    if set(_files(after)) - set(_files(before)):
        return WHY.format(what="a file from beside the page that the page did not show before")
    return ""


def somebody_elses(who) -> bool:
    """Whether a change is made by somebody the page is shared with, or a visitor with its link."""
    from .tenancy import GUEST_ORG

    return str(getattr(who, "org_id", "") or "") == GUEST_ORG or \
        str(getattr(who, "user_id", "") or "").startswith("link:")


__all__ = ["refused", "somebody_elses"]
