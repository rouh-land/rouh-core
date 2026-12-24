"""What an item is called and where it is filed: its title, its silos and its area.

The model's part of storing (`ingest.model_part`) hands each of these what the X-ray call said, and code
decides: a title only where none was given (`write_title`), the owner's silos only where nothing stronger set
them (`silos_step`), and an area the dataset has, or a proposed one that becomes real once enough items name it
(`area_step`, D16), never one that says how an item came (`area_guard`, D83). The lists the X-ray call is shown
to choose from are made here too (`area_list`, `silos_line`).

Everything here is also reached as `ingest.<name>`, which is how the rest of Rouh calls it. `ingest` imports this
module as it loads, so what this needs of `ingest` is imported inside the functions that use it, and either
may be imported first.
"""
from __future__ import annotations

import re

from . import db, numbers, text as tx
from .db import Json


def code_title(raw: str, kind: str) -> str:
    """The title code makes when none is given: the text's first words."""
    return tx.first_sentence(raw, 12) or kind


def title_by(item: dict) -> str:
    """Who made an item's title: 'given', 'code' or 'model'. Items stored before the flag
    count as code-made when their title is what code would make, or is cut off with '...'."""
    by = (item.get("meta") or {}).get("title_by")
    if by in ("given", "code", "model"):
        return by
    title = item.get("title") or ""
    if title == code_title(item.get("raw") or "", item.get("kind") or "") or title.endswith("..."):
        return "code"
    return "given"


def _model_title(value) -> str:
    title = " ".join(str(value or "").split()).strip(" \"'.")
    words = title.split()
    return " ".join(words[:14])[:160] if words else ""


def write_title(ds: dict, item: dict, xray: dict, trace, *, editing: bool) -> tuple[str, dict]:
    """The title the X-ray call wrote, used only when the item's title was not given."""
    by = title_by(item)
    proposed = _model_title(xray.get("_title"))
    info = {"before": item.get("title"), "by_before": by, "proposed": proposed}
    if by == "given":
        info.update({"after": item.get("title"), "by": "given",
                     "why": "a title the person gave, or that came with the item, is never overwritten"})
        return "Title kept: given", info
    if not proposed:
        info.update({"after": item.get("title"), "by": by, "why": "the model wrote no title, so the one there stays"})
        return f"Title kept: {by}", info
    meta = dict(item.get("meta") or {})
    meta.update({"title_by": "model", "title_why": f"written by {xray.get('_model') or 'the helper model'} "
                                                   "in the X-ray call, because no title was given"})
    db.run("UPDATE synapse.item SET title = %s, meta = %s::jsonb WHERE id = %s", (proposed, Json(meta), item["id"]))
    item["title"], item["meta"] = proposed, meta
    if not editing:
        trace.set_title(f"Store: {proposed}")
    info.update({"after": proposed, "by": "model", "why": meta["title_why"]})
    return "Title written by the model", info


def _area_name(value) -> str:
    """An area's name as kept: one line, no quote marks, at most 4 words and 40 characters."""
    words = " ".join(str(value or "").split()).strip(" \"'.").split()
    return " ".join(words[:4])[:40]


def _media_words(s) -> set[str]:
    raw = str((s or {}).get("area_not_media") or numbers.BY_KEY["area_not_media"].value)
    return {w.strip().lower() for w in raw.split(",") if w.strip()}


def area_guard(name: str, s) -> dict:
    """An area the model named, held to D83: an area is a part of the owner's life or work, never how an
    item came or what kind it is. A name made only of `area_not_media` words is refused (`name` is ""),
    those words at either end are taken off, and anything else is kept as it was said."""
    said = _area_name(name)
    media = _media_words(s)
    words = said.split()
    plain = [re.sub(r"[^\w-]", "", w).lower() for w in words]
    lo, hi = 0, len(words)
    while lo < hi and (plain[lo] in media or not plain[lo]):
        lo += 1
    while hi > lo and (plain[hi - 1] in media or not plain[hi - 1]):
        hi -= 1
    kept = " ".join(words[lo:hi]).strip(" ,;:-&()")
    if not any(ch.isalpha() for ch in kept):
        kept = ""
    if not said:
        return {"name": "", "said": "", "changed": False, "why": ""}
    if not kept:
        return {"name": "", "said": said, "changed": True,
                "why": f"{said} names how an item came or what kind it is, not a part of the owner's life or "
                       "work, so it is refused (D83)"}
    if kept != said:
        return {"name": kept, "said": said, "changed": True,
                "why": f"{said} has words that name how an item came or what kind it is, so it is kept as "
                       f"{kept} (D83)"}
    return {"name": said, "said": said, "changed": False, "why": ""}


