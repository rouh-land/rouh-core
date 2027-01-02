"""Rouh's own check of the mail it sends: no letter holds an address that opens only on this computer.

`own.py` lists this check and is what runs it; nothing here registers itself.
"""
from __future__ import annotations

from . import expect
from .own_base import CODE

#: Letters with every kind of address that opens only on the computer or network that sent them.
_LOCAL_SAMPLES = (
    "Press http://127.0.0.1:8420/login/link/abc to sign in.",
    "Open https://localhost:8420/chat/7, then come back.",
    "<a href=\"http://192.168.1.4:8420/x\">open</a> or <a href='http://10.0.0.7/y'>this</a>",
    "http://172.20.3.4:8420/a http://[::1]:8420/b http://169.254.1.1/c http://100.64.0.9/d",
    "http://mozart.local:8420/e http://0.0.0.0:8420/f http://rouh:8420/g",
    "Or type 127.0.0.1:8420/login/link/abc into the browser; localhost:8420 also works.",
)


def no_local_addresses_in_mail() -> None:
    """Petar, 11 and 12 November 2026 (task 140, step 140-14): a sign-in email reached a person with a
    http://127.0.0.1 link, which opens nothing on a phone. This holds every mail exit to the guard."""
    import asyncio
    import re as _re

    from rouh import mailer, outside_links, signin

    for sample in _LOCAL_SAMPLES:
        expect(outside_links.local_left(sample), f"the check does not see the local address in: {sample}")
        for base in ("", "https://amber-fern.rouh.is"):
            for html in (False, True):
                out = outside_links.guard(sample, base=base, html=html)
                expect(not outside_links.local_left(out), f"a local address is left in {out!r}")
        expect("https://amber-fern.rouh.is/login/link/abc" in outside_links.clean(
            sample, base="https://amber-fern.rouh.is") or "login/link" not in sample,
            "a sign-in link is not moved onto the Rouh's outside address")
    kept = "See https://rouh.land/mac/ and https://amber-fern.rouh.is/chat/7."
    expect(outside_links.guard(kept) == kept, "a link the world can reach was changed")

    subject, text = signin.letter("Amber Fern", "http://127.0.0.1:8420/login/link/abc", "296883")
    expect("296883" in text and not outside_links.local_left(text), "the sign-in letter carries a local link")

    # The Brevo exit, end to end, with the mail service stood in for.
    sent: list[dict] = []

    class _Answer:
        status_code = 201

        @staticmethod
        def json():
            return {"messageId": "x"}

    async def _post(self, url, json=None, headers=None):  # noqa: A002 - httpx's own name
        sent.append(json)
        return _Answer()

    import httpx

    real_key, real_post = mailer._key, httpx.AsyncClient.post
    mailer._key, httpx.AsyncClient.post = (lambda path: "k"), _post
    try:
        cfg = type("Cfg", (), {"brevo_file": "/nonexistent", "brevo_url": "http://brevo.invalid",
                                "mail_from": "rouh@example.test", "mail_from_name": "Rouh"})()
        letter = mailer.Letter(to="someone@example.test", subject="Sign in", text=_LOCAL_SAMPLES[0] + " "
                               + _LOCAL_SAMPLES[5], html=_LOCAL_SAMPLES[2])
        asyncio.run(mailer.Mailer(cfg).send(letter))
    finally:
        mailer._key, httpx.AsyncClient.post = real_key, real_post
    expect(sent, "the mail service was never asked")
    for field in ("textContent", "htmlContent"):
        expect(not outside_links.local_left(sent[0].get(field, "")), f"Brevo was handed a local address in {field}")

    # Every place in the code that hands a letter to a mail service goes through the guard.
    exits = {"/v3/smtp/email": "outside_links.guard", "/messages/send": "outside_links.guard",
             "api/sign-in-letter": "outside_links.is_local"}
    # Passes on a message another module made and guarded: a forward `google_api/gmail.py` composed.
    passes_on = {"rouh/inboxes.py", "rouh/mailboxes.py"}
    for path in (CODE / "rouh").rglob("*.py"):
        rel = path.relative_to(CODE).as_posix()
        if rel.startswith(("rouh/testing/", "rouh/selfcheck/", "rouh/migrations/")) or rel in passes_on:
            continue
        src = path.read_text(encoding="utf-8", errors="replace")
        for marker, needs in exits.items():
            if _re.search(r"[\"']" + _re.escape(marker), src):
                expect(needs in src, f"{rel} sends mail ({marker}) without {needs}")


