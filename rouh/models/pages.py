"""Workspace pages: their links and who they are shared with, comments, highlights, explained passages,
sources, a page's own settings, the versions a reader may switch between, and where a page is
(`rouh/sharing.py`, `rouh/comments.py`, `rouh/highlights.py`, `rouh/definitions.py`,
`rouh/source_check.py`, `rouh/pagestate.py`, `rouh/share_ends.py`, `rouh/pagehistory.py`,
`rouh/pageplaces.py`).
"""
from django.db import models


# --- public pages (`rouh/sharing.py`) ----------------------------------------


class PublicPage(models.Model):
    """A workspace page's one link, `/p/<token>`. The token is the key.

    ``public`` is whether anybody with the link can read it. When it is not,
    the row and its token are kept, so the link stays the same and lets in
    only the owner and the people the page is shared with (`PageGuest`).
    ``role`` is what a visitor may do with it: ``view`` reads it and nothing
    more, ``edit`` gets Ask AI on it, which answers and changes the page.
    """

    token = models.TextField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    rel = models.TextField()
    title = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    role = models.TextField(default="view", db_default="view")
    public = models.BooleanField(default=True, db_default=True)

    class Meta:
        db_table = "public_pages"
        indexes = [models.Index(fields=["user_id", "-created_at"], name="public_pages_mine")]
        constraints = [
            models.UniqueConstraint(fields=["user_id", "rel"], name="public_pages_one"),
        ]


class PageGuest(models.Model):
    """One permission: one person's level on one thing of the owner's, by their email address.

    The one record every check reads (`rouh/task_access.py`), since 21 October 2026: a page
    shared with them, or a quest, a goal, a task or a step (``rel`` "_task/<folder>"), at a
    level ``role`` - read ("view") < edit < decide, each including the ones before it. A
    record on a quest reaches its goals, a goal or a task its steps and pages; the most
    specific record wins, so one lower down may narrow what it inherits. Decide is only ever a
    trusted contact's, and money, deleting, publishing, sending, signing or committing the
    owner, and changes to Rouh itself are never part of any level (DELEGATION.md). Until then a
    trusted contact's authority to decide was a table of its own (`delegations`), which
    migration 0197 moved here.

    ``user_id`` and ``org_id`` are the owner's, and every query the owner makes
    names both. ``guest_id`` is the account the address belongs to, once there
    is one: blank until the person registers from the invitation, or filled in
    at once when an account with that address already exists.

    ``token`` is the page's address for that one person (``/shared/<token>``)
    and the invitation's (``/join/<token>``). It is a secret like a public
    page's, and it is not enough on its own: the page answers only somebody
    signed in with that address.
    """

    token = models.TextField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    rel = models.TextField()
    title = models.TextField(blank=True, default="")
    email = models.TextField()
    #: ``view`` or ``edit``, as on a public page.
    role = models.TextField(default="edit")
    guest_id = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    #: When the invitation or the note went out, and what the mail service
    #: said when it did not.
    mailed_at = models.FloatField(null=True, blank=True)
    mail_error = models.TextField(blank=True, default="")
    #: Who keeps it: "" when a person chose it - the owner on the Share panel or on a trusted
    #: contact's page, or Rouh for whoever asked for the task (`rouh/requester_share.py`) -
    #: and "tick" when it is there because a column or a project above the task is ticked on
    #: the contact's page, which keeps it for as long as the tick stays (`rouh/task_access.py`).
    via = models.TextField(blank=True, default="", db_default="")
    #: A promise the owner approved, in words: work not made yet that Rouh may extend this
    #: record's level to once it is (`delegation.extend`), or "".
    pending = models.TextField(blank=True, default="", db_default="")
    #: Who gave it, when it came through May decide for: "owner", or "rouh" keeping a promise;
    #: "" for a share made on the Share panel or by Rouh for whoever asked for the task.
    granted_by = models.TextField(blank=True, default="", db_default="")
    #: Whether a change larger than a quick one, asked by this person, may run on the paid API by itself
    #: (`rouh/guest_requests.py`), counted against their monthly cap. Off unless the owner turns it on: off, such a
    #: request waits for the owner's approval, unless the person connected a Claude subscription of their own.
    large_on_api = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "page_guests"
        indexes = [models.Index(fields=["user_id", "org_id", "rel"], name="page_guests_page"),
                   models.Index(fields=["email"], name="page_guests_email")]
        constraints = [
            models.UniqueConstraint(fields=["user_id", "rel", "email"], name="page_guests_one"),
        ]


