"""Built for you: one month of what Rouh built for its owner, in their own words, and sharing it on
rouh.land with their yes (task 197, step 197-09, items 8 and 14).

Petar, 1 December 2026: "A monthly 'what I built for you' page that an owner can share in one tap, with
their yes", and "a weekly page and post: each change in the owner's own words and what Rouh built, with
the owner's yes". The page is Evolution's Built for you (`rouh/web/builtforyou.py`, `builtforyoupage.js`);
the public side is rouh.land's `/built/` (the rouh-land repository, `pool/built.py`).

Where a month comes from: the gene log (`rouh/genelog.py`). Every change that landed is a
`GeneLogCommit`, and its events carry where it was asked for (`genelog.source_of`): the run that landed
it, and what started that run. One entry is one run: the owner's request, in their words, and every
change it landed. A change the nightly run built is "overnight", nobody asked. Rouh's own work, the
nightly refactoring, a Rouh update and changes landed by hand are not things built for the owner and are
left out.

What leaves Rouh: only on `share`, which an administrator calls after seeing exactly the entries ticked,
each its words (theirs or as they edited them), what was built, the genes it grew and the day. Never the
owner's name, a run, a commit or anything else. A secret in an entry stops it from being ticked at all;
a person's name, an address or a number is flagged and starts unticked. rouh.land takes at most 60
entries a month (`MOST`).
"""
from __future__ import annotations

import calendar
import json
import logging
import re
import time
from datetime import datetime

log = logging.getLogger(__name__)

#: What rouh.land takes for one month (its `api/built`), and the lengths of an entry's words.
MOST = 60
WORDS_MOST = 400
GENES_MOST = 6
#: Where a change was asked for (`genelog.SOURCES`) and the kind of entry it makes here.
ASKED = ("chat", "feedback", "mutation")
OVERNIGHT = ("night",)
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
#: A request quoted inside a brief: "Petar's words: \"yes please, go\"" gives yes please, go.
QUOTE = re.compile(r"[\"“]([^\"“”\n]{12,400})[\"”]")
PREFIX = re.compile(r"^(?:rouh|one|core|guard|site|deploy)\s*:\s*", re.I)


class Refused(ValueError):
    """Something this page will not do, with the reason in words."""


def _m():
    from . import models

    return models


def _cut(value, most: int = WORDS_MOST) -> str:
    text = " ".join(str(value or "").split()).replace("—", "-")
    return text if len(text) <= most else text[: most - 1].rstrip() + "…"


# --- the month -----------------------------------------------------------------------------------
def this_month(who) -> str:
    from . import clock

    with clock.person(who):
        now = clock.now()
    return f"{now.year:04d}-{now.month:02d}"


def bounds(who, month: str) -> tuple[float, float, int]:
    """The month's first and last moment on the person's own clock, as Unix seconds, and its days."""
    from . import clock

    if not MONTH_RE.match(month or ""):
        raise Refused("A month is YYYY-MM, such as 2026-11.")
    y, m = int(month[:4]), int(month[5:])
    zone = clock.zone_of(who)
    start = datetime(y, m, 1, tzinfo=zone).timestamp()
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=zone).timestamp()
    return start, end, calendar.monthrange(y, m)[1]


def shift(month: str, by: int) -> str:
    y, m = int(month[:4]), int(month[5:]) - 1 + by
    return f"{y + m // 12:04d}-{m % 12 + 1:02d}"


def owners_words(brief: str, title: str = "") -> str:
    """The owner's request in their own words: the first request quoted in the run's brief, else its
    first line, else the run's title."""
    head = str(brief or "")[:2500]
    for mm in QUOTE.finditer(head):
        said = mm.group(1).strip()
        if len(said.split()) >= 3:
            return _cut(said)
    for line in head.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return _cut(line)
    return _cut(title)