def silos_step(ds: dict, item: dict, xray: dict, trace) -> None:
    """The silos the X-ray call read the item to be in, chosen from the owner's own (`rouh/silos.py`),
    written only where nothing stronger set them: silos Petar gave, or ones the item's source decides, are
    kept as they are. A name the model gave that is no silo is dropped, and said in the trace."""
    from .. import silos

    said = xray.get("_silos")
    if said is None:
        return
    row = db.row("SELECT silos, silos_by FROM synapse.item WHERE id = %s", (item["id"],)) or {}
    by, now = row.get("silos_by") or "", list(row.get("silos") or [])
    uid, oid = ds["user_id"], ds["org_id"]
    got, dropped = [], []
    for name in said if isinstance(said, list) else [said]:
        found = silos.find(uid, oid, name)
        if found is None:
            dropped.append(str(name))
        elif found.key not in got:
            got.append(found.key)
    got = silos.ordered(uid, oid, got)
    if by in (silos.BY_PERSON, silos.BY_SOURCE):
        with trace.step("silos", f"Silos kept: set by {'the owner' if by == 'person' else 'its source'}") as st:
            st.data.update({"silos": now, "by": by, "model_said": said})
        return
    if not got:
        if by == silos.BY_MODEL:
            db.run("UPDATE synapse.item SET silos = '{}', silos_by = '', silos_why = '' WHERE id = %s", (item["id"],))
        with trace.step("silos", "Silos: the item does not say") as st:
            st.data.update({"silos": [], "by": "", "before": now, "not_silos": dropped})
        return
    db.run("UPDATE synapse.item SET silos = %s::text[], silos_by = 'model', silos_why = %s WHERE id = %s",
           (got, "the X-ray read it", item["id"]))
    item["silos"] = got
    with trace.step("silos", f"Silos: {silos.said(uid, oid, got)}, as the X-ray read it") as st:
        st.data.update({"silos": got, "by": "model", "before": now, "not_silos": dropped})


def silos_line(ds: dict) -> str:
    """The owner's silos as the X-ray is shown them: each name, and what its words say it covers."""
    from .. import silos

    out = []
    for s_ in silos.of_ds(ds):
        out.append(s_.name + (f" ({', '.join(s_.words[:24])})" if s_.words else ""))
    return "; ".join(out) or "none"


def area_by(item: dict) -> str:
    """Who set an item's area: 'owner', 'model', or '' when it has none. An area stored before
    the flag came with the item, so it counts as the owner's."""
    meta = item.get("meta") or {}
    by = meta.get("area_by")
    if by in ("owner", "model"):
        return by
    return "owner" if meta.get("area") else ""


AREA_KINDS = "('person', 'topic', 'layer', 'rule', 'thing')"


def area_list(ds_id: str, except_item: str | None = None, s=None) -> list[dict]:
    """The dataset's areas for the X-ray call: the real ones in use, then the proposed ones still waiting,
    each with its item count. The map counts the same items (`mapping.build`). Read from
    `synapse.area_count` (migration 0075), so it costs the 60 rows it shows, not the dataset.
    An area whose name is a medium or a kind (D83) is never shown, so it is never chosen again: an
    "Email" made before the guard would otherwise take every later email, as it did on 4 October 2026."""
    own = _own_area(ds_id, except_item)
    got = _counted(ds_id, "real", own, 40) + _counted(ds_id, "waiting", own, 20)
    return [a for a in got if area_guard(a["name"], s)["name"] == a["name"]]


def proposals(ds_id: str, except_item: str | None = None, *, limit: int = 100) -> list[dict]:
    """New areas the model proposed that are not real yet, each with how many items propose it."""
    return _counted(ds_id, "waiting", _own_area(ds_id, except_item), limit)


def _own_area(ds_id: str, item_id: str | None) -> tuple[str, str] | None:
    """The (state, area) an item is counted in, if it is counted in one."""
    from .ingest import get_item

    if not item_id:
        return None
    it = get_item(ds_id, item_id)
    if not it or it.get("deleted_at") is not None or it["kind"] in ("person", "topic", "layer", "rule", "thing"):
        return None
    m = it.get("meta") or {}
    if m.get("area"):
        return "real", str(m["area"]).lower()
    if m.get("area_proposed"):
        return "waiting", str(m["area_proposed"]).lower()
    return None


