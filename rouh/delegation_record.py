"""The record of what delegates did: each act written down (`log_act`), and read back.

`acts` and `acts_of` read it for the pages, each act with the work it was done in, and
`digest` for the morning brief."""
from __future__ import annotations

from . import owner as owners
from .delegation_grants import _grants_of_all, code_of_row
from .delegation_kinds import KINDS, WORDS_MOST, _models, _now, _tree


def log_act(user_id, org_id, contact, act: str, *, grant=None, target_kind: str = "",
            target: str = "", number: int = 0, title: str = "", words: str = "",
            said: str = "", asked: dict | None = None, outcome: str = "done", why: str = "",
            decision=None, case_id=None, channel: str = "", undo: dict | None = None,
            key: str = ""):
    m = _models()
    return m.DelegateAct.objects.create(
        user_id=str(user_id), org_id=str(org_id),
        contact_id=getattr(contact, "id", None) or None,
        contact_name=getattr(contact, "name", "") or "",
        grant=str(getattr(grant, "id", grant) or ""), act=act, target_kind=target_kind,
        target=str(target or ""), number=int(number or 0), title=str(title or "")[:300],
        words=str(words or "")[:WORDS_MOST], said=str(owners.say(said or "", user_id))[:2000],
        asked=asked or {}, outcome=outcome, why=str(owners.say(why or "", user_id))[:2000],
        decision_id=(decision.get("id") if isinstance(decision, dict)
                     else getattr(decision, "id", None)),
        handle=str((decision.get("number") if isinstance(decision, dict)
                    else getattr(decision, "number", None)) or ""),
        case_id=case_id, channel=channel, undo=undo or {}, key=key, at=_now())


def _act_dict(a) -> dict:
    return {"id": a.id, "contact": a.contact_id, "name": a.contact_name, "act": a.act,
            "target_kind": a.target_kind, "target": a.target, "number": a.number,
            "title": a.title, "words": a.words, "said": a.said, "outcome": a.outcome,
            "why": a.why, "handle": a.handle, "decision_id": a.decision_id,
            "channel": a.channel, "at": a.at, "undone_at": a.undone_at,
            "undone_said": a.undone_said, "grant": a.grant,
            "can_undo": a.outcome == "done" and bool(a.undo) and not a.undone_at}


#: The record's own book-keeping, never one of their actions.
BOOKKEEPING = ("briefed",)


def acts(user_id, org_id, *, contact_id=None, target_kind: str = "", target: str = "",
         since: float = 0.0, most: int = 50, theirs: bool = True) -> list[dict]:
    m = _models()
    q = m.DelegateAct.objects.filter(user_id=str(user_id), org_id=str(org_id))
    if contact_id is not None:
        q = q.filter(contact_id=int(contact_id))
    if target_kind:
        q = q.filter(target_kind=target_kind, target=str(target))
    if since:
        q = q.filter(at__gte=since)
    q = q.exclude(act__in=BOOKKEEPING)
    if theirs:
        q = q.exclude(act__in=("grant", "extend", "revoke", "undo"))
    out = [_act_dict(a) for a in q.order_by("-at", "-id")[:most]]
    _with_work(user_id, org_id, out)
    return out


def acts_of(user_id, org_id, contacts, *, most: int, tree=None, everybody=None) -> dict[int, list[dict]]:
    """`acts(contact_id=..., theirs=False)` for each of these contacts, by contact id: one query,
    and the work they were done in named once, as `_goal_acts` does for goals."""
    from django.db.models import F, Window
    from django.db.models.functions import RowNumber

    rows_ = (_models().DelegateAct.objects
             .filter(user_id=str(user_id), org_id=str(org_id),
                     contact_id__in=[c.id for c in contacts])
             .exclude(act__in=BOOKKEEPING)
             .annotate(place=Window(RowNumber(), partition_by=F("contact_id"),
                                    order_by=[F("at").desc(), F("id").desc()]))
             .filter(place__lte=most).order_by("-at", "-id"))
    by: dict[int, list[dict]] = {}
    for a in rows_:  # bounded: the latest `most` of each contact
        by.setdefault(a.contact_id, []).append(_act_dict(a))
    every = [d for some in by.values() for d in some]
    if every:
        _with_work(user_id, org_id, every, tree=tree, everybody=everybody)
    return by


def _with_work(user_id, org_id, rows_: list, *, tree=None, everybody=None) -> None:
    """Name the work each act was done in, the grant's goal, quest, task or step, as
    `work_kind`, `work_code` and `work_title`: a decision act's own title is the decision's
    question, and the contact's page lists them under the work they belong to. `tree` and
    `everybody` are the owner's tree and every trusted contact, when the caller has them."""
    grants = {}
    if any(r.get("grant") for r in rows_):
        from . import trusted

        tree = tree if tree is not None else _tree()
        if everybody is None:
            everybody = trusted.TrustStore().all(str(user_id), str(org_id))
        grants = {d.id: d for d in _grants_of_all(user_id, org_id, everybody, tree)}
    codes: dict = {}
    for r in rows_:
        d = grants.get(r.get("grant"))
        if d is not None:
            kind, number, target, title = d.kind, d.number, d.target, d.title
        elif r["target_kind"] in KINDS:
            kind, number, target, title = (r["target_kind"], r["number"], r["target"],
                                           r["title"])
        else:
            r.update(work_kind="", work_code="", work_title="")
            continue
        key = (kind, number, target)
        if key not in codes:
            row = {"kind": kind, "number": number, "target": target}
            if kind == "step" and tree is not None:
                from . import searching

                row["code"] = searching.number_of_folder(
                    (tree.rows.get(str(target)) or {}).get("folder") or "")
            codes[key] = code_of_row(row)
        r.update(work_kind=kind, work_code=codes[key], work_title=title)


def digest(user_id, org_id, since: float) -> list[dict]:
    """What every delegate did, tried or had held for the owner since `since`: the brief's lines."""
    return list(reversed(acts(user_id, org_id, since=since, most=40)))
