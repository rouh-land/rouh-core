# SPDX-License-Identifier: Apache-2.0
"""Rouh for Mac as a device of the person's Rouh: connected folders, Send to Rouh, approvals.

Petar, 5 December 2026, "Rouh for Mac: Desktop Companion Spec" (second of three computer-reach
specs): the Mac app "grows from an installer into a desktop companion: a paired device of the
person's Rouh, like the iPhone app, that gives Rouh access to folders the person chooses and puts
Rouh in the menu bar, Finder and Shortcuts. It uses the same device command protocol, grants, signed
approvals and activity list as the iPhone app and the browser extension."

Nothing here is a second framework. The Mac is a device record of `rouh/mobile.py` (platform
``macos``), paired with the phone's own pairing, keys and Confirm; its commands go through
`rouh/mobile_commands.py` (grants off / ask / allow per command and per folder as ``name@<folder
id>``, the activity list, the decision a change needs, the signed command body); they reach the Mac
over the live socket of `rouh/device_socket.py`, the transport the Chrome extension uses too. This
module adds only what is the Mac's own:

- **The catalog** (`COMMANDS`, the spec's table): ``folders.list``, ``files.list``/``read``/
  ``search``/``write``/``move``/``trash``/``watch``, and ``files.undo`` for the activity list's Undo.
  Reads default to the framework's "ask each time"; a change (write, move, Trash) is a write command:
  a decision first, answered with Touch ID on the Mac or Face ID on the phone, and the Mac runs it only
  with that signed approval inside what Rouh signed. The Mac checks its own signed copy of the grants,
  and its own switch per folder, again.
- **What the Mac sends on its own**, signed with its device key like every phone call: a glance for the
  menu bar (``GET /api/mobile/glance``: what its notifications ask; its menu lists none of it since 0.5.25);
  Ask Rouh's bar (``POST /api/mobile/ask``: a chat of its own, answered at once, `rouh/mac_ask.py`), which is
  Send to Rouh from Finder too since 0.5.27; ``POST /api/mobile/send`` from Shortcuts and older apps, answered
  the same way (`mac_ask.from_send`);
  and a watched folder's news (``POST
  /api/mobile/events``: a new file in Downloads gets Rouh's suggestion, the move it proposes, as an
  approval).
- **The tool** Rouh's model uses (`run_tool`, ``mac`` in `rouh/tools.py`).

Records: the suggestions already made, so one download is suggested once, in ``app_state`` under
``mobile:mac:seen:<device id>``.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import textwrap
import threading
import time

from . import mobile
from .mobile import Refused

log = logging.getLogger("rouh.mac_companion")

PLATFORM = "macos"
SEEN = mobile.PREFIX + "mac:seen:"
#: The biggest file Send to Rouh takes, each.
SEND_MOST = 25 * 1024 * 1024
#: How long Rouh waits for the Mac's answer to one command.
WAIT_S = 30.0


def _s(v, most: int = 400) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", "", str(v or "")).strip()[:most]


def _path(v) -> str:
    """A path inside a connected folder, as the Mac takes it: relative, no climbing out."""
    p = _s(v, 600).lstrip("/")
    return "/".join(x for x in p.split("/") if x not in ("", ".", ".."))


def _folder(a: dict) -> str:
    return _s(a.get("folder"), 40)


def _clean_list(a: dict) -> dict:
    return {"folder": _folder(a), "path": _path(a.get("path")),
            "depth": max(1, min(6, int(a.get("depth") or 1))), "most": max(1, min(2000, int(a.get("most") or 500)))}


def _clean_read(a: dict) -> dict:
    out = {"folder": _folder(a), "path": _path(a.get("path")), "as": "raw" if a.get("as") == "raw" else "text"}
    if a.get("offset"):
        out["offset"] = max(0, int(a.get("offset") or 0))
    if a.get("length"):
        out["length"] = max(1, min(4 * 1024 * 1024, int(a.get("length") or 0)))
    return out


def _clean_search(a: dict) -> dict:
    out = {"query": _s(a.get("query"), 200), "contents": a.get("contents") is not False,
           "most": max(1, min(200, int(a.get("most") or 50)))}
    if a.get("folder"):
        out["folder"] = _folder(a)
    return out


def _clean_write(a: dict) -> dict:
    out = {"folder": _folder(a), "path": _path(a.get("path")), "replace": bool(a.get("replace"))}
    if a.get("b64"):
        out["b64"] = str(a.get("b64"))
    else:
        out["text"] = str(a.get("text") or "")
    return out


def _clean_move(a: dict) -> dict:
    return {"folder": _folder(a), "path": _path(a.get("path")), "to_folder": _s(a.get("to_folder") or a.get("folder"), 40),
            "to": _path(a.get("to"))}


def _clean_trash(a: dict) -> dict:
    return {"folder": _folder(a), "path": _path(a.get("path"))}


def _clean_watch(a: dict) -> dict:
    return {"folder": _folder(a), "on": a.get("on") is not False}


def _clean_undo(a: dict) -> dict:
    return {"change": _s(a.get("change"), 60)}


def _write_words(a: dict) -> tuple[str, str]:
    size = len(a.get("text") or "") if "text" in a else len(base64.b64decode(a.get("b64") or "", validate=False) or b"")
    verb = "Replace" if a.get("replace") else "Write"
    return (f"{verb} {a.get('path')} on your Mac"[:200],
            "\n".join([f"File: {a.get('path')}", f"Folder: {folder_name(a.get('folder'))}",
                       "Replaces the file that is there (the old one is kept for 30 days)." if a.get("replace")
                       else "A new file; if one has that name, it is written next to it.",
                       f"Size: {size} bytes"]))


def _move_words(a: dict) -> tuple[str, str]:
    name = (a.get("path") or "").rsplit("/", 1)[-1]
    return (f"Move {name} to {folder_name(a.get('to_folder'))}/{a.get('to')}"[:200],
            "\n".join([f"From: {folder_name(a.get('folder'))}/{a.get('path')}",
                       f"To: {folder_name(a.get('to_folder'))}/{a.get('to')}",
                       "You can undo it from the activity list for 30 days."]))


def _trash_words(a: dict) -> tuple[str, str]:
    return (f"Put {a.get('path')} in the Trash on your Mac"[:200],
            "\n".join([f"File: {folder_name(a.get('folder'))}/{a.get('path')}",
                       "Into the Trash, never deleted for good; you can undo it for 30 days."]))


def _approval_words(verb: str):
    def words(a: dict) -> dict:
        return {"context": "Mac", "why": f"Rouh wants to {verb} on your Mac.",
                "then": f"Your Mac does it exactly as shown, and keeps what was there for 30 days.",
                "yes": f"{verb[0].upper() + verb[1:]} it; you can undo it from the activity list.",
                "no": "Nothing changes on your Mac.",
                "yes_does": f"Your Mac will {verb}, after Touch ID on the Mac (or Face ID on your phone). Undo is there for 30 days.",
                "wait_cost": "Nothing changes on your Mac until you approve it."}
    return words


#: The spec's table. kind "write" makes a change on the Mac: a decision first, with Touch ID.
COMMANDS: dict[str, dict] = {
    "folders.list": {"default": "allow", "kind": "read", "bg": True, "group": "folders", "words": "List connected folders",
                     "ask": "the folders you connected", "clean": lambda a: {}, "data_most": 64 * 1024},
    "files.list": {"default": "allow", "kind": "read", "bg": True, "group": "folders", "words": "List a folder",
                   "ask": "what is in a folder", "clean": _clean_list, "data_most": 1024 * 1024},
    "files.read": {"kind": "read", "bg": True, "group": "folders", "words": "Read a file",
                   "ask": "a file", "clean": _clean_read, "data_most": 6 * 1024 * 1024},
    "files.search": {"default": "allow", "kind": "read", "bg": True, "group": "folders", "words": "Search your folders",
                     "ask": "a search of your folders", "clean": _clean_search, "data_most": 512 * 1024},
    "files.write": {"kind": "write", "bg": True, "group": "changes", "words": "Write a file",
                    "ask": "to write a file", "clean": _clean_write, "write_words": _write_words,
                    "approval_words": _approval_words("write this file"),
                    "data_most": 64 * 1024},
    "files.move": {"kind": "write", "bg": True, "group": "changes", "words": "Move or rename a file",
                   "ask": "to move a file", "clean": _clean_move, "write_words": _move_words,
                   "approval_words": _approval_words("move this file")},
    "files.trash": {"kind": "write", "bg": True, "group": "changes", "words": "Put a file in the Trash",
                    "ask": "to put a file in the Trash", "clean": _clean_trash, "write_words": _trash_words,
                    "approval_words": _approval_words("put this file in the Trash")},
    "files.watch": {"default": "allow", "kind": "setup", "bg": True, "group": "folders", "words": "Watch a folder for new files",
                    "ask": "to watch a folder", "clean": _clean_watch},
    "files.undo": {"default": "allow", "kind": "setup", "bg": True, "group": "changes", "words": "Undo a change",
                   "ask": "to undo a change", "clean": _clean_undo},
    "device.status": {"default": "allow", "kind": "read", "bg": True, "group": "device", "words": "This Mac's status",
                      "ask": "your Mac's status", "clean": lambda a: {}},
}

_FOLDER_NAMES: dict[str, str] = {}
FOLDER = mobile.PREFIX + "mac:folder:"


def folder_name(folder_id) -> str:
    """A connected folder's name as the person knows it (Downloads), never its id, in an approval."""
    fid = str(folder_id or "")
    if fid in _FOLDER_NAMES:
        return _FOLDER_NAMES[fid]
    try:
        got = mobile._get(FOLDER + fid) if re.fullmatch(r"[A-Za-z0-9_-]{4,40}", fid) else None
    except Exception:  # noqa: BLE001
        got = None
    if isinstance(got, str) and got:
        _FOLDER_NAMES[fid] = got
        return got
    return "a connected folder"