def what_built(subject: str) -> str:
    text = PREFIX.sub("", " ".join(str(subject or "").split()))
    return _cut(text[:1].upper() + text[1:]) if text else ""



#: "gene" is Rouh's own word for one feature it built; the page is the owner's, so a commit's subject says
#: "feature" (task 197, step 197-43: Daniel read "eight genes about mail" as jargon twice). The Gene Pool,
#: the gene log and gene therapy keep their names, and the owner's own edits are never touched.
_GENE = re.compile(r"\b([Gg])ene(s?)\b(?!\s+(?:[Pp]ool|[Ll]og|[Tt]herapy))")


def _plain(text: str) -> str:
    return _GENE.sub(lambda m: ("F" if m.group(1) == "G" else "f") + "eature" + m.group(2), text or "")


def entries(who, month: str) -> list[dict]:
    """The month's entries, newest first: {"id", "kind": "asked"|"overnight", "words", "built", "more",
    "genes", "at", "day", "run", "commits"}, with the person's own edits in place of Rouh's words."""
    m = _m()
    org = str(who.org_id)
    start, end, _days = bounds(who, month)
    commits = list(m.GeneLogCommit.objects.filter(org_id=org, at__gte=start, at__lt=end)
                   .order_by("at").values("sha", "at", "subject"))
    if not commits:
        return []
    shas = [c["sha"] for c in commits]
    sources: dict[str, dict] = {}
    genes_of: dict[str, list[int]] = {}
    for ev in (m.GeneLogEvent.objects.filter(org_id=org, commit__in=shas)
               .order_by("at").values("commit", "data", "root_id", "gene_id")):
        src = (ev["data"] or {}).get("source") if isinstance(ev["data"], dict) else None
        if src and ev["commit"] not in sources:
            sources[ev["commit"]] = src
        genes_of.setdefault(ev["commit"], [])
        root = ev["root_id"] or ev["gene_id"]
        if root and root not in genes_of[ev["commit"]]:
            genes_of[ev["commit"]].append(root)
    names = dict(m.GeneLogGene.objects.filter(org_id=org, id__in={g for v in genes_of.values() for g in v})
                 .values_list("id", "name"))
    groups: dict[str, dict] = {}
    for c in commits:
        src = sources.get(c["sha"]) or {}
        frm = src.get("from", "")
        if frm in ASKED:
            kind = "asked"
        elif frm in OVERNIGHT:
            kind = "overnight"
        else:
            continue
        # One thing is one run; a change landed with no run (a night before runs were written down) is
        # one thing with every change that says the same night, else one of its own.
        said = re.sub(r"[^a-z0-9]+", "-", str(src.get("words") or "").lower()).strip("-")[:48]
        key = (f"run-{src['run']}" if src.get("run") else f"{kind}-{said}" if said
               else f"change-{c['sha'][:12]}")
        g = groups.setdefault(key, {"id": key, "kind": kind, "run": src.get("run", ""), "said": src.get("words", ""),
                                    "subjects": [], "genes": [], "at": c["at"], "commits": []})
        g["at"] = max(g["at"], c["at"])
        g["commits"].append(c["sha"][:12])
        built = what_built(c["subject"])
        if built and built not in g["subjects"]:
            g["subjects"].append(built)
        for gid in genes_of.get(c["sha"], []):
            name = names.get(gid)
            if name and name not in g["genes"]:
                g["genes"].append(name)
    runs = {g["run"] for g in groups.values() if g["run"]}
    briefs = {r["id"]: r for r in m.Run.objects.filter(id__in=runs).values("id", "brief", "title")} if runs else {}
    row = m.BuiltMonth.objects.filter(org_id=org, user_id=str(who.user_id), month=month).first()
    edits = (row.edits or {}) if row is not None else {}
    shared = set(row.shared or []) if row is not None and row.state == "shared" else set()
    from . import clock

    out = []
    with clock.person(who):
        for g in groups.values():
            words = ""
            if g["kind"] == "asked":
                r = briefs.get(g["run"])
                words = owners_words(r["brief"], r["title"]) if r else _cut(g["said"])
            subjects = [_plain(x) for x in g["subjects"]] or ["A change to Rouh"]
            e = {"id": g["id"], "kind": g["kind"], "words": words, "built": subjects[0], "more": subjects[1:12],
                 "genes": g["genes"][:GENES_MOST], "at": g["at"], "day": clock.moment(g["at"]).day if clock.moment(g["at"]) else 1,
                 "run": g["run"], "commits": g["commits"][:20], "shared": g["id"] in shared, "edited": False}
            ed = edits.get(g["id"]) or {}
            if ed.get("words") is not None:
                e["words"], e["edited"] = _cut(ed["words"]), True
            if ed.get("built"):
                e["built"], e["edited"] = _cut(ed["built"]), True
            e["flags"] = flags(who, e)
            if any(f["level"] == "block" for f in e["flags"]):
                e["words"], e["built"] = _masked(e["words"]), _masked(e["built"])
            out.append(e)
    out.sort(key=lambda e: -e["at"])
    # A night that ran twice (two runs, the same night) is one thing: its newest, with both runs' parts.
    merged, seen = [], {}
    for e in out:
        k = e["built"] if e["kind"] == "overnight" else None
        if k and k in seen:
            first = seen[k]
            first["more"] = (first["more"] + [x for x in e["more"] if x not in first["more"]])[:12]
            first["genes"] = (first["genes"] + [g for g in e["genes"] if g not in first["genes"]])[:GENES_MOST]
            first["commits"] = (first["commits"] + e["commits"])[:20]
            continue
        if k:
            seen[k] = e
        merged.append(e)
    return merged


