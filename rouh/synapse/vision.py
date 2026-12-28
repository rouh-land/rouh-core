"""Pictures read by a model that sees (task 217, step 217-02).

Until now a picture Synapse kept (a photo, a screenshot, a scan in a task's folder) was filed by its name, type
and size with no model call (`ingest.filed_by_name`, step 182-15): a search for what was in it found nothing.
Mem0 reads images it is given into text. Here a picture of the workspace is read once by "Synapse's eyes", its own
use on the Models page (`synapse_vision`): what it shows and every word in it, in the picture's own language. Its
words then replace the line that only named it, cut into passages with vectors, so the picture is found by what it
shows. Since 20 December 2026 (task 182, step 182-35) no one reading (claims, links, named things) is made of the
description: it cost about four times the description itself (`ingest.described_picture`). A picture too large, of a kind no model reads, or with the use off,
stays filed by its name.

Pictures already kept are read a few hundred a night, oldest first, by a night of dreaming (`backfill`).
"""
from __future__ import annotations

import base64
import io
import logging
import os
import time
from types import SimpleNamespace

from . import db
from .db import Json

log = logging.getLogger("rouh.synapse.vision")

#: The kinds of picture a model reads, by their file ending, and what each is sent as.
READS = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif",
         "heic": "image/heic"}
#: The largest file read, and the longest side a picture is sent at.
MOST_BYTES = 15 * 1024 * 1024
SIDE = 1400
#: Pictures read again a night, at most (`backfill`).
PER_NIGHT = 500
PROMPT = ("You read one picture for a personal memory. Say in plain words what it shows (what kind of picture it "
          "is: a photo, a screenshot of a page or an app, a chart, a scan of a document, a diagram; who or what is "
          "in it; what is happening), then copy every word of text you can read in it, in its own language, as it "
          "is written. At most 250 words of description. No preamble, no guesses about anything you cannot see.")


def can_read(item: dict) -> bool:
    meta = item.get("meta") or {}
    return (item.get("source") == "rouh-file" and str(meta.get("file_type") or "").lower() in READS
            and int(meta.get("file_size") or 0) <= MOST_BYTES)


def _path(item: dict) -> str:
    from . import master

    key = str(item.get("source_key") or "")
    rel = key.split(":", 1)[1] if key.startswith("file:") else key
    return os.path.join(master._workspace(), rel)


def _picture(path: str, ext: str) -> tuple[str, str] | None:
    """The picture as base64 and its type, made at most `SIDE` on its longest side, or None."""
    try:
        from PIL import Image

        if ext == "heic":
            try:
                import pillow_heif  # noqa: F401  # pragma: no cover - only where it is installed

                pillow_heif.register_heif_opener()
            except Exception:  # noqa: BLE001 - no HEIC reader here
                return None
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((SIDE, SIDE))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=82)
        return base64.b64encode(out.getvalue()).decode(), "image/jpeg"
    except Exception:  # noqa: BLE001 - unreadable: filed by its name
        log.info("Synapse could not open the picture %s", path, exc_info=True)
        return None


async def _ask_next(model: str, messages: list, who):
    """The picture shown to the next company's model on its key, while the first one's cannot answer (`ai.next_key`)."""
    from .. import llm, llmlog, modeldefaults

    with llmlog.about(who, purpose="synapse_picture"):
        return await llm.ask_model(model, modeldefaults.reads_effort(model), messages=messages, max_tokens=8000,
                                   org_id=who.org_id or None)


def _look(messages: list, ds: dict):
    """The eyes' answer: on the owner's own plan while it has room, waiting (`ai.PlanBusy`) while it has not and
    never paying instead; with no plan here, or for somebody else's memory, the per-use API."""
    from .. import codex_plan, llm, modeldefaults, plan_state
    from . import ai, datasets

    owner = datasets.owner_of(ds) or {}
    model, ways = ai._reader("synapse_vision", owner, "")
    who = SimpleNamespace(user_id=str(owner.get("user_id") or ""), org_id=str(ds.get("org_id") or ""))
    if not ways:
        if ai.limited():
            ai._key_room(owner)
        if model != modeldefaults.per_use_model("synapse_vision", who.org_id or None):
            return ai.run(_ask_next(model, messages, who), 120)  # the first company's key failed a moment ago
        try:
            return ai.run(llm.ask("synapse_vision", messages=messages, max_tokens=8000, who=who,
                                  purpose="synapse_picture", read_only=True), 120)
        except Exception as exc:
            other = ai.next_key("synapse_vision", owner, model, exc)
            if not other:
                raise
            return ai.run(_ask_next(other, messages, who), 120)
    said = {"purpose": "synapse_picture", "org_id": who.org_id, "user_id": who.user_id}
    why = "no plan can be asked here now"
    for way in ways:
        provider = plan_state.CODEX if way == ai.CODEX_BACKEND else plan_state.CLAUDE
        try:
            ai.run(plan_state.look(provider), 60)
            full = plan_state.room(provider)
            if full:
                raise ai.PlanBusy(full)
            ai._plan_room("synapse_vision", way)
            with ai._PLAN_AT_ONCE[way]:
                if way == ai.CODEX_BACKEND:
                    return ai.run(codex_plan.ask(model, system="", messages=messages, timeout=170, use="synapse_vision",
                                                 effort=codex_plan.reads_level("synapse_vision"), said=said,
                                                 why="memory's reading asks it"), 200)
                return ai.run(llm.ask_claude_code(model, modeldefaults.reads_effort(model), messages=messages,
                                                  timeout=170, use="synapse_vision", said=said, codex=False), 200)
        except (ai.PlanBusy, llm.Cannot) as exc:
            why = str(exc)
    raise ai.PlanBusy(why)