def _know_folder(fid, name) -> None:
    fid, name = _s(fid, 40), _s(name, 80)
    if fid and name and _FOLDER_NAMES.get(fid) != name:
        _FOLDER_NAMES[fid] = name
        try:
            mobile._put(FOLDER + fid, name)
        except Exception:  # noqa: BLE001
            pass


_REGISTERED = False


def register() -> None:
    """The Mac's place in the shared framework: its platform, its catalog, its transport."""
    global _REGISTERED
    if _REGISTERED:
        return
    from . import device_socket, mobile_commands

    # Merged with what another part already registered for the Mac (computer use, `rouh/computer_use.py`).
    mobile_commands.register_commands(PLATFORM, {**mobile_commands.CATALOGS.get(PLATFORM, {}), **COMMANDS})
    mobile_commands.register_transport(PLATFORM, device_socket.send_command)
    _REGISTERED = True


# --- the Mac's own calls -------------------------------------------------------------------------


def _who(rec: dict):
    return type("Who", (), {"user_id": rec["user_id"], "org_id": rec["org_id"]})()


def _is_mac(rec: dict) -> None:
    if rec.get("platform") != PLATFORM:
        raise Refused("That is for Rouh for Mac.", 403)


def glance(rec: dict) -> dict:
    """What waits for the person, for Rouh for Mac's notifications: since 0.5.25 its menu and window list none of it.
    And the line on an Android phone's Home Screen widget (task 218, step 218-07)."""
    if rec.get("platform") not in (PLATFORM, *mobile.PHONES):
        raise Refused("That is for Rouh for Mac and Rouh's phone apps.", 403)
    who = _who(rec)
    approvals = []
    try:
        from . import decisions

        for d in decisions.listing(who, history=False).get("open", [])[:10]:
            opts = [str(o.get("id")) for o in d.get("options") or []]
            approvals.append({"id": d["id"], "number": d.get("number"), "title": d.get("title") or "",
                              "question": d.get("question") or "", "yes_no": sorted(opts) == ["no", "yes"]})
    except Exception:  # noqa: BLE001 - the glance is never worth an error
        log.debug("decisions for the Mac's glance", exc_info=True)
    working = _working(who)
    nxt = approvals[0]["title"] if approvals else ""
    state = "waiting" if approvals else "working" if working else "idle"
    return {"state": state, "next": nxt, "approvals": approvals, "rouh_name": mobile._rouh_name()}


