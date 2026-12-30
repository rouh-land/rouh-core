"""The review list: how this Rouh's genes reach the Gene Pool (`MODES`), where each stands on its way
there, a person's approval, no and edits, what the sharing mode proposes or approves by itself
(`propose`), and the sending of what is approved and the withdrawing of what is not (`sync`).
"""
from __future__ import annotations

import logging

from .genepool_bodies import _family, _people_re, body, body_sha, identity, owner_names, people
from .genepool_checks import _creator_only_gene, checks, eligible
from .genepool_matching import in_pool
from .genepool_wire import NAME, Refused, _admin, _cut, _m, _now, _when, call, lean_membership, membership, on

log = logging.getLogger("rouh.genepool")

#: Outgoing: how this Rouh's genes reach the Pool. Manual is where every Rouh starts, and auto is only
#: ever an administrator's confirmed choice (task 141, steps 141-09 and 141-15). The names a person
#: reads are `MODE_NAMES`; the keys stay as 141-09 stored them.
MODES = {
    "manual": "Nothing leaves unless you approve it. You read each gene and approve it yourself.",
    "preselect": "Rouh puts the genes that pass every check on your list. Still nothing leaves until you "
                 "approve each one.",
    "auto": "Genes that pass every check go by themselves. A gene a check found something in still waits "
            "for you.",
}
MODE_NAMES = {"manual": "Manual", "preselect": "Suggested", "auto": "Automatic"}


def mode(org: str) -> str:
    value = getattr(lean_membership(org), "share_mode", "") or "manual"
    return value if value in MODES else "manual"


def set_mode(who, value: str, *, confirm: bool = False) -> dict:
    """An administrator says how genes reach the review list. Auto is never set without a confirmation
    that says what it does."""
    _admin(who)
    org = str(who.org_id)
    value = str(value or "").strip()
    if value not in MODES:
        raise Refused("It is manual, preselect or auto.")
    if value == "auto" and not confirm:
        raise Refused("Confirm it: in Automatic every gene that passes every check is sent without you.")
    by = _cut(getattr(who, "name", "") or who.user_id, 80)
    M = _m().PoolMembership
    mem, _ = M.objects.get_or_create(org_id=org, defaults={"updated_at": _now()})
    M.objects.filter(id=mem.id).update(share_mode=value, share_mode_by=by, share_mode_at=_now(), updated_at=_now())
    G = _m().GeneLogGene
    if value != "preselect":
        # What preselect proposed and nobody looked at goes back off the list; what a person approved
        # or declined stays theirs.
        G.objects.filter(org_id=org, parent_id__isnull=True, share="proposed").update(share="", updated_at=_now())
    if value != "auto":
        # What auto approved and has not left yet goes back to waiting for a person: leaving auto
        # stops it at once. What it already sent stays until a person takes it out.
        G.objects.filter(org_id=org, approved_by="automatic", pool_node="").update(
            approved_sha="", approved_by="", approved_at=None, updated_at=_now())
        # bounded: the genes Automatic approved, a part of the gene log's few hundred
        for root in G.objects.filter(org_id=org, parent_id__isnull=True, share="selected", share_by="automatic"):
            if not G.objects.filter(org_id=org, root_id=root.id).exclude(pool_node="").exists():
                G.objects.filter(id=root.id).update(share="", share_by="", share_at=None, updated_at=_now())
    log.info("gene pool sharing mode for %s set to %s by %s", org, value, by)
    did = propose(org) if value != "manual" else 0
    said = {"manual": "Outgoing is Manual: nothing leaves unless you approve it. Whatever Automatic approved "
                      "and had not sent yet waits for you again.",
            "preselect": "Outgoing is Suggested: Rouh puts the genes that pass every check on your list; you "
                         "approve each one.",
            "auto": "Outgoing is Automatic: genes that pass every check go by themselves. Anything a check "
                    "found still waits for you. Choose Manual to stop it at once."}[value]
    if did:
        said += f" {did} gene{'s' if did != 1 else ''} " + ("proposed." if value == "preselect" else "approved.")
    return {"ok": True, "mode": value, "said": said}


# --- where a gene stands ---------------------------------------------------------------------------

#: Where a node stands on its way to the Pool, in the words the page shows.
STATES = {"blocked": "Blocked by a check", "review": "Waiting for your review", "changed": "Changed since you approved",
          "approved": "Approved", "sent": "In the Pool", "skipped": "Not sent: not a kept gene"}
