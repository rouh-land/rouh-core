"""One thing in several groups, and a trip's list brought back to the whole list.

‹owner›, 2 January 2027: "sometimes I need one and the same thing in groups ... when I pack it from one group, it gets packed in
the other groups. Contact Lenses is a good example. If I do any sport I need it. sports are different groups. but I need it once".

**One thing is one id.** It stands in each of its groups as a copy with the same id, so what goes by the id - in the suitcase,
not needed, how many, its picture - is one by itself, and `each` is how its words, its line and its amount are changed in all of
them. Two people's lists are two rows, so nothing joins them. What was two things before they were made one is remembered on the
one that stayed (`was`), so a trip that still has the other is understood (`match`).

‹owner›, ten minutes later: "for each trip and group I need a "reset to master"". `reset` does it, to a trip or to one of its
groups: what is packed stays packed, what only the trip has waits with what is not needed, and groups stay on or off.
"""
from __future__ import annotations

import copy

from . import travel_things
from .travel import ALWAYS, DOOR, SWITCH, Refused

#: What `reset` changes, kept for its Undo.
RESET = ("kept", "on", "off", "counts", "extra", "packed", "lent")


def each(groups: list[dict], item_id: str) -> list[dict]:
    """A thing in every group it is in."""
    return [i for g in groups for i in g["items"] if i["id"] == item_id]


def homes(groups: list[dict], extra=()) -> dict[str, list[dict]]:
    """The groups each thing is in, in the order of the list."""
    out: dict[str, list[dict]] = {}
    by = {g["id"]: g for g in groups}
    for g in groups:
        for i in g["items"]:
            out.setdefault(i["id"], []).append(g)
    for x in extra:
        if x.get("group") in by:
            out.setdefault(x["id"], []).append(by[x["group"]])
    return out


def active(row, groups: list[dict]) -> list[dict]:
    """The groups a trip is packed from: on, and not taken off whole."""
    return [g for g in groups if (g["when"] != SWITCH or g["id"] in row.on) and (g["when"] == DOOR or g["id"] not in row.off)]


def elsewhere(row, groups: list[dict], group_id: str) -> set[str]:
    """What is also in another group this trip is packed from, so that it stays when this one goes."""
    others = {g["id"] for g in active(row, groups)} - {group_id}
    return {i["id"] for g in groups if g["id"] in others for i in g["items"]} | {x["id"] for x in row.extra if x.get("group") in others}


def put(groups: list[dict], item: dict, group: dict) -> None:
    """The same thing in one more group."""
    if not any(i["id"] == item["id"] for i in group["items"]):
        group["items"].append(copy.deepcopy(item))


def link(row, groups: list[dict], whole: list[dict], item_id: str, group_id: str) -> None:
    """A thing there is, in one more group of a trip: from the trip itself, or from the whole list."""
    group = next((g for g in groups if g["id"] == group_id), None)
    if group is None:
        raise Refused("That group is not on this trip any more.")
    row.off = [i for i in row.off if i != item_id]   # needed after all
    for i in each(groups, item_id):
        i["unused"] = False
    own = next((x for x in row.extra if x["id"] == item_id), None)
    if own is not None:
        if not any(x["id"] == item_id and x.get("group") == group_id for x in row.extra):
            row.extra = [*row.extra, {**own, "group": group_id}]
        return
    found = next(iter(each(groups, item_id) or each(whole, item_id)), None)
    if found is None:
        raise Refused("That is not on your list any more.")
    put(groups, {**found, "unused": False}, group)


def unlink(row, groups: list[dict], item_id: str, group_id: str) -> None:
    """Out of one of its groups on a trip, while it is in another."""
    if len(homes(groups, row.extra).get(item_id) or []) < 2:
        raise Refused("That is in no other group.")
    for g in groups:
        if g["id"] == group_id:
            g["items"] = [i for i in g["items"] if i["id"] != item_id]
    row.extra = [x for x in row.extra if x["id"] != item_id or x.get("group") != group_id]


