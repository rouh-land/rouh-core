"""Knowing a page from Notion again (/notion): nothing is put into Rouh twice, whichever upload it comes in.

‹owner›, 1 January 2027: "it would be nice if, out of all the content, I import something and it's marked as imported, so
I can focus on the rest of the stuff because it's going to be done in pieces."

**A page has two marks**: one of its words (its title, the title it was under, and its text), and one of the number
Notion gives it in the export. Both are made with this Rouh's own key and the person's, so nobody reads a page, or
whether two people have the same one, out of them. `NotionTaken` keeps the marks of what went into Rouh, apart from the
upload, so they are there after it is deleted; Undo takes them away again.

**An upload is compared as it is opened** (`compare`) and once more as it goes in (`notion_doing._do`). The same words, or
the same number and words, were imported before. The same number with other words was changed in Notion since, which is
said and left to its owner. What was made is looked for first: a task somebody deleted does not keep its page away."""
from __future__ import annotations

import hashlib
import hmac
import re
import time

NUMBER = re.compile(r"([0-9a-f]{32})(?:_all)?$")


def number_of(name: str) -> str:
    """Notion's number in a file's name, or ""."""
    got = NUMBER.search(name or "")
    return got[1] if got else ""


def maker(who):
    """`make(kind, *words)`: a mark for this person, a word at a time so that a page is never whole in memory."""
    from django.conf import settings

    key = hashlib.sha256(f"notion-mark\0{who.org_id}\0{who.user_id}\0{settings.SECRET_KEY}".encode()).digest()

    def make(kind: str, *names: str, pieces=()) -> str:
        h = hmac.new(key, f"{kind}\0".encode(), hashlib.sha256)
        for n in names:
            h.update(" ".join(n.split()).encode() + b"\0")
        for p in pieces:
            h.update(p)
        return h.hexdigest()[:40]
    return make


def _mine(who):
    from .models import NotionTaken

    return NotionTaken.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id))


def _stands(who, rows: list) -> set[int]:
    """Which of these still have what was made of them. One that cannot be looked for now counts as there."""
    from . import notion_doing as doing
    from . import owning

    st, gone, seen = owning.store(), set(), {}
    for t in rows:
        if t.ref not in seen:
            there = True
            if t.way in ("copy", "app", "task") and st is not None and t.ref:
                there = st.get_task(t.ref) is not None
            elif t.way == "people" and t.ref and doing.hooks.contacts is not None:
                there = doing.hooks.contacts.store.by_href(who.user_id, who.org_id, t.ref) is not None
            seen[t.ref] = there
        if not seen[t.ref]:
            gone.add(t.pk)
    if gone:
        _mine(who).filter(pk__in=gone).delete()
    return gone


def known(who, marks: list[tuple[str, str]]) -> dict[tuple[str, str], int]:
    """Of (words, number), those that went in before: the row's number, below zero where the words are others by now."""
    from django.db.models import Q

    found: dict[tuple[str, str], int] = {}
    for at in range(0, len(marks), 1000):
        some = marks[at:at + 1000]
        rows = list(_mine(who).filter(Q(mark__in=[m for m, _ in some if m]) | Q(ident__in=[i for _, i in some if i])))
        gone = _stands(who, rows)
        words = {t.mark: t.pk for t in rows if t.pk not in gone}
        numbers = {t.ident: t.pk for t in rows if t.ident and t.pk not in gone}
        for m in some:
            if m[0] and m[0] in words:
                found[m] = words[m[0]]
            elif m[1] and m[1] in numbers:
                found[m] = -numbers[m[1]]
    return found


def compare(who, items: list) -> None:
    """Say on each new item whether it went in before."""
    marks = list({(r.mark, r.ident) for r in items if r.mark or r.ident})
    if not marks or not _mine(who).exists():
        return
    got = known(who, marks)
    past = {}
    for r in items:
        r.past = past[r.n] = got.get((r.mark, r.ident), 0) if r.mark or r.ident else max(past.get(r.up, 0), 0) if r.kind in ("image", "file", "table") else 0


def keep(who, run, rows: list[tuple]) -> None:
    """Write down what a run took along: (mark, number, what was made, where it opens)."""
    from .models import NotionTaken

    now = time.time()
    _mine(who).filter(run=run.pk).delete()
    NotionTaken.objects.bulk_create([NotionTaken(org_id=str(who.org_id), user_id=str(who.user_id), mark=m, ident=i, way=run.want, ref=ref, link=link,
                                                 run=run.pk, made_at=now) for m, i, ref, link in rows if m], batch_size=500)


def forget(who, **which) -> None:
    """These did not go in after all, or may go in again: in every upload of this person they are with the rest."""
    from .models import NotionItem

    ids = list(_mine(who).filter(**which).values_list("pk", flat=True)[:200_000])
    for at in range(0, len(ids), 1000):
        some = ids[at:at + 1000]
        NotionItem.objects.filter(made_from__org_id=str(who.org_id), made_from__user_id=str(who.user_id), past__in=some + [-i for i in some]).update(past=0)
        _mine(who).filter(pk__in=some).delete()


def those(who, ids: list[int]) -> dict:
    """{number: row} of what a list says of pages that went in before."""
    return {t.pk: t for t in _mine(who).filter(pk__in=[abs(i) for i in ids if i][:1000])}


__all__ = ["compare", "forget", "keep", "known", "maker", "number_of", "those"]
