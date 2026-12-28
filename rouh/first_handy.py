"""Twenty handy genes for the first hours (night 81 of the ledger, 22 December 2026).

Built by the nightly feature run, task 94, for the person's guidance: "build features that make
someone's first 1 hour more oriented and also features that make someone's first 10h easier,
faster, more productive." They are the small things a person already expects of a chat, a table, a
file and a search box, and none adds a button to a screen's head, drops a notice, explains a part
of Rouh in general terms or takes over a gesture the device already uses (‹owner›, 14 to 20 December
2026).

The page is told which are on in `#rouhFirstHandy` (`for_page`), and reports each use through
``POST /api/first-handy`` (`rouh/web/first_handy.py`). What the server does for them is here too:
Search over both alphabets (`other_alphabet`) and a chat's files as one zip (`zip_of`).
"""
from __future__ import annotations

import logging
import re

log = logging.getLogger("rouh.first_handy")

#: Each gene's switch: its title, and the events the page reports.
GENES: dict[str, tuple[str, tuple[str, ...]]] = {
    # Invisible.
    "find_alphabet": ("Search finds a name in the other alphabet", ("opened",)),
    "paste_table": ("A pasted table keeps its rows and columns", ("pasted",)),
    "screen_awake": ("The screen stays on while Rouh works or listens", ("kept",)),
    "file_once": ("The same file is attached once", ("spared",)),
    "link_clean": ("A pasted link loses its tracking tail", ("cleaned",)),
    # Shows up by itself.
    "draft_mark": ("A chat with unsent words says Draft", ("opened",)),
    "forgot_file": ("Said attached, but nothing is", ("attached",)),
    "new_since": ("Where the new part of a chat starts", ("seen",)),
    "chat_money": ("What a chat has cost, where its size is said", ("opened",)),
    "table_total": ("A table's number columns are added up", ("copied",)),
    # You ask for it.
    "table_sort": ("Sort a table by a column", ("sorted",)),
    "table_filter": ("Keep only the rows you look for", ("filtered",)),
    "files_all": ("All of a chat's files in one download", ("saved",)),
    "code_save": ("Save a block of code as a file", ("saved",)),
    "chat_links": ("The links in this chat", ("opened",)),
    # Changes how you work.
    "link_over": ("Paste a link over words", ("linked",)),
    "mark_keys": ("Ctrl+B and Ctrl+I in the message box", ("marked",)),
    "copy_key": ("Alt+C copies the newest answer", ("copied",)),
    "chat_step": ("Alt with Page Up or Page Down goes to the next chat", ("stepped",)),
    "picture_zoom": ("Press a picture to look closer", ("zoomed",)),
}


def _org(who) -> str | None:
    return (getattr(who, "org_id", None) or None) if who is not None else None


def on(who, name: str) -> bool:
    from . import switches

    return who is not None and name in GENES and switches.on(name, _org(who))


def on_for(who) -> list[str]:
    """The switches of tonight's genes that are on for this person's organisation, for the page."""
    if who is None:
        return []
    return [name for name in GENES if on(who, name)]


def for_page(who) -> dict:
    """What `#rouhFirstHandy` tells the page: which are on."""
    return {"on": on_for(who)}


def used(who, switch: str, event: str, detail: str = "") -> bool:
    """One of the twenty used, as the page saw it: counted, nothing else. False for one not known, an
    event it does not report, or a switch that is off."""
    from . import evolution

    if switch not in GENES or event not in GENES[switch][1] or not on(who, switch):
        return False
    detail = " ".join(str(detail or "").split())[:120]
    # Each written out, switch and event, so the signals check finds every one where it happens.
    if switch == "find_alphabet":
        evolution.used("find_alphabet", "opened", who=who, detail=detail)
        return True
    if switch == "paste_table":
        evolution.used("paste_table", "pasted", who=who, detail=detail)
        return True
    if switch == "screen_awake":
        evolution.used("screen_awake", "kept", who=who, detail=detail)
        return True
    if switch == "file_once":
        evolution.used("file_once", "spared", who=who, detail=detail)
        return True
    if switch == "link_clean":
        evolution.used("link_clean", "cleaned", who=who, detail=detail)
        return True
    if switch == "draft_mark":
        evolution.used("draft_mark", "opened", who=who, detail=detail)
        return True
    if switch == "forgot_file":
        evolution.used("forgot_file", "attached", who=who, detail=detail)
        return True
    if switch == "new_since":
        evolution.used("new_since", "seen", who=who, detail=detail)
        return True
    if switch == "chat_money":
        evolution.used("chat_money", "opened", who=who, detail=detail)
        return True
    if switch == "table_total":
        evolution.used("table_total", "copied", who=who, detail=detail)
        return True
    if switch == "table_sort":
        evolution.used("table_sort", "sorted", who=who, detail=detail)
        return True
    if switch == "table_filter":
        evolution.used("table_filter", "filtered", who=who, detail=detail)
        return True
    if switch == "files_all":
        evolution.used("files_all", "saved", who=who, detail=detail)
        return True
    if switch == "code_save":
        evolution.used("code_save", "saved", who=who, detail=detail)
        return True
    if switch == "chat_links":
        evolution.used("chat_links", "opened", who=who, detail=detail)
        return True
    if switch == "link_over":
        evolution.used("link_over", "linked", who=who, detail=detail)
        return True
    if switch == "mark_keys":
        evolution.used("mark_keys", "marked", who=who, detail=detail)
        return True
    if switch == "copy_key":
        evolution.used("copy_key", "copied", who=who, detail=detail)
        return True
    if switch == "chat_step":
        evolution.used("chat_step", "stepped", who=who, detail=detail)
        return True
    if switch == "picture_zoom":
        evolution.used("picture_zoom", "zoomed", who=who, detail=detail)
        return True
    return False


