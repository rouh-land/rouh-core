"""Finding out what somebody's Notion is, for the marks on their own tree of it (`notion_tree.py`, /notion).

‹owner›, 2 January 2027: "we are just doing the import page which is mostly about planning the import and recognizing
what goes where and how and me understanding your read." So this brings nothing into Rouh and locks nothing: it reads
(`notion_method.py`) and keeps what it made of it.

**Where it is on.** The method has met few real Notions and still misses private pages, so it is only on the Rouh of the
one who asked for it, by the switch `notion_understands` (`switches.CREATOR_OWN`, `on_for`). Everybody else has the page
as it was (`notion_plan.py`), and its code stays.

**What is read.** With a press, or its owner's word: the names, columns and counts of every open page, some lines of a
few pages of each thing, and the first line of the rest. By Claude alone, on the reader's own Claude plan (`Use.private`
and `plan_only`), never by a call paid by use, never what is locked, and no word of it in any log. What is once an app is
read whole only when its owner has said that it is one, which is a later step and not here.

**What is kept.** Numbers and labels plain; every name and reason sealed with the upload's own key. Nothing of it is in
memory, in search, in a backup or in a chat."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import threading
import time
from types import SimpleNamespace
from urllib.parse import unquote

from . import notion_import as ni
from . import notion_plan as np
from . import notion_store as store

log = logging.getLogger("rouh.notion")

SWITCH, USE = "notion_understands", "notion_map"
ACTIVE = ("waiting", "doing")
#: Questions at the same time, how long one may take, and how long without a sign of life before another takes over.
AT_ONCE, WAIT = 4, 400
#: `NotionItem.into` of what is not shown: a folder whose pages went back to their page, or that holds only pictures.
NOT_SHOWN = -2
_AT_WORK = threading.Lock()


class _Stop(Exception):
    """It cannot go on now, in words for the page."""


def on(who) -> bool:
    """Whether this person's page is this one."""
    from . import switches

    return switches.on_for(SWITCH, who)


def may(who) -> str:
    """"yes", "plan" (Claude is not signed in on a plan), or "no"."""
    from . import notion_look

    return notion_look.may(who, USE)


def _ready(who, uid):
    if not on(who):
        raise ni.Gone("That is not on this Rouh.")
    return ni._ready(who, uid)


# ---- every page, by its number ----

class _Tree:
    """Every open page of an import by its number, with no name: who is in whom, and which thing each belongs to."""

    def __init__(self, imp, *, as_exported: bool = False):
        self.imp, self.kept = imp, store.Store(imp.uid)
        self.key = self.kept.key()
        rows = imp.items.filter(apart=False, kind__in=(*ni.PAGE_KINDS, "folder")).order_by("n")
        rows = rows if as_exported else rows.exclude(into=NOT_SHOWN)
        self.kind, self.up, self.thing, self.size, self.alone, self.kids = {}, {}, {}, {}, {}, {}
        for n, up, into, kind, thing, size, alone in rows.values_list("n", "up", "into", "kind", "thing", "size", "alone"):   # bounded: seven small numbers of each page, and no name is opened
            self.kind[n], self.up[n], self.thing[n], self.size[n] = kind, into if into >= 0 and not as_exported else up, thing, size
            if alone:
                self.alone[n] = alone
        for n in self.kind:
            self.kids.setdefault(self.up[n], []).append(n)

    def over(self, n: int) -> list[int]:
        """What it is inside of, the highest first."""
        out, up = [], self.up.get(n, -1)
        while up in self.kind and len(out) < 60:
            out.append(up)
            up = self.up[up]
        return out[::-1]

    def under(self, n: int) -> list[int]:
        """It and everything inside it."""
        out, stack = [], [n]
        while stack:
            at = stack.pop()
            out.append(at)
            stack += reversed(self.kids.get(at, []))
        return out

    def titles(self, some) -> dict[int, str]:
        out, some = {}, list(dict.fromkeys(some))
        for at in range(0, len(some), 1000):
            for r in self.imp.items.filter(n__in=some[at:at + 1000], apart=False).only("id", "n", "key", "about", "made_from"):   # bounded: the ones asked for, a thousand at a time
                out[r.n] = ni._about(self.imp, r, ni._open_key(self.imp, r, self.key))["t"]
        return out

    def pages(self, ns) -> int:
        return sum(self.kind.get(n) in ("page", "row") for n in ns)   # what is locked has no kind here


def _sealed(imp, key: bytes, said: dict) -> str:
    return store.b64(store.shut(key, f"{imp.uid} thing", json.dumps(said, ensure_ascii=False).encode()))


def _said(imp, key: bytes, t) -> dict:
    return json.loads(store.unshut(key, f"{imp.uid} thing", store.unb64(t.said))) if t.said else {}


