"""The Active list in words: read as the person sees it, and changed as they change it, from any chat.

Petar, 25 December 2026, of Rouh answering "I can't open the Active screen itself from here": "you should
have the tools to do that - read and manipulate active list". The groups are `rouh/controlslots.py`'s and
every change here goes through its functions, the ones a press on the screen reaches; this module adds:

- **What each thing is doing now** (`read`). The page works that out by itself from the lists it holds
  (`itemNow` and `slotNow` in `app/controlslots.js`, `runCard` in `app/build_wait.js`); it is worked out
  here by the same rules from the same lists (`runtime.task_list`, `owning.drawn`, the chats' own rows), so
  what Rouh says and what the row shows agree. **A rule changed there is changed here too.** The one thing
  the screen has that this does not say is which of the four stages a run was last seen at, which each
  browser remembers for itself; a run's latest line is given instead.
- **The tool** `active_list` (`run`), for every chat, API or Claude Code, and for a job.
- **Undo.** Every change keeps how to put it back, as one row of What Rouh did (`unrestricted.record`), put
  back from there or with the tool's own undo (`put_back`). Nothing here deletes a chat, a task or a run.

`read_rouh_link` answers History's address, `/control`, with `page_text`. No model is asked.
"""
from __future__ import annotations

import asyncio
import logging
import random
import re
import time
from urllib.parse import unquote, urlsplit

from . import active_runs, controlslots
from .wording import w as _w

log = logging.getLogger("rouh.activelist")

TOOL = "active_list"
#: What Rouh did, on the Permissions page.
DID = "/anatomy/behaviour/permissions"
READS = ("list", "history")
CHANGES = ("add", "edit", "move", "done", "dropped", "put_back", "take_out", "undo")
#: How many taken-out groups one reading lists.
HISTORY_SHOWN = 40
#: How many of a chat's outdated runs one reading names, the newest.
LEFT_SHOWN = 6

DESCRIPTION = (
    "The person's Active list: the groups at the top left of their screen (once the Control room), each an "
    "emoji, a colour and a name, holding the chats, tasks, runs and live spaces they are working on now. Use it "
    "for \"what is on my Active list\", \"which of them need me\", \"what stopped\", and to change the list as "
    "they would by hand. It is the live list, so read it again rather than trusting an earlier answer.\n\n"
    "Reading: list says every group top first, with what each thing in it is doing now (needs the person, "
    "stopped, working, done, quiet), its latest line and its address; history lists the groups taken out, "
    "newest first (`find` narrows it by words).\n\n"
    "Changing, only when the person's own words ask for it: add puts a chat, task, run or live space in "
    "(`what`; left out, this chat), in a group of its own, or in the one named in `group`; a thing is in one "
    "group at a time, so adding it to another moves it. edit changes a group's name, emoji or colour. move puts "
    "a group at `position` (1 is the top). done and dropped take a whole group out, into History. take_out "
    "takes one thing (`thing`) out of a group that holds more. put_back brings a group back from History, or, "
    "with a run in `what`, a run that left its chat's rows, by itself as outdated or taken out by the person; it then stays. undo "
    "takes back a change made with this tool: the number in `change`, or the latest.\n\n"
    "Groups and things are named by the numbers list gives in brackets, or a group by its name. Their screen "
    "changes at once, and every change is in What Rouh did with Undo. This changes only the list: it never "
    "closes, stops or deletes the work itself. Say in a few words what changed, once; speak of the things on "
    "their list rather than of groups, and say nothing is running rather than quiet.")

SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": [*READS, *CHANGES], "description": "What to do; list when left out."},
        "group": {"type": "string", "description": "The group: its number from list or history (\"139\"), or its name."},
        "thing": {"type": "integer", "description": "take_out: the thing's number from list."},
        "what": {"type": "string",
                 "description": "put_back: the run that left its chat's rows, by its id. add: a task or step by number (\"58\", \"62-18\") or name, a chat or run by its id or "
                                "title, or any of their addresses. Left out, this chat."},
        "name": {"type": "string", "description": "add, edit: the group's name, at most 50 letters."},
        "emoji": {"type": "string", "description": "add, edit: one emoji."},
        "colour": {"type": "string", "enum": list(controlslots.COLOURS), "description": "add, edit: its colour."},
        "position": {"type": "integer", "description": "move: its new place, 1 at the top."},
        "find": {"type": "string", "description": "history: only groups with these words."},
        "change": {"type": "integer", "description": "undo: the change's number, as the change's answer gave it."},
    },
}


