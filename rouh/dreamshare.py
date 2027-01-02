"""The closing reading of a dream, given to somebody, or kept.

‹owner›, 2 January 2027: "The results page - should have a share button, to be able to share it like any other task - to
a specific person or publicly. I should be able to export the content. We have those features, copy them here or better
yet reuse the functionality."

So it is shared by the very rows, links and letters a task or a page is (`rouh/sharing.py`, `rouh/web/guests.py`), and
what tells it apart is the row's path, `_dream/<an id made for this share>`, which says nothing of the dream. What is
different is what stands behind the link:

- **A copy, and never the dream.** A dream's talk is beside its reading, and a locked dream cannot be read here at all.
  So what goes out is a page made in the moment its owner presses, from the reading and what they chose to put with it,
  and that page alone is what a link opens (`models.DreamShare`, sealed with this Rouh's key). No link leads from it to
  anything, and nothing that serves it knows how to read a dream.
- **What is on it** (`page_of`): the heart of the reading, what it says and the question it leaves. The dream's own words, its
  picture, the words each thing rests on and the short version for a therapist only when its owner adds them
  (`PIECES`). Never the talk, and never what comes from earlier therapy, another dream or Rouh's memory: what rests on
  one of those is left out, and its owner is told how much is (`left`).
- **What its owner sees first is what goes out.** The page they look at before pressing is the same markup, made here
  (`look`), and the copy kept is that markup.
- **It ends with the share.** When nobody can open it any more the copy is deleted (`tidy`), and so are its links: a
  new share is a new address. Deleting the dream ends it. So does locking it (`end`): a dream is locked to be out of
  reach, and its owner is told how many could read it. They can share it again from behind the lock.
- **Locked dreams, and talks that used earlier therapy** (`private`), only with the proof that the journal is open. A
  locked dream's reading comes from the device, which alone can read it.

Its title (`TITLE`) is what a letter, a list and a log may say, so it is a day and never the dream's. The copy is no
source of Synapse's and no search looks at it.
"""
from __future__ import annotations

import asyncio
import base64
import functools
import hashlib
import html
import json
import logging
import re
import secrets
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("rouh.dreamshare")

#: What every shared reading's path starts with.
PREFIX = "_dream/"
#: What its owner may put with the reading.
PIECES = ("dream", "picture", "quotes", "short")
TITLE = "A dream reading, {day}"
#: The most a picture sent by a device may be, in characters of base64 (`dream_stories.MOST_PART`).
MOST_PICTURE = 4_000_000
#: How long a PDF waits to be fetched by the window that asked for it, in seconds. It is only in memory.
PAPER_WAITS = 300

