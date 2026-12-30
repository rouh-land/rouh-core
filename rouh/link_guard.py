"""Every link into Rouh carries the number and icon of its task, every link out says so, and the check that keeps it so.

    python -m rouh.link_guard

The owner, 30 December 2026, of a report whose link to a page of step 197-81 was plain blue words: "again,
internal links are missing their tasks, their numbers, their icons". On 24 October a number in an answer was
given its icon and name, and on 26 December an address written with no words was; a link with words of its own,
which is how every report links, had been left out each time, one kind of link after another. So a link written
in words is made in one function, `mdAnchor` in app/cardblocks.js, which tells the page of each one into Rouh, and
`linkMarks` in app/transcript.js marks it wherever it is drawn. This holds that:

1. No other script makes a link out of `[words](address)`, outside `ELSEWHERE`, each with its reason.
2. `mdAnchor` marks every kind of address in `CASES`, run in node where there is one, and tells the page.
3. The page still listens, and a link whose task Rouh knows is given its number and its icon.

A link that leaves Rouh carries a mark of its own, a box with an arrow leaving it (the owner, the same evening: "make
the external links with an icon so I know they will open in browser, not in rouh"), by one rule in each of the three
sheets a link is drawn with. So this holds also that:

4. Each of those sheets still has the rule and the same drawing (`MARKED`), and the page still takes this Rouh's own
   names out of it.

What Rouh answers for an address is `rouh/selfcheck/own_tasks.py`'s, and what stands on a real screen is
`RouhLinks.audit()`, asked by `tools/design/record.py screens`. Standard library only, and node for the second. One
line per fault, a last line, exit 1 on any.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

BLOCKS, PAGE = "rouh/static/app/cardblocks.js", "rouh/static/app/transcript.js"

#: A script that draws such a link by itself, and why it may.
ELSEWHERE = {
    "rouh/static/askai/askai.js": "the answers beside a page, which is served without Rouh's own scripts, to guests too",
}

#: An address, and whether a link to it is one into Rouh. The page is on rouh.example.
CASES = (
    ("/task/work/7.a-task/7-01.a-step/story.html", True),
    ("/task/7-01#part-2", True),
    ("/run/abc123", True),
    ("/decisions/12", True),
    ("/actions/12", True),
    ("/186-11", True),
    ("https://rouh.example/work/7.a-task/7-01.a-step", True),
    ("https://another-name.example/task/work/7.a-task", True),
    ("https://shop.example/a-lamp", False),
    ("https://shop.example/help/task/4", False),
    ("mailto:alex@shop.example", False),
    ("/files/abc/report.pdf", False),
)

#: The same once this Rouh has said its names: another Rouh's address, or a site with a path like ours, leaves.
NAMED = (
    ("https://own-name.example/task/work/7.a-task", True),
    ("https://own-name.example:8443/devices", True),
    ("/devices", True),
    ("https://another-name.example/task/work/7.a-task", False),
    ("https://assistant.example/chat/abc", False),
)

#: The sheets that mark a link leaving Rouh, and the selector each does it by.
MARKED = {
    "rouh/static/app.css": 'a[target="_blank"]:is([href^="http"], [href^="mailto:"]):not(',
    "rouh/static/taskbrowser.css": 'a[target="_blank"]:is([href^="http"], [href^="mailto:"]):not(',
    "rouh/static/askai/askai.css": "#askai-msgs .msg.ai a.out::after",
}
_DRAWN = re.compile(r'src: (url\("data:font/woff2;base64,[^"]+"\)) format\("woff2"\)')
_SAYS = r'content: "\2060\E000" / " (opens outside Rouh)";'

_MAKES = re.compile(r"\\\]\\\([^\n]*\n?[^\n]*<a (?:class=\S+ )?href=")
_LISTENS = (
    (BLOCKS, r"if \(own\) HOOKS\.linked\(\);", "mdAnchor no longer tells the page of a link into Rouh"),
    (PAGE, r"^blocksUse\(\{ linked: linkMarksSoon \}\);", "the page no longer listens for links into Rouh"),
    (PAGE, r"^function linkMark\((?:(?!^\}).)*a\.prepend\(icon\)(?:(?!^\}).)*a\.prepend\(num\)",
     "a link into Rouh is no longer given its task's icon and number"),
    (PAGE, r"^function onLinkRefs\((?:(?!^\}).)*^  linkMarks\(\);", "Rouh's answer no longer marks the links that waited for it"),
    (PAGE, r"^outMarks\(\);", "the page no longer takes its own address out of the links marked as leaving Rouh"),
    ("rouh/static/app/socket.js", r"^      outMarks\(m\.names\);", "Rouh's own names no longer reach the page, so a link to one is marked as leaving"),
)


def _function(text: str, name: str) -> str:
    found = re.search(rf"^function {name}\(.*?^\}}", text, re.M | re.S)
    return found.group(0) if found else ""


def faults(root: Path) -> list[str]:
    out = []
    for path in sorted((root / "rouh/static").rglob("*.js")):
        rel = path.relative_to(root).as_posix()
        if "vendor" in path.parts or path.name.endswith(".min.js") or rel in ELSEWHERE:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for hit in _MAKES.finditer(text):
            out.append(f"{rel}:{text.count(chr(10), 0, hit.start()) + 1}: makes a link out of [words](address) by itself; "
                       "use mdAnchor of app/cardblocks.js, so it carries its task's number and icon")
    held = {rel: (root / rel).read_text(encoding="utf-8") if (root / rel).is_file() else ""
            for rel in {BLOCKS, *MARKED, *(rel for rel, _, _ in _LISTENS)}}
    drawn = {}
    for rel, selector in MARKED.items():
        rule = _DRAWN.search(held[rel]) if selector in held[rel] else None
        if rule and _SAYS in held[rel][held[rel].find(selector):]:
            drawn[rel] = rule.group(1)
        else:
            out.append(f"{rel}: a link that opens in the browser no longer has the mark that says so")
    if len(set(drawn.values())) > 1:
        out.append(f"{', '.join(drawn)}: the mark of a link that opens in the browser is not the same drawing in each")
    out += [f"{rel}: {said}" for rel, pattern, said in _LISTENS if not re.search(pattern, held[rel], re.M | re.S)]
    first = [re.search(rf"^var {name} = .*;$", held[BLOCKS], re.M) for name in ("INTO_ROUH", "OWN_NAMES")]
    parts = [*(one.group(0) if one else "" for one in first), _function(held[BLOCKS], "intoRouh"), _function(held[BLOCKS], "mdAnchor")]
    if not all(parts):
        return out + [f"{BLOCKS}: intoRouh or mdAnchor is gone"]
    node = shutil.which("node")
    if not node:
        print("node is not here, so mdAnchor was read and not run")
        return out
    ran = subprocess.run([node, "-e", "var location = { host: 'rouh.example' }, told = 0, HOOKS = { linked: function () { told++; } };\n"
                          + "\n".join(parts) + "\nfunction own(h) { told = 0; return / class=\"own-link\"/.test(mdAnchor('words', h)) && told === 1; }\n"
                          f"var first = {json.dumps([a for a, _ in CASES])}.map(own); OWN_NAMES = ['own-name.example'];\n"
                          f"console.log(JSON.stringify(first.concat({json.dumps([a for a, _ in NAMED])}.map(own))))"],
                         capture_output=True, text=True, timeout=60)
    if ran.returncode:
        return out + [f"{BLOCKS}: mdAnchor does not run: {(ran.stderr.strip().splitlines() or ['no word why'])[-1]}"]
    for (address, want), got in zip(CASES + NAMED, json.loads(ran.stdout)):
        if got != want:
            out.append(f"{BLOCKS}: a link to {address} is {'not ' if want else ''}taken as one into Rouh")
    return out


def main() -> int:
    found = faults(Path(__file__).resolve().parent.parent)
    for line in found:
        print(line)
    print(f"{len(found)} faults in how links into Rouh are drawn" if found
          else f"every link into Rouh carries its task and every link out its mark: {len(CASES + NAMED)} cases")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