class Refused(Exception):
    """Why nothing was changed, in words for the person."""


# --- what each thing is doing now ---------------------------------------------------------------

#: `RUN_GOING` in app/tasks.js.
GOING = frozenset({"queued", "starting", "running", "saving"})


def run_how(rec: dict) -> str:
    """finished, stopped, asking or going: `runCard` in app/build_wait.js."""
    status = str(rec.get("status") or "starting").lower()
    saved_nothing = rec.get("landed") is False and not rec.get("succeeded_at")
    if status in ("done", "idle", "reaped") and not (saved_nothing and rec.get("kind") == "mutation"):
        return "finished"
    if status == "waiting":
        return "asking"
    return "going" if status in GOING else "stopped"


def run_meant(rec: dict) -> bool:
    """Stopped because somebody asked for it, which asks nothing of the person (`meant` in `runCard`)."""
    return str(rec.get("status") or "").lower() == "killed"


def _newest(recs) -> dict | None:
    return max(recs, key=lambda r: str(r.get("created_at") or ""), default=None)


def _current(recs: list[dict], now: float | None = None) -> list[dict]:
    """A chat's current runs, oldest first, by the rule of `active_runs`."""
    now = time.time() if now is None else now
    jobs = []
    for rec in recs:
        how = run_how(rec)
        over = how in ("finished", "stopped")
        jobs.append({"rec": rec, "how": how, "read": bool(rec.get("read")) or run_meant(rec), "again": bool(rec.get("restarted_as")),
                     "outdated": bool(rec.get("outdated")),
                     "start": active_runs.seconds(rec.get("created_at")),
                     "stop": (active_runs.seconds(rec.get("finished_at") or rec.get("updated_at")) or now) if over else 0})
    stand = [job["rec"] for job in active_runs.current(jobs, now)]
    kept = [job["rec"] for job in jobs if active_runs.by_hand(
        job["rec"].get("by_hand") or "", job["how"], job["again"], any(job["rec"] is rec for rec in stand))]
    return sorted(kept, key=lambda r: (str(r.get("created_at") or ""), str(r.get("id"))))


def _bare(title: str) -> str:
    """A title without the emoji it starts with (`bareTitle`)."""
    from . import chats

    text = str(title or "").strip()
    if not chats.starts_with_emoji(text):
        return text
    return re.sub(r"^\S+\s*", "", text) or text


def _emoji_of(title: str) -> str:
    from . import chats

    text = str(title or "").strip()
    first = text.split()[0] if text else ""
    # A picture written straight onto its word ("🎯Plan") is not taken: the word would come with it.
    return first if chats.starts_with_emoji(text) and not any(c.isalnum() for c in first) else ""


def _suggested(title: str) -> str:
    """The name a group with none of its own is shown by (`suggestWord`)."""
    said, most = _bare(title), controlslots.WORD_MAX
    if len(said) <= most:
        return said
    space = said[:most + 1].rfind(" ")
    return (said[:space] if space >= 20 else said[:most]).strip()


def _chat_now(item: dict, runs: list[dict], answering) -> dict:
    from . import conversations

    row = conversations.chat(item["ref"])
    every = [r for r in runs if r.get("chat") == item["ref"]]
    # What they took out by hand says nothing of the chat any more.
    mine = [r for r in every if r.get("by_hand") != "out"
            and not (r.get("by_hand") == "asked" and run_how(r) == "finished")]
    going = _newest(r for r in mine if run_how(r) == "going")
    current = _current(mine)
    hows = [run_how(r) for r in current]
    # With none current, its newest run says how its work stands.
    newest = _newest(current or mine)
    how = run_how(newest) if newest else ""
    title = item.get("title") or "A chat"
    if row:
        own_task = row.get("task") and row.get("thread")
        title = (row.get("task_title") if own_task else row.get("title")) or title
    working = item["ref"] in answering or going is not None
    return {"title": title, "address": f"/chat/{item['ref']}", "gone": row is None,
            "turn": bool(row and row.get("unread")) or "asking" in hows
            or any(h == "stopped" and not r.get("read") and not run_meant(r) for h, r in zip(hows, current)), "working": working,
            "done": not working and (set(hows) == {"finished"} if current else how == "finished"),
            "stopped": "stopped" in hows or (not working and how == "stopped"),
            "unread": bool(row and row.get("unread")), "run": going or newest,
            "left": sorted((r for r in every if r not in mine or (
                r.get("outdated") and r.get("read") and run_how(r) in ("finished", "stopped"))),
                           key=lambda r: str(r.get("finished_at") or ""))[-LEFT_SHOWN:],
            "runs": current if len(current) > 1 else []}