#: Sent with the page: Rouh's own markup, every word in it escaped, and nothing it needs is anywhere else.
HEADERS = {
    "Content-Security-Policy": ("default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; "
                                "form-action 'none'; frame-ancestors 'none'; base-uri 'none'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store, private",
    "X-Robots-Tag": "noindex, nofollow, noarchive",
}

STATIC = Path(__file__).parent / "static"
#: {owner: (when, name, the PDF)}: the last one each asked for, until it is fetched.
_paper: dict[str, tuple[float, str, bytes]] = {}


def is_dream(rel) -> bool:
    """Whether a share's path is a dream reading's."""
    return str(rel or "").startswith(PREFIX)


def _rows():
    from .models import DreamShare

    return DreamShare.objects


def _mine(who, rel: str):
    return _rows().filter(org_id=str(who.org_id), user_id=str(who.user_id), ident=str(rel)[len(PREFIX):]).first() if is_dream(rel) else None


def shareable(who, rel: str) -> tuple[str, str]:
    """A shared reading and its title, for the lists and the panel every share has. One is only ever begun in the
    journal (`give`), where its owner sees what goes out."""
    from . import pages

    row = _mine(who, rel) if who is not None else None
    if row is None:
        raise pages.Refused("There is no dream reading shared there.")
    return rel, title_of(row)


def title_of(row) -> str:
    return TITLE.format(day=_day(row.made_at))


def _day(at: float) -> str:
    return datetime.fromtimestamp(at).strftime("%-d %B %Y")


# ---- what is on it ----

def _text(given, most: int) -> str:
    return str(given or "").strip()[:most] if isinstance(given, str) else ""


def clean(given) -> dict:
    """A reading as it may be shown: what its owner said does not fit, and what rests on earlier therapy, another
    dream or Rouh's memory, is not in it. `left` counts those two."""
    r = given if isinstance(given, dict) else {}
    claims, no, before = [], 0, 0
    for c in (r.get("claims") if isinstance(r.get("claims"), list) else [])[:12]:
        if not isinstance(c, dict) or not _text(c.get("said"), 2000):
            continue
        rests = [q for q in (c.get("rests") if isinstance(c.get("rests"), list) else [])[:8] if isinstance(q, dict) and _text(q.get("q"), 600)]
        if c.get("fits") is False:
            no += 1
        elif c.get("kind") == "earlier" or any(q.get("from") not in ("dream", "said") for q in rests):
            before += 1
        else:
            claims.append({"second": c.get("kind") == "second", "said": _text(c.get("said"), 2000), "sure": c.get("sure") if c.get("sure") in MOON else "guess",
                           "rests": [(q["from"], _text(q.get("q"), 600)) for q in rests]})
    head = _text(r.get("head"), 600)
    if not head:
        raise ValueError("There is no reading to share yet.")
    return {"head": head, "claims": claims, "open": _text(r.get("open"), 1000), "short": _text(r.get("short"), 4000),
            "with": " ".join(_text(r.get("with"), 60).split()) or "The therapist", "left": [no, before]}


#: A moon, for how sure it is (`SURE` in `dreamjournal.js`).
MOON = {"strong": "M0 -10A10 10 0 1 1 0 10A10 10 0 1 1 0 -10Z",
        "likely": "M0 -10A10 10 0 0 1 0 10Z",
        "guess": "M0 -10A10 10 0 0 1 0 10A7.6 10 0 0 0 0 -10Z"}
#: What the page says of itself, in the language the reading is in: whoever reads it is not at Rouh's own screens.
WORDS = {
    "en": {"from": "What {name}, an AI therapist, told the dreamer after they talked about a dream", "dream": "The dream", "picture": "A picture drawn of the dream",
           "strong": "Much points to it", "likely": "{name} finds this likely", "guess": "{name} has a hunch", "in_dream": "In the dream: ", "in_said": "The dreamer said: ",
           "second": "Or it could be this", "open": "Left open", "short": "In short, as the dreamer might say it",
           "last": "This is one way of looking at a dream, not a diagnosis."},
    "bg": {"from": "Какво каза {name}, терапевт с изкуствен интелект, след разговор за един сън", "dream": "Сънят", "picture": "Рисунка на съня",
           "strong": "Много неща сочат натам", "likely": "{name} мисли, че е вероятно", "guess": "Само предположение", "in_dream": "В съня: ", "in_said": "В разговора: ",
           "second": "Или може да е това", "open": "Остава отворено", "short": "Накратко, за терапевт",
           "last": "Това е един поглед към съня, а не диагноза."}}


def _e(text) -> str:
    return html.escape(str(text))


def _lang(text: str) -> str:
    """Bulgarian words get the Bulgarian shapes of their letters."""
    return ' lang="bg"' if re.search(r"[а-яА-Я]", text) else ""


def _p(text: str, cls: str) -> str:
    return f'<p class="{cls}"{_lang(text)}>{_e(text)}</p>'


@functools.lru_cache(maxsize=4)
def _packed(name: str, kind: str) -> str:
    return f"data:{kind};base64," + base64.b64encode((STATIC / "dreamart" / name).read_bytes()).decode()


def page_of(reading: dict, dream: dict, picture: str, pieces) -> dict:
    """The page, as markup of its own and as plain words, from what its owner chose. `picture` is base64, or ""."""
    r = clean(reading)
    say = {k: v.format(name=r["with"]) for k, v in WORDS["bg" if _lang(r["head"]) else "en"].items()}
    title, words = " ".join(_text(dream.get("title"), 160).split()), _text(dream.get("words"), 100_000)
    own = bool(picture) and "picture" in pieces
    src = f"data:image/webp;base64,{picture}" if own else _packed("openwide.webp", "image/webp")
    out = [f'<div class="hung{" own" if own else ""}"><img src="{src}" alt="{_e(say["picture"]) if own else ""}"></div><div class="in">']
    out.append(f'<p class="from">{_e(say["from"])}</p><h1{_lang(r["head"])}>{_e(r["head"])}</h1>')
    plain = [r["head"], say["from"] + "."]
    if "dream" in pieces and words:
        out.append(f'<section class="dreamt"><h2{_lang(title)}>{_e(title or say["dream"])}</h2>{_p(words, "words")}</section>')
        plain += [(title or say["dream"]) + "\n" + words]

    def claim(c) -> str:
        said, rests = say[c["sure"]], ""
        plain.append(c["said"] + f"\n({said})")
        if "quotes" in pieces and c["rests"]:
            rests = '<ul class="rests">' + "".join(f'<li class="{f}"><span>{say['in_' + f]}</span><q{_lang(q)}>{_e(q)}</q></li>' for f, q in c["rests"]) + "</ul>"
            plain.extend(f"- {say['in_' + f]}“{q}”" for f, q in c["rests"])
        return (f'<article class="claim"><p class="sure"><svg viewBox="-11 -11 22 22" aria-hidden="true"><circle r="10"/><path d="{MOON[c["sure"]]}"/></svg>{_e(said)}</p>'
                f'{_p(c["said"], "see")}{rests}</article>')

    out.extend(claim(c) for c in r["claims"] if not c["second"])
    if any(c["second"] for c in r["claims"]):
        plain.append(say["second"])
        out.append(f'<h2>{say["second"]}</h2>' + "".join(claim(c) for c in r["claims"] if c["second"]))
    if r["open"]:
        out.append(f'<section class="left"><h2>{say["open"]}</h2>{_p(r["open"], "see")}</section>')
        plain.append(say["open"] + "\n" + r["open"])
    if "short" in pieces and r["short"]:
        out.append(f'<section class="paper"><h2>{say["short"]}</h2>{_p(r["short"], "see")}</section>')
        plain.append(say["short"] + "\n" + r["short"])
    out.append(f'<p class="last">{_e(say["last"])}</p></div>')
    return {"html": "".join(out), "text": "\n\n".join([*plain, say["last"]]), "left": _left(r["left"])}


def _left(n: list[int]) -> str:
    """What is not on it though it is on the reading, for its owner."""
    no, before = n
    return " and ".join(([f"{'one point' if before == 1 else f'{before} points'} beyond this dream"] if before else [])
                        + ([f"{'one' if no == 1 else no} you said {'does' if no == 1 else 'do'} not fit"] if no else []))


def css() -> str:
    """The page's own sheet: in the page itself, and around the same markup where its owner looks at it first."""
    return (STATIC / "dreamshare.css").read_text(encoding="utf-8")


def whole(markup: str, title: str, home: str = "") -> str:
    """The page to open or to print: one file that asks for nothing."""
    faces = "".join(f'@font-face{{font-family:"{n}";font-weight:{w};src:url({_packed(f, "font/woff2")}) format("woff2")}}'
                    for n, w, f in (("Rouh Dream Title", "400", "title.woff2"), ("Rouh Dream Story", "400 700", "story.woff2")))
    back = f'<p class="home"><a href="{_e(home)}">Everything shared with you</a></p>' if home else ""
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'<meta name="robots" content="noindex,nofollow,noarchive"><meta name="theme-color" content="#15122f"><link rel="icon" href="data:,"><title>{_e(title)}</title>'
            f'<style>{faces}html{{background:#15122f}}body{{margin:0}}@media print{{html{{background:none}}}}{css()}</style></head><body><main class="dream-page alone">{markup}{back}</main></body></html>')


