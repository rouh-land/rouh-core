"""The watch list in words: a title on one line, the titles and the lists as Rouh's model reads them, and
every title as JSON for a copy kept elsewhere.
"""
from __future__ import annotations

import json

from .watchlist_kinds import SERIAL, STATUSES, UP_NEXT, Member, _mine, _norm, _owners
from .watchlist_lists import _in_list, _lists
from .watchlist_people import lists_of
from .watchlist_views import view


# --- for the model, and the page's tabs ------------------------------------------------------------------


def line(v: dict) -> str:
    bits = [f"#{v['number']} {v['title']}"]
    if v.get("years"):
        bits.append(f"({v['years']})")
    bits.append(f"- {v['kind_said'].lower()}, {v['status_said'].lower()}, {'watched' if v.get('watched') else 'not watched'}")
    if v.get("where"):
        bits.append(f"on {v['where']}")
    if v.get("episodes"):
        bits.append(f"{v['episodes_seen']} of {v['episodes']} episodes seen")
    if v.get("next") and v["status"] == "watching":
        bits.append(f"next S{v['next']['season']} E{v['next']['episode']}")
    if v.get("runtime"):
        bits.append(f"{v['runtime']} min" + (" an episode" if v["kind"] in SERIAL else ""))
    if v.get("my_rating"):
        bits.append(f"rated {v['my_rating']}/10")
    streams = [o["service"] for c in v.get("where_to_watch") or [] if c["country"] == "BG"
               for o in c["offers"] if o["kind"] in ("stream", "free", "ads")]
    if streams:
        bits.append("streams in Bulgaria on " + ", ".join(dict.fromkeys(streams)))
    if v.get("tags"):
        bits.append("tags: " + ", ".join(v["tags"]))
    if v.get("recommended_by"):
        bits.append(f"recommended by {v['recommended_by']}")
    return " ".join(bits)


def for_model(who, status: str = "", list_id=None, tag: str = "") -> str:
    rows = _in_list(_mine(who), list_id).order_by("rank", "number")
    if status == "watched":
        rows = rows.filter(watched=True)
    elif status == "up_next":
        rows = rows.filter(status__in=UP_NEXT)
    elif status in STATUSES:
        rows = rows.filter(status=status)
    names = {l.id: l.name for l in _lists(who)} if not isinstance(who, Member) else {}
    want = _norm(tag)
    rows = [i for i in rows[:400] if not want or any(_norm(t) == want for t in (i.tags or []))]
    out = []
    for i in rows[:200]:
        v = view(i)
        on = (["My list"] if v["my_list"] and names else []) + [names[x] for x in v["lists"] if x in names]
        out.append(line(v) + (f" [on {', '.join(on)}]" if on and names else ""))
    return "\n".join(out)


def lists_for_model(who) -> str:
    rows = lists_of(who)
    mine = _owners(who).filter(on_my_list=True, status__in=UP_NEXT).count()
    head = f"My list: just them; {mine} left to watch"
    if not rows:
        return (head + ". There are no other lists: make one with new_list (\"a list called With the kids\"). A "
                "list is shared on the Watch list page, where they type the person's email.")
    out = [head]
    for l in rows:
        ppl = ", ".join((p["name"] or p["email"]) + " (" + ("view only" if p["role"] == "view" else "view and edit") +
                        ("" if p["joined"] else ", invited, not opened yet") + ")"
                        for p in l["people"])
        n = _owners(who).filter(entries__wlist_id=l["id"], status__in=UP_NEXT).count()
        out.append(f"{l['name']}: " + (f"shared with {ppl}" if ppl else "just them, not shared") +
                   f"; {n} left to watch")
    tags = all_tags(who)
    return "Lists:\n" + "\n".join(out) + (f"\nTags in use: {', '.join(tags)}." if tags else "")


def all_tags(who) -> list[str]:
    """Every tag on their titles, most used first."""
    count: dict = {}
    shown: dict = {}
    for tags in _mine(who).values_list("tags", flat=True):
        for t in tags or []:
            k = t.lower()
            count[k] = count.get(k, 0) + 1
            shown.setdefault(k, t)
    return [shown[k] for k in sorted(count, key=lambda k: (-count[k], k))]


def dump(who) -> str:
    """Every title as JSON, for a copy kept elsewhere."""
    return json.dumps([view(i) for i in _mine(who).order_by("rank", "number")], ensure_ascii=False, indent=1)