def _working(who) -> bool:
    """Whether a job of Rouh's is running for this person now."""
    try:
        from .models.objects import Run

        return Run.objects.filter(state="running", archived=False, ended_at__isnull=True,
                                  started_at__gt=time.time() - 6 * 3600).exists()
    except Exception:  # noqa: BLE001
        return False


def sent_files(body: dict) -> list[tuple[str, str, bytes]]:
    """The files that came in one Send to Rouh: name, type and the file itself."""
    files = [f for f in (body.get("files") or []) if isinstance(f, dict)]
    if len(files) > 10:
        raise Refused("One Send to Rouh takes 10 files at most.", 413)
    raws = []
    for f in files:
        try:
            raw = base64.b64decode(str(f.get("b64") or ""), validate=True)
        except (ValueError, TypeError):
            raise Refused("A file did not arrive whole.", 400) from None
        if not raw:
            raise Refused("A file was empty.", 400)
        if len(raw) > SEND_MOST:
            raise Refused("A file is bigger than 25 MB.", 413)
        name = re.sub(r"[^A-Za-z0-9 ._()-]", "", str(f.get("name") or ""))[:100].strip() or "file"
        raws.append((name, _s(f.get("type"), 80) or "application/octet-stream", raw))
    return raws


def send(rec: dict, body: dict) -> dict:
    """What was sent by somebody who is not the owner: a task, the files on it."""
    _is_mac(rec)
    note = _s(body.get("note"), 2000)
    text = str(body.get("text") or "")[:20000]
    url = _s(body.get("url"), 2000)
    raws = sent_files(body)
    if not (note or text or url or raws):
        raise Refused("There is nothing to send.", 400)
    title = textwrap.shorten(note.split("\n", 1)[0] if note else raws[0][0] if raws else url or text, 120, placeholder=" ...")
    task = _make_task(rec, title or "Sent from the Mac")
    kept = []
    for name, media, raw in raws:
        kept.append(_keep(rec, task, name, media, raw))
    _write_note(task, rec, note, text, url, kept)
    _tell_rouh(rec, task, note, text, url, kept)
    log.info("mac %s sent %d files to task %s", rec["id"], len(kept), task.get("number"))
    from . import addressing

    return {"ok": True, "task": task.get("number"), "path": addressing.url_for("task", task["id"], task["folder"]),
            "said": f"Sent to Rouh: task {task.get('number')}, {title}"[:200]}


