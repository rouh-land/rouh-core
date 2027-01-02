"""What Rouh takes somebody's Notion to be, to be followed, checked and put right (/notion).

‹owner›, 2 January 2027: "we are just doing the import page which is mostly about planning the import and recognizing
what goes where and how and me understanding your read. I need to see it and experience it." So this brings nothing into
Rouh and locks nothing: it reads (`notion_method.py`), keeps what it made of it, and lets its owner correct that.

**Where it is on.** The method has met few real Notions and still misses private pages, so it is only on the Rouh of the
one who asked for it, by the switch `notion_understands` (`switches.CREATOR_OWN`, `on_for`). Everybody else has the page
as it was (`notion_plan.py`), and its code stays.

**What is read.** With a press, or its owner's word: the names, columns and counts of every open page, some lines of a
few pages of each thing, and the first line of the rest. By Claude alone, on the reader's own Claude plan (`Use.private`
and `plan_only`), never by a call paid by use, never what is locked, and no word of it in any log.

**What is kept.** Numbers and labels plain; every name, reason and question sealed with the upload's own key. Nothing of
it is in memory, in search, in a backup or in a chat. A correction keeps what was before, as numbers, for its Undo."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import secrets
import threading
import time
from types import SimpleNamespace
from urllib.parse import unquote

from . import notion_import as ni
from . import notion_kinds as kinds
from . import notion_plan as np
from . import notion_store as store

log = logging.getLogger("rouh.notion")

SWITCH, USE = "notion_understands", "notion_map"
ACTIVE = ("waiting", "doing")
#: Questions at the same time, how long one may take, and how long without a sign of life before another takes over.
AT_ONCE, WAIT = 4, 400
#: Rows of a list, the letters of a page's first line, the most of what is found by name.
PAGE, LINE, FOUND = 40, 110, 30
#: The most pages of a thing that are drawn as slips of paper.
SLIPS = 240
#: `NotionItem.into` of what is not shown: a folder whose pages went back to their page, or that holds only pictures.
NOT_SHOWN = -2
#: The most pages of one thing that are opened to count what they would make.
COUNTED = 400
WHY_ALONE = {"journal": "reads like an entry of a diary.", "personal": "reads like something only you should see.", "health": "is about somebody's health.", "secrets": "looks like a password or a code."}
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


# ---- opening it ----

def first(who) -> dict:
    """What the page begins with, in one answer: the uploads, and what the newest was taken to be."""
    out = ni.state(who)
    out["understands"] = True
    if out["imports"] and out["imports"][0]["state"] == "ready":
        out["mine"] = mine(who, out["imports"][0]["uid"])
    return out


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
        return sum(self.kind[n] in ("page", "row") for n in ns)


def _sealed(imp, key: bytes, said: dict) -> str:
    return store.b64(store.shut(key, f"{imp.uid} thing", json.dumps(said, ensure_ascii=False).encode()))


def _said(imp, key: bytes, t) -> dict:
    return json.loads(store.unshut(key, f"{imp.uid} thing", store.unb64(t.said))) if t.said else {}


def mine(who, uid) -> dict:
    """The whole of it: every thing with its name, its label, how sure that is, and where in their Notion it was."""
    imp = _ready(who, uid)
    resume(imp, who)
    last = imp.reads.order_by("-id").first()
    read = {"state": last.state, "step": last.step, "done": last.done, "total": last.total, "error": last.error, "read": 0, "swept": 0} if last else {"state": "none"}
    if last:
        for r in imp.reads.filter(state="done").values_list("counts", flat=True)[:200]:
            read["read"] += r.get("read", 0)
            read["swept"] += r.get("swept", 0)
    if last and last.under and last.state == "failed":   # the rest stands as it was
        read["state"] = "done"
    tree = _Tree(imp)
    out = {**kinds.told(), "read": read, "may": may(who) if read["state"] in ("none", "failed") else "yes", "locked": imp.items.filter(apart=True, kind__in=ni.PAGE_KINDS).count(),
           "pages": tree.pages(tree.kind), "things": [], "areas": []}
    if read["state"] != "done":
        return out
    some = list(imp.things.filter(pages__gt=0).order_by("n", "id"))   # bounded: the things themselves, which are the page
    roots = {t.pk: t.n for t in some}
    tops = {t.pk: tree.over(t.n) for t in some}
    whole = {over[0] for over in tops.values() if over}   # a page at the top that is a thing, and has others in it, stands with them
    names = tree.titles([*roots.values(), *(n for over in tops.values() for n in over)])
    alone: dict[int, int] = {}
    for n in tree.alone:
        alone[tree.thing[n]] = alone.get(tree.thing[n], 0) + 1
    for t in some:
        said, over = _said(imp, tree.key, t), tops[t.pk]
        top = over[0] if over else t.n if t.n in whole else None
        out["things"].append({
            "id": t.pk, "n": t.n, "title": said.get("title") or names.get(t.n, ""), "kind": t.kind, "sure": 3 if t.sure >= 80 else 2 if t.sure >= 60 and t.kind != "unknown" else 1, "pages": t.pages,
            "top": None if top is None else {"n": top, "title": names.get(top, "")}, "trail": [names.get(n, "") for n in over[1:]], "told": t.told, "lock": t.lock,
            "alone": 0 if t.lock else alone.get(t.pk, 0), "ask": said.get("ask"), "single": t.how == "single"})
    out["areas"] = [{"n": n, "title": names.get(n, "")} for n in sorted(whole)]
    return out


# ---- one thing, and what is in it ----

def _thing(imp, number):
    t = imp.things.filter(pk=number, pages__gt=0).first() if type(number) is int else None
    if t is None:
        raise ni.Gone("That has changed since. Go back, and open it again.")
    return t


def _rows(tree: _Tree, t, after: int) -> tuple[list[dict], int | None]:
    """The pages that stand first in a thing: its own page, what is right inside that, and what came from elsewhere."""
    its = {n for n, x in tree.thing.items() if x == t.pk}
    some = [n for n in sorted(its) if tree.up[n] not in its or tree.up[n] == t.n]
    if t.n in its and len(its) > 1 and tree.size[t.n] < 15:
        some.remove(t.n)
    return _listed(tree, some, after)


def _listed(tree: _Tree, some: list[int], after: int) -> tuple[list[dict], int | None]:
    left = [n for n in some if n > after]
    now = left[:PAGE]
    names, lines = tree.titles(now), _lines(tree, now)
    return [{"n": n, "title": names.get(n, ""), "line": lines.get(n, ""), "pages": tree.pages(x for x in tree.under(n) if x != n and tree.thing[x] == tree.thing[n])} for n in now], now[-1] if len(left) > PAGE else None


def _lines(tree: _Tree, some: list[int], most: int = LINE) -> dict[int, str]:
    """The first words of some pages."""
    from .notion_method import squash, words_of

    all_ = np.Titles(tree.imp, tree.kept, tree.imp.items.filter(n__in=some, apart=False, kind__in=("page", "row")))
    out = {}
    for n in all_.rows:
        text = all_.bytes_of(n, 4000).decode("utf-8", "ignore").lstrip("﻿").lstrip()
        text = re.sub(r"<[^<>]{0,200}>", " ", words_of(text))
        out[n] = squash(re.sub(r"[#*>`|]+|^\s*[-+]\s|\[[ xX]\]", " ", text), most)
    return out


def _makes(tree: _Tree, t, its: list[int], who) -> str:
    """What the pages of a thing would make, by the very code that would do it, where that can be counted."""
    from . import notion_doing as doing

    way, kind = kinds.KINDS[t.kind].way, kinds.KINDS[t.kind]
    if not kind.today or way not in ("task", "people") or len(its) > COUNTED:
        return ""
    all_ = np.Titles(tree.imp, tree.kept, tree.imp.items.filter(n__in=its, apart=False, kind__in=("page", "row")))
    made = done = none = 0
    for n, r in all_.rows.items():
        if way == "task":
            some, over = doing._tasks_in(r, all_.titles[n], all_.text(n), bool(tree.kids.get(n)))
            made, done = made + len(some), done + over
        elif doing._person(all_.titles[n], all_.text(n)):
            made += 1
        else:
            none += 1
    if way == "task":
        return f"{doing._n(made, 'task')}." + (f" {done:,} more {'is' if done == 1 else 'are'} done, and would stay behind." if done else "")
    return f"{doing._n(made, 'contact')}." + (f" The other {doing._n(none, 'page')} {'has' if none == 1 else 'have'} no number, address or birthday." if none else "")


def thing(who, uid, number) -> dict:
    imp = _ready(who, uid)
    t, tree = _thing(imp, number), _Tree(imp)
    said, its = _said(imp, tree.key, t), sorted(n for n, x in tree.thing.items() if x == t.pk)
    alone = [] if t.lock else [n for n in its if n in tree.alone]
    names = tree.titles(alone)
    last = imp.items.filter(n=t.n).values_list("last", flat=True).first() or t.n
    items, more = _rows(tree, t, -1)
    return {"why": said.get("why", ""), "was": f"From its name and shape I had taken it for “{kinds.KINDS[said['first']].name}”. Reading a few pages changed that." if said.get("first") else "",
            "changed": t.first if t.told and t.first != t.kind else "", "evidence": said.get("evidence", []), "lock_why": said.get("lock", ""), "lock_off": t.told and not t.lock and bool(said.get("shut")),
            "alone": [{"n": n, "title": names.get(n, ""), "why": WHY_ALONE.get(tree.alone[n], "")} for n in alone], "makes": _makes(tree, t, its, who),
            "slips": _slips(tree, t, its, set(said.get("seen", []))),
            "behind": imp.items.filter(apart=True, kind__in=ni.PAGE_KINDS, n__gt=t.n, n__lte=last).count() if t.how not in ("loose", "apart") else 0,
            "opens": len(its) > 3 and t.how not in ("loose", "apart") and any(tree.thing[k] == t.pk for k in tree.kids.get(t.n, [])), "items": items, "next": more}


def _slips(tree: _Tree, t, its: list[int], seen: set[int]) -> list[list[int]]:
    """Each page of a thing as its number, its length in letters, and whether some of it was read (1) or it alone would be
    locked (2): what the page draws of it. Of many, some from all over, and those that were read."""
    some = [n for n in its if tree.kind[n] in ("page", "row")]
    if len(some) > SLIPS:
        step = len(some) / SLIPS
        some = sorted({some[int(i * step)] for i in range(SLIPS)} | (seen & set(some)))
    return [[n, tree.size[n], 1 if n in seen else 2 if n in tree.alone and not t.lock else 0] for n in some]


def inside(who, uid, number: int, under: int, after: int) -> dict:
    """More of a thing's pages, or of what is inside one page."""
    imp = _ready(who, uid)
    tree = _Tree(imp)
    if under >= 0:
        items, more = _listed(tree, tree.kids.get(under, []), after)
    else:
        items, more = _rows(tree, _thing(imp, number), after)
    return {"items": items, "next": more}


