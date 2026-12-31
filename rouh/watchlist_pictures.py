"""The pictures the watch list keeps: each title's poster and each service's logo, in the data directory.

Each is fetched once and served from Rouh's own address, so the page asks nothing of another site.
A picture is a nicety: one that cannot be had or saved is left out, and never stops a title being added.
"""
from __future__ import annotations

import logging
import os
import re
import secrets
from pathlib import Path

from .watchlist_kinds import Unreachable, _get
from .watchlist_lookup import JUSTWATCH_IMAGES, _http

log = logging.getLogger("rouh.watchlist")

POSTER_MOST = 4_000_000


def _data_dir() -> Path:
    from .config import config

    return Path(config.data_dir)


def _poster_dir(who) -> Path:
    safe = lambda s: re.sub(r"[^A-Za-z0-9_-]", "_", str(s))[:80] or "_"  # noqa: E731
    return _data_dir() / "watchlist" / safe(who.org_id) / safe(who.user_id)


def poster_path(who, number) -> tuple[Path, str] | None:
    """The poster's file of one title, and its type, or None when it has none."""
    item = _get(who, number)
    if not item.poster:
        return None
    path = _poster_dir(who) / Path(item.poster).name
    if not path.is_file():
        return None
    kind = {"png": "image/png", "webp": "image/webp"}.get(path.suffix.lstrip(".").lower(), "image/jpeg")
    return path, kind


def _fetch_poster(who, url: str) -> str:
    """Download a poster into the person's folder; its file name, or "" when it could not be had."""
    if not url or not url.startswith(("http://", "https://")):
        return ""
    try:
        r = _http(url, accept="image/*", raw=True)
    except Unreachable as exc:
        log.info("a poster could not be fetched: %s", exc)
        return ""
    if r is None:
        return ""
    kind = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
    ext = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp"}.get(kind)
    body = r.content
    if not ext or not body or len(body) > POSTER_MOST:
        return ""
    name = f"{secrets.token_hex(8)}.{ext}"
    try:
        folder = _poster_folder(who)
        (folder / name).write_bytes(body)
        _hand_to_owner(folder / name)
    except OSError as exc:
        # A poster is a nicety: a folder Rouh cannot write must never stop a title being added.
        log.warning("a poster could not be saved, so the title is kept without one: %s", exc)
        return ""
    return name


def _hand_to_owner(path: Path) -> None:
    """When run as root (a command in a shell of the core), give what it made to the data folder's owner.

    The server runs as that owner; a poster folder left root's could not be written by it again
    (28 November 2026: every add answered 500 after the first title was brought over by hand)."""
    if os.geteuid() != 0:
        return
    try:
        top = _data_dir().stat()
        if top.st_uid != 0:
            os.chown(path, top.st_uid, top.st_gid)
    except OSError as exc:
        log.warning("could not hand %s to the data folder's owner: %s", path, exc)


def _poster_folder(who) -> Path:
    """The person's poster folder, made if it is not there, each new level the data folder owner's."""
    folder = _poster_dir(who)
    top = _data_dir()
    level = top
    for part in folder.relative_to(top).parts:
        level = level / part
        if not level.is_dir():
            level.mkdir(exist_ok=True)
        _hand_to_owner(level)
    return folder
_LOGO_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,60}$")


def _logo_dir() -> Path:
    return _data_dir() / "watchlist" / "_logos"


def logo_path(name: str) -> Path | None:
    """A service's logo, kept here, by its JustWatch name ("netflix"), or None."""
    name = str(name or "")
    if not _LOGO_NAME.match(name):
        return None
    path = _logo_dir() / f"{name}.png"
    return path if path.is_file() else None


def _fetch_logos(rows) -> None:
    """Every logo not kept yet, fetched once; one that cannot be had is left out (the page names the service)."""
    want = {r["logo"]: r["icon"] for r in rows if r.get("logo") and r.get("icon")}
    for name, icon in want.items():
        if logo_path(name) is not None or not icon.startswith("/icon/"):
            continue
        try:
            r = _http(JUSTWATCH_IMAGES + icon, accept="image/*", raw=True)
        except Unreachable as exc:
            log.info("a service's logo could not be fetched: %s", exc)
            continue
        if r is None or not r.content or len(r.content) > 400_000 or not r.content.startswith(b"\x89PNG"):
            continue
        try:
            folder = _logo_dir()
            if not folder.is_dir():
                folder.mkdir(parents=True, exist_ok=True)
                _hand_to_owner(folder.parent)
                _hand_to_owner(folder)
            (folder / f"{name}.png").write_bytes(r.content)
            _hand_to_owner(folder / f"{name}.png")
        except OSError as exc:
            log.warning("a service's logo could not be saved: %s", exc)
