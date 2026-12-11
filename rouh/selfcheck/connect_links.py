"""Connect links and trust levels, checked (task 189, 11 December 2026).

Petar: "a failed attempt shouldn't be using up the link". A single-use connect link is spent only by
a connection that completed: a card that does not pass the check, a link made for another Rouh, or an
error half way leaves it unused, with the failure written on it for its person to see.

And what a connection may do is its abilities and silos, ticked by the person (11 December 2026, in
place of five named levels): editing only with Edit, only in a silo it was given; a row made before
keeps exactly what its level gave it (`trust.most_role`, `trust.can_of`).

Every name here is made up. Nothing reaches a service.
"""
from __future__ import annotations

import contextlib
import hashlib
import secrets
import time
from types import SimpleNamespace
from unittest import mock

from . import check, expect

ORG = "org-check-links"


@contextlib.contextmanager
def _link():
    from rouh.models import LinkInvite, LinkPeer

    token = secrets.token_urlsafe(24)
    row = LinkInvite.objects.create(org_id=ORG, token_hash=hashlib.sha256(token.encode()).hexdigest(), trust="family",
                                    silo="personal", created_at=time.time(), expires_at=time.time() + 86400)
    try:
        yield token, (lambda: LinkInvite.objects.get(id=row.id))
    finally:
        LinkInvite.objects.filter(org_id=ORG).delete()
        LinkPeer.objects.filter(org_id=ORG).delete()


@check("connect_links", "a failed attempt never uses up a connect link",
       "a refused card, a link made for another Rouh and an error half way each leave the link unused, "
       "with the failure written on it", needs_db=True)
def failed_attempt_keeps_link() -> None:
    from rouh.link import card as _card
    from rouh.link import limits, peers
    from rouh.models import LinkInvite, LinkPeer

    head = {"from": "brave-otter", "from_key": "K"}
    part = {"label": "brave-otter", "name": "Brave Otter", "tag": "ab12", "address": "https://brave-otter.example",
            "daily_key": "K", "link_key": "L"}
    with _link() as (token, inv):
        ctx = SimpleNamespace(org=ORG, peer=None, head=head)
        try:
            peers._hello(ctx, {"card": {"not": "a card"}, "invite": token})
            expect(False, "a card that does not pass the check was let in")
        except limits.No:
            pass
        expect(inv().used_at is None, "a refused card used up the link")
        expect(inv().failed_at and "its Rouh" in inv().failed_why, "the refused try was not written on the link")

        with mock.patch.object(_card, "check", return_value=part), \
                mock.patch.object(LinkPeer.objects, "update_or_create", side_effect=RuntimeError("stand-in failure")):
            try:
                peers._hello(ctx, {"card": {}, "invite": token})
                expect(False, "the stand-in failure did not happen")
            except RuntimeError:
                pass
        expect(inv().used_at is None, "an error half way used up the link")

        LinkInvite.objects.filter(id=inv().id).update(for_label="someone-else")
        with mock.patch.object(_card, "check", return_value=part):
            try:
                peers._hello(ctx, {"card": {}, "invite": token})
                expect(False, "a link made for another Rouh was let in")
            except limits.No:
                pass
        expect(inv().used_at is None, "a link made for another Rouh was used up by the wrong one")


@check("connect_links", "A connection edits only with Edit, only in a silo it was given",
       "abilities and silos are what the code checks; an older row keeps what its level gave")
def abilities_and_silos() -> None:
    from rouh.link import trust

    def row(**kw):
        return SimpleNamespace(**{"trust": "known", "silo": "", "can": [], "silos": [], **kw})

    expect(trust.closed(["decide"]) == list(trust.ABILITIES), "Decide for you does not bring what it needs")
    expect(trust.closed([]) == ["watch"], "a connection may not even watch")
    known = row(can=["watch", "comment", "status", "propose"], silos=["work"])
    expect(trust.most_role(known, "work") == "commenter", "Comment without Edit may edit")
    expect(trust.most_role(known, "personal") == "", "a connection reaches a silo it was not given")
    expect(trust.most_role(known, "") == "commenter", "a space in no silo is closed to a connection")
    editor = row(can=["edit"], silos=["work", "personal"])
    expect(trust.most_role(editor, "personal") == "editor", "Edit in a given silo cannot edit")
    expect(trust.most_role(row(can=["watch"], silos=["work"]), "work") == "viewer", "Watch alone may comment")
    expect(not trust.may_send(trust.can_of(known), "grant.decide"), "a Rouh without Decide may decide")
    expect(trust.may_send(["decide"], "grant.decide"), "Decide for you may not decide")
    expect(not trust.may_send(["comment"], "meeting.ask"), "a Rouh without free or busy may ask for it")
    expect(not trust.may_send(["status"], "space.invite"), "a Rouh without Propose may ask you into a space")
    # Rows made before the abilities keep what their level gave them.
    expect(trust.most_role(row(trust="known"), "work") == "commenter", "an old Known row may edit")
    expect(trust.most_role(row(trust="colleague"), "personal") == "", "an old Colleague row reaches Personal")
    expect(trust.most_role(row(trust="family", silo="personal"), "personal") == "editor", "an old Family row cannot edit")
    expect(trust.most_role(row(trust="family"), "work") == "", "an old Family row reaches Work")
    expect(trust.most_role(row(trust="stranger"), "") == "commenter", "an old Stranger row may edit")
    expect(trust.level_of(["edit"], ["personal"]) == "family", "the level told to an older Rouh is wrong")
