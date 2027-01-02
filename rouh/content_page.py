"""One kind of page: which one an item opens on, a page begun empty, and the documents that became pages.

‹owner›, 2 January 2027: an item opens on its main page, with its other pages, files, links, chats and subitems
around it; there is one type of page, and its format is never shown or asked about. So, while Content is on
(`rouh/content.py`):

- **The page that opens first** (`main_of`) is the one ‹he› chose (`main_page` in the item's meta), else its
  `index.html`, else its only page. An item that waits for ‹his› answer, a goal and an item with no page open on
  what is inside them instead.
- **A new page** (`blank`) is this module's own look: midnight, readable in light and on paper, its style in its
  own head, so that it asks nothing of any other file.
- **A document written as Markdown is a page** (`document`). It is listed as one, and the first time it is opened
  the page is written beside it, `notes.html` for `notes.md`, by the address it will always have. The `.md`
  is never changed: it is the original. While nobody has typed on the page, it follows the `.md` when a job
  rewrites it; once somebody has, the two are put together where they do not meet, and where they do, what was
  typed stays (`follow`).
- **Rouh's own working notes** (`is_notes`) - instructions, a job's notes beside the page it built, a design's
  papers - are not among the pages. They are one closed line at the end.

Nothing here deletes anything. `manage.py content_documents` counts the pages made from documents and, with
`--undo`, takes away those nobody has typed on.
"""
from __future__ import annotations

import hashlib
import html
import logging
import os
import re
import threading
import time
from pathlib import Path

from . import docview, pages

log = logging.getLogger("rouh.content_page")

#: In an item's meta: the page that opens first, by file name, and the notes ‹he› made a page of.
MAIN, SHOWN = "main_page", "pages_shown"
#: In a page made from a document: which one, and what it read then.
FROM = "rouh-from"
_FROM = re.compile(rf'<meta name="{FROM}" content="([^"]*)#([0-9a-f]{{16}})#([0-9a-f]{{16}})">')
#: What is inside an item, as the address names it: `?doc=contents`.
CONTENTS = "contents"

#: Files that are never ‹his› to read: what Rouh and its jobs are told, and keep for themselves.
_NOTES = frozenset("""agents.md claude.md readme.md step.md goal.md brief.md before.md journeys.md ia.md states.md
loop-log.md handoff.md taste.md critic.md todo.md notes.md plan.md skill.md""".split())
#: Of those, the names a person gives their own writing too. Alone in an item, one of them is its page: on another
#: person's Rouh `notes.md` may be all they wrote there.
_THEIRS = ("notes.md", "readme.md", "plan.md", "todo.md", "brief.md")
#: A job's notes, as it is told to name them: `61-01.what-the-tests-found.md`.
_NUMBERED = re.compile(r"^\d+-\d+(?:-\d+)*\.")
_lock = threading.Lock()

