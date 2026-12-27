"""What the stand-in for OpenAI answers, worked out from the request alone.

How a request is read (the person's last words, the functions it declares and those a search has loaded),
the words a test types to steer it (`TOOL`, `LUNASEARCH`, `LUNAOPEN`, `SLOWLY`, `OVERLOAD`, `DROP` and the
turn marks), the answer in words (`describe`) or in a JSON shape (`shaped_answer`), Rouh's side errands
(`claude_errand`, with the words of the stand-in for Claude, and `recall_pick`), and the answer to one
question of the Decisions API. `fake_openai.build_app` puts them on the wire.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re

from . import fake_model
from ..turnmarks import ANSWER_NOW, CUT_OFF_MID_THOUGHT, FINISHED, STILL_THINKING

# The first line of the rule "turn-marks", which a turn of words from the microphone is told, as a new Rouh starts
# with it (`rouh/rule_defaults_fallback.json`).
MARK_INSTRUCTION = next(r["text"] for r in __import__("rouh.ruledefaults", fromlist=["fallback"]).fallback()["rules"]
                        if r["key"] == "turn-marks").strip().splitlines()[0]
MARKS_BY_WORD = {"NOTFINISHED": CUT_OFF_MID_THOUGHT, "STILLTHINKING": STILL_THINKING,
                 "THATSALL": FINISHED}
MARK_WORDS = re.compile(r"\b(%s)\b" % "|".join(MARKS_BY_WORD))
TOOL_LINE = re.compile(r"TOOL\s+([A-Za-z_][A-Za-z0-9_]*)\s+(\{)")
SEARCH_LINE = re.compile(r"LUNASEARCH\s+([^\n]+)")
OPEN_LINE = re.compile(r"LUNAOPEN\s+(https?://\S+)")
OVERLOAD_LINE = re.compile(r"OVERLOAD\s+(\d+)")
DROP_LINE = re.compile(r"DROP\s+(\d+)")
SLOW_MARK = "SLOWLY"
SLOW_WORD_SECONDS = 0.15
SLOW_ANSWER = ("This answer is being written slowly on purpose, a word at a time, so "
               "that there is time to press Stop while it is still arriving and "
               "still being spoken, and see what is kept.")

_countdown: dict[str, int] = {}

#: The two pages a LUNASEARCH finds, and so cites.
PAGES = [("https://example.com/luna/prices", "Example prices page"),
         ("https://example.org/luna/review", "An example review")]


def _texts(content) -> list[str]:
    if isinstance(content, str):
        return [content]
    return [str(p.get("text") or "") for p in (content or [])
            if isinstance(p, dict) and p.get("type") in ("input_text", "output_text")]


def _last_user(items: list) -> tuple[int, dict | None]:
    """The person's own last message: not Rouh's note asking for an answer."""
    for i in range(len(items) - 1, -1, -1):
        item = items[i]
        if item.get("role") == "user":
            words = " ".join(_texts(item.get("content")))
            if words.strip() == ANSWER_NOW.strip():
                continue
            return i, item
    return -1, None


def declared(body: dict) -> dict:
    """Every function the request declares: name -> (namespace, definition)."""
    out = {}
    for tool in body.get("tools") or []:
        if tool.get("type") == "function":
            out[tool["name"]] = ("", tool)
        elif tool.get("type") == "namespace":
            for fn in tool.get("tools") or []:
                out[fn["name"]] = (tool["name"], dict(fn, _space=tool))
    return out


def loaded(items: list) -> set:
    """Every function a tool search earlier in the input loaded."""
    out = set()
    for item in items:
        if item.get("type") != "tool_search_output":
            continue
        for tool in item.get("tools") or []:
            for fn in (tool.get("tools") or [] if tool.get("type") == "namespace" else [tool]):
                if fn.get("name"):
                    out.add(fn["name"])
    return out


def search_mode(body: dict) -> str:
    for tool in body.get("tools") or []:
        if tool.get("type") == "tool_search":
            return tool.get("execution") or "server"
    return ""


def wanted_tool(items: list) -> tuple[str, dict] | None:
    """The next `TOOL` line of the person's last words not yet answered."""
    at, user = _last_user(items)
    if user is None:
        return None
    answered = sum(1 for item in items[at + 1:] if item.get("type") == "function_call_output")
    calls = []
    text = " ".join(_texts(user.get("content")))
    for found in TOOL_LINE.finditer(text):
        try:
            args, _ = json.JSONDecoder().raw_decode(text, found.start(2))
        except ValueError:
            continue
        if isinstance(args, dict):
            calls.append((found.group(1), args))
    return calls[answered] if answered < len(calls) else None