# ---- what its owner does ----

def _pieces(given) -> list[str]:
    return [p for p in PIECES if isinstance(given, list) and p in given]


def _reading(who, proof: str, uid, of, *, change: bool = False) -> tuple:
    """(the dream's row, its latest reading, its words, its picture), each only if it may be read now: an open one's from
    here, a locked one's as the device that opened it sends it (`of`)."""
    from . import dream_stories as ds
    from .dream_journal import Gone, _opened

    d = ds._dream(who, uid, proof, change=change)
    if not d.open:
        of = of if isinstance(of, dict) else {}
        pic = of.get("picture") if isinstance(of.get("picture"), str) else ""
        if pic and (len(pic) > MOST_PICTURE or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", pic)):
            raise ValueError("Its picture did not arrive whole. Try again.")
        return d, of.get("reading"), of.get("dream") if isinstance(of.get("dream"), dict) else {}, pic
    kept = d.parts.filter(kind="talk").values_list("body", flat=True).first()
    talk = json.loads(ds._read(kept)) if kept else {}
    if talk.get("private"):
        _opened(who, proof)
    if not talk.get("readings"):
        raise Gone("There is no reading of this dream yet.")
    pic = d.parts.filter(kind="big", picture_id=d.chosen_id).values_list("body", flat=True).first() if d.chosen_id else ""
    return d, talk["readings"][-1], json.loads(ds._read(d.open)), ds._read(pic).strip() if pic else ""


def look(who, proof: str, uid, pieces, of=None) -> dict:
    """The page as it would go out now. Kept nowhere."""
    _, reading, dream, picture = _reading(who, proof, uid, of)
    got = page_of(reading, dream, picture, _pieces(pieces))
    return {**got, "css": css(), "mark": _mark(got["html"])}


def _mark(markup: str) -> str:
    return hashlib.sha256(markup.encode()).hexdigest()[:24]


def _may(who, proof: str, uid):
    """The dream and its share, for somebody who may see whether it is shared: the lock open, when it has one."""
    from . import dream_stories as ds

    d = ds._dream(who, uid, proof)
    return d, _rows().filter(dream=d).first()


def state(who, proof: str, uid) -> dict:
    """Who can read it now, and whether this Rouh can let in one person."""
    from . import landshare, sharing
    from .web import guests

    d, row = _may(who, proof, uid)
    out = {"with": [], "mark": "", "link": "", "people": [], "why": landshare.refusal(who.org_id) or ""}
    if row is None:
        return out
    public = sharing.Shares().state(who, PREFIX + row.ident)
    return {**out, "with": row.pieces, "mark": row.mark, "link": sharing.link_for(sharing.share_base(""), public["token"]) if public else "",
            "people": [{k: p.get(k) for k in ("token", "email", "opened", "mail_error")} for p in guests._people(who, PREFIX + row.ident)]}


def _keep(who, proof: str, uid, pieces, of):
    """The copy as it is to be read from now on: made now, or brought up to date."""
    from django.db import transaction

    from . import dream_stories as ds

    now = time.time()
    with transaction.atomic():
        # Held still meanwhile: a dream being locked is either shared before and ended, or not read here at all.
        d, reading, dream, picture = _reading(who, proof, uid, of, change=True)
        got = page_of(reading, dream, picture, _pieces(pieces))
        kept = {"body": ds._keep(got["html"]), "mark": _mark(got["html"]), "pieces": _pieces(pieces), "changed_at": now}
        first = {"org_id": str(who.org_id), "user_id": str(who.user_id), "ident": secrets.token_hex(12), "made_at": now}
        row, _ = _rows().update_or_create(dream=d, defaults=kept, create_defaults={**kept, **first})
    return row


async def give(who, proof: str, b: dict) -> dict:
    """One press of its owner's: let in a person, or anybody with a link; let them see what is shown now; or stop one."""
    from . import sharing
    from .web import guests

    uid, what, said = b.get("uid"), b.get("what"), ""
    if what == "person":
        email = sharing.clean_email(b.get("email"))
        if not email:
            raise ValueError("That is not an email address.")
        owner = await asyncio.to_thread(_owner, who)
        if email == sharing.clean_email(owner.email):
            raise ValueError("That is your own address. Send it to somebody else.")
        row = await asyncio.to_thread(_keep, who, proof, uid, b.get("with"), b.get("of"))
        rel = PREFIX + row.ident
        try:
            told = await guests.share_and_tell(who, guests._owner_name(owner), rel, title_of(row), email, sharing.VIEW)
        except ValueError:
            await asyncio.to_thread(tidy, who, rel)   # nobody was let in: no copy stays for nobody
            raise
        await asyncio.to_thread(_still, who, rel)
        said = "Shared, but without an email: " + told.trouble.replace(", so the letter could not be sent", "") if told.trouble else ""
        log.info("a dream reading was shared with a person")
    elif what in ("link", "again"):
        if what == "again" and (await asyncio.to_thread(_may, who, proof, uid))[1] is None:
            raise ValueError("It is not shared any more.")
        row = await asyncio.to_thread(_keep, who, proof, uid, b.get("with"), b.get("of"))
        if what == "link":
            await asyncio.to_thread(sharing.Shares().share, who, PREFIX + row.ident, title_of(row), sharing.VIEW)
            await asyncio.to_thread(_still, who, PREFIX + row.ident)
            log.info("a dream reading has a public link")
    elif what == "stop":
        _, row = await asyncio.to_thread(_may, who, proof, uid)
        if row is not None and b.get("token"):
            if str(b["token"]) in {p["token"] for p in await asyncio.to_thread(sharing.Guests().people, who, PREFIX + row.ident)}:
                await asyncio.to_thread(sharing.Guests().remove, who, str(b["token"]))
        elif row is not None:
            await asyncio.to_thread(sharing.Shares().stop, who, PREFIX + row.ident)
    else:
        raise ValueError("That cannot be done here.")
    return {**await asyncio.to_thread(state, who, proof, uid), "said": said}


def _still(who, rel: str) -> None:
    """The dream was locked or deleted in this very moment: then nobody was let in."""
    from .models import PageGuest, PublicPage

    if _mine(who, rel) is None:
        for kind in (PublicPage, PageGuest):
            kind.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), rel=rel).delete()
        raise ValueError("It is not shared: the dream was locked or deleted just now.")


