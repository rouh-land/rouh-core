"""Where an upload from Notion is kept (`rouh/notion_import.py`): a folder of its own in the data directory, in no
backup (`bundle.SKIP`), with nothing in it that can be read without a key.

    notion-imports/<uid>/key          the upload's key, sealed with this Rouh's
    notion-imports/<uid>/file.key     the key of the file as it came: this Rouh's to open until it has been gone
                                      through, and sealed for the lock from then on
    notion-imports/<uid>/file/<n>     the file as it came, a part at a time
    notion-imports/<uid>/items/…/<n>  one thing out of it, under a key of its own

**Nothing of it is ever on the disk in plain**, not even while it is gone through. And because a key that is gone opens
nothing, deleting the folder also ends what a database backup still holds of it. The names inside an export are never
used as paths: everything is kept under a number."""
from __future__ import annotations

import base64
import io
import os
import re
import shutil
import struct
import tempfile

#: The size of the pieces a file arrives in and is kept in.
PART = 8 * 1024 * 1024
#: The size of the pieces one thing out of it is kept in.
FRAME = 1024 * 1024
FOLDER = "notion-imports"
UID = re.compile(r"[a-z0-9]{20}")


def new_key() -> bytes:
    return os.urandom(32)


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def unb64(said: str) -> bytes:
    return base64.urlsafe_b64decode(said + "=" * (-len(said) % 4))