def _masked(text: str) -> str:
    """A secret is never shown whole, here either."""
    from . import genepool as gp

    for _what, rx in gp.SECRETS:
        text = rx.sub(lambda mm: gp._mask(mm.group(0)), text)
    return text


# --- what must not leave -------------------------------------------------------------------------
_NAMES: dict[str, tuple[float, object]] = {}


def _names_re(org: str):
    from . import genepool

    got = _NAMES.get(org)
    if got is None or time.time() - got[0] > 300:
        got = (time.time(), genepool._people_re(genepool.people(org)))
        _NAMES[org] = got
    return got[1]


def flags(who, e: dict) -> list[dict]:
    """What a person should see before an entry leaves: {"level": "block"|"look", "what", "found"}. A
    secret is shown masked and blocks; the rest are looked at, and start unticked."""
    from . import genepool as gp

    out, seen = [], set()

    def add(level, what, found, mask=False):
        if (what, found) in seen:
            return
        seen.add((what, found))
        out.append({"level": level, "what": what, "found": gp._mask(found) if mask else _cut(found, 80)})
    text = " \n ".join([e.get("words") or "", e.get("built") or ""] + list(e.get("genes") or []))
    for what, rx in gp.SECRETS:
        for mm in rx.finditer(text):
            add("block", f"A secret ({what})", mm.group(0), mask=True)
    for mm in gp.EMAIL.finditer(text):
        if not gp.OPEN_DOMAINS.search(mm.group(0).split("@")[1]):
            add("look", "An email address", mm.group(0))
    for mm in gp.PHONE.finditer(text):
        if sum(ch.isdigit() for ch in mm.group(0)) >= 9:
            add("look", "A phone number, or a number like one", mm.group(0))
    for mm in gp.IBAN.finditer(text):
        add("look", "A bank account number", mm.group(0), mask=True)
    for mm in gp.PATH.finditer(text):
        add("look", "A path on this machine", mm.group(0))
    for mm in gp.IP.finditer(text):
        if not mm.group(0).startswith(("127.", "0.")):
            add("look", "A machine's address", mm.group(0))
    names = _names_re(str(who.org_id))
    if names is not None:
        for mm in names.finditer(text):
            add("look", "A person's or the company's name", mm.group(0))
    return out


