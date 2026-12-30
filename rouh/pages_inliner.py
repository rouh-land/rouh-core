"""The files kept beside a page, put into it as it is sent.

What each kind of reference may be given, and `with_files`, which reads a
page's markup once and swaps every file it names for a ``data:`` address
holding it, or for an address of the file's own where the caller has one to
give. The head of `pages.py` says why, and what is left alone.

`pages` imports this module at its top, so what another module reads of it is
reached as `pages.<name>`. How much may be put in is said there, beside the
largest file served (`pages.INLINE_FILE_MAX`, `pages.INLINE_PAGE_MAX`), and
those two and `pages.check` are read from there each time they are used.
"""
from __future__ import annotations

import base64
import html
import json
import logging
import os
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote

from .pages_reading import TYPES, _read_upto
from .workspace import Refused

log = logging.getLogger("rouh.pages")

#: What each kind of reference may be given. A reference only ever becomes
#: what the browser would have used it as, so a page can never take in another
#: page, a PDF, or a script under a picture's name.
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
IN_CSS = PICTURES + (".woff2",)
#: A video or a sound, which is only ever named by its own address, never put
#: into a page: a `<video>`, `<audio>` or `<source>` src. The player asks for it
#: a piece at a time (`Range`), which is how Safari plays one at all.
MEDIA = (".mp4", ".webm", ".mp3")
#: A `<track>`'s subtitles, which are small and are put in: the browser loads
#: subtitles only from the page's own origin, and a data: address counts as one.
SUBTITLES = (".vtt",)
#: What a plain link in a framed page may be given the address of its own for,
#: opened in a tab of its own (`follow_script`): a video, a sound or subtitles.
#: Never put in: a link to a data: address of a whole video goes nowhere.
LINKED_FILES = MEDIA + SUBTITLES + (".srt",)
#: Everything that may be fetched by an address of its own (`picturelinks`).
BY_ADDRESS = PICTURES + LINKED_FILES

#: What a plain link in a page never names as a working file: a page, which
#: opens as the page it is. Every other file a link names beside the page - a
#: `.zip`, a `.docx`, a `.csv`, a note - is a working file of the task, and the
#: caller of ``read(files=...)`` says what address it has, if any: for the
#: owner a download, for a kind the workspace does not already serve or read
#: (a note is read in Rouh, `frameGo` in cards.js); in a shared task, a place
#: inside the share that reads a note and downloads anything else.
#: Until 26 November 2026 none had one: the link was read as a page, and
#: Rouh answered "That page is not here any more" for step 169-15's
#: `design-recipe.zip`, to its owner and to the person the task was shared with.
NOT_DOWNLOADS = (".html", ".htm")
STYLESHEETS = (".css",)
SCRIPTS = (".js",)

#: A `<script>` whose type is one of these is a data block, not a script: the
#: browser never runs it or fetches its `src`. The file it names is put in, as
#: a data: address the page's own script reads out of the element.
DATA_BLOCKS = {"model/gltf-binary": (".glb",)}

#: A reference that starts with a scheme (https:, data:, mailto:) is another
#: site's or not a file at all.
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:")
_SPACE = " \t\n\r\f"
_TAG = re.compile(
    r"<!--.*?(?:-->|\Z)"                                     # a comment, left as it is
    r"|<(?P<name>[A-Za-z][A-Za-z0-9:-]*)"                    # a start tag
    r"(?P<attrs>(?:[^>\"']|\"[^\"]*\"|'[^']*')*)>",
    re.DOTALL)
_ATTR = re.compile(
    r"(?P<name>[^\s\"'>/=]+)"
    r"(?:\s*=\s*(?P<value>\"(?P<dq>[^\"]*)\"|'(?P<sq>[^']*)'|(?P<uq>[^\s\"'=<>`]+)))?")
_CSS_URL = re.compile(
    r"/\*.*?(?:\*/|\Z)"                                      # a comment, left as it is
    r"|url\(\s*(?:\"(?P<dq>[^\"\\\n]*)\"|'(?P<sq>[^'\\\n]*)'|(?P<uq>[^\"'()\\\s]*))\s*\)",
    re.DOTALL | re.IGNORECASE)
#: A <base> sends every relative reference somewhere else, so such a page is
#: left as it is.
_BASE = re.compile(r"<base\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*\bhref\s*=", re.IGNORECASE)
#: Elements whose content is not markup. It is passed on as it is, except that
#: a <style>'s own url()s are put in.
_IMPORT = re.compile(
    r"(?P<lead>\b(?:from|import)\s*\(?\s*)(?P<q>[\"'])(?P<spec>[^\"'\\\n]+)(?P=q)")