def _owner(who):
    from .models import User

    return User.objects.get(pk=who.user_id)


# ---- its end ----

def _out(rows) -> int:
    """These shares, over: each copy, its link and everybody it let in. How many people and links that was."""
    from django.db.models import Q

    from .models import PageGuest, PublicPage

    n = 0
    for row in list(rows):  # bounded: one dream has one, and a journal is erased once
        at = Q(org_id=row.org_id, user_id=row.user_id, rel=PREFIX + row.ident)
        n += PublicPage.objects.filter(at, public=True).count()
        PublicPage.objects.filter(at).delete()
        n += PageGuest.objects.filter(at).delete()[0]
        row.delete()
    return n


def end(dreams) -> int:
    """These dreams are locked or going: nobody reads their readings any more. How many could."""
    return _out(_rows().filter(dream__in=dreams))


def tidy(who, rel: str) -> None:
    """Somebody was just shut out (`sharing.py`, by whatever way): a copy nobody can open is not kept."""
    from .models import PageGuest, PublicPage

    row = _mine(who, rel)
    at = {"org_id": str(who.org_id), "user_id": str(who.user_id), "rel": rel}
    PublicPage.objects.filter(**at, public=False).delete()   # a link that was turned off is never the same one again
    if row is not None and not PublicPage.objects.filter(**at, public=True).exists() and not PageGuest.objects.filter(**at).exists():
        _out([row])


