"""A task's chat opened by the person brings its task to the Content tab.

Petar, 18 December 2026: "If a chat is related to a task, the task needs to open in the Content tab when I
open the chat, no matter whether the chat is the main chat for the task or a subchat of another chat for
that task." On 22 December, with the Guide in the Content tab, he pressed in Chats the task's chat that was
open already behind the list, and the tab stayed "Guide": the page took it for a chat that had not moved.

What goes beside a chat is decided in one place, `chatCanvas` in `rouh/static/app/helpers.js`, which touches
nothing on the page. This runs that very function in Node, cut out
of its file, whose other parts want a page, over every case that has gone wrong and the ones that must stay
as they are.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import check, expect

MODULE = Path(__file__).resolve().parents[1] / "static" / "app" / "helpers.js"

#: What a chat that belongs to no task, opened by nobody, over a bare canvas looks like.
STILL = {"home": "", "opened": False, "stayed": False, "addressed": False, "goals": False, "on": False,
         "front": False, "left": False, "tasks": False}
TASK = "work/acme/12.the-rail"

#: What happened, what is different from `STILL`, and what the canvas must do.
CASES = (
    ("a task's chat pressed while another chat is open and the Guide is in Content",
     {"home": TASK, "opened": True}, "task"),
    ("the task's chat already open behind the list, pressed with the Guide in Content",
     {"home": TASK, "opened": True, "stayed": True}, "task"),
    ("a chat pressed with another task's page in Content",
     {"home": TASK, "opened": True, "tasks": True, "front": True}, "task"),
    ("a chat pressed with Settings lying over its task's page",
     {"home": TASK, "opened": True, "stayed": True, "tasks": True, "on": True}, "task"),
    ("a chat pressed with its task's page in Content already",
     {"home": TASK, "opened": True, "stayed": True, "tasks": True, "on": True, "front": True}, "keep"),
    ("a task's chat the page moved to by itself", {"home": TASK}, "task"),
    ("a slide along the strip of sub-chats, beside the Guide", {"home": TASK, "stayed": True}, "keep"),
    ("a chat an address named beside another page", {"home": TASK, "addressed": True}, "keep"),
    ("a goal's chat opened from the Goals page", {"home": TASK, "opened": True, "goals": True}, "keep"),
    ("a chat in no task, beside the Guide", {"opened": True}, "keep"),
    ("a chat in no task, beside another task's page", {"opened": True, "tasks": True, "front": True}, "bare"),
    ("a chat that replaces one just deleted", {"tasks": True, "left": True}, "keep"),
)

RUN = """
let given = '';
for await (const part of process.stdin) given += part;
const { source, states } = JSON.parse(given);
const { chatCanvas } = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
console.log(JSON.stringify(states.map(chatCanvas)));
"""


@check("chat_canvas", "opening a task's chat puts its task in the Content tab",
       "whichever chat was open before and whatever was in the Content tab, a task's chat or sub-chat the "
       "person opens brings its task, and a slide between sub-chats leaves the tab alone")
def task_follows_its_chat() -> None:
    whole = MODULE.read_text(encoding="utf-8")
    at = whole.find("export function chatCanvas(")
    expect(at >= 0, "helpers.js has no chatCanvas to decide what goes beside a chat")
    given = {"source": whole[at:whole.index("\n}\n", at) + 3],
             "states": [{**STILL, **s} for _, s, _ in CASES]}
    r = subprocess.run(["node", "--input-type=module", "-e", RUN], input=json.dumps(given), text=True,
                       capture_output=True, timeout=60)
    expect(r.returncode == 0, "chatCanvas in helpers.js could not be run: " + r.stderr.strip()[-300:])
    got = json.loads(r.stdout)
    wrong = [f"{what}: the canvas would {is_} and should {should}"
             for (what, _, should), is_ in zip(CASES, got, strict=True) if is_ != should]
    expect(not wrong, "; ".join(wrong))
