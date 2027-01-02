"""Notion pages become items with normal pages (`rouh/content.py`), when a group is kept as pages.

‹owner›, 2 January 2027: "Notion pages -> normal pages"; what a page says is its item's own page, and a page inside it is
a subitem with a page of its own. So of what was chosen:

- a page with nothing chosen over it is an item, in the project "From Notion", with no status;
- a page right inside that one is a subitem of it; whatever lies deeper is a page beside the subitem's own;
- a table is a page with the table on it, and its file (.csv) beside it when it is too long to read;
- pictures and files go into `files/`, beside the page they were on.

Every item made is kept in the run's `things`, which is what Undo takes away; its subitems go with it. They are made
first, all of them, so a page can link to another that comes after it.
"""
from __future__ import annotations

import contextlib
import html
import posixpath
import re
from pathlib import Path
from urllib.parse import quote

#: The most rows of a table that are drawn on its page. The whole of it is in the file beside it.
ROWS = 300
SUBS = "subs"


def where(entries: list[dict], parents_of: dict) -> list[tuple[dict, str, int]]:
    """Each thing with what it is, "item", "sub" or "page", and the row whose folder it goes into."""
    from . import notion_import as ni

    chosen = {e["row"].n for e in entries if e["row"].kind in ni.PAGE_KINDS}
    what: dict[int, tuple[str, int]] = {}
    out = []
    for e in entries:   # in the order of Notion: what is over a page comes before it
        r = e["row"]
        up, seen = r.up, 0
        while up and up not in chosen and seen < 50:   # the next one over it that was chosen too
            over = parents_of.get(up)
            up, seen = (over.up if over is not None else 0), seen + 1
        over = what.get(up)
        if r.kind not in ni.PAGE_KINDS:
            out.append((e, "file", over[1] if over else 0))
            continue
        got = ("item", r.n) if over is None else ("sub", r.n) if over[0] == "item" else ("page", over[1])
        what[r.n] = got
        out.append((e, *got))
    return out


def items_in(all_, entries: list[dict]) -> int:
    """How many items it would be, for the numbers said before Start."""
    return sum(kind == "item" for _, kind, _ in where(entries, all_.rows)) or (1 if entries else 0)


def _table(rows: list[list[str]], name: str) -> str:
    if not rows:
        return "<p></p>"
    head, rest = rows[0], rows[1:]
    cells = lambda tag, row: "".join(f"<{tag}>{html.escape(str(c))}</{tag}>" for c in row)  # noqa: E731 - used twice, here
    more = (f'<p>These are the first {ROWS:,} of {len(rest):,} rows. <a href="{html.escape(quote(name), quote=True)}" download>'
            "The whole table</a></p>\n") if len(rest) > ROWS else ""
    return (f"{more}<table><thead><tr>{cells('th', head)}</tr></thead><tbody>\n"
            + "\n".join(f"<tr>{cells('td', row)}</tr>" for row in rest[:ROWS]) + "\n</tbody></table>")