class RequesterShare(models.Model):
    """A task made for somebody outside, shared with them to edit, once (`rouh/requester_share.py`).

    One row per task per address, written the first time Rouh sees the task and
    shares it with the person who asked for it. It is what makes it once: a share
    Petar later stops, or turns to read, is never made again, and no second
    letter goes. ``task_id`` is the task's row, which keeps it through a move or
    a rename; ``folder`` is only where it was. ``outcome`` is what was done:
    ``shared`` (a new share, and the letter), ``upgraded`` (a share to read
    turned to edit), ``already`` (shared to edit before) or ``covered`` (a step
    of a task already shared with them to edit).
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    task_id = models.TextField()
    folder = models.TextField(blank=True, default="")
    email = models.TextField()
    outcome = models.TextField()
    #: The `page_guests` row it made or turned, when it did.
    token = models.TextField(blank=True, default="")
    #: Whether the letter went, and why not when it did not.
    mailed = models.BooleanField(default=False)
    mail_error = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "requester_shares"
        constraints = [
            models.UniqueConstraint(fields=["user_id", "org_id", "task_id", "email"],
                                    name="requester_shares_one"),
        ]


# --- comments pinned to a shared page (`rouh/comments.py`) ------------------


class PageComment(models.Model):
    """One comment thread, pinned to one element of one page.

    ``owner_id`` and ``org_id`` are the page owner's, the same pair a share
    of the page is kept under, and every query names both with ``rel``: the
    people a page is shared with read and write the owner's threads, never a
    set of their own. ``author_*`` is whoever started it.

    ``anchor`` is where on the page it is pinned: the element's place in the
    page, its tag and words, and the point clicked, as a share of the element
    and as a place on the page (for when the element has gone). ``snapshot``
    is the element as it looked when the comment was made, as plain markup
    with its styles written in, so a comment whose element was later removed
    can still show what it was about.
    """

    id = models.BigAutoField(primary_key=True)
    owner_id = models.TextField()
    org_id = models.TextField()
    rel = models.TextField()
    author_id = models.TextField()
    author_name = models.TextField(blank=True, default="")
    author_email = models.TextField(blank=True, default="")
    anchor = models.JSONField(default=dict)
    snapshot = models.TextField(blank=True, default="")
    created_at = models.FloatField()
    resolved_at = models.FloatField(null=True, blank=True)
    resolved_by = models.TextField(blank=True, default="")

    class Meta:
        db_table = "page_comments"
        indexes = [models.Index(fields=["owner_id", "org_id", "rel", "id"],
                                name="page_comments_page")]


class PageCommentMessage(models.Model):
    """One message in a comment thread: the first one, or a reply.

    ``mentions`` is who it tagged, as ``{"key", "name"}``, and for each
    whether the letter went (``mailed``) or why not (``why``).
    """

    id = models.BigAutoField(primary_key=True)
    thread = models.ForeignKey(PageComment, on_delete=models.CASCADE, db_column="thread_id",
                               related_name="messages")
    owner_id = models.TextField()
    org_id = models.TextField()
    author_id = models.TextField()
    author_name = models.TextField(blank=True, default="")
    author_email = models.TextField(blank=True, default="")
    body = models.TextField()
    mentions = models.JSONField(default=list)
    created_at = models.FloatField()
    edited_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "page_comment_messages"
        indexes = [models.Index(fields=["thread", "id"], name="page_comment_msgs_thread"),
                   models.Index(fields=["author_id", "created_at"],
                                name="page_comment_msgs_author")]


# --- passages highlighted on a page (`rouh/highlights.py`) -------------------


class PageHighlight(models.Model):
    """One passage of one page, painted in one colour by one reader.

    ``owner_id``, ``org_id`` and ``rel`` are the page as its owner has it,
    the three a share and a comment are kept under, so a highlight follows the
    page when its folder moves (`pageplaces._repoint`). ``user_id`` is who
    made it: every reader of the page sees it, and only they may change it.

    ``anchor`` is the passage as the page found it: its words, a few words
    either side of them, and where it starts in the page's text, which is
    enough to find it again after the page around it has changed.
    """

    id = models.BigAutoField(primary_key=True)
    owner_id = models.TextField()
    org_id = models.TextField()
    rel = models.TextField()
    user_id = models.TextField()
    colour = models.TextField()
    anchor = models.JSONField(default=dict)
    created_at = models.FloatField()

    class Meta:
        db_table = "page_highlights"
        indexes = [models.Index(fields=["owner_id", "org_id", "rel", "user_id", "id"],
                                name="page_highlights_page")]


# --- passages explained in place on a page (`rouh/definitions.py`) ----------


class PageDefinition(models.Model):
    """One passage of one page, explained in the light of the page around it.

    Kept under the page as its owner has it, as a highlight is (``owner_id``,
    ``org_id``, ``rel``), so it follows the page when its folder moves.
    ``user_id`` is who pressed Define: every reader of the page sees the
    passage underlined and its explanation, and only they may explain it
    again or take it off. ``anchor`` is the passage as the page found it,
    in the same shape as a highlight's. ``text`` is the explanation and
    ``model`` the model that wrote it.
    """

    id = models.BigAutoField(primary_key=True)
    owner_id = models.TextField()
    org_id = models.TextField()
    rel = models.TextField()
    user_id = models.TextField()
    anchor = models.JSONField(default=dict)
    text = models.TextField(default="")
    model = models.TextField(default="")
    created_at = models.FloatField()

    class Meta:
        db_table = "page_definitions"
        indexes = [models.Index(fields=["owner_id", "org_id", "rel", "id"],
                                name="page_definitions_page")]


# --- a page's sources, checked against what it says (`rouh/source_check.py`) --


class PageSourceCheck(models.Model):
    """Every footnoted source of one page, read against what the page says it says.

    One row a page and owner. ``sources`` is the page's sources in footnote
    order, each ``{n, url, title, claims, key, verdict, quote, why, at, model}``;
    ``key`` is the address and the sentences it is cited for, so a source is
    read again only when one of them changes. ``fp`` is all the keys at once,
    and ``state`` is ``asked`` from his press on Check sources until every
    source has a verdict, then ``done``. A ``checking`` row is from before
    17 October 2026, when pages were checked by themselves, and is never
    carried on unless he asks.
    """

    id = models.BigAutoField(primary_key=True)
    user_id = models.TextField()
    org_id = models.TextField()
    rel = models.TextField()
    title = models.TextField(default="")
    fp = models.TextField(default="")
    state = models.TextField(default="checking")
    total = models.IntegerField(default=0)
    sources = models.JSONField(default=list)
    checked_at = models.FloatField()

    class Meta:
        db_table = "page_source_checks"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "rel"],
                                               name="page_source_checks_page")]


class PageRead(models.Model):
    """One visit of the owner to one page of the workspace, with the page's words as they were, kept
    by the gene Since you last read it from 27 October 2026 until Petar rejected it on 22 December
    2026. Nothing reads or writes these rows now: the table stays so that what was kept is not lost.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    rel = models.TextField()
    text = models.TextField(default="")
    fp = models.TextField(default="")
    first_at = models.FloatField()
    seen_at = models.FloatField()
    told_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "page_reads"
        indexes = [models.Index(fields=["org_id", "user_id", "rel", "-seen_at"],
                                name="page_reads_whose")]


