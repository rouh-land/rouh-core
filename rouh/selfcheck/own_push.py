"""A push Rouh sends itself (`push_notification`, `rouh/notice_push.py`): it says honestly whether a phone took
it, leads where it was told to, and never where it should not.

Petar, 25 December 2026: "Push should be a channel you own and control". A tool that says "sent" for a push no
phone took, or a press that opens nothing, would make that channel worse than none, so both are held here.
The phone, its owner and the words are made up, and nothing is sent: the relay's answer is stood in for.
"""
from __future__ import annotations

import asyncio
import contextlib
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
    expect(not said.startswith("Sent") and "no phone is paired" in said, f"with no phone it was said as: {said}")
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