SKIP = ("draft", "growing", "installing", "rejected", "removed", "removing")


def node_state(n, b: dict, found: list) -> str:
    return state_of(n.status, any(f["level"] == "block" for f in found), body_sha(b), bool(n.pool_node),
                    n.synced_sha, n.approved_sha)


def state_of(status: str, blocked: bool, sha: str, in_pool: bool, synced_sha: str, approved_sha: str) -> str:
    """Where a node stands, from its body's hash (`sha`) and what the log holds of it."""
    if status in SKIP:
        return "skipped"
    if blocked:
        return "blocked"
    if in_pool and synced_sha == sha:
        return "sent"
    if approved_sha == sha:
        return "approved"
    return "changed" if approved_sha else "review"


def outgoing(root, names_re=None) -> list[dict]:
    """A family as it would leave: every node with its exact body, its checks and where it stands."""
    family = _family(root)
    by_id = {x.id: x for x in family}
    out, mine = [], owner_names()
    for x in family:
        b = body(x, root, family, names_re, mine=mine)
        found = checks(b, x, by_id.get(x.parent_id), names_re)
        out.append({"node": x, "body": b, "sha": body_sha(b), "checks": found, "state": node_state(x, b, found)})
    return out


def family_state(root, nodes: list[dict], joined: bool) -> tuple[str, str]:
    """A family's place on the review list: (state, words)."""
    if root.share != "selected":
        can, why = eligible(root)
        if not can:
            return "cannot", why
    if root.share == "declined":
        return "declined", "Declined"
    if root.share == "stopped":
        return "stopped", "Taken out of the Pool"
    states = [x["state"] for x in nodes if x["state"] != "skipped"]
    if root.share == "selected":
        if any(s in ("review", "changed") for s in states):
            return "changed", "Approved before; something changed and waits for your review"
        blocked = sum(s == "blocked" for s in states)
        if blocked and not any(s in ("approved", "sent") for s in states):
            return "blocked", STATES["blocked"]
        held = f"; {blocked} blocked by a check" if blocked else ""
        if states and all(s == "sent" for s in states if s != "blocked"):
            return "sent", STATES["sent"] + held
        return "approved", "Approved: " + ("being sent" if joined else "goes when this Rouh joins the Pool") + held
    if nodes and nodes[0]["state"] == "blocked":
        return "blocked", STATES["blocked"]
    if root.share == "proposed":
        return "proposed", "Proposed: waiting for your review"
    return "", "Not chosen"


def pooled_state(root, nodes: list[dict], state: str, words: str, catalogue: dict) -> tuple[str, str, dict | None]:
    """A family's place on the review list once the Pool's catalogue is read: a gene another Rouh
    already gave from the same code is "Already in the Pool, given by ..." until a person sends it
    as a new version of that family (task 141, step 141-14)."""
    if state in ("sent", "declined", "stopped", "cannot") or not nodes:
        return state, words, None
    dup = in_pool(root, catalogue, nodes[0]["body"])
    if dup is None:
        return state, words, None
    if state in ("", "proposed"):
        return "pooled", f"Already in the Pool, given by {dup['giver']}", dup
    return state, f"{words}; already in the Pool, given by {dup['giver']}: it goes as a new version of theirs", dup


def _shown(x: dict, who) -> dict:
    n = x["node"]
    return {"id": n.id, "key": n.key, "name": n.name, "relation": n.relation or "root", "parent": n.parent_id, "sha": x["sha"],
            "status": n.status, "state": x["state"], "state_words": STATES.get(x["state"], x["state"]),
            "body": x["body"], "checks": x["checks"], "edited": sorted((n.pool_edit or {}).keys()),
            "approved_by": n.approved_by, "approved_words": _when(n.approved_at, who) if n.approved_at else "",
            "synced_words": _when(n.synced_at, who) if n.synced_at else "", "error": "" if x["state"] in ("sent",) else
            (n.sync_error if n.sync_error and not n.sync_error.startswith(("held", "review", "blocked")) else "")}


#: The filters of the review list, in the order they are shown.
SHOWS = (("review", "To review"), ("approved", "Approved"), ("sent", "In the Pool"),
         ("pooled", "Given by another Rouh"), ("all", "Every gene"), ("declined", "Declined"), ("cannot", "Cannot go"))