def leaf(who, uid, n: int) -> dict:
    """One open page to be read: its words, what it is part of, what would become of it, and what is inside it."""
    from . import notion_gives

    imp = _ready(who, uid)
    tree = _Tree(imp)
    if n not in tree.kind:
        raise ni.Gone("That page is not in this list any more.")
    all_, over = np.Titles(imp, tree.kept), tree.over(n)
    r, t = all_.rows[n], imp.things.filter(pk=tree.thing[n]).first() if tree.thing[n] else None
    items, more = _listed(tree, tree.kids.get(n, []), -1)
    out = {"n": n, "title": all_.titles[n], "kind": r.kind, "thing": t.pk if t else 0, "over": [all_.titles.get(x, "") for x in over], "items": items, "next": more, "lock": "", "makes": "",
           "pages": tree.pages(x for x in tree.under(n) if x != n)}
    if t:
        said, kind = _said(imp, tree.key, t), kinds.KINDS[t.kind]
        out["lock"] = said.get("lock", "") or "It reads like something only you should see." if t.lock else ("It " + WHY_ALONE[tree.alone[n]] if n in tree.alone else "")
        if kind.today and kind.way in ("task", "people", "memory"):
            out["makes"] = notion_gives.Gives(imp, all_, who, set(tree.up.values())).of(r, kind.way, "")["what"]
    if r.kind == "database":
        out["table"] = all_.table(n)
        out["more"] = len(out["table"]) > np.ROWS
    elif r.kind in ("page", "row"):
        text = all_.text(n)
        out["more"] = len(text) > np.TEXT
        out["text"] = all_.linked(r, text[:np.TEXT], lambda pic, words, to: f"![{words}](pic:{to})" if pic else f"[{words}](page:{to})")
    return out


