"""Somebody's Notion as they left it, with what each page becomes in Rouh written on it (/notion).

‹owner›, 2 January 2027, of the page before, which listed what Rouh had found its own way: "you have reshuffled everything
out of its order and out of its place ... it makes it nearly impossible for me to understand". So this is their own tree, in
its own nesting and order, and what Rouh read (`notion_read.py`) is only a mark on it:

- **A word at the top holds for everything under it**, so a section is settled without opening it. Where somebody has
  said nothing, what Rouh read stands; where they have, it holds for what is inside too, and what Rouh had read otherwise
  there stays to be seen in its place (`d`), to be made an exception in one press, or not.
- **The same decisions, Rouh's way** (`preview`): what would be apps, tasks, pages, the archive, each with where it comes
  from. There is one list of decisions (`NotionMark`) and both are drawn from it.
- **Nothing is brought in and nothing is locked** by any of it. What is locked keeps its place without its name.

**Order and icons.** A Markdown export has neither the order of the sidebar nor the pages' icons. What stands inside a page
is put in the order of the links in its text, the rows of a table in the order of its table, and the rest by name; an
emoji a title begins with is shown as the icon it was meant to be, and a page exported as HTML brings its own (`arrange`).

Nobody's words are in an answer's address or a log, and every name is opened only to be shown to whose it is."""
from __future__ import annotations

import html
import re
import time
from urllib.parse import unquote

from . import notion_import as ni
from . import notion_kinds as kinds
from . import notion_plan as np
from . import notion_read as nr
from . import notion_store as store

#: The most of a tree that is sent at once; of more, the top, and the rest as it is opened. The most found by name.
WHOLE, FOUND = 3000, 60
#: A section left as it was read: different things inside, each as it is.
INSIDE = "inside"
PAGE, ROW, DATABASE, FOLDER, LOCKED = range(5)
CODE = {"page": PAGE, "row": ROW, "database": DATABASE, "folder": FOLDER}
#: More locked ones than this side by side are one line.
TOGETHER = 3
NOTE = 2000
_EMOJI = "\U0001F000-\U0001FAFF←-⇿⌀-⏿■-➿⬀-⯿"
_ICON = re.compile(rf"^\s*((?:[\U0001F1E6-\U0001F1FF]{{2}}|[{_EMOJI}][️\U0001F3FB-\U0001F3FF]*(?:‍[{_EMOJI}][️\U0001F3FB-\U0001F3FF]*)*))\s*(?=\S)")
_LINK = re.compile(r"\]\(<?([^)>]+?\.(?:md|csv|html))\)", re.I)
_HTML_ICON = re.compile(r'class="[^"]*page-header-icon[^"]*"[^>]*>\s*<span class="icon"[^>]*>([^<]{1,16})</span>', re.S)
WHY_ALONE = {"journal": "It reads like an entry of a diary.", "personal": "It reads like something only you should see.", "health": "It is about somebody's health.", "secrets": "It looks like a password or a code."}


# ---- the order, and whether there is anything on a page ----

def arrange(imp) -> None:
    """Once for an upload: each page's place among those beside it, whether it has words, and its icon where there is one."""
    from .models import NotionItem

    tree = nr._Tree(imp)
    all_ = np.Titles(imp, tree.kept)
    rows = {n: all_.rows[n] for n in tree.kind if n in all_.rows}
    beside = {r.up for r in all_.rows.values() if r.kind in ("image", "file")}
    for n, r in rows.items():
        r.pos, r.full, r.icon = -1, bool(tree.kids.get(n)) or n in beside, ""
    for n, r in rows.items():
        kids = tree.kids.get(n, [])
        names: dict[str, list[int]] = {}
        for k in kids:
            names.setdefault(nr._bare(all_.titles[k]), []).append(k)
        said: list[str] = []
        if r.kind == "database":
            table = all_.table(n, 20_000)
            said = [nr._bare(line[0]) for line in table[1:] if line]
            r.full = r.full or len(table) > 1
        elif r.kind in ("page", "row"):
            raw = all_.bytes_of(n, 64 * 1024).decode("utf-8", "ignore")
            if icon := _HTML_ICON.search(raw):
                r.icon = store.b64(store.shut(tree.key, f"{imp.uid} icon", html.unescape(icon[1]).strip().encode()))
            text = all_.text(n)
            said = [nr._bare(unquote(x).rsplit("/", 1)[-1]) for x in _LINK.findall(text)] if kids else []
            own = [line for line in text.split("\n") if line.strip()]
            r.full = r.full or any(not re.match(r"^[^:\n]{1,60}: ", line) for line in own) if r.kind == "row" else r.full or bool(own)
        at = 0
        for name in said:
            if names.get(name):
                rows[names[name].pop(0)].pos = at
                at += 1
    NotionItem.objects.bulk_update(rows.values(), ["pos", "full", "icon"], batch_size=500)
    imp.arranged = True
    imp.save(update_fields=["arranged"])