# ---- reading ----

def understand(who, uid) -> dict:
    """Read all of it. What its owner has said of any page stays."""
    from django.db import transaction

    from .models import NotionImport, NotionRead

    imp = _ready(who, uid)
    if may(who) != "yes":
        raise ni.Clash("Claude reads these pages on your own Claude plan. Sign in with Claude in Connections first.")
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        if imp.reads.filter(state__in=ACTIVE).exists():
            raise ni.Clash("I am reading it already.")
        NotionRead.objects.create(made_from=imp, made_at=time.time())
    wake(imp, who)
    return {"ok": True}


def wake(imp, who) -> None:
    threading.Thread(target=_work, args=(imp.pk, SimpleNamespace(org_id=str(who.org_id), user_id=str(who.user_id), name=getattr(who, "name", ""))), name="notion-read", daemon=True).start()


def _stale():
    from .models import NotionRead

    return NotionRead.objects.filter(state__in=ACTIVE, beat__lt=time.time() - ni.STALE)


def resume(imp, who) -> None:
    if not _AT_WORK.locked() and _stale().filter(made_from=imp).exists():
        wake(imp, who)


def after_start() -> None:
    """What a restart cut off begins again by itself: its owner had asked for it."""
    for imp in {x.made_from_id: x.made_from for x in _stale().select_related("made_from")[:200]}.values():
        wake(imp, imp)


def _work(pk: int, who) -> None:
    from django.db import close_old_connections

    from .models import NotionImport, NotionRead

    with _AT_WORK:
        try:
            while (imp := NotionImport.objects.filter(pk=pk, state="ready").first()) is not None:
                x = _stale().filter(made_from=imp).order_by("id").first()
                if x is None:
                    return
                claim = secrets.token_hex(8)
                if not NotionRead.objects.filter(pk=x.pk, state=x.state, beat=x.beat).update(claim=claim, state="doing", beat=time.time(), error="", step="mend", done=0, total=0):
                    continue
                own = NotionRead.objects.filter(pk=x.pk, claim=claim, state="doing")
                try:
                    _one(imp, x, own, who)
                except ni._Stopped:
                    continue
                except _Stop as exc:
                    own.update(state="failed", error=str(exc))
                except Exception as exc:  # noqa: BLE001 - by its kind alone: its words could be a page's
                    log.error("a reading of a whole Notion stopped: %s", type(exc).__name__)
                    own.update(state="failed", error="Something went wrong in Rouh. Nothing of your Notion is lost: try it again.")
        except Exception as exc:  # noqa: BLE001 - the same
            log.error("a Notion could not be read: %s", type(exc).__name__)
        finally:
            close_old_connections()


class _Life:
    """Says every two seconds how far it is, from a thread of its own, and notices when it is not wanted any more."""

    def __init__(self, own):
        self.own, self.at, self.over, self.gone = own, {"step": "mend", "done": 0, "total": 0}, threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self._run, name="notion-read-beat", daemon=True)

    def _run(self) -> None:
        from django.db import close_old_connections

        try:
            while not self.over.wait(2):
                if not self.own.update(beat=time.time(), **self.at):
                    self.gone.set()
                    return
        finally:
            close_old_connections()

    def __call__(self, step: str, done: int, total: int) -> None:
        self.at = {"step": step, "done": done, "total": total}

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.over.set()
        self.thread.join()


def _docs(imp, tree: _Tree, all_: np.Titles) -> tuple[list, dict[int, int]]:
    """The open pages for `notion_method`, and which stand in another place than the export had them: a folder that lost
    its page finds it again by what the pages beside it link to."""
    from .notion_method import Doc, words_of

    docs = {n: Doc(n, tree.up[n], tree.kind[n], all_.titles[n]) for n in tree.kind}
    kids, links = {}, {}
    folders = {d.up for d in docs.values() if d.kind == "folder"}
    for n, d in docs.items():
        kids.setdefault(d.up, []).append(n)
        if d.kind in ("page", "row"):
            text = all_.text(n)
            d.size, d.read = len(words_of(text)), lambda n=n: all_.text(n)
            if d.up in folders:
                links[n] = {_bare(unquote(x).rsplit("/", 1)[-1]) for x in re.findall(r"\]\(<?([^)>]+)\)", text)}
        elif d.kind == "database" and (table := all_.table(n, 20_000)):
            d.cols, d.rows = table[0], table[1:]
    into = {}
    for f in [d for d in docs.values() if d.kind == "folder"]:
        its = kids.get(f.id, [])
        if its:
            names = {_bare(docs[k].title) for k in its}
            best = sorted(((len(names & links.get(h, set())), h) for h in kids.get(f.up, []) if h in links), reverse=True)
            if not best or not best[0][0] or (len(best) > 1 and best[0][0] == best[1][0]):
                continue
            for k in its:
                docs[k].up = into[k] = best[0][1]
            kids.setdefault(best[0][1], []).extend(its)
        into[f.id] = NOT_SHOWN
        del docs[f.id]
    return [docs[n] for n in sorted(docs)], into