def five(who, uid) -> dict:
    """Five pages by chance with words on them, each from another thing, for their owner to try it on."""
    imp = _ready(who, uid)
    tree, got = _Tree(imp), {}
    some = [n for n, x in tree.thing.items() if x and tree.kind[n] in ("page", "row") and tree.size[n] > 60]
    for n in random.sample(some, min(len(some), 400)):
        got.setdefault(tree.thing[n], n)
        if len(got) == 5:
            break
    names, lines = tree.titles(got.values()), _lines(tree, list(got.values()), 340)
    return {"items": [{"n": n, "title": names.get(n, ""), "line": lines.get(n, ""), "thing": x} for x, n in got.items()]}


def find(who, uid, words: str) -> dict:
    """Open pages by a part of their name, and what each was taken for."""
    imp = _ready(who, uid)
    tree, words = _Tree(imp), " ".join(str(words or "").split()).casefold()[:100]
    if len(words) < 2:
        return {"items": [], "more": False}
    names = tree.titles(tree.kind)
    some = sorted((n for n, t in names.items() if words in t.casefold()), key=lambda n: (not names[n].casefold().startswith(words), n))
    now = some[:FOUND]
    of = dict(imp.things.filter(pk__in={tree.thing[n] for n in now}).values_list("pk", "kind"))
    return {"more": len(some) > FOUND, "items": [{"n": n, "title": names[n], "line": "In " + " › ".join(names.get(x, "") for x in over) if (over := tree.over(n)) else "",
                                                 "pages": tree.pages(x for x in tree.under(n) if x != n), "thing": {"id": tree.thing[n], "kind": of[tree.thing[n]]} if tree.thing[n] in of else None} for n in now]}


