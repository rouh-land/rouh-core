"""The plan for an import from Notion (/notion): its groups, and what its owner wants done with each.

‹owner›, 1 January 2027, of the first page: "I don't have a clear action plan ... Is it going to be copied, or is it going
to be turned into an app? I want to be able to make that decision, see the groups of items, and control the actions."

**A group is what some pages are about, never what becomes of them.** By the words of their titles
(`rouh/notion_sorting.py`), and what those say nothing of by the page of Notion's top they were under. Each open thing has
its group in `topic`: a word of `TOPICS`, `in:<n>` for a page of the top, `few` for the small ones of those, `freed` for
what was taken out of the lock. Locked things are in none, and nothing here opens one.

**A choice is a word and does nothing.** For a whole group it is in the import's `plan`, for some of its pages in their
own `want`, which goes first. `keep` and `out` say where things stay and need nothing done. The others (`ROUH`) are
carried out by `rouh/notion_doing.py`, when their owner has looked them over and pressed Start, and from then a thing
says which run took it along (`ran`).

Reading a page here is its owner's: no model is asked for any of it, and no title is in the database in plain or a log.
Only `rouh/notion_look.py` asks one, when its owner presses for it, and what came of that is in `fits` and `found`.

**What is in Rouh steps aside** (`LEFT`): a run took it along, or an earlier upload did (`rouh/notion_marks.py`)."""
from __future__ import annotations

import csv
import html
import io
import posixpath
import re
import unicodedata
from urllib.parse import unquote

from django.db.models import Q

from . import notion_import as ni
from . import notion_reading as reading
from . import notion_store as store

#: What is not in Rouh: no run took it along, and no earlier upload had it (or it was changed since).
LEFT = Q(ran=0, past__lte=0)
#: What goes into Rouh, and what stays on the page.
ROUH = ("app", "copy", "task", "people", "memory")
HERE = ("keep", "out")
#: A group: its name, what Rouh suggests, and why it is one.
TOPICS = {
    "travel": ("Travel", "app", ""),
    "habits": ("Habits and routines", "app", ""),
    "training": ("Training", "app", ""),
    "cooking": ("Recipes and cooking", "app", ""),
    "watch": ("Books and films", "app", ""),
    "goals": ("Goals", "copy", ""),
    "people": ("People", "people", ""),
    "tasks": ("Tasks and projects", "task", ""),
    "meetings": ("Meetings", "memory", ""),
    "lookup": ("Things to look up", "copy", ""),
    "freed": ("Out of the lock", "keep", "You took these out of the lock."),
    "research": ("Research and old notes", "keep", ""),
    "few": ("Single pages", "keep", "Small places of your Notion, put together."),
}
#: The reason a title gave (`notion_sorting.GROUPED`), and the group it makes.
OF_WHY = {"travel": "travel", "training": "training", "habits": "habits", "cooking": "cooking", "what to read or watch": "watch", "goals": "goals",
          "people": "people", "tasks": "tasks", "meetings": "meetings", "something to look up": "lookup", "research": "research"}
#: A page of Notion's top with fewer pages than this is not a group of its own.
SMALL = 8
#: The most of a page that is shown, of a table's rows and columns, and of a picture.
TEXT, ROWS, COLUMNS, PICTURE = 200_000, 300, 30, 40 * 1024 * 1024
LINK = re.compile(r"(!?)\[((?:[^\[\]]|\[[^\[\]]{0,300}\]){0,600})\]\(\s*<?([^()\s<>]+(?:\([^()\s]*\)[^()\s<>]*)*)>?(?:\s+\"[^\"\n]*\")?\s*\)")
AWAY = "a page that is not here"


# ---- the groups ----

def _sort(imp) -> None:
    """Give every open thing that has none yet its group."""
    from .models import NotionItem

    rows = list(imp.items.filter(apart=False).order_by("n").only("id", "made_from", "n", "last", "up", "kind", "key", "about", "topic"))   # bounded: once for an upload, each thing's reason has to be opened
    key = store.Store(imp.uid).key()
    topics, top = {}, {}
    for r in rows:
        why = ni._about(imp, r, ni._open_key(imp, r, key))["w"]
        top[r.n] = top.get(r.up, r.n)
        topics[r.n] = r.topic or OF_WHY.get(why) or f"in:{top[r.n]}"
    pages = {}
    for r in rows:
        pages[topics[r.n]] = pages.get(topics[r.n], 0) + (r.kind in ni.PAGE_KINDS)
    changed = []
    for r in rows:
        if not r.topic:
            t = topics[r.n]
            r.topic = "few" if t.startswith("in:") and pages[t] < SMALL else t
            changed.append(r)
    NotionItem.objects.bulk_update(changed, ["topic"], batch_size=500)


