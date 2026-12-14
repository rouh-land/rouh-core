"""Purple marks on the Creator Rouh: what is only there and never on a Rouh instance.

Petar, 14 December 2026: "every feature, page, rule, whatever is just for me, can you make it visible
in some way? Maybe purple border around the button and the page I am visiting. This way I can start
getting a sense of what goes out and what goes in and I can catch mistakes on that front."

**Where it shows.** Only on the Creator Rouh (`lean.preset` is "creator"); every other Rouh is handed
``{"on": False}`` and the page draws nothing. While the preset cannot be told, nothing shows either.

**What is marked, and from what.** Nothing here is a list kept by hand: every mark comes from the
same gate that keeps the thing off a Rouh instance, so a feature that moves out (or in) changes its
mark by itself.

- ``switches``: every switch only the Creator Rouh has on (`switches.creator_only`): the
  build-Rouh-faster genes of every `rouh/build_*.py` and the switch of every gene still on trial
  (`genes.trial_switch`). An element of the page that carries ``data-creator-key="switch:<name>"``
  (a notice, a row in Mutations' Other switches, a row in Start a run) is marked when its switch is.
- ``genes``: every gene whose switch is one of those. Its link in the navigation (``data-nav``) is
  marked.
- ``routes``: every gene's address, with whether it is creator-only. A page, and any link to it
  anywhere on the screen, is creator-only when the longest gene address it falls under belongs only
  to creator-only genes: /brief is not (the morning brief is every Rouh's, even though trial genes
  add to it), /evolution/testing is.
- ``lean``: the jobs of What Rouh keeps and runs that are off on a new install and run here
  (`lean.PRESETS`, Installed against Creator Rouh): the heartbeat, Synapse's night try, ...
- ``gates``: the two other gates of the Rouh that makes the releases: the release lines on Changes
  (`base_patches.makes_releases`) and the pull requests of rouh-core in Decisions (`contributions.here`).
- ``rule_scope``: a rule for its creator alone (`rules.scope_of`, "Only yours") is never sent to
  other Rouhs, so on the Creator Rouh it is marked.
"""
from __future__ import annotations

import logging

log = logging.getLogger("rouh.creator_marks")

#: What a marked thing says when the pointer rests on it.
SAID = "Creator only, not on instances"
OFF = {"on": False}


def here(org_id=None) -> bool:
    """Whether this is the Creator Rouh. Never raises: when it cannot be told, it is not."""
    try:
        from . import lean

        return lean.preset(org_id) == "creator"
    except Exception:  # noqa: BLE001 - no marks rather than a broken page
        log.exception("creator marks: whether this is the Creator Rouh could not be told")
        return False


def lean_only() -> list[str]:
    """The jobs off on a new install that run on the Creator Rouh, by the two presets."""
    from . import lean

    out = []
    for item in lean.ITEMS:
        if item.kind != "job":
            continue
        installed = lean.PRESETS["installed"].get(item.id, ("on", None))[0]
        creator = lean.PRESETS["creator"].get(item.id, ("on", None))[0]
        if installed == "off" and creator != "off":
            out.append(item.id)
    return out


def creator_genes(switch_names) -> list[dict]:
    """Every gene of Rouh's own with its address, whether it is creator-only, and its switch."""
    from . import genes

    out = []
    for m in genes.GENES:
        sw = m.get("switch") or genes.trial_switch(m)
        out.append({"id": m["id"], "route": m.get("route") or "", "switch": sw or "",
                    "creator": bool(sw) and sw in switch_names, "name": m.get("name", "")})
    return out


def facts() -> dict:
    """Everything the marks are drawn from, whatever Rouh this is: the inventory's source too."""
    from . import switches

    names = switches.creator_only()
    gs = creator_genes(names)
    routes: dict[str, bool] = {}
    for g in gs:
        if g["route"]:
            # An address is creator-only only while every gene at it is.
            routes[g["route"]] = routes.get(g["route"], True) and g["creator"]
    return {
        "switches": sorted(names),
        "genes": sorted(g["id"] for g in gs if g["creator"]),
        "routes": [{"route": r, "creator": c} for r, c in sorted(routes.items())],
        "lean": lean_only(),
        "rule_scope": "creator",
        "gates": gates(),
    }


def gates() -> list[str]:
    """The other gates that let a thing only onto the Rouh that makes Rouh's releases, as the keys the
    page marks: the release lines on Changes (`base_patches.makes_releases`) and the pull requests of
    rouh-core waiting in Decisions (`contributions.here`)."""
    out = []
    try:
        from . import base_patches

        if base_patches.makes_releases():
            out.append("gate:makes_releases")
    except Exception:  # noqa: BLE001 - not marked rather than a broken page
        log.exception("creator marks: makes_releases could not be read")
    try:
        from . import contributions

        if contributions.here():
            out.append("source:contribution")
    except Exception:  # noqa: BLE001
        log.exception("creator marks: contributions.here could not be read")
    return out


def for_page(who) -> dict:
    """What `#rouhCreatorMarks` tells the page: nothing at all but on Petar's Creator Rouh."""
    org = getattr(who, "org_id", None) or None if who is not None else None
    if who is None or not here(org):
        return dict(OFF)
    try:
        return {"on": True, "said": SAID, **facts()}
    except Exception:  # noqa: BLE001 - no marks rather than a broken page
        log.exception("creator marks: not read for the page")
        return dict(OFF)