# ---- its owner's word ----

def _change(who, uid, run) -> dict:
    """One correction: what was before is kept as numbers, for its Undo."""
    from django.db import transaction

    from .models import NotionFix, NotionImport

    imp = _ready(who, uid)
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        if imp.reads.filter(state__in=ACTIVE).exists():
            raise ni.Clash("I am still reading. Wait until that is done.")
        before = {"things": {}, "moved": {}, "made": []}
        run(imp, before)
        fix = NotionFix.objects.create(made_from=imp, before=before, made_at=time.time())
        old = list(imp.fixes.order_by("-id").values_list("id", flat=True)[20:60])
        imp.fixes.filter(pk__in=old).delete()
    return {"mine": mine(who, uid), "fix": fix.pk, "id": before["made"][0] if before["made"] else 0}


def _keep(before: dict, t) -> None:
    before["things"].setdefault(str(t.pk), [t.kind, t.told, t.lock, t.pages])


def _kind(said) -> str:
    if said not in kinds.KINDS or said == "unknown":
        raise ValueError("There is no such kind.")
    return said


def is_(who, uid, number, kind) -> dict:
    """What a whole thing is, with everything in it. The same again is a yes."""
    kind = _kind(kind)

    def run(imp, before):
        t = _thing(imp, number)
        _keep(before, t)
        if kind != t.kind:
            t.lock = kind in kinds.PRIVATE
        t.kind, t.told = kind, True
        t.save(update_fields=["kind", "told", "lock"])
    return _change(who, uid, run)