class _All:
    """Everything that is needed to say what each page becomes: numbers alone, until a name is asked for."""

    def __init__(self, imp):
        self.imp, self.tree = imp, nr._Tree(imp)
        self.pos, self.full, self.icons = {}, set(), {}
        for n, pos, full, icon in imp.items.filter(apart=False, kind__in=(*ni.PAGE_KINDS, "folder")).values_list("n", "pos", "full", "icon"):   # bounded: three small values of each page, as the tree itself
            self.pos[n] = pos
            if full:
                self.full.add(n)
            if icon:
                self.icons[n] = icon
        self._lock()
        self.things = {x.pk: x for x in imp.things.all()}   # bounded: what the reading found, a few hundred
        self.marks = {m.n: m for m in imp.marks.all()}   # bounded: what its owner has said
        self.order = self._ordered()
        self.end: dict[int, dict] = {}
        self._decide()

    def _lock(self) -> None:
        """What is locked, in its place: the uppermost of each, and how many pages are in it."""
        t = self.tree
        some = list(self.imp.items.filter(apart=True, kind__in=(*ni.PAGE_KINDS, "folder")).order_by("n").values_list("n", "last", "up", "into"))   # bounded: four numbers of each locked page
        mine, self.locked, top, end = {n for n, *_ in some}, {}, -1, -1
        for n, last, _, _ in some:
            if n > end:
                top, end = n, last
                self.locked[top] = 0
            self.locked[top] += 1
        ups = {n: into if into >= 0 else up for n, _, up, into in some}
        for n in self.locked:
            t.kids.setdefault(ups[n], []).append(n)
            t.up[n] = ups[n]
        self.mine = mine

    def _ordered(self) -> dict[int, list[int]]:
        """What is inside each page, in its own order; what the page does not name keeps its place by name between them."""
        out = {}
        for up, kids in self.tree.kids.items():
            kids, at, keys = sorted(kids), -1.0, {}
            named = any(self.pos.get(k, -1) >= 0 for k in kids)
            for k in kids:
                p = self.pos.get(k, -1)
                at = float(p) if p >= 0 else at
                keys[k] = (at, p < 0, k) if named else (0.0, False, k)
            out[up] = sorted(kids, key=keys.__getitem__)
        return out

    def walk(self, top: int = -1):
        """Every page below one, in order, with how deep it is."""
        stack = [(k, 0) for k in reversed(self.order.get(top, []))]
        while stack:
            n, deep = stack.pop()
            yield n, deep
            stack += [(k, deep + 1) for k in reversed(self.order.get(n, []))]

    def _decide(self) -> None:
        """What each page becomes, from whom, and from where. Its owner's word goes before what was read, and both hold for
        what is inside."""
        up = self.tree.up
        for n, _ in self.walk():
            over = self.end.get(up.get(n, -1)) or {"goes": "", "by": "", "from": -1, "thing": 0, "mark": False}
            mark, thing = self.marks.get(n), self.things.get(self.tree.thing.get(n, 0))
            read = kinds.GOES.get(thing.kind, "") if thing else ""
            first = bool(thing) and over["thing"] != thing.pk
            now = {"thing": thing.pk if thing else 0, "read": read if first else None, "mark": over["mark"] or bool(mark and mark.goes)}
            if n in self.locked:
                now.update(goes="private", by="lock", **{"from": n})
            elif mark and mark.goes not in ("", INSIDE):
                now.update(goes=mark.goes, by="you", **{"from": n})
            elif over["by"] == "you":
                now.update(goes=over["goes"], by="you", **{"from": over["from"]})
            elif thing:
                now.update(goes=read, by="rouh", **{"from": n if first else over["from"]})
            else:
                now.update(goes="", by="", **{"from": n})
            self.end[n] = now

    def units(self, top: int | None = None):
        """Where a decision begins: what is listed Rouh's way, and counted in a section."""
        for n, _ in self.walk(-1 if top is None else top):
            e = self.end[n]
            if e["from"] == n and (e["goes"] or e["by"] == "rouh"):
                yield n, e

    def doubt(self, n: int) -> bool:
        """Whether its owner is needed: Rouh cannot tell, or is not sure and they have not said."""
        e = self.end[n]
        return e["from"] == n and e["by"] == "rouh" and (not e["goes"] or (not e["mark"] and self.things[e["thing"]].sure < 60))

    # ---- as it is sent ----

    def titles(self, some) -> dict[int, tuple[str, str]]:
        """Each name, and the icon beside it: its own, or the emoji it begins with."""
        out = {}
        for n, said in self.tree.titles(x for x in some if x not in self.locked).items():
            icon = store.unshut(self.tree.key, f"{self.imp.uid} icon", store.unb64(self.icons[n])).decode() if n in self.icons else ""
            if not icon and (got := _ICON.match(said)):
                icon, said = got[1], said[got.end():]
            out[n] = (said.strip(), icon)
        return out

    def rows(self, some: list[int], hit=frozenset()) -> list[dict]:
        names, out, inside = self.titles(some), [], self._inside()
        for n in some:
            e = self.end[n]
            if n in self.locked:
                out.append({"n": n, "u": self.tree.up[n], "k": LOCKED, "c": 0, "pages": self.locked[n]})
                continue
            thing = self.things.get(e["thing"])
            row = {"n": n, "u": self.tree.up[n], "k": CODE[self.tree.kind[n]], "t": names.get(n, ("", ""))[0], "g": e["goes"], "c": len(self.order.get(n, []))}
            more = {"i": names.get(n, ("", ""))[1], "f": n in self.full, "o": e["from"] == n, "y": e["by"] == "you", "m": n in self.marks and self.marks[n].goes, "ok": e["mark"], "q": self.doubt(n),
                    "s": 0 if e["by"] != "rouh" or e["from"] != n else 2 if thing.sure < 80 else 3, "l": bool(thing and thing.lock and e["from"] == n) or n in self.tree.alone,
                    "d": e["read"] if e["by"] == "you" and e["from"] != n and e["read"] and e["read"] != e["goes"] else "", "in": inside.get(n), "h": n in hit}
            out.append({**row, **{k: v for k, v in more.items() if v}})
        return out

    def _inside(self) -> dict[int, dict[str, int]]:
        """Of a section: how many of what is in it becomes what, how many Rouh had read otherwise (`d`), and of how many it
        is not sure (`q`)."""
        if (got := getattr(self, "_in", None)) is None:
            got = self._in = {}
            for n, e in self.end.items():
                own = e["from"] == n and n not in self.locked and (e["goes"] or e["by"] == "rouh")
                other = e["by"] == "you" and e["from"] != n and e["read"] and e["read"] != e["goes"]
                if not own and not other:
                    continue
                keys, up = [(e["goes"] or "?") if own else "d", *(["q"] if self.doubt(n) else [])], self.tree.up.get(n, -1)
                while up in self.end:
                    at = got.setdefault(up, {})
                    for key in keys:
                        at[key] = at.get(key, 0) + 1
                    up = self.tree.up.get(up, -1)
        return got

    def together(self, some: list[int]) -> list[int]:
        """Without the most of many locked ones in one place: one line says how many they are."""
        left, out = {}, []
        for n in some:
            if n in self.locked:
                left.setdefault(self.tree.up[n], []).append(n)
        gone = {n for ns in left.values() if len(ns) > TOGETHER for n in ns[1:]}
        for ns in left.values():
            if len(ns) > TOGETHER:
                self.locked[ns[0]] = sum(self.locked[n] for n in ns)
        out = [n for n in some if n not in gone]
        return out

    def path(self, n: int) -> list[int]:
        out, up = [], self.tree.up.get(n, -1)
        while up in self.end and len(out) < 60:
            out.append(up)
            up = self.tree.up.get(up, -1)
        return out[::-1]


