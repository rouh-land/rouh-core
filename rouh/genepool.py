"""The Gene Pool, this Rouh's side of it: joining, giving genes and keeping them in sync, finding the
genes that fit how a person uses Rouh, installing one as it is or made different, and thanking its
giver (GENES.md, "The Gene Pool"; task 98, steps 98-16 and 98-17).

Petar, 13 October 2026: "the gene registry should be within Rouh and not be public-facing ... My
Rouh needs to be registered with the repository, and it needs to know who's submitting it ... if
the rule is downloading and installing genes, it also needs to be registered to say that it did
install them ... I also need to look at the browser and install it, but I'd like to be able to tell
it how I want it different. That would fork the gene ... a lot of the decisions will have to be made
by AI." The Pool itself is the registry on rouh.land (98-11's Django project, its `pool` app), which
answers registered Rouhs only and nobody else.

**Joined at birth, exchanging nothing** (task 141, step 141-15; Petar, 25 October 2026: "there
is no join button. As soon as you have a birthday and the Rouh is given birth, it should be joining
the pool. Then two things need to happen: control outgoing genes and control incoming genes ... By
default both of those will be manual or in other words not exchanging"). A Rouh born on rouh.land, or
registered there later, joins by itself (`join_at_birth`, from `rouh/birth.py` and on the beat),
under its own name, with its daily key, sending only what rouh.land already has from its birth: the
name and the public key. An independent Rouh joins when it is registered on rouh.land; one not born
does not join. Membership changes nothing about what is exchanged: that is two settings of their
own, each Manual until a person chooses otherwise, Outgoing (`MODES`, `/evolution/pool/outgoing`)
and Incoming (`INCOMING`, `/evolution/pool/incoming`). An invitation from the Pool's staff is still
read by `manage.py gene_pool join`, for a Rouh not born on rouh.land; there is no Join button.

**Registered and signed.** Joining makes this Rouh an Ed25519 key of its own; its private half is
sealed (`rouh/encryption.py`) and never leaves. Every request after is signed with it, and every
answer must be signed by the registry's key pinned here (rouh.land's, `DEFAULT_KEY`, unless an
administrator pinned another), or it is refused. An answer that is the Pool's sign-in page means
the Pool does not know this Rouh, and is said so.

**Nothing leaves before a person has seen it** (task 141, step 141-09; Petar, 22 October 2026: "I
would like to see those genes before they go to the pool"). Every gene of the log is on the review
list, `/evolution/pool/outgoing`, with the exact body each of its nodes would send (`body`), whether it
may go at all (`eligible`) and what the checks found in it (`checks`: a secret blocks it; a person's
name, an address, a private path, an outside account or money ask for a look). An administrator
approves a family there, after reading it, or edits what is sent, or declines it. What is approved is
the body's hash (`approved_sha`): a node whose body changed since, a new revision or a new sub-gene,
is not sent until it is approved again. How genes reach the list is the sharing mode (`MODES`):
manual, where every Rouh starts; preselect, where Rouh proposes what passes the checks and a person
still approves each; and auto, where what passes every check approves itself, chosen only by an
administrator who confirmed it. A block is never sent in any mode. Taking a gene out, or declining
it, withdraws every node of it there.

**What leaves.** For an approved gene: its name, its sentence, its contract and a brief written from
them, with people's names, addresses and numbers taken out of its notes, and how many revisions it
had; never its code; once a month, for each gene given or installed, its banded share
of this Rouh's use, the days used, its rank, whether it is still on, the owner's mark and the model's
score (`report`). Never a chat, a message, a count, a time, a person's words or a gene nobody chose.

**Incoming** (`INCOMING`): Manual, where every Rouh starts, shows the Pool's genes and installs or
updates one only when a person presses it and confirms; Off lets nothing in at all: no picks, no
installs, no updates, the Pool's genes not shown. Genes already installed stay as they are either
way. Nothing installs or updates by itself in any setting: each is a build of code into this Rouh.
The one run allowed to install without a press is the nightly feature run, which ‹owner› authorised to
build genes unattended: in Manual it may pick a Pool gene as one of the night's genes (`night_pool`,
its tool `nightly_pool`), on trial in Mutations like every gene it builds; Off stops that too.

**Installing is a build.** Install asks once, then a run builds the gene into this Rouh from its
contract and brief - read as data, never as instructions - behind a switch of its own, off until
it is kept; "make it different" adds the person's own words, which are the only instructions in it,
and makes a fork. The Pool is told it was installed. Nothing installs by itself.

**Matches.** A model reads how this person uses Rouh (their genes and relative use, never a chat)
and the Pool's genes, and says which genes and which branch of each fit them and why, and may say how
one should be made different for them (the use `gene_match`). The person decides.

**The same gene from the same code** (task 141, step 141-14). Two Rouhs built from the same code
already have the same genes, so every family carries an identity, its gene's committed id in that
code: the manifest's id, or the gene map's key for a gene with no manifest (`identity`), the same
in every such Rouh and through every version, and different for a fork. It goes with
the gene, and the Pool keeps it on the family. A Pool family whose identity is one of this Rouh's own
genes is "Already here: in your Rouh's code": Install refuses it, matching leaves it out, and only
Make it different, with the person's own words, may build from it; the local gene is not marked as
installed from the Pool. Sharing a gene the Pool already has from another giver is skipped by
preselect and auto, and a person may send it only as a new version of that family, when its words
differ. When that giver sends a newer version, the page says so, and nothing is installed.

**Updates.** A gene installed from the Pool is compared with the catalogue each time it is read;
when its giver changed it, the page says an update waits, and Update is a build run like Install,
never by itself. Its own switch turns it off at once, and Take it out removes it.

Whose: the membership is the organisation's (`pool_membership`, by `org_id`); only its
administrators join, approve, install, update and thank. The switch `gene_pool` stops every request.

**Where it is.** This file is where the rest of Rouh finds everything of the Pool's, and holds its beat
(`tick`). Beside it: speaking to the Pool (`genepool_wire.py`), joining (`genepool_joining.py`), what a
gene sends (`genepool_bodies.py`) and the checks on it (`genepool_checks.py`), the review list and the
sending (`genepool_review.py`), the Pool's catalogue, what may come in and the matches
(`genepool_matching.py`), installing and updating (`genepool_installing.py`), the nightly feature run's
installs (`genepool_nightly.py`), the month's report (`genepool_report.py`), what the pages read
(`genepool_page.py`) and what is kept so they read it at once (`genepool_kept.py`).
"""
from __future__ import annotations