#: A module's static and dynamic imports: `import x from "./a.js"`,
#: `export {y} from "./b.js"`, `import "./c.js"` and `import("./d.js")`. Only a
#: specifier that names a file of the page's own task is ever changed.

_RAW_END = {name: re.compile(rf"</{name}[\s/>]", re.IGNORECASE) for name in (
    "script", "style", "textarea", "title", "xmp", "iframe", "noembed", "noframes", "noscript")}


def _value(attr: re.Match) -> str:
    for group in ("dq", "sq", "uq"):
        if attr.group(group) is not None:
            return attr.group(group)
    return ""


def _script_type(found: dict) -> str:
    """A <script>'s type, lowered, from its attributes by name ("" for none)."""
    attr = found.get("type")
    if attr is None:
        return ""
    return html.unescape(_value(attr)).strip().lower()


def _candidates(srcset: str):
    """The (address, descriptors) pairs of a srcset, read as a browser reads them."""
    pos, end = 0, len(srcset)
    while pos < end:
        while pos < end and srcset[pos] in _SPACE + ",":
            pos += 1
        if pos >= end:
            return
        start = pos
        while pos < end and srcset[pos] not in _SPACE:
            pos += 1
        url, descriptor = srcset[start:pos], ""
        if url.endswith(","):
            url = url.rstrip(",")
        else:
            depth, begin = 0, pos
            while pos < end and not (srcset[pos] == "," and depth == 0):
                depth += {"(": 1, ")": -1}.get(srcset[pos], 0)
                depth = max(depth, 0)
                pos += 1
            descriptor = " ".join(srcset[begin:pos].split())
            pos += 1
        if url:
            yield url, descriptor