# ---- what the page asks for ----

def first(who) -> dict:
    """What the page begins with, in one answer: the uploads, and the tree of the newest."""
    out = ni.state(who)
    out["understands"] = True
    if out["imports"] and out["imports"][0]["state"] == "ready":
        out["tree"] = tree(who, out["imports"][0]["uid"])
    return out


def _read_of(imp, who) -> dict:
    nr.resume(imp, who)
    last = imp.reads.order_by("-id").first()
    if last is None:
        return {"state": "none"}
    return {"state": last.state, "step": last.step, "done": last.done, "total": last.total, "error": last.error, "read": last.counts.get("read", 0), "swept": last.counts.get("swept", 0)}


def _all(imp) -> _All:
    if not imp.arranged:
        arrange(imp)
    return _All(imp)


def _sums(a: _All) -> dict:
    top = [n for n in a.order.get(-1, []) if n not in a.locked]
    return {"pages": a.tree.pages(a.tree.kind), "top": len(top), "marks": len(a.marks), "settled": sum(a.end[n]["mark"] for n in top), "unsure": sum(a.doubt(n) for n in a.end), "locked": len(a.mine)}


def tree(who, uid, under: int = -1) -> dict:
    """The tree: all of it where it is not too big for one answer, else what stands at the top, or right in one page."""
    imp = nr._ready(who, uid)
    read = _read_of(imp, who)
    if read["state"] != "done" and not imp.things.exists():
        return {"read": read, "may": nr.may(who), "pages": imp.items.filter(apart=False, kind__in=("page", "row")).count(), "locked": imp.items.filter(apart=True, kind__in=ni.PAGE_KINDS).count(), "nodes": []}
    return {**(kinds.told() if under < 0 else {}), "read": {**read, "state": "done"}, **_tree(imp, under)}


