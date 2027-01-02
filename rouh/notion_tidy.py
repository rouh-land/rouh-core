"""An export put in order, once for an upload: one thing in Notion is one row, each in its place, with what it looks like
(`notion_tree.py` shows it).

‹owner›, 2 January 2027, of names that stood there twice with different icons: "This is confusing so we need to get it
closer to my Notion look still." Notion writes some things more than once, and this puts them together again:

- **A table that is a page comes as two files**: the table, and a small page that holds nothing but the link to it and the
  page's own properties. They are one: the table is shown, and that page's words stand over it (`NotionItem.twin`).
- **The rows of a table come as a folder beside it**, named after the page and not always after the table. They go into the
  table whose first column names them.
- **What is left with one name side by side is really several things**, and each says what sets it apart: how many rows or
  pages it has, or how it begins (`NotionItem.line`).

**Order and icons.** A Markdown export has neither the order of the sidebar nor the icons. What stands inside a page is put
in the order of the links in its text, the rows of a table in the order of the table, and the rest by name. An export as
HTML brings both (`notion_icons.py`).

**Notion's number for a page** is in the links to it even where an upload was opened before it was kept: it is filled in
from there, as the same mark `notion_marks.py` makes, so that a second export finds its pages again.

Nothing is deleted by any of it: every page keeps its words, and is counted."""
from __future__ import annotations

import html
import re
from urllib.parse import unquote

from . import notion_marks
from . import notion_plan as np
from . import notion_read as nr
from . import notion_reading as reading
from . import notion_store as store

#: This way of doing it. An upload arranged another way is arranged again, and keeps what its owner said of it.
WAY = 3
#: How much of what is known of a page is read for its opening words.
OPENING = 70
_LINK = re.compile(r"\]\(<?([^)>]+?\.(?:md|csv|html))\)", re.I)
_HTML_ICON = re.compile(r'class="[^"]*page-header-icon[^"]*"[^>]*>\s*<span class="icon"[^>]*>([^<]{1,16})</span>', re.S)
_NUMBERED = re.compile(r" ([0-9a-f]{32})(?:_all)?\.(?:md|csv|html)$", re.I)
_PROPERTY = re.compile(r"^[^:\n]{1,60}: ")


def arrange(imp) -> None:
    from django.db import transaction

    from .models import NotionImport, NotionItem

    with transaction.atomic():
        NotionImport.objects.select_for_update().get(pk=imp.pk)
        tree = nr._Tree(imp)
        all_ = np.Titles(imp, tree.kept)
        if _rows_home(imp, tree, all_) | _one_of_two(imp, tree, all_):
            tree = nr._Tree(imp)
        rows = {n: all_.rows[n] for n in tree.kind if n in all_.rows}
        _in_order(imp, tree, all_, rows)
        _apart_by(imp, tree, all_, rows)
        _numbers(imp, all_)
        NotionItem.objects.bulk_update(rows.values(), ["pos", "full", "icon", "line"], batch_size=500)
        imp.arranged, imp.tidy = True, WAY
        imp.save(update_fields=["arranged", "tidy"])


def _in_order(imp, tree, all_, rows) -> None:
    """Each page's place among those beside it, whether it has words, and its icon where the export has one."""
    beside = {r.up for r in all_.rows.values() if r.kind in ("image", "file")}
    for n, r in rows.items():
        r.pos, r.full = -1, bool(tree.kids.get(n)) or n in beside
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
            if not r.icon and (icon := _HTML_ICON.search(all_.bytes_of(n, 64 * 1024).decode("utf-8", "ignore"))):
                r.icon = sealed(imp, tree.key, "icon", html.unescape(icon[1]).strip())
            text = all_.text(n)
            said = [_named(x) for x in _LINK.findall(text)] if kids else []
            own = [line for line in text.split("\n") if line.strip()]
            r.full = r.full or (any(not _PROPERTY.match(line) for line in own) if r.kind == "row" else bool(own))
        at = 0
        for name in said:
            if names.get(name):
                rows[names[name].pop(0)].pos = at
                at += 1


def _named(link: str) -> str:
    """The name a link into the export gives, as names are compared: a table's whole copy has the name of the table."""
    return nr._bare(reading._titled(re.sub(r"\.(md|csv|html)$", "", unquote(link).rsplit("/", 1)[-1], flags=re.I)))


def sealed(imp, key: bytes, what: str, words: str) -> str:
    return store.b64(store.shut(key, f"{imp.uid} {what}", words.encode()))


def opened(imp, key: bytes, what: str, kept: str) -> str:
    return store.unshut(key, f"{imp.uid} {what}", store.unb64(kept)).decode() if kept else ""


# ---- what was written twice ----

def homes_of(tree, all_) -> dict[int, int]:
    """Of each folder of rows, the table they belong to: by what its first column names, or by its name where that is the
    only table that has it."""
    out: dict[int, int] = {}
    for kids in tree.kids.values():
        tables = [k for k in kids if tree.kind[k] == "database"]
        for f in [k for k in kids if tree.kind[k] == "folder"] if tables else []:
            inside, its = tree.kids.get(f, []), {}
            names = [nr._bare(all_.titles[k]) for k in inside]
            for t in tables:
                has = {nr._bare(line[0]) for line in all_.table(t, 20_000)[1:] if line}
                its[t] = sum(x in has for x in names)
            most = max(its.values())
            best = [t for t, c in its.items() if c == most] if most * 2 >= len(names) and most else []
            best = best if len(best) == 1 else [t for t in best or tables if nr._bare(all_.titles[t]) == nr._bare(all_.titles[f])]
            if len(best) != 1:
                continue
            out[f] = best[0]
    return out