def _suggest(topic: str) -> str:
    return TOPICS[topic][1] if topic in TOPICS else "keep"


def suggest_of(imp, topic: str) -> str:
    """What Rouh suggests for a group: by what Claude read in it, once its owner had it read, else by what it is about."""
    if (read_ := getattr(imp, "_read_ways", None)) is None:
        read_ = imp._read_ways = dict(imp.looks.filter(under=-1, state="done").exclude(way="").order_by("id").values_list("topic", "way"))   # bounded: one for each group
    return read_.get(topic) or _suggest(topic)


def want_of(imp, topic: str) -> str:
    """What the whole of a group is to become: its owner's word, else keep where Rouh has nothing better to suggest."""
    return imp.plan.get(topic) or ("keep" if suggest_of(imp, topic) == "keep" else "")


def plan(who, uid) -> dict:
    """Every group with its numbers, its choice and what has been done; and which ways there are on this Rouh."""
    from django.db.models import Count, Q

    from . import notion_doing as doing
    from . import notion_gives, notion_look

    imp = ni._ready(who, uid)
    if imp.items.filter(apart=False, topic="").exists():
        _sort(imp)
    doing.resume(imp, who)
    notion_look.resume(imp, who)
    pages = Q(kind__in=ni.PAGE_KINDS)
    sums: dict[str, dict] = {}
    begun = list(imp.runs.exclude(state="undone").order_by("-id")[:200])
    states = {run.pk: run.state for run in begun}
    imp.refresh_from_db(fields=["plan"])   # after the runs: one that ends in between is seen as going on, and the page asks again
    for row in imp.items.filter(apart=False).values("topic", "want", "ran", "fits", new=Q(past__lte=0)).annotate(
            p=Count("id", filter=pages), f=Count("id", filter=Q(kind__in=("image", "file"))), i=Count("id", filter=Q(kind="image", size__gt=2000))):
        g = sums.setdefault(row["topic"], {"pages": 0, "files": 0, "pics": 0, "ran": 0, "there": 0, "stopped": 0, "own": 0, "ready": 0, "undecided": 0, "before": 0, "seen": 0, "unread": 0, "fits": {}})
        whole = want_of(imp, row["topic"])
        g["pages"] += row["p"]
        g["files"] += row["f"]
        g["pics"] += row["i"]
        if row["ran"]:
            g["ran"] += row["p"]
            how = {"done": "there", "failed": "stopped"}.get(states.get(row["ran"], ""))
            g.update({how: g[how] + row["p"]} if how else {})
            continue
        if not row["new"]:
            g["before"] += row["p"]
            continue
        g["seen" if row["fits"] else "unread"] += row["p"]
        if row["fits"]:
            g["fits"][row["fits"]] = g["fits"].get(row["fits"], 0) + row["p"]
        want = row["want"] or whole
        g["own"] += row["p"] if row["want"] and row["want"] != whole else 0
        g["ready"] += row["p"] if want in ROUH else 0
        g["undecided"] += 0 if want else row["p"]
    runs: dict[str, list] = {}
    kept = store.Store(imp.uid)
    for run in begun:
        runs.setdefault(run.topic, []).append(doing.said(imp, run, kept))
    names = _names(imp, [t for t in sums if t not in TOPICS])
    order = [*TOPICS][:10] + ["freed"] + sorted((t for t in sums if t not in TOPICS), key=lambda t: -sums[t]["pages"]) + ["research", "few"]
    looks = notion_look.told(imp, kept, list(sums))
    groups = [{"id": t, "name": names.get(t) or TOPICS[t][0], "why": notion_gives.why_group(t, names.get(t, "")), "suggest": suggest_of(imp, t), "why_way": notion_gives.why_way(t), "want": want_of(imp, t),
               "auto": suggest_of(imp, t) == "keep" and t not in imp.plan, "chosen": t in imp.plan, "left": s["pages"] - s["ran"] - s["before"], "runs": runs.get(t, []), **looks.get(t, {}), **s}
              for t in order if (s := sums.get(t)) and (s["pages"] or s["files"])]
    return {"groups": groups, "can": doing.can(who), "reads": notion_look.may(who), "locked": imp.items.filter(pages, apart=True).count()}


