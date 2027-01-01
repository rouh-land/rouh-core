"""The requests for pictures and clips, and their answers, written down without the pictures.

OpenAI's pictures, and fal's pictures and queue: what was asked with the files left out, and what came
back as sizes and counts. The pictures themselves are kept in the chat's own files.
"""
from __future__ import annotations

import json

from .llmlog_events import _events


def _image_request(body: bytes, content_type: str) -> dict:
    """What a picture was asked for with, without the pictures handed in.

    A new picture is asked for in JSON. One made from another goes up as a
    form, with the picture and its mask as files: those are kept as their
    names and sizes, because they are the person's own and already on disk,
    and the rest is kept as it was sent.
    """
    if not body:
        return {}
    if body.lstrip()[:1] == b"{":
        try:
            said = json.loads(body)
        except ValueError:
            return {}
        return said if isinstance(said, dict) else {}
    boundary = ""
    for part in str(content_type or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name.lower() == "boundary":
            boundary = value.strip('"')
    if not boundary:
        return {}
    out: dict = {}
    for chunk in body.split(b"--" + boundary.encode()):
        head, _, value = chunk.partition(b"\r\n\r\n")
        if not value:
            continue
        value = value[:-2] if value.endswith(b"\r\n") else value
        heads = head.decode("utf-8", "replace")
        field = ""
        for piece in heads.replace("\r\n", ";").split(";"):
            key, _, said = piece.strip().partition("=")
            if key == "name":
                field = said.strip('"')
                break
        if not field:
            continue
        field = field[:-2] if field.endswith("[]") else field
        if "filename=" in heads:
            out.setdefault(field + "_files", []).append({"bytes": len(value)})
        else:
            out[field] = value.decode("utf-8", "replace")
    for key in ("n", "partial_images", "output_compression"):
        if isinstance(out.get(key), str) and out[key].isdigit():
            out[key] = int(out[key])
    if out.get("stream") in ("true", "false"):
        out["stream"] = out["stream"] == "true"
    return out


def _fal_request(body: bytes, endpoint: str) -> dict:
    """What a picture was asked of fal with, without the pictures handed in.

    The pictures go up as `data:` addresses in `image_urls`, megabytes each and
    the person's own, already kept in the chat's files: each is kept as its
    type and length. The model is the path it was asked at.
    """
    try:
        said = json.loads(body) if body else {}
    except ValueError:
        said = {}
    said = said if isinstance(said, dict) else {}
    urls = said.get("image_urls")
    if isinstance(urls, list):
        said["image_urls"] = [{"type": str(u).split(";", 1)[0].removeprefix("data:"),
                               "bytes": len(str(u)) * 3 // 4} if str(u).startswith("data:")
                              else str(u) for u in urls]
    said["model"] = str(endpoint or "").strip("/")
    return said


def read_fal_images(raw: bytes) -> tuple[dict, dict | None]:
    """fal's answer to a picture, without the pictures, and its error.

    fal answers with the pictures' addresses (or, asked for them, the pictures
    as `data:` addresses) and their sizes, and says nothing of tokens: a
    picture is priced by the picture (`costs.fal_image_cost`), so the count of
    them is the usage written down.
    """
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        body = json.loads(text) if text else {}
    except ValueError:
        return {}, {"type": "unreadable", "message": text[:500]}
    if not isinstance(body, dict):
        return {}, {"type": "unreadable", "message": text[:500]}
    if "detail" in body and not body.get("images"):
        detail = body["detail"]
        if isinstance(detail, list):
            detail = "; ".join(str(d.get("msg") if isinstance(d, dict) else d) for d in detail)
        return {}, {"type": "fal_error", "message": str(detail)[:2000]}
    pictures = []
    for one in body.get("images") or []:
        if isinstance(one, dict):
            pictures.append({"type": "image", "width": one.get("width"), "height": one.get("height"),
                             "content_type": one.get("content_type") or "",
                             "bytes": (len(str(one.get("url") or "")) * 3 // 4
                                       if str(one.get("url") or "").startswith("data:") else 0)})
    out = {"model": "", "stop_reason": "completed" if pictures else "", "content": pictures,
           "text": str(body.get("description") or "")}
    if pictures:
        out["usage"] = {"images": len(pictures)}
    return out, None


def is_fal_submit(raw: bytes) -> bool:
    """Whether fal's answer is its queue's to a submit (a request's id), not a picture's."""
    try:
        body = json.loads(raw.decode("utf-8", errors="replace") or "null")
    except ValueError:
        return False
    return isinstance(body, dict) and bool(body.get("request_id")) and not body.get("images")


def read_fal_submit(raw: bytes, status: int | None = None) -> tuple[dict, dict | None]:
    """fal's answer to a submit: the id of the request in its queue, or why it was refused."""
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        body = json.loads(text) if text else {}
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    if (status or 200) >= 400 or not body.get("request_id"):
        detail = body.get("detail")
        if isinstance(detail, list):
            detail = "; ".join(str(d.get("msg") if isinstance(d, dict) else d) for d in detail)
        said = str(detail or body.get("error") or body.get("message") or text[:500] or "no answer")
        return {}, {"type": "fal_refused", "message": said}
    return {"id": str(body["request_id"]), "stop_reason": "queued", "content": []}, None


def read_openai_images(raw: bytes) -> tuple[dict, dict | None]:
    """OpenAI's answer to a picture, without the picture, and its error.

    The pictures are base64 in the answer, and a few megabytes each, and they
    are kept where every picture is kept, in the chat's own files
    (`rouh/imaging.py`). What is written down is what the columns want: the
    usage as it came, the model, and each picture's size, quality and length;
    the rough previews of a streamed one are counted.
    """
    text = raw.decode("utf-8", errors="replace")
    stripped = text.lstrip()
    pictures: list[dict] = []
    usage: dict = {}
    error = None
    previews = 0
    said: list[str] = []

    def keep(one: dict, whole: dict) -> None:
        data = str(one.get("b64_json") or "")
        pictures.append({"type": "image", "size": whole.get("size") or one.get("size") or "",
                         "quality": whole.get("quality") or one.get("quality") or "",
                         "output_format": whole.get("output_format")
                         or one.get("output_format") or "",
                         "bytes": len(data) * 3 // 4})
        if one.get("revised_prompt"):
            said.append(str(one["revised_prompt"]))

    if stripped.startswith("{"):
        try:
            body = json.loads(stripped)
        except ValueError:
            return {}, {"type": "unreadable", "message": stripped[:500]}
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            return {}, body["error"]
        body = body if isinstance(body, dict) else {}
        for one in body.get("data") or []:
            if isinstance(one, dict):
                keep(one, body)
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
    else:
        for event in _events(text):
            kind = str(event.get("type") or "")
            if kind.endswith("partial_image"):
                previews += 1
            elif kind.endswith(".completed"):
                keep(event, event)
                if isinstance(event.get("usage"), dict):
                    usage = event["usage"]
            elif kind == "error" or isinstance(event.get("error"), dict):
                inner = event.get("error") if isinstance(event.get("error"), dict) else event
                error = {"type": str(inner.get("code") or inner.get("type") or "error"),
                         "message": str(inner.get("message") or "")}
    out = {"model": "", "stop_reason": "completed" if pictures else "",
           "content": pictures, "text": "\n\n".join(said), "previews": previews}
    if usage:
        out["usage"] = usage
    return out, error
