"""What a gene would send to the Gene Pool, to the byte: its family, the people's names taken out of its
words, its brief, the body itself (`body`) and the hash a person approves (`body_sha`), and the
identity a family carries across Rouhs (`identity`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re

from .genepool_checks import EMAIL, OPEN_DOMAINS, PHONE
from .genepool_wire import _cut, _m

log = logging.getLogger("rouh.genepool")

#: Words that are a name's first word too often to be a person (`people`).
NOT_NAMES = {"rouh", "the", "owner", "admin", "test", "tester", "general", "default", "user"}


def _family(root) -> list:
    """A family, every node after its parent, so a parent always reaches the Pool first."""
    # bounded: one gene's family, itself and the sub-genes it grew
    rows = list(_m().GeneLogGene.objects.filter(org_id=root.org_id, root_id=root.id).order_by("made_at", "id"))
    kids: dict = {}
    for x in rows:
        kids.setdefault(x.parent_id, []).append(x)
    out, todo = [], list(kids.get(None, []))
    while todo:
        x = todo.pop(0)
        out.append(x)
        todo[0:0] = kids.get(x.id, [])
    return out + [x for x in rows if x not in out]


def people(org: str) -> list[str]:
    """The names a shared gene must not carry: this organisation's people and their trusted contacts,
    longest first, so a full name is found before its first word."""
    m = _m()
    names = set()
    try:
        from .models import Organisation, User

        # bounded: the people with an account on this Rouh
        for first, last in User.objects.filter(org_id=org).values_list("first_name", "last_name"):
            full = f"{first or ''} {last or ''}".strip()
            names.update(x for x in (full, first, last) if x)
        o = Organisation.objects.filter(id=org).first()
        if o is not None and getattr(o, "name", ""):
            names.add(o.name)
    except Exception:  # noqa: BLE001 - a missing table is no names, said by the checks finding none
        log.exception("reading the people of %s for the pool's checks", org)
    try:
        for name in m.TrustedContact.objects.filter(org_id=org).exclude(name="").values_list("name", flat=True)[:2000]:
            name = " ".join(str(name).split())
            names.add(name)
            names.add(name.split(" ")[0])
    except Exception:  # noqa: BLE001
        log.exception("reading the contacts of %s for the pool's checks", org)
    keep = [x for x in names if len(x) >= 3 and x.lower() not in NOT_NAMES and x[:1].isupper()]
    return sorted(keep, key=lambda x: (-len(x), x))


def _people_re(names: list[str]):
    if not names:
        return None
    return re.compile(r"(?<![\w‹])(?:" + "|".join(re.escape(x) for x in names[:3000]) + r")(?![\w›])")


def scrub(text: str, names_re) -> str:
    """A giver's notes with people's names, addresses and numbers taken out (131-05, needed change 3)."""
    text = EMAIL.sub(lambda mm: mm.group(0) if OPEN_DOMAINS.search(mm.group(0).split("@")[1]) else "‹an address›", text)
    text = PHONE.sub("‹a number›", text)
    if names_re is not None:
        text = names_re.sub("‹someone›", text)
    return text


def owner_names() -> list[str]:
    """The owner's names as they are taken out of what leaves (`_unnamed`), the whole name first."""
    try:
        from . import owner as owner_mod

        found = owner_mod.resolve(None)
        return [x for x in ((found.full_name, found.name) if found is not None else ()) if x and len(x) >= 3]
    except Exception:  # noqa: BLE001 - the people's names still go (`scrub`)
        return []


def _unnamed(text, names_re, mine: list[str] | None = None) -> str:
    """Words that leave for the Pool with the owner said as "the owner" and anyone else as ‹someone›,
    and the old name of the owner's tool (notify_petar) as its name now. `mine` is `owner_names()`
    when the caller has read it already, for many bodies at once."""
    text = str(text or "").replace("notify_petar", "notify_owner")
    for x in owner_names() if mine is None else mine:
        text = re.sub(r"(?<![\w‹])" + re.escape(x) + r"(?![\w›])", "the owner", text)
    return scrub(text, names_re) if names_re is not None else text


#: How many of a gene's newest versions its brief names.
BRIEF_REVISIONS = 12