def first(who) -> dict:
    """The uploads, and the plan of the newest with them: what the page begins with, in one answer."""
    out = ni.state(who)
    if out["imports"] and out["imports"][0]["state"] == "ready":
        out["plan"] = plan(who, out["imports"][0]["uid"])
    return out


def _names(imp, topics: list[str]) -> dict[str, str]:
    key = store.Store(imp.uid).key()
    at = {int(t[3:]): t for t in topics}
    return {at[r.n]: ni._about(imp, r, ni._open_key(imp, r, key))["t"] for r in imp.items.filter(apart=False, n__in=list(at))}   # bounded: one for each group


def name_of(imp, topic: str) -> str:
    return TOPICS[topic][0] if topic in TOPICS else _names(imp, [topic]).get(topic, "Pages")


def choose(who, uid, topic: str = "", ns=None, want: str = "") -> dict:
    """What a whole group is to become, or some things of it with all inside them. "" takes the choice back."""
    from django.db import transaction
    from django.db.models import Q

    if want and want not in ROUH + HERE:
        raise ValueError("There is no such choice.")
    if want in ROUH:
        from . import notion_doing as doing

        if not doing.can(who)[want]:
            raise ni.Clash("That does not work on this Rouh just now.")
    imp = ni._ready(who, uid)
    with transaction.atomic():
        from .models import NotionImport

        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        if ns is None:
            if not imp.items.filter(topic=topic, apart=False).exists():
                raise ni.Gone("That group is not here any more.")
            imp.plan = {k: v for k, v in imp.plan.items() if k != topic} | ({topic: want} if want else {})
            imp.save(update_fields=["plan"])
            if imp.items.filter(~LEFT, topic=topic).exists():   # asked of what was left behind, which had its own choice
                imp.items.filter(LEFT, topic=topic).update(want="")
        else:
            if not isinstance(ns, list) or not 0 < len(ns) <= 1000 or not all(type(n) is int for n in ns):
                raise ValueError("Tick at most 1,000 pages at once.")
            rows = list(imp.items.filter(LEFT, n__in=ns, apart=False).values_list("n", "last", "topic")[:1000])
            if not rows:
                raise ni.Gone("Those pages are not in this list any more.")
            for at in range(0, len(rows), 100):
                which = Q()
                for n, last, of in rows[at:at + 100]:
                    which |= Q(n__gte=n, n__lte=last, topic=of)
                imp.items.filter(which, LEFT, apart=False).update(want=want)
    return plan(who, uid)


# ---- its pages ----

def pages(who, uid, topic: str, under=-1, after=-1, taken: str = "") -> dict:
    """The open things of a group, a page of them: the first ones, or what is inside one. What is in Rouh is a list of
    its own (`taken` "1"), so that the rest is what is left; what a run has in hand is a third ("half")."""
    from django.db.models import Exists, OuterRef

    from . import notion_doing as doing

    imp = ni._ready(who, uid)
    over = list(imp.runs.filter(state="done").values_list("id", flat=True)[:5000]) if taken else []
    side = Q(past__gt=0) | Q(ran__in=over) if taken == "1" else Q(ran__gt=0) & ~Q(ran__in=over) if taken == "half" else LEFT
    rows = imp.items.filter(side, apart=False, topic=topic).exclude(kind="table")
    if under >= 0:
        rows = rows.filter(up=under)
    else:
        rows = rows.filter(Q(up=-1) | ~Exists(ni._others(imp).filter(side, n=OuterRef("up"), apart=False, topic=topic)))
    got = ni._listed(imp, rows, after, where=under < 0, side=side)
    kept = store.Store(imp.uid)
    some = Titles(imp, kept, imp.items.filter(n__in=[r["n"] for r in got["items"]], apart=False))
    told = doing.went(imp, who, list(some.rows.values()), kept) if taken else told_of(imp, who, topic, some)
    for r in got["items"]:
        r.update(told.get(r["n"], {}))
    return got


