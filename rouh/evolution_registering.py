"""A gene the night built, registered: the mutation check, and `nightly_gene`.

`mutation_check` holds the version built for us against the original gene. `register` keeps the gene, or
a mutation's new version, switched on and on trial."""
from __future__ import annotations

import re

from .evolution_events import _logged, _poke, _tell, record
from .evolution_mutations import _mutation_status, _replace_parent
from .evolution_use import _needed_words, _next_trial
from .evolution_words import (
    CHECKED, IN_ROUH, KINDS, KIND_NAMES, OFF, RHYTHMS, Refused, _cut, _list, _models, _now, _whose)


def _norm(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", str(text or "").lower())


def _described(item: str, declared: list[str]) -> bool:
    """Whether an observed item is one the original names: the same words, or every word of one
    side among the other's."""
    said = _norm(item)
    if not said:
        return True
    for one in declared:
        words = _norm(one)
        if not words:
            continue
        if words == said or set(said) <= set(words) or set(words) <= set(said):
            return True
    return False


def clean_side(raw, *, observed: bool = False) -> dict:
    """An original gene or a mutated version for us, as kept: what it does (or did) in a sentence,
    and the five lists."""
    raw = raw if isinstance(raw, dict) else {}
    head = "did" if observed else "does"
    out = {head: _cut(raw.get(head) or raw.get("does") or raw.get("did") or raw.get("summary"), 1200)}
    for key, _ in CHECKED:
        out[key] = _list(raw.get(key))
    return out


def observed_anything(observed: dict) -> bool:
    return bool(observed and (observed.get("did") or any(observed.get(k) for k, _ in CHECKED)))


def mutation_check(original: dict, observed: dict) -> dict:
    """The mutated version for us against the original gene. Every observed item the original
    does not describe is a difference, said plainly. Nothing observed: it could not run."""
    original = clean_side(original)
    observed = clean_side(observed, observed=True)
    if not observed_anything(observed):
        return {"status": "unchecked", "differences": [], "at": _now(),
                "said": "Nothing was observed from its test install, so the mutation check could "
                        "not run. That is not the same as matching the original."}
    differences = []
    for key, verb in CHECKED:
        for item in observed[key]:
            if not _described(item, original[key]):
                differences.append({"list": key, "item": item, "said": f"{verb} {item}"})
    if differences:
        said = ("Its version for us " + "; ".join(d["said"] for d in differences)
                + ", which the original gene does not describe.")
        return {"status": "mutated", "differences": differences, "at": _now(), "said": said}
    return {"status": "same", "differences": [], "at": _now(),
            "said": "Everything its version for us was seen doing, the original gene describes."}


def _slug(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", str(text or "").lower())).strip("-")[:48]


def _registration_mutation(who, m, args):
    """Find the mutation request this registration builds, or refuse it."""
    try:
        mutation = m.GeneMutation.objects.filter(**_whose(who), id=int(args["mutation_of"])).first()
    except (TypeError, ValueError):
        mutation = None
    if mutation is None:
        raise Refused(f"There is no mutation request {args.get('mutation_of')!r} of ‹owner›'s.")
    if mutation.status in ("withdrawn", "landed"):
        raise Refused(f"Mutation request {mutation.id} is {mutation.status}; it is not built again.")
    return mutation


def _register_failed_mutation(who, m, mutation, args, by, night, night_number) -> str:
    """Keep the failed build and restore its parent before reporting it."""
    why = _cut(args.get("why"), 800) or f"{by} said it could not be built."
    _mutation_status(mutation, "failed", f"{by}: {why}", night=night_number)
    parent = m.MutationsGene.objects.filter(**_whose(who), id=mutation.gene_id).first()
    if parent is not None:
        record(parent, "mutation_failed", by="night" if night is not None else "rouh", detail=why,
               data={"mutation": mutation.id})
        if parent.state == "mutation":
            m.MutationsGene.objects.filter(id=parent.id).update(
                state=mutation.before if mutation.before in IN_ROUH + OFF else "trial",
                updated_at=_now())
    return f"Mutation request {mutation.id} is marked as not built: {why}"


def _registration_key(who, m, args, name, parent, night):
    """Keep the parent key or resolve the night prefix and legacy duplicate."""
    # The night's number goes on the front once: a run that sends "n17-sent-by-you" means the same
    # gene as "sent-by-you", so registering it again changes it rather than counting a second.
    asked_key = _slug(args.get("key") or name)
    if night is not None:
        asked_key = re.sub(rf"^(n{night.number}-)+", "", asked_key)
    key = parent.key if parent is not None else asked_key and f"n{night.number}-{asked_key}"
    if parent is None and key and night is not None:
        doubled = f"n{night.number}-{key}"
        if m.MutationsGene.objects.filter(**_whose(who), key=doubled, night=night.number).exists():
            key = doubled  # registered before the number went on once
    return key


def register(who, night, args: dict, *, own=None) -> str:
    """`nightly_gene`: one gene the night built, or a mutation it could not build. It is switched
    on and starts its trial at once, a new version in place of the one it came from (Petar, 18
    October 2026: "Everything that is produced should be ON by default").

    `own` is the mutation request whose own run is calling (`start_mutation`), with no night:
    that run registers its request's new version and nothing else."""
    from . import switches

    m = _models()
    args = args if isinstance(args, dict) else {}
    mutation = None
    if own is not None:
        if args.get("mutation_of") not in (None, "", 0) and str(args.get("mutation_of")) != str(own.id):
            raise Refused(f"This run builds mutation request {own.id} and no other.")
        args = {**args, "mutation_of": own.id}
    by = f"Night {night.number}" if night is not None else f"Run {own.run_id}"
    night_number = night.number if night is not None else None
    if args.get("mutation_of") not in (None, "", 0):
        mutation = _registration_mutation(who, m, args)
    if mutation is not None and args.get("failed"):
        return _register_failed_mutation(who, m, mutation, args, by, night, night_number)
    name = _cut(args.get("name"), 160)
    if not name:
        raise Refused("name is the gene's name, in a few words.")
    kind = str(args.get("kind") or "").strip()
    if kind not in KINDS:
        raise Refused(f"kind is one of {', '.join(KINDS)}: what the gene asks of ‹owner›.")
    switch = switches.clean(args.get("switch")) if args.get("switch") else ""
    from .genes import signals

    if not switch or not signals.of_switch(switch).get("events"):
        # A gene says what means it was used before it is on trial, or its trial could never
        # pass on anything real (GENES.md, "How a gene says it was used").
        raise Refused(f"{switch or 'This gene'} declares no use events in the code Rouh runs: write "
                      "them under \"signals\".\"events\" in its gene manifest (or its entry in "
                      "rouh/genes/owners.json), report each event with evolution.used(switch, event), "
                      "land it, and register it again.")
    parent = None
    if mutation is not None:
        parent = m.MutationsGene.objects.filter(**_whose(who), id=mutation.gene_id).first()
    if parent is None and night is None:
        raise Refused(f"The gene of mutation request {own.id} is gone, so there is nothing to make a version of.")
    key = _registration_key(who, m, args, name, parent, night)

    original = clean_side(args.get("original"))
    if not original.get("does"):
        raise Refused("original.does says, in a sentence, what the original gene does; with the "
                      "lists reads, changes, sends, jobs and accounts.")
    observed = clean_side(args.get("observed"), observed=True)
    check = mutation_check(original, observed)
    sensitive = bool(args.get("sensitive")) or bool(original["sends"] or observed["sends"])
    rhythm = str(args.get("rhythm") or "weekly").strip().lower()
    rhythm = rhythm if rhythm in RHYTHMS else "weekly"
    fields = dict(
        night_id=night.id if night is not None else None, night=night_number, source="registered",
        name=name, kind=kind,
        kind_by="night", sentence=_cut(args.get("sentence"), 400), moment=_cut(args.get("moment"), 300),
        words=_cut(args.get("words"), 300), place=_cut(args.get("place"), 60),
        builds_on=_cut(args.get("builds_on"), 160), changed=_cut(args.get("changed"), 800),
        sensitive=sensitive, rhythm=rhythm, switch=switch, original=original, observed=observed,
        checked=check,
        screenshots=[_workspace_path(p) for p in _list(args.get("screenshots"), 8)],
        steps=_list(args.get("steps"), 10), report=_workspace_path(args.get("report") or ""),
        commits=[c for c in _list(args.get("commits"), 20) if re.fullmatch(r"[0-9a-f]{7,40}", c)],
        saves=_cut(args.get("saves"), 800), updated_at=_now())
    if parent is not None:
        # Beside the original: what it is a version of, and the words it was built from.
        fields["builds_on"] = fields["builds_on"] or f"{parent.name}, version {parent.version}"
        fields["changed"] = fields["changed"] or f"Built from your words: “{mutation.words}”"
    version = parent.version + 1 if parent is not None else 1
    existing = m.MutationsGene.objects.filter(**_whose(who), key=key, version=version).first()
    if existing is not None and (existing.night != night_number
                                 or (own is not None and existing.mutation_id != own.id)):
        raise Refused(f"Version {version} of {key!r} is already built"
                      + (f", by night {existing.night}" if existing.night else "") + "; name another.")
    if existing is not None:
        m.MutationsGene.objects.filter(id=existing.id).update(**fields)
        g = m.MutationsGene.objects.get(id=existing.id)
        said = "changed"
    else:
        now = _now()
        g = m.MutationsGene.objects.create(
            **_whose(who), key=key, version=version, parent_id=parent.id if parent else None,
            mutation_id=mutation.id if mutation else None, state="trial", trial_started_at=now,
            made_at=now, **fields)
        t = _next_trial(g)
        m.MutationsGene.objects.filter(id=g.id).update(trial=t)
        g.trial = t
        record(g, "built", by="night" if night is not None else "rouh",
               data={"night": night_number, "run": own.run_id if own is not None else None,
                     "check": check["status"]},
               detail=f"Built by {by[0].lower() + by[1:]}" + (f" as version {version}, from mutation "
                                                              f"request {mutation.id}" if mutation else "")
               + f". Mutation check: {check['said']}")
        record(g, "trial_started", by="rouh", at=now,
               detail=f"On by default: its trial of {t['days']} days started, {_needed_words(t)} pass it.")
        _replace_parent(who, g)
        said = "registered"
    if switch and g.state == "trial":
        switches.set_on(switch, True, by=f"{by.lower()}: on by default, on trial",
                        org_id=str(who.org_id), title=name)
    if mutation is not None and mutation.status != "built":
        _mutation_status(mutation, "built", f"Built by {by[0].lower() + by[1:]} as version {version}.",
                         night=night_number, result=g.id, commits=fields["commits"])
        if parent is not None:
            record(parent, "mutation_built", by="night" if night is not None else "rouh",
                   data={"mutation": mutation.id, "gene": g.id},
                   detail=f"Version {version} was built from your words: “{mutation.words}”.")
        _tell(who, title=f"Your mutation of {name} is built",
              body=f"{by} built version {version} from your words. It is on, on trial, in place "
                   "of the version before.",
              link=f"/evolution/mutations/gene/{g.id}", key=f"gene-mutation-built-{mutation.id}")
    _poke(who)
    _logged(who, g)
    flag = " It is FLAGGED: " + check["said"] if check["status"] == "mutated" else ""
    return (f"Gene {g.id} “{name}” ({KIND_NAMES[kind]}) is {said} in Mutations, on trial"
            f"{', version ' + str(version) if version > 1 else ''}"
            + (f"; its switch {switch} is on." if switch else ".")
            + f" Mutation check: {check['status']}.{flag}")


def _workspace_path(path) -> str:
    text = str(path or "").strip().lstrip("/")[:300]
    text = text[len("workspace/"):] if text.startswith("workspace/") else text
    return "" if ".." in text.split("/") else text