STYLE = """
:root{color-scheme:dark light;--bg:#081135;--panel:#0f1945;--line:#27336c;--text:#eef1fb;--dim:#b3bcdf;--accent:#a8c4ff}
@media (prefers-color-scheme:light){:root{--bg:#fff;--panel:#eef1fb;--line:#ccd4f0;--text:#0a1238;--dim:#454f7d;--accent:#2c43b8}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:17px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;overflow-wrap:break-word}
main{max-width:760px;min-height:70vh;margin:0 auto;padding:28px 20px 45vh}
h1,h2,h3,h4{line-height:1.2;letter-spacing:-.015em;text-wrap:balance}
h1{font-size:clamp(30px,6vw,40px);margin:8px 0 18px}
h1:empty{min-height:1.2em}p:empty{min-height:1.65em}
h2{font-size:25px;margin:40px 0 10px}
h3{font-size:20px;margin:30px 0 8px}
h4{font-size:17px;margin:24px 0 6px}
p,ul,ol,blockquote,pre,.dtable{margin:0 0 15px}
ul,ol{padding-left:26px}
li{margin:5px 0}
li>ul,li>ol,li>p{margin:5px 0}
a{color:var(--accent);text-underline-offset:3px}
blockquote{padding:2px 0 2px 18px;box-shadow:inset 3px 0 var(--line);color:var(--dim)}
blockquote>:last-child{margin-bottom:0}
code{font:.9em/1.5 ui-monospace,Menlo,Consolas,monospace;background:var(--panel);padding:2px 6px;border-radius:6px}
pre{background:var(--panel);padding:16px 18px;border-radius:14px;overflow-x:auto}
pre code{background:none;padding:0}
hr{border:0;height:1px;background:var(--line);margin:32px 0}
.dtable{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{padding:10px 14px 10px 0;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
img,video{max-width:100%;height:auto;border-radius:12px}
iframe.dhtml{width:100%;border:0;border-radius:12px}
.dwhere,.dhint,.dnote{color:var(--dim)}
.dstat{display:flex;flex-direction:column;margin:0 0 15px}
.dvalue{font-size:30px;font-weight:700;line-height:1.2}
@media screen{:root.in-rouh{color-scheme:dark;--bg:#081135;--panel:#0f1945;--line:#27336c;--text:#eef1fb;--dim:#b3bcdf;--accent:#a8c4ff}}
@media print{:root{--bg:#fff;--panel:#eef1fb;--line:#ccd4f0;--text:#0a1238;--dim:#454f7d;--accent:#2c43b8}main{padding:0;max-width:none}}
"""


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def _whole(title: str, body: str, head: str = "") -> str:
    return (f'<!doctype html>\n<html lang="en" data-look="standard">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{html.escape(title)}</title>\n{head}<style>{STYLE}</style>\n</head>\n<body>\n<main>\n'
            f'{body}\n</main>\n</body>\n</html>\n')


def in_rouh(body: bytes) -> bytes:
    """A page in the standard look, in Rouh's own colours while it is in Rouh: day or night outside is a matter
    for a page that stands alone."""
    if b'data-look="standard"' not in body[:400]:
        return body
    from . import midnight

    own = f'<style>{midnight.face()}h1,h2,h3{{font-family:"Rouh Display",system-ui,sans-serif}}</style>'.encode()
    return body.replace(b' data-look="standard">', b' data-look="standard" class="in-rouh">', 1).replace(
        b"</head>", own + b"</head>", 1)


# --- which page opens first ------------------------------------------------------------------


def is_notes(name: str, beside: list[str], shown=()) -> bool:
    """Whether a `.md` is Rouh's working notes rather than something ‹he› reads. ``beside`` is the pages of its
    folder: a job's numbered notes are notes where the job built a page, and the page itself where it did not."""
    low = name.lower()
    if name in shown:
        return False
    if low == docview.STEP_FILE:
        return bool(beside)
    if low in _NOTES:
        return True
    stem = name[:-3]
    if f"{stem}.html" in beside or f"{stem}.src.html" in beside:
        return False  # it has become one already, or a page was built from it: `split` tells the two apart
    return bool(beside) and bool(_NUMBERED.match(name))


def split(root, folder: str, held: dict, shown=()) -> tuple[list[dict], list[str]]:
    """What an item holds that is a page, and its working notes: ([{"name", "md"}], [names]).

    A document and the page made from it are one thing, under the page's name. ``held`` is
    `objectindex._contents`'s answer for the folder."""
    out = [{"name": n, "md": ""} for n in held["pages"] if not n.lower().endswith(".src.html")]
    names = {one["name"] for one in out}
    notes = []
    for md in held["md"]:
        page = md[:-3] + ".html"
        if page in names:
            continue  # the original of a page, or what a page was built from: it opens that page
        elif is_notes(md, sorted(names), shown):
            notes.append(md)
        else:
            out.append({"name": page, "md": md})
    theirs = {n[:-3] + ".html" for n in held["md"] if n.lower() in _THEIRS}
    if names <= theirs and not any(one["md"] for one in out):
        mine = sorted((n for n in notes if n.lower() in _THEIRS), key=lambda n: _THEIRS.index(n.lower()))
        out += [{"name": n[:-3] + ".html", "md": n} for n in mine]
        notes = [n for n in notes if n not in mine]
    return out, notes


