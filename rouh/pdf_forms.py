"""The fields of a PDF form, listed and filled in (night 89, `form_fill`, `rouh/made_files.py`).

A PDF is somebody else's file, so it is never opened in Rouh itself: `ask` runs this module as a process of its
own, with a time limit, and what it says comes back as JSON. The form given is never changed: what is filled in is
a new file. A field Rouh was not given stays as it is, and a signature is never filled in.
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys

#: The most seconds one form may take, and the most fields one may have.
SECONDS = 40
MOST_FIELDS = 600
#: The marks of a field of text in a PDF's flags: several lines, a password, and for a button: one of several.
_LINES, _SECRET, _RADIO, _PUSH, _READ_ONLY = 1 << 12, 1 << 13, 1 << 15, 1 << 16, 1


class NoForm(Exception):
    """It cannot be read or filled, with why."""


def _text(value) -> str:
    return " ".join(str(value if value is not None else "").split())


def _name(mark) -> str:
    """A field's whole name, its parents' before its own."""
    names, at = [], mark
    for _ in range(20):
        if at is None:
            break
        if at.get("/T") is not None:
            names.append(str(at["/T"]))
        at = at["/Parent"].get_object() if "/Parent" in at else None
    return ".".join(reversed(names))


def _fields(reader) -> list[dict]:
    """Each field a person can fill: {name, asks, kind, value, options, page}."""
    pages: dict[str, int] = {}
    states: dict[str, list[str]] = {}
    for number, page in enumerate(reader.pages, 1):
        for ref in page.get("/Annots") or []:
            mark = ref.get_object()
            if mark.get("/Subtype") != "/Widget":
                continue
            name = _name(mark)
            pages.setdefault(name, number)
            shown = (mark.get("/AP") or {}).get("/N")
            shown = shown.get_object() if shown is not None else {}
            if mark.get("/FT", mark.get("/Parent", {}).get("/FT") if "/Parent" in mark else None) == "/Btn" and hasattr(shown, "keys"):
                states.setdefault(name, []).extend(str(k) for k in shown.keys() if k != "/Off")
    out = []
    for name, field in (reader.get_fields() or {}).items():
        sort, flags = field.get("/FT"), int(field.get("/Ff") or 0)
        if sort not in ("/Tx", "/Btn", "/Ch") or flags & _READ_ONLY or flags & _SECRET:
            continue
        one = {"name": name, "asks": _text(field.get("/TU")), "page": pages.get(name, 0), "value": _text(field.get("/V"))}
        if sort == "/Tx":
            one["kind"] = "long text" if flags & _LINES else "text"
        elif sort == "/Ch":
            one["kind"] = "choice"
            one["options"] = [_text(o[1] if isinstance(o, (list, tuple)) and len(o) > 1 else o) for o in field.get("/Opt") or []][:400]
            kept = [_text(o[0] if isinstance(o, (list, tuple)) and o else o) for o in field.get("/Opt") or []][:400]
            # A choice is kept by a name of its own, and shown by another.
            one["kept"] = dict(zip(one["options"], kept))
            one["value"] = next((shown for shown, name_ in one["kept"].items() if name_ == one["value"]), one["value"])
        elif flags & _PUSH:
            continue
        else:
            found = list(dict.fromkeys(states.get(name) or [str(s) for s in field.get("/_States_") or [] if s != "/Off"]))
            several = bool(flags & _RADIO) or len(found) > 1
            one["kind"] = "one of" if several else "tick"
            one["value"] = one["value"].lstrip("/") if several else "yes" if one["value"] not in ("", "/Off", "Off") else "no"
            one["states"] = found
            if several:
                one["options"] = [s.lstrip("/") for s in found]
        out.append(one)
    return out[:MOST_FIELDS]


_YES = {"yes", "true", "x", "on", "1", "checked", "ticked", "да"}


def _open(data: bytes):
    import pypdf

    reader = pypdf.PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise NoForm("It is locked with a password, so it cannot be read or filled.")
    return reader


def _fill(data: bytes, given: dict) -> tuple[bytes, dict]:
    import pypdf
    from pypdf.generic import NameObject, TextStringObject

    reader = _open(data)
    fields = {f["name"]: f for f in _fields(reader)}
    short: dict[str, list[str]] = {}
    for name, field in fields.items():
        for other in {name.rpartition(".")[2], name.rpartition(".")[2].partition("[")[0], field["asks"]}:
            if other:
                short.setdefault(other.lower(), []).append(name)
    put, wrong = {}, []
    for said, value in given.items():
        names = [said] if said in fields else short.get(str(said).strip().lower(), [])
        if len(names) != 1:
            wrong.append(f"{said}: " + ("there is no such field" if not names else "more than one field is called that; use its whole name"))
            continue
        field = fields[names[0]]
        text = "yes" if value is True else "no" if value is False else "" if value is None else str(value)
        if field["kind"] == "tick":
            put[names[0]] = (field["states"] or ["/Yes"])[0] if text.strip().lower() in _YES else "/Off"
        elif field.get("options"):
            match = next((o for o in field["options"] if o.lower() == text.strip().lower()), None)
            if match is None and text.strip():
                wrong.append(f"{said}: {text} is not one of {', '.join(field['options'][:20])}")
                continue
            put[names[0]] = ("/" + match if match else "/Off") if field["kind"] == "one of" else match or ""
        else:
            put[names[0]] = text
    if not put:
        raise NoForm("Nothing was filled in. " + "; ".join(wrong))
    writer = pypdf.PdfWriter(clone_from=reader)
    form = writer.root_object.get("/AcroForm")
    form = form.get_object() if form is not None else {}
    # Adobe's second copy of a form, which its Reader would draw over what is filled in here.
    if "/XFA" in form:
        del form[NameObject("/XFA")]
    # Letters the form's own typeface may not have are drawn by the program that opens it.
    plain = all(str(v).isascii() for v in put.values())
    for page in writer.pages:
        if page.get("/Annots"):
            writer.update_page_form_field_values(page, put, auto_regenerate=not plain)
    for page in writer.pages:
        for ref in page.get("/Annots") or []:
            mark = ref.get_object()
            holder = mark if "/T" in mark else mark["/Parent"].get_object() if "/Parent" in mark else mark
            one = fields.get(_name(mark)) or {}
            if one.get("kept") and one["name"] in put:
                holder[NameObject("/V")] = TextStringObject(one["kept"].get(put[one["name"]], put[one["name"]]))
    out = io.BytesIO()
    writer.write(out)
    now = {f["name"]: f["value"] for f in _fields(_open(out.getvalue()))}
    left = [f["asks"] or n for n, f in fields.items() if not now.get(n) and f["kind"] != "tick"]
    return out.getvalue(), {"filled": len(put), "fields": len(fields), "wrong": wrong, "empty": left[:40]}


def ask(path: str, given: dict | None = None, into: str = "") -> dict:
    """The fields of the form at `path`; or, with `given`, the form filled in and written to `into`. Raises NoForm."""
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "PYTHONPATH", "VIRTUAL_ENV")}
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = os.pathsep.join(p for p in (here, env.get("PYTHONPATH", "")) if p)
    try:
        done = subprocess.run([sys.executable, "-m", "rouh.pdf_forms", path, into], input=json.dumps(given).encode(), env=env,
                              cwd=here, capture_output=True, timeout=SECONDS, check=False)
        got = json.loads(done.stdout or b"{}")
    except (subprocess.TimeoutExpired, OSError, ValueError):
        raise NoForm("It could not be opened as a form.") from None
    if "no" in got or not got:
        raise NoForm(got.get("no") or "It could not be opened as a form.")
    return got


def main(argv: list[str]) -> int:
    import logging

    logging.disable(logging.CRITICAL)
    path, into = argv[0], argv[1] if len(argv) > 1 else ""
    given = json.loads(sys.stdin.read() or "null")
    try:
        with open(path, "rb") as fh:
            data = fh.read()
        if given:
            made, said = _fill(data, given)
            with open(into, "wb") as fh:
                fh.write(made)
        else:
            said = {"fields": _fields(_open(data))}
    except NoForm as exc:
        said = {"no": str(exc)}
    except Exception as exc:  # noqa: BLE001 - somebody else's file, broken in any way there is
        said = {"no": f"It could not be read as a form ({type(exc).__name__})."}
    print(json.dumps(said, ensure_ascii=False))
    return 0


__all__ = ["NoForm", "ask"]

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
