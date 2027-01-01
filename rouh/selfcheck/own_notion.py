"""Rouh's own checks of the import from Notion (`rouh/notion_import.py`): that its page can hand a title to nobody, and
that what was uploaded is only ever kept encrypted, its intimate pages behind the dream journal's lock.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import expect

STATIC = Path(__file__).resolve().parents[1] / "static"


def notion_page_talks_only_to_itself() -> None:
    from rouh.web import notion_import as web

    said = web.policy("N", "https://rouh.example")
    expect(said == "default-src 'none'; script-src 'nonce-N'; style-src 'nonce-N'; "
                   "connect-src https://rouh.example/api/notion-import/ https://rouh.example/api/dream-journal/; img-src 'self' data:; "
                   "form-action 'none'; base-uri 'none'; frame-ancestors 'self'",
           f"the page of an import may do more than its lock allows: {said}")
    template = (STATIC.parent / "templates/rouh/notion_import.html").read_text()
    expect(len(re.findall(r"<script[^>]*>", template)) == 2
           and re.findall(r'<script nonce="{{ nonce }}" src="{% asset "([^"]+)" %}"', template) == ["dreamcrypt.js", "notionimport.js"],
           "the page of an import runs something besides its own two scripts")
    expect("{% include" not in template and "{% extends" not in template and "|safe" not in template,
           "the page of an import takes in another template or unescaped markup")
    page = (STATIC / "notionimport.js").read_text()
    expect(page.count("fetch(") == 1, "the page of an import sends from more than its one place")
    for way in ("sendBeacon", "XMLHttpRequest", "WebSocket", "EventSource", "BroadcastChannel", "localStorage", "sessionStorage",
                "indexedDB", "document.title", "history.", "console.", "import(", "innerHTML", "insertAdjacentHTML", "document.body"):
        expect(way not in page, f"the page of an import uses {way}, by which a title could leave it")
    says = re.search(r"const SAYS = Object\.freeze\(\{\n(.*?)\n  \}\);", page, re.S)
    expect(page.count("postMessage") == 1 and "const tell = (which) => { window.parent.postMessage(SAYS[which], location.origin); };" in page
           and says and re.fullmatch(r"(?:\s*\w+: \{(?: \w+: (?:'[\w-]+'|true|false),?)+ \},?)+", says.group(1)),
           "the frame of an import says more to the page around it than its few fixed words")
    expect("attachShadow({ mode: 'closed' })" in page, "an import is drawn where a script of the page around it could read it")
    host = (STATIC / "app/runs.js").read_text()
    host = host[host.index("var NOTION = {"):host.index("var DREAM = {")]
    expect("contentDocument" not in host and host.count("contentWindow") == 2, "Rouh's page reaches into the frame of an import")
    expect("if (f.id === 'notionFrame') return;" in (STATIC / "app/address.js").read_text(), "Rouh's page listens inside the frame of an import")


def words_between_pages_keep_their_sender() -> None:
    """In Safari a strict function that gives back what it calls is gone before the call (a tail call), so a message sent
    that way says it came from the page that gets it, which then does not believe it. 1 January 2027: an import was ready
    on an iPad, and Rouh said there was no connection."""
    for path in sorted(STATIC.rglob("*.js")):
        for n, line in enumerate(path.read_text(errors="replace").split("\n"), 1):
            expect(not re.search(r"(?:=>\s*(?!\{)|\breturn\s+)[\w$.?\[\]()' ]*\b(?:parent|top|opener|contentWindow|UP|UPPER|up)\)?\.postMessage\(", line),
                   f"{path.relative_to(STATIC)}:{n} gives back a postMessage to another page: put it in braces, as a statement")


def notion_link_goes_only_to_notion() -> None:
    from rouh import notion_link

    for url in ("https://mg.mail.notion.com/c/x", "https://file.notion.com/f/t/x?signature=y", "https://www.notion.so/x"):
        expect(notion_link.may(url), "a download link of Notion's own is refused")
    for url in ("http://file.notion.com/x", "https://notion.com.example/", "https://x.notion.site/", "https://a:b@notion.com/",
                "https://notion.com:8443/", "https://127.0.0.1/", "https://core:8021/", "file:///etc/passwd", ""):
        expect(not notion_link.may(url), f"an export would be fetched from {url!r}")
        try:
            notion_link._ask(url, {})
        except notion_link.Refused as exc:
            expect(not url or url not in str(exc), "a refusal repeats the link")
            continue
        expect(False, f"a redirect to {url!r} is followed")
    text = Path(notion_link.__file__).read_text()
    expect(not re.search(r"\blog\.\w|logging|import httpx|print\(", text), "the link from Notion's email could be written in a log")


def _plan_of_an_import(me, uid: str, np, doing) -> None:
    """Choosing does nothing, only what was looked over starts, what is locked is in none of it, and Undo takes away what was made."""
    import time
    from unittest import mock

    from rouh.models import NotionImport, NotionRun

    plan = np.plan(me, uid)
    expect([(g["id"], g["pages"], g["want"]) for g in plan["groups"]] == [("cooking", 1, "")] and plan["locked"] == 1,
           f"the groups of an import are wrong: {[(g['id'], g['pages'], g['want']) for g in plan['groups']]}")
    page = np.read(me, uid, next(i["n"] for i in np.pages(me, uid, "cooking")["items"]))
    expect("basalt" in page["text"] and "Therapy" not in page["text"], "an open page says the name of a locked one it points at")
    for n in (-1, 10 ** 6, *(r.n for r in NotionImport.objects.get(uid=uid).items.filter(apart=True))):
        try:
            np.read(me, uid, n)
        except LookupError:
            continue
        expect(False, "a locked page is read with the lock shut")
    kept: dict = {}
    with (mock.patch.object(doing, "can", return_value={w: True for w in np.ROUH}), mock.patch.object(doing, "_memory_of", return_value={"id": 0}),
          mock.patch("rouh.synapse.datasets.me", return_value="me"), mock.patch.object(doing, "_empty_project"),
          mock.patch("rouh.synapse.ingest.store", side_effect=lambda ds, said, **_: kept.update({said["source_key"]: said}) or {"ok": True, "item": said["source_key"]}),
          mock.patch("rouh.synapse.ingest.delete", side_effect=lambda ds, item, **_: kept.pop(item) and {"ok": True})):
        np.choose(me, uid, "cooking", want="memory")
        np.choose(me, uid, "cooking", want="keep")
        doing.start(me, uid, [["cooking", "memory"]])
        expect(not NotionRun.objects.filter(made_from__uid=uid).exists() and not kept, "something was done that is not what is chosen")
        np.choose(me, uid, "cooking", want="memory")
        expect([p["makes"] for p in doing.look(me, uid)["parts"]] == [1] and not kept, "looking an import's plan over is wrong, or does something")

        def until(state: str) -> None:
            end = time.time() + 30
            while time.time() < end and NotionRun.objects.filter(made_from__uid=uid).latest("id").state != state:
                time.sleep(.05)
            expect(NotionRun.objects.filter(made_from__uid=uid).latest("id").state == state, f"a group of an import did not get to {state}")

        doing.start(me, uid, [["cooking", "memory"]])
        until("done")
        said = repr(kept)
        expect(len(kept) == 1 and "basalt" in said and "Therapy" not in said and "obsidian" not in said, "what went into memory is not the open page alone")
        run = np.plan(me, uid)["groups"][0]["runs"][0]["id"]
        doing.undo(me, uid, run)
        until("undone")
        expect(not kept and np.plan(me, uid)["groups"][0]["undecided"] == 1, "Undo left something, or its pages are not to be decided on again")


def notion_import_is_kept_sealed() -> None:
    import io
    import time
    import zipfile
    from types import SimpleNamespace
    from unittest import mock

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import bundle, notion_store, uploads
    from rouh import dream_journal as dj
    from rouh import notion_doing as doing
    from rouh import notion_import as ni
    from rouh import notion_plan as np
    from rouh.models import DreamJournal, NotionImport, NotionItem

    expect(uploads.words_in("/nowhere/Export-01234567-89ab-cdef-0123-456789abcdef.zip") == ""
           and uploads.words_in("/nowhere/x", "", "Export-01234567-89ab-cdef-0123-456789abcdef (1).zip") == ""
           and uploads.words_in("/nowhere/Export-notes.zip") is None, "an export from Notion attached to a chat is read into search")
    expect(notion_store.FOLDER in bundle.SKIP, "a backup would hold what was uploaded from Notion")
    me = SimpleNamespace(user_id="check-notion", org_id="check-org", name="Checker")
    other = SimpleNamespace(user_id="check-notion-2", org_id="check-org", name="Other")
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as z:
        z.writestr("Recipes 0123456789abcdef0123456789abcdef.md", "# Recipes\n\nbasalt soup, see [Therapy](Therapy%201123456789abcdef0123456789abcdef.md)\n")
        z.writestr("Therapy 1123456789abcdef0123456789abcdef.md", "# Therapy\n\nobsidian words\n")
    data = zipped.getvalue()
    pub = dj._b64(ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    uid = ""
    # How much room there is, is said here and not read: the throwaway container these checks run in has a disk of 1 GB
    # (`guard/bin/check-base.sh`), and an import rightly leaves 3 GB free (1 January 2027: no new version went out).
    room = mock.patch.object(ni, "_disk_free", return_value=ni.SPARE - 1)
    disk = room.start()
    try:
        try:
            ni.begin(me, "check.zip", len(data))
        except ValueError as exc:
            expect("GB free" in str(exc), f"a full disk is refused without saying so: {exc}")
        else:
            expect(False, "an import is begun on a disk that has no room for it")
        expect(not NotionImport.objects.filter(user_id=me.user_id).exists(), "an import refused for room left something behind")
        disk.return_value = 2 * ni.SPARE
        DreamJournal.objects.create(org_id=me.org_id, user_id=me.user_id, public_key=pub, proof_hash="not-a-proof", made_at=time.time())
        uid = ni.begin(me, "check.zip", len(data))["uid"]
        ni.put(me, uid, 0, data)
        ni.finish(me, uid)
        end = time.time() + 60
        while time.time() < end and NotionImport.objects.get(uid=uid).state not in ("ready", "failed"):
            time.sleep(.1)
        row = NotionImport.objects.get(uid=uid)
        expect(row.state == "ready", f"a small export was not gone through: {row.state} {row.error}")
        np.plan(me, uid)   # which puts each thing in its group, the first time
        expect([i["title"] for i in np.pages(me, uid, "cooking")["items"]] == ["Recipes"], "a page named for therapy is listed with the open ones")
        kept = repr(list(NotionItem.objects.filter(made_from=row).values())) + repr(NotionImport.objects.filter(uid=uid).values()[0])
        files = b"".join(p.read_bytes() for p in Path(notion_store.root()).rglob("*") if p.is_file())
        for word in ("Therapy", "Recipes", "basalt", "obsidian"):
            expect(word not in kept and word.encode() not in files, f"something of an upload is kept in plain: {word}")
        _plan_of_an_import(me, uid, np, doing)
        for ask in (lambda: ni.locked(me, "", uid), lambda: ni.locked(me, "wrong", uid)):
            try:
                ask()
            except dj.Locked:
                continue
            expect(False, "the locked pages were given with the lock shut")
        for ask in (lambda: np.plan(other, uid), lambda: np.pages(other, uid, "cooking"), lambda: np.read(other, uid, 0), lambda: doing.look(other, uid), lambda: ni.delete(other, uid)):
            try:
                ask()
            except (ValueError, LookupError):
                continue
            expect(False, "another person reached an upload")
        ni.delete(me, uid)
        expect(not NotionItem.objects.filter(made_from_id=row.pk).exists() and not list(Path(notion_store.root()).glob(f"**/{uid}")), "a deleted upload is still there")
    finally:
        if uid and NotionImport.objects.filter(uid=uid).exists():
            ni.delete(me, uid)
        room.stop()
        DreamJournal.objects.filter(org_id="check-org", user_id=me.user_id).delete()