def review_list(who) -> dict:
    """Every gene of the log as the review list shows it: its state, its root's checks, its size."""
    from . import genelog, geneuse

    org = str(who.org_id)
    mem = membership(org)
    joined = mem is not None and mem.status == "member"
    names_re = _people_re(people(org))
    G = _m().GeneLogGene
    counts = {}
    # bounded: the gene log keeps one row a gene, a few hundred in all
    for root_id, status in G.objects.filter(org_id=org, parent_id__isnull=False).values_list("root_id", "status"):
        if status not in SKIP:
            counts[root_id] = counts.get(root_id, 0) + 1
    use = geneuse.totals(who)
    catalogue = (mem.catalogue or {}) if joined else {}
    rows = []
    for root in genelog.families(org):
        if root.origin in ("pool",):
            continue
        if root.share == "selected" or root.share == "stopped":
            nodes = outgoing(root, names_re)
        else:
            fam = [root]
            b = body(root, root, fam, names_re)
            found = checks(b, root, None, names_re)
            nodes = [{"node": root, "body": b, "sha": body_sha(b), "checks": found, "state": node_state(root, b, found)}]
        state, words, dup = pooled_state(root, nodes, *family_state(root, nodes, joined), catalogue)
        found = [f for x in nodes for f in x["checks"]]
        rows.append({"pooled": dup, "id": root.id, "key": root.key, "name": root.name, "sentence": root.sentence,
                     "origin_name": genelog.ORIGINS.get(root.origin, root.origin), "status": root.status,
                     "state": state, "state_words": words, "nodes": 1 + counts.get(root.id, 0),
                     "blocks": sum(f["level"] == "block" for f in found), "looks": sum(f["level"] == "look" for f in found),
                     "uses": use.get(root.key, {}).get("uses", 0), "changed_at": root.changed_at,
                     "changed_words": _when(root.changed_at, who)})
    show = {k: 0 for k, _ in SHOWS}
    for r in rows:
        s = r["state"]
        key = "review" if s in ("proposed", "changed") else "approved" if s == "approved" else "sent" if s == "sent" \
            else "pooled" if s == "pooled" else "declined" if s in ("declined", "stopped") \
            else "cannot" if s in ("cannot", "blocked") else ""
        r["show"] = key
        if key:
            show[key] += 1
        show["all"] += 1
    return {"name": NAME, "admin": bool(getattr(who, "is_admin", False)), "joined": joined, "mode": mode(org),
            "modes": MODES, "mode_names": MODE_NAMES, "mode_by": getattr(mem, "share_mode_by", "") if mem else "",
            "mode_words": _when(getattr(mem, "share_mode_at", None), who) if mem and getattr(mem, "share_mode_at", None) else "",
            "rows": rows, "shows": [{"id": k, "name": v, "count": show[k]} for k, v in SHOWS]}


def review_one(who, gene_id) -> dict:
    """One family as it would leave, node by node, with the controls' facts."""
    from . import genelog

    org = str(who.org_id)
    root = genelog.root_of(genelog._node(who, gene_id))
    mem = membership(org)
    joined = mem is not None and mem.status == "member"
    nodes = outgoing(root, _people_re(people(org)))
    state, words, dup = pooled_state(root, nodes, *family_state(root, nodes, joined),
                                     (mem.catalogue or {}) if joined else {})
    can, why = eligible(root)
    return {"pooled": dup, "gene_id": identity(root), "name": NAME, "admin": bool(getattr(who, "is_admin", False)), "joined": joined, "mode": mode(org),
            "gene": {"id": root.id, "key": root.key, "name": root.name, "sentence": root.sentence,
                     "status": root.status, "status_name": genelog.STATUSES.get(root.status, root.status),
                     "origin_name": genelog.ORIGINS.get(root.origin, root.origin), "share": root.share,
                     "made_words": _when(root.made_at, who)},
            "state": state, "state_words": words, "eligible": can, "why_not": why,
            "nodes": [_shown(x, who) for x in nodes]}


# --- the person's controls on the review list ------------------------------------------------------


