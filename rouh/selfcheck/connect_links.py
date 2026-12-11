"""Connect links and trust levels, checked (task 189, 11 December 2026).

Petar: "a failed attempt shouldn't be using up the link". A single-use connect link is spent only by
a connection that completed: a card that does not pass the check, a link made for another Rouh, or an
error half way leaves it unused, with the failure written on it for its person to see.

And Known is at most a commenter in a live space: editing comes with Colleague (never in the Personal
silo), Family (never in the Work silo) or Delegate (`trust.most_role`).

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


@check("connect_links", "Known comments and never edits in a live space",
       "editing needs Colleague (not in Personal), Family (not in Work) or Delegate")
def known_never_edits() -> None:
    from rouh.link import trust

    expect(trust.most_role("known", "work", "work") == "commenter", "Known may edit a Work space")
    expect(trust.most_role("known", "personal", "") == "commenter", "Known may edit a Personal space")
    expect(trust.most_role("stranger", "", "") == "commenter", "a Stranger may edit")
    expect(trust.most_role("colleague", "work", "work") == "editor", "a Colleague cannot edit at Work")
    expect(trust.most_role("colleague", "personal", "personal") == "", "a Colleague reaches Personal")
    expect(trust.most_role("family", "personal", "personal") == "editor", "Family cannot edit in Personal")
    expect(trust.most_role("family", "work", "work") == "", "Family reaches Work")
    expect(trust.most_role("family", "work", "personal") == "", "silos do not stay apart")
