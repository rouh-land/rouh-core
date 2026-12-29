"""Reject: a gene switched off with the person's reason, from the page, a chat or a commit.

`reject` is the button and the chat tool; `find_to_reject` finds which gene the person means;
`taken_out_by_commit` follows a commit that took a gene's code out. The run that takes the code out is in
`rouh/evolution_removals.py`."""
from __future__ import annotations

import contextlib
import logging
import re

from .evolution_answers import REASON_MOST, _ended
from .evolution_events import _by_name, _logged, _poke, record
from .evolution_removals import REMOVAL_QUEUED, removal_going, schedule_removals
from .evolution_views import card_of
from .evolution_words import (
    REJECTED_SAID, STATE_NAMES, Refused, _cut, _gene, _models, _now, _whose, is_rejected)

log = logging.getLogger("rouh.evolution")

#: Where a rejection was said, as a switch's history and a night's answer name it.
CHANNEL_SAID = {"mutations": "Mutations (Changes)", "chat": "in a chat"}
CHANNEL_IN = {"mutations": "in Mutations (Changes)", "chat": "in a chat"}


async def reject(who, gene_id, reason: str, *, channel: str = "mutations") -> dict:
    """Reject: the gene is switched off at once, Petar's reason is kept with it and told to every
    later night (`nightly_brief`), and its code is taken out of Rouh.

    fr_509a4e1d7867: "I do actually need Reject option and reason for rejection. Those then should
    be considered when deciding what to build next." fr_5654dc340c44: "the 'take code out' option
    should be deleted. Reject should delete the code." So the code goes as the night's Reject and
    undo always did for a gene brought in from a night, or by a run that reverts this gene's
    commits for one a run registered. Since 15 December 2026 that run is not its own: the gene is
    queued, and one run takes out every gene rejected in a burst (`start_removals`). Through being taken out and removed it keeps its verdict,
    "Rejected: <why>", so it stays in the Rejected view. A run that cannot start leaves it rejected
    and off, its code still in, and Reject again tries once more.

    `channel` is where the person said it: "mutations" for the button, "chat" for the chat tool
    `reject_gene` (Petar, 10 December 2026: "you just mark it as rejected and put my reason. so you
    don't have to do manual code every time"). Everything else is the same either way."""
    import asyncio

    from . import nightly_feature, switches

    m = _models()
    g = await asyncio.to_thread(_gene, who, gene_id)
    if g is None:
        raise Refused("There is no such gene in Mutations (Changes).")
    if g.state in ("removed", "removing", "replaced"):
        raise Refused(f"{g.name} is already {STATE_NAMES[g.state].lower()}.")
    why = re.sub(r"\s+", " ", str(reason or "")).strip().replace("\u2014", "-")[:REASON_MOST]
    if len(why.split()) < 2:
        raise Refused("Say in a few words why you reject it.")
    now = _now()
    verdict = f"{REJECTED_SAID}{why}"

    def rejected() -> None:
        if g.switch:
            switches.set_on(g.switch, False, by=f"{_by_name(who)}, {CHANNEL_SAID.get(channel, 'Mutations (Changes)')}: rejected",
                            org_id=str(who.org_id), title=g.name)
        m.MutationsGene.objects.filter(id=g.id, **_whose(who)).update(
            state="rejected", answered_at=now, updated_at=now, verdict=verdict,
            reviewed_at=now, reviewed_as="rejected",
            trial=_ended(g, f"Failed: you rejected it: {why}", "failed", "you", now))
        record(g, "rejected", by="person", detail=why, data={"channel": channel})
        _logged(who, m.MutationsGene.objects.get(id=g.id))

    await asyncio.to_thread(rejected)
    _poke(who)
    # A night's gene rejected with a reason is that night's run found wanting, for which
    # model succeeds (principle C1, `rouh/modeloutcomes.py`).
    if g.source == "night" and g.night_id:
        def counted() -> None:
            from . import modeloutcomes

            night = m.NightlyFeatureNight.objects.filter(**_whose(who), id=g.night_id).first()
            if night is not None and night.run_id:
                modeloutcomes.rejected(f"run-{night.run_id}", org_id=str(who.org_id),
                                       use=nightly_feature.USE)
        with contextlib.suppress(Exception):
            await asyncio.to_thread(counted)
    if g.source == "night" and g.night_id:
        # Its night is answered now, as the night's own Reject always did; its code goes with the batch.
        def answered() -> None:
            night = m.NightlyFeatureNight.objects.filter(**_whose(who), id=g.night_id).first()
            if night is not None:
                nightly_feature.decide(who, night, "rejected",
                                       f"Rejected {CHANNEL_IN.get(channel, 'in Mutations (Changes)')}, because: {why}")
        with contextlib.suppress(Exception):
            await asyncio.to_thread(answered)
    # Its code is not taken out by a run of its own: it joins the batch (`start_removals`), so a
    # burst of rejections is one run, one line in the list of running work.
    going = await asyncio.to_thread(removal_going, who)
    said = (f"Its code goes out in the next batch, once the run taking out the ones before it ({going}) ends."
            if going else "Its code goes out in one run, together with any other feature rejected in the "
                          "next few minutes.")

    def queued() -> None:
        m.MutationsGene.objects.filter(id=g.id).update(
            state="removing", removal_run=f"{REMOVAL_QUEUED}{_now():.0f}", updated_at=_now())
        record(g, "removal_queued", by="person", detail=said)
        _logged(who, m.MutationsGene.objects.get(id=g.id))
    await asyncio.to_thread(queued)
    _poke(who)
    schedule_removals(who)
    after = await asyncio.to_thread(m.MutationsGene.objects.get, id=g.id)
    return {"ok": True, "gene": await asyncio.to_thread(card_of, after, who),
            "said": f"{g.name} is rejected and off, and your reason is kept for every night. {said}",
            # The page's own line: its card says when the code goes out, so this does not say it again.
            "page_said": f"{g.name} is rejected and switched off."}