# --- the page ------------------------------------------------------------------------------------
def _row(who, month: str):
    return _m().BuiltMonth.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), month=month).first()


def _connected(org: str) -> bool:
    from . import genepool

    mem = genepool.membership(org)
    return bool(mem is not None and getattr(mem, "status", "") == "member" and (mem.private_key or mem.public_key))


def view(who, month: str = "") -> dict:
    """Everything the page shows for a month."""
    from . import clock

    month = month or this_month(who)
    current = this_month(who)
    if month > current:
        raise Refused("That month has not come yet.")
    _start, _end, days = bounds(who, month)
    items = entries(who, month)
    row = _row(who, month)
    with clock.person(who):
        today = clock.now().day if month == current else 0
    shared_ids = set(row.shared or []) if row is not None and row.state == "shared" else set()
    have = {e["id"] for e in items}
    share = {"state": row.state if row is not None else "", "count": len(shared_ids & have) if shared_ids else 0,
             "at": row.shared_at if row is not None else None, "page": row.page if row is not None else "",
             "new_since": 0}
    if share["state"] == "shared" and row is not None and row.shared_at:
        share["new_since"] = sum(1 for e in items if e["id"] not in shared_ids and e["at"] > row.shared_at)
    y, mo = int(month[:4]), int(month[5:])
    return {"ok": True, "month": month, "name": f"{calendar.month_name[mo]} {y}", "days": days, "today": today,
            "current": month == current, "before": shift(month, -1), "after": shift(month, 1) if month < current else "",
            "entries": items, "counts": {"all": len(items), "asked": sum(1 for e in items if e["kind"] == "asked"),
                                         "overnight": sum(1 for e in items if e["kind"] == "overnight")},
            "share": share, "admin": bool(getattr(who, "is_admin", False)), "connected": _connected(str(who.org_id)),
            "rouh": _rouh_name(str(who.org_id)), "most": MOST, "weekly": _weekly()}


def _rouh_name(org: str) -> str:
    try:
        from . import genepool

        mem = genepool.membership(org)
        if mem is not None and getattr(mem, "name", ""):
            return str(mem.name)
    except Exception:  # noqa: BLE001 - the name only words a sentence
        log.exception("reading this Rouh's name in the Pool")
    try:
        from . import birth

        born = birth.current(org)
        return str(getattr(born, "name", "") or "")
    except Exception:  # noqa: BLE001 - the name only words a sentence
        return ""


def _weekly() -> str:
    from . import site

    return site.url("/built/")


def edit(who, month: str, entry_id: str, *, words=None, built=None) -> dict:
    """The person's own words for an entry, kept for this month, in place of Rouh's."""
    if not entry_id or len(entry_id) > 64:
        raise Refused("Which entry?")
    if built is not None and not _cut(built):
        raise Refused("Say what was built, in a few words.")
    m = _m()
    row, _ = m.BuiltMonth.objects.get_or_create(org_id=str(who.org_id), user_id=str(who.user_id), month=month,
                                                defaults={"updated_at": time.time()})
    edits = dict(row.edits or {})
    ed = dict(edits.get(entry_id) or {})
    if words is not None:
        ed["words"] = _cut(words)
    if built is not None:
        ed["built"] = _cut(built)
    edits[entry_id] = ed
    row.edits, row.updated_at = edits, time.time()
    row.save(update_fields=["edits", "updated_at"])
    return view(who, month)