def _make_task(rec: dict, title: str) -> dict:
    from . import owning
    from .tenancy import Identity, speaking

    with speaking(Identity(user_id=rec["user_id"], org_id=rec["org_id"])):
        t = owning.new_task(title)
    if t is None:
        raise Refused("Rouh could not make a task here.", 503)
    return {"id": getattr(t, "id", ""), "number": getattr(t, "number", None), "title": getattr(t, "title", title),
            "folder": getattr(t, "folder", "") or ""}


def _keep(rec: dict, task: dict, name: str, media: str, raw: bytes) -> dict:
    """A file from the Mac, kept on its task like a phone's photo is (`rouh/filestore.py`)."""
    import hashlib
    import os
    import uuid

    from . import filestore
    from .objectindex import task_files_key
    from .tenancy import Identity, speaking

    # The task's own id, as every other file of a task is kept under. Until 25 December 2026 this was its
    # number, under the key "task:<number>": the task did not list the file as its own, and a chat the
    # same file was attached in later could not open it.
    ident = str(task["id"])
    folder = filestore.make_dir(filestore.folder_of("task", ident))
    path = os.path.join(folder, filestore.free_name(folder, name))
    with open(path, "wb") as fh:
        fh.write(raw)
    os.chmod(path, filestore.FILE_MODE)
    record = {"id": uuid.uuid4().hex[:16], "session_id": task_files_key(ident), "name": os.path.basename(path),
              "media_type": media, "kind": "image" if media.startswith("image/") else
              "pdf" if media == "application/pdf" else "file", "size": len(raw), "ts": time.time(), "path": path}
    with speaking(Identity(user_id=rec["user_id"], org_id=rec["org_id"])):
        filestore.register(record, source="mac", owners=[("task", ident)], source_ref={"mac": rec["id"]},
                           sha256=hashlib.sha256(raw).hexdigest())
    return {"id": record["id"], "name": record["name"], "size": len(raw), "type": media, "path": path}