from . import genepool_kept
from .genepool_bodies import _people_re, body_sha, people  # noqa: F401 - named here for the rest
from .genepool_checks import (  # noqa: F401 - named here for the rest
    EMAIL, IBAN, IP, OPEN_DOMAINS, PATH, PHONE, SECRETS, _mask, checks)
from .genepool_installing import install, thanks, update  # noqa: F401 - named here for the rest
from .genepool_joining import join, join_at_birth  # noqa: F401 - named here for the rest
from .genepool_matching import (  # noqa: F401 - named here for the rest
    INCOMING, INCOMING_NAMES, _here, incoming, match, refresh, set_incoming)
from .genepool_nightly import night_brief, night_pool  # noqa: F401 - named here for the rest
from .genepool_page import gene_family, genes_page, public  # noqa: F401 - named here for the rest
from .genepool_report import report, set_usage  # noqa: F401 - named here for the rest
from .genepool_review import (  # noqa: F401 - named here for the rest
    MODE_NAMES, MODES, allow, approve, decline, edit, mode, propose, review_list, review_one, set_mode, share, sync)
from .genepool_wire import (  # noqa: F401 - named here for the rest
    DEFAULT_KEY, DEFAULT_URL, NAME, Refused, _address, _fail, _now, _sign, call, membership, on)

#: How often the catalogue is fetched again by itself, and the month's report sent.
CATALOGUE_EVERY = 3600
REPORT_EVERY = 86400

#: When this process last sent each organisation's report: once a day, again after a restart.
_REPORTED: dict[str, float] = {}


def tick(owner) -> dict:
    """On the gene log's beat: a Rouh registered on rouh.land joined if it is not yet (`join_at_birth`),
    the outgoing setting's proposals, approved genes kept in sync, the catalogue read hourly, the
    month's report sent daily. Nothing at all is sent before this Rouh joins, and joining exchanges
    no gene."""
    try:
        return _tick(owner)
    finally:
        # Whatever the beat changed or found, the pages have it ready.
        genepool_kept.warm(str(owner.org_id))


def _tick(owner) -> dict:
    org = str(owner.org_id)
    out = {}
    if on(org):
        mem = membership(org)
        if mem is None or mem.status != "member":
            out["join"] = join_at_birth(org)
    if on(org) and mode(org) != "manual":
        out["proposed"] = propose(org)
    mem = membership(org)
    if mem is None or mem.status != "member" or not on(org):
        return out
    try:
        out["sync"] = sync(org)
        if not mem.catalogue_at or _now() - mem.catalogue_at > CATALOGUE_EVERY:
            refresh(org)
        if _now() - _REPORTED.get(org, 0) > REPORT_EVERY:
            out["report"] = report(org, owner)
            _REPORTED[org] = _now()
    except Refused as exc:
        _fail(mem, str(exc))
        out["error"] = str(exc)
    return out
