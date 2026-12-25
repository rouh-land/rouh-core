"""A file for the person's own browser, from an app whose window cannot save one (`rouh/filelinks.py`).

Rouh for Mac up to 0.5.29 has no downloads (`macSave`, app/new_here.js), and hands to the browser only what is on
another host: so the page asks here for this Rouh's other address, and hands over a file that has no link of its
own yet for one that carries its credential.

``GET /api/app-file``, signed in: ``{at}``, another of this Rouh's own addresses, "" where it has only the one.
``POST /api/app-file?name=<name>`` with the file as its body: ``{at, href}``, the link good for ten minutes.
``GET /files/kept/<token>/<name>``: that file, as a download. Open at the gate; the token is the credential.
"""
from __future__ import annotations

import asyncio
import mimetypes
import os
import re
import secrets

from asgiref.sync import sync_to_async
from django.http import HttpRequest, HttpResponse
from django.utils.http import content_disposition_header

from rouh import filelinks, pages, relay

from .comments import NO_STORE
from .common import answer, file_response, only, refuse, who


def _keep(request: HttpRequest, key: str) -> bool:
    """The body, written down as it comes; False when it is more than one may hold."""
    folder = filelinks.kept_folder()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    filelinks.kept_tidy()
    size, path = 0, folder / key
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        while part := request.read(1 << 20):
            size += len(part)
            if size > filelinks.KEPT_MOST:
                break
            out.write(part)
    if size > filelinks.KEPT_MOST:
        path.unlink(missing_ok=True)
        return False
    return True


def _at(request: HttpRequest) -> str:
    """This Rouh's address that is not the one asked on, one on the relay before any other: that one is
    seen to answer from outside, where an address in the settings may be an old one."""
    others = relay.hop_chain(f"{request.scheme}://{request.get_host()}")
    return next((a for a in others if relay.is_address(relay._host_of(a))), others[0] if others else "").rstrip("/")


@only("GET", "POST")
async def keep(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    at = await sync_to_async(_at)(request)
    if request.method != "POST" or not at:
        return answer({"at": at}, headers=NO_STORE)
    name = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', " ", request.GET.get("name") or "").strip(" .")[:120] or "From Rouh"
    key = secrets.token_hex(16)
    if not await asyncio.to_thread(_keep, request, key):
        return refuse("This file is more than 300 MB. Open this Rouh in your browser and save it there.", 413)
    # Gone once its link is, even when no other file comes after it.
    asyncio.get_running_loop().call_later(filelinks.KEPT_LASTS + 5, filelinks.kept_tidy)
    return answer({"at": at, "href": filelinks.kept_link(me, key, name)}, headers=NO_STORE)


@only("GET")
async def kept(request: HttpRequest, token: str, name: str = ""):
    from .views import _rt

    def no(words: str):
        return HttpResponse(words, status=404, content_type="text/plain; charset=utf-8", headers=pages.HEADERS)

    try:
        said = filelinks.kept_read(token)
    except filelinks.Refused as exc:
        return no(str(exc))
    me = await sync_to_async(_rt().tenancy.identity_of)(said["u"])
    path = filelinks.kept_folder() / said["k"]
    if me is None or me.org_id != said["o"] or not path.is_file():
        return no("Not found.")
    response = file_response(str(path), mimetypes.guess_type(said["n"])[0] or "application/octet-stream")
    for header, value in pages.HEADERS.items():
        response[header] = value
    response["Content-Disposition"] = content_disposition_header(True, said["n"])
    return response


__all__ = ["keep", "kept"]