def known(who, row, groups: list[dict], whole: list[dict]) -> list[dict]:
    """Every thing there is to choose from while one is typed: the trip's own, and what only the whole list has."""
    own, out, said = travel_things.own(who), {}, set()
    common = {c["id"] for c in [*(row.common or []), *((row.snap or {}).get("common") or [])]}

    def add(item: dict, g: dict) -> None:
        if item["id"] in common:
            return
        if item["id"] not in out:
            out[item["id"]] = {"id": item["id"], "words": item["words"], **({"also": item["also"]} if item.get("also") else {}), "pic": travel_things.face(item, g, own)["pic"], "groups": []}
        out[item["id"]]["groups"].append({"id": g["id"], "name": g["name"]})
    by = {g["id"]: g for g in groups}
    for g in groups:
        for i in g["items"]:
            add(i, g)
    for x in row.extra:
        if x.get("group") in by:
            add(x, by[x["group"]])
    here = set(out)
    said = {travel_things.key(t["words"]) for t in out.values()}
    for g in whole:
        for i in g["items"]:
            if i["id"] not in here and travel_things.key(i["words"]) not in said and g["id"] not in row.lent:
                add(i, g)
    return list(out.values())


# --- back to the whole list ----------------------------------------------------------------------


def match(groups: list[dict], extra: list[dict], whole: list[dict]) -> dict[str, str]:
    """Which thing of the whole list each thing of a trip is: the same one, one it was made one with, or the only one of the same
    words that nothing else on the trip is. What is in no such way the same is left out."""
    mine = [(i, g["name"]) for g in groups for i in g["items"]] + [(x, next((g["name"] for g in groups if g["id"] == x.get("group")), "")) for x in extra]
    there = {i["id"] for g in whole for i in g["items"]}
    was = {w: i["id"] for g in whole for i in g["items"] for w in i.get("was") or []}
    got = {i["id"]: i["id"] if i["id"] in there else was[i["id"]] for i, _ in mine if i["id"] in there or i["id"] in was}
    claimed, same = set(got.values()), {}
    for g in whole:
        for i in g["items"]:
            if i["id"] not in claimed:
                same.setdefault(travel_things.key(i["words"]), {}).setdefault(i["id"], set()).add(g["name"].casefold())
    for i, under in mine:
        if i["id"] in got:
            continue
        among = {k: v for k, v in (same.get(travel_things.key(i["words"])) or {}).items() if k not in claimed}
        near = [k for k, v in among.items() if under.casefold() in v]
        one = near[0] if len(near) == 1 else next(iter(among)) if len(among) == 1 else None
        if one:
            got[i["id"]] = one
            claimed.add(one)
    return got


def _shown(row, groups: list[dict]) -> dict[str, tuple]:
    """What a trip shows now: its words, the groups it is in, its clarification and what its number comes from."""
    out: dict[str, tuple] = {}
    on = active(row, groups)
    for g in on:
        for i in g["items"]:
            if i["id"] not in row.off and (not i.get("unused") or i["id"] in row.packed):
                out.setdefault(i["id"], (i["words"], set(), i.get("also") or "", (row.counts.get(i["id"]), i.get("each") or 0)))[1].add(g["id"])
    for x in row.extra:
        if x["id"] not in row.off and x.get("group") in {g["id"] for g in on if g["when"] != DOOR}:
            out.setdefault(x["id"], (x["words"], set(), x.get("also") or "", (row.counts.get(x["id"]), 0)))[1].add(x["group"])
    return out


def _same_groups(row, whole: list[dict]) -> None:
    """A group of the trip that is one of the whole list by its name alone has its id from here on."""
    there, here = {g["id"] for g in whole}, {g["id"] for g in row.kept}
    by = {g["name"].casefold(): g["id"] for g in whole if g["id"] not in here}
    new = {g["id"]: by.pop(g["name"].casefold()) for g in row.kept if g["id"] not in there and g["name"].casefold() in by}
    if not new:
        return
    for g in row.kept:
        g["id"] = new.get(g["id"], g["id"])
    row.on, row.off, row.lent = ([new.get(i, i) for i in some] for some in (row.on, row.off, row.lent))
    row.extra = [{**x, "group": new.get(x.get("group"), x.get("group"))} for x in row.extra]