def yes(who, uid, ids) -> dict:
    """Several are right as they are."""
    if not isinstance(ids, list) or not 0 < len(ids) <= 20_000 or not all(type(x) is int for x in ids):
        raise ValueError("Say which.")

    def run(imp, before):
        for t in imp.things.filter(pk__in=ids, pages__gt=0, told=False).exclude(kind="unknown"):   # bounded: the ones that stood on the page
            _keep(before, t)
        imp.things.filter(pk__in=ids, pages__gt=0).exclude(kind="unknown").update(told=True)
    return _change(who, uid, run)


def shut(who, uid, number, want) -> dict:
    """Whether the plan locks a thing. Nothing is locked by it."""
    def run(imp, before):
        t = _thing(imp, number)
        _keep(before, t)
        t.lock, t.told = want is True, True
        t.save(update_fields=["lock", "told"])
    return _change(who, uid, run)


def _move(imp, tree: _Tree, before: dict, ns: list[int], root: int, kind: str, how: str, title: str = "") -> None:
    """Take pages out of the things they are in, and make one thing of them."""
    from .models import NotionThing

    gone: dict[int, list[int]] = {}
    for n in ns:
        gone.setdefault(tree.thing[n], []).append(n)
    some = {t.pk: t for t in imp.things.filter(pk__in=[x for x in gone if x])}
    new = NotionThing.objects.create(made_from=imp, n=root, kind=kind, first=kind, sure=100, lock=kind in kinds.PRIVATE, how=how, told=True, pages=max(1, tree.pages(ns)),
                                     said=_sealed(imp, tree.key, {"title": title} if title else {}))
    before["made"].append(new.pk)
    for x, its in gone.items():
        before["moved"][str(x)] = its
        if x in some:
            t = some[x]
            _keep(before, t)
            left = [n for n, y in tree.thing.items() if y == x and n not in set(its)]
            t.pages = max(1, tree.pages(left)) if left else 0
            t.save(update_fields=["pages"])
    for at in range(0, len(ns), 1000):
        imp.items.filter(n__in=ns[at:at + 1000], apart=False).update(thing=new.pk)


def apart(who, uid, ns, kind) -> dict:
    """Some pages, each with what is inside it, are something else than the thing they stood in."""
    kind = _kind(kind)
    if not isinstance(ns, list) or not 0 < len(ns) <= 1000 or not all(type(n) is int for n in ns):
        raise ValueError("Tick at most 1,000 pages at once.")

    def run(imp, before):
        tree = _Tree(imp)
        some = [n for n in dict.fromkeys(ns) if n in tree.kind]
        if not some:
            raise ni.Gone("Those pages are not in this list any more.")
        its = sorted({x for n in some for x in tree.under(n) if tree.thing[x] == tree.thing[n]})
        if len(some) == 1:
            _move(imp, tree, before, its, some[0], kind, "single" if len(its) == 1 else "own")
            return
        from_ = tree.thing[some[0]]
        t = imp.things.filter(pk=from_).first()
        name = (_said(imp, tree.key, t).get("title") or tree.titles([t.n]).get(t.n, "")) if t else ""
        _move(imp, tree, before, its, some[0], kind, "apart", f"{len(some)} pages out of “{name or 'No name'}”")
    return _change(who, uid, run)


