"""A push Rouh sends itself (`push_notification`, `rouh/notice_push.py`): it says honestly whether a phone took
it, leads where it was told to, and never where it should not.

Petar, 25 December 2026: "Push should be a channel you own and control". A tool that says "sent" for a push no
phone took, or a press that opens nothing, would make that channel worse than none, so both are held here.
The phone, its owner and the words are made up, and nothing is sent: the relay's answer is stood in for.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import time
import types

from . import check, expect

WHO = ("check-push-user", "org-check-push")
PHONE = {"id": "dev-check", "name": "Test phone", "platform": "ios", "state": "paired", "push": True,
         "push_off_why": "", "last_push_at": None, "last_push_ok": None}


def _who():
    from rouh.tenancy import Identity

    return Identity(user_id=WHO[0], org_id=WHO[1])


@contextlib.contextmanager
def _phones(phones, answer=(True, "")):
    """These phones, and what the relay says of a push; yields the pushes that were handed to it."""
    from rouh import mobile, mobile_relay

    went = []

    def deliver(rec, plain, **_kw):
        went.append(plain)
        return answer
    was = (mobile.listed, mobile.paired_phones, mobile_relay.deliver)
    mobile.listed = lambda *_a: {"phones": list(phones)}
    mobile.paired_phones = lambda *_a: [p for p in phones if p["push"]]
    mobile_relay.deliver = deliver
    try:
        yield went
    finally:
        mobile.listed, mobile.paired_phones, mobile_relay.deliver = was


def _push(**args) -> str:
    from rouh import tools

    registry = object.__new__(tools.ToolRegistry)
    registry.cfg = types.SimpleNamespace(assistant_repo="")
    registry.memory = types.SimpleNamespace(answering_chat=lambda: "chat-check", chat=lambda c: c == "chat-check" or None)

    async def whose():
        return _who()
    registry._whose_turn = whose
    return str(asyncio.run(registry._push_notification(args, None)))


@check("own_push", "a push is said as sent only when a phone's maker took it",
       "accepted, refused by the relay and no phone at all give three different answers, and only the first "
       "starts with Sent", needs_db=True)
def honest() -> None:
    with _phones([PHONE]) as went:
        said = _push(title="The oven is ready", body="Preheated to 200.")
    expect(said.startswith("Sent") and "Apple accepted it" in said, f"an accepted push was said as: {said}")
    expect(len(went) == 1, f"{len(went)} pushes went for one")
    from rouh import notices

    row = notices._model().objects.filter(user_id=WHO[0]).order_by("-id").first()
    expect(row.state == notices.LATER, "a push a phone took also drops in over the page, where a screen "
                                       "showing its chat reads it at once and takes it off the phone")
    with _phones([PHONE], (False, "Apple did not take it")):
        said = _push(title="The second oven is ready")
    expect(not said.startswith("Sent") and "Apple did not take it" in said, f"a refused push was said as: {said}")
    row = notices._model().objects.filter(user_id=WHO[0]).order_by("-id").first()
    expect(row.state == notices.NEW, "a push no phone took does not drop in on the screen either")
    with _phones([]):
        said = _push(title="The third oven is ready")
    expect(not said.startswith("Sent") and "no phone is signed in" in said, f"with no phone it was said as: {said}")
    with _phones([dict(PHONE, push=False)]):
        said = _push(title="The fourth oven is ready")
    expect(not said.startswith("Sent") and "notifications are off" in said, f"with notifications off: {said}")


@check("own_push", "a press on a push goes to the place it names",
       "a chat when nothing is said, a site through Rouh's own address, the notification itself for none; "
       "the phone is never handed another site's address", needs_db=True)
def opens() -> None:
    from rouh import notices

    def last():
        return notices._model().objects.filter(user_id=WHO[0]).order_by("-id").first()
    with _phones([PHONE]) as went:
        _push(title="In this chat")
        row = last()
        expect(row.link == "/chat/chat-check", f"with no place said it leads to {row.link!r}")
        expect(went[-1]["path"] == f"/notifications/go/{row.id}", f"its press opens {went[-1]['path']!r}")
        _push(title="A site", opens="https://example.test/menu")
        expect(last().link == "https://example.test/menu", f"a site became {last().link!r}")
        expect("example.test/menu" not in str(went[-1]), "the phone was handed another site's address")
        _push(title="Nothing", opens="none")
        expect(went[-1]["path"] == f"/notifications?open={last().id}", f"none opens {went[-1]['path']!r}")
        before = len(went)
        for bad in ("//example.test", "javascript:alert(1)", "https://", "the kitchen"):
            said = _push(title="Nowhere", opens=bad)
            expect(said.startswith("Not sent"), f"{bad!r} was taken: {said}")
        expect(len(went) == before, "a push to nowhere went all the same")


@check("own_push", "a tap on a notification goes to the chat it came from",
       "one from a chat goes there, on the phone and on the screen; one that asks a decision, has a step only the "
       "person can do or came from no chat opens as itself", needs_db=True)
def taps() -> None:
    from rouh import notice_from, notice_push, notices
    from rouh.models.objects import Chat

    who = _who()
    Chat.objects.get_or_create(id="chat-check-tap", defaults={
        "title": "Oven repairs", "last_spoke": 0.0, "created_at": 0.0})

    def tapped(link, kind="job", decision=None):
        row = notices._model()(id=1, user_id=who.user_id, org_id=who.org_id, kind=kind, title="The oven", body="",
                               link=link, links=[], decision_id=decision, key="", created_at=0.0)
        came = notice_from.of(who, [row]).get(1)
        return notice_push.tap_path(row, came), bool(came and came["tap"])
    itself = ("/notifications?open=1", False)
    expect(tapped("/chat/chat-check-tap") == ("/notifications/go/1", True), "one from a chat does not go to its chat")
    expect(tapped("/chat/chat-check-tap", decision=7) == itself, "one that asks a decision goes past its question")
    expect(tapped("/chat/chat-check-tap", kind="handoff") == itself, "one with a step for the person goes past it")
    expect(tapped("/brief", kind="brief") == itself, "one from no chat does not open as itself")


@check("own_push", "the answer names the place a press opens",
       "the first push ever sent went to the wrong one of two chats, and its answer said only an id", needs_db=True)
def named() -> None:
    from rouh import addressing

    was = addressing.at
    addressing.at = lambda kind, name: types.SimpleNamespace(title="Oven repairs") if name == "chat-check" else None
    try:
        with _phones([PHONE]):
            said = _push(title="About the oven")
    finally:
        addressing.at = was
    expect('the chat "Oven repairs" (/chat/chat-check)' in said, f"it does not name the chat: {said}")


@check("own_push", "the same push twice goes once, and one can be sent without a sound",
       "the same words to the same place within ten minutes go once; quiet is not loud", needs_db=True)
def once_and_quiet() -> None:
    with _phones([PHONE]) as went:
        _push(title="Post is here")
        said = _push(title="Post is here")
        expect(len(went) == 1 and said.startswith("Not sent again"), f"sent {len(went)} times: {said}")
        loud = went[-1]
        _push(title="Later is fine", quiet=True)
        expect(went[-1] != loud and loud["level"] != went[-1]["level"],
               f"quiet and loud are the same: {loud['level']} {went[-1]['level']}")


@check("own_push", "nobody else's work can push the owner's phone",
       "the tool is held back from a contact's email case and refused to a trusted contact's job")
def held_back() -> None:
    from rouh import job_policy, mail_turn

    expect("push_notification" in mail_turn.NEVER_IN_CASE, "a contact's email case may push")
    got = job_policy.decide("push_notification", {}, job_policy.CONTACT)
    expect(got.verdict == job_policy.REFUSE, f"a contact's job may push: {got}")


@check("own_push", "a request for the phone goes to the phone, never to a Mac or a browser seen later",
       "with a Mac, a browser and a phone paired and the phone seen longest ago, the phone is taken; with no phone "
       "paired nothing is asked of the Mac; an approved write wakes the phone as one it may do by itself, "
       "and its words are kept to the byte")
def the_phone_is_a_phone() -> None:
    from rouh import decisions, mobile, mobile_commands

    recs = {i: {"id": i, "user_id": WHO[0], "org_id": WHO[1], "platform": p, "state": mobile.PAIRED,
                "last_seen_at": seen, "cmd_pub": "x"}
            for i, p, seen in (("check-phone", "ios", 100), ("check-mac", "macos", 900), ("check-web", "chrome", 800))}
    was = (mobile._ids, mobile._device, mobile_commands._sign)
    mobile._ids, mobile._device = lambda *_a: list(recs), recs.get
    mobile_commands._sign = lambda *_a: "sig"
    try:
        got = mobile_commands.pick_phone(*WHO)
        expect(got["id"] == "check-phone", f"the phone's request went to {got['platform']}")
        phone = recs.pop("check-phone")
        try:
            got = mobile_commands.pick_phone(*WHO)
        except mobile.Refused as exc:
            expect("No phone is signed in" in exc.words, f"with no phone it says: {exc.words}")
        else:
            expect(False, f"with no phone paired the request went to {got['platform']}")
        cmd = {"id": "c", "name": "calendar.add", "args": {}, "created_at": 1, "expires_at": 9e9,
               "state": mobile_commands.APPROVED, "approval": {"choice": "yes"}}
        woken = json.loads(mobile_commands._body_of(phone, cmd, wake=True)["body"])
        expect(woken.get("mode") == "allow" and woken.get("approval"), "an approved event is left undone by the phone")
        shown = json.loads(mobile_commands._body_of(phone, cmd)["body"])
        expect("mode" not in shown, "a command the person must see says it may be done without them")
        title, question = mobile_commands.write_words("calendar.add", {"title": "A  test", "notes": ""})
        kept = decisions._fields_of(decisions.Ask(source_id="c", key="k", title=title, question=question, signed=True))
        expect((kept["title"], kept["question"]) == (title, question),
               "the words approved are kept other than the phone builds them, and it refuses the event")
        expect(mobile._decision_path({"id": 7, "source": "phone"}) == "/decisions/7?on=phone",
               "a tap on a phone's approval opens a page, and no page can approve it")
    finally:
        mobile._ids, mobile._device, mobile_commands._sign = was


@check("own_push", "an Android phone is asked only what an Android app may give, in an Android phone's words",
       "task 218, step 218-07: Google Play lets the app read neither the address book nor the place in the background, "
       "and an Android phone was asked for Face ID and Apple Reminders")
def an_android_phone_is_not_an_iphone() -> None:
    from rouh import mobile_commands as mc

    droid, iphone = {"platform": "android"}, {"platform": "ios"}
    got = mc.catalog_of(droid)
    expect(not {"reminders.list", "reminders.add", "motion.activity", "location.watch", "photos.latest"} & set(got),
           f"an Android phone is offered {sorted(got)}")
    expect(set(mc.catalog_of(iphone)) == set(mc.PHONE_COMMANDS), "the iPhone's commands changed")
    expect(not any("Face ID" in c["words"] or "Apple" in c["words"] for c in got.values()), "an Android phone reads of Face ID")
    expect(mc.modes_of("contacts.search", droid) == (mc.OFF, mc.ASK) and mc.ALLOW in mc.modes_of("contacts.search", iphone),
           "a contact on Android may be set to be sent without the person picking it")
    title, question = mc.write_words("calendar.add", {"title": "Lunch"}, "android")
    expect(title == "Add to your phone calendar: Lunch" and question == mc.write_words("calendar.add", {"title": "Lunch"})[1],
           f"an Android phone's approval reads {title!r}")
    expect(mc.write_words("calendar.add", {"title": "Lunch"})[0] == "Add to your iPhone calendar: Lunch",
           "the iPhone's approval changed its words, and the app refuses what it does not build itself")


@check("own_push", "a write that waits for Face ID is loud, on the screen, and named by its number",
       "the owner, 26 December 2026: \"No notification came\": the push had no loudness, so a Focus hid it; nothing on "
       "Rouh's screen said it; and it was called Decision 612, which was the row of Decision 609", needs_db=True)
def a_phone_write_is_seen() -> None:
    from django.db import connection

    from rouh import decisions, mobile, mobile_commands as mc, notices

    who = _who()
    with connection.cursor() as q:
        q.execute("select setval(pg_get_serial_sequence('decisions','id'), "
                  "(select coalesce(max(id), 0) + 40 from decisions))")
    now = time.time()
    cmd = {"id": "check-write-1", "device_id": PHONE["id"], "user_id": str(who.user_id), "org_id": str(who.org_id),
           "platform": "ios", "device_name": "Check", "name": "calendar.add", "mode": "ask", "created_at": now,
           "expires_at": now + 900, "state": mc.APPROVAL,
           "args": {"title": "Check", "start": "2026-12-27T10:00:00+02:00", "end": "2026-12-27T11:00:00+02:00"}}
    was = mc.approvals_waiting
    mc._save(cmd)
    mc._remember(PHONE["id"], cmd["id"])
    mc.approvals_waiting = lambda _who: [mc._get(cmd["id"])]
    try:
        with _phones([PHONE]) as went:
            got = mc._ask_approval(who, cmd)
            d = decisions.get(who, int(got["decision_id"]))
            expect(len(went) == 1, f"the phone was sent {len(went)} pushes for one approval")
            expect(went[0]["level"] == "time_sensitive", f"it is {went[0].get('level')!r}, which a Focus hides")
            expect(went[0]["path"] == f"/decisions/{d['id']}?on=phone", f"a tap opens {went[0]['path']!r}")
            expect("10:00" in went[0]["body"] and "T10:00" not in went[0]["body"], f"its time reads {went[0]['body']!r}")
        row = notices._model().objects.get(decision_id=d["id"])
        expect(row.state == notices.NEW and row.phone == notices.SENT and row.link == f"/decisions/{d['number']}",
               f"on the screen it is {row.state}, {row.phone}, {row.link}")
        said = mc.said_for_tool(mc.shown(got))
        expect(f"Decision {d['number']}" in said and str(d["id"]) not in said, f"it is called by its row: {said}")
        here = mc.approval_here(PHONE)
        expect(here and here["id"] == d["id"], f"Rouh open on the phone is told {here}")
    finally:
        mc.approvals_waiting = was
        mc._update(cmd["id"], state=mc.DECLINED)


def _asks_in(secret: str, platform: str) -> dict:
    """What a device sends with a one-time code: three keys of its own, and a proof made by the first."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec

    from rouh import mobile

    made = [ec.generate_private_key(ec.SECP256R1()) for _ in range(3)]
    device, approval, box = (mobile.b64u(mobile._public_raw(k.public_key())) for k in made)
    said = "\n".join(["rouh-pair-v1", secret, device, approval, box])
    return {"v": 1, "secret": secret, "platform": platform, "name": f"Check {platform}", "device_key": device,
            "approval_key": approval, "box_key": box,
            "proof": mobile.b64u(made[0].sign(said.encode(), ec.ECDSA(hashes.SHA256())))}


