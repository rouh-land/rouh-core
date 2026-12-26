"""Rouh's own checks of a page framed on the canvas: its pictures, its videos and its file links;
and that Rouh's own page has every part its scripts start with.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import expect


def page_pictures_linked() -> None:
    import tempfile
    from types import SimpleNamespace

    from rouh import pages, picturelinks

    task = "work/acme/19.pricing"
    page = f"{task}/19-04.packages/index.html"
    picture = b"\x89PNG\r\n\x1a\n" + b"\0" * 2_000_000
    markup = ("<!doctype html><html><head><title>Packages</title></head><body>"
              + "".join(f'<img src="shots/{n}.png" alt="Shot {n}">' for n in range(6))
              + '<img src="shots/0.png" loading="eager" alt="First"/>'
              + '<div style="background:url(shots/bg.png)"></div></body></html>')
    with tempfile.TemporaryDirectory() as root:
        shots = Path(root, task, "19-04.packages", "shots")
        shots.mkdir(parents=True)
        for n in range(6):
            (shots / f"{n}.png").write_bytes(picture)
        (shots / "bg.png").write_bytes(picture[:2000])
        Path(root, page).write_text(markup)
        who = SimpleNamespace(user_id=7, org_id="org-a")
        at = pages.ROUTE + page
        linked, _ = pages.read(root, page, page, at, pictures=picturelinks.linker(who, page))
        whole, _ = pages.read(root, page, page, at)
    text = linked.decode("utf-8", "surrogateescape")
    expect(len(linked) < 200_000,
           f"the framed page is {len(linked) / 1e6:.1f} MB with six 2 MB pictures: they were put in, not linked")
    expect(text.count(f'src="{picturelinks.ROUTE}') == 7, "not every <img> names its picture by its own address")
    expect(text.count('loading="lazy"') == 6 and 'loading="eager"' in text,
           "a linked picture is not lazy, or a page's own loading= was overridden")
    expect("url(&quot;data:image/png;base64," in text or 'url("data:image/png;base64,' in text,
           "a picture a style names is no longer put in")
    expect(len(whole) > 12_000_000, "without a linker (the offline copy) the pictures are no longer put in")
    signed = text.split(f'src="{picturelinks.ROUTE}', 1)[1].split("/", 1)[0]
    said = picturelinks.read(signed)
    expect(said["u"] == "7" and said["o"] == "org-a" and said["t"] == task, f"the token says {said}")
    expect(picturelinks.inside(said, f"{task}/19-04.packages/shots/1.png"), "the page's own picture is refused")
    expect(not picturelinks.inside(said, "work/acme/20.other/a.png")
           and not picturelinks.inside(said, task + "x/a.png"), "a picture of another task is let through")
    for bad in (picturelinks.token(7, "org-a", task, day=picturelinks._today() - picturelinks.DAYS - 1),
                signed[:-2] + ("AA" if signed[-2:] != "AA" else "BB")):
        try:
            picturelinks.read(bad)
        except picturelinks.Refused:
            continue
        expect(False, "a token that ran out, or was changed, was taken")


def page_video_linked() -> None:
    import tempfile
    from types import SimpleNamespace

    from rouh import pages, picturelinks
    from rouh.web.common import _wanted_range

    task = "work/acme/19.pricing"
    page = f"{task}/19-05.demo/index.html"
    markup = ('<!doctype html><html><head><title>Demo</title></head><body>'
              '<video controls poster="shot.jpg"><source src="demo.mp4" type="video/mp4">'
              '<track kind="subtitles" src="demo.vtt" srclang="en"></video>'
              '<a href="demo.mp4">the video</a> <a href="demo.srt">subtitles</a> <a href="#how">how</a>'
              '</body></html>')
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root, task, "19-05.demo")
        folder.mkdir(parents=True)
        (folder / "demo.mp4").write_bytes(b"\0" * 9_000_000)
        (folder / "demo.vtt").write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n")
        (folder / "demo.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n")
        (folder / "shot.jpg").write_bytes(b"\xff\xd8\xff" + b"\0" * 100)
        Path(root, page).write_text(markup)
        who = SimpleNamespace(user_id=7, org_id="org-a")
        at = pages.ROUTE + page
        linked, _ = pages.read(root, page, page, at, pictures=picturelinks.linker(who, page))
        whole, _ = pages.read(root, page, page, at)
        for name in ("demo.mp4", "demo.vtt", "demo.srt"):
            pages.check(root, f"{task}/19-05.demo/{name}")
    text = linked.decode("utf-8", "surrogateescape")
    expect(len(linked) < 200_000, "the video was put into the page")
    route = picturelinks.ROUTE
    expect(text.count(f'src="{route}') == 1 and "/demo.mp4" in text.split(f'src="{route}', 1)[1].split('"', 1)[0],
           "the <source> does not name the video by its own address")
    expect(text.count(f'href="{route}') == 2, "the links to the video and subtitles were not given addresses")
    expect('poster="' + route in text, "the poster is not named by its own address")
    expect('src="data:text/vtt;' in text, "the <track>'s subtitles were not put in")
    expect('href="#how"' in text, "a link to a place in the page was changed")
    plain = whole.decode("utf-8", "surrogateescape")
    expect('src="demo.mp4"' in plain and 'href="demo.mp4"' in plain,
           "without a linker the video or its link was changed (or put in)")
    expect(_wanted_range("bytes=0-1", 10) == (0, 1) and _wanted_range("bytes=5-", 10) == (5, 9)
           and _wanted_range("bytes=-3", 10) == (7, 9) and _wanted_range("bytes=0-1,3-4", 10) is None
           and _wanted_range("bytes=4-2", 10) is None and _wanted_range("bytes=0-99", 10) == (0, 9) and _wanted_range("bytes=20-", 10) == (10, 10),
           "a Range header is read wrongly")


#: `$('someId').x`: the part is used with no look at whether it is there.
_USED = re.compile(r"""\$\(['"]([\w-]+)['"]\)\.""")
#: `['a', 'b'].forEach(function (id) { ... $(id).x`: the same, for each of a list.
_EACH = re.compile(r"""\[((?:\s*['"][\w-]+['"]\s*,?)+)\]\.forEach\((?:function\s*)?\(?\s*(?:/\*.*?\*/)?\s*(\w+)\s*\)?\s*(?:=>)?\s*\{?(.{0,600})""", re.S)
#: A part a script makes itself: `x.id = 'a'`, `id="a"` in its markup, `setAttribute('id', 'a')`, `id: 'a'`.
_MADE = re.compile(r"""\.id\s*=\s*['"]([\w-]+)|\bid=\\?["']([\w-]+)|['"]id['"]\s*,\s*['"]([\w-]+)|\bid:\s*['"]([\w-]+)""")


def _at_start(script: str) -> str:
    """What of a script runs, or is set up, as it is loaded: everything at its first column but its
    functions, comments, imports and exports."""
    out, keep = [], False
    for line in script.splitlines():
        if line[:1] not in ("", " ", "\t", "}", ")", "]"):
            keep = not re.match(r"(?:export\s+)?(?:async\s+)?function\b|/[/*]|import\b", line)
        if keep:
            out.append(line)
    return "\n".join(out)


def missing_parts(page: str, scripts: dict[str, str]) -> dict[str, str]:
    """{part: the script} for every part a script reaches for as the page starts, without looking
    whether it is there, that neither the page nor any script has."""
    have = set(re.findall(r"""\bid=["']([\w-]+)["']""", page))
    for text in scripts.values():
        have.update(x for m in _MADE.finditer(text) for x in m.groups() if x)
    out: dict[str, str] = {}
    for name, text in scripts.items():
        start = _at_start(text)
        used = set(_USED.findall(start))
        for ids, var, body in _EACH.findall(start):
            if re.search(r"\$\(" + re.escape(var) + r"\)\.", body):
                used.update(re.findall(r"""['"]([\w-]+)['"]""", ids))
        for part in used - have:
            out[part] = name
    return out


def _page_and_scripts(here: Path) -> tuple[str, dict[str, str]]:
    """The main page's text and its own scripts', of the `rouh` folder `here`."""
    page = (here / "templates" / "rouh" / "index.html").read_text()
    # The menu's links are drawn from the genes' manifests, by its "row" or "id".
    for manifest in (here / "genes" / "manifests").glob("*.json"):
        page += "".join(f' id="{row}"' for row in re.findall(r'"(?:row|id)":\s*"([\w-]+)"', manifest.read_text()))
    files = [here / "static" / "app.js", *sorted((here / "static" / "app").glob("*.js"))]
    return page, {f.name: f.read_text() for f in files}


#: The code this Rouh runs now, beside the change being checked (guard/rouh_guard/checks.py).
RUNNING = Path("/code/rouh")


def page_has_what_it_starts_with() -> None:
    """The main page has every part its own scripts start with. One missing stops every script after
    it, and the whole screen is drawn and answers nothing.

    Only a part this change loses is refused: a Rouh that lost one before this check came must still
    be able to take the updates that mend it (the page itself opens with a stand-in, index.html)."""
    page, scripts = _page_and_scripts(Path(__file__).resolve().parents[1])
    lost = missing_parts(page, scripts)
    if lost:
        try:
            before = missing_parts(*_page_and_scripts(RUNNING))
        except OSError:
            before = {}
        lost = {part: name for part, name in lost.items() if part not in before}
    expect(not lost, "the page would not open: " + "; ".join(
        f"app/{name} needs the part “{part}” as it starts, and index.html does not have it"
        for part, name in sorted(lost.items())))
    # The check itself still sees one: a page with a box of the brief's settings taken out.
    seen = missing_parts(page.replace('id="briefChannels"', 'id="gone"'), scripts)
    expect("briefChannels" in seen, f"a page without one of its boxes was let through ({seen})")