def read(ds: dict, item: dict, trace=None) -> dict:
    """Read one picture into words with Synapse's eyes. Returns {"ok", "text", "model", "why"}."""
    from .. import llm

    ext = str((item.get("meta") or {}).get("file_type") or "").lower()
    path = _path(item)
    if not os.path.isfile(path):
        return {"ok": False, "why": "the picture is not in the workspace any more"}
    pic = _picture(path, ext)
    if pic is None:
        return {"ok": False, "why": f"a .{ext} picture that could not be opened here"}
    data, media = pic
    began = time.time()
    messages = [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
        {"type": "text", "text": PROMPT + f"\n\nIts file: {item.get('title') or ''}"}]}]
    try:
        got = _look(messages, ds)
        ended = (getattr(got, "usage", None) or {}).get("stop_reason") or ""
        if ended or not str(getattr(got, "text", "") or "").strip():
            # Cut off, refused or empty: asked once more, and never kept as what the picture shows.
            log.info("the picture %s had no whole answer (%s); asked once more", item.get("id"), ended or "empty")
            got = _look(messages, ds)
            ended = (getattr(got, "usage", None) or {}).get("stop_reason") or ""
    except llm.Cannot as exc:
        return {"ok": False, "why": f"Synapse's eyes are not set up: {exc}"}
    text = "" if ended else str(getattr(got, "text", "") or "").strip()
    model = str(getattr(got, "model", "") or "")
    if trace is not None:
        trace.call(kind="generate", purpose="picture", backend="llm", model=model,
                   ms=int((time.time() - began) * 1000), items=[item["id"]], ok=bool(text))
    if not text:
        return {"ok": False, "again": True,
                "why": "the model's answer was not whole" if ended else "the model said nothing about it"}
    return {"ok": True, "text": text, "model": model}


def into_item(ds: dict, item: dict, trace, s) -> dict:
    """Read the picture and make its words the item's text, so the rest of the item's reading goes on as for any
    other item. Returns what happened; on any failure the item stays filed by its name."""
    from . import ingest

    with trace.step("picture", "A picture read into words by Synapse's eyes (217-02)") as st:
        got = read(ds, item, trace)
        st.data.update({k: v for k, v in got.items() if k != "text"})
        if not got.get("ok"):
            if got.get("again"):
                # Filed by its name meanwhile, and looked at again on the next nights (`backfill`).
                db.run("UPDATE synapse.item SET meta = jsonb_set(meta - 'picture_tried', '{picture_failed}', "
                       "to_jsonb(coalesce((meta->>'picture_failed')::int, 0) + 1)) WHERE id = %s", (item["id"],))
            return got
        head = str(item.get("body") or item.get("raw") or "").strip()
        body = f"{head}\n\nWhat the picture shows (read by Synapse's eyes, {got['model']}):\n{got['text']}"
        meta = dict(item.get("meta") or {})
        for k in ("by_name", "picture_failed", "picture_tried"):
            meta.pop(k, None)
        meta["picture_read"] = {"model": got["model"], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        db.run("UPDATE synapse.item SET raw = %s, body = %s, meta = %s::jsonb WHERE id = %s",
               (body, body, Json(meta), item["id"]))
        n = ingest.write_passages(ds["id"], item["id"], item.get("title") or "", body, s)
        st.data.update({"words": len(got["text"].split()), "passages": n})
        item.update(raw=body, body=body, meta=meta)
    return {"ok": True, "passages": n}


def backfill(ds: dict, *, most: int = PER_NIGHT) -> dict:
    """Pictures kept before Synapse could see, read again on the backfill lane, oldest first: `most` a night."""
    from . import ingest

    if ds.get("frozen") or most <= 0:
        return {"queued": 0}
    rows = db.rows("SELECT id FROM synapse.item WHERE dataset_id = %s AND deleted_at IS NULL AND source = 'rouh-file' "
                   "AND kind = 'file' AND meta @> '{\"by_name\": true}'::jsonb AND lower(meta->>'file_type') = ANY(%s) "
                   "AND NOT (meta ? 'picture_tried') AND coalesce((meta->>'picture_failed')::int, 0) < 3 ORDER BY stored_at LIMIT %s",
                   (ds["id"], list(READS), int(most)))
    for r in rows:
        db.run("UPDATE synapse.item SET meta = meta || '{\"picture_tried\": true}'::jsonb WHERE id = %s", (r["id"],))
        ingest.enqueue(ds["id"], "ingest", item_id=r["id"], priority=8, lane="backfill")
    return {"queued": len(rows)}