def copy(go, all_, entries: list[dict], name: str) -> None:
    from . import content_page, notion_doing as doing, owning, saving, taskrecord

    root = Path(owning._workspace())
    placed = where(entries, all_.rows)
    have = {t[0]: t for t in go.things}
    subs: dict[str, str] = go.made.setdefault(SUBS, {})
    store, project = owning.store(), doing._project() if entries else ""
    loose = any(kind == "file" and not host for _, kind, host in placed)
    steps = len(placed) * 2

    def said(n: int) -> str:
        return doing._plain_line(all_.titles[n]) or "Untitled"

    # What is made first: the items, then what is right inside them.
    if loose and "0" not in have:   # pictures and files that lie under no page: an item of their own
        made = doing._make_once(go, "0", f"{name} from Notion", project)
        go.things.append(["0", made["id"], made.get("number")])
        go.keep()
    for i, (e, kind, n) in enumerate(placed):
        if kind == "item" and e["k"] not in have:
            made = doing._make_once(go, e["k"], said(n), project)
            go.things.append([e["k"], made["id"], made.get("number")])
            go.keep(done=min(i, len(entries)) // 2)
    have = {t[0]: t for t in go.things}
    over = {}   # a subitem's item
    for i, (e, kind, n) in enumerate(placed):
        if kind != "sub":
            continue
        up = all_.rows[n].up
        while up and str(up) not in have:
            up = all_.rows[up].up if up in all_.rows else 0
        over[n] = up
        if str(n) not in subs:
            subs[str(n)] = doing._make_once(go, e["k"], said(n), have[str(up)][1], "task", set(subs.values()))["id"]
            go.keep(done=min(i, len(entries)) // 2)

    # Where each of them is now. Read from the store: a name or a number may have changed what the folder is called.
    homes: dict[int, Path] = {}
    for n in {n for _, kind, n in placed if kind != "file"} | ({0} if loose else set()):
        ident = subs.get(str(n)) or have[str(n)][1]
        row = store.get_task(ident)
        if row is None or not row.folder or not (root / row.folder).is_dir():
            raise doing._Stop("An item it was being copied into is not there any more. Undo it, and start again.")
        homes[n] = root / row.folder
    places: dict[int, tuple[int, str]] = {}
    taken: dict[tuple[int, str], set[str]] = {}
    for e, kind, n in placed:
        r = e["row"]
        if kind in ("item", "sub"):
            places[r.n] = (n, "index.html")
        elif kind == "page":
            places[r.n] = (n, doing._file(all_.titles[r.n], taken.setdefault((n, ""), {"index.html"}), ".html"))
        elif r.size <= doing.BIG:
            stem, ext = posixpath.splitext(all_.titles[r.n])
            ext = ext if re.fullmatch(r"\.[A-Za-z0-9]{1,8}", ext) else ""
            places[r.n] = (n, "files/" + doing._file(stem, taken.setdefault((n, "files"), set()), ext.lower()))

    def link(frm: int, to: tuple[int, str]) -> str:
        """From one page to another: within an item by where it lies, to another item by its number, and to what is
        inside another by its address, which Rouh still follows once the item has moved."""
        n, file = to
        if n == frm:
            return quote(file)
        mine, its = over.get(frm, frm), over.get(n, n)
        if mine == its:
            return quote(posixpath.relpath((homes[n] / file).as_posix(), homes[frm].as_posix()))
        if n == its and file == "index.html":
            return f"/task/{have[str(its)][2]}"
        return "/task/" + quote((homes[n] / file).relative_to(root).as_posix().removesuffix("/index.html"))

    for i, (e, kind, n) in enumerate(placed):
        r = e["row"]
        if r.n in places:
            at = homes[places[r.n][0]] / places[r.n][1]
            if kind == "file":
                if not at.parent.is_dir():
                    at.parent.mkdir()
                    doing._own(at.parent, root)
                at.write_bytes(all_.bytes_of(r.n, doing.BIG))
            else:
                def put(pic, words, to, host=n):
                    return f"{'!' if pic else ''}[{words}]({link(host, places[to])})" if to in places else words

                if r.kind == "database":
                    rows = all_.table(r.n, 100_000)
                    beside = at.with_name(doing._file(all_.titles[r.n], taken.setdefault((n, ""), {"index.html"}), ".csv"))
                    page = content_page.page_of(all_.titles[r.n], body=_table(rows, beside.name))
                    if len(rows) > ROWS + 1:
                        beside.write_bytes(doing._csv(rows))
                        doing._own(beside, root)
                else:
                    page = content_page.page_of(all_.titles[r.n], all_.linked(r, all_.text(r.n), put))
                at.write_text(page, encoding="utf-8")
            doing._own(at, root)
        if i % 10 == 9:
            go.beat(min(len(entries), (len(placed) + i) * len(entries) // max(steps, 1)))
    for t in go.things:
        with contextlib.suppress(taskrecord.Refused):
            taskrecord.change(t[1], status="none", by="Import from Notion", summary=f"From {name} in your Notion.")
        with contextlib.suppress(Exception):
            saving.touched(store.get_task(t[1]).folder)