def _document(path: Path) -> str:
    """A document's words. One that is not UTF-8 is an old Windows or Mac file, and is read as one rather than with
    a mark for every letter that is not English: the page made from it is what people read from then on."""
    raw = path.read_bytes()
    for kind in ("utf-8-sig", "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252"):
        try:
            return raw.decode(kind).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _meta(root, folder: str) -> dict:
    from . import taskmeta

    return taskmeta.get(folder, root)


def main_of(root, folder: str, held: dict, meta: dict | None = None) -> str:
    """The page an item opens on, by file name, or "" when it has none that is plainly the one."""
    meta = _meta(root, folder) if meta is None else meta
    found, _ = split(root, folder, held, meta.get(SHOWN) or ())
    names = [one["name"] for one in found]
    if meta.get(MAIN) in names:
        return meta[MAIN]
    for name in names:
        if name.lower() == "index.html":
            return name
    return names[0] if len(names) == 1 else ""


def opens(root, rel: str, doc: str) -> str:
    """The page that is shown for an item's own address, or for one of its documents by name: its path in the
    workspace, or "" when what is asked for is what is inside it, or is no page at all."""
    from . import objectindex, objects, objecttree, sent_by_you

    rel = "/".join(part for part in str(rel or "").split("/") if part)
    parts = rel.split("/")
    if len(parts) < 2 or not any(objecttree.is_a_task(p, inside_a_task=True) for p in parts):
        return ""
    if doc:
        where, _, name = f"{rel}/{doc}".rpartition("/")
        if not name.lower().endswith(".md") or any(p in ("", ".", "..") for p in doc.split("/")):
            return ""
        page = Path(str(root)) / where / (name[:-3] + ".html")
        if page.is_file():
            made = _made_from(_text(page))
            return f"{where}/{page.name}" if made and made[0] == name else ""
        held = objectindex._contents(root, where)
        found, _ = split(root, where, held, _meta(root, where).get(SHOWN) or ())
        return next((f"{where}/{one['name']}" for one in found if one["md"] == name), "")
    meta = _meta(root, rel)
    if meta.get("goal") or meta.get("quest"):
        return ""
    store = objects.shared_store(even_when_off=True)
    row = store.by_folder("task", rel) if store is not None else None
    if row is not None and row.status == "waiting":
        return ""  # what it asks is on what is inside it, first
    if any(sent_by_you._waiting(one) for one in sent_by_you._entries(meta)):
        return ""  # and so is a reply waiting for the person to send it
    name = main_of(root, rel, objectindex._contents(root, rel), meta)
    return f"{rel}/{name}" if name else ""


#: How many of an item's other pages and subitems stand over its page; the rest are on what is inside it.
BESIDE = 14


def beside(root, path: str) -> dict:
    """What the bar over a page says of the item it is in: {"folder", "name", "head", "rows": [{"t", "u", "on"}]}; "head"
    is whether the page begins with the item's own name, which the bar then does not say again. The rows are
    its pages, the one that opens first at the front, then its subitems, and none where the page is alone."""
    from . import objectindex, objecttree

    folder, _, file = path.rpartition("/")
    if not objecttree.is_a_task(folder.rpartition("/")[2], inside_a_task=True):
        return {"folder": "", "name": "", "rows": []}
    held, meta = objectindex._contents(root, folder), _meta(root, folder)
    found, _ = split(root, folder, held, meta.get(SHOWN) or ())
    main = main_of(root, folder, held, meta)
    found.sort(key=lambda one: one["name"] != main)
    rows = [{"t": title_of(root, folder, one)[:90], "u": pages.url_for(f"{folder}/{one['name']}"),
             "on": one["name"] == file} for one in found[:BESIDE]]
    for name in held["subtasks"][:BESIDE - len(rows)]:
        where = f"{folder}/{name}"
        rows.append({"t": objectindex._step_title(root, where, _row(where))[0][:90],
                     "u": f"{pages.ROUTE}_task/{pages.url_for(where)[len(pages.ROUTE):]}/", "on": False})
    name = objectindex._step_title(root, folder, _row(folder))[0][:200]
    head = any(row["on"] and row["t"] == name[:90] for row in rows)
    # The item's name is over the line already, so its page of the same name is not called it once more.
    if rows and rows[0]["t"] == name[:90]:
        rows[0]["t"] = "Main page"
    return {"folder": folder, "name": name, "head": file == "contents" or not file or head,
            "rows": rows if len(rows) > 1 else []}