def describe(items: list) -> str:
    """What the last user message and any tool output after it carried."""
    at, user = _last_user(items)
    said = []
    for part in (user or {}).get("content") if isinstance((user or {}).get("content"), list) else []:
        kind = part.get("type")
        if kind == "input_text":
            said.append("text " + " ".join(str(part.get("text") or "").split())[:400])
        elif kind == "input_image":
            url = str(part.get("image_url") or "")
            head, _, data = url.partition(";base64,")
            raw = base64.b64decode(data or "")
            said.append(f"image {head.removeprefix('data:')} {len(raw)} bytes "
                        f"sha256:{hashlib.sha256(raw).hexdigest()[:16]}")
        elif kind == "input_file":
            data = str(part.get("file_data") or "").partition(";base64,")[2]
            raw = base64.b64decode(data or "")
            words = b" ".join(re.findall(rb"\(([ -~]{3,})\)", raw)[:8]).decode("ascii", "replace")
            said.append(f"file {part.get('filename')} {len(raw)} bytes reading {words}")
    if user is not None and isinstance(user.get("content"), str):
        said.append("text " + " ".join(user["content"].split())[:400])
    for item in items[at + 1:]:
        if item.get("type") == "function_call_output":
            said.append("tool result " + " ".join(str(item.get("output") or "").split())[:1200])
    return "Luna received: " + ("; ".join(said) if said else "nothing")


#: In words asked for as a JSON shape (`text.format` json_schema), the answer
#: to give, word for word: "REMINDER {\"title\": \"Tea\", ...}". The stand-in
#: reads no language, so a test says what the model would have answered.
SHAPED_LINE = re.compile(r"\b(?:REMINDER|SHAPED)\s+(\{.*\})", re.S)


def shaped_answer(body: dict, words: str) -> str | None:
    """The JSON text for a request that asked for a JSON shape, or None.

    With a SHAPED_LINE in the words, that JSON; otherwise the shape with its
    strings empty, its enums at their first value and its lists empty, which
    is a model that found nothing in the words.
    """
    fmt = ((body.get("text") or {}).get("format") or {})
    if fmt.get("type") != "json_schema":
        return None
    found = SHAPED_LINE.search(words or "")
    if found:
        return found.group(1)
    if fmt.get("name") == "synapse_explanation":
        # Synapse's (i) (`rouh/synapse/explain.py`): an explanation that says
        # which label it was for, where, and how many came before it, so a
        # rewrite is seen to be a new one.
        label = re.search(r"^Label: (.*)$", words or "", re.M)
        place = re.search(r"^Where it is: (.*)$", words or "", re.M)
        before = len(re.findall(r"^Explanation \d+: ", words or "", re.M))
        said = ("Stand-in explanation of " + (label.group(1) if label else "nothing") + ", " +
                (place.group(1) if place else "nowhere") + ".")
        now = re.search(r"^What he says now: (.*)$", words or "", re.M)
        if now:
            said = f"Rewrite {before} of it, around what he asked: {now.group(1)}. " + said
        elif before:
            said = f"Rewrite {before} of it, said another way. " + said
        return json.dumps({"text": said})
    if fmt.get("name") == "recall_pick":
        return json.dumps(recall_pick(str(body.get("instructions") or ""), words))
    empty = {}
    for key, spec in ((fmt.get("schema") or {}).get("properties") or {}).items():
        empty[key] = ((spec.get("enum") or [""])[0] if spec.get("type") == "string"
                      else [] if spec.get("type") == "array" else None)
    return json.dumps(empty)


def claude_errand(body: dict, words: str) -> str:
    """The answer the stand-in for Claude gives one of Rouh's side errands, or "": the same words
    whichever company the Models page puts the errand on. A page told as a narration
    (`rouh/page_listen.py`), a waiting decision read for an answer already given in a chat
    (`rouh/answered_in_chat.py`), and a picture's description written from its chat
    (`imaging.with_conversation`)."""
    asked = {"system": str(body.get("instructions") or ""), "messages": [{"role": "user", "content": words}]}
    for is_it, answer in ((fake_model.is_page_listen, fake_model.a_narration),
                          (fake_model.is_answered, fake_model.an_answered),
                          (fake_model.is_picture_prompt, fake_model.a_picture_prompt),
                          (fake_model.is_contact_picture, fake_model.a_contact_picture),
                          (fake_model.is_trial_step, fake_model.a_trial_step)):
        if is_it(asked):
            return answer(asked)
    return ""