@check("own_push", "signing in on a phone is all it takes, and removing the phone ends that sign-in",
       "the owner, 26 December 2026: \"If I sign in on my phone, it's my phone. Signing in should be enough\": the "
       "phone is in at once, its page's sign-in is the phone's own, a removed phone does not come back by itself, "
       "a code works once, and a Mac still waits for its Confirm")
def signing_in_is_enough() -> None:
    from importlib import import_module
    from urllib.parse import parse_qs, urlsplit

    from django.conf import settings

    from rouh import mobile, mobile_relay

    def code(session=""):
        link = mobile.start_pairing(*WHO, "https://check.example", "Check", session)["link"]
        return parse_qs(urlsplit(link).query)["s"][0]

    Store = import_module(settings.SESSION_ENGINE).SessionStore
    was, mobile_relay.tie_later = mobile_relay.tie_later, lambda _rec: None
    signed, other = Store(), Store()
    for page, whose in ((signed, str(WHO[0])), (other, "somebody-else")):
        page.create()
        page["_auth_user_id"] = whose
        page.save()
    try:
        first = code(signed.session_key)
        got = mobile.pair(_asks_in(first, "ios"))
        phone = got["device_id"]
        expect(got["state"] == mobile.PAIRED, f"a phone signed in on is left {got['state']}")
        expect(Store(signed.session_key).get("mobile_device") == phone, "its page's sign-in is not the phone's")
        expect(mobile.session_ok(phone), "its page's sign-in does not hold")
        try:
            mobile.pair(_asks_in(first, "ios"))
        except mobile.Refused as exc:
            expect(exc.status == 409, f"a code used twice is answered {exc.status}")
        else:
            expect(False, "a code let a second phone in")
        mobile.revoke(*WHO, phone)
        expect(not mobile.session_ok(phone), "a removed phone's page stays signed in")
        mobile.pair(_asks_in(code(other.session_key), "ios"))
        expect(not Store(other.session_key).get("mobile_device"), "another person's sign-in was tied to a phone")
        mac = mobile.pair(_asks_in(code(), "macos"))
        expect(mac["state"] == mobile.WAITING, "a Mac came in without its Confirm")
    finally:
        mobile_relay.tie_later = was
        signed.delete()
        other.delete()
        for i in mobile._ids(*WHO):
            mobile._drop(mobile.DEVICE + i)
        mobile._drop(mobile._list_key(*WHO))
