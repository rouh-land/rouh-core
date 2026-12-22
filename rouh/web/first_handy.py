"""Night 81's twenty handy genes for the first hours, over the web (`rouh/first_handy.py`).

``POST /api/first-handy`` ``{switch, event, detail}``: one of them was used, as the page saw it.
``GET /api/first-handy/files?chat=<id>``: every file of a chat in one zip (files_all).
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest, StreamingHttpResponse

from rouh import first_handy

from .common import answer, body_of, only, refuse, who


@only("POST")
async def used(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("sign in", 401)
    body = body_of(request)
    switch = str(body.get("switch") or "")
    if switch not in first_handy.GENES:
        return refuse("That is not one of night 81's genes.", 400)
    if not await sync_to_async(first_handy.used)(me, switch, str(body.get("event") or ""),
                                                 str(body.get("detail") or "")):
        return refuse("That is switched off.", 404)
    return answer({"ok": True})


@only("GET")
async def files(request: HttpRequest):
    """A chat's files as one zip, only those kept for the person asking (`first_handy.zip_of`)."""
    from .views import _rt

    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(first_handy.on)(me, "files_all"):
        return refuse("That is switched off.", 404)
    try:
        out, many = await sync_to_async(first_handy.zip_of)(me, _rt().files, str(request.GET.get("chat") or ""))
    except first_handy.TooMuch:
        return refuse("These files are more than 300 MB together. Download them one at a time.", 413)
    if not many:
        out.close()
        return refuse("There is no file of yours in this chat.", 404)

    async def parts():
        try:
            while True:
                part = await sync_to_async(out.read)(256 * 1024)
                if not part:
                    return
                yield part
        finally:
            out.close()

    response = StreamingHttpResponse(parts(), content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="files from Rouh.zip"'
    response["Cache-Control"] = "no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


__all__ = ["files", "used"]