def _row(folder: str):
    from . import objects

    store = objects.shared_store(even_when_off=True)
    row = store.by_folder("task", folder) if store is not None else None
    return {"id": row.id, "title": row.title, "slug": row.slug, "folder": row.folder} if row is not None else None


def title_of(root, folder: str, one: dict) -> str:
    """What a page is called, by its own first words: its title, or the document's first heading."""
    at = Path(str(root)) / folder
    if not one["md"] or (at / one["name"]).is_file():
        return pages.title_of(at / one["name"]) or _said(one["name"])
    try:
        with open(at / one["md"], encoding="utf-8", errors="replace") as fh:
            head = fh.read(4000)
    except OSError:
        head = ""
    if one["md"].lower() == docview.STEP_FILE:
        found = re.search(r'^title:\s*"?(.+?)"?\s*$', head, re.M)
        return found.group(1) if found else docview.first_heading(head) or _said(one["name"])
    return _bare(docview.first_heading(head)) or _said(one["name"])


def opening(root, folder: str, one: dict) -> str:
    """The first words of a page under its name, for its line in the list of what is inside an item."""
    at = Path(str(root)) / folder
    made = at / one["name"]
    path = made if not one["md"] or made.is_file() else at / one["md"]
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            text = fh.read(90_000)
    except OSError:
        return ""
    if path == made:
        text = re.sub(r"(?is)<(head|style|script|nav|template)\b.*?</\1\s*>", "", text)
        text = text[m.end():] if (m := re.search(r"(?i)</h1\s*>", text)) else text
        said = (html.unescape(re.sub(r"<[^>]+>", "", p)) for p in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", text))
    else:
        text = re.sub(r"(?s)\A---\n.*?\n---\n", "", text)
        said = (_bare(p) for p in re.split(r"\n\s*\n", text) if not re.match(r"\s*(#|\||```|<|[-*_]{3,}\s*$)", p))
    found = next((w for w in (" ".join(p.split()) for p in said) if len(w) > 2), "")
    return found if len(found) <= 140 else found[:139].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"


def _bare(text: str) -> str:
    return re.sub(r"\[([^\]]*)\]\([^)]*\)|[*_`]{1,3}", lambda m: m.group(1) or "", text or "").strip()


def _said(name: str) -> str:
    """A file's name as words: `what-the-shops-said.html` is "What the shops said"."""
    words = re.sub(r"[-_]+", " ", _NUMBERED.sub("", name.rsplit(".", 1)[0])).strip()
    return words[:1].upper() + words[1:] if words else name


def notes_said(name: str) -> str:
    """What a working note is called on the screen. Its format is nobody's business."""
    return {"agents.md": "Where this stands", "claude.md": "Where this stands", "step.md": "The first version",
            "readme.md": "Read me first"}.get(name.lower()) or _said(name)


def set_main(root, folder: str, name: str) -> bool:
    """‹He› chose which of its pages opens first."""
    from . import objectindex, taskmeta

    held = objectindex._contents(root, folder)
    meta = _meta(root, folder)
    if name not in [one["name"] for one in split(root, folder, held, meta.get(SHOWN) or ())[0]]:
        return False
    return taskmeta.change(folder, lambda was: {**(was or {}), MAIN: name}, root) is not None


def show_note(root, folder: str, name: str) -> bool:
    """A working note made one of the item's pages."""
    from . import taskmeta

    if not (Path(str(root)) / folder / name).is_file() or not name.lower().endswith(".md") or "/" in name:
        return False
    return taskmeta.change(folder, lambda was: {
        **(was or {}), SHOWN: sorted({*((was or {}).get(SHOWN) or ()), name})}, root) is not None


#: Where a page that was deleted is kept, in its item's own folder, so that nothing is lost for good.
GONE = ".deleted"


def drop(root, folder: str, name: str) -> str:
    """A page deleted: it, and the document it was made from, are put aside in `GONE`. Where, for `put_back`."""
    at = Path(str(root)) / folder
    meta = _meta(root, folder)
    from . import objectindex

    one = next((o for o in split(root, folder, objectindex._contents(root, folder), meta.get(SHOWN) or ())[0]
                if o["name"] == name), None)
    if one is None:
        raise pages.Missing("That page is not here any more.")
    when = time.strftime("%Y%m%d-%H%M%S")
    aside = at / GONE / when
    n = 1
    while aside.exists():
        n += 1
        aside = at / GONE / f"{when}-{n}"
    aside.mkdir(parents=True)
    made = at / name
    md = at / (one["md"] or (name[:-5] + ".md" if made.is_file() and _made_from(_text(made)) else "") or ".none")
    with _lock:
        for path in (made, md):
            if path.is_file() and not path.is_symlink():
                os.replace(path, aside / path.name)
    _saved_soon()
    return aside.name


def aside(page: Path) -> None:
    """A page made from a document, put aside on its own: the document is what opens again."""
    to = page.parent / GONE / time.strftime("made-%Y%m%d-%H%M%S")
    to.mkdir(parents=True, exist_ok=True)
    with _lock:
        os.replace(page, to / page.name)


def put_back(root, folder: str, aside: str) -> bool:
    """What `drop` put aside, where it was. Nothing that has taken its name since is written over."""
    at = Path(str(root)) / folder
    if not re.fullmatch(r"\d{8}-\d{6}(?:-\d+)?", aside or ""):
        return False
    held = at / GONE / aside
    if not held.is_dir() or any((at / one.name).exists() for one in held.iterdir()):
        return False
    with _lock:
        for one in list(held.iterdir()):
            os.replace(one, at / one.name)
        held.rmdir()
    _saved_soon()
    return True


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def act(root, person, folder: str, do: str, item: str) -> dict:
    """One press on what is inside an item, for the folder Rouh framed. ``person`` is who is signed in, who owns
    this workspace (`objectindex_write.change`)."""
    from . import content

    parts = [p for p in folder.split("/") if p]
    if (person is None or not content.on() or len(parts) < 2 or parts[0] not in pages.TOPS
            or any(p.startswith(".") for p in parts) or "/" in item or "\\" in item or item.startswith(".")):
        return {"ok": False, "error": "That cannot be done from here."}
    folder = "/".join(parts)
    try:
        if do == "new":
            return {"ok": True, "url": pages.url_for(blank(root, folder))}
        if do == "main":
            return {"ok": True} if set_main(root, folder, item) else {"ok": False, "error": "That page is not here any more."}
        if do == "show":
            return {"ok": True} if show_note(root, folder, item) else {"ok": False, "error": "That note is not here any more."}
        if do == "drop":
            return {"ok": True, "back": drop(root, folder, item)}
        if do == "back":
            return {"ok": True} if put_back(root, folder, item) else {"ok": False, "error": "It could not be put back."}
    except pages.Missing as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": False, "error": "That cannot be done from here."}


# --- a page begun empty -----------------------------------------------------------------------


def blank(root, folder: str, title: str = "") -> str:
    """A page with nothing on it but its name, written into an item. Its path in the workspace."""
    at = Path(str(root)) / folder
    if not at.is_dir():
        raise pages.Missing(f"There is nothing filed at {folder} in the workspace.")
    body = f"<h1>{html.escape(title)}</h1>\n<p></p>"
    with _lock:
        name, n = "index.html", 1
        while (at / name).exists():
            n += 1
            name = f"page-{n}.html"
        _write(at / name, _whole(title or "Untitled", body), at)
    _saved_soon()
    return f"{folder}/{name}"


def new_item(root) -> dict:
    """New, on the Content list: an item with no status and a page with nothing on it, which opens to be written
    on and is called what is typed at its top (`named`). One begun before and never written on is opened again
    instead of another."""
    from . import objects, owning

    bare = _whole("Untitled", "<h1></h1>\n<p></p>")
    store = objects.shared_store(even_when_off=True)
    rows = store.list_tasks(limit=1_000_000) if store is not None else []  # bounded: one person's own items
    for row in rows:
        if row.title == "Untitled" and row.folder and _text(Path(str(root)) / row.folder / "index.html") == bare:
            return {"ok": True, "url": pages.url_for(f"{row.folder}/index.html")}
    made = owning.new_task("Untitled")
    if made is None or not made.folder:
        return {"ok": False, "error": "Nothing new could be made just now."}
    if made.status != "none":
        store.update_task(made.id, by="New", status="none")
    return {"ok": True, "url": pages.url_for(blank(root, made.folder)), "made": made.id}


def _write(path: Path, text: str, like: Path) -> None:
    """A new file, whole or not at all, owned by whoever owns the folder it is in."""
    was = like.stat()
    spare = path.with_name(f".{path.name}.{os.getpid()}.rouh-new")
    try:
        spare.write_text(text, encoding="utf-8", newline="")
        os.chmod(spare, 0o664 if was.st_mode & 0o020 else 0o644)
        try:
            os.chown(spare, was.st_uid, was.st_gid)
        except OSError:
            pass
        os.replace(spare, path)
    finally:
        if spare.exists():
            spare.unlink()


def _saved_soon() -> None:
    from . import saving

    saving.poke()


# --- a document that is a page -----------------------------------------------------------------


def drawn(name: str, text: str) -> str:
    """A document as a page, whole."""
    if name.lower() == docview.STEP_FILE:
        body, title = docview.step_html(text)
        title = title or docview.first_heading(text) or "Untitled"
        body = f"<h1>{html.escape(title)}</h1>\n{body}"
    else:
        body = docview.markdown_html(text, page=True)
        title = _bare(docview.first_heading(text))
        if not re.match(r"\s*<h1\b", body):
            title = _said(name) if not re.search(r"<h1\b", body) else title
            body = f"<h1>{html.escape(title)}</h1>\n{body}"
    # One block a line, so that one change to it is one line of its history.
    body = re.sub(r"(</(?:h[1-6]|p|ul|ol|blockquote|pre|div|table|li)>|<hr>)(?=<)", r"\1\n", body)
    page = _whole(title or _said(name), body, "\0")
    return page.replace("\0", f'<meta name="{FROM}" content="{html.escape(name, quote=True)}#{_sha(text)}'
                              f'#{_sha(page)}">\n')


def page_of(title: str, text: str = "", body: str = "") -> str:
    """A page from a title and its words in Markdown, or from a `body` drawn already: one that was made from no document
    here, such as a page that came from Notion."""
    return _whole(title, f"<h1>{html.escape(title)}</h1>\n{body or docview.markdown_html(text, page=True) or '<p></p>'}")


def _made_from(source: str) -> tuple[str, str, bool] | None:
    """Of a page: the document it was made from, what that read then, and whether the page is still as it was
    made. None for a page that was made from none."""
    found = _FROM.search(source[:6000])
    if not found:
        return None
    was = source.replace(found.group(0) + "\n", "\0", 1)
    return html.unescape(found.group(1)), found.group(2), _sha(was) == found.group(3)


def follow(root, path: str) -> bool:
    """Make the page at ``path`` what its document says now, if it has one: written the first time it is opened,
    and again when the `.md` has changed. True when the page is there. ``path`` is checked by the same rule as
    any page (`pages.check`) by whoever serves it; here nothing outside its own folder is read or written."""
    name = path.rsplit("/", 1)[-1]
    if not path.endswith(".html") or name.startswith(".") or ".." in path.split("/"):
        return False
    try:
        page = pages.check(root, path, path)
    except pages.Missing:
        # It may be served, and is not there yet: every other rule is asked before this one.
        page = Path(str(root)).resolve() / path
    except pages.Refused:
        return False
    md = page.with_name(name[:-5] + ".md")
    if not page.exists():
        if not md.is_file() or md.is_symlink() or md.name.lower() in _NOTES - {docview.STEP_FILE, *_THEIRS}:
            return False
        with _lock:
            if not page.exists():
                _write(page, drawn(md.name, _document(md)), md.parent)
        _saved_soon()
        return True
    if not md.is_file():
        return True
    try:
        source, text = page.read_text(encoding="utf-8"), _document(md)
    except (OSError, UnicodeDecodeError):
        return True
    made = _made_from(source)
    if made is None or made[0] != md.name or made[1] == _sha(text):
        return True
    _again(path, page, source, text, made)
    return True


def _again(path: str, page: Path, source: str, text: str, made) -> None:
    """The document moved on. Nobody typed on the page: it is drawn again. Somebody did: both, where they do not
    meet; where they do, what was typed stays and the document is in the working notes as it is."""
    from . import askai, offline_merge

    new = drawn(made[0], text)
    with askai._EDIT_LOCK:
        if page.read_text(encoding="utf-8") != source:
            return  # typed on this very moment: next time
        if made[2]:
            askai._write_source(page, new)
        else:
            was = _first(path)
            both = offline_merge.merge(was, source, new) if was else None
            if both is None or not both.ok:
                stamp = _FROM.search(new).group(0).rsplit("#", 1)[0]
                now = _FROM.search(source).group(0)
                askai._write_source(page, source.replace(now, stamp + "#" + now.rsplit("#", 1)[1], 1))
                log.warning("the document of %s changed where the page had been typed on; the page was kept", path)
                return
            askai._write_source(page, both.text)
    _saved_soon()


def _first(path: str) -> str:
    """The page as it was made, before anybody typed on it."""
    from .models import AskEdit

    for before in AskEdit.objects.filter(doc=path).order_by("-id").values_list("before", flat=True)[:60]:
        made = _made_from(before)
        if made and made[2]:
            return before
    return ""


def documents(root) -> list[dict]:
    """Every page in the workspace that was made from a document: {"page", "md", "typed"}."""
    out = []
    for top in pages.TOPS:
        for at in Path(str(root), top).rglob("*.html"):
            try:
                with open(at, encoding="utf-8") as fh:
                    if FROM not in fh.read(900):
                        continue
                made = _made_from(at.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue
            if made:
                out.append({"page": at, "md": at.with_name(made[0]), "typed": not made[2]})
    return out


# --- its name ----------------------------------------------------------------------------------


def named(root, path: str, name: str, was: str = "") -> str:
    """The name at the top of an item's main page was typed: the item is called that too, if it was called what
    the page was. The item's id, or ""."""
    from . import objectindex, owning

    folder, _, file = path.rpartition("/")
    name = " ".join(str(name or "").split())[:200]
    if not name or not folder or main_of(root, folder, objectindex._contents(root, folder)) != file:
        return ""
    ident = owning.task_at(folder)
    store = owning.store()
    row = store.get_task(ident) if store is not None and ident else None
    if row is None or " ".join(str(row.title or "").split()) not in (" ".join(was.split())[:200], "Untitled"):
        return ""
    return ident if owning.rename("task", ident, name).get("ok") else ""