def approve(who, gene_id, *, shas: dict | None = None) -> dict:
    """A person approves a family as they saw it on its review page, or one node of it. Each node's
    body hash is what is approved, and only the hashes the page showed: a body that changed while the
    page was open is not approved by a press made on the older one."""
    from . import genelog

    _admin(who)
    org = str(who.org_id)
    n = genelog._node(who, gene_id)
    root = genelog.root_of(n)
    can, why = eligible(root)
    if not can:
        raise Refused(why)
    by = _cut(getattr(who, "name", "") or who.user_id, 80)
    G = _m().GeneLogGene
    nodes = outgoing(root, _people_re(people(org)))
    mem = membership(org)
    dup = in_pool(root, (mem.catalogue or {}) if mem is not None and mem.status == "member" else {},
                  nodes[0]["body"]) if nodes and not root.pool_node else None
    if dup is not None and dup["same"]:
        raise Refused(f"Already in the {NAME}, given by {dup['giver']}, with the same words: there is nothing new to send.")
    if n.id != root.id:
        nodes = [x for x in nodes if x["node"].id == n.id]
        if root.share != "selected":
            raise Refused(f"Approve {root.name} itself first; its sub-genes go with it.")
    approved, blocked, stale = 0, 0, 0
    for x in nodes:
        if x["state"] in ("skipped", "sent", "approved"):
            continue
        if x["state"] == "blocked":
            blocked += 1
            continue
        if shas is not None and shas.get(str(x["node"].id)) != x["sha"]:
            stale += 1
            continue
        G.objects.filter(id=x["node"].id).update(approved_sha=x["sha"], approved_by=by, approved_at=_now(),
                                                 sync_error="", updated_at=_now())
        approved += 1
    if n.id == root.id and (approved or root.share != "selected"):
        if nodes and nodes[0]["state"] == "blocked":
            raise Refused(f"{root.name} itself is blocked by a check. Edit what it sends first.")
        G.objects.filter(id=root.id).update(share="selected", share_by=by, share_at=_now(), updated_at=_now())
    genelog._event(root, "shared", by="person", detail=f"Approved for the {NAME} by {by}"
                   + (f", {approved} node{'s' if approved != 1 else ''}" if approved else "") + ".")
    said = [f"{root.name}: {approved} node{'s' if approved != 1 else ''} approved."]
    if dup is not None and approved:
        said.append(f"It is already in the {NAME}, given by {dup['giver']}: it goes as a new version of theirs, "
                    "not as a new gene, because its words differ.")
    if blocked:
        said.append(f"{blocked} blocked by a check and not approved.")
    if stale:
        said.append(f"{stale} changed while the page was open; read {'them' if stale != 1 else 'it'} again.")
    if mem is not None and mem.status == "member" and on(org):
        got = sync(org, only=root.id)
        if got["sent"]:
            said.append(f"Sent {got['sent']} to the {NAME}.")
        if got["errors"]:
            said.append(got["errors"][0])
    else:
        said.append(f"Nothing is sent yet: this Rouh has not joined the {NAME}.")
    return {"ok": True, "said": " ".join(said)}


def decline(who, gene_id) -> dict:
    """A person says no to a family: it is never proposed again, and what of it was in the Pool is
    withdrawn. Approve undoes it."""
    from . import genelog

    _admin(who)
    org = str(who.org_id)
    root = genelog.root_of(genelog._node(who, gene_id))
    by = _cut(getattr(who, "name", "") or who.user_id, 80)
    was_in = _m().GeneLogGene.objects.filter(org_id=org, root_id=root.id).exclude(pool_node="").exists()
    _m().GeneLogGene.objects.filter(id=root.id).update(share="declined", share_by=by, share_at=_now(), updated_at=_now())
    _m().GeneLogGene.objects.filter(org_id=org, root_id=root.id).update(approved_sha="", approved_by="", approved_at=None)
    genelog._event(root, "unshared", by="person", detail=f"Declined for the {NAME} by {by}.")
    if was_in:
        sync(org, only=root.id)
    return {"ok": True, "said": f"{root.name} is declined: it stays here and is never sent"
                                + (f"; it was withdrawn from the {NAME}." if was_in else ".")}