def whole(who, uid, n: int, kind) -> dict:
    """A part of their Notion that was taken for several things is one, with all that is in it."""
    kind = _kind(kind)

    def run(imp, before):
        tree = _Tree(imp)
        if n not in tree.kind:
            raise ni.Gone("That is not here any more.")
        _move(imp, tree, before, tree.under(n), n, kind, "own")
    return _change(who, uid, run)


def unfix(who, uid, number) -> dict:
    """The last correction taken back."""
    from django.db import transaction

    from .models import NotionImport

    imp = _ready(who, uid)
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        fix = imp.fixes.order_by("-id").first()
        if fix is None or fix.pk != number:
            raise ni.Clash("Something else was changed since, so this one cannot be undone by itself.")
        for x, ns in fix.before["moved"].items():
            for at in range(0, len(ns), 1000):
                imp.items.filter(n__in=ns[at:at + 1000]).update(thing=int(x))
        for x, (kind, told, lock, pages) in fix.before["things"].items():
            imp.things.filter(pk=int(x)).update(kind=kind, told=told, lock=lock, pages=pages)
        imp.things.filter(pk__in=fix.before["made"]).delete()
        fix.delete()
    return {"mine": mine(who, uid)}


# ---- reading ----

def understand(who, uid, number: int = 0) -> dict:
    """Read all of it, or look inside one thing again that is several."""
    from django.db import transaction

    from .models import NotionImport, NotionRead

    imp = _ready(who, uid)
    if may(who) != "yes":
        raise ni.Clash("Claude reads these pages on your own Claude plan. Sign in with Claude in Connections first.")
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        if imp.reads.filter(state__in=ACTIVE).exists():
            raise ni.Clash("I am reading it already.")
        if number:
            _thing(imp, number)
        NotionRead.objects.create(made_from=imp, under=number, made_at=time.time())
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
        tree = _Tree(imp, as_exported=not x.under)
        all_ = np.Titles(imp, tree.kept, imp.items.filter(apart=False, kind__in=(*ni.PAGE_KINDS, "folder", "table")))
        old = imp.things.filter(pk=x.under).first() if x.under else None
        if x.under and old is None:
            raise ni._Stopped
        docs, into = _docs(imp, tree, all_)
        if old:
            its = {n for n, t in tree.thing.items() if t == old.pk}
            docs, into = [d for d in docs if d.id in its], {}

        async def ask(system: str, question: str, _step: str) -> str:
            # Rouh's own loop has the way to Claude; this one only waits for it, and opens pages without holding that up.
            return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(_asked(who, system, question), home))

        async def go() -> Reading:
            reading = asyncio.ensure_future(Reading(docs, ask, tell=life, at_once=AT_ONCE, open_up=[old.n] if old else ()).go())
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
        _write(imp, x, own, tree, got, into, old)


def _write(imp, x, own, tree: _Tree, got, into: dict[int, int], old) -> None:
    """What was made of it, all at once. A second reading of the whole takes the place of the first."""
    from django.db import transaction

    from .models import NotionImport, NotionItem, NotionThing

    w = got.w
    with transaction.atomic():
        NotionImport.objects.select_for_update().get(pk=imp.pk)
        if not own.exists():
            raise ni._Stopped
        imp.fixes.all().delete()
        if old:
            imp.items.filter(thing=old.pk).update(thing=0, alone="")
            old.delete()
        else:
            imp.things.all().delete()
            imp.items.exclude(thing=0, alone="", into=-1).update(thing=0, alone="", into=-1)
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
        own.update(state="done", beat=time.time(), counts={k: int(v) for k, v in got.facts.items()})


__all__ = ["SWITCH", "USE", "after_start", "apart", "find", "first", "five", "inside", "is_", "leaf", "may", "mine", "on", "shut", "thing", "understand", "unfix", "whole", "yes"]