def body(who, month: str, picked: list[str]) -> dict:
    """Exactly what goes to rouh.land for these entries: refused if one holds a secret, or too many."""
    picked = [str(x) for x in picked or []]
    if len(picked) > MOST:
        raise Refused(f"rouh.land takes at most {MOST} for a month. Untick {len(picked) - MOST}.")
    by_id = {e["id"]: e for e in entries(who, month)}
    out = []
    for pid in picked:
        e = by_id.get(pid)
        if e is None:
            raise Refused("One of the ticked entries is no longer in this month. Open the page again.")
        if any(f["level"] == "block" for f in e["flags"]):
            raise Refused("A ticked entry holds a secret, which never leaves Rouh. Edit it out first.")
        out.append({"id": e["id"], "at": int(e["at"]), "kind": e["kind"], "words": e["words"][:WORDS_MOST],
                    "built": e["built"][:WORDS_MOST], "genes": [g[:60] for g in e["genes"][:GENES_MOST]]})
    return {"month": month, "entries": out}


def _pool(who):
    from . import genepool

    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this Rouh shares it.")
    org = str(who.org_id)
    if not _connected(org):
        raise Refused("Sharing needs this Rouh connected to rouh.land (Rouh Land Account).")
    return genepool.membership(org)


def share(who, month: str, picked: list[str]) -> dict:
    """The person's yes: these entries, and only these, public on rouh.land for this month. What was
    shared before and is not ticked now is taken down by the same call."""
    from . import genepool

    mem = _pool(who)
    b = body(who, month, picked)
    if not b["entries"]:
        return take_down(who, month)
    try:
        got = genepool.call(mem, "POST", "api/built", b)
    except genepool.Refused as exc:
        log.warning("built for you: sharing %s failed: %s", month, exc)
        raise Refused("Nothing was shared, and nothing changed: rouh.land could not take it just now. "
                      "Try again in a minute.") from None
    if got.get("error"):
        raise Refused(f"Nothing was shared: {got['error']}")
    m = _m()
    row, _ = m.BuiltMonth.objects.get_or_create(org_id=str(who.org_id), user_id=str(who.user_id), month=month,
                                                defaults={"updated_at": time.time()})
    row.shared = [e["id"] for e in b["entries"]]
    row.state, row.shared_at, row.shared_by = "shared", time.time(), str(who.user_id)
    row.page = str(got.get("page") or "")
    row.updated_at = time.time()
    row.save()
    log.info("built for you: %s shared %d entries of %s", who.user_id, len(row.shared), month)
    return {**view(who, month), "said": f"Shared {len(row.shared)} on rouh.land.", "page": row.page}


def take_down(who, month: str) -> dict:
    from . import genepool

    mem = _pool(who)
    try:
        got = genepool.call(mem, "POST", "api/built", {"month": month, "remove": True})
    except genepool.Refused as exc:
        log.warning("built for you: taking %s down failed: %s", month, exc)
        raise Refused("It is still up: rouh.land could not take it down just now. Try again in a minute.") from None
    if got.get("error"):
        raise Refused(f"It is still up: {got['error']}")
    row = _row(who, month)
    if row is not None:
        row.shared, row.state, row.updated_at = [], "down", time.time()
        row.save(update_fields=["shared", "state", "updated_at"])
    return {**view(who, month), "said": "Taken down from rouh.land."}


def summary(who, month: str = "") -> str:
    """One sentence for a chat or the voice: what Rouh built this month."""
    v = view(who, month)
    c = v["counts"]
    if not c["all"]:
        return f"Nothing built for you in {v['name']} yet."
    return (f"In {v['name']} I built {c['all']} thing{'s' if c['all'] != 1 else ''} for you: "
            f"{c['asked']} you asked for, and {c['overnight']} overnight.")


def preview_file(who, month: str, picked: list[str] | None = None) -> str:
    """The month as rouh.land's `built_preview` reads it, for a draft that is looked at and not posted."""
    items = entries(who, month)
    ids = picked if picked is not None else [e["id"] for e in items if not e["flags"]][:MOST]
    b = body(who, month, ids)
    return json.dumps({"rouh": _rouh_name(str(who.org_id)), "entries": b["entries"]}, ensure_ascii=False, indent=1)