def _tree(imp, under: int = -1, a: _All | None = None) -> dict:
    a = a or _all(imp)
    whole = len(a.end) <= WHOLE
    some = [n for n, deep in a.walk(under) if whole or deep == 0]
    return {"nodes": a.rows(a.together(some)), "whole": whole, "sums": _sums(a)}


def look(who, uid, words: str = "", unsure: bool = False) -> dict:
    """The same tree with only what was asked for, and what it stands in: by a part of a name, or what Rouh is not sure of."""
    a = _all(nr._ready(who, uid))
    words = " ".join(str(words or "").split()).casefold()[:100]
    if unsure:
        hit = [n for n, _ in a.walk() if n in a.end and a.doubt(n)]
    elif len(words) < 2:
        hit = []
    else:
        names = a.tree.titles(a.tree.kind)
        hit = [n for n, _ in a.walk() if words in names.get(n, "").casefold()]
    now = set(hit if unsure else hit[:FOUND])
    keep = now | {x for n in now for x in a.path(n)}
    return {"nodes": a.rows([n for n, _ in a.walk() if n in keep], now), "found": len(hit), "more": len(now) < len(hit)}


def preview(who, uid) -> dict:
    """The same decisions, Rouh's way: what would be apps, tasks, pages and the rest, each with where it comes from."""
    a = _all(nr._ready(who, uid))
    groups: dict[str, list] = {k: [] for k in ("", *kinds.DESTS)}
    for n, e in a.units():
        if n not in a.locked:
            groups[e["goes"]].append(n)
    counts: dict[int, int] = {}
    for n, e in a.end.items():
        if n not in a.locked and a.tree.kind[n] in ("page", "row"):
            counts[e["from"]] = counts.get(e["from"], 0) + 1
    shown = {k: some[:400] for k, some in groups.items()}
    paths = {n: a.path(n) for some in shown.values() for n in some}
    names = a.titles({*paths, *(x for p in paths.values() for x in p)})
    rows = {r["n"]: r for r in a.rows(list(paths))}
    return {"groups": [{"goes": k, "total": len(groups[k]), "unsure": sum(a.doubt(n) for n in groups[k]), "pages": sum(counts.get(n, 0) for n in groups[k]),
                        "units": [{**rows[n], "path": [names.get(x, ("", ""))[0] for x in paths[n]], "pages": counts.get(n, 0)} for n in some]} for k, some in shown.items() if some],
            "locked": len(a.mine), "holders": sum(not e["goes"] and not e["by"] and a.tree.kind.get(n) in ("page", "row") for n, e in a.end.items()), "sums": _sums(a)}


def why(who, uid, n: int) -> dict:
    """What one page is, why it becomes what it does, and what its owner wrote of it."""
    imp = nr._ready(who, uid)
    a = _all(imp)
    return _why(imp, a, n)


