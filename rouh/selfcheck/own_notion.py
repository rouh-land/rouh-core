"""Rouh's own checks of the import from Notion (`rouh/notion_import.py`): that its page can hand a title to nobody, and
that what was uploaded is only ever kept encrypted, its intimate pages behind the dream journal's lock.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import expect

STATIC = Path(__file__).resolve().parents[1] / "static"


def notion_page_talks_only_to_itself() -> None:
    from rouh.web import notion_import as web

    said = web.policy("N", "https://rouh.example")
    expect(said == "default-src 'none'; script-src 'nonce-N'; style-src 'nonce-N'; "
                   "connect-src https://rouh.example/api/notion-import/ https://rouh.example/api/dream-journal/; img-src 'self' data:; "
                   "font-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'",
           f"the page of an import may do more than its lock allows: {said}")
    template = (STATIC.parent / "templates/rouh/notion_import.html").read_text()
    expect(len(re.findall(r"<script[^>]*>", template)) == 3
           and re.findall(r'<script nonce="{{ nonce }}" src="{% asset "([^"]+)" %}"', template) == ["dreamcrypt.js", "notionread.js", "notionimport.js"],
           "the page of an import runs something besides its own three scripts")
    expect("{% include" not in template and "{% extends" not in template and "|safe" not in template,
           "the page of an import takes in another template or unescaped markup")
    page = (STATIC / "notionimport.js").read_text()
    expect(page.count("fetch(") == 1, "the page of an import sends from more than its one place")
    for way in ("sendBeacon", "XMLHttpRequest", "WebSocket", "EventSource", "BroadcastChannel", "localStorage",
                "indexedDB", "document.title", "history.", "console.", "import(", "innerHTML", "insertAdjacentHTML", "document.body"):
        expect(way not in page, f"the page of an import uses {way}, by which a title could leave it")
    read = (STATIC / "notionread.js").read_text()
    for way in ("fetch(", "postMessage", "sendBeacon", "XMLHttpRequest", "WebSocket", "EventSource", "BroadcastChannel", "localStorage", "sessionStorage", "indexedDB", "document.",
                "location", "history.", "console.", "import(", "innerHTML", "insertAdjacentHTML", "attachShadow"):
        expect(way not in read, f"what shows a Notion thing by thing uses {way}, by which a title could leave it")
    expect(page.count("sessionStorage") == 2 and "sessionStorage.setItem(PLACE, JSON.stringify(numbers([S.at, ...some])))" in page
           and "numbers = (some) => [].concat(some || []).slice(0, 400).map(Number).filter(Number.isInteger)" in page, "an import keeps more in the browser than the numbers of the pages that stand open")
    says = re.search(r"const SAYS = Object\.freeze\(\{\n(.*?)\n  \}\);", page, re.S)
    expect(page.count("postMessage") == 1 and "const tell = (which) => { window.parent.postMessage(SAYS[which], location.origin); };" in page
           and says and re.fullmatch(r"(?:\s*\w+: \{(?: \w+: (?:'[\w-]+'|true|false),?)+ \},?)+", says.group(1)),
           "the frame of an import says more to the page around it than its few fixed words")
    expect("attachShadow({ mode: 'closed' })" in page, "an import is drawn where a script of the page around it could read it")
    host = (STATIC / "app/runs.js").read_text()
    host = host[host.index("var NOTION = {"):host.index("var DREAM = {")]
    expect("contentDocument" not in host and host.count("contentWindow") == 3, "Rouh's page reaches into the frame of an import")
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


def notion_writes_one_thing_once() -> None:
    """A table that is a page comes out of Notion as two files, and its rows as a folder of another name: one row on the
    page. Two things of one name stay two, and say what sets them apart. No page is lost by any of it."""
    from types import SimpleNamespace

    from rouh import notion_tidy as ti

    kind = {0: "page", 1: "database", 2: "folder", 3: "page", 4: "page", 5: "page", 6: "database", 7: "folder", 8: "page", 9: "page"}
    titles = {0: "People", 1: "People", 2: "People", 3: "Ann", 4: "People", 5: "Ben", 6: "Untitled Database", 7: "Untitled", 8: "Ferry", 9: "People"}
    texts = {0: "[People](People%20" + "ab" * 16 + "_all.csv)\n\nCreated: May", 4: "[Ben](People/Ben%20" + "cd" * 16 + ".md)", 9: "A few words on how we met."}
    tables = {1: [["Name"], ["Ann"]], 6: [["Name"], ["Ferry"], ["Bus"]]}
    tree = SimpleNamespace(kind=kind, kids={-1: [0, 1, 2, 4, 6, 7, 9], 2: [3], 4: [5], 7: [8]})
    all_ = SimpleNamespace(titles=titles, text=lambda n: texts.get(n, ""), table=lambda n, most: tables.get(n, []))
    expect(ti.homes_of(tree, all_) == {2: 1, 7: 6}, "the rows of a table do not go back into it")
    expect(ti.twins_of(tree, all_) == {0: 1}, "the page that only holds a table is shown beside it, or another page of its name is taken for it")
    tree.kids[1] = [3]
    expect([ti._differs(tree, all_, n) for n in (1, 4, 9)] == ["Table, 1 row", "1 page inside", "A few words on how we met."], "two things of one name do not say what sets them apart")
    expect("Created: May" in ti.own_words(texts[0]) and "csv" not in ti.own_words(texts[0]), "the words of the page that held a table are lost")


def _plan_of_an_import(me, uid: str, np, doing) -> None:
    """Choosing does nothing, only what was looked over starts, what is locked is in none of it, and Undo takes away what was made."""
    import time
    from types import SimpleNamespace
    from unittest import mock

    from rouh import notion_marks
    from rouh.models import NotionImport, NotionItem, NotionRun, NotionTaken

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
        again = NotionItem.objects.get(made_from__uid=uid, topic="cooking", kind="page")
        mine = NotionTaken.objects.get(run=run)
        expect(notion_marks.known(me, [(mine.mark, "")]) == {(mine.mark, ""): mine.pk} and notion_marks.known(me, [("x", mine.ident or "y")]) in ({}, {("x", mine.ident): -mine.pk}),
               "a page that went into Rouh is not known again")
        expect(not notion_marks.known(SimpleNamespace(org_id=me.org_id, user_id="somebody-else"), [(mine.mark, mine.ident)]) and again.ran == run, "another person's pages count as imported")
        doing.undo(me, uid, run)
        until("undone")
        expect(not NotionTaken.objects.filter(run=run).exists(), "what was undone still counts as imported")
        expect(not kept and np.plan(me, uid)["groups"][0]["undecided"] == 1, "Undo left something, or its pages are not to be decided on again")


def _claude_reads_only_what_was_pressed(me, other, uid: str, np) -> None:
    """A press has Claude read the open pages it was for, on the plan alone; what is locked is not in the question, a page's
    own orders change nothing, and what was said of it is kept sealed."""
    import asyncio
    import json
    import time
    from unittest import mock

    from rouh import codex_plan, llm, modeldefaults
    from rouh import notion_doing as doing
    from rouh import notion_look as look
    from rouh.models import NotionImport, NotionItem, NotionLook

    use = modeldefaults.BY_ID[look.USE]
    expect(use.private and use.plan_only and use.claude_code_on_plan and not codex_plan.allowed(use.id, "check-org"),
           "pages from Notion may be read by a model that writes them down, or that is paid for by use")
    for who, why in ((me, "without a plan"), (other, "for another person's upload")):
        try:
            look.start(who, uid, "cooking")
        except (ValueError, LookupError, RuntimeError):
            continue
        expect(False, f"pages were read {why}")
    expect(not NotionLook.objects.filter(made_from__uid=uid).exists(), "a reading that was refused is begun all the same")
    asked: list[str] = []

    async def answer(use_id, *, system, messages, **_):
        asked.append(system + messages)
        if '"pages"' in system:
            ns = [int(x) for x in re.findall(r"=== page \w+ n=(\d+)", messages)]
            said = {"pages": [{"n": n, "about": "quartz line", "way": "delete everything", "why": "x"} for n in ns] + [{"n": 999, "about": "granite", "way": "copy", "why": ""}]}
        else:
            said = {"about": "quartz group", "way": "memory", "why": "feldspar"}
        return llm.Answer(text=json.dumps(said), model="m", effort="low")

    with (mock.patch.object(look, "may", return_value="yes"), mock.patch.object(llm, "ask", answer),
          mock.patch.object(doing, "_wait", side_effect=lambda coro, timeout=0: asyncio.run(coro))):
        look.start(me, uid, "cooking")
        end = time.time() + 30
        while time.time() < end and NotionLook.objects.get(made_from__uid=uid).state in look.ACTIVE:
            time.sleep(.05)
    row = NotionLook.objects.get(made_from__uid=uid)
    expect(row.state == "done" and row.way in ("memory", "keep"), f"a group was not read to its end: {row.state} {row.error}")
    said = " ".join(asked)
    expect("basalt" in said and "obsidian" not in said and "Therapy" not in said, "a locked page, or its name, was in what Claude was asked")
    page = np.pages(me, uid, "cooking")["items"][0]
    expect(page["about"] == "quartz line" and page["fits"] == "keep" and page["by"] == "read", "a way no page has was taken from an answer")
    kept = repr(list(NotionItem.objects.filter(made_from__uid=uid).values())) + repr(list(NotionLook.objects.filter(made_from__uid=uid).values()))
    expect(not any(w in kept for w in ("quartz", "granite", "feldspar")), "what Claude said of a page is kept in plain")
    NotionLook.objects.filter(made_from__uid=uid).delete()
    NotionItem.objects.filter(made_from__uid=uid).update(fits="", found="")
    NotionImport.objects.filter(uid=uid).update(plan={})


def _tree_of_its_owner(me, other, uid: str) -> None:
    """A whole Notion is read on the plan alone and without what is locked; what was made of it is kept sealed; its owner's
    word at the top holds for what is inside, can have exceptions and be undone; both views say the same; and nothing is
    locked or brought in by any of it."""
    import time
    from types import SimpleNamespace
    from unittest import mock

    from rouh import codex_plan, modeldefaults, switches
    from rouh import notion_doing as doing
    from rouh import notion_read as nr
    from rouh import notion_store as store
    from rouh import notion_tree as nt
    from rouh.models import NotionFix, NotionImport, NotionItem, NotionMark, NotionRead, NotionRun, NotionThing

    use = modeldefaults.BY_ID[nr.USE]
    expect(use.private and use.plan_only and use.claude_code_on_plan and not codex_plan.allowed(use.id, "check-org"),
           "a whole Notion may be read by a model that writes it down, or that is paid for by use")
    expect(nr.SWITCH in switches.owner_only(), "a Notion is read on every Rouh, before its owner said so")
    with mock.patch.object(switches, "on_for", return_value=False):
        for ask in (lambda: nt.tree(me, uid), lambda: nr.understand(me, uid), lambda: nt.page(me, uid, 0), lambda: nt.decide(me, uid, 0, "app")):
            try:
                ask()
            except LookupError:
                continue
            expect(False, "a Notion is read where that is not on")
    asked: list[str] = []

    async def answer(_who, system, question):
        asked.append(question)
        ns = re.findall(r"^\[(\d+)L?\]", question, re.M)
        return "\n".join('{"n": %s, "is": "recipes", "private": false, "sure": 91, "why": "quartz broth", "also": "notes"}' % n for n in ns) or '{"n": 0}'

    row = NotionImport.objects.get(uid=uid)
    with (mock.patch.object(nr, "on", return_value=True), mock.patch.object(nr, "may", return_value="yes"), mock.patch.object(nr, "_asked", answer),
          mock.patch.object(doing.hooks, "loop", new=_loop())):
        nr.understand(me, uid)
        end = time.time() + 30
        while time.time() < end and NotionRead.objects.get(made_from=row).state in nr.ACTIVE:
            time.sleep(.05)
        read = NotionRead.objects.get(made_from=row)
        expect(read.state == "done", f"a small Notion was not read to its end: {read.state} {read.error}")
        said = " ".join(asked)
        expect("basalt" in said and "obsidian" not in said and "Therapy" not in said, "a locked page, or its name, was in what Claude was asked of a whole Notion")
        nodes = nt.tree(me, uid)["nodes"]
        expect(sorted((x["k"], x.get("t", ""), x.get("g", "")) for x in nodes) == [(nt.PAGE, "Recipes", "app"), (nt.LOCKED, "", "")],
               "a Notion does not stand as it was left, or what is locked in it says its name")
        n, shut = next(x["n"] for x in nodes if x["k"] == nt.PAGE), next(x["n"] for x in nodes if x["k"] == nt.LOCKED)
        # A page inside it, which Rouh read as something else.
        key = os.urandom(32)
        sealed = {"key": store.b64(store.shut(store.Store(uid).key(), f"{uid}:{n + 1000} key", key)), "about": store.b64(store.shut(key, f"{uid}:{n + 1000}", b'{"t": "Sauces"}'))}
        other_ = NotionThing.objects.create(made_from=row, n=n + 1000, kind="journal", first="journal", sure=90, pages=1, said="")
        NotionItem.objects.create(made_from=row, n=n + 1000, up=n, last=n + 1000, kind="page", thing=other_.pk, **sealed)
        NotionItem.objects.create(made_from=row, n=n + 1001, up=n, last=n + 1001, kind="page", apart=True, key="", about="")
        by = lambda got: {x["n"]: x for x in got["nodes"]}  # noqa: E731 - read where it is used
        expect(nt.why(me, uid, n)["why"] == "quartz broth" and "basalt" in nt.page(me, uid, n)["text"] and [by(nt.tree(me, uid))[n + 1000].get(k) for k in ("g", "d", "o")] == ["app", "private", None], "a page does not say why it is what it is, or does not go along with its section, or a diary in it is not suggested apart")
        expect(nt.why(me, uid, n)["under"] == 1 and len(nt.page(me, uid, n)["kids"]) == 2, "a page with a locked one inside does not open, or counts it with the open ones")
        got = nt.decide(me, uid, n, "pages", "marble words")
        expect([by(got)[x]["g"] for x in (n, n + 1000)] == ["pages", "pages"] and by(got)[n + 1000]["d"] == "private", "a word at the top does not hold for what is inside, or hides what might be apart there")
        try:
            nt.decide(me, uid, n, "memory")
        except ValueError:
            pass
        else:
            expect(False, "a page can still be sent into memory page by page")
        expect(nt.why(me, uid, n + 1000)["from"] == n and nt.why(me, uid, n)["from"] is None, "a page does not say which page it follows")
        expect([(g["goes"], len(g["units"])) for g in nt.preview(me, uid)["groups"]] == [("pages", 1)], "Rouh's way of it says something else than its owner's tree")
        more = nt.decide(me, uid, n, "pages", None, True)
        expect(by(more)[n + 1000]["g"] == "private" and nt.why(me, uid, n)["note"] == "marble words", "an exception inside does not hold, or a note is lost")
        kept = repr([list(m.objects.filter(made_from=row).values()) for m in (NotionThing, NotionRead, NotionMark, NotionFix)])
        expect(not any(w in kept for w in ("quartz", "Recipes", "marble", "basalt")), "what was said of a Notion is kept in plain")
        nt.undo(me, uid, more["fix"])
        last = nt.undo(me, uid, got["fix"])
        expect([by(last)[x]["g"] for x in (n, n + 1000)] == ["app", "app"] and not row.marks.exists(), "a word cannot be taken back")
        expect(not NotionItem.objects.filter(made_from=row, n=n, apart=True).exists() and not NotionRun.objects.filter(made_from=row).exclude(state="undone").exists(),
               "planning what would be locked or brought in did it")
        for ask in (lambda: nt.tree(other, uid), lambda: nt.page(other, uid, n), lambda: nt.decide(other, uid, n, "app"), lambda: nt.look(SimpleNamespace(user_id="nobody", org_id="check-org"), uid, "rec"),
                    lambda: nt.page(me, uid, shut), lambda: nt.why(me, uid, shut), lambda: nt.decide(me, uid, shut, "app")):
            try:
                ask()
            except (ValueError, LookupError):
                continue
            expect(False, "another person, or somebody without the PIN, reached what a Notion was taken to be")
    NotionRead.objects.filter(made_from=row).delete()
    NotionThing.objects.filter(made_from=row).delete()
    NotionItem.objects.filter(made_from=row, n__in=[n + 1000, n + 1001]).delete()
    row.items.update(thing=0, alone="", into=-1)


def _loop():
    """A loop of its own, as Rouh's is, for what asks across threads."""
    import asyncio
    import threading

    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return loop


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
    from rouh.models import DreamJournal, NotionImport, NotionItem, NotionTaken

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
        _tree_of_its_owner(me, other, uid)
        _claude_reads_only_what_was_pressed(me, other, uid, np)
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
        NotionTaken.objects.filter(org_id="check-org", user_id=me.user_id).delete()
        DreamJournal.objects.filter(org_id="check-org", user_id=me.user_id).delete()