def _write_note(task: dict, rec: dict, note: str, text: str, url: str, kept: list[dict]) -> None:
    """What came with it, in the task's own record, so the task says where it came from."""
    try:
        import os

        from . import clock
        from .config import config

        root = config.assistant_repo or ""
        if not root or not os.path.isdir(root) or not task.get("folder"):
            return

        p = os.path.join(root, task["folder"], "AGENTS.md")
        lines = [f"\n## Sent from {rec.get('name') or 'the Mac'} ({clock.now().strftime('%d %B %Y, %H:%M')})\n"]
        if note:
            lines.append(f"Note: {note}\n")
        if url:
            lines.append(f"Link: {url}\n")
        if text:
            lines.append("Text:\n\n> " + text[:4000].replace("\n", "\n> ") + "\n")
        for f in kept:
            lines.append(f"- File: {f['name']} ({f['size']} bytes)\n")
        with open(p, "a", encoding="utf-8") as fh:
            fh.writelines(lines)
    except Exception:  # noqa: BLE001 - the task and its files are there either way
        log.info("could not write the Mac's note on task %s", task.get("number"), exc_info=True)


def _tell_rouh(rec: dict, task: dict, note: str, text: str, url: str, kept: list[dict]) -> None:
    try:
        from . import events

        events.emit("mac.sent", user_id=rec["user_id"], org_id=rec["org_id"], actor="person", source="mac",
                    object_type="task", object_id=str(task.get("id") or ""),
                    props={"device": rec["id"], "files": [f["name"] for f in kept], "note": note[:200],
                           "url": url[:300], "task": task.get("number")})
    except Exception:  # noqa: BLE001
        log.debug("mac.sent event not kept", exc_info=True)


# --- a watched folder's news: Rouh suggests where a new file goes ----------------------------------

_SEEN_LOCK = threading.Lock()


def _first_time(device_id: str, key: str) -> bool:
    with _SEEN_LOCK:
        seen = mobile._get(SEEN + device_id) or []
        if key in seen:
            return False
        mobile._put(SEEN + device_id, (seen + [key])[-500:])
        return True


#: Words in a file's name, and the folder names they belong in, when no model is at hand.
_KINDS = [
    (("invoice", "factura", "фактура", "bill", "receipt"), ("Invoices", "Receipts", "Bills", "Finance", "Accounting")),
    (("statement", "bank", "извлечение"), ("Bank", "Statements", "Finance")),
    (("contract", "agreement", "договор", "nda"), ("Contracts", "Legal")),
    (("ticket", "boarding", "itinerary", "booking"), ("Travel", "Trips")),
    (("payslip", "salary", "tax", "данъ"), ("Tax", "Taxes", "Finance")),
]


def suggest_place(name: str, places: list[str]) -> str:
    """Where a file named `name` belongs among `places` (folder paths), by its name alone, or ""."""
    low = name.lower()
    year = (re.search(r"(20\d\d)", name) or re.search(r"(20\d\d)", time.strftime("%Y"))).group(1)
    best, score = "", 0
    for words, folders in _KINDS:
        if not any(w in low for w in words):
            continue
        for p in places:
            parts = [x.lower() for x in p.split("/")]
            s = 0
            for i, f in enumerate(folders):
                if f.lower() in parts:
                    s = max(s, 10 - i)
            if s and year in parts:
                s += 5
            if s > score:
                best, score = p, s
    return best


def _model_place(name: str, places: list[str]) -> str:
    """The model's pick, from the same list only; "" when it has none or no model answers."""
    try:
        import asyncio

        from . import llm

        question = (
            "A new file arrived in the person's Downloads on their Mac. Pick the ONE folder from the list where it "
            "belongs, or answer NONE. Answer with the folder path exactly as listed, nothing else.\n\n"
            f"File: {name}\n\nFolders:\n" + "\n".join(f"- {p}" for p in places[:300]))
        # The filing model: the one the Models page has for putting things where they belong.
        got = asyncio.run(llm.ask("filing", messages=question, max_tokens=120, read_only=True)).text
        got = (got or "").strip().strip("-").strip()
        return got if got in places else ""
    except Exception:  # noqa: BLE001
        return ""