# --- a page's own settings (`rouh/pagestate.py`) ----------------------------


class PageState(models.Model):
    """What one person chose on one page of the workspace, kept for the page itself.

    A page is sandboxed and can keep nothing of its own, so it hands its settings
    to Rouh's page around it, which saves them here (`rouh/pagestate.py`). One row
    a person a page: ``settings`` is the page's own keys and their values, and
    ``rel`` follows the page when its folder moves (`pageplaces._repoint`).
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    rel = models.TextField()
    settings = models.JSONField(default=dict)
    updated_at = models.FloatField()

    class Meta:
        db_table = "page_states"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "rel"],
                                               name="page_states_one")]


class PageSharedList(models.Model):
    """One list on one workspace page that everybody who may change the page shares.

    `PageState` is one person's; this is the page's own, for a page that asks for it
    in its head (`rouh/sharedlist.py`, task 149, step 149-04: Petar, "my brother sees
    his words, I see mine. this needs to share a common db"). ``items`` is the list,
    ``answers`` what was found out about its entries (such as a domain's .ai and .com),
    ``removed`` every entry taken off, with who and when, and ``log`` each change.
    Changed one entry at a time under a row lock, and ``version`` counts the changes,
    so two people adding at once never overwrite each other.
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    rel = models.TextField()
    key = models.TextField()
    items = models.JSONField(default=list)
    answers = models.JSONField(default=dict)
    removed = models.JSONField(default=list)
    log = models.JSONField(default=list)
    version = models.BigIntegerField(default=0)
    updated_at = models.FloatField()

    class Meta:
        db_table = "page_shared_lists"
        constraints = [models.UniqueConstraint(fields=["org_id", "rel", "key"],
                                               name="page_shared_lists_one")]


# --- A share that ends by itself (`rouh/share_ends.py`) ---------------------


class ShareEnd(models.Model):
    """When one share by hand (`PageGuest`, by its ``token``) ends by itself.

    Set in the Share panel, beside the person, by the owner (``org_id``, ``user_id``); at
    ``ends_at`` the share is taken away the way Remove takes it away, and this row with it.
    """

    token = models.TextField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    rel = models.TextField()
    email = models.TextField()
    ends_at = models.FloatField()
    set_at = models.FloatField()

    class Meta:
        db_table = "share_ends"
        indexes = [models.Index(fields=["ends_at"], name="share_ends_when")]


# --- versions of part of a page (`rouh/pagehistory.py`), and which page a path is (`rouh/pageplaces.py`) ---


class PageOption(models.Model):
    """Part of a page that viewers may switch between versions of.

    Petar, 24 September 2026 (fr_b91369ea7ba2): "if I have a red button and
    make a change to make it orange, I decide whether this change should stay
    like this or have an options pop-up so other people can switch between red
    and orange." Kept beside the page rather than written into it: the page on
    disk holds the default and nothing else, and the switch is drawn over it
    (`rouh/static/askai/askai.js`).

    ``parts`` is JSON, one entry per element the change touched, each with the
    element's whole source in every version (``alts``). ``alts`` is JSON too,
    one entry per version: who made it, when, and what it is called.
    ``chosen`` is the version on disk, which is what everybody sees when the
    page opens. Anybody who can read the page may change it; the last one wins.
    """

    id = models.BigAutoField(primary_key=True)
    #: The organisation whose page this is.
    org_id = models.TextField()
    doc = models.TextField()
    #: The change it was kept from.
    edit_id = models.BigIntegerField()
    parts = models.TextField()
    alts = models.TextField()
    chosen = models.IntegerField(default=0)
    chosen_by = models.TextField(blank=True, default="")
    chosen_at = models.FloatField(null=True, blank=True)
    created_by = models.TextField()
    created_at = models.FloatField()
    removed_by = models.TextField(blank=True, default="")
    removed_at = models.FloatField(null=True, blank=True)
    #: Who made the default final, and when: the choice is decided, and the
    #: page says so to everybody who reads it (`pagehistory.decide`). NULL is
    #: still open.
    final_by = models.TextField(blank=True, default="")
    final_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "page_options"
        indexes = [models.Index(fields=["org_id", "doc", "id"], name="page_options_page")]


class PagePlace(models.Model):
    """Which page a path of the workspace is, by the object it sits in (`rouh/pageplaces.py`).

    A share, a person's share, a comment, Ask AI's threads, a page's history
    and its options all name their page by its path. ``object_id`` is the id
    in the ``.object.json`` of the nearest folder above the page, which a move
    carries along, and ``sub`` is where the page is inside that folder, so a
    path whose folder has moved is found again at the object's new place.

    One workspace per install (``config.assistant_repo``), so a path is the
    same page for everybody on it and the row is not anybody's in particular.
    """

    rel = models.TextField(primary_key=True)
    object_id = models.TextField()
    sub = models.TextField()
    seen_at = models.FloatField()
    #: When its owner last opened it on the canvas (`pageplaces.opened`), or
    #: None when nobody has since this was first kept, 1 October 2026.
    opened_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "page_places"
        indexes = [models.Index(fields=["object_id"], name="page_places_object")]