def letters_to_people_come_from_one_address() -> None:
    """Petar, 2 January 2027, of an invitation that came from an old address of this installation's: "can you
    make sure we have the right FROM email when sending invitations by anything". On a Rouh in a rouh.land
    account every letter to a person goes through rouh.land, whatever other mail is set up, and a refusal
    there is said, never sent another way."""
    import asyncio

    from rouh import birth, mailer

    cfg = type("Cfg", (), {"brevo_file": "/nonexistent", "brevo_url": "http://brevo.invalid",
                           "mail_from": "old@example.test", "mail_from_name": "Rouh"})()
    letter = mailer.Letter(to="someone@example.test", subject="s", text="t", facts={"kind": "share", "title": "Films"})
    asked: list = []
    by_brevo: list = []

    async def _brevo(self, one):
        by_brevo.append(one)

    def _refuse(*_a):
        raise birth.Refused("not now")

    kept = birth.can_send_letters, birth.letter_to_a_person, mailer._key, mailer.Mailer.send
    try:
        birth.can_send_letters, mailer._key, mailer.Mailer.send = (lambda org: True), (lambda path: "k"), _brevo
        birth.letter_to_a_person = lambda *a: asked.append(a)
        expect(mailer.sends_from(cfg, "check-org") == birth.LETTERS_FROM == asyncio.run(
            mailer.send_own(cfg, letter, "check-org")), "a letter to a person is not from rouh.land's address")
        expect(len(asked) == 1 and asked[0][1:] == (letter.to, letter.facts), "rouh.land was not handed the letter")
        birth.letter_to_a_person = _refuse
        try:
            asyncio.run(mailer.send_own(cfg, letter, "check-org"))
            expect(False, "a letter rouh.land refused was called sent")
        except mailer.NotSent:
            pass
        expect(not by_brevo, "a letter to a person was sent another way")
    finally:
        birth.can_send_letters, birth.letter_to_a_person, mailer._key, mailer.Mailer.send = kept

    # Whoever makes a letter to a person sends it by `send_own`.
    for rel in ("rouh/web/guests.py", "rouh/comments.py", "rouh/commentpass.py", "rouh/link/invite_mail.py"):
        src = (CODE / rel).read_text(encoding="utf-8")
        expect("mailer.send_own(" in src and "Mailer(" not in src and "Gmail(" not in src,
               f"{rel} sends a letter to a person without mailer.send_own")


def contacts_read_only_shared_comments() -> None:
    """Petar, 29 December 2026: a contact's chat reads the comments on pages shared with them, and only
    those. Held without a database: which tool their turn is offered, and which pages the reading takes."""
    import tempfile
    import types
    from pathlib import Path

    from rouh import mail_turn, shared_comments

    for mode in ("assess", "carry_out"):
        turn = mail_turn.MailTurn("check-user", "check-org", "m1", mode=mode)
        expect(turn.may_use(shared_comments.TOOL_NAME), f"a contact's chat cannot read shared comments ({mode})")
        expect(not turn.may_use("page_comments"), f"a contact's chat was offered every page's comments ({mode})")
    expect(shared_comments.TOOL_NAME in mail_turn.CASE_ONLY, "the reading is offered outside a contact's case")

    owner = types.SimpleNamespace(user_id="check-user", org_id="check-org")
    contact = types.SimpleNamespace(id=1, trusted=True, implicit=False, within=None,
                                    addresses=["sam@rouh-check.example"])
    with tempfile.TemporaryDirectory() as root:
        for name in ("shared.html", "other.html"):
            (Path(root) / "work").mkdir(exist_ok=True)
            (Path(root) / "work" / name).write_text("<title>x</title><p>x</p>")
        access = types.SimpleNamespace(pages={"work/shared.html": "view"}, records=[], root=root,
                                       of_rel=lambda rel: "")
        reach = shared_comments.reach_of(owner, contact, access, root)
        expect(reach is not None and reach.named("work/shared.html") == "work/shared.html",
               "the comments on a page shared with a contact cannot be read")
        for page in ("work/other.html", "work/none.html", "work/../work/other.html", "/shared/not-a-token"):
            expect(shared_comments.read(reach, {"page": page}) == shared_comments.NOT_THEIRS,
                   f"a contact's chat reached {page}, or was told whether it exists")
        contact.within = frozenset()
        expect(shared_comments.reach_of(owner, contact, access, root) is None,
               "comments are read into an answer other people read")
        contact.within, contact.trusted = None, False
        expect(shared_comments.reach_of(owner, contact, access, root) is None,
               "somebody no longer trusted still reads comments")