# --- find_alphabet: Search over both alphabets, and past a missing accent ---

#: Letters that are written with more than one in the other alphabet, longest first. Both sides are
#: brought to one plain spelling, so "Petar" and "Петър", "Zhana" and "Жана", "Jose" and "José" meet.
_MANY = (("щ", "sht"), ("ш", "sh"), ("ч", "ch"), ("ж", "zh"), ("ц", "ts"), ("ю", "iu"), ("я", "ia"),
         ("ё", "e"), ("ь", ""), ("ß", "ss"), ("æ", "ae"), ("œ", "oe"))
#: One letter for one letter: Cyrillic, then the accented Latin letters, each beside its plain one. "y" and
#: "i" are one, as "й" is.
_ONE = {**dict(zip("абвгдезийклмнопрстуфхъыэ", "abvgdeziiklmnoprstufhaie")), "y": "i",
        **{letter: plain for plain, letters in {
            "a": "áàâäãåāăą", "c": "çćč", "d": "ďđ", "e": "éèêëēėęě", "g": "ğ", "i": "íìîïīįýÿ", "l": "ł",
            "n": "ñńň", "o": "óòôöõøōő", "r": "ř", "s": "śšşș", "t": "ťț", "u": "úùûüūůű", "z": "źžż",
        }.items() for letter in letters}}
_FROM, _TO = "".join(_ONE), "".join(_ONE.values())


def fold(text: str) -> str:
    """A name in one plain spelling, whichever alphabet and accents it was written with."""
    out = str(text or "").lower()
    for one, many in _MANY:
        out = out.replace(one, many)
    return out.translate(str.maketrans(_FROM, _TO)).replace("ii", "i")


def _fold_sql(column: str) -> tuple[str, list]:
    """`fold` in the database, so no list of names is ever read into Python to be compared. A name in plain
    letters alone, as most are, skips the letters of `_MANY` and `_ONE` it cannot have: all of them but "y"."""
    sql, params = f"lower({column})", []
    for one, many in _MANY:
        sql = f"replace({sql}, %s, %s)"
        params += [one, many]
    return (f"CASE WHEN octet_length({column}) = length({column})"
            f" THEN replace(replace(lower({column}), 'y', 'i'), 'ii', 'i')"
            f" ELSE replace(translate({sql}, %s, %s), 'ii', 'i') END", [*params, _FROM, _TO])


def other_alphabet(store, words, limit: int = 40) -> list[dict]:
    """The chats, tasks, projects, runs and pages whose name holds every one of these words once both are
    brought to one spelling. Asked only when the ordinary search found no name (`searching.search`)."""
    from django.db import connection

    from .models import Artifact, Chat, ObjectRow, Run
    from .objects import UNSEARCHED

    wanted = [w for w in (fold(word) for word in words) if len(w) >= 3]
    if not wanted or len(wanted) != len(list(words)):
        return []
    found: dict[tuple[str, str], dict] = {}
    for kind, model in (("", ObjectRow), ("chat", Chat), ("run", Run), ("artifact", Artifact)):
        table = connection.ops.quote_name(model._meta.db_table)
        folded, params = _fold_sql("title")
        where, args = [], []
        for word in wanted:
            where.append(f"position(%s in {folded}) > 0")
            args += [word, *params]
        if kind == "artifact":
            where.append("NOT (kind = ANY(%s))")
            args.append(list(UNSEARCHED))
        named = "type" if not kind else "%s"
        with connection.cursor() as cur:
            cur.execute(f"SELECT id, {named} FROM {table} WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT %s",
                        [*([kind] if kind else []), *args, limit])
            for ident, what in cur.fetchall():
                found[(what, ident)] = {"type": what, "id": ident, "matched": "title", "body": ""}
    return store._describe_found(found, limit) if found else []


# --- files_all: a chat's files as one zip ---

#: The most a zip holds, in bytes: past it the person is told, rather than waiting minutes for a file.
ZIP_MOST = 300 * 1024 * 1024


class TooMuch(Exception):
    """The chat's files are more than one zip should hold."""


def zip_of(who, store, chat: str):
    """Every file and picture kept in this chat for this person, in one zip on disk: (the file, how many are in it).
    Two files of one name are both kept, the second as "name (2)". The file is deleted when it is closed."""
    import os
    import tempfile
    import zipfile

    from .attachments import _kept_for

    records = [r for r in store.listing(chat) if _kept_for(r, who)]
    if sum(int(r.get("size") or 0) for r in records) > ZIP_MOST:
        raise TooMuch
    out = tempfile.TemporaryFile(prefix="rouh-files-")
    taken: set[str] = set()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for r in records:
            path = str(r.get("path") or "")
            if not path or not os.path.isfile(path):
                continue
            name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", " ", str(r.get("name") or "file")).strip(" .") or "file"
            stem, dot, ext = name.rpartition(".")
            stem, ext = (stem, dot + ext) if stem else (name, "")
            n, unique = 1, name
            while unique.lower() in taken:
                n += 1
                unique = f"{stem} ({n}){ext}"
            taken.add(unique.lower())
            z.write(path, unique)
    out.seek(0)
    return out, len(taken)


__all__ = ["GENES", "TooMuch", "fold", "for_page", "on", "on_for", "other_alphabet", "used", "zip_of"]