def told_of(imp, who, topic: str, some: "Titles", over: dict | None = None) -> dict[int, dict]:
    """Of each of these pages that is not in Rouh: which way it goes or could, what that makes of it, and why. By its
    owner's choice, by what Claude read, or by the titles, and which of the three it is."""
    from . import notion_doing as doing
    from . import notion_gives as gives
    from . import notion_look

    rows = list(some.rows.values())
    inside = set(imp.items.filter(up__in=list(some.rows), apart=False).exclude(kind="table").values_list("up", flat=True))   # bounded: of one page of a list
    can, whole, name = doing.can(who), want_of(imp, topic), name_of(imp, topic)
    says, over = gives.Gives(imp, some, who, inside), over if over is not None else gives.above(imp, rows, some.key)
    out = {}
    for r in rows:
        read_ = notion_look.of(imp, r, some.keys[r.n])
        own = r.want or (whole if topic in imp.plan else "")
        fits = fitting(imp, topic, r.fits)
        way = own or fits or suggest_of(imp, topic)
        way = way if way in HERE or can.get(way) else "copy" if can["copy"] else "keep"
        made = says.of(r, way, name)
        out[r.n] = {"want": r.want or whole, "way": way, "by": "you" if own else "read" if fits else "title", "fits": fits, "gives": made["what"], "none": made["none"],
                    "about": read_.get("s", ""), "private": bool(read_.get("p")), "cut": bool(read_.get("cut")), "read": bool(r.fits), "changed": r.past < 0,
                    "why_fits": read_.get("y", ""), "why_here": gives.why_page(topic, some.titles[r.n], over.get(r.n, []))}
    return out


def fitting(imp, topic: str, fits: str) -> str:
    """The way one page fits by its words: a page worth having goes into the app, where its group becomes one."""
    return "app" if fits == "copy" and suggest_of(imp, topic) == "app" else fits


def take(who, uid, topic: str) -> dict:
    """Choose what Claude's reading suggests: for the group where all of it was read, and for each page that fits
    better another way. What its owner chose for a page alone stays."""
    from django.db import transaction

    from . import notion_doing as doing
    from .models import NotionImport

    imp, can = ni._ready(who, uid), doing.can(who)
    with transaction.atomic():
        imp = NotionImport.objects.select_for_update().get(pk=imp.pk)
        rows = imp.items.filter(LEFT, apart=False, topic=topic, want="")
        whole = imp.looks.filter(topic=topic, under=-1, state="done").exclude(way="").exists()
        way = suggest_of(imp, topic)
        if whole and (way in HERE or can.get(way)):
            imp.plan = {**imp.plan, topic: way}
            imp.save(update_fields=["plan"])
        now = want_of(imp, topic)
        for fits in [w for w in dict.fromkeys(rows.exclude(fits="").values_list("fits", flat=True).distinct()) if w in HERE or can.get(w)]:
            if fitting(imp, topic, fits) == now:
                continue
            ns = list(rows.filter(fits=fits).values_list("n", flat=True)[:200_000])
            for at in range(0, len(ns), 1000):
                imp.items.filter(LEFT, Q(n__in=ns[at:at + 1000]) | Q(up__in=ns[at:at + 1000], kind__in=("image", "file")), apart=False, topic=topic, want="").update(want=fitting(imp, topic, fits))
    return plan(who, uid)


def put_back(who, uid, ns) -> dict:
    """Pages an earlier upload put into Rouh are with the rest again, to go in once more."""
    from . import notion_marks

    imp = ni._ready(who, uid)
    if not isinstance(ns, list) or not 0 < len(ns) <= 1000 or not all(type(n) is int for n in ns):
        raise ValueError("Tick at most 1,000 pages at once.")
    which = Q()
    for n, last in imp.items.filter(n__in=ns, apart=False).values_list("n", "last")[:1000]:
        which |= Q(n__gte=n, n__lte=last)
    past = {abs(p) for p in imp.items.filter(which, apart=False).exclude(past=0).values_list("past", flat=True)[:200_000]} if which else set()
    for at in range(0, len(ids := list(past)), 1000):
        notion_marks.forget(who, pk__in=ids[at:at + 1000])
    return plan(who, uid)