def on_event(rec: dict, body: dict) -> dict:
    """A watched folder changed (`files.watch`). For a new file, Rouh suggests where it goes: the move,
    as an approval the person answers with Touch ID; nothing moves before that."""
    _is_mac(rec)
    if body.get("kind") != "files.changed":
        return {"ok": True}
    folder = _s(body.get("folder"), 40)
    added = [_s(a, 300) for a in (body.get("added") or [])][:20]
    _know_folder(folder, body.get("folder_name"))
    try:
        from . import events

        events.emit("mac.files_changed", user_id=rec["user_id"], org_id=rec["org_id"], actor="person", source="mac",
                    object_type="folder", object_id=folder, props={"device": rec["id"], "added": added,
                                                                   "changed": body.get("changed") or []})
    except Exception:  # noqa: BLE001
        pass
    fresh = [a for a in added if a and _first_time(rec["id"], f"{folder}/{a}")]
    if fresh:
        threading.Thread(target=_suggest_all, args=(dict(rec), folder, fresh), daemon=True,
                         name="mac-suggest").start()
    return {"ok": True, "suggesting": len(fresh)}


def _suggest_all(rec: dict, folder: str, names: list[str]) -> None:
    from django.db import close_old_connections

    close_old_connections()
    try:
        for n in names:
            try:
                suggest(rec, folder, n)
            except Exception:  # noqa: BLE001
                log.exception("no suggestion for %s on mac %s", n, rec["id"])
    finally:
        close_old_connections()


def _ask(rec: dict, name: str, args: dict, *, why: str = "", task: str = "", wait: bool = True) -> dict:
    from . import mobile_commands

    register()
    scope = "" if name == "folders.list" else (args.get("folder") or "")
    got = mobile_commands.ask(_who(rec), name, args, why=why, task=task, device_id=rec["id"], wait=wait,
                              scope=scope, wait_s=WAIT_S)
    # What the activity list shows leaves the answer's data out; Rouh's own use needs it.
    full = mobile_commands._get(got.get("id") or "") or {}
    data = full.get("data") if isinstance(full.get("data"), dict) else {}
    # folders.list answers a list of folders; device.status a count of them (9 December 2026: iterating
    # that count was the status action's "'int' object is not iterable").
    folders = data.get("folders") if isinstance(data, dict) else None
    for f in folders if isinstance(folders, list) else []:
        if isinstance(f, dict):
            _know_folder(f.get("id"), f.get("name"))
    return {**got, "data": data}


def _places(rec: dict) -> tuple[list[dict], list[tuple[str, str]]]:
    """The connected folders, and every folder in them two levels down, as (folder id, path)."""
    got = _ask(rec, "folders.list", {}, why="To see where a new file could go")
    folders = ((got.get("data") or {}).get("folders") or []) if got.get("state") == "done" else []
    if not folders:
        folders = _last_data(rec, "folders.list").get("folders") or []
    places = []
    for f in folders:
        places.append((f["id"], ""))
        got = _ask(rec, "files.list", {"folder": f["id"], "depth": 3, "most": 1500}, why="To see where a new file could go")
        for e in ((got.get("data") or {}).get("entries") or []):
            if e.get("kind") == "folder":
                places.append((f["id"], e.get("path") or ""))
    return folders, places


def _last_data(rec: dict, name: str) -> dict:
    from . import mobile_commands

    for cmd_id in reversed([str(x) for x in (mobile._get(mobile_commands.CMDS + rec["id"]) or [])]):
        cmd = mobile_commands._get(cmd_id)
        if cmd and cmd.get("name") == name and cmd.get("state") == "done":
            return cmd.get("data") or {}
    return {}


def suggest(rec: dict, folder: str, name: str) -> dict | None:
    """One new file: where it goes, proposed as the move itself (a decision with Touch ID)."""
    folders, places = _places(rec)
    labels = {f"{_FOLDER_NAMES.get(fid, fid)}/{p}".rstrip("/"): (fid, p) for fid, p in places if fid != folder}
    target = _model_place(name, list(labels)) or suggest_place(name, list(labels))
    if not target:
        _notice(rec, f"New in {folder_name(folder)}: {name}",
                "Rouh did not see where it belongs. Tell Rouh, or move it yourself.")
        return None
    fid, path = labels[target]
    got = _ask(rec, "files.move", {"folder": folder, "path": name, "to_folder": fid, "to": f"{path}/{name}".lstrip("/")},
               why=f"New in {folder_name(folder)}: it looks like it belongs in {target}", wait=False)
    log.info("mac %s: suggested %s -> %s (%s)", rec["id"], name, target, got.get("state"))
    return got