def edit(who, gene_id, *, name=None, sentence=None, brief=None) -> dict:
    """A person changes what one node sends, in place of the log's words. Empty puts the log's back.
    An edited body is a new body: it waits for approval again."""
    from . import genelog

    _admin(who)
    n = genelog._node(who, gene_id)
    e = dict(n.pool_edit or {})
    for k, v, most in (("name", name, 160), ("sentence", sentence, 600), ("brief", brief, 4000)):
        if v is None:
            continue
        v = str(v).replace("—", "-").strip()[:most]
        if v:
            e[k] = v
        else:
            e.pop(k, None)
    _m().GeneLogGene.objects.filter(id=n.id).update(pool_edit=e, updated_at=_now())
    genelog._event(n, "edited", by="person", detail="What it sends to the Pool was edited: " + (", ".join(sorted(e)) or "back to the log's own words") + ".")
    return {"ok": True, "said": "Saved. Approve it to send it as it is now." if e else "Back to the log's own words."}


def propose(org: str) -> int:
    """The sharing mode's work on the beat: preselect puts each eligible gene that passes the checks on
    the review list; auto approves it. Never one a person declined or took out."""
    m = mode(org)
    if m == "manual":
        return 0
    from . import genelog

    G = _m().GeneLogGene
    names_re = _people_re(people(org))
    mem = membership(org)
    catalogue = (mem.catalogue or {}) if mem is not None and mem.status == "member" else {}
    done = 0
    # bounded: the gene log keeps one row a gene, a few hundred in all
    for root in G.objects.filter(org_id=org, parent_id__isnull=True, share__in=("", "proposed", "selected")) \
            .exclude(status__in=SKIP).exclude(origin="pool"):
        if not eligible(root)[0]:
            continue
        if not root.pool_node and (not identity(root) or in_pool(root, catalogue) is not None):
            # Another Rouh gave it from the same code, or the code gives it no id to tell whether one
            # did: preselect and auto leave it to a person.
            if root.share == "proposed":
                G.objects.filter(id=root.id).update(share="", updated_at=_now())
            continue
        nodes = outgoing(root, names_re) if (m == "auto" or root.share == "selected") else None
        if m == "preselect":
            if root.share:
                continue
            b = body(root, root, [root], names_re)
            if checks(b, root, None, names_re):
                continue
            G.objects.filter(id=root.id).update(share="proposed", updated_at=_now())
            genelog._event(root, "proposed", by="rouh", detail=f"Proposed for the {NAME}: it passed every check.")
            done += 1
            continue
        approved = 0
        for x in nodes:
            if x["state"] in ("review", "changed") and not x["checks"]:
                if x["node"].id != root.id and nodes[0]["state"] not in ("approved", "sent") \
                        and nodes[0]["node"].approved_sha != nodes[0]["sha"]:
                    continue
                G.objects.filter(id=x["node"].id).update(approved_sha=x["sha"], approved_by="automatic",
                                                         approved_at=_now(), updated_at=_now())
                approved += 1
        if approved:
            if root.share != "selected":
                G.objects.filter(id=root.id).update(share="selected", share_by="automatic", share_at=_now(), updated_at=_now())
            genelog._event(root, "shared", by="rouh", detail=f"Approved by itself for the {NAME} (auto): "
                                                             f"{approved} node{'s' if approved != 1 else ''} passed every check.")
            done += 1
    return done


def share(who, gene_id, yes: bool) -> dict:
    """The gene log's own switch: on is the same approval as the review page's, off takes it out."""
    from . import genelog

    if yes:
        return approve(who, gene_id)
    _admin(who)
    org = str(who.org_id)
    root = genelog.root_of(genelog._node(who, gene_id))
    by = _cut(getattr(who, "name", "") or who.user_id, 80)
    mem = membership(org)
    joined = mem is not None and mem.status == "member"
    _m().GeneLogGene.objects.filter(id=root.id).update(share="stopped", updated_at=_now())
    _m().GeneLogGene.objects.filter(org_id=org, root_id=root.id).update(approved_sha="", approved_by="", approved_at=None)
    genelog._event(root, "unshared", by="person", detail=f"Taken out of the {NAME} by {by}.")
    if joined:
        sync(org, only=root.id)
    return {"ok": True, "said": f"{root.name} is not shared any more" + (
        f"; it was withdrawn from the {NAME}." if joined else ".")}


def allow(who, gene_id) -> dict:
    """A sub-gene that waited, approved on its own."""
    return approve(who, gene_id)


# --- sending what is approved ----------------------------------------------------------------------