def _counted(ds_id: str, state: str, own: tuple[str, str] | None, limit: int) -> list[dict]:
    """The top `limit` areas of one state, without the one item asked about (it may be in one already)."""
    own = own[1] if own and own[0] == state else None
    got = db.rows("SELECT key, name, items FROM synapse.area_count WHERE dataset_id = %s AND state = %s AND items > 0 "
                  "ORDER BY items DESC, name LIMIT %s", (ds_id, state, int(limit) + 1))
    out = []
    for r in got:
        n = int(r["items"]) - (1 if r["key"] == own else 0)
        if n > 0:
            out.append({"name": r["name"], "items": n, "state": state})
    out.sort(key=lambda a: (-a["items"], a["name"]))
    return out[:int(limit)]


def area_line(a: dict) -> str:
    n = int(a["items"])
    items = f"{n} item" + ("" if n == 1 else "s")
    return f"{a['name']} ({items})" if a["state"] == "real" else f"{a['name']} ({items}, proposed, not an area yet)"


def _raise_for_area(item: dict, area: str) -> dict | None:
    """A model-set area in health, money, legal or finance makes the item special, as code_sensitivity
    does for a given area. It only ever raises; readers stay the permission check."""
    from .ingest import SENSITIVITY_RANK, SPECIAL_AREAS

    if area.lower() not in SPECIAL_AREAS:
        return None
    before = item.get("sensitivity") or "unlabelled"
    if SENSITIVITY_RANK.get(before, 1) >= SENSITIVITY_RANK["special"]:
        return None
    why = dict(item.get("sensitivity_why") or {})
    why["area"] = f"in the {area} area, which the model chose"
    db.run("UPDATE synapse.item SET sensitivity = 'special', sensitivity_why = %s::jsonb WHERE id = %s",
           (Json(why), item["id"]))
    item["sensitivity"], item["sensitivity_why"] = "special", why
    return {"before": before, "after": "special", "why": why["area"]}


def _set_area(item: dict, area: str, why: str) -> dict:
    """Write a model-chosen area onto an item; returns what changed in its sensitivity, if anything."""
    meta = dict(item.get("meta") or {})
    meta.pop("area_proposed", None)
    meta.update({"area": area, "area_by": "model", "area_why": why})
    db.run("UPDATE synapse.item SET meta = %s::jsonb WHERE id = %s", (Json(meta), item["id"]))
    item["meta"] = meta
    return {"sensitivity": _raise_for_area(item, area)}


