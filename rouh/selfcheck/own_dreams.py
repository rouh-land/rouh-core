"""Rouh's own checks of the dream journal's lock (`rouh/dream_journal.py`): that the page can hand a dream to
nobody, and that nothing which is not sealed is ever kept.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import expect

STATIC = Path(__file__).resolve().parents[1] / "static"


def dream_page_talks_only_to_itself() -> None:
    from rouh.web import dream_journal as web

    said = web.policy("N", "https://rouh.example/api/dream-journal/")
    expect(said == "default-src 'none'; script-src 'nonce-N'; style-src 'nonce-N'; "
                   "connect-src https://rouh.example/api/dream-journal/; img-src 'self' data:; form-action 'none'; "
                   "base-uri 'none'; frame-ancestors 'none'",
           f"the dream journal's page may do more than its lock allows: {said}")
    template = (STATIC.parent / "templates/rouh/dream_journal.html").read_text()
    scripts = re.findall(r"<script[^>]*>", template)
    expect(len(scripts) == 2 and all('nonce="{{ nonce }}"' in s for s in scripts)
           and re.findall(r'<script[^>]*src="{% asset "([^"]+)" %}"', template) == ["dreamcrypt.js", "dreamjournal.js"],
           f"the dream journal's page runs something besides its own two scripts: {scripts}")
    expect("{% include" not in template and "{% extends" not in template and "|safe" not in template,
           "the dream journal's page takes in another template or unescaped markup")
    page, lock = (STATIC / "dreamjournal.js").read_text(), (STATIC / "dreamcrypt.js").read_text()
    expect(page.count("fetch(") == 1 and "fetch(API + path" in page and "const API = '/api/dream-journal/';" in page,
           "the dream journal's page sends from more than its one place")
    for way in ("sendBeacon", "XMLHttpRequest", "WebSocket", "EventSource", "postMessage", "BroadcastChannel",
                "sessionStorage", "indexedDB", "document.title", "history.", "console.", "import("):
        expect(way not in page and way not in lock, f"the dream journal's page uses {way}, by which words could leave it")
    expect("fetch(" not in lock and "localStorage" not in lock, "the journal's lock reaches past itself")
    expect(lock.count("rouhTouchKey(") == 1 and page.count("rouhTouchKey") == 0
           and set(re.findall(r"await mac\((\{ ask: '\w+'[^}]*\})\)", lock)) == {
               "{ ask: 'state' }", "{ ask: 'make' }", "{ ask: 'open', ids: ways.map((w) => w.credential) }"},
           "the dream journal's page tells the Mac app more than which of its keys to ask Touch ID for")
    expect(len(re.findall(r"localStorage\.setItem", page)) == 1, "the page keeps things in the browser from more than one place")


def dreams_are_only_ever_kept_sealed() -> None:
    from types import SimpleNamespace

    from rouh import dream_journal as dj
    from rouh.models import Dream, DreamWay

    me, other = SimpleNamespace(org_id="check-org", user_id="901"), SimpleNamespace(org_id="check-org", user_id="902")
    b = "A" * 87
    proof = "the proof an opened journal gives"
    import hashlib
    import json
    hashed = dj._b64(hashlib.sha256(proof.encode()).digest())
    env = json.dumps({"v": 1, "salt": "c2FsdA", "iv": "aXY", "ct": "Y3Q", "rounds": 1_000_000})
    whole = {"public_key": b, "proof_hash": hashed,
             "ways": [{"kind": "passphrase", "envelope": env}, {"kind": "recovery", "envelope": env}]}

    def refused(run, kind=ValueError) -> bool:
        try:
            run()
        except kind:
            return True
        return False

    try:
        expect(refused(lambda: dj.start(me, {**whole, "ways": whole["ways"][:1]})), "a journal starts with no recovery key")
        dj.start(me, whole)
        kept = DreamWay.objects.get(journal__user_id="901", kind="passphrase").envelope
        expect("Y3Q" not in kept, "the passphrase's envelope is kept as it came, for a copy of the database to be guessed at")
        sealed = "1." + b + "." + "B" * 16 + "." + "C" * 60
        uid = "D" * 22
        for words in ("I dreamt of a train under the sea.", "", "1.a.b.c", sealed + " and a train"):
            expect(refused(lambda: dj.add(me, uid, words)), f"something that is not a sealed dream was kept: {words[:40]!r}")
        dj.add(me, uid, sealed)
        dj.add(me, uid, sealed)
        expect(Dream.objects.filter(journal__user_id="901").count() == 1, "the same dream sent twice was kept twice")
        for wrong in ("", "another proof", hashed):
            expect(refused(lambda: dj.dreams(me, wrong), dj.Locked) and refused(lambda: dj.delete(me, wrong, uid), dj.Locked)
                   and refused(lambda: dj.change(me, wrong, uid, sealed, 1), dj.Locked)
                   and refused(lambda: dj.add_way(me, wrong, {"kind": "recovery", "envelope": env}), dj.Locked)
                   and refused(lambda: dj.remove_way(me, wrong, 1), dj.Locked), "a journal that is not opened was read or changed")
        expect(refused(lambda: dj.dreams(other, proof), dj.Gone), "one person's journal answers another")
        expect([d["uid"] for d in dj.dreams(me, proof)["dreams"]] == [uid], "an opened journal does not give its dreams")
        dj.erase(me)
        expect(dj.state(me)["erase_at"] > 0, "an erase that was asked for is not said")
        dj.dreams(me, proof)
        expect(dj.state(me)["erase_at"] == 0, "opening the journal does not stop its erase")
    finally:
        from rouh.models import DreamJournal
        DreamJournal.objects.filter(org_id="check-org").delete()