def brief_of(n, root, family, names_re=None, revs: list | None = None) -> str:
    """What a Rouh that installs it is handed: the gene in its giver's words and contract, and what
    was built on it, with people taken out of the notes. Never a chat, a message, code or anything private.
    `revs` is what was built on it, newest first, when the caller has read it already."""
    c = n.contract or {}
    t = c.get("touches") or {}
    lines = [f"{n.name}: {n.sentence or c.get('what', '')}", f"Where it appears: {c.get('where') or 'not said'}"]
    for k, label in (("permissions", "What it may do"), ("accounts", "Outside accounts"), ("tables", "Tables"),
                     ("jobs", "Scheduled work")):
        if t.get(k):
            lines.append(f"{label}: " + "; ".join(t[k]))
    lines.append(f"How to remove it: {c.get('remove') or 'not said'}")
    if n.uses:
        lines.append("What counts as using it: " + json.dumps(n.uses, ensure_ascii=False))
    if revs is None:
        # Its family named too: that is what the events are indexed by, and without it each gene's
        # question read the whole history, 28 ms a time on 218,000 events (30 December 2026).
        revs = list(_m().GeneLogEvent.objects.filter(org_id=n.org_id, root_id=n.root_id or n.id, gene_id=n.id,
                                                     kind="revision")
                    .order_by("-at", "-id").values_list("detail", flat=True)[:BRIEF_REVISIONS])
    if revs:
        lines.append("What its giver built on it, newest first: "
                     + " | ".join(scrub(_cut(r, 160), names_re) for r in revs))
    return "\n".join(lines)[:4000]


def body(n, root, family, names_re=None, *, revs: list | None = None, mine: list[str] | None = None) -> dict:
    """Exactly what this node would send to the Pool: the log's own words, or the person's edits.
    `revs` and `mine` are `brief_of`'s and `_unnamed`'s, read once by a caller with many nodes."""
    edit = n.pool_edit or {}
    by_id = {x.id: x for x in family}
    # The owner's name and the other people's are taken out of every word that leaves, not only out of
    # the revision notes: until 15 December 2026 a gene's own sentence and contract went as they were, and
    # four genes in the Pool named the Creator Rouh's owner (185-09, reading rouh.land).
    out = {"key": n.key, "name": _cut(edit.get("name") or n.name, 160),
           "sentence": _cut(_unnamed(edit.get("sentence") or n.sentence, names_re, mine), 600), "contract": n.contract or {},
           "brief": _unnamed(str(edit.get("brief") or brief_of(n, root, family, names_re, revs)), names_re, mine)[:4000],
           "revisions": n.revisions}
    parent = by_id.get(n.parent_id)
    if parent is not None:
        out["parent_key"] = parent.key
    else:
        if (n.pool_origin or {}).get("node") and n.origin == "fork":
            out["fork_of"] = n.pool_origin["node"]
        if identity(n):
            out["identity"] = identity(n)
    return out


def body_sha(b: dict) -> str:
    return hashlib.sha256(json.dumps(b, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


#: What a gene's committed id looks like: a manifest's file name, or a key of `rouh/genes/owners.json`.
GENE_ID = re.compile(r"^[a-z][a-z0-9.-]{1,80}$")


def identity(root) -> str:
    """A family's identity across Rouhs: its gene's id as Rouh's code commits it, and nothing else -
    the manifest's id (`rouh/genes/manifests/<id>.json`, such as n19-page-listen) or, for a gene
    with no manifest, its key in the committed map (`rouh/genes/owners.json`, such as turn-loop),
    after `genelog.now_called` for a renamed one. Never a key made in one installation and never a
    hash of what the gene says, so it is the same in every Rouh with that code and through every
    version. A gene the code does not name yet (a draft, a night's gene or an install whose build
    has not landed) has none: "", and its family is known by its Pool node only, as before."""
    from . import genelog
    from .genes import owners

    try:
        known = owners.here().known
    except Exception:  # noqa: BLE001 - no map to read: no identity, never a guessed one
        log.exception("reading the gene map for a family's identity")
        return ""
    for name in (root.manifest, root.key):
        name = genelog.now_called(str(name or "").strip())
        if name and GENE_ID.match(name) and known(name):
            return name
    return ""