def recall_pick(instructions: str, words: str) -> dict:
    """Automatic recall's reading of a message (`rouh/synapse/autorecall.py`), as a model that reads only
    what is written: each person on its list whose name or word for them the message holds, each task whose
    code it holds, each project whose name it holds, and each phrase it puts in double quotes as a topic.
    `PICKFAIL` in the message is a model that refuses, for the path where nothing is looked up, and
    `PICKSLOW` one that takes three seconds (`responses`). The stand-in for Claude answers the same way
    (`fake_model.a_recall_pick`), so both companies' readers read alike, and `HAIKUSLOW` makes it take four."""
    message = words.split("THE MESSAGE:\n", 1)[-1]
    if "PICKFAIL" in message:
        raise ValueError("PICKFAIL")
    low = message.lower()

    def says(name: str) -> bool:
        return bool(name) and re.search(rf"(?<!\w){re.escape(name.lower())}(?!\w)", low) is not None

    got = {"people": [], "other_people": [], "tasks": [], "projects": [], "topics": [], "related": False}
    section = ""
    for line in instructions.splitlines():
        # A heading: in capitals, or the owner's own words for people, under their name
        # ("ALEX'S OWN WORDS FOR PEOPLE:", or "Alex'S ..." as `rouh/owner.py` fills it in).
        if line.isupper() or line.startswith(("PEOPLE", "PROJECTS", "TASKS")) \
                or re.match(r"^.+'S OWN WORDS FOR PEOPLE:", line):
            section = line.split(" ", 1)[0]
            continue
        person = re.match(r"^(P\d+) ([^(]+?)(?: \(.*?\))?(?: - .+? calls them (.*))?$", line)
        if section == "PEOPLE" and person:
            calls = re.findall(r'"([^"]+)"', person.group(3) or "")
            if says(person.group(2)) or any(says(c) for c in calls):
                got["people"].append(f"{person.group(1)} {person.group(2)}")
        task = re.match(r"^(\d+(?:-\d+)*) ", line)
        if section == "TASKS" and task and re.search(rf"(?<![\w-]){task.group(1)}(?!\w|-\d)", low):
            got["tasks"].append(task.group(1))
        project = re.match(r"^([\w/.-]+): (.+)$", line)
        if section == "PROJECTS" and project and says(project.group(2)):
            got["projects"].append(project.group(1))
    got["topics"] = re.findall(r'"([^"]{3,60})"', message)[:3]
    got["related"] = sum(len(v) for v in got.values() if isinstance(v, list)) >= 2
    return got


def turn_mark(body: dict, items: list) -> str:
    if MARK_INSTRUCTION not in str(body.get("instructions") or ""):
        return ""
    last = items[-1] if items else {}
    if last.get("role") == "user" and " ".join(_texts(last.get("content"))).strip() == ANSWER_NOW.strip():
        return FINISHED
    _at, user = _last_user(items)
    found = MARK_WORDS.findall(" ".join(_texts((user or {}).get("content"))))
    return MARKS_BY_WORD[found[-1]] if found else FINISHED


def countdown(line: re.Pattern, text: str) -> bool:
    """Whether this request is one of the next n that `OVERLOAD n` / `DROP n` asked for."""
    found = line.search(text)
    if not found:
        return False
    key = found.group(0) + "|" + text
    left = _countdown.setdefault(key, int(found.group(1)))
    if left <= 0:
        return False
    _countdown[key] = left - 1
    return True


def _decision_answer(q: dict, said: str) -> dict:
    asked = re.search(r"DECIDE\s+([A-Za-z][A-Za-z0-9_.-]*)(?:\s+(0?\.\d+|1\.0+|1))?",
                      said.split("The new message:")[-1])
    # The router's easy-or-hard question (`modelrouter.QUESTION`): `ROUTE CHEAPER` is easy at
    # 0.95, over the bar of 0.9; `ROUTE SMART` (or the old DAILY and BEST) is hard.
    routed = re.search(r"ROUTE\s+(CHEAPER|SMART|DAILY|BEST)", said.split("The new message:")[-1])
    want = (asked.group(1) if asked else
            ("easy" if routed.group(1) == "CHEAPER" else "hard") if routed else "").strip()
    sure = float(asked.group(2)) if asked and asked.group(2) else (0.95 if routed else 0.8)
    name = q.get("name")
    if q["type"] == "predicate":
        return {"type": "predicate", "name": name, "probability": 0.9 if want.upper() == "YES" else 0.5}
    if q["type"] == "choice":
        values = [c["value"] for c in q["choices"]]
        pick = next((v for v in values if str(v).lower() == want.lower()), values[0])
        rest = (1 - sure) / (len(values) - 1)
        return {"type": "choice", "name": name, "choice": pick, "confidence": 0.6,
                "probabilities": [{"value": v, "probability": sure if v == pick else rest} for v in values]}
    labels = [lv.get("label") for lv in q["levels"]]
    at = next((i for i, lv in enumerate(labels) if str(lv).lower() == want.lower()), 0)
    rest = (1 - 0.8) / (len(labels) - 1)
    probs = [0.8 if i == at else rest for i in range(len(labels))]
    return {"type": "score", "name": name, "confidence": 0.6, "score": sum(i * p for i, p in enumerate(probs)),
            "probabilities": [{"value": i, "label": lv, "probability": probs[i]} for i, lv in enumerate(labels)]}