def sync(org: str, *, only: int | None = None) -> dict:
    """Every approved family as the Pool should have it: each node whose body is the one approved and
    not sent yet is sent, a node changed since it was approved waits for review, a blocked node never
    goes, a family taken out or declined is withdrawn there, and installs are reported."""
    from . import genelog

    got = {"sent": 0, "held": 0, "withdrawn": 0, "errors": []}
    mem = membership(org)
    if mem is None or mem.status != "member" or not on(org):
        return got
    G = _m().GeneLogGene
    roots = G.objects.filter(org_id=org, parent_id__isnull=True, share__in=("selected", "stopped", "declined"))
    if only:
        roots = roots.filter(id=only)
    names_re = _people_re(people(org))
    for root in roots:
        # A gene only the Creator Rouh can use is taken back out of the Pool if it was ever sent (185-09).
        if root.share in ("stopped", "declined") or _creator_only_gene(root.manifest or root.key):
            # bounded: one gene's family, itself and the sub-genes it grew
            for x in G.objects.filter(org_id=org, root_id=root.id).exclude(pool_node=""):
                try:
                    call(mem, "POST", "api/withdraw", {"key": x.key})
                    G.objects.filter(id=x.id).update(pool_node="", synced_sha="", updated_at=_now())
                    got["withdrawn"] += 1
                except Refused as exc:
                    got["errors"].append(str(exc))
            continue
        sent_keys = set()
        for x in outgoing(root, names_re):
            n, b, state = x["node"], x["body"], x["state"]
            if state == "sent":
                sent_keys.add(n.key)
                continue
            if state in ("skipped",):
                continue
            if state != "approved":
                why = {"blocked": "blocked: " + "; ".join(f["what"] for f in x["checks"] if f["level"] == "block"),
                       "review": "review: not approved yet", "changed": "review: changed since it was approved"}[state]
                if n.sync_error != why:
                    G.objects.filter(id=n.id).update(sync_error=why, updated_at=_now())
                got["held"] += 1
                continue
            if b.get("parent_key") and b["parent_key"] not in sent_keys:
                continue  # its parent goes first, on this pass or the next
            dup = in_pool(root, mem.catalogue or {}, b) if n.id == root.id and not n.pool_node else None
            if dup is not None and (dup["same"] or n.approved_by == "automatic"):
                why = f"held: already in the {NAME}, given by {dup['giver']}" + (", with the same words" if dup["same"] else "")
                if n.sync_error != why:
                    G.objects.filter(id=n.id).update(sync_error=why, updated_at=_now())
                got["held"] += 1
                continue
            try:
                # Only a person sends a gene the Pool may already have as a version of that family;
                # what auto approved never joins another Rouh's family (the Pool refuses it).
                said = call(mem, "POST", "api/nodes", {**b, "as_version": n.approved_by != "automatic"})
            except Refused as exc:
                G.objects.filter(id=n.id).update(sync_error=_cut(exc, 300), updated_at=_now())
                got["errors"].append(str(exc))
                genelog._event(n, "sync_failed", by="pool", detail=str(exc))
                continue
            G.objects.filter(id=n.id).update(pool_node=str(said.get("node") or ""), synced_sha=x["sha"],
                                             synced_at=_now(), sync_error="", updated_at=_now())
            sent_keys.add(n.key)
            genelog._event(n, "synced", by="pool", detail=f"Sent to the {NAME} ({said.get('said', 'sent')}).")
            got["sent"] += 1
    if not only:
        _report_installs(org, mem, got)
    return got


def _report_installs(org: str, mem, got: dict) -> None:
    """The Pool told of every install, and of every install taken out again, once each."""
    G = _m().GeneLogGene
    # bounded: the genes installed from the Pool, each by a person's press or a night's run
    for n in G.objects.filter(org_id=org, origin__in=("pool", "fork"), parent_id__isnull=True):
        o = dict(n.pool_origin or {})
        try:
            if not o.get("install") and n.status not in ("removed", "rejected"):
                r = call(mem, "POST", "api/installs", {"node": o.get("node"), "how": o.get("how") or "as_is"})
                o["install"] = r.get("install")
            elif o.get("install") and n.status == "removed" and not o.get("removed_told"):
                call(mem, "POST", "api/installs/removed", {"install": o["install"]})
                o["removed_told"] = True
            else:
                continue
        except Refused as exc:
            got["errors"].append(str(exc))
            continue
        G.objects.filter(id=n.id).update(pool_origin=o, updated_at=_now())
