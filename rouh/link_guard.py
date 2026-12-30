"""Every link into Rouh carries the number and icon of its task, and the check that keeps it so.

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

_MAKES = re.compile(r"\\\]\\\([^\n]*\n?[^\n]*<a (?:class=\S+ )?href=")
_LISTENS = (
    (BLOCKS, r"if \(own\) HOOKS\.linked\(\);", "mdAnchor no longer tells the page of a link into Rouh"),
    (PAGE, r"^blocksUse\(\{ linked: linkMarksSoon \}\);", "the page no longer listens for links into Rouh"),
    (PAGE, r"^function linkMark\((?:(?!^\}).)*a\.prepend\(icon\)(?:(?!^\}).)*a\.prepend\(num\)",
     "a link into Rouh is no longer given its task's icon and number"),
    (PAGE, r"^function onLinkRefs\((?:(?!^\}).)*^  linkMarks\(\);", "Rouh's answer no longer marks the links that waited for it"),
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
    held = {rel: (root / rel).read_text(encoding="utf-8") if (root / rel).is_file() else "" for rel in (BLOCKS, PAGE)}
    out += [f"{rel}: {said}" for rel, pattern, said in _LISTENS if not re.search(pattern, held[rel], re.M | re.S)]
    first = re.search(r"^var INTO_ROUH = .*;$", held[BLOCKS], re.M)
    parts = [first.group(0) if first else "", _function(held[BLOCKS], "intoRouh"), _function(held[BLOCKS], "mdAnchor")]
    if not all(parts):
        return out + [f"{BLOCKS}: intoRouh or mdAnchor is gone"]
    node = shutil.which("node")
    if not node:
        print("node is not here, so mdAnchor was read and not run")
        return out
    ran = subprocess.run([node, "-e", "var location = { host: 'rouh.example' }, told = 0, HOOKS = { linked: function () { told++; } };\n"
                          + "\n".join(parts) + f"\nconsole.log(JSON.stringify({json.dumps([a for a, _ in CASES])}.map(function (h) {{ "
                          "told = 0; var made = mdAnchor('words', h); return / class=\"own-link\"/.test(made) && told === 1; })))"],
                         capture_output=True, text=True, timeout=60)
    if ran.returncode:
        return out + [f"{BLOCKS}: mdAnchor does not run: {(ran.stderr.strip().splitlines() or ['no word why'])[-1]}"]
    for (address, want), got in zip(CASES, json.loads(ran.stdout)):
        if got != want:
            out.append(f"{BLOCKS}: a link to {address} is {'not ' if want else ''}taken as one into Rouh")
    return out


def main() -> int:
    found = faults(Path(__file__).resolve().parent.parent)
    for line in found:
        print(line)
    print(f"{len(found)} faults in how links into Rouh are drawn" if found
          else f"every link into Rouh carries its task: {len(CASES)} cases")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
