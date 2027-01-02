"""Rouh's own checks of the dream journal (`rouh/dream_journal.py`, `rouh/dream_stories.py`): that its page can hand a
dream to nobody, that nothing of a locked dream is ever kept unless it is sealed, and that no log gets a word.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import Written, expect

STATIC = Path(__file__).resolve().parents[1] / "static"


def dream_page_talks_only_to_itself() -> None:
    from rouh.web import dream_journal as web

    said = web.policy("N", "https://rouh.example/api/dream-journal/", "https://rouh.example/static/mic-worklet.js")
    expect(said == "default-src 'none'; script-src 'nonce-N' https://rouh.example/static/mic-worklet.js; style-src 'nonce-N'; "
                   "connect-src https://rouh.example/api/dream-journal/; img-src 'self' data:; font-src 'self'; form-action 'none'; "
                   "base-uri 'none'; frame-ancestors 'self'",
           f"the dream journal's page may do more than its lock allows: {said}")
    template = (STATIC.parent / "templates/rouh/dream_journal.html").read_text()
    scripts = re.findall(r"<script[^>]*>", template)
    expect(len(scripts) == 3 and all('nonce="{{ nonce }}"' in s for s in scripts)
           and re.findall(r'<script[^>]*src="{% asset "([^"]+)" %}"', template) == ["dreamcrypt.js", "dreamvoice.js", "dreamjournal.js"],
           f"the dream journal's page runs something besides its own three scripts: {scripts}")
    expect("{% include" not in template and "{% extends" not in template and "|safe" not in template,
           "the dream journal's page takes in another template or unescaped markup")
    page, lock, voice = ((STATIC / f"{n}.js").read_text() for n in ("dreamjournal", "dreamcrypt", "dreamvoice"))
    expect("fetch(" not in voice and "localStorage" not in voice and "postMessage(" not in voice.replace("node.port.postMessage('stop')", "")
           and voice.count("getUserMedia({") == 1 and "getUserMedia" not in page,
           "the dream journal's microphone sends or keeps what it hears, or is opened in more than one place")
    expect(page.count("fetch(") == 1 and "fetch(API + path" in page and "const API = '/api/dream-journal/';" in page,
           "the dream journal's page sends from more than its one place")
    for way in ("sendBeacon", "XMLHttpRequest", "WebSocket", "EventSource", "BroadcastChannel",
                "sessionStorage", "indexedDB", "document.title", "history.", "console.", "import("):
        expect(way not in page and way not in lock and way not in voice, f"the dream journal's page uses {way}, by which words could leave it")
    says = re.search(r"const SAYS = Object\.freeze\(\{\n(.*?)\n  \}\);", page, re.S)
    expect("postMessage" not in lock and page.count("postMessage") == 1
           and "const tell = (which) => { window.parent.postMessage(SAYS[which], location.origin); };" in page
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


def _refused(run, kind=ValueError) -> bool:
    try:
        run()
    except kind:
        return True
    return False


def _spare(key, public: str, secret: str) -> dict:
    """The way back in as a device makes it (`accountWay` in `dreamjournal.js`): `key`'s private half, wrapped."""
    import json
    import os

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    from rouh import dream_journal as dj
    from rouh import dream_recovery as dr

    salt, iv = os.urandom(16), os.urandom(12)
    k = HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b"rouh dream journal: account").derive(dr._unb64(secret))
    raw = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    ct = AESGCM(k).encrypt(iv, raw, f"account {public}".encode())
    return {"kind": "account", "secret": secret, "envelope": json.dumps({"v": 1, "salt": dj._b64(salt), "iv": dj._b64(iv), "ct": dj._b64(ct)})}