def _notice(rec: dict, title: str, body: str) -> None:
    try:
        from . import notices

        notices.post(_who(rec), title=title, body=body, link="/devices", kind="mac",
                     key=f"mac:{rec['id']}:{title}"[:400])
    except Exception:  # noqa: BLE001
        log.debug("notice not sent", exc_info=True)


# --- Rouh's tool ---------------------------------------------------------------------------------


def pick_mac(user_id: str, org_id: str, device_id: str = "") -> dict:
    if device_id:
        rec = mobile._mine(str(user_id), str(org_id), device_id)
        if rec.get("platform") != PLATFORM or rec.get("state") != mobile.PAIRED:
            raise Refused("That is not a paired Mac.", 409)
        return rec
    macs = [r for r in (mobile._device(i) for i in mobile._ids(str(user_id), str(org_id)))
            if r and r.get("platform") == PLATFORM and r.get("state") == mobile.PAIRED
            and r.get("user_id") == str(user_id) and r.get("org_id") == str(org_id)]
    if not macs:
        raise Refused("No Mac is paired with Rouh. Pair one from Rouh for Mac, with Devices > Add Mac.", 404)
    macs.sort(key=lambda r: -(r.get("last_seen_at") or 0))
    return macs[0]


TOOL_ACTIONS = {"folders": "folders.list", "list": "files.list", "read": "files.read", "search": "files.search",
                "write": "files.write", "move": "files.move", "trash": "files.trash", "watch": "files.watch",
                "undo": "files.undo", "status": "device.status"}


def run_tool(who, args: dict) -> tuple[str, bool]:
    """Rouh's `mac` tool: one command on the person's Mac, said in plain words, and whether what it
    says quotes the Mac's files (names and contents are whoever wrote them: boxed by the tool)."""
    text = _run_tool(who, args)
    boxed = str(args.get("action") or "") in ("folders", "list", "read", "search", "apps") and "\n" in text
    return text, boxed


def _run_tool(who, args: dict) -> str:
    action = str(args.get("action") or "")
    try:
        rec = pick_mac(str(who.user_id), str(who.org_id), _s(args.get("device"), 40))
        if action == "activity":
            from . import mobile_commands

            rows = mobile_commands.activity(rec["id"], 15)
            if not rows:
                return "Rouh has not asked the Mac for anything yet."
            return "\n".join(f"- {time.strftime('%d %b %H:%M', time.localtime(r['at'] or 0))} {r['name']}: "
                             f"{r['state_words']}" + (f" - {r['summary']}" if r.get("summary") else "") for r in rows)
        if action == "status":
            return status_said(rec)
        if action in ("apps", "grant"):
            from . import computer_use as cu

            if action == "grant":
                return cu.grant_said(rec["id"], _s(args.get("app"), 200), _s(args.get("grant"), 20),
                                     rec.get("name") or "the Mac")
            return apps_said(rec)
        name = TOOL_ACTIONS.get(action)
        if not name:
            return ("Say which: do, apps, grant, folders, list, read, search, write, move, trash, watch, undo, "
                    "status or activity.")
        a = dict(args.get("args") or {})
        for k in ("folder", "path", "to", "to_folder", "query", "text", "replace", "depth", "change", "on", "offset"):
            if k in args and k not in a:
                a[k] = args[k]
        from . import mobile_commands as mcmd

        # A change waits for its approval, unless the person turned Touch ID off for their folders: then it is
        # done now, and what came back is said like any other answer.
        got = _ask(rec, name, a, why=_s(args.get("why"), 300), task=_s(args.get("task"), 20),
                   wait=COMMANDS[name]["kind"] != "write" or mcmd.no_touch_id_for_files(rec))
        return said(name, got)
    except Refused as exc:
        return exc.words


def _ago(t) -> str:
    s = max(0, time.time() - float(t or 0))
    return ("just now" if s < 90 else f"{int(s // 60)} min ago" if s < 3600 else f"{int(s // 3600)} h ago"
            if s < 86400 else time.strftime("%d %b", time.localtime(float(t or 0))))