def reset(row, whole: list[dict], only: str = "") -> dict:
    """Brings a trip's list, or one of its groups, to the whole list as it is now, and says what that changes."""
    _same_groups(row, whole)
    master = {g["id"]: g for g in whole}
    if only and only not in master:
        raise Refused("That group is not on your master list, so there is nothing to bring it back to.")
    groups, before, ticks = row.kept, _shown(row, row.kept), dict(row.packed)
    same, off = match(groups, row.extra, whole), set(row.off)
    # What is on the list for everyone is there under the id it has on this trip, and it keeps both.
    common = {c["id"] for c in [*(row.common or []), *((row.snap or {}).get("common") or [])]} & off
    stays = {same[i]: i for i in common if i in same}

    def now(i: dict) -> dict:
        return {**copy.deepcopy(i), "id": stays.get(i["id"], i["id"])}

    here = [(i, g["id"]) for g in groups for i in g["items"]] + [(x, x.get("group")) for x in row.extra]
    if only:
        scope = {i["id"] for i in master[only]["items"]} | {same[i["id"]] for i, at in here if at == only and i["id"] in same}
        kept = []
        for g in groups:
            if g["id"] == only:
                kept.append({**copy.deepcopy(master[only]), "items": [now(i) for i in master[only]["items"]]})
                continue
            there, items, got = {i["id"]: i for i in (master.get(g["id"]) or {"items": []})["items"]}, [], set()
            for i in g["items"]:
                is_ = same.get(i["id"])
                if is_ not in scope:
                    items.append(i)
                elif is_ not in got and (is_ in there or g["id"] not in master):   # as the whole list has it, and once
                    items.append(now(there.get(is_) or each(whole, is_)[0]))
                    got.add(is_)
            kept.append({**g, "items": items + [now(i) for k, i in there.items() if k in scope and k not in got]})
    else:
        scope = {i["id"] for g in whole for i in g["items"]}
        kept = [{**copy.deepcopy(g), "items": [now(i) for i in g["items"]]} for g in whole]
        kept += [{**g, "items": []} for g in groups if g["id"] not in master and any(i["id"] not in same for i in g["items"])]
    have = {i["id"] for g in kept for i in g["items"]}

    # What only this trip has, or the whole list has no more, waits with what is not needed.
    home = next((g["id"] for g in kept if g["when"] == ALWAYS), "")
    shown_in = {g["id"] for g in kept if g["when"] != DOOR}
    extra, gone, touched = [], set(), set()
    for i, at in here:
        is_ = same.get(i["id"])
        theirs = not only or at == only or is_ in scope
        placed = is_ is not None and stays.get(is_, is_) in have
        if not theirs:
            if any(i is x for x in row.extra):
                extra.append(i)
            continue
        if only and i["id"] not in same and any(k["id"] == i["id"] for k in here_of(kept, row.extra, only)):
            continue   # it is in another group of the trip as well, and stays there
        touched.add(i["id"])
        if placed or any(x["id"] == i["id"] and x["group"] == at for x in extra):
            continue
        extra.append({k: v for k, v in i.items() if k in ("words", "also", "pic", "id")} | {"group": at if at in shown_in else home})
        gone.add(i["id"])
    touched |= {stays.get(k, k) for k in scope}
    held = {i["id"] for g in kept for i in g["items"]} | {x["id"] for x in extra}
    row.kept, row.extra = kept, extra
    row.off = [i for i in row.off if i not in touched or i in common] + sorted(gone)
    row.counts = {i: n for i, n in row.counts.items() if i not in touched}
    for i, at in ticks.items():
        new = stays.get(same.get(i), same.get(i))
        if i in touched and i != new or i in gone:
            row.packed.pop(i, None)
        if new in have and i in touched:
            row.packed[new] = min(at, row.packed.get(new, at))

    after = _shown(row, kept)
    was = {}
    for i, v in before.items():
        new = stays.get(same.get(i), same.get(i)) if i in touched else i
        was.setdefault(new if new in held else i, []).append(v)
    back = {stays.get(same.get(i), same.get(i)) for i in off}
    return {"renamed": [[v[0][0], after[i][0]] for i, v in was.items() if i in after and after[i][0] != v[0][0]],
            "new": [v[0] for i, v in after.items() if i not in was and i not in back], "back": [v[0] for i, v in after.items() if i not in was and i in back],
            "also": [after[i][0] for i, v in was.items() if i in after and after[i][2] != v[0][2]], "numbers": [after[i][0] for i, v in was.items() if i in after and after[i][3] != v[0][3]],
            "away": [v[0][0] for i, v in was.items() if i not in after],
            "moved": [after[i][0] for i, v in was.items() if i in after and after[i][1] != set().union(*(x[1] for x in v))]}


def here_of(groups: list[dict], extra: list[dict], but: str) -> list[dict]:
    """What is in the other groups of a trip."""
    return [i for g in groups if g["id"] != but for i in g["items"]] + [x for x in extra if x.get("group") != but]


__all__ = ["RESET", "active", "each", "elsewhere", "homes", "known", "link", "match", "put", "reset", "unlink"]