def _run_now(item: dict, runs: list[dict]) -> dict:
    from . import runs as register

    rec = next((r for r in runs if str(r.get("id")) == item["ref"]), None) or register.row_for(item["ref"])
    how = run_how(rec) if rec else ""
    return {"title": (rec or {}).get("title") or item.get("title") or "A run", "address": f"/run/{item['ref']}",
            "gone": rec is None, "working": how == "going", "done": how == "finished", "stopped": how == "stopped",
            "turn": how == "asking" or (how == "stopped" and not rec.get("seen") and not run_meant(rec)), "run": rec,
            "meant": bool(rec) and run_meant(rec)}


def _with_steps(row: dict) -> list[dict]:
    out = [row]
    for kid in row.get("steps") or []:
        out += _with_steps(kid)
    return out


def _task_now(item: dict, runs: list[dict], answering, row: dict | None, chat_tasks: dict[str, str]) -> dict:
    from . import pinning

    if row is None:
        return {"title": item.get("title") or _w("A task"), "address": f"/task/{item.get('folder') or ''}", "gone": True,
                "turn": False, "working": False, "done": False, "stopped": False, "run": None}
    under = _with_steps(row)
    ids = {r["id"] for r in under}

    def held(rec: dict) -> bool:
        owner = rec.get("owned_by") or {}
        kind, ident = owner.get("type"), owner.get("id")
        return ((kind == "task" and ident in ids) or (kind == "chat" and chat_tasks.get(ident) in ids)
                or chat_tasks.get(rec.get("chat") or "") in ids)

    mine = [r for r in runs if held(r)]
    going = _newest(r for r in mine if run_how(r) == "going")
    working = going is not None or any(chat_tasks.get(c) in ids for c in answering)
    asks = [r for r in under if r.get("state") == "waiting" and not r.get("answered") and not r.get("dismissed")]
    done = row.get("state") == "done"
    newest = _newest(mine)
    number = pinning.number_of((row.get("folder") or "").rsplit("/", 1)[-1], row.get("number"))
    return {"title": f"{number} {row.get('title') or ''}".strip(), "address": f"/task/{row.get('folder') or ''}",
            "gone": False, "turn": bool(asks) or any(r.get("new") for r in under), "working": working, "done": done,
            "stopped": bool(not working and not done and newest and run_how(newest) == "stopped"
                            and not run_meant(newest)),
            "asks": next((r.get("asks") for r in asks if r.get("asks")), ""), "state": row.get("state") or "",
            "run": going or newest}


def _chat_tasks(chats) -> dict[str, str]:
    """The task each of these chats is filed under, for the ones that are."""
    from . import objects
    from .models.objects import Link

    chats = {c for c in chats if c}
    return dict(Link.objects.filter(  # bounded: the chats of the newest 300 runs and of the answers going on
        rel=objects.OWNS, src_type="task", dst_type="chat", dst_id__in=chats)
                .values_list("dst_id", "src_id"))