# ---- for whoever it lets in, and on paper ----

def view(share: dict, home: str = "") -> bytes:
    """The page a share names, or `pages.Missing`. The caller has settled that this reader may open it."""
    from . import dream_stories as ds
    from . import pages

    row = _rows().filter(org_id=str(share["org_id"]), user_id=str(share["owner_id"]), ident=str(share["rel"])[len(PREFIX):]).first()
    if row is None:
        raise pages.Missing("This is not shared any more.")
    return whole(ds._read(row.body), title_of(row), home).encode()


async def paper(who, proof: str, b: dict) -> dict:
    """The page as a PDF, drawn by what draws every other one (`page_pdf.on_paper`), for its owner's window to fetch once."""
    from . import page_pdf

    _, reading, dream, picture = await asyncio.to_thread(_reading, who, proof, b.get("uid"), b.get("of"))
    title = TITLE.format(day=_day(time.time()))
    markup = await asyncio.to_thread(lambda: whole(page_of(reading, dream, picture, _pieces(b.get("with")))["html"], title))
    try:
        pdf, name = await page_pdf.on_paper(who, markup=markup, title=title)
    except page_pdf.Refused as exc:
        raise ValueError(str(exc)) from None
    now = time.time()
    for k in [k for k, v in _paper.items() if now - v[0] > PAPER_WAITS]:
        _paper.pop(k, None)
    _paper[f"{who.org_id}/{who.user_id}"] = (now, name, pdf)
    asyncio.get_running_loop().call_later(PAPER_WAITS + 5, _old)
    return {"ready": True}


def _old() -> None:
    for k in [k for k, v in _paper.items() if time.time() - v[0] > PAPER_WAITS]:
        _paper.pop(k, None)


def fetch(who) -> tuple[bytes, str] | None:
    """The PDF just made, once."""
    got = _paper.pop(f"{who.org_id}/{who.user_id}", None)
    return (got[2], got[1]) if got and time.time() - got[0] <= PAPER_WAITS else None