class Titles:
    """Every open thing of an import by its title, to find what a page points at. What is locked is not in here, so a link
    to it finds nothing, and its name is taken out of the page with it."""

    def __init__(self, imp, kept=None, some=None):
        self.imp, self.kept = imp, kept or store.Store(imp.uid)
        self.key = self.kept.key()
        self.rows, self.titles, self.by, self.keys = {}, {}, {}, {}
        for r in (imp.items.filter(apart=False) if some is None else some).order_by("n").only("id", "made_from", "n", "last", "up", "kind", "key", "about", "size", "problem", "topic", "want", "ran", "fits", "found", "past", "mark", "ident"):   # bounded: a link names a page by its title alone, and titles are sealed
            self.keys[r.n] = ni._open_key(imp, r, self.key)
            title = ni._about(imp, r, self.keys[r.n])["t"]
            self.rows[r.n], self.titles[r.n] = r, title
            if r.kind != "table":
                self.by.setdefault(_plain(title), []).append(r.n)

    def find(self, item, link: str) -> int | None:
        name = posixpath.basename(unicodedata.normalize("NFC", unquote(link.split("#")[0].split("?")[0])))
        stem, ext = posixpath.splitext(name)
        page = ext.lower() in reading.PAGES + (".csv",)
        title = _plain(reading._titled(stem) if page else name)
        found = self.by.get(title) or []
        if not found and page and len(title) >= 40:   # Notion cuts a long name short in the file's, not in the page
            found = [n for t, ns in self.by.items() if t.startswith(title) for n in ns]
        found = [n for n in found if (self.rows[n].kind in ni.PAGE_KINDS) == page]
        # A table and the page that holds it have one name, and the link says by its ending which of them it means.
        found = [n for n in found if (self.rows[n].kind == "database") == (ext.lower() == ".csv")] or found
        near = [n for n in found if item.n < n <= item.last] or [n for n in found if self.rows[n].up == item.up]
        return near[0] if near else found[0] if len(found) == 1 else None

    def knows(self, link: str) -> bool:
        """Whether a page of this name is open, where more than one has it."""
        return _plain(reading._titled(posixpath.splitext(posixpath.basename(unicodedata.normalize("NFC", unquote(link.split("#")[0].split("?")[0]))))[0])) in self.by

    def bytes_of(self, n: int, most: int) -> bytes:
        try:
            return b"".join(ni._up_to(self.kept.item(n, self.keys[n]), most))
        except FileNotFoundError:
            return b""

    def text(self, n: int) -> str:
        """A page's words as Markdown, without its title, and with its links as they are."""
        raw = self.bytes_of(n, reading.TEXT_BYTES).decode("utf-8", "replace").lstrip("﻿").replace("\r\n", "\n").replace("\0", "")
        if re.match(r"\s*<(?:!doctype|html)", raw[:200], re.I):
            raw = re.sub(r"<(script|style|title)\b.*?</\1\s*>", "", raw, flags=re.S | re.I)
            raw = html.unescape(re.sub(r"<[^<>]*>", "", re.sub(r"<(?:br|/p|/div|/li|/h\d|/tr)\b[^<>]*>", "\n\n", raw, flags=re.I)))
        return re.sub(r"\A\s*# [^\n]*(?:\n|\Z)", "", raw).strip("\n")

    def table(self, n: int, rows: int = ROWS) -> list[list[str]]:
        """A database's table, whole if Notion gave it whole."""
        tables = [r for r in self.rows.values() if r.up == n and r.kind == "table"]
        if not tables:
            return []
        best = max(tables, key=lambda r: (self.titles[r.n].endswith(", every row"), r.size))
        text = self.bytes_of(best.n, reading.TEXT_BYTES).decode("utf-8", "replace").lstrip("﻿")
        out = []
        try:
            for line in csv.reader(io.StringIO(text)):
                out.append([c[:600] for c in line[:COLUMNS]])
                if len(out) > rows:
                    break
        except csv.Error:
            pass
        return out if out and out[0] else []

    def linked(self, item, text: str, put) -> str:
        """`text` with each link into the export as `put(picture, words, n)` says it. A link to what is locked or
        missing loses its words too: they are that page's name."""
        def one(m):
            picture, words, link = m[1], m[2], m[3]
            if re.match(r"[a-z][a-z0-9+.-]*:|#|/|\?", link, re.I):
                return m[0]
            n = self.find(item, link)
            if n is not None:
                return put(bool(picture), words, n)
            return words if picture or self.knows(link) else AWAY
        return LINK.sub(one, text)


def mark_of(make, kind: str, title: str, over: str, pieces) -> str:
    """The mark of one thing's words: its title, the title it is under, and what is on it."""
    return make("table" if kind == "database" else "page" if kind in ("page", "row") else "file", title[:400], over[:400], pieces=pieces)