def status_said(rec: dict) -> str:
    """Whether the Mac is there, said from what Rouh knows for certain (its live line, when it was last
    seen, its app's version), then what the Mac itself answers when it is there. Never "not now": that
    was the Mac's answer to a status check its grants made ask each time (9 December 2026)."""
    from . import device_socket, mobile_commands

    name = rec.get("name") or "The Mac"
    ver = rec.get("app_version") or ""
    head = f"{name}, paired" + (f", Rouh for Mac {ver} when it paired" if ver else "")
    if not device_socket.online(rec["id"]):
        seen = rec.get("last_seen_at")
        return (f"{head}. It is not connected now" + (f" (last seen {_ago(seen)})" if seen else "")
                + ": the Mac is asleep, off, or Rouh for Mac is not running. Nothing can be done on it until it is.")
    mobile_commands.tell_grants(rec)
    got = _ask(rec, "device.status", {}, why="Is the Mac there")
    if got.get("state") == "done":
        d = got.get("data") or {}
        bits = [f"Rouh for Mac {d['app_version']}" if d.get("app_version") else "",
                d.get("os") or "", f"{d.get('folders')} connected folders" if d.get("folders") is not None else "",
                "low power mode" if d.get("low_power") else ""]
        out = f"{name} is connected now and answered: " + ", ".join(b for b in bits if b) + "."
    else:
        out = (f"{name} is connected now, but did not answer its status check "
               f"({got.get('state_words') or got.get('state')}: {got.get('error') or 'no answer'}).")
    try:
        from . import computer_use as cu

        g = cu.grants(rec["id"])["apps"]
        out += (" Computer use: " + (", ".join(f"{v.get('name') or b} {cu.GRANT_WORDS[v['grant']].lower()}"
                                              for b, v in g.items())
                                     if g else "no app allowed yet; the first time Rouh uses an app, the Mac asks you")
                + ".")
    except Exception:  # noqa: BLE001 - the status stands without it
        log.debug("computer use grants for the status", exc_info=True)
    return out


def apps_said(rec: dict) -> str:
    """The apps Rouh may use on this Mac, and the ones running there it may not yet."""
    from . import computer_use as cu, device_socket

    running = []
    note = ""
    if device_socket.online(rec["id"]):
        try:
            cu.mirror_grants(rec["id"])
            got = cu._transport(_who(rec))(rec["id"], "apps.list", {}, 20)
        except Exception as exc:  # noqa: BLE001
            got = {"ok": False, "said": str(exc)}
        if got.get("ok"):
            running = list(got.get("apps") or [])
            if got.get("accessibility") is False:
                note = (" Rouh for Mac does not have Accessibility yet: System Settings > Privacy & Security > "
                        "Accessibility, turn on Rouh for Mac.")
        else:
            note = f" The Mac did not list its apps ({got.get('error') or ''} {got.get('said') or ''})".rstrip() + "."
    else:
        note = " The Mac is not connected now, so only what Rouh keeps is listed."
    rows = cu.mac_apps(rec["id"], running)
    if not rows:
        return "No app is allowed for Rouh on this Mac yet; the first time Rouh uses one, the Mac asks you." + note
    return "\n".join(f"- {r['name']} ({r['app']}): " + ("never Rouh's" if r["never"] else cu.GRANT_WORDS[r["grant"]].lower())
                     + (", running" if r["running"] else "") for r in rows) + ("\n" + note.strip() if note else "")


def said(name: str, got: dict) -> str:
    """What came back, for the model: the data itself where there is some, never a guess."""
    state = got.get("state")
    if state == "approval":
        return (f"Asked {('for your approval: ' + got.get('why')) if got.get('why') else 'for approval'}. "
                "Nothing changes on the Mac until it is approved with Touch ID (or Face ID on the phone); "
                f"it is decision {got.get('decision')}.")
    if state in ("refused", "declined", "failed", "expired"):
        return f"{got.get('state_words')}: {got.get('error') or 'the Mac did not do it'}."
    if state == "timeout":
        return "The Mac did not answer in time (it may be asleep or offline). Nothing was done."
    if state != "done":
        return f"{got.get('state_words') or state}: waiting for the person on the Mac."
    data = got.get("data") or {}
    text = json.dumps(data, ensure_ascii=False)
    if len(text) > 60000:
        text = text[:60000] + " ... (cut; read it in parts with offset and length)"
    return f"{got.get('summary') or 'Done'}.\n{text}"