def area_step(ds: dict, item: dict, xray: dict, s, trace) -> None:
    """The area the X-ray call named (D16): kept when the owner set one, used when it is an area the
    dataset has, or proposed when it is new, and made real once `area_min_items` items propose it."""
    from . import mapping

    meta = dict(item.get("meta") or {})
    by = area_by(item)
    before = meta.get("area") or ""
    guard = area_guard(xray.get("_area"), s)
    said = guard["name"]
    bar = int(s.area_min_items)
    model = xray.get("_model") or "the helper model"
    info = {"before": before or "General", "set_by_before": by or "nobody",
            "the_model_said": guard["said"] or "nothing",
            "areas_shown": [area_line(a) for a in xray.get("_areas_shown") or []], "bar": bar}
    if guard["changed"]:
        info["guard"] = {"said": guard["said"], "kept": said or "nothing", "why": guard["why"]}

    if by == "owner":
        info.update({"after": before or "General", "set_by": "owner",
                     "note": f"The owner set this item's area to {before or 'none (General)'}, so the model's "
                             f"suggestion ({said or 'none'}) is shown here and not used. What the owner sets "
                             "is never changed by the model."})
        with trace.step("area", "Area kept: set by the owner (D16)") as st:
            st.data.update(info)
        return
    if not said or said.lower() == "general":
        refused = guard["changed"] and not said
        info.update({"after": before or "General", "set_by": by or "nobody",
                     "note": (f"The model named {guard['said']}, which says how the item came or what kind it "
                              "is, not a part of the owner's life or work, so code refused it (D83) and the item "
                              f"stays where it was: {before or 'General'}." if refused else
                              f"The model named no area for this item, so it stays where it was: {before or 'General'}.")})
        with trace.step("area", "Area refused: a medium or a kind is never an area (D83)" if refused else
                        "Area kept: the model named none (D16)") as st:
            st.data.update(info)
        return

    real = db.value("SELECT meta->>'area' FROM synapse.item WHERE dataset_id = %s AND deleted_at IS NULL "
                    f"AND kind NOT IN {AREA_KINDS} AND lower(meta->>'area') = lower(%s) AND id <> %s "
                    "ORDER BY stored_at LIMIT 1", (ds["id"], said, item["id"]))
    if real:
        if before == real:
            info.update({"after": real, "set_by": "model",
                         "note": f"The model put this item in {real} again, where it already was. Nothing changes."})
            with trace.step("area", "Area kept: the model chose the same one (D16)") as st:
                st.data.update(info)
            return
        changed = _set_area(item, real, f"chosen by {model} in the X-ray call, from the areas the dataset has")
        info.update({"after": real, "set_by": "model", **changed,
                     "map": mapping.queue(ds, s),
                     "note": f"No area came with this item, so the model chose one the dataset already has: {real}. "
                             "The item is now in that area on the map, and the map is marked to be rebuilt."
                             + (" The area is one of health, money, legal or finance, so the item's sensitivity "
                                "was raised to special." if changed["sensitivity"] else "")})
        with trace.step("area", "Area chosen by the model: one the dataset has (D16)") as st:
            st.data.update(info)
        return

    # A new name: proposed on the item, which stays under General until enough items propose it.
    meta.pop("area", None)
    meta.pop("area_by", None)
    meta.update({"area_proposed": said, "area_why": f"proposed by {model} in the X-ray call"})
    db.run("UPDATE synapse.item SET meta = %s::jsonb WHERE id = %s", (Json(meta), item["id"]))
    item["meta"] = meta
    waiting = db.rows("SELECT id, title, meta, sensitivity, sensitivity_why FROM synapse.item WHERE dataset_id = %s "
                      f"AND deleted_at IS NULL AND kind NOT IN {AREA_KINDS} AND coalesce(meta->>'area', '') = '' "
                      "AND lower(meta->>'area_proposed') = lower(%s) ORDER BY stored_at", (ds["id"], said))
    info.update({"proposed": said, "items_proposing": len(waiting)})
    if len(waiting) < bar:
        if before:
            info["map"] = mapping.queue(ds, s)
        info.update({"after": "General", "set_by": "nobody yet",
                     "note": f"No area came with this item and none of the dataset's real areas fit, so the model proposed "
                             f"a new one: {said}. A new area becomes real only once {bar} items propose it, and so "
                             f"far {len(waiting)} {'does' if len(waiting) == 1 else 'do'}, so this item stays under "
                             "General for now with the proposal kept on it." + (f" It was in {before} before." if before else "")})
        with trace.step("area", "Area proposed by the model, waiting (D16)") as st:
            st.data.update(info)
        return

    # Enough items propose it: it becomes a real area, spelt the way most of them spell it.
    spellings: dict[str, int] = {}
    for w in waiting:
        name = (w.get("meta") or {}).get("area_proposed") or said
        spellings[name] = spellings.get(name, 0) + 1
    name = max(spellings, key=lambda k: spellings[k])
    info.update({"after": name, "set_by": "model", "made_real": name,
                 "note": f"No area came with this item and none of the dataset's real areas fit, so the model proposed "
                         f"{said}. With this item, {len(waiting)} items propose it, which reaches the bar of {bar}, "
                         f"so {name} becomes a real area on the map. Every item that proposed it moves into it, "
                         "one step each below, and the map is marked to be rebuilt."
                         + (f" This item was in {before} before." if before else "")})
    with trace.step("area", "A new area made real (D16)") as st:
        st.data.update(info)
    for w in waiting:
        changed = _set_area(w, name, f"proposed by the model, and made a real area once {len(waiting)} items "
                                     f"proposed it (at least {bar})")
        if str(w["id"]) == str(item["id"]):
            item["meta"], item["sensitivity"] = w["meta"], w["sensitivity"]
        with trace.step("area_move", f"Moved into the new area {name} (D16)") as st:
            st.data.update({"item": str(w["id"]), "item_title": w["title"], "from": "General", "to": name,
                            "set_by": "model", **changed,
                            "note": f"This item had proposed {name} and waited under General. Now that the area "
                                    f"is real, it moves into it."
                                    + (" The area is one of health, money, legal or finance, so its sensitivity "
                                       "was raised to special." if changed["sensitivity"] else "")})
    with trace.step("area_map", "The map marked for a rebuild: an area changed (D17)") as st:
        st.data.update(mapping.queue(ds, s))