def _plain(title: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", unicodedata.normalize("NFC", title)).lower().split())


def read(who, uid, n: int) -> dict:
    """One open page to be read, with its links and pictures as numbers of this import."""
    from . import notion_doing as doing
    from . import notion_look

    imp = ni._ready(who, uid)
    all_ = Titles(imp)
    r = all_.rows.get(n)
    if r is None or r.kind == "table":
        raise ni.Gone("That page is not in this list any more.")
    line, at = [], r.up
    while at in all_.rows and len(line) < 12:
        line.append((at, all_.titles[at]))
        at = all_.rows[at].up
    out = {"n": n, "title": all_.titles[n], "kind": r.kind, "where": all_.titles.get(r.up, ""), "over": [{"n": a, "title": t} for a, t in line if all_.rows[a].topic == r.topic], "ran": bool(r.ran) or r.past > 0,
           "pages": sum(1 for x in all_.rows.values() if n < x.n <= r.last and x.kind in ni.PAGE_KINDS and x.topic == r.topic), "topic": r.topic,
           "unread": sum(1 for x in all_.rows.values() if n <= x.n <= r.last and x.kind in notion_look.KINDS and x.topic == r.topic and not x.fits and not x.ran and x.past <= 0)}
    one = Titles(imp, all_.kept, imp.items.filter(n=n, apart=False))
    out.update(doing.went(imp, who, [r], all_.kept).get(n, {}) if out["ran"] else told_of(imp, who, r.topic, one, {n: line}).get(n, {}))
    if r.kind == "database":
        out["table"] = all_.table(n)
        out["more"] = len(out["table"]) > ROWS
    elif r.kind in ("page", "row"):
        text = all_.text(n)
        out["more"] = len(text) > TEXT
        out["text"] = all_.linked(r, text[:TEXT], lambda pic, words, to: f"![{words}](pic:{to})" if pic else f"[{words}](page:{to})")
    return out


def sealed(who, proof: str, uid, n: int) -> dict:
    """A locked page's words as they are kept, for the device that has just opened the lock."""
    imp = ni._opened(who, proof, uid)
    item = imp.items.filter(n=n, apart=True, kind__in=("page", "row")).first()
    if item is None:
        raise ni.Gone("That page is not behind the lock any more.")
    pieces, more = store.Store(imp.uid).pieces(n, 1)
    return {"pieces": [store.b64(p) for p in pieces], "more": more}


def picture_type(raw: bytes) -> str:
    """What a picture is by its first bytes, for those a browser only ever draws. Anything else is none."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[4:8] == b"ftyp" and raw[8:12] in (b"avif", b"heic", b"heix", b"mif1"):
        return "image/avif" if raw[8:12] == b"avif" else "image/heic"
    return ""


def pictures(who, uid, topic: str, most: int = 5) -> dict:
    """A few of a group's own pictures, spread over it."""
    imp = ni._ready(who, uid)
    ns = list(imp.items.filter(apart=False, topic=topic, kind="image", problem="", size__gt=2000, size__lte=12 * 1024 * 1024).order_by("n").values_list("n", flat=True)[:400])
    return {"ns": [ns[int(i * len(ns) / most)] for i in range(most)] if len(ns) > most else ns}


def small(raw: bytes) -> tuple[bytes, str]:
    """A picture as wide as a print: a page of them must not weigh what the pictures do."""
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.width * im.height > 60_000_000:
                raise ValueError
            im.draft("RGB", (640, 640))
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((360, 360))
            out = io.BytesIO()
            im.save(out, "WEBP", quality=76)
    except Exception:  # noqa: BLE001 - a picture of a kind this cannot draw is left out
        raise ni.Gone("This picture cannot be shown.") from None
    return out.getvalue(), "image/webp"


def picture(who, uid, n: int) -> tuple[bytes, str]:
    imp = ni._ready(who, uid)
    item = imp.items.filter(n=n, apart=False, kind="image", size__lte=PICTURE).first()
    if item is not None:
        kept = store.Store(imp.uid)
        try:
            raw = b"".join(kept.item(n, ni._open_key(imp, item, kept.key())))
        except FileNotFoundError:
            raw = b""
        if kind := picture_type(raw):
            return raw, kind
    raise ni.Gone("This picture cannot be shown.")


__all__ = ["HERE", "ROUH", "TOPICS", "Titles", "choose", "first", "name_of", "pages", "picture", "pictures", "plan", "put_back", "read", "sealed", "small", "suggest_of", "take", "want_of"]