def the_way_back_needs_both_proofs() -> None:
    """A forgotten PIN: never by a mailed code alone, a password alone, a new password at once, or by guessing."""
    import time
    from types import SimpleNamespace
    from unittest import mock

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import bundle
    from rouh import dream_journal as dj
    from rouh import dream_recovery as dr
    from rouh.models import DreamJournal, DreamWay, Notice, User

    expect(dr.SPARE_KEY in bundle.SKIP, "the key to the spare of the locked dreams is copied into the backups")
    user = User.objects.create_user(username="check-dream-owner", password="a tangerine train 1")
    me = SimpleNamespace(org_id="check-org", user_id=str(user.pk))
    key, other = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    public = dj._b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    secret, proof, right = "S" * 42 + "A", "the proof an opened journal gives", "a tangerine train 1"
    env = '{"v":2,"salt":"c2FsdA","iv":"aXY","ct":"Y3Q","rounds":1000000}'
    pin = {"kind": "passphrase", "envelope": env, "check": "R" * 43, "pin": True}
    spare = _spare(key, public, secret)
    codes = {"c": "482913"}
    told = lambda: Notice.objects.filter(user_id=me.user_id, kind="dream-lock").count()   # noqa: E731
    with mock.patch.object(dr, "_mail_to", lambda u, o: "check@rouh.example"), mock.patch("rouh.signin.new_code", lambda: codes["c"]):
        try:
            start = lambda w: dj.start(me, {"public_key": public, "proof_hash": dj._hashed(proof), "ways": [pin, w]})   # noqa: E731
            expect(_refused(lambda: start(_spare(other, public, secret))), "a spare that does not open the journal was kept")
            start(spare)
            # An older journal's recovery key goes only for a spare seen to open it.
            j = DreamJournal.objects.get(user_id=me.user_id)
            DreamWay.objects.create(journal=j, kind="recovery", envelope=env, made_at=1)
            expect(_refused(lambda: dj.add_way(me, proof, _spare(other, public, secret))) and j.ways.filter(kind="recovery").exists(),
                   "a recovery key was taken away for a spare that opens nothing")
            dj.add_way(me, proof, spare)
            expect(not j.ways.filter(kind="recovery").exists(), "the recovery key stayed after the spare took its place")

            way = j.ways.filter(kind="account")
            for nothing in (None, {}, {"way": way.get().pk, "free": 0, "at": 0}, {"way": 0, "free": 0, "at": time.time()}):
                expect(_refused(lambda: dr.new_code(me, nothing), dj.Locked) and _refused(lambda: dr.release(me, nothing, "482913"), dj.Locked),
                       "a code was mailed or taken with nobody proven")
            expect(_refused(lambda: dr.prove(me, password="wrong"), dj.Wrong) and way.get().tries == 1, "a wrong Rouh password is not counted")
            said, kept = dr.prove(me, password=right)
            expect(said == {"opens_at": 0, "code": True}, "the right password is not believed")
            expect(_refused(lambda: dr.release(me, kept, ""), dj.Wrong) and _refused(lambda: dr.release(me, kept, "482913"), dj.Wrong),
                   "the password alone opened the journal")
            dr.new_code(me, kept)
            before = told()
            expect(dr.release(me, kept, "482 913")["secret"] == secret, "the password and the code do not open the journal")
            expect(told() == before + 1, "the lock was opened without its owner being told")
            expect(_refused(lambda: dr.release(me, kept, "482913"), dj.Wrong), "a code worked twice")

            # A password set since, as anybody in the mailbox could, is not believed for three days, and its owner hears of it.
            user.set_password("another train 2")
            user.save()
            before = told()
            said, kept = dr.prove(me, password="another train 2")
            expect(kept is None and said["opens_at"] > time.time() + dr.HOLD - 60 and told() == before + 1,
                   "a password set a moment ago is enough, or its owner is not told")
            expect(dr.prove(me, password="another train 2")[1] is None and told() == before + 1, "asking again starts or tells it anew")
            way.update(free_at=time.time() - 1)
            _, kept = dr.prove(me, password="another train 2")
            expect(kept is not None, "the wait never ends")
            dj._opened(me, proof)
            expect(way.get().free_at == 0 and _refused(lambda: dr.new_code(me, kept), dj.Locked), "opening the journal does not stop whoever waits")
            way.update(free_at=time.time() - dr.HELD_FOR - 1)
            expect(dr.prove(me, password="another train 2")[1] is None, "a wait asked for long ago is still good")

            way.update(tries=0, wait_until=0)
            for _ in range(dr.TRIES):
                expect(_refused(lambda: dr.prove(me, password="wrong"), dj.Wrong), "a wrong password was taken")
            expect(_refused(lambda: dr.prove(me, password="another train 2"), dj.Wait), "the way back in can be guessed at with no end")
        finally:
            DreamJournal.objects.filter(org_id="check-org").delete()
            Notice.objects.filter(user_id=me.user_id, kind="dream-lock").delete()
            user.delete()