class _Inliner:
    """Puts the files one page names into it. One for each page sent."""

    def __init__(self, root, page: str, pictures=None, files=None) -> None:
        self.root = root
        # The address of a working file a link names, by its path (`read`), else None.
        self.files = files
        self.page = page
        self.folder = page.rsplit("/", 1)[0]
        self.total = 0
        # The address of a picture by its path, when pictures are linked rather
        # than put in (`rouh/picturelinks.py`), else None.
        self.pictures = pictures
        self.linked = 0
        # Modules put in, by their path: each one's data: address, or None
        # while it is being put in (so a cycle stops) or when it could not be.
        # One address per file, so every module importing it gets the same
        # instance, as it would from the file's own address.
        self.modules: dict[str, str | None] = {}
        # The page's import map: the exact names it maps, which stay names and
        # are resolved by the map, and its folder prefixes, longest first.
        self.bare: set[str] = set()
        self.prefixes: list[tuple[str, str]] = []
        # What each reference was found to be, for this page only: a page of 3,800 links
        # named about a hundred files, and each was checked on disk again for every link,
        # 2.1 s of the 2.5 s a step's page took on 20 December 2026.
        self._found: dict[tuple, object] = {}
        self._working: dict[tuple, str | None] = {}
        self._checked: dict[tuple, object] = {}
        self._base: Path | None = None

    def find(self, folder: str, ref: str, kinds: tuple[str, ...]):
        """``(asked, target, suffix, fragment)`` for the file ``ref`` names,
        read from ``folder``, if it may be put into this page, else None."""
        key = (folder, ref, kinds)
        if key not in self._found:
            self._found[key] = self._find(folder, ref, kinds)
        return self._found[key]

    def _find(self, folder: str, ref: str, kinds: tuple[str, ...]):
        ref = re.sub(r"[\t\n\r]", "", ref.strip(_SPACE))
        if not ref or ref[0] in "#/?\\" or _SCHEME.match(ref):
            return None
        path, _, fragment = ref.partition("#")
        path = path.split("?", 1)[0]
        if not path:
            return None
        # `../booklet.css` from a page in `pages/` is read the way the browser
        # would read it, from the folder above. Folded away before the check,
        # because the check refuses any part starting with a dot. Climbing
        # stops at the page's own task: a page shared with somebody carries
        # its task's files and never another task's.
        asked = posixpath.normpath(f"{folder}/{unquote(path)}")
        if asked == ".." or asked.startswith(("../", "/")):
            return None
        if ".." in unquote(path).split("/"):
            from .steps import task_part
            task = task_part(self.folder)
            if not asked.startswith(task + "/"):
                return None
        try:
            # The same function, and so the same rules, as a file asked for by
            # its own address: ``path`` is the address as the page wrote it.
            target = self._check(asked, path)
        except Refused:
            return None
        suffix = os.path.splitext(target.name.lower())[1]
        if suffix not in kinds or os.path.splitext(asked.lower())[1] not in kinds:
            return None
        return asked, target, suffix, fragment

    def _check(self, asked: str, path: str):
        """`check`, once for each file this page names, by however many links and from wherever."""
        from . import pages

        key = (asked, path)
        got = self._checked.get(key)
        if got is None:
            try:
                if self._base is None:
                    self._base = Path(self.root).resolve()
                got = pages.check(self.root, asked, path, base=self._base)
            except Refused as exc:
                got = exc
            self._checked[key] = got
        if isinstance(got, Refused):
            raise got
        return got

    def working_file(self, folder: str, ref: str) -> str | None:
        """The address ``self.files`` gives the working file a link names, read
        from ``folder``, or None to leave the link exactly as it was.

        Read the way ``find`` reads a reference, and climbing stops at the
        page's own task in the same way; whether the file may be had at all is
        the callable's to say, by the rules a task's files are downloaded by.
        """
        if self.files is None:
            return None
        key = (folder, ref)
        if key not in self._working:
            self._working[key] = self._working_file(folder, ref)
        return self._working[key]

    def _working_file(self, folder: str, ref: str) -> str | None:
        ref = re.sub(r"[\t\n\r]", "", ref.strip(_SPACE))
        if not ref or ref[0] in "#/?\\" or _SCHEME.match(ref):
            return None
        path = ref.partition("#")[0].split("?", 1)[0]
        if not path or path.endswith("/"):
            return None
        asked = posixpath.normpath(f"{folder}/{unquote(path)}")
        if asked == ".." or asked.startswith(("../", "/")):
            return None
        from .steps import task_part
        task = task_part(self.folder)
        if not task or not asked.startswith(task + "/"):
            return None
        suffix = os.path.splitext(asked.lower())[1]
        if not suffix or suffix in NOT_DOWNLOADS:
            return None
        try:
            return self.files(asked)
        except Exception:  # noqa: BLE001 - a link left as it was is the worst that happens
            log.exception("pages: no address for %s in %s", asked, self.page)
            return None

    def take(self, target: Path, ref: str) -> bytes | None:
        """A file's bytes, counted against the page's limits, or None past them."""
        from . import pages

        try:
            data = _read_upto(target, pages.INLINE_FILE_MAX)
        except OSError:
            return None
        if len(data) > pages.INLINE_FILE_MAX:
            log.warning("pages: %s in %s is left as a plain reference: it is %.1f MB, "
                        "and no file over %d MB is put into a page", ref, self.page,
                        target.stat().st_size / 1e6, pages.INLINE_FILE_MAX // 1_000_000)
            return None
        if self.total + len(data) > pages.INLINE_PAGE_MAX:
            log.warning("pages: %s in %s is left as a plain reference: the page already "
                        "holds %.1f MB of files, and at most %d MB is put into one page",
                        ref, self.page, self.total / 1e6, pages.INLINE_PAGE_MAX // 1_000_000)
            return None
        self.total += len(data)
        return data

    def address(self, folder: str, ref: str, kinds: tuple[str, ...],
                link: bool = False, only_link: bool = False) -> str | None:
        """A data: address holding the file ``ref`` names, read from ``folder``,
        or None to leave ``ref`` exactly as it was. With ``link``, and pictures
        linked for this page, the picture's own address instead."""
        found = self.find(folder, ref, kinds)
        if found is None:
            return None
        asked, target, suffix, fragment = found
        if link and self.pictures is not None and suffix in BY_ADDRESS:
            linked = self.pictures(asked)
            if linked:
                if suffix in PICTURES:
                    self.linked += 1
                return linked + (f"#{fragment}" if fragment else "")
        if only_link:
            # A video, or a plain link: an address of its own or nothing.
            return None
        data = self.take(target, ref)
        if data is None:
            return None
        if suffix in STYLESHEETS:
            # A style sheet's own references are read from its own folder.
            text = data.decode("utf-8", "surrogateescape")
            data = self.css(text, asked.rsplit("/", 1)[0]).encode("utf-8", "surrogateescape")
        kind = TYPES[suffix].replace(" ", "")
        encoded = base64.b64encode(data).decode("ascii")
        return f"data:{kind};base64,{encoded}" + (f"#{fragment}" if fragment else "")

    # Modules. A sandboxed page has an origin of its own, so a module it asks
    # for by address is refused (no CORS, and no sign-in), and the page stops
    # before its first line. Each module is put in as a data: address instead,
    # with its own imports put in the same way. A data: module has no folder of
    # its own, so a relative import inside it could not resolve: every one is
    # replaced by the data: address of the file it names. A name the page's
    # import map maps exactly ("three") stays a name, and the map's entry is
    # put in, so the one copy of a large library is in the page once.

    def module(self, folder: str, ref: str) -> str | None:
        """The data: address of the module ``ref`` names, read from ``folder``,
        with its own imports put in, or None to leave ``ref`` as it was."""
        found = self.find(folder, ref, SCRIPTS)
        if found is None:
            return None
        asked, target, _suffix, _fragment = found
        if asked in self.modules:
            return self.modules[asked]
        self.modules[asked] = None
        data = self.take(target, ref)
        if data is None:
            return None
        code = self.imports(data.decode("utf-8", "surrogateescape"), asked.rsplit("/", 1)[0])
        encoded = base64.b64encode(code.encode("utf-8", "surrogateescape")).decode("ascii")
        self.modules[asked] = f"data:{TYPES['.js'].replace(' ', '')};base64,{encoded}"
        return self.modules[asked]

    def imports(self, code: str, folder: str) -> str:
        """A module's text with every import of a file of this page put in.
        ``folder`` is the module's own folder."""
        def swap(found: re.Match) -> str:
            spec = found.group("spec")
            new = None
            if spec.startswith(("./", "../")):
                new = self.module(folder, spec)
            elif spec not in self.bare:
                for key, value in self.prefixes:
                    if spec.startswith(key):
                        # A mapped address is read from the page's own folder.
                        new = self.module(self.folder, value + spec[len(key):])
                        break
            if not new:
                return found.group(0)
            return found.group("lead") + found.group("q") + new + found.group("q")
        return _IMPORT.sub(swap, code)

    def importmap(self, body: str) -> str:
        """An import map with the modules it maps exactly put in. Its folder
        prefixes are kept as they are and used to put in each import that
        goes through one."""
        try:
            said = json.loads(body)
        except ValueError:
            return body
        imports = said.get("imports") if isinstance(said, dict) else None
        if not isinstance(imports, dict):
            return body
        exact = []
        for key, value in imports.items():
            if not isinstance(key, str) or not isinstance(value, str) or key[:1] in "./":
                continue
            if key.endswith("/"):
                if value.endswith("/"):
                    self.prefixes.append((key, value))
            else:
                self.bare.add(key)
                exact.append(key)
        self.prefixes.sort(key=lambda pair: -len(pair[0]))
        changed = False
        for key in exact:
            new = self.module(self.folder, imports[key])
            if new:
                imports[key], changed = new, True
        return json.dumps(said) if changed else body

    def css(self, text: str, folder: str) -> str:
        """Style sheet text with every url() it may have put in."""
        def swap(found: re.Match) -> str:
            if found.group(0).startswith("/*"):
                return found.group(0)
            ref = next(g for g in (found.group("dq"), found.group("sq"), found.group("uq"))
                       if g is not None)
            new = self.address(folder, ref, IN_CSS)
            return f'url("{new}")' if new else found.group(0)
        return _CSS_URL.sub(swap, text)

    def srcset(self, value: str) -> str | None:
        parts, changed = [], False
        for url, descriptor in _candidates(value):
            new = self.address(self.folder, url, PICTURES, link=True)
            if new:
                url, changed = new, True
            parts.append(f"{url} {descriptor}" if descriptor else url)
        return ", ".join(parts) if changed else None

    def attrs(self, tag: str, attrs: str) -> str:
        """A start tag's attributes, with the files they name put in."""
        found: dict[str, re.Match] = {}
        for attr in _ATTR.finditer(attrs):
            # As in a browser, the first of a repeated attribute is the one used.
            found.setdefault(attr.group("name").lower(), attr)
        swaps: list[tuple[re.Match, str]] = []

        def one(name: str, kinds: tuple[str, ...], link: bool = False,
                only_link: bool = False) -> None:
            attr = found.get(name)
            if attr is not None and attr.group("value"):
                new = self.address(self.folder, html.unescape(_value(attr)), kinds, link,
                                   only_link)
                if new:
                    swaps.append((attr, new))

        def srcset() -> None:
            attr = found.get("srcset")
            if attr is not None and attr.group("value"):
                new = self.srcset(html.unescape(_value(attr)))
                if new:
                    swaps.append((attr, new))

        before = self.linked
        if tag == "img":
            one("src", PICTURES, link=True)
            srcset()
        elif tag == "source":
            srcset()
            one("src", MEDIA, link=True, only_link=True)
        elif tag in ("video", "audio"):
            one("src", MEDIA, link=True, only_link=True)
            one("poster", PICTURES, link=True)
        elif tag == "track":
            one("src", SUBTITLES)
        elif tag == "a":
            one("href", LINKED_FILES, link=True, only_link=True)
            attr = found.get("href")
            if not swaps and attr is not None and attr.group("value"):
                new = self.working_file(self.folder, html.unescape(_value(attr)))
                if new:
                    swaps.append((attr, new))
        elif tag == "image":
            one("href", PICTURES, link=True)
            one("xlink:href", PICTURES, link=True)
        elif tag == "link":
            rel = found.get("rel")
            words = html.unescape(_value(rel)).lower().split() if rel is not None else []
            if "stylesheet" in words and "alternate" not in words:
                one("href", STYLESHEETS)
        elif tag == "script":
            kind = _script_type(found)
            if kind == "module":
                attr = found.get("src")
                if attr is not None and attr.group("value"):
                    new = self.module(self.folder, html.unescape(_value(attr)))
                    if new:
                        swaps.append((attr, new))
            elif kind in DATA_BLOCKS:
                one("src", DATA_BLOCKS[kind])
            else:
                one("src", SCRIPTS)
        style = found.get("style")
        if style is not None and style.group("value"):
            text = html.unescape(_value(style))
            new = self.css(text, self.folder)
            if new != text:
                swaps.append((style, new))
        if not swaps:
            return attrs
        out, pos = [], 0
        for attr, new in sorted(swaps, key=lambda swap: swap[0].start("value")):
            out.append(attrs[pos: attr.start("value")])
            out.append('"' + new.replace("&", "&amp;").replace('"', "&quot;") + '"')
            pos = attr.end("value")
        out.append(attrs[pos:])
        done = "".join(out)
        if tag == "img" and self.linked > before:
            # A linked picture is fetched when it is near the screen, not all
            # at once before the first draw, unless the page says otherwise.
            # Before a closing slash, so `<img ... />` stays one.
            more = ""
            if "loading" not in found:
                more += ' loading="lazy"'
            if "decoding" not in found:
                more += ' decoding="async"'
            if more:
                bare = done.rstrip()
                if bare.endswith("/"):
                    done = bare[:-1].rstrip() + more + " /"
                else:
                    done = done + more
        return done

    def walk(self, text: str) -> str:
        out: list[str] = []
        pos = 0
        while True:
            found = _TAG.search(text, pos)
            if found is None:
                out.append(text[pos:])
                return "".join(out)
            out.append(text[pos: found.start()])
            pos = found.end()
            name = found.group("name")
            if name is None:
                out.append(found.group(0))
                continue
            name = name.lower()
            out.append(text[found.start(): found.start("attrs")])
            out.append(self.attrs(name, found.group("attrs")))
            out.append(">")
            if name in _RAW_END:
                close = _RAW_END[name].search(text, pos)
                stop = close.start() if close else len(text)
                body = text[pos:stop]
                if name == "style":
                    body = self.css(body, self.folder)
                elif name == "script":
                    kind = _script_type({attr.group("name").lower(): attr for attr in
                                         reversed(list(_ATTR.finditer(found.group("attrs"))))})
                    if kind == "importmap":
                        body = self.importmap(body)
                    elif kind == "module":
                        body = self.imports(body, self.folder)
                out.append(body)
                pos = stop


def with_files(root, asked: str, page: bytes, pictures=None, files=None) -> bytes:
    """The page with every file its markup names put in, as data: addresses.

    ``asked`` is the page's path in the workspace as the route received it, so
    its references are read from that folder, as the browser would read them.
    A page with nothing to put in comes back as the very same bytes.

    ``pictures``, when given, is the address of a picture by its path in the
    workspace (`rouh/picturelinks.py`), and a picture the markup names is
    linked rather than put in.
    """
    text = page.decode("utf-8", "surrogateescape")
    if _BASE.search(text):
        log.info("pages: %s has a <base> address, so its references are left as they are",
                 asked)
        return page
    done = _Inliner(root, str(asked), pictures, files).walk(text)
    return page if done == text else done.encode("utf-8", "surrogateescape")