def _group_now(slot: dict) -> dict:
    """A group's state and its words: `slotNow`."""
    items = slot["items"]
    # A chat's failure the person has seen no longer asks for them (`needs` in `itemNow`).
    stopped = sum(1 for i in items if i["now"]["stopped"] and not i["now"].get("meant")
                  and (i["now"]["turn"] or i.get("kind") != "chat"))
    turn = sum(1 for i in items if i["now"]["turn"] or (
        i["now"]["stopped"] and not i["now"].get("meant") and i.get("kind") != "chat"))
    many = len(items) > 1
    if not items:
        state, said = "empty", "empty"
    elif stopped:
        state, said = "stopped", f"{stopped} of {len(items)} stopped" if many else "stopped"
    elif turn:
        state, said = "turn", f"{turn} of {len(items)} need the person" if many else "needs the person"
    elif any(i["now"]["working"] for i in items):
        state, said = "working", "working"
    elif all(i["now"]["done"] for i in items):
        state, said = "done", "done"
    elif any(i["now"]["stopped"] for i in items):
        state, said = "stopped", "stopped"
    else:
        state, said = "quiet", "quiet"
    first = items[0]["now"]["title"] if items else ""
    days = int((time.time() - (slot.get("touched_at") or slot.get("created_at") or 0)) // 86400)
    return {"state": state, "said": said, "days": days, "name": slot["word"] or _suggested(first) or "Empty group"}


def _drawn(who, runs: list[dict], answering) -> dict:
    """`controlslots.state`, each thing in the room with what it is doing (`now`). Sync."""
    from . import owning

    got = controlslots.state(who)
    items = [i for s in got["slots"] for i in s["items"]]
    tasks = owning.drawn([i["ref"] for i in items if i["kind"] == "task"])
    filed = {}
    if tasks:
        filed = _chat_tasks([r.get("chat") for r in runs] + list(answering)
                            + [(r.get("owned_by") or {}).get("id") for r in runs
                               if (r.get("owned_by") or {}).get("type") == "chat"])
    for i in items:
        if i["kind"] == "chat":
            i["now"] = _chat_now(i, runs, answering)
        elif i["kind"] == "run":
            i["now"] = _run_now(i, runs)
        elif i["kind"] == "task":
            i["now"] = _task_now(i, runs, answering, tasks.get(i["ref"]), filed)
        else:
            i["now"] = {"title": i["title"] or "A live space", "address": f"/link/space/{i['ref']}", "gone": False,
                        "turn": False, "working": False, "done": False, "stopped": False, "run": None}
    for s in got["slots"]:
        s["now"] = _group_now(s)
    return got


async def read(who) -> dict:
    """The list as the screen has it now, each group and thing with its state."""
    from . import runtime

    runs = await runtime.task_list()
    return await asyncio.to_thread(_drawn, who, runs, set(runtime._answering()))


# --- in words ----------------------------------------------------------------------------------


def _cut(text, most: int) -> str:
    said = " ".join(str(text or "").split())
    return said if len(said) <= most else said[:most - 1].rstrip() + "…"


def _thing_line(i: dict) -> str:
    from . import outdated_runs

    line = _thing_now(i)
    if i["now"].get("left"):
        line += "\n     Not among its rows (put_back with the run's id in `what` brings one back):"
        for rec in i["now"]["left"]:
            line += f"\n     - {rec['id']} “{_cut(rec.get('title'), 80)}”: {_cut(rec.get('outdated') or outdated_runs.HAND, 200)}"
    return line


def _thing_now(i: dict) -> str:
    now = i["now"]
    if now["gone"]:
        words = ["not there any more"]
    else:
        words = [w for w, on in (("stopped", now["stopped"]), ("needs the person", now["turn"]),
                                 ("working", now["working"]), ("done", now["done"])) if on] or ["quiet"]
    if now.get("unread"):
        words.append("unread answer")
    line = f"   - [thing {i['id']}] {i['kind']} “{now['title']}”: {', '.join(words)}. {now['address']}"
    if now.get("asks"):
        line += f"\n     It asks: {_cut(now['asks'], 300)}"
    if now.get("runs"):
        line += f"\n     Its {len(now['runs'])} current runs:"
        for rec in now["runs"]:
            line += (f"\n     - {rec['id']} “{_cut(rec.get('title'), 80)}” ({run_how(rec)}): "
                     f"{_cut(rec.get('detail') or rec.get('summary') or 'no line yet', 200)}")
        return line
    rec = now.get("run")
    if rec:
        line += f"\n     Its {'run' if i['kind'] == 'run' else 'latest run'} {rec['id']}"
        if i["kind"] != "run":
            line += f" “{_cut(rec.get('title'), 80)}”"
        line += f" ({run_how(rec)}): {_cut(rec.get('detail') or rec.get('summary') or 'no line yet', 200)}"
    return line


def list_text(got: dict) -> str:
    slots = got["slots"]
    if not slots:
        return "Nothing is on the Active list now."
    by = {}
    for s in slots:
        by[s["now"]["state"]] = by.get(s["now"]["state"], 0) + 1
    names = {"stopped": "stopped", "turn": "needing the person", "working": "working", "done": "done",
             "quiet": "quiet", "empty": "empty"}
    out = [f"Active now, {len(slots)} group{'' if len(slots) == 1 else 's'}, top first: "
           + ", ".join(f"{by[k]} {names[k]}" for k in names if k in by)
           + ". (Quiet: nothing is running in it and nothing in it waits for the person.)"]
    for n, s in enumerate(slots, 1):
        now = s["now"]
        age = f", last opened {now['days']} days ago" if now["days"] >= 1 else ""
        out.append(f"{n}. [group {s['id']}] {s['emoji']} “{now['name']}” ({s['colour']}): {now['said']}{age}")
        out += [_thing_line(i) for i in s["items"]]
    return "\n".join(out).replace("last opened 1 days", "last opened 1 day")


def history_text(got: dict, find: str = "", most: int = HISTORY_SHOWN) -> str:
    from . import clock

    words = str(find or "").lower().split()

    def hit(s: dict) -> bool:
        hay = " ".join([s["emoji"], s["word"], *(i["title"] for i in s["items"])]).lower()
        return all(w in hay for w in words)

    rows = [s for s in got["history"] if hit(s)]
    if not rows:
        return "Nothing in History" + (f" has the words “{find}”." if words else " yet.")
    out = [f"History, taken out of Active, newest first ({min(most, len(rows))} of {len(rows)}):"]
    for s in rows[:most]:
        name = s["word"] or _suggested(s["items"][0]["title"] if s["items"] else "") or "Empty group"
        things = "; ".join(f"{i['kind']} “{i['title']}”" for i in s["items"])
        out.append(f"- [group {s['id']}] {s['emoji']} “{name}”, {s['how']} {clock.ago(s['taken_out_at'])}: {things}")
    if len(rows) > most:
        out.append("The rest is found with active_list history and find.")
    return "\n".join(out)


async def page_text(who) -> str:
    """History's page, `/control`, as `read_rouh_link` reads it: Active first, then what was taken out."""
    got = await read(who)
    return list_text(got) + "\n\n" + history_text(got)


# --- which one is meant --------------------------------------------------------------------------


def _name_of(slot: dict) -> str:
    return slot["word"] or _suggested(slot["items"][0]["title"] if slot["items"] else "") or "Empty group"


def _shown(slot: dict) -> str:
    return f"{slot['emoji']} “{_name_of(slot)}”"


def _group(rows: list[dict], said, where: str) -> dict:
    """The group meant, among `rows`, by its number or its name."""
    text = " ".join(str(said or "").split()).strip("“”\"'")
    if not text:
        raise Refused("Say which group: its number from list, or its name.")
    number = re.fullmatch(r"(?:\[?group )?#?(\d+)\]?", text, re.I)
    if number:
        found = [s for s in rows if s["id"] == int(number.group(1))]
        if found:
            return found[0]
    low = text.lower()

    def names(s: dict) -> set[str]:
        name = _name_of(s).lower()
        return {name, f"{s['emoji']} {name}", s["emoji"]}

    found = [s for s in rows if low in names(s)] or [s for s in rows if low in _name_of(s).lower()]
    if len(found) == 1:
        return found[0]
    if found:
        raise Refused(f"“{text}” could be " + "; ".join(f"[group {s['id']}] {_shown(s)}" for s in found[:8])
                      + ". Say which, by its number.")
    raise Refused(f"There is no group “{text}” {where}.")


def _found(kind: str, ref: str, title: str) -> dict:
    return {"kind": kind, "ref": ref, "title": title}


def _a_chat(row: dict) -> dict:
    title = row.get("task_title") if row.get("task") and row.get("thread") else row.get("title")
    return _found("chat", row["id"], title or row.get("title") or "")


def _a_task(ident: str) -> dict:
    from . import owning, pinning

    st = owning.store()
    row = st.get_task(ident) if st is not None and ident else None
    if row is None:
        raise Refused(_w("Rouh cannot find that task."))
    return _found("task", row.id, f"{pinning.number_of(row.slug, row.number)} {row.title}".strip())


def thing_meant(who, said, here: str) -> dict:
    """The chat, task, run or live space `said` names, as {kind, ref, title}; the chat asked in for none."""
    from . import conversations, owning, pinning, runs

    text = str(said or "").strip()
    if not text:
        text = here
        if not text:
            raise Refused(_w("Say what to add: a task, a chat or a run."))
    path = urlsplit(text).path if "://" in text else text.split("?")[0].split("#")[0]
    at = re.search(r"(?:^|/)(chat|run|task|link/space|live/space)/(.+?)/?$", path) if "/" in path else None
    if at:
        kind, ref = at.group(1), unquote(at.group(2))
        if kind == "task":
            return _a_task(owning.task_at(ref))
        if kind.endswith("space"):
            title = controlslots._space_of(who, ref)
            if title is None:
                raise Refused("Rouh cannot find that live space.")
            return _found("space", ref, title)
        text = ref
        if kind == "chat" and conversations.chat(ref) is None or kind == "run" and runs.get(ref) is None:
            raise Refused(f"Rouh cannot find that {kind}.")
    named = re.sub(r"^(?:chat|run|task|item|step|subitem)\s+", "", text, flags=re.I)
    row = conversations.chat(text) or conversations.chat(named)
    if row is not None:
        return _a_chat(row)
    run = runs.get(named) if not re.fullmatch(r"\d{1,4}", named) else None
    if run is not None:
        return _found("run", run.id, run.title or "A run")
    task = pinning.find(named)
    if task.get("ok"):
        return _a_task(task["id"])
    low = named.lower()
    chats = [c for c in conversations.all_chats()
             if low == _bare(c["title"]).lower() or low == str(c["title"]).lower()]
    if len(chats) == 1:
        return _a_chat(chats[0])
    more = task.get("choices") or [f"{c['title']} ({c['id']})" for c in chats]
    raise Refused((f"“{text}” could be: " + "; ".join(more[:8]) + ". Say which, by its number or id.") if more else
                  f"{_w("Rouh finds no chat, task or run called “")}{text}”.")


# --- changing it --------------------------------------------------------------------------------


def _ok(got: dict) -> dict:
    if not got.get("ok"):
        raise Refused(got.get("why") or "That did not work.")
    return got


def _step(do: str, **kept) -> dict:
    return {"kind": "active", "do": do, **kept}


def change(who, action: str, args: dict, here: str = "") -> tuple[str, dict | None]:
    """One change, and how to put it back: (what happened, the undo step or None when nothing changed). Sync."""
    now = controlslots.state(who)
    room = now["slots"]
    look = {k: args.get(k) for k in ("emoji", "colour") if str(args.get(k) or "").strip()}
    if look.get("colour") and look["colour"] not in controlslots.COLOURS:
        raise Refused("The colours are " + ", ".join(controlslots.COLOURS) + ".")
    if look.get("emoji") and any(c.isalpha() for c in str(look["emoji"])):
        raise Refused("Give one emoji, not words.")
    if args.get("name") is not None:
        look["word"] = args["name"]

    if action == "add":
        thing = thing_meant(who, args.get("what"), here)
        into = _group(room, args["group"], "on the Active list") if str(args.get("group") or "").strip() else None
        held, item = next(((s, i) for s in room for i in s["items"]
                           if (i["kind"], i["ref"]) == (thing["kind"], thing["ref"])), (None, None))
        if held is not None and (into is None or into["id"] == held["id"]):
            return (f"{thing['kind'].capitalize()} “{thing['title']}” is on the Active list already, in [group "
                    f"{held['id']}] {_shown(held)}. Nothing changed."), None
        if into is None:
            free = [c for c in controlslots.COLOURS if c not in {s["colour"] for s in room}]
            icon = {"chat": "💬", "run": "⚙️", "space": "🤝"}.get(thing["kind"], "📌")
            got = _ok(controlslots.put(
                who, kind=thing["kind"], ref=thing["ref"], title=thing["title"], word=look.get("word") or "",
                emoji=look.get("emoji") or _emoji_of(thing["title"]) or icon,
                colour=look.get("colour") or random.choice(free or list(controlslots.COLOURS))))
        else:
            got = _ok(controlslots.put(who, kind=thing["kind"], ref=thing["ref"], title=thing["title"],
                                       slot_id=into["id"]))
        said = f"“{thing['title']}”: {got['did']} [group {got['slot']}]"
        if held is not None and len(held["items"]) == 1:
            said += f" {_shown(held)} [group {held['id']}] is empty now: done or dropped takes it out."
        return said, _step("unput", item=thing, slot=got["slot"], made=into is None,
                           back={"slot": held["id"], "item": item} if held else None)

    if action == "edit":
        slot = _group(room, args.get("group"), "on the Active list")
        if not look:
            raise Refused("Say its new name, emoji or colour.")
        _ok(controlslots.edit(who, slot["id"], **look))
        after = next(s for s in controlslots.state(who)["slots"] if s["id"] == slot["id"])
        return (f"{_shown(slot)} ({slot['colour']}) is now {_shown(after)} ({after['colour']}) [group {slot['id']}].",
                _step("edit", slot=slot["id"], was={k: slot[k] for k in look}))

    if action == "move":
        slot = _group(room, args.get("group"), "on the Active list")
        try:
            to = max(1, min(int(args.get("position")), len(room)))
        except (TypeError, ValueError):
            raise Refused("Say its new place, 1 at the top.") from None
        was = [s["id"] for s in room]
        ids = [i for i in was if i != slot["id"]]
        ids.insert(to - 1, slot["id"])
        if ids == was:
            return f"{_shown(slot)} is at place {to} already. Nothing changed.", None
        _ok(controlslots.order(who, ids))
        return f"{_shown(slot)} is now at place {to} of {len(room)}.", _step("order", ids=was)

    if action in controlslots.HOWS:
        slot = _group(room, args.get("group"), "on the Active list")
        _ok(controlslots.take_out(who, slot["id"], action))
        return (f"{_shown(slot)} is out of Active as {action}, and in History [group {slot['id']}]. The work in it "
                "is untouched."), _step("back", slot=slot["id"], at=room.index(slot))

    if action == "put_back" and str(args.get("what") or "").strip():
        from . import outdated_runs

        thing = thing_meant(who, args["what"], here)
        why = outdated_runs.put_back(thing["ref"]) if thing["kind"] == "run" else ""
        if not why:
            raise Refused(f"“{thing['title']}” is not a run that left its chat's rows.")
        return (f"“{thing['title']}” stands under its chat in Active again, and Rouh will not take it off by itself.",
                _step("outdated", run=thing["ref"], title=thing["title"], why=why))

    if action == "put_back":
        slot = _group(now["history"], args.get("group"), "in History")
        _ok(controlslots.put_back(who, slot["id"]))
        return (f"{_shown(slot)} is back in Active, at the bottom [group {slot['id']}].",
                _step("out", slot=slot["id"], how=slot["how"], at=slot["taken_out_at"],
                      position=slot["position"], items=slot["items"]))

    if action == "take_out":
        try:
            ident = int(args.get("thing"))
        except (TypeError, ValueError):
            raise Refused("Say which thing, by its number from list.") from None
        slot, item = next(((s, i) for s in room for i in s["items"] if i["id"] == ident), (None, None))
        if item is None:
            raise Refused(f"There is no thing {ident} on the Active list.")
        _ok(controlslots.remove_item(who, ident))
        return (f"“{item['title']}” is out of {_shown(slot)} and no longer active. The work itself is untouched.",
                _step("into", slot=slot["id"], item=item))
    raise Refused("The actions are " + ", ".join([*READS, *CHANGES]) + ".")


def _again(who, slot, item: dict) -> None:
    """One thing back in the group it was in, in its old place, unless it is in another group by now."""
    _, ControlItem = controlslots._models()
    org_id, user_id = controlslots._whose(who)
    if ControlItem.objects.filter(org_id=org_id, user_id=user_id, kind=item["kind"], ref=item["ref"],
                                  slot__taken_out_at=0).exists():
        raise RuntimeError(f"“{item['title']}” is in a group of Active already, so it was left there")
    ControlItem.objects.create(slot=slot, org_id=org_id, user_id=user_id, kind=item["kind"], ref=item["ref"],
                               title=item["title"], position=item["position"], added_at=time.time(),
                               opened_at=item["opened_at"])


async def _tell(who, step: dict) -> None:
    """Every open tab shows what `step` changed."""
    await controlslots.broadcast(who)
    if step.get("do") == "outdated":
        # Which runs stand is on the runs themselves.
        from .runtime import Hub, task_list

        await Hub.broadcast({"type": "tasks", "tasks": await task_list()})


def put_back(who, step: dict, loop=None) -> list[str]:
    """What Rouh did's Undo of one change here. Raises, changing nothing, when the list has moved on since."""
    from django.db import transaction

    with transaction.atomic():
        said = _put_back(who, step)
    if loop is not None and loop.is_running():
        # The tabs' sockets live on the server's loop.
        asyncio.run_coroutine_threadsafe(_tell(who, step), loop)
    return [said]


def _put_back(who, step: dict) -> str:
    _, ControlItem = controlslots._models()
    do = step.get("do")
    if do == "outdated":
        from . import outdated_runs

        outdated_runs.leave_again(step["run"], step["why"])
        return f"“{step['title']}” is off its chat's rows again"
    slot = controlslots._slot(who, step.get("slot"), in_room=None) if do != "order" else None
    if do != "order" and slot is None:
        raise RuntimeError("that group is not there any more")
    if do == "order":
        controlslots.order(who, step["ids"])
        return "the groups are in the order they were in"
    name = f"{slot.emoji} {slot.word}".strip()
    if do == "edit":
        # Set as they were, an empty name among them.
        for k, v in step["was"].items():
            setattr(slot, k, v)
        slot.save(update_fields=list(step["was"]))
        return f"{slot.emoji} {slot.word}".strip() + " has its name, emoji and colour as they were"
    if do == "back":
        got = controlslots.put_back(who, slot.id, step.get("at"))
        if not got.get("ok"):
            raise RuntimeError(got.get("why"))
        return f"{name} is back in Active, where it was"
    if do == "out":
        if slot.taken_out_at:
            raise RuntimeError(f"{name} is out of Active already")
        slot.taken_out_at, slot.how, slot.position = step["at"], step["how"], step["position"]
        slot.save(update_fields=["taken_out_at", "how", "position"])
        have = {(i.kind, i.ref) for i in ControlItem.objects.filter(slot=slot)}  # bounded: one group's things
        org_id, user_id = controlslots._whose(who)
        for i in step["items"]:
            # What putting it back left in another group is listed with it in History again.
            if (i["kind"], i["ref"]) not in have:
                ControlItem.objects.create(slot=slot, org_id=org_id, user_id=user_id, kind=i["kind"], ref=i["ref"],
                                           title=i["title"], position=i["position"], added_at=time.time(),
                                           opened_at=i["opened_at"])
        return f"{name} is in History again"
    if do == "into":
        _again(who, slot, step["item"])
        return f"“{step['item']['title']}” is back in {name}"
    if do == "unput":
        thing = step["item"]
        item = ControlItem.objects.filter(slot=slot, kind=thing["kind"], ref=thing["ref"]).first()
        if item is None:
            raise RuntimeError(f"“{thing['title']}” is not in that group any more")
        item.delete()
        if step.get("made") and not ControlItem.objects.filter(slot=slot).exists():
            slot.delete()    # the group this very change made, with nothing else put in it since
        back = step.get("back")
        if not back:
            return f"“{thing['title']}” is off the Active list again"
        old = controlslots._slot(who, back["slot"], in_room=None)
        if old is None:
            raise RuntimeError("the group it came from is not there any more")
        _again(who, old, back["item"])
        return f"“{thing['title']}” is back in {old.emoji} {old.word}".strip()
    raise RuntimeError(f"no way to undo a {do!r} step")


def _undo(who, number, loop) -> str:
    """The change numbered `number`, or the latest of this tool's still standing, put back."""
    from . import unrestricted
    from .models import UnrestrictedAction

    rows = UnrestrictedAction.objects.filter(**unrestricted._whose(who), tool=TOOL, undone_at=None, ok=True,
                                             undo__has_key="steps")
    if number not in (None, ""):
        try:
            rows = rows.filter(id=int(number))
        except (TypeError, ValueError):
            raise Refused("Give the change's number.") from None
    row = rows.order_by("-id").first()
    if row is None:
        raise Refused("There is no such change to the Active list left to undo.")
    got = unrestricted.undo(who, row.id, loop)
    if not got["ok"]:
        raise Refused(got["said"])
    said = got["said"]
    return f"{said[:1].upper()}{said[1:]}. That undoes change {row.id}."


async def run(who, args: dict, *, chat: str = "") -> str:
    """The tool. `chat` is the conversation it was called in."""
    from . import unrestricted

    args = args if isinstance(args, dict) else {}
    action = str(args.get("action") or "list").strip().lower()
    if action == "list":
        return list_text(await read(who))
    if action == "history":
        return history_text(await asyncio.to_thread(controlslots.state, who), str(args.get("find") or ""))
    try:
        if action == "undo":
            return await asyncio.to_thread(_undo, who, args.get("change"), asyncio.get_running_loop())
        said, step = await asyncio.to_thread(change, who, action, args, chat)
    except Refused as exc:
        return f"{exc} Nothing was changed."
    if step is None:
        return said
    await _tell(who, step)
    if unrestricted.collecting_now():
        # A caller that writes its own row of What Rouh did (a job's call, a gate not asked).
        unrestricted.note_undo(step)
        return f"{said} It is on their screen now, and in What Rouh did ({DID}) with Undo."
    number = await asyncio.to_thread(
        lambda: unrestricted.record(who, via="chat", where=chat or "chat", title="", tool=TOOL, args=args,
                                    what=f"Active list: {said}", why="Asked for in the chat.", result=said,
                                    undo=[step]))
    return f"{said} It is on their screen now" + (
        f", and in What Rouh did ({DID}) as change {number}, with Undo." if number else
        ". It could not be written into What Rouh did, so undo it by hand.")


__all__ = ["DESCRIPTION", "READS", "SCHEMA", "TOOL", "change", "list_text", "page_text", "put_back", "read", "run"]