def dreams_are_only_ever_kept_sealed() -> None:
    import base64
    import json
    import logging
    from types import SimpleNamespace

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import bundle, codex_plan, modeldefaults
    from rouh import dream_journal as dj
    from rouh import dream_stories as ds
    from rouh.models import Dream, DreamJournal, DreamPart, DreamPicture, DreamWay

    me, other = SimpleNamespace(org_id="check-org", user_id="901"), SimpleNamespace(org_id="check-org", user_id="902")
    key = ec.generate_private_key(ec.SECP256R1())
    b = dj._b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    proof = "the proof an opened journal gives"
    hashed = dj._hashed(proof)
    env = json.dumps({"v": 1, "salt": "c2FsdA", "iv": "aXY", "ct": "Y3Q", "rounds": 1_000_000})
    right, wrong_one, secret = "R" * 43, "W" * 43, "S" * 42 + "A"
    pin = {"kind": "passphrase", "envelope": env.replace('"v": 1', '"v": 2').replace("Y3Q", "cGlu"), "check": right, "pin": True}
    way_back = _spare(key, b, secret)
    whole = {"public_key": b, "proof_hash": hashed, "ways": [pin, way_back]}
    told = []
    ear = logging.Handler()
    ear.emit = lambda r: told.append(r.getMessage())
    logging.getLogger().addHandler(ear)

    expect(dj.PIN_KEY in bundle.SKIP, "the key that holds a PIN's envelope is copied into the backups, beside it")
    private = [u for u in modeldefaults.USES if u.id in ("dream_read", "dream_look", "dream_talk", "dream_plan", "dream_reading", "dream_recall", "dream_person")]
    expect(len(private) == 7 and all(u.private and u.plan_only and not codex_plan.allowed(u.id, "check-org") for u in private),
           "a dream may be read by a model that writes it down, or that is paid for by use")
    try:
        # An open dream needs no lock, is this person's alone, and stands in the database as nothing anybody can read.
        words, uid = "I dreamt of a tangerine train under the sea.", "D" * 22
        ds.write(me, uid, {"date": "2026-12-30", "words": words, "title": "", "emoji": "x"})
        ds._put(Dream.objects.get(uid=uid), "talk", json.dumps({"turns": [{"by": "me", "said": "tangerine"}], "conclusions": []}))
        kept = Dream.objects.get(uid=uid)
        expect("tangerine" not in kept.open + kept.parts.get().body, "an open dream stands in the database as plain words")
        # Three pictures one after another, then the first one picked: every one stays.
        drawn = []
        for n in (1, 2, 3):
            drawn.append(DreamPicture.objects.create(dream=kept, how="first" if n == 1 else "change", by="check", made_at=n))
            for kind, body in (("big", f"tangerine picture {n}"), ("small", f"small tangerine {n}"), ("ask", f"more tangerine {n}")):
                ds._put(kept, kind, base64.b64encode(body.encode()).decode() if kind != "ask" else body, drawn[-1])
        ds.choose(me, "", uid, drawn[2].id)
        got = ds.choose(me, "", uid, drawn[0].id)
        expect(got["chosen"] == drawn[0].id and [v["id"] for v in got["versions"]] == [v.id for v in drawn] and got["versions"][1]["ask"] == "more tangerine 2",
               "picking an older picture of a dream loses another")
        expect(_refused(lambda: ds.choose(other, "", uid, drawn[1].id), dj.Gone) and _refused(lambda: ds.versions(other, "", uid), dj.Gone),
               "one person's pictures answer another")
        expect(ds.page(me)["dreams"][0]["words"] == words and ds.page(other)["dreams"] == []
               and _refused(lambda: ds.one(other, "", uid), dj.Gone), "an open dream is not its owner's alone")
        expect(_refused(lambda: ds.lock(me, uid), dj.Clash) and not dj.state(me)["exists"], "a dream was locked with no lock")

        expect(_refused(lambda: dj.start(me, {**whole, "ways": whole["ways"][:1]})), "a lock starts with no way back in")
        dj.start(me, whole)
        kept = DreamWay.objects.get(journal__user_id="901", kind="passphrase").envelope
        expect("cGlu" not in kept, "the passphrase's envelope is kept as it came, for a copy of the database to be guessed at")
        said = json.dumps(dj.state(me))
        expect("cGlu" not in said and '"held": true' in said, "what a PIN opens is handed out before the PIN is right")
        expect(json.loads(way_back["envelope"])["ct"] not in said and secret not in said
               and secret not in DreamWay.objects.get(journal__user_id="901", kind="account").envelope,
               "the way back in is handed out, or kept as it came")
        expect(_refused(lambda: dj.start(other, {**whole, "ways": [{**pin, "check": "4827"}, way_back]})),
               "a PIN itself was taken where only the check worked out from it may come")
        way = DreamWay.objects.filter(journal__user_id="901", kind="passphrase")
        for n in range(1, dj.FREE + 1):
            expect(_refused(lambda: dj.try_pin(me, wrong_one), dj.Wrong), "a wrong PIN opened the journal")
            expect(way.get().tries == n, "a wrong PIN is not counted")
        expect(way.get().wait_until > 0 and _refused(lambda: dj.try_pin(me, right), dj.Wait),
               "a PIN can be guessed at with no end")
        way.update(wait_until=1)
        expect("cGlu" in dj.try_pin(me, right)["envelope"] and way.get().tries == 0, "the right PIN does not open the journal")

        # Locking an open dream seals all it has, and leaves nothing this Rouh can read.
        ds.lock(me, uid)
        d = Dream.objects.get(uid=uid)
        expect(d.open == "" and dj.SEALED.fullmatch(d.sealed) and all(dj.SEALED.fullmatch(p.body) for p in d.parts.all()),
               "a dream that was locked left something readable behind")
        late = DreamPicture.objects.create(dream=d, how="scratch", by="check", made_at=4)
        ds._put(d, "big", base64.b64encode(b"a tangerine picture").decode(), late)
        expect(DreamPart.objects.filter(dream=d).count() == 11 and all(dj.SEALED.fullmatch(p.body) for p in DreamPart.objects.filter(dream=d)),
               "a version of a locked dream's picture was lost or kept readable")
        expect("tangerine" not in json.dumps(ds.versions(me, proof, uid)), "what was asked for a locked dream's picture is handed out readable")
        row = ds.page(me)["dreams"][0]
        expect(set(row) == {"uid", "locked", "shut", "day", "saved_at"} and row["day"] == "2026-12-30" and ds.page(me, proof)["dreams"][0]["sealed"] == d.sealed,
               "a locked dream shows more than its day while the journal is locked, or not itself while it is open")

        sealed = "1." + b + "." + "B" * 16 + "." + "C" * 60
        new = "E" * 22
        for plain in ("I dreamt of a train under the sea.", "", "1.a.b.c", sealed + " and a train"):
            expect(_refused(lambda: dj.add(me, new, plain)), f"something that is not a sealed dream was kept: {plain[:40]!r}")
        dj.add(me, new, sealed)
        dj.add(me, new, sealed)
        expect(Dream.objects.filter(journal__user_id="901", uid=new).count() == 1, "the same dream sent twice was kept twice")
        expect(_refused(lambda: ds.write(me, new, {"date": "2026-12-30", "words": "plain"}, 1), dj.Clash)
               and _refused(lambda: ds.write(me, new, {"date": "2026-12-30", "words": "plain"}), dj.Clash),
               "plain words took a locked dream's place")
        for wrong in ("", "another proof", hashed):
            expect(all(_refused(run, dj.Locked) for run in (
                lambda: ds.page(me, wrong or "x"), lambda: ds.one(me, wrong, new), lambda: ds.delete(me, wrong, new),
                lambda: ds.part(me, wrong, uid, "big"), lambda: ds.talk_of(me, wrong, uid),
                lambda: ds.keep_talk(me, wrong, uid, sealed, 2), lambda: ds.unlock(me, wrong, uid, {"date": "2026-12-30", "words": "w"}, d.rev),
                lambda: ds.bring(me, wrong, uid, "0.talk", "x"), lambda: ds.versions(me, wrong, uid), lambda: ds.choose(me, wrong, uid, drawn[1].id),
                lambda: ds.drop(me, wrong, uid, drawn[1].id),
                lambda: dj.change(me, wrong, new, sealed, 1), lambda: dj.add_way(me, wrong, way_back),
                lambda: dj.remove_way(me, wrong, 1))), "a journal that is not opened was read or changed")
        expect(_refused(lambda: ds.keep_talk(me, proof, uid, "what the tangerine means", 2)), "a locked dream's chat was kept unsealed")
        # Keeping it open again: only whole, with every version, and nothing readable is kept on the way.
        again = lambda: ds.unlock(me, proof, uid, {"date": "2026-12-30", "words": words}, Dream.objects.get(uid=uid).rev)   # noqa: E731
        for v in drawn:
            for kind in ("big", "small", "ask"):
                ds.bring(me, proof, uid, f"{v.id}.{kind}", f"{kind} {v.id}")
        expect(all(dj.SEALED.fullmatch(p.body) for p in DreamPart.objects.filter(dream=d)), "a dream on its way to being open is readable already")
        expect(_refused(again) and not Dream.objects.get(uid=uid).open, "a dream was opened without all of its pictures")
        for name in [f"{v.id}.{kind}" for v in drawn for kind in ("big", "small", "ask")] + [f"{late.id}.big", "0.talk"]:
            ds.bring(me, proof, uid, name, json.dumps({"turns": [], "conclusions": []}) if name == "0.talk" else name)
        again()
        got = ds.versions(me, "", uid)
        expect(len(got["versions"]) == 4 and got["chosen"] == drawn[0].id and ds.part(me, "", uid, "small", drawn[1].id) == (f"{drawn[1].id}.small", False),
               "a version of the picture was lost between locking a dream and opening it")
        got = ds.drop(me, "", uid, drawn[0].id)
        expect(len(got["versions"]) == 3 and got["chosen"] == late.id, "deleting one version took another, or left the dream without a head")
        expect(_refused(lambda: ds.page(other, proof), dj.Locked) and ds.page(other)["dreams"] == [], "one person's journal answers another")
        dj.erase(me)
        expect(dj.state(me)["erase_at"] > 0, "an erase that was asked for is not said")
        ds.page(me, proof)
        expect(dj.state(me)["erase_at"] == 0, "opening the journal does not stop its erase")
        expect(not any("tangerine" in line or secret in line for line in told), "words of a dream reached the log")
    finally:
        logging.getLogger().removeHandler(ear)
        DreamJournal.objects.filter(org_id="check-org").delete()