def _bare(name: str) -> str:
    """A name as it can be compared between a link, a file and a page."""
    return re.sub(r"[\W_]+", "", re.sub(r"\.(md|csv|html)$", "", re.sub(r" [0-9a-f]{32}(?=\.|$)", "", name))).lower()[:40]


async def _asked(who, system: str, question: str) -> str:
    """One question of Claude's, on the plan. Nothing of it is written down (`Use.private`)."""
    from . import llm

    try:
        got = await llm.ask(USE, system=system, messages=question, max_tokens=16_000, who=who, timeout=WAIT)
    except llm.Cannot:
        from . import claude_plan

        raise _Stop("Claude is not signed in here any more. Sign in again in Connections." if claude_plan.on() is False else "Your Claude plan seems to be used up for now. Try again later.") from None
    except (TimeoutError, asyncio.TimeoutError):
        return ""
    return "" if llm.refused(got) else got.text


def _one(imp, x, own, who) -> None:
    from . import notion_doing as doing
    from .notion_method import Reading

    if (home := doing.hooks.loop) is None:
        raise _Stop("Rouh is not ready for this yet. Try again in a moment.")
    with _Life(own) as life:
        tree = _Tree(imp, as_exported=True)
        all_ = np.Titles(imp, tree.kept, imp.items.filter(apart=False, kind__in=(*ni.PAGE_KINDS, "folder", "table")))
        docs, into = _docs(imp, tree, all_)

        async def ask(system: str, question: str, _step: str) -> str:
            # Rouh's own loop has the way to Claude; this one only waits for it, and opens pages without holding that up.
            return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(_asked(who, system, question), home))

        async def go() -> Reading:
            reading = asyncio.ensure_future(Reading(docs, ask, tell=life, at_once=AT_ONCE).go())
            while not reading.done():
                await asyncio.wait([reading], timeout=1)
                if life.gone.is_set():
                    reading.cancel()
                    await asyncio.gather(reading, return_exceptions=True)
                    raise ni._Stopped
            return reading.result()

        got = asyncio.run(go())
        if docs and got.facts["unanswered"] * 3 > got.facts["calls"]:
            raise _Stop("Claude gave no answer that could be used. Try again.")
        _write(imp, own, tree, got, into)


def _write(imp, own, tree: _Tree, got, into: dict[int, int]) -> None:
    """What was made of it, all at once. A second reading of the whole takes the place of the first."""
    from django.db import transaction

    from .models import NotionImport, NotionItem, NotionThing

    w = got.w
    with transaction.atomic():
        NotionImport.objects.select_for_update().get(pk=imp.pk)
        if not own.exists():
            raise ni._Stopped
        imp.things.all().delete()
        imp.items.exclude(thing=0, alone="", into=-1, twin=-1).update(thing=0, alone="", into=-1, twin=-1)
        made = NotionThing.objects.bulk_create([NotionThing(
            made_from=imp, n=t.root.id, pages=max(1, sum(p.kind in ("page", "row") for p in t.pages)), kind=t.kind, first=t.kind, sure=max(0, min(100, t.sure)), lock=t.private, how=t.how,
            said=_sealed(imp, tree.key, {"why": t.why, "lock": t.shut if t.private else "", "shut": t.private, "first": t.first if t.first not in (t.kind, "unknown", "area", "mixed") else "", "evidence": t.evidence, "seen": t.seen, **({"ask": t.ask} if t.ask else {})}))
            for t in got.things], batch_size=500)
        where = {p.id: m.pk for t, m in zip(got.things, made) for p in t.pages}
        rows = list(imp.items.filter(n__in=list({*where, *into, *w.hidden}), apart=False).only("id", "n", "thing", "into", "alone")) if len(where) < 20_000 else list(imp.items.filter(apart=False).only("id", "n", "thing", "into", "alone"))   # bounded: each page of this one reading is written
        for r in rows:
            r.thing, r.alone = where.get(r.n, 0), w.hidden.get(r.n, "")
            r.into = into.get(r.n, r.into)
        NotionItem.objects.bulk_update(rows, ["thing", "into", "alone"], batch_size=500)
        NotionImport.objects.filter(pk=imp.pk).update(arranged=False, tidy=0)   # some stand in another page now (`notion_tidy.arrange`)
        own.update(state="done", beat=time.time(), counts={k: int(v) for k, v in got.facts.items()})


__all__ = ["SWITCH", "USE", "after_start", "may", "on", "understand"]