def _rows_home(imp, tree, all_) -> bool:
    """The rows of a table, which came as a folder beside it, back into it."""
    from .models import NotionItem, NotionThing

    moved, things = {}, {}
    homes = homes_of(tree, all_)
    for f, home in homes.items():
        moved.update({k: home for k in tree.kids.get(f, [])} | {f: nr.NOT_SHOWN})
        if tree.thing[f] and tree.thing[home] and tree.thing[f] != tree.thing[home]:
            things[tree.thing[f]] = tree.thing[home]
        elif tree.thing[f] and not tree.thing[home]:
            NotionItem.objects.filter(made_from=imp, n=home).update(thing=tree.thing[f])
            NotionThing.objects.filter(pk=tree.thing[f], n=f).update(n=home)
    rows = list(NotionItem.objects.filter(made_from=imp, n__in=list(moved)).only("id", "n", "into"))   # bounded: the rows that go home, once for an upload
    for r in rows:
        r.into = moved[r.n]
    NotionItem.objects.bulk_update(rows, ["into"], batch_size=500)
    for was, now in things.items():
        NotionItem.objects.filter(made_from=imp, thing=was).update(thing=now)
        NotionThing.objects.filter(made_from=imp, pk=was).delete()
    return bool(rows)


def twins_of(tree, all_) -> dict[int, int]:
    """Of each page that only holds a table of its own name beside it, that table."""
    twins: dict[int, int] = {}
    for kids in tree.kids.values():
        tables: dict[str, list[int]] = {}
        for k in kids:
            if tree.kind[k] == "database":
                tables.setdefault(nr._bare(all_.titles[k]), []).append(k)
        for p in kids:
            mine = [t for t in tables.get(nr._bare(all_.titles[p]), []) if t not in twins.values()]
            if not mine or tree.kind[p] not in ("page", "row") or tree.kids.get(p):
                continue
            # It has the link to a table of this name on it, and no page inside: two such pairs of one name are told apart
            # by nothing in an export, and go together in their order.
            if any(link.lower().endswith(".csv") and _named(link) == nr._bare(all_.titles[p]) for link in _LINK.findall(all_.text(p))):
                twins[p] = mine[0]
    return twins


def _one_of_two(imp, tree, all_) -> bool:
    """The small page that only holds a table of its own name beside it is that table. What its owner said of it goes along."""
    from .models import NotionItem, NotionMark

    twins = twins_of(tree, all_)
    for p, t in twins.items():
        NotionItem.objects.filter(made_from=imp, n=p).update(into=nr.NOT_SHOWN, twin=t)
        if not NotionMark.objects.filter(made_from=imp, n=t).exists():
            NotionMark.objects.filter(made_from=imp, n=p).update(n=t)
    return bool(twins)


def own_words(text: str) -> str:
    """What is on the page of a table besides the link to it."""
    return "\n".join(line for line in text.split("\n") if not re.fullmatch(r"\s*\[[^\]]*\]\([^)]*\.csv\)\s*", line, re.I)).strip()


def _apart_by(imp, tree, all_, rows) -> None:
    """Of those with one name side by side: what sets each apart."""
    for r in rows.values():
        r.line = ""
    for kids in tree.kids.values():
        named: dict[str, list[int]] = {}
        for k in kids:
            named.setdefault(nr._bare(all_.titles[k]), []).append(k)
        for some in named.values():
            if len(some) < 2:
                continue
            seen: dict[str, int] = {}
            for k in some:
                line = _differs(tree, all_, k)
                seen[line] = seen.get(line, 0) + 1
                line += f" ({seen[line]})" if seen[line] > 1 else ""
                rows[k].line = sealed(imp, tree.key, f"line {k}", line)


def _differs(tree, all_, k: int) -> str:
    count = lambda n, one: f"{n:,} {one if n == 1 else one + 's'}"  # noqa: E731 - used twice, here
    if tree.kind[k] == "database":
        return "Table, " + count(max(len(all_.table(k, 20_000)) - 1, len(tree.kids.get(k, [])), 0), "row")
    if tree.kids.get(k):
        return count(len(tree.kids[k]), "page") + " inside"
    title = nr._bare(all_.titles[k])
    for line in all_.text(k).split("\n") if tree.kind[k] in ("page", "row") else []:
        plain = " ".join(re.sub(r"[#*_`>|]+|!?\[([^\]]*)\]\([^)]*\)|^\s*[-+]\s+(?:\[.\])?", r" \1", line).split())
        if re.search(r"\w", plain) and nr._bare(plain) != title:
            return plain[:OPENING] + ("..." if len(plain) > OPENING else "")
    return "Empty page"


def _numbers(imp, all_) -> None:
    """Notion's number of each page, as its mark, where the links to it tell it and nothing says otherwise."""
    from types import SimpleNamespace

    from .models import NotionItem

    found: dict[int, set[str]] = {}
    for r in all_.rows.values():
        if r.kind not in ("page", "row"):
            continue
        for link in _LINK.findall(all_.text(r.n)):
            got = _NUMBERED.search(unquote(link))
            if got and (n := all_.find(r, link)) is not None:
                n = n if all_.rows[n].kind != "table" else all_.rows[n].up
                found.setdefault(n, set()).add(got[1].lower())
    once: dict[str, int] = {}
    for some in found.values():
        for x in some:
            once[x] = once.get(x, 0) + 1
    make = notion_marks.maker(SimpleNamespace(org_id=imp.org_id, user_id=imp.user_id))
    new = []
    for n, some in found.items():
        number = next(iter(some))
        if len(some) == 1 and once[number] == 1 and n in all_.rows and not all_.rows[n].ident:
            all_.rows[n].ident = make("number", number)
            new.append(all_.rows[n])
    NotionItem.objects.bulk_update(new, ["ident"], batch_size=500)


__all__ = ["WAY", "arrange", "opened", "own_words", "sealed"]