def a_shared_reading_is_a_copy_and_ends() -> None:
    """A dream's closing reading, shared: only what its owner chose, never the talk or earlier therapy; gone when it is
    stopped, and when the dream is locked or deleted; a locked or private one only with the journal open."""
    import asyncio
    import json
    from types import SimpleNamespace
    from unittest import mock

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import dream_journal as dj
    from rouh import dream_stories as ds
    from rouh import dreamshare, landshare, sharing
    from rouh.models import Dream, DreamJournal, DreamShare, PageGuest, PublicPage, User
    from rouh.web import guests

    user = User.objects.create_user(username="check-dream-sharer", email="sharer@check.example", password="a tangerine train 2")
    me, other = SimpleNamespace(org_id="check-org", user_id=str(user.pk)), SimpleNamespace(org_id="check-org", user_id="904")
    uid, proof, words = "F" * 22, "the proof an opened journal gives", "I dreamt of a <b>tangerine</b> train."
    reading = {"head": "You drive it & nobody asks.", "with": "Mira", "open": "Who would you ask?", "short": "The short tangerine.", "at": 1, "claims": [
        {"kind": "unseen", "said": "The first claim.", "sure": "likely", "fits": None, "his": "", "rests": [{"q": "a quoted wheel", "from": "said"}]},
        {"kind": "link", "said": "The refused claim.", "sure": "likely", "fits": False, "his": "my own objection", "rests": []},
        {"kind": "earlier", "said": "The earlier claim.", "sure": "likely", "fits": None, "his": "", "rests": [{"q": "a secret from therapy", "from": "earlier"}]},
        {"kind": "second", "said": "The remembered claim.", "sure": "guess", "fits": None, "his": "", "rests": [{"q": "a secret from memory", "from": "memory"}]}]}
    talk = {"turns": [{"by": "me", "said": "what was said in the talk"}], "readings": [reading], "conclusions": []}
    give = lambda what, **b: asyncio.run(dreamshare.give(me, b.pop("proof", ""), {"uid": uid, "what": what, **b}))   # noqa: E731

    async def letter(*_a, **_k):
        return "", "noreply@rouh.land"
    try:
        with mock.patch.object(landshare, "refusal", lambda *_a: ""), mock.patch.object(guests, "_send", letter):
            ds.write(me, uid, {"date": "2026-12-30", "words": words, "title": "", "emoji": "x"})
            d = Dream.objects.get(uid=uid)
            ds._put(d, "talk", json.dumps(talk))
            first = dreamshare.look(me, "", uid, [])
            expect(not DreamShare.objects.filter(org_id="check-org").exists() and not PublicPage.objects.filter(org_id="check-org").exists(),
                   "looking at what would be shared shared it")
            expect("The first claim." in first["html"] and "tangerine" not in first["html"] and "wheel" not in first["html"], "something its owner did not add went out with a reading")
            everything = dreamshare.look(me, "", uid, list(dreamshare.PIECES))
            for never in ("said in the talk", "secret from", "earlier claim", "remembered claim", "refused claim", "my own objection"):
                expect(never not in everything["html"] + everything["text"], f"a shared reading holds what it never may: {never}")
            expect("<b>" not in everything["html"], "words of a dream are markup on its shared page")
            expect("tangerine" in everything["html"] and "wheel" in everything["html"] and everything["left"], "what its owner added is not on the page, or what is left out is not said")
            expect(_refused(lambda: dreamshare.look(other, "", uid, []), dj.Gone) and _refused(lambda: dreamshare.state(other, "", uid), dj.Gone), "one person's reading answers another")

            now = give("link", **{"with": []})
            token = now["link"].rsplit("/", 1)[1]
            found = sharing.Shares().opened(token)
            row = DreamShare.objects.get(dream=d)
            expect("first claim" not in row.body and "You drive" not in row.body, "the copy of a reading stands in the database as plain words")
            expect("tangerine" not in json.dumps(found) and uid not in json.dumps(found), "a share's row says something of the dream")
            expect(b"The first claim." in dreamshare.view(found) and "default-src 'none'" in dreamshare.HEADERS["Content-Security-Policy"]
                   and "noindex" in dreamshare.HEADERS["X-Robots-Tag"], "a shared reading does not open, or may run or load something")
            expect(sharing.Shares().share(me, found["rel"], "x", sharing.EDIT)["role"] == sharing.VIEW, "a visitor may change a dream reading")
            now = give("person", email="reader@check.example", **{"with": ["dream"]})
            expect(len(now["people"]) == 1 and b"tangerine" in dreamshare.view(found), "a reading given with the dream does not hold it")
            now = give("stop")
            expect(not now["link"] and sharing.Shares().opened(token) is None and DreamShare.objects.filter(dream=d).exists(), "a link that was turned off still names the page")
            expect(give("link")["link"].rsplit("/", 1)[1] != token, "a link that was turned off came back to life")
            give("stop")
            give("stop", token=now["people"][0]["token"])
            expect(not DreamShare.objects.filter(dream=d).exists(), "a copy nobody can open was kept")

            talk["private"] = True
            ds._put(d, "talk", json.dumps(talk))
            key = ec.generate_private_key(ec.SECP256R1())
            public = dj._b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
            env = json.dumps({"v": 2, "salt": "c2FsdA", "iv": "aXY", "ct": "Y3Q", "rounds": 1_000_000})
            dj.start(me, {"public_key": public, "proof_hash": dj._hashed(proof), "ways": [{"kind": "passphrase", "envelope": env, "check": "R" * 43, "pin": True}, _spare(key, public, "S" * 42 + "A")]})
            expect(_refused(lambda: dreamshare.look(me, "", uid, []), dj.Locked) and _refused(lambda: give("link"), dj.Locked), "a reading that used earlier therapy was shared with the journal locked")
            give("person", email="reader@check.example", proof=proof)
            token = give("link", proof=proof)["link"].rsplit("/", 1)[1]
            expect(ds.lock(me, uid)["shared"] == 2 and sharing.Shares().opened(token) is None and not DreamShare.objects.filter(org_id="check-org").exists()
                   and not PageGuest.objects.filter(org_id="check-org").exists(), "a dream that was locked can still be read through a share")

            of = {"reading": reading, "dream": {"words": words}, "picture": ""}
            expect(_refused(lambda: dreamshare.look(me, "", uid, [], of), dj.Locked) and _refused(lambda: dreamshare.state(me, "x", uid), dj.Locked), "a locked dream's reading was shared with the journal locked")
            token = give("link", proof=proof, of=of)["link"].rsplit("/", 1)[1]
            expect(b"The first claim." in dreamshare.view(sharing.Shares().opened(token)), "a locked dream's reading cannot be shared with the journal open")
            ds.delete(me, proof, uid)
            expect(sharing.Shares().opened(token) is None and not DreamShare.objects.filter(org_id="check-org").exists(), "a deleted dream can still be read through a share")
    finally:
        DreamJournal.objects.filter(org_id="check-org").delete()
        for kind in (PublicPage, PageGuest):
            kind.objects.filter(org_id="check-org").delete()
        user.delete()