def shut(key: bytes, about: str, plain: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    iv = os.urandom(12)
    return iv + AESGCM(key).encrypt(iv, plain, about.encode())


def unshut(key: bytes, about: str, kept: bytes) -> bytes:
    """What `shut` put away. Raises `cryptography.exceptions.InvalidTag` for another key, place or content."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    return AESGCM(key).decrypt(kept[:12], kept[12:], about.encode())


def root() -> str:
    from rouh.config import config

    return os.path.join(config.data_dir, FOLDER)


def _write(path: str, body: bytes) -> None:
    """Whole or not at all, and readable by this Rouh alone."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))   # made 0600
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(body)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


class Store:
    """One upload's folder."""

    def __init__(self, uid: str):
        if not UID.fullmatch(uid):
            raise ValueError("There is no such upload.")
        self.uid, self.dir = uid, os.path.join(root(), uid)

    def path(self, *names: str) -> str:
        return os.path.join(self.dir, *names)

    # ---- its keys ----

    def make(self) -> None:
        from rouh import encryption

        for name in ("key", "file.key"):
            _write(self.path(name), encryption.box().seal(b64(new_key())).encode())

    def key(self, name: str = "key") -> bytes:
        """Raises `encryption.CannotOpen` once the file's own key is behind the lock."""
        from rouh import encryption

        with open(self.path(name), encoding="ascii") as fh:
            return unb64(encryption.box().open_(fh.read()))

    def lock_file(self, sealed: str) -> None:
        """Lay the locked key beside the open one: `turn` puts it in its place once the rows are kept."""
        _write(self.path("file.key.next"), sealed.encode())

    def turn(self) -> None:
        """From here on the file as it came is its owner's to open."""
        try:
            os.replace(self.path("file.key.next"), self.path("file.key"))
        except FileNotFoundError:
            pass

    # ---- the link it is fetched from, for only so long ----

    def keep_link(self, url: str, tag: str = "") -> None:
        """The link, and what Notion calls the file it gave, by which a broken download goes on."""
        from rouh import encryption

        _write(self.path("link"), encryption.box().seal(f"{url}\n{tag}").encode())

    def link(self) -> tuple[str, str]:
        from rouh import encryption

        try:
            with open(self.path("link"), encoding="ascii") as fh:
                url, tag = encryption.box().open_(fh.read()).split("\n", 1)
        except FileNotFoundError:
            return "", ""
        return url, tag

    def drop_link(self) -> None:
        try:
            os.unlink(self.path("link"))
        except FileNotFoundError:
            pass

    # ---- the file as it comes ----

    def have(self) -> list[int]:
        try:
            return sorted(int(n) for n in os.listdir(self.path("file")) if n.isdigit())
        except FileNotFoundError:
            return []

    def put_part(self, n: int, body: bytes, where: str = "file") -> None:
        _write(self.path(where, str(n)), shut(self.key("file.key"), f"{self.uid} {where} {n}", body))

    def part(self, key: bytes, n: int, where: str = "file") -> bytes:
        with open(self.path(where, str(n)), "rb") as fh:
            return unshut(key, f"{self.uid} {where} {n}", fh.read())

    def whole(self, size: int, where: str = "file") -> io.BufferedReader:
        return io.BufferedReader(_Parts(self, size, where), 256 * 1024)

    def put_whole(self, src, where: str) -> int:
        """Keep everything `src` gives as `whole` reads it, and say how much it was."""
        n = size = 0
        while body := src.read(PART):
            self.put_part(n, body, where)
            n, size = n + 1, size + len(body)
        return size

    def drop(self, where: str) -> None:
        shutil.rmtree(self.path(where), ignore_errors=True)

    # ---- the things out of it ----

    def _item(self, n: int) -> str:
        return self.path("items", str(n // 1000), str(n))

    def put_item(self, n: int, key: bytes, src) -> int:
        """Keep one thing, read from `src`, under its own key. Each piece is bound to its place, and the last says so."""
        path = self._item(n)
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        size, k = 0, 0
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as out:
            body = src.read(FRAME)
            while True:
                after = src.read(FRAME) if len(body) == FRAME else b""
                kept = shut(key, f"{self.uid}:{n}:{k}:{0 if after else 1}", body)
                out.write(struct.pack(">I", len(kept)) + kept)
                size, k = size + len(body), k + 1
                if not after:
                    return size
                body = after

    def item(self, n: int, key: bytes):
        """One thing, a piece at a time, for somebody who has its key."""
        k = 0
        with open(self._item(n), "rb") as fh:
            head = fh.read(4)
            while head:
                kept, head = fh.read(struct.unpack(">I", head)[0]), fh.read(4)
                yield unshut(key, f"{self.uid}:{n}:{k}:{0 if head else 1}", kept)
                k += 1

    def pieces(self, n: int, most: int) -> tuple[list[bytes], bool]:
        """The first `most` pieces of one thing as they are kept, and whether there are more."""
        out = []
        try:
            with open(self._item(n), "rb") as fh:
                while (head := fh.read(4)) and len(out) < most:
                    out.append(fh.read(struct.unpack(">I", head)[0]))
        except FileNotFoundError:
            head = b""
        return out, bool(head)

    def no_item(self, n: int) -> None:
        if os.path.exists(self._item(n)):
            os.unlink(self._item(n))

    def delete(self) -> None:
        """The keys first: from that moment nothing of it can be read, however long the rest takes to go."""
        for name in ("link", "key", "file.key", "file.key.next"):
            try:
                os.unlink(self.path(name))
            except FileNotFoundError:
                pass
        if os.path.isdir(self.dir):
            shutil.rmtree(self.dir)


class _Parts(io.RawIOBase):
    """The kept parts read as the one file they were, from any place in it."""

    def __init__(self, store: Store, size: int, where: str):
        self.store, self.size, self.where, self.at = store, size, where, 0
        self._key, self._n, self._body = store.key("file.key"), -1, b""

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.at

    def seek(self, to: int, whence: int = 0) -> int:
        self.at = max(0, to + (0 if whence == 0 else self.at if whence == 1 else self.size))
        return self.at

    def readinto(self, into) -> int:
        if self.at >= self.size:
            return 0
        n, off = divmod(self.at, PART)
        if n != self._n:
            self._body, self._n = self.store.part(self._key, n, self.where), n
        got = self._body[off:off + len(into)]
        into[:len(got)] = got
        self.at += len(got)
        return len(got)
