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
                   "base-uri 'none'; frame-ancestors 'self'",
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
    for way in ("sendBeacon", "XMLHttpRequest", "WebSocket", "EventSource", "BroadcastChannel",
                "sessionStorage", "indexedDB", "document.title", "history.", "console.", "import("):
        expect(way not in page and way not in lock, f"the dream journal's page uses {way}, by which words could leave it")
    says = re.search(r"const SAYS = Object\.freeze\(\{\n(.*?)\n  \}\);", page, re.S)
    expect("postMessage" not in lock and page.count("postMessage") == 1
           and "const tell = (which) => window.parent.postMessage(SAYS[which], location.origin);" in page
           and says and re.fullmatch(r"(?:\s*\w+: \{(?: \w+: (?:'[\w-]+'|true|false),?)+ \},?)+", says.group(1)),
           "the dream journal's frame says more to the page around it than its few fixed words")
    expect("attachShadow({ mode: 'closed' })" in page and "document.body" not in page,
           "the dream journal is drawn where a script of the page around it could read it")
    host = (STATIC / "app/runs.js").read_text()
    host = host[host.index("var DREAM = {"):host.index("- birthdays\n")]
    expect("contentDocument" not in host and host.count("contentWindow") == 2,
           "Rouh's page reaches into the dream journal's frame")
    expect("if (f.id === 'dreamFrame') return;" in (STATIC / "app/address.js").read_text(),
           "Rouh's page listens inside the dream journal's frame")
    expect("fetch(" not in lock and "localStorage" not in lock, "the journal's lock reaches past itself")
    expect(lock.count("rouhTouchKey(") == 1 and page.count("rouhTouchKey") == 0
           and set(re.findall(r"await mac\((\{ ask: '\w+'[^}]*\})\)", lock)) == {
               "{ ask: 'state' }", "{ ask: 'make' }", "{ ask: 'open', ids: ways.map((w) => w.credential) }"},
           "the dream journal's page tells the Mac app more than which of its keys to ask Touch ID for")
    expect(len(re.findall(r"localStorage\.setItem", page)) == 1, "the page keeps things in the browser from more than one place")


def dreams_are_only_ever_kept_sealed() -> None:
    from types import SimpleNamespace

    from rouh import bundle
    from rouh import dream_journal as dj
    from rouh.models import Dream, DreamWay

    me, other = SimpleNamespace(org_id="check-org", user_id="901"), SimpleNamespace(org_id="check-org", user_id="902")
    b = "A" * 87
    proof = "the proof an opened journal gives"
    import hashlib
    import json
    hashed = dj._b64(hashlib.sha256(proof.encode()).digest())
    env = json.dumps({"v": 1, "salt": "c2FsdA", "iv": "aXY", "ct": "Y3Q", "rounds": 1_000_000})
    right, wrong_one = "R" * 43, "W" * 43
    pin = {"kind": "passphrase", "envelope": env.replace('"v": 1', '"v": 2').replace("Y3Q", "cGlu"), "check": right, "pin": True}
    whole = {"public_key": b, "proof_hash": hashed,
             "ways": [pin, {"kind": "recovery", "envelope": env}]}

    def refused(run, kind=ValueError) -> bool:
        try:
            run()
        except kind:
            return True
        return False

    expect(dj.PIN_KEY in bundle.SKIP, "the key that holds a PIN's envelope is copied into the backups, beside it")
    try:
        expect(refused(lambda: dj.start(me, {**whole, "ways": whole["ways"][:1]})), "a journal starts with no recovery key")
        dj.start(me, whole)
        kept = DreamWay.objects.get(journal__user_id="901", kind="passphrase").envelope
        expect("cGlu" not in kept, "the passphrase's envelope is kept as it came, for a copy of the database to be guessed at")
        said = json.dumps(dj.state(me))
        expect("cGlu" not in said and '"held": true' in said, "what a PIN opens is handed out before the PIN is right")
        expect(refused(lambda: dj.start(other, {**whole, "ways": [{**pin, "check": "4827"}, whole["ways"][1]]})),
               "a PIN itself was taken where only the check worked out from it may come")
        way = DreamWay.objects.filter(journal__user_id="901", kind="passphrase")
        for n in range(1, dj.FREE + 1):
            expect(refused(lambda: dj.try_pin(me, wrong_one), dj.Wrong), "a wrong PIN opened the journal")
            expect(way.get().tries == n, "a wrong PIN is not counted")
        expect(way.get().wait_until > 0 and refused(lambda: dj.try_pin(me, right), dj.Wait),
               "a PIN can be guessed at with no end")
        expect(dj.dreams(me, proof)["dreams"] == [], "wrong tries at the PIN shut the other ways in")
        way.update(wait_until=1)
        expect("cGlu" in dj.try_pin(me, right)["envelope"] and way.get().tries == 0, "the right PIN does not open the journal")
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