def dreams_in_memory_are_the_open_ones() -> None:
    """`rouh/synapse/sleepdreams.py`: in when open, out whole when locked or deleted, and never met by another question."""
    import json
    from types import SimpleNamespace
    from unittest import mock

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import dream_journal as dj
    from rouh import dream_stories as ds
    from rouh.models import Dream, DreamJournal, LLMRequest
    from rouh.synapse import ai, datasets, db, search, sleepdreams

    written = Written()

    def traces() -> list[str]:
        """Every column of every table that holds the dream's one rare word."""
        return written.having("zyxkestrel")

    def reads(**k) -> dict:
        told.append(k["text"])
        if during:
            during.pop()()
        return {"gist": "In a dream, a zyxkestrel read letters.", "claims": [{"c": "A zyxkestrel read.", "q": "zyxkestrel", "part": "dream"}],
                "_model": "check", "_usage": {}, "_ms": 1, "_cost": 0.0}

    me, during, told = SimpleNamespace(org_id="check-org", user_id="903"), [], []
    memory = datasets.create(me, "check dreams", owner_name="Alex Example")
    key = ec.generate_private_key(ec.SECP256R1())
    public = dj._b64(key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    asked = LLMRequest.objects.count()
    with mock.patch.object(ai, "generate", reads), mock.patch.object(ai, "can_embed", lambda m: False), mock.patch.object(sleepdreams, "QUIET", 0):
        try:
            write = lambda uid: ds.write(me, uid, {"date": "2026-12-30", "words": "A zyxkestrel read my letters.", "title": ""})   # noqa: E731
            item = lambda: db.row("SELECT xray, can_read FROM synapse.item WHERE dataset_id = %s AND kind = 'dream'", (memory["id"],))   # noqa: E731
            write("M" * 22)
            ds._put(Dream.objects.get(uid="M" * 22), "talk", json.dumps({"turns": [{"by": "me", "said": "My quenchfern."}], "conclusions": [{"said": "quenchfern"}]}))
            DreamJournal.objects.filter(user_id=me.user_id).update(public_key=public, proof_hash=dj._hashed("p"))
            expect(sleepdreams.sync(memory)["stored"] == 1 and item()["xray"]["claims"][0]["c"].startswith("In a dream: "),
                   "an open dream is not in memory, or is kept there as something that happened")
            expect("quenchfern" not in told[0] and not written.having("quenchfern", "synapse.item", "synapse.passage"),
                   "what was said about a dream in a conversation is in the ordinary memory")
            expect(item()["can_read"] == [sleepdreams.reader(memory)] and not search.containing(memory["id"], ["zyxkestrel"])
                   and not set(search.readers_for(datasets.me(memory))) & {sleepdreams.reader(memory)},
                   "a dream in memory is met by a question that is not about dreams")
            expect(ds.lock(me, "M" * 22)["left_memory"] and traces() == [], f"a locked dream left something: {traces()}")
            sleepdreams.sync(memory)
            expect(traces() == [], "a locked dream came back")
            write("N" * 22)
            during.append(lambda: ds.lock(me, "N" * 22))
            sleepdreams.sync(memory)
            expect(not during and traces() == [], f"a dream locked while it was read was written back: {traces()}")
            write("O" * 22)
            sleepdreams.sync(memory)
            expect(traces() != [] and ds.delete(me, "", "O" * 22)["left_memory"] and traces() == [], "a deleted dream left something in memory")
            expect(LLMRequest.objects.count() == asked, "the check asked a model")
        finally:
            DreamJournal.objects.filter(org_id="check-org", user_id="903").delete()
            db.run("DELETE FROM synapse.dataset WHERE id = %s", (memory["id"],))


def a_dream_talk_says_only_what_it_can_show() -> None:
    """`rouh/dream_talk.py`, `dream_sessions.py`, `therapist.py`: the plan holds, a reading stands on real words, a line said to
    be wrong is not used again, a locked dream's talk is nobody's, and the therapist is no tester."""
    import asyncio
    import json
    import time
    from types import SimpleNamespace
    from unittest import mock

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import dream_journal as dj
    from rouh import dream_knows, dream_sessions, dream_talk, llm, plan_state, private_memory, therapist
    from rouh import dream_stories as ds
    from rouh.models import Dream, DreamJournal, Therapist, TrialTester

    me, asked = SimpleNamespace(org_id="check-org", user_id="905"), []
    themes = [{"name": "The kettle", "about": "It sings.", "seek": "why it sings", "state": "now"}, {"name": "The long stairs", "state": "ahead"}]
    answers = {
        "dream_plan": {"themes": themes, "look_up": ["kettle"], "say": "A kettle and a stair. Whose kettle is it?"},
        "dream_talk": {"say": "Rouh has a note of a red kettle. Does it belong here?", "recalls": ["m1"], "themes": [{"id": "t1", "state": "now", "found": "It was your aunt's."}]},
        "dream_reading": {"head": "You guard what nobody asked for.", "open": "Who sings now?", "short": "I dreamt of a kettle.", "claims": [
            {"kind": "unseen", "said": "You keep it warm for her.", "rests": ["my aunt's, always on"], "sure": "strong"},
            {"kind": "unseen", "said": "You were left alone as a child.", "rests": ["I was left alone"], "sure": "strong"},
            {"kind": "life", "said": "It is the red one.", "rests": ["A red kettle was bought"], "sure": "likely"}]}}

    async def model(use, **k):
        asked.append((use, k["system"], k["messages"], k["who"]))
        return SimpleNamespace(text=json.dumps(answers[use]), usage={}, model="check")

    async def found(who, dream, talk):
        looked.append(talk["turns"][-1]["said"] if talk["turns"] else "")
        return [{"what": "A red kettle was bought.", "when": "2026-10-02"}], ["Acme Kettles"]

    async def portrait(who, wait=0):
        return [{"part": "work", "what": "Alex runs Acme Kettles."}]

    looked = []
    say = lambda words="", act=None, uid="P" * 22: asyncio.run(ds.say(me, "", uid, words, act))   # noqa: E731
    write = lambda uid, words: ds.write(me, uid, {"date": "2026-12-30", "words": words, "title": "Kettle"})   # noqa: E731
    with mock.patch.object(llm, "ask", model), mock.patch.object(llm, "refused", lambda got: False), mock.patch.object(dream_knows, "found", found), mock.patch.object(dream_knows, "portrait", portrait):
        try:
            write("P" * 22, "A kettle sang at the top of the long stairs.")
            t = say()
            expect([x["state"] for x in t["themes"]] == ["now", "ahead"] and "why it sings" not in json.dumps(t), "there is no plan, or the page is told what is to be found out")
            expect(asked[0][1].index("What always holds") > asked[0][1].index("Who you are"), "what always holds is not told last")
            t = say("It is my aunt's, always on.")
            expect(t["turns"][-1]["recalls"][0]["what"] == "A red kettle was bought." and Therapist.objects.get(user_id="905").met_at > 0, "what was remembered is not shown")
            expect(looked == ["", "It is my aunt's, always on."], "memory is not looked up for what was just said, before it is answered")
            expect(all("Alex runs Acme Kettles." in a[2] and "A red kettle was bought." in a[2] for a in asked), "the therapist is not told who the person is, and what memory holds, with every message")
            expect("named" not in t and "Acme Kettles" in dream_talk.whole(json.loads(ds._read(Dream.objects.get(uid="P" * 22).parts.get(kind="talk").body)))["named"], "what was looked up is forgotten, or the page is told")
            say(act={"do": "wrong", "turn": len(t["turns"]) - 1, "recall": 0, "wrong": True})
            say("No, that one is not mine.")
            expect("red kettle" not in asked[-1][2].split("What was said so far")[0], "a line that was said to be wrong is told to the therapist again")
            n = len(asked)
            t = say(act={"do": "leave", "theme": "t2"})
            expect(len(asked) == n and t["themes"][1]["state"] == "out", "leaving a theme out asked a model, or did nothing")
            t = say(act={"do": "bring"})
            expect([c["said"] for c in t["readings"][-1]["claims"]] == ["You keep it warm for her."] and t["readings"][-1]["claims"][0]["sure"] != "strong",
                   "a reading says what nobody's words support")
            say(act={"do": "mark", "claim": 0, "fits": True, "his": "Yes, for her."})
            expect(len(say(act={"do": "bring"})["readings"]) == 2, "an earlier reading was lost")
            n = len(asked)
            with mock.patch.dict(plan_state._ROOM, {}, clear=False):
                plan_state.heard(plan_state.CLAUDE, 100, time.time() + 3600)
                try:
                    say("And the stairs?")
                    expect(False, "a dream is talked over past the plan, at extra cost")
                except dream_talk.NoAnswer as exc:
                    expect(len(asked) == n and "used up until" in str(exc), "the page is not told that the plan is used up")

            write("Q" * 22, "Stairs again.")
            say(uid="Q" * 22)
            expect("It was your aunt's." in asked[-1][2], "the next talk does not start from what the last one found")
            kept = {x["uid"]: x["lines"] for x in dream_sessions.kept(me)["notes"]}["P" * 22]
            expect("You said this fits: You keep it warm for her. (Yes, for her.)" in kept, "what is kept in mind is not said in words")
            dream_sessions.forget(me, "P" * 22)
            expect(not [x for x in dream_sessions.kept(me)["notes"] if x["uid"] == "P" * 22], "what was to be forgotten is kept in mind")

            key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
            DreamJournal.objects.filter(user_id="905").update(public_key=dj._b64(key), proof_hash=dj._hashed("p"))
            # A talk about an open dream that was given earlier therapy is read, gone on with and learned from only with the lock open.
            expect(ds.talk_of(me, "", "Q" * 22)["turns"], "a talk that earlier therapy never went into asks for the lock")
            before = [{"kind": "note", "title": "", "what": "I am eight years old on Sundays.", "when": "2026-05-02"}]
            with mock.patch.object(private_memory, "find", lambda who, proof, about, most=8: before if proof == "p" else []):
                t = asyncio.run(ds.say(me, "p", "Q" * 22, "They go down.", None))
            expect("eight years old" in json.dumps(t) and ds.talk_of(me, "p", "Q" * 22)["turns"], "the therapist is not given earlier therapy, or its talk is lost")
            for read in (lambda: ds.talk_of(me, "", "Q" * 22), lambda: say("More.", uid="Q" * 22)):
                try:
                    read()
                    expect(False, "earlier therapy is read in a talk with the lock shut")
                except dj.Locked:
                    pass
            expect(all(x["uid"] != "Q" * 22 for x in dream_sessions.kept(me)["notes"]) and any(x["uid"] == "Q" * 22 for x in dream_sessions.kept(me, "p")["notes"]),
                   "what a talk with earlier therapy left is shown with the lock shut, or never")
            ds.lock(me, "P" * 22)
            expect("aunt" not in json.dumps(asyncio.run(dream_sessions.known(me, "", "Q" * 22, {"words": "x"}, {"turns": []}))), "a locked dream's talk is told in another")
            expect(_refused(lambda: asyncio.run(ds.ask(me, "", "P" * 22, {}, {}, None, None)), dj.Locked), "a locked dream is talked about without opening it")
            expect("seek" in asyncio.run(ds.ask(me, "p", "P" * 22, {"date": "2026-12-30", "words": "A kettle."}, {}, None, None))["themes"][0]
                   and dj.SEALED.fullmatch(Dream.objects.get(uid="P" * 22).parts.get(kind="talk").body), "a locked dream's talk is kept readable")

            therapist.change(me, {"name": "Otto", "own": "Be brief with me."})
            expect("Be brief" not in Therapist.objects.get(user_id="905").instructions and "Be brief" in therapist.ready(me)["told"]
                   and therapist.of(SimpleNamespace(org_id="check-org", user_id="906"))["name"] != "Otto", "a therapist is not their person's alone")
            expect(not TrialTester.objects.filter(org_id="check-org", user_id="905").exists() and therapist.DEFAULT not in
                   {p.stem for p in (therapist.HERE.parent / "trials" / "personas").glob("*.md")}, "a therapist can be picked as a tester")
        finally:
            Therapist.objects.filter(org_id="check-org").delete()
            DreamJournal.objects.filter(org_id="check-org", user_id="905").delete()