def _why(imp, a: _All, n: int) -> dict:
    if n not in a.end or n in a.locked:
        raise ni.Gone("That page is not in this list any more.")
    e, mark = a.end[n], a.marks.get(n)
    thing = a.things.get(e["thing"])
    said = nr._said(imp, a.tree.key, thing) if thing else {}
    names = a.titles([*a.path(n), n])
    from_ = e["from"]
    parts = [] if thing else [x for x, _ in a.walk(n) if a.end[x]["read"] is not None and x not in a.locked]
    called = a.titles(parts[:5])
    out = {"n": n, "title": names[n][0], "icon": names[n][1], "path": [{"n": x, "t": names[x][0]} for x in a.path(n)], "is": kinds.KINDS[thing.kind].name if thing else "", "why": said.get("why", ""), "evidence": said.get("evidence", []),
           "from": from_ if from_ != n else None, "from_t": names.get(from_, ("", ""))[0] if from_ != n else "", "ask": said.get("ask") if a.doubt(n) else None, "row": a.rows([n])[0], "whole": bool(thing) and e["read"] is not None,
           "parts": [[called[x][0], kinds.KINDS[a.things[a.end[x]["thing"]].kind].name] for x in parts[:5]], "parts_more": max(0, len(parts) - 5), "near": sum(a.tree.kind.get(x) in ("page", "row") for x in a.order.get(n, [])),
           "lock": (said.get("lock") or "It reads like something only you should see.") if thing and thing.lock else WHY_ALONE.get(a.tree.alone.get(n, ""), ""), "under": a.tree.pages(x for x in a.tree.under(n) if x != n),
           "note": store.unshut(a.tree.key, f"{imp.uid} note {n}", store.unb64(mark.note)).decode() if mark and mark.note else ""}
    return out


def page(who, uid, n: int) -> dict:
    """One open page: where it stands, what it becomes and why, and its words."""
    imp = nr._ready(who, uid)
    a = _all(imp)
    out = _why(imp, a, n)
    all_ = np.Titles(imp, a.tree.kept)
    r = all_.rows[n]
    out["kids"] = a.rows(a.together(a.order.get(n, [])[:100]))
    out["kids_more"] = max(0, len(a.order.get(n, [])) - 100)
    if r.kind == "database":
        out["table"] = all_.table(n)
        out["more"] = len(out["table"]) > np.ROWS
    elif r.kind in ("page", "row"):
        text = all_.text(n)
        out["more"] = len(text) > np.TEXT
        out["text"] = all_.linked(r, text[:np.TEXT], lambda pic, words, to: f"![{words}](pic:{to})" if pic else f"[{words}](page:{to})")
    return out


# ---- its owner's word ----

def decide(who, uid, n: int, goes, note=None, exceptions: bool = False) -> dict:
    """What a page becomes, with everything in it: `inside` leaves it as it was read, "" takes their word back, or keeps only
    what they wrote. What they had said of pages inside is not touched. `exceptions`: what Rouh read otherwise inside stays that way."""
    from django.db import transaction

    from .models import NotionFix, NotionImport, NotionMark

    if goes not in ("", INSIDE, *kinds.DESTS):
        raise ValueError("There is no such choice.")
    if note is not None and not isinstance(note, str):
        raise ValueError("Write it in words.")
    imp = nr._ready(who, uid)
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        a = _all(imp)
        if n not in a.end or n in a.locked:
            raise ni.Gone("That page is not in this list any more.")
        own, before = {n: goes}, {}
        if exceptions:
            own.update({x: kinds.GOES[a.things[a.end[x]["thing"]].kind] for x in a.tree.under(n) if x != n and x not in a.marks and a.end[x]["read"] and a.end[x]["read"] != goes})
        for x, to in own.items():
            old = a.marks.get(x)
            before[str(x)] = [old.goes, old.note] if old else None
            words = (old.note if old else "") if note is None or x != n else store.b64(store.shut(a.tree.key, f"{imp.uid} note {n}", note.strip()[:NOTE].encode())) if note.strip() else ""
            if to or words:
                NotionMark.objects.update_or_create(made_from=imp, n=x, defaults={"goes": to, "note": words, "made_at": time.time()})
            elif old:
                old.delete()
        fix = NotionFix.objects.create(made_from=imp, before={"marks": before}, made_at=time.time())
        imp.fixes.filter(pk__in=list(imp.fixes.order_by("-id").values_list("id", flat=True)[20:60])).delete()
    return {**_tree(imp), "fix": fix.pk}


def undo(who, uid, number: int) -> dict:
    """The last of these taken back."""
    from django.db import transaction

    from .models import NotionImport, NotionMark

    imp = nr._ready(who, uid)
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        fix = imp.fixes.order_by("-id").first()
        if fix is None or fix.pk != number:
            raise ni.Clash("Something else was changed since, so this one cannot be undone by itself.")
        for x, old in (fix.before.get("marks") or {}).items():
            if old is None:
                imp.marks.filter(n=int(x)).delete()
            else:
                NotionMark.objects.update_or_create(made_from=imp, n=int(x), defaults={"goes": old[0], "note": old[1], "made_at": time.time()})
        fix.delete()
    return _tree(imp)


__all__ = ["INSIDE", "arrange", "decide", "first", "look", "page", "preview", "tree", "undo", "why"]
