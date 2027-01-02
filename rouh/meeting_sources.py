"""What to raise reads what ‹he› already has: the owner's own company's goals, what ‹he› wants from the
company ‹he› is about to meet, the contract or offer with it, who each guest is to ‹him›, and what ‹he›
promised them in Slack.

‹Owner›, 28 December 2026: "you look up people on a Scheduled meeting, you researched them in LinkedIn,
you checked all my previous communication, you looked at the goals of our company and our contracts, and
also looked at the transcripts of our meetings. Then you suggested what I should do before the meeting
according to what I have promised them and what I should talk to whom in the meeting to steer it in the
right direction."

What to raise (`rouh/meeting_brief.py`) read the mail, the earlier meetings, Slack and what was attached to
the invitation. This finds the rest, with no model call of its own: everything here is looked up in the
workspace, in Synapse Master, in the contacts and in Drive, and goes into the one question What to raise
asks for a meeting anyway. It is gathered only when that question is about to be asked, so it never makes a
reading be made again.

**What may be read.** The rule is the owner's: nothing from another client's contract and no private matter
may appear. So it is held here, in code, and not left to the model:

- The meeting's silo is its calendar's (`rouh/silos.py`), or else its guests'. Goals, contracts and notes
  are read only for a meeting in our own company's silo, and only from the workspace folders, the memory and
  the Drive folders of that silo. A family meeting, or one in no silo, reads none of them.
- A task or a file is read for a meeting only when its title, its name or its folder names the company the
  guests come from. A document must also name the company in its own words, and one whose name names
  another company is left out.
- Our own company's goals are given without anything about money, investors or people's pay.
- A sentence that names another company Rouh knows of (`others`) is taken out of all of it before the model
  sees it. Losing a harmless sentence is the price, and it is the right way round.
- A guest at a public mail service with no company on their contact has no company to look for, and gets
  only who they are.

**Every point says where it came from.** Each source has a short mark (`Refs`): E1 is the first email, C1 the
first contract. The model names the marks a point rests on, and `Refs.said` turns them into words and a link;
a mark that was never given is nothing, and a point with none is not shown.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from pathlib import Path

from . import clock

log = logging.getLogger("rouh.meeting_sources")

#: How many of each are read, and how much of each, in characters.
MOST_TASKS, TASK_CHARS = 3, 2600
MOST_CONTRACTS, CONTRACT_CHARS = 2, 6000
MOST_GOALS, GOAL_CHARS = 8, 260
MOST_SAID, SAID_CHARS = 3, 700
MOST_PROMISES = 6
#: How long all of it may take, and Drive's part of it, in seconds.
SECONDS, DRIVE_SECONDS = 40.0, 20.0
#: How many files of Drive are looked at by name, and how many are opened.
DRIVE_LISTED, DRIVE_OPENED = 25, 4

#: What a contract or an offer is called, the binding ones first: (rank, words).
PAPERS = (
    (0, r"contracts?|agreements?|msa|sow|statement[ _-]of[ _-]work|order[ _-]?forms?|договор\w*|"
        r"споразумени\w*"),
    (1, r"sla|dpa|nda|service[ _-]level|annex\w*|анекс\w*"),
    (2, r"proposals?|offers?|quotes?|quotations?|оферт\w*|предложени\w*"),
)
#: The kinds of file whose words are read, and folders that hold working material, not the paper itself.
READABLE = (".pdf", ".docx", ".doc", ".odt", ".rtf", ".md", ".txt")
NOT_IN = {"node_modules", ".git", "source-code", "temp", "images", "research", "designs", "context", "old",
          "archive"}
#: What a line about where the company is going says, and what is never taken from it.
GOAL = re.compile(r"\b(goals?|objectives?|priorit(?:y|ies)|okrs?|mission|we aim|our aim|цел|цели|целта|"
                  r"приоритет\w*|мисия\w*)\b", re.I)
GOAL_HEADING = re.compile(r"\b(goals?|objectives?|priorit(?:y|ies)|okrs?|mission|vision|where we are going|"
                          r"цели|приоритети|мисия|визия)\b", re.I)
MONEY = re.compile(r"\b(runway|burn\w*|raise[ds]?|raising|round|series [a-e]|investors?|investees?|funds?|"
                   r"funding|valuation|equity|shares?|salar\w+|payroll|debts?|loans?|post-money|pre-money|"
                   r"bank balance|losses)\b", re.I)
#: The headings of our own company's page under which other companies and people are listed.
LISTS = re.compile(r"\b(clients?|customers?|pipeline|prospects?|partners?|people|team|investors?|financ\w+|"
                   r"runway|corporate|competit\w+)\b", re.I)
#: Words a domain may be called that are days and months in any sentence.
DAYS = set("monday tuesday wednesday thursday friday saturday sunday january february march april june july "
           "august september october november december today".split())
#: A company's legal form, no part of what it is called.
FORM = re.compile(r"[\s,]+(inc|incorporated|llc|ltd|limited|corp|corporation|gmbh|plc|ag|sa|srl|bv|ab|oy|"
                  r"eood|ood|ead|ad|еоод|оод|еад|ад)\.?$", re.I)


# --- the marks -----------------------------------------------------------------------------------


class Refs:
    """The sources of one reading by their marks: {"E1": {"label", "link"}}."""

    def __init__(self) -> None:
        self.held: dict[str, dict] = {}

    def add(self, letter: str, label: str, link: str = "") -> str:
        n = 1 + sum(1 for k in self.held if re.fullmatch(letter + r"\d+", k))
        mark = f"{letter}{n}"
        self.held[mark] = {"label": " ".join(str(label or "").split())[:90], "link": str(link or "")}
        return mark

    def said(self, given, most: int = 2) -> list[dict]:
        """The sources behind a point, each once, or [] when it named none that was given."""
        if isinstance(given, str):
            given = re.findall(r"[A-Z]\d+", given.upper())
        out = []
        for one in given if isinstance(given, list) else []:
            got = self.held.get(str(one or "").strip().strip("[]").upper())
            if got and got not in out:
                out.append(got)
        return out[:most]


# --- who they are and whose they are --------------------------------------------------------------


def _bare(name) -> str:
    """A company's name without its legal form."""
    said = " ".join(str(name or "").split()).strip(" ,.")
    for _ in range(2):
        said = FORM.sub("", said).strip(" ,.")
    return said