#: Words that say nothing about which gene is meant.
_FIND_SKIP = frozenset("""a an and are as at be by do does feature for from gene genes i in is it its me mutation my
of on or that the thing this to was what when which with you your rouh one those these there""".split())
#: The most candidates `find_to_reject` names.
FIND_MOST = 6


def _find_words(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", str(text or "").lower().replace("_", " ").replace("-", " "))
    out = []
    for w in words:
        if w in _FIND_SKIP or len(w) < 3 and not w.isdigit():
            continue
        out.append(w)
    return list(dict.fromkeys(out))


def _stem(w: str) -> str:
    """Near enough to match "folds", "folded" and "folding", or "message" and "messages"."""
    for end in ("ing", "ed", "s"):
        if len(w) > len(end) + 3 and w.endswith(end):
            w = w[: -len(end)]
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def find_to_reject(who, words: str) -> dict:
    """The genes in Mutations the person may mean by `words` (a name, a key, what it does, what a
    screenshot of it shows), for the chat tool `reject_gene`. Only a gene that can still be rejected
    is a candidate: not already taken out or replaced. Returns {"sure": the one gene when it is
    plainly the one (its number, its key or switch, or its whole name given, or every word found in
    its name and no other gene close), "candidates": the best few, best first}."""
    m = _models()
    # bounded: one row a version of one person's genes, Tuning asking for at most 20 a night: 407 on 20 December 2026
    rows = list(m.MutationsGene.objects.filter(**_whose(who))
                .exclude(state__in=("removed", "removing", "replaced")).order_by("-version", "-id"))
    newest: dict = {}
    for g in rows:
        newest.setdefault(g.key, g)
    genes = list(newest.values())
    text = " ".join(str(words or "").split())
    low = text.lower()
    number = re.fullmatch(r"(?:gene\s*)?#?(\d+)", low)
    if number:
        g = next((g for g in rows if g.id == int(number.group(1))), None)
        return {"sure": g, "candidates": [g] if g else []}
    exact = [g for g in genes if low and (low in (g.key.lower(), (g.switch or "").lower(), g.name.lower().strip(" ."))
                                          or low.replace(" ", "_") == g.key.lower())]
    if len(exact) == 1:
        return {"sure": exact[0], "candidates": exact}
    asked = [_stem(w) for w in _find_words(text)]
    if not asked:
        return {"sure": None, "candidates": []}
    scored = []
    for g in genes:
        name = {_stem(w) for w in _find_words(f"{g.name} {g.key} {g.switch}")}
        rest = {_stem(w) for w in _find_words(f"{g.sentence} {g.place} {g.moment} {g.words} {g.changed}")}
        in_name = sum(1 for w in asked if w in name)
        in_rest = sum(1 for w in asked if w not in name and w in rest)
        score = (2 * in_name + in_rest) / (2 * len(asked))
        if in_name + in_rest:
            scored.append((score, in_name, g))
    scored.sort(key=lambda x: (x[0], x[1], x[2].id), reverse=True)
    best = [g for _, _, g in scored[:FIND_MOST]]
    sure = None
    if scored and scored[0][1] == len(asked) and (len(scored) == 1 or scored[1][0] <= scored[0][0] / 2):
        sure = scored[0][2]
    return {"sure": sure, "candidates": best}


def candidate_line(g, who=None) -> str:
    """One gene as `reject_gene` names it, so the person can tell which they mean."""
    what = _cut(g.sentence, 160)
    where = _cut(g.place, 80)
    return (f"- gene {g.id}: \u201c{g.name}\u201d ({STATE_NAMES.get(g.state, g.state)}"
            + (f", night {g.night}" if g.night else "") + ")"
            + (f": {what}" if what else "") + (f" Where: {where}" if where else ""))


def taken_out_by_commit(org: str, keys, sha: str, why: str = "") -> list[int]:
    """A landed commit took a gene's code out (`Gene-removed: <key>`), most often a run started from a
    chat because the owner cancelled the gene there. Mutations is brought to where Reject and its run
    would have left it, so the gene log, which follows Mutations, does not put it back as kept.

    With the owner's reason (`Gene-rejected: <why>`, read by `genelog`), it is his rejection exactly as
    the Reject button keeps one (Petar, 10 December 2026: "did you remove it as if I have rejected it
    with a reason so reasons accumulate for teaching the next features?"): switched off, "Rejected:
    <why>" as its verdict, a "rejected" event by the person with his words, its trial failed, a night's
    gene counted as its run found wanting and its night answered, and then taken out. So it is in the
    Rejected view and every later night is told it (`rejected_for_night`). Without a reason it is only
    taken out. `keys` are the gene log's or Mutations' keys. Returns the ids it changed; never raises."""
    import types

    from . import switches

    m = _models()
    keys = [k for k in dict.fromkeys(str(k or "").strip() for k in keys) if k]
    why = re.sub(r"\s+", " ", str(why or "")).strip().replace("—", "-")[:REASON_MOST]
    if len(why.split()) < 2:
        why = ""
    done: list[int] = []
    for key in keys:
        try:
            names = {key}
            node = m.GeneLogGene.objects.filter(org_id=org, key=key).first()
            if node is not None and node.mutations_key:
                names.add(node.mutations_key)
            rows = list(m.MutationsGene.objects.filter(org_id=org, key__in=names)
                        .exclude(state__in=("removed", "replaced")).order_by("-version", "-id"))
            if not rows and node is not None and node.switch:
                # bounded: the versions of the genes behind one switch
                rows = list(m.MutationsGene.objects.filter(org_id=org, switch=node.switch)
                            .exclude(state__in=("removed", "replaced")).order_by("-version", "-id"))
            for g in rows:
                who = types.SimpleNamespace(org_id=g.org_id, user_id=g.user_id)
                now = _now()
                rejecting = bool(why) and not is_rejected(g)
                if g.switch:
                    with contextlib.suppress(Exception):
                        switches.set_on(g.switch, False, by=f"{_by_name(who)}, taken out of the code",
                                        org_id=g.org_id, title=g.name)
                if rejecting:
                    m.MutationsGene.objects.filter(id=g.id).update(
                        state="rejected", answered_at=now, updated_at=now, verdict=f"{REJECTED_SAID}{why}",
                        reviewed_at=now, reviewed_as="rejected",
                        trial=_ended(g, f"Failed: you rejected it: {why}", "failed", "you", now))
                    record(g, "rejected", by="person", detail=why, data={"channel": "chat", "commit": sha})
                    if g.source == "night" and g.night_id:
                        _night_rejected(who, g, why)
                g = m.MutationsGene.objects.get(id=g.id)
                m.MutationsGene.objects.filter(id=g.id).update(
                    state="removed", updated_at=_now(),
                    verdict=g.verdict if is_rejected(g) else "Its code was taken out")
                record(g, "removed", detail=f"Its code was taken out in {sha[:8]}.", data={"commit": sha})
                _logged(who, m.MutationsGene.objects.get(id=g.id))
                _poke(who)
                done.append(g.id)
        except Exception:  # noqa: BLE001 - the gene log's own record of the removal stands
            log.exception("Mutations could not follow gene %s taken out in %s", key, sha[:8])
    return done


def _night_rejected(who, g, why: str) -> None:
    """A night's gene rejected with a reason: its run found wanting, and its night answered, as
    `reject` does."""
    from . import modeloutcomes, nightly_feature

    night = _models().NightlyFeatureNight.objects.filter(**_whose(who), id=g.night_id).first()
    if night is None:
        return
    with contextlib.suppress(Exception):
        if night.run_id:
            modeloutcomes.rejected(f"run-{night.run_id}", org_id=str(who.org_id), use=nightly_feature.USE)
    with contextlib.suppress(Exception):
        nightly_feature.decide(who, night, "rejected", f"Rejected, because: {why}")