def _label(name: str) -> str:
    """A domain's name for a company, found with its words apart too: "harborbank" is Harbor Bank."""
    return r"[\s_-]?".join(re.escape(c) for c in name) if len(name) > 5 else re.escape(name)


def _pattern(names, *, labels=()) -> re.Pattern | None:
    """What finds any of these names in words. A name of two words or more is found however it is
    written; one word only when it is not all in small letters, so a company called Target is not found
    in "the target". `labels` are names as a domain gives them ("hbk"), found as HbK and HBK."""
    many = sorted({re.escape(n) for n in names if len(n.split()) > 1}, key=len, reverse=True)
    one = sorted({re.escape(n) for n in names if len(n.split()) == 1 and len(n) > 2}
                 | {_label(n) for n in labels if len(n) > 2}, key=len, reverse=True)
    parts = []
    if many:
        parts.append(r"(?i:" + "|".join(m.replace(r"\ ", r"[\s_-]+") for m in many) + ")")
    if one:
        parts.append(r"(?=\w*[A-ZА-Я])(?i:" + "|".join(one) + ")")
    return re.compile(r"(?<![^\W_])(?:" + "|".join(parts) + r")(?![^\W_])") if parts else None


class Company:
    """The company a meeting's guests come from: what it is called, and what finds it."""

    def __init__(self, names, labels) -> None:
        self.names = [n for n in dict.fromkeys(_bare(n) for n in names) if len(n) > 2]
        self.labels = [n for n in dict.fromkeys(labels) if len(n) > 2]
        self.found = _pattern(self.names, labels=self.labels)

    def __bool__(self) -> bool:
        return self.found is not None

    def in_words(self, text) -> bool:
        return bool(self.found and self.found.search(str(text or "")))

    def in_folder(self, folder) -> bool:
        """Whether a folder on the way to it is the company's own: "work/hbk", "clients/harbor-bank"."""
        slugs = {re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-") for n in self.names + self.labels} - {""}
        return any(re.sub(r"^\d+(-\d+)*\.", "", p) in slugs for p in str(folder or "").lower().split("/"))


def _dataset(who):
    from .synapse import db, master

    return master.of(str(who.org_id), str(who.user_id)) if db.ready() else None


def company_of(who, people: list[dict]) -> Company:
    """The guests' company, by their domains, what LinkedIn and the contacts call it. A guest at a public
    mail service brings only the company on their own contact."""
    from . import meeting_people, meeting_prep, meeting_slack

    own = meeting_prep.own_domains(meeting_prep.own_addresses(who))
    ds = _dataset(who)
    names, labels = [], []
    for one in people:
        domain = str(one.get("email") or "").rsplit("@", 1)[-1].lower()
        names += [one.get("organisation") or "", (one.get("linkedin") or {}).get("company") or ""]
        if domain in meeting_prep.PUBLIC_MAIL or domain in own or "." not in domain:
            continue
        labels.append(meeting_slack._company(domain))
        if ds is not None:
            names += meeting_people._contact_orgs(ds, domain)
    ours = own_names(who)
    return Company([n for n in names if _bare(n).lower() not in {o.lower() for o in ours}], labels)


def own_names(who) -> list[str]:
    """What our own company is called: on the owner's card, and by its own domains."""
    from . import meeting_prep, meeting_slack, owner

    out = [meeting_slack._company(d) for d in
           meeting_prep.own_domains(meeting_prep.own_addresses(who))]
    try:
        out.append(_bare(getattr(owner.of(str(who.user_id)), "company", "")))
    except Exception:  # noqa: BLE001 - the domains still name it
        log.info("the owner's company could not be read")
    return [n for n in dict.fromkeys(out) if n]


def silo_of(who, event: dict, people: list[dict]) -> str:
    """The one silo a meeting is in: its calendar's, else the one all its guests' addresses are in."""
    from . import silos

    user, org = str(who.user_id), str(who.org_id or "")
    key = silos.of_calendar(user, org, event.get("calendar_id"))[0]
    if not key:
        theirs = {silos.of_address(user, org, one.get("email"))[0] for one in people}
        key = theirs.pop() if len(theirs) == 1 else ""
    return key if key in silos.by_key(user, org) else ""


def our_silo(who, silo: str) -> bool:
    """Whether a silo is our own company's, by its own mail domains."""
    from . import meeting_prep, silos

    return bool(silo) and silo in {
        silos.of_address(str(who.user_id), str(who.org_id or ""), "x@" + d)[0]
        for d in meeting_prep.own_domains(meeting_prep.own_addresses(who))}


def others(who, company: Company) -> re.Pattern | None:
    """What finds the name of any other company Rouh knows of: every contact's, every one LinkedIn
    or a domain gave, and those our own company's page lists as clients."""
    from . import meeting_people, meeting_prep, meeting_slack
    from .synapse import db

    names: set[str] = set()
    labels: set[str] = set()
    ds = _dataset(who)
    if ds is not None:
        for row in db.rows(
                "SELECT DISTINCT unnest(ARRAY[meta->>'organisation', meta->'linkedin'->>'company', "
                "meta->'icloud'->>'organisation']) AS org FROM synapse.item WHERE dataset_id = %s "
                "AND kind = 'person' AND deleted_at IS NULL LIMIT 20000", (str(ds["id"]),)):
            names.add(_bare(row.get("org")))
        # And a company with no name on anybody's contact, by its domain, where two people or more are at it.
        for row in db.rows(
                "SELECT split_part(value, '@', 2) AS domain FROM synapse.identity WHERE scope_id = %s "
                "AND type = 'email' GROUP BY 1 HAVING count(*) > 1 LIMIT 20000", (str(ds["id"]),)):
            if row.get("domain") and row["domain"] not in meeting_prep.PUBLIC_MAIL:
                labels.add(meeting_slack._company(row["domain"]))
    for held in meeting_people._setting(who, meeting_people.DOMAINS).values():
        if isinstance(held, dict):
            names.update(_bare(n) for n in list(held.get("learned") or []) + [held.get("site")])
    for _path, text in _own_pages(who):
        for heading, body in _sections(text):
            if re.search(r"\b(clients?|customers?|pipeline|prospects?)\b", heading, re.I):
                for bold in re.findall(r"\*\*([^*\n]{3,80})\*\*", body):
                    names.update(_bare(n) for n in re.split(r"[,;/]|\(.*?\)", bold))
    mine = " ".join(own_names(who) + company.names + company.labels).lower()
    keep = {n for n in names if 3 < len(n) <= 60 and n.lower() not in mine and not company.in_words(n)
            and not n.isdigit()}
    theirs = {re.sub(r"[^a-z0-9]", "", n.lower()) for n in own_names(who) + company.names + company.labels}
    return _pattern(keep, labels={n for n in labels if len(n) > 3 and n not in theirs and n not in DAYS})


def without(text: str, other: re.Pattern | None) -> str:
    """The words without any sentence that names another company; line by line, so lists keep their shape."""
    if other is None:
        return text
    out = []
    for line in str(text or "").splitlines():
        if other.search(line):
            line = " ".join(s for s in re.split(r"(?<=[.!?;|])\s+", line) if not other.search(s))
            if not line.strip():
                continue
        out.append(line)
    return "\n".join(out)


# --- the workspace --------------------------------------------------------------------------------


def _root() -> str:
    from .config import config

    return getattr(config, "assistant_repo", "") or ""


def _file(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")[:200_000]
    except OSError:
        return ""


def _sections(text: str) -> list[tuple[str, str]]:
    """A page's headings, each with the words under it."""
    parts = re.split(r"(?m)^#{1,4}\s+(.+)$", str(text or ""))
    return [("", parts[0])] + list(zip(parts[1::2], parts[2::2]))


def _own_pages(who) -> list[tuple[str, str]]:
    """The pages of the workspace's `_context` about our own company, by its name in theirs."""
    root = _root()
    folder = Path(root) / "_context"
    if not root or not folder.is_dir():
        return []
    ours = [re.sub(r"[^a-z0-9]+", "", n.lower()) for n in own_names(who)]
    out = []
    for path in sorted(folder.glob("*.md"))[:40]:
        flat = re.sub(r"[^a-z0-9]+", "", path.stem.lower())
        if any(n and n in flat for n in ours):
            out.append(("_context/" + path.name, _file(path)))
    return out


def standing(text: str) -> str:
    """A task's record cut to where it stands: the section of that name, else its first words."""
    for heading, body in _sections(text):
        if "where this stands" in heading.lower() and body.strip():
            return body.strip()
    return re.sub(r"(?m)^#.*$", "", str(text or "")).strip()


def _cut(text: str, most: int) -> str:
    text = re.sub(r"\n{3,}", "\n\n", str(text or "")).strip()
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " …"


def _in_silo(who, folder: str, silo: str) -> bool:
    from . import silos

    return bool(silo) and silos.of_project(str(who.user_id), str(who.org_id or ""), folder)[0] == silo


def _tasks(who, company: Company, silo: str) -> list[dict]:
    """Every task of the silo that is about this company, the live ones first and the newest first; the
    archived ones too, for the contract kept in one."""
    from .models import Task

    rows = (Task.objects.filter(number__isnull=False).exclude(folder="")
            .order_by("-updated_at").values("number", "title", "folder", "status", "summary", "updated_at",
                                             "created_at", "archived_at"))
    # bounded: the numbered tasks alone, a few hundred small rows, matched by name in one pass
    found = [r for r in rows if (company.in_words(r["title"]) or company.in_folder(r["folder"]))
             and _in_silo(who, r["folder"], silo)]
    order = {"in-progress": 0, "waiting": 0, "not-started": 1, "none": 1, "done": 2, "stopped": 3}
    found.sort(key=lambda r: (order.get(r["status"], 2), -(r["updated_at"] or r["created_at"] or 0)))
    return found


def _wanted(tasks: list[dict], other) -> list[dict]:
    """What we want from this company and where our work for it stands, from its own tasks."""
    out = []
    for row in [t for t in tasks if not t["archived_at"]][:MOST_TASKS]:
        text = standing(_file(Path(_root()) / row["folder"] / "AGENTS.md"))
        said = "\n".join(p for p in (str(row["summary"] or "").strip(), text) if p)
        said = _cut(without(said, other), TASK_CHARS)
        if said:
            out.append({"title": row["title"], "status": row["status"], "text": said,
                        "link": "/task/" + row["folder"].strip("/")})
    return out


def _goals(who, silo: str, other) -> list[dict]:
    """Our own company's goals, a line each."""
    from . import goals

    out = []
    for _path, text in _own_pages(who):
        for heading, body in _sections(text):
            if LISTS.search(heading):
                continue
            whole = bool(GOAL_HEADING.search(heading))
            for line in body.splitlines():
                line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s+(?:[a-z]\)\s+)?", "", line).strip().replace("**", "")
                if len(line) < 20 or MONEY.search(line) or not (whole or GOAL.search(line)):
                    continue
                if other is not None and other.search(line):
                    continue
                out.append({"text": _cut(line, GOAL_CHARS), "title": "Our company's goals", "link": ""})
    out = out[:MOST_GOALS]
    ours = _pattern(own_names(who), labels=own_names(who))
    if ours is None:
        return out
    try:
        for task in goals._goal_tasks():
            if len(out) >= MOST_GOALS:
                break
            if task.status in ("done", "stopped") or not _in_silo(who, task.folder, silo):
                continue
            said = without(f"{task.title}. {str(task.summary or '').splitlines()[0] if task.summary else ''}",
                           other).strip()
            # A goal of the company's own, not of a tool or a side of the owner's life kept beside it.
            if said and ours.search(said) and not MONEY.search(said):
                out.append({"text": _cut(said, GOAL_CHARS), "title": "Goal: " + task.title,
                            "link": "/task/" + task.folder.strip("/")})
    except Exception:  # noqa: BLE001 - the company's page is still its goals
        log.exception("the goals could not be read for What to raise")
    for one in _in_memory(who, silo, [own_names(who)[-1], "goal"]):
        if len(out) >= MOST_GOALS:
            break
        for line in re.split(r"(?<=[.!?])\s+|\n+", one["said"]):
            if (len(line) >= 20 and ours.search(line) and GOAL.search(line) and not MONEY.search(line)
                    and not (other is not None and other.search(line))):
                out.append({"text": _cut(line, GOAL_CHARS), "title": "You said to Rouh, "
                            + clock.moment(one["at"]).strftime("%-d %B %Y"), "link": ""})
                break
    return out


def _title(name: str) -> str:
    """A document's file name as a person says it: "Order-Form-v3.pdf" is Order Form v3."""
    stem, ext = os.path.splitext(str(name or ""))
    return " ".join(re.sub(r"[_\-]+", " ", stem if ext.lower() in READABLE else str(name)).split())


def _version(name: str) -> int:
    got = re.findall(r"(?<![a-z0-9])v(?:ersion)?[ _-]?(\d+)", name.lower())
    return int(got[-1]) if got else 0


def _document(name: str) -> str:
    """A document's name without its version, so two versions of one are one document."""
    said = re.sub(r"\b(v(ersion)?\s?\d+|\d+|final|draft|copy|short|signed|unsigned|new)\b", " ",
                  _title(name).lower())
    return re.sub(r"[^\w]+", "", said)


def _paper(name: str) -> int | None:
    """How binding a document sounds by its name, 0 the most, or None for no contract or offer."""
    flat = re.sub(r"[_.\-]+", " ", str(name or ""))
    for rank, words in PAPERS:
        if re.search(r"(?<!\w)(?:" + words + r")(?!\w)", flat, re.I):
            return rank
    return None


def _task_above(tasks: list[dict], rel: str) -> dict | None:
    return next((t for t in tasks if rel.startswith(t["folder"].strip("/") + "/")), None)


def _papers_in_workspace(who, company: Company, silo: str, tasks: list[dict], other) -> list[dict]:
    """The contracts and offers with this company kept in the silo's folders, the most binding first
    and the newest first; one of each document, whatever kinds of file it is kept as."""
    from . import silos, uploads

    root = Path(_root())
    if not _root() or not silo:
        return []
    tops = [f for f, key in silos.rule_map(str(who.user_id), str(who.org_id or ""))["project"].items()
            if key == silo]
    found, seen = [], set()
    for top in tops:
        for at, folders, files in os.walk(root / top):
            folders[:] = [f for f in folders if f.lower() not in NOT_IN and not f.startswith(".")]
            rel = os.path.relpath(at, root)
            if not _in_silo(who, rel, silo):
                continue
            for name in files:
                path = f"{rel}/{name}"
                rank = _paper(os.path.splitext(name)[0])
                if rank is None or not name.lower().endswith(READABLE) or path in seen:
                    continue
                task = _task_above(tasks, path)
                if not (company.in_words(name) or company.in_folder(rel) or task):
                    continue
                if other is not None and other.search(re.sub(r"[_\-]+", " ", name)):
                    continue
                seen.add(path)
                try:
                    changed = os.path.getmtime(root / path)
                except OSError:
                    continue
                found.append((rank, -changed, path, task))
    # The newest of a document is the one read: by its day, then by the version in its name.
    found.sort(key=lambda f: (f[0], int(f[1] // 86400), -_version(f[2]), f[2]))
    out, kept = [], set()
    for rank, changed, path, task in found[:8]:
        same = _document(os.path.basename(path))
        if same in kept:
            continue
        full = str(root / path)
        text = _file(full) if path.lower().endswith((".md", ".txt")) else (uploads.words_in(full) or "")
        if not company.in_words(text):
            continue
        kept.add(same)
        out.append({"title": _title(os.path.basename(path)), "rank": rank, "changed": -changed, "text": text,
                    "notes": _cut(without(str(task["summary"] or ""), other), 700) if task else "",
                    "link": "/task/" + task["folder"].strip("/") if task else "",
                    "where": "the workspace" + (f", the task “{task['title']}”" if task else "")})
        if len(out) >= MOST_CONTRACTS:
            break
    return out


# --- Drive ----------------------------------------------------------------------------------------


async def _papers_in_drive(who, company: Company, silo: str, other, services) -> list[dict]:
    """The contracts and offers with this company kept in Drive, found by its name. One in a folder of
    another silo is never opened, and one in no silo only when its own name names the company."""
    from asgiref.sync import sync_to_async

    from . import drive_files, silos

    drive = getattr(services, "drive", None) if services is not None else None
    names = (company.names[:1] or []) + [n.upper() for n in company.labels[:1]]
    if drive is None or not silo or not names:
        return []
    rows: dict[str, dict] = {}
    for got in await asyncio.gather(*(drive.search(n, DRIVE_LISTED) for n in names), return_exceptions=True):
        for one in got if isinstance(got, list) else []:
            rows.setdefault(one.get("id") or "", one)
    picked = []
    for one in rows.values():
        name = str(one.get("name") or "")
        rank = _paper(name)
        if rank is None or one.get("type") == "Folder" or \
                (other is not None and other.search(re.sub(r"[_\-]+", " ", name))):
            continue
        picked.append((rank, one))
    picked.sort(key=lambda p: str(p[1].get("modified") or ""), reverse=True)
    picked.sort(key=lambda p: p[0])
    files = await sync_to_async(drive_files.on)(who)
    out = []
    for rank, one in picked[:DRIVE_OPENED]:
        try:
            above, parents = [], (await drive.metadata(one["id"])).get("parents") or []
            while parents and len(above) < 6:
                above.append(parents[0])
                parents = (await drive.metadata(parents[0])).get("parents") or []
        except Exception:  # noqa: BLE001 - whose folder it is in is then not known
            pass
        key = await sync_to_async(silos.of_drive)(str(who.user_id), str(who.org_id or ""), above)
        if (key and key != silo) or (not key and not company.in_words(one["name"])):
            continue
        try:
            text = str((await drive.read(one["id"], files=files)).get("text") or "")
        except Exception as exc:  # noqa: BLE001 - one that cannot be opened is no source
            log.info("a contract in Drive could not be read before a meeting: %r", exc)
            continue
        if not company.in_words(text):
            continue
        out.append({"title": _title(one["name"]), "rank": rank, "changed": 0, "text": text,
                    "link": one.get("link") or "", "where": "Drive, last changed "
                    + str(one.get("modified") or "")[:10]})
        if len(out) >= MOST_CONTRACTS:
            break
    return out


# --- what was said, and what was promised ------------------------------------------------------------


def _in_memory(who, silo: str, words: list[str]) -> list[dict]:
    """The owner's own words to Rouh that hold all of these, newest first, from Synapse Master: only what is
    in this silo, and never anything private, special or not judged yet: [{"said", "at"}]."""
    from . import silos
    from .synapse import db, search

    ds = _dataset(who)
    if ds is None or not silo or not all(words):
        return []
    readers = silos.principals(silos.asker(frozenset({silo}), str(who.user_id)))
    rows = search.containing(str(ds["id"]), words, readers=readers, limit=60)
    ids = [str(r["id"]) for r in rows if r.get("kind") in ("chat_turn", "note")][:20]
    if not ids:
        return []
    return [{"said": str(r.get("body") or "").split(":\n\n", 1)[-1], "at": r["said_at"].timestamp()}
            for r in db.rows("SELECT body, said_at FROM synapse.item WHERE id = ANY(%s::uuid[]) AND source IN "
                             "('rouh-chat', 'rouh-memory') AND sensitivity = 'normal' AND %s = ANY(silos) "
                             "AND said_at IS NOT NULL ORDER BY said_at DESC", (ids, silo))]


def _said(who, company: Company, silo: str, other) -> list[dict]:
    """What the owner said to Rouh about this company, newest first (`_in_memory`)."""
    out = []
    for one in _in_memory(who, silo, company.names[0].split() if company.names else []):
        # His own words about them, a sentence or two round the name, not the whole of a long dictation.
        lines = [s for s in re.split(r"(?<=[.!?])\s+|\n+", one["said"]) if s.strip()]
        near = sorted({m for n, s in enumerate(lines) if company.in_words(s) for m in (n, n + 1)
                       if m < len(lines)})
        text = _cut(without(" ".join(lines[n] for n in near), other), SAID_CHARS)
        if text:
            out.append({"text": text, "at": one["at"]})
        if len(out) >= MOST_SAID:
            break
    return out


def _promises(who, people: list[dict]) -> list[dict]:
    """The owner's own promises to these guests, made in Slack and not kept yet, oldest first."""
    from . import slack_promises
    from .models import SlackPromise

    names = {" ".join(str(one.get("name") or "").lower().split()): one["name"] for one in people
             if len(str(one.get("name") or "").split()) > 1}
    if not names:
        return []
    out = []
    # bounded: one person's own open promises, the newest 200
    for p in SlackPromise.objects.filter(org_id=str(who.org_id), user_id=str(who.user_id), by_petar=True,
                                         status="open").order_by("-id")[:200]:
        to = names.get(" ".join(str(p.to_name or "").lower().split()))
        if to:
            at = float(str(p.ts).split(".")[0] or 0)
            out.append({"to": to, "what": p.what, "due": p.due_said or p.due_day, "at": at,
                        "link": slack_promises.link_of(p)})
    return sorted(out, key=lambda p: p["at"])[:MOST_PROMISES]


# --- who each of them is ------------------------------------------------------------------------------


def known_as(who, person: dict) -> dict:
    """Who a guest is to the owner, as it is written down and never worked out: {"who", "from"}: ‹his› own
    words on their contact, else how the two are linked in the contacts, else their job on LinkedIn."""
    said = " ".join(str(person.get("relationship") or "").split())
    if said:
        first = re.split(r"(?<=[.!?])\s+", said)[0]
        return {"who": _cut(first, 110), "label": "Your contacts", "link": ""}
    if person.get("contact_id"):
        try:
            from . import relationships

            for one in relationships.of(str(who.user_id), str(who.org_id or ""), person["contact_id"]):
                if one["other"].get("me") and one.get("is"):
                    return {"who": f"Your {one['is']}", "label": "Your contacts", "link": ""}
        except Exception:  # noqa: BLE001 - a guest with no link read is still a guest
            log.exception("a guest's links could not be read")
    li = person.get("linkedin") or {}
    if li.get("status") == "matched":
        job = " ".join(str(li.get("title") or "").split())
        company = " ".join(str(li.get("company") or "").split())
        said = f"{job}, {company}" if job and company else str(li.get("headline") or "")
        if said.strip():
            return {"who": _cut(said, 110), "label": "LinkedIn", "link": str(li.get("url") or "")}
    return {}


# --- all of it ------------------------------------------------------------------------------------------

EMPTY: dict = {"company": "", "tasks": [], "goals": [], "contracts": [], "said": [], "promises": [], "who": {}}


def _tried(what: str, call, empty):
    try:
        return call()
    except Exception:  # noqa: BLE001 - one source that fails leaves the others, and the mail
        log.exception("%s could not be read for What to raise", what)
        return empty


def _here(who, event: dict, people: list[dict]) -> dict:
    """Everything that needs no network, with what Drive's part needs (`_company`, `_silo`, `_other`)."""
    out = {**EMPTY, "who": {p["email"]: _tried("who a guest is", lambda p=p: known_as(who, p), {})
                            for p in people}}
    out["promises"] = _tried("the promises", lambda: _promises(who, people), [])
    company = _tried("the company", lambda: company_of(who, people), None)
    silo = _tried("the meeting's silo", lambda: silo_of(who, event, people), "")
    if not company or not _tried("our company's silo", lambda: our_silo(who, silo), False):
        return out
    # Without the list of other companies nothing can be held back, so then nothing is read.
    try:
        other = others(who, company)
    except Exception:  # noqa: BLE001
        log.exception("the other companies could not be read, so no goal or contract was")
        return out
    tasks = _tried("the company's tasks", lambda: _tasks(who, company, silo), [])
    out["company"] = (company.names or [company.labels[0].title()])[0]
    out["tasks"] = _tried("what we want from them", lambda: _wanted(tasks, other), [])
    out["goals"] = _tried("our goals", lambda: _goals(who, silo, other), [])
    out["said"] = _tried("what was said of them", lambda: _said(who, company, silo, other), [])
    out["contracts"] = _tried("the contracts", lambda: _papers_in_workspace(who, company, silo, tasks, other),
                              [])
    return {**out, "_company": company, "_silo": silo, "_other": other}


async def gather(who, event: dict, people: list[dict], services=None) -> dict:
    """What `EMPTY` names, for one meeting. Never raises: What to raise is read from the mail without it."""
    from asgiref.sync import sync_to_async

    started = time.monotonic()
    try:
        got = await asyncio.wait_for(sync_to_async(_here)(who, event, people), SECONDS)
    except Exception as exc:  # noqa: BLE001
        log.warning("the goals and contracts could not be read for What to raise: %r", exc)
        return dict(EMPTY)
    company, silo, other = got.pop("_company", None), got.pop("_silo", ""), got.pop("_other", None)
    if company:
        drive = []
        try:
            drive = await asyncio.wait_for(_papers_in_drive(who, company, silo, other, services), DRIVE_SECONDS)
        except Exception as exc:  # noqa: BLE001 - the workspace's are still there
            log.info("Drive could not be looked in for a contract: %r", exc)
        papers, names = [], set()
        for one in sorted(got["contracts"] + drive, key=lambda c: c["rank"]):
            flat = _document(one["title"])
            text = _cut(without(one["text"], other), CONTRACT_CHARS)
            if flat in names or not text:
                continue
            names.add(flat)
            papers.append({**one, "text": text})
        got["contracts"] = papers[:MOST_CONTRACTS]
    log.info("what to raise also read %d tasks, %d goals, %d contracts, %d of his words, %d promises in %.1f s",
             len(got["tasks"]), len(got["goals"]), len(got["contracts"]), len(got["said"]),
             len(got["promises"]), time.monotonic() - started)
    return got


def question_lines(found: dict, refs: Refs) -> list[str]:
    """The part of What to raise's question that gives the model all of it, each source with its mark."""
    from . import untrusted

    lines: list[str] = []
    name = found.get("company") or "their company"
    if found.get("promises"):
        lines.append("\nWhat ‹owner› promised them in Slack and has not done, as far as Rouh knows:")
        for p in found["promises"]:
            day = clock.moment(p["at"]).strftime("%-d %B") if p["at"] else ""
            mark = refs.add("R", "Your promise in Slack" + (f", {day}" if day else ""), p["link"])
            lines.append(f"[{mark}] {day}, to {p['to']}: " + untrusted.wrap(p["what"], "a promise in Slack")
                         + (f" Due: {p['due']}." if p["due"] else ""))
    if found.get("contracts"):
        lines.append(f"\nThe contract or offer with {name}, found where it is kept:")
        for c in found["contracts"]:
            mark = refs.add("C", c["title"], c["link"])
            lines.append(f"\n=== [{mark}] Contract “{c['title']}”, from {c['where']}")
            if c.get("notes"):
                lines.append("What ‹his› notes say of it: " + untrusted.wrap(c["notes"], "‹his› notes"))
            lines.append(untrusted.wrap(c["text"], "a contract or an offer"))
    if found.get("tasks") or found.get("said"):
        lines.append(f"\nWhat ‹owner›'s company wants from {name} and where its work for them stands, from "
                     "‹his› own notes. The newest decision stands:")
        for t in found.get("tasks") or []:
            mark = refs.add("W", "Your notes: " + t["title"], t["link"])
            lines.append(f"\n=== [{mark}] ‹Owner›'s task “{t['title']}” ({t['status']})")
            lines.append(untrusted.wrap(t["text"], "‹owner›'s own notes on a task"))
        for s in found.get("said") or []:
            day = clock.moment(s["at"]).strftime("%-d %B %Y")
            mark = refs.add("W", "You said to Rouh, " + day)
            lines.append(f"\n=== [{mark}] ‹Owner› said to Rouh on {day}")
            lines.append(untrusted.wrap(s["text"], "‹owner›'s own words to Rouh"))
    if found.get("goals"):
        lines.append("\nThe goals of ‹owner›'s own company:")
        for g in found["goals"]:
            lines.append(f"[{refs.add('G', g['title'], g['link'])}] {g['text']}")
    return lines


def shown(found: dict) -> dict:
    """What the page lists of it as read: the contracts, and our own notes and goals, each once."""
    contracts = found.get("contracts") or []
    # A contract's own task is not listed a second time beside it.
    own, named = [], {t["title"] for t in found.get("tasks") or []
                      if t["link"] and t["link"] in [c["link"] for c in contracts]}
    for one in (found.get("tasks") or []) + (found.get("goals") or []):
        if one["title"] not in named:
            named.add(one["title"])
            own.append({"title": one["title"], "link": one["link"]})
    return {"contracts_read": [{"title": c["title"], "link": c["link"]} for c in contracts], "own_read": own}


__all__ = ["Company", "EMPTY", "Refs", "company_of", "gather", "known_as", "others", "question_lines", "shown",
           "silo_of", "standing", "without"]
