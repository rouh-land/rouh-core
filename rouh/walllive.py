"""The wall's live view of the voice: everything the robot and Rouh do with a question, as it happens.

Petar, 29 November 2026, 10:02 Sofia (task 200, step 200-09), after 200-08 found that the robot loses most of its
questions: "since we are in for a long-term debugging session, I want to make a few modification to the visuals.
... the status of what is going on, should be in the top left. should include exact things that are going on. is it
sleeping, is it updating, is it executing, is the microphone on for wake up, or is the mic on for listening anything.
is it responding etc. ... I want to see the chat going on. so as soon I speak, I want to see on my side voice icon to
see if it recognizes voice at all compared to sounds and quietness. I want to see when the transcription is in
progress and what comes out. I want to see when it is thinking and executing answers, and when it is answering in
text and voice. everything that is happening should be immediately visible on the screen live. ... basically I want
to be setup to see the telemetrics live so I understand where the issue is."

So, per person, in this process's memory only (as `projector._seen` is):

* **What the robot says it is doing** (`robot`): the robot's voice program sends `robot_status` over its socket
  (`rouh/devices.py` ALLOWED_IN) whenever its mode changes and a few times a second while sound comes in: its mode
  (asleep, listening, follow, thinking, speaking, recording, stopped), whether it is asleep by request (`sleeping`,
  task 122 step 122-53: "Rouh, go to sleep"; its mode "asleep" is only the ordinary wait for its name, which the
  wall calls Standby), whether someone is looking straight at its camera and who (`looking`, `looking_who`, task
  122 step 122-55), which ears are on, whether the room is quiet,
  has sound, or has a voice in it (its own Silero speech model), the level, and the moments that matter (a wake word
  taken or dropped, a question ended, "Rouh heard no words").
* **What Rouh does with it** (`rouh`): read off the robot's own socket as it goes past (`Session.send`, every
  message Rouh sends that device, before the device's filter; `Session.handle_text`, what it sends Rouh), and from
  the few places that say nothing on the socket: words that came back empty, the wait for the rest of a question.
* **A numbered log of all of it** (`events`), which the wall reads with a long poll (`/api/projector/live`) and
  draws as the chat with every step of each turn in it, and its times.

Nothing here is kept on disk or sent anywhere but the person's own wall: it is the telemetry of a debugging session,
gone when Rouh restarts (the wall says so).
"""
from __future__ import annotations

import asyncio
import threading
import time

#: How many of the newest events are kept per person, and how many a wall that has just opened is handed.
KEEP = 600
FIRST = 160
#: The longest a wall's question waits for something new before it is answered with nothing new.
WAIT_S = 12.0
#: The longest bit of text kept in one event.
TEXT_MOST = 1200
#: A robot report older than this is not "now": its voice program is off, restarting or cut off.
ROBOT_STALE_S = 6.0
#: Rouh's voice going out counts as "on" for this long after its last piece of sound.
VOICE_HOLD_S = 0.8

#: When this process started: a wall that sees it change knows Rouh restarted and its log began again.
BOOT = time.time()

_lock = threading.Lock()
_people: dict[str, "_Live"] = {}


class _Live:
    def __init__(self) -> None:
        self.seq = 0
        self.events: list[dict] = []
        self.robot: dict | None = None
        self.robot_at = 0.0
        self.hearing = False          # Rouh is taking in sound for a question (speech_start .. speech_end)
        self.transcribing = False     # its speech to text has the sound and is writing words
        self.partial = ""
        self.waiting_until = 0.0      # Rouh judged the question unfinished and waits for the rest until then
        self.waiting_mark = ""
        self.state = "idle"           # the turn's state as Rouh tells the device: idle, listening, thinking, speaking
        self.tools: dict[str, str] = {}   # running tool calls: id -> name
        self.writing = False          # the answer's words are coming
        self.voice_at = 0.0           # the last piece of Rouh's voice sent to the robot
        self.voice_on = False         # between audio_start and audio_end
        self.voice_bytes = 0
        self.links = 0                # the robot's sockets open now

    def add(self, kind: str, **data) -> dict:
        self.seq += 1
        ev = {"seq": self.seq, "at": round(time.time(), 3), "k": kind}
        for key, value in data.items():
            if value is None:
                continue
            if isinstance(value, str):
                value = value[:TEXT_MOST]
            ev[key] = value
        self.events.append(ev)
        if len(self.events) > KEEP:
            del self.events[: len(self.events) - KEEP]
        return ev

    def now(self) -> dict:
        t = time.time()
        robot = dict(self.robot or {})
        robot_age = t - self.robot_at if self.robot_at else None
        return {
            "robot": robot or None,
            "robot_age": round(robot_age, 2) if robot_age is not None else None,
            "robot_live": bool(robot) and robot_age is not None and robot_age < ROBOT_STALE_S,
            "linked": self.links > 0,
            "hearing": self.hearing,
            "transcribing": self.transcribing,
            "waiting_for": round(self.waiting_until - t, 1) if self.waiting_until > t else 0,
            "thinking": self.state == "thinking" or bool(self.tools),
            "tools": sorted(set(self.tools.values())),
            "writing": self.writing,
            "voice_out": self.voice_on or (t - self.voice_at < VOICE_HOLD_S),
            "state": self.state,
        }


def _of(user_id) -> _Live:
    key = str(user_id)
    live = _people.get(key)
    if live is None:
        live = _people[key] = _Live()
    return live


def _whose(device: dict | None) -> str | None:
    """The person a device of the robot's kind belongs to; None for anything else (a display, an Echo, a tab)."""
    if not isinstance(device, dict) or (device.get("kind") or "voice") != "voice":
        return None
    return str(device.get("user_id") or "") or None


# --- what goes past on the robot's socket ------------------------------------------------------------------


def linked(device: dict | None, on: bool) -> None:
    """The robot's socket opened or closed."""
    who = _whose(device)
    if who is None:
        return
    with _lock:
        live = _of(who)
        live.links = max(0, live.links + (1 if on else -1))
        live.add("link", on=bool(on))
        if not on and live.links == 0:
            live.hearing = live.transcribing = live.writing = live.voice_on = False
            live.tools.clear()


def came_in(device: dict | None, msg: dict) -> None:
    """A message the robot sent Rouh."""
    who = _whose(device)
    if who is None or not isinstance(msg, dict):
        return
    kind = msg.get("type")
    with _lock:
        live = _of(who)
        if kind == "robot_status":
            _robot(live, msg)
        elif kind == "speech_start":
            live.hearing, live.transcribing, live.partial = True, False, ""
            live.add("ear", on=True)
        elif kind == "speech_end":
            live.hearing = False
            if msg.get("discard"):
                live.transcribing = False
                live.add("ear", on=False, discard=True)
            else:
                live.add("ear", on=False)
        elif kind == "interrupt":
            live.add("interrupt")


#: The robot's report: only these keys, each short, are kept.
ROBOT_KEYS = ("mode", "for_s", "wake_ears", "question_ears", "deaf", "sound", "level", "noise", "line", "speech_line",
              "voice_p", "light",
              "held", "playing", "chain", "window_s", "stt_ok", "version", "sleeping",
              # task 122, step 122-55: someone looking straight at the robot's camera (True, False, or None when
              # its seeing part is off), and their names, from the robot's rouh-see
              "looking", "looking_who")


def _robot(live: _Live, msg: dict) -> None:
    report = {}
    for key in ROBOT_KEYS:
        value = msg.get(key)
        if isinstance(value, bool) or value is None:
            report[key] = value
        elif isinstance(value, (int, float)):
            report[key] = round(float(value), 3)
        elif isinstance(value, str):
            report[key] = value[:40]
    before = (live.robot or {}).get("mode")
    live.robot, live.robot_at = report, time.time()
    if report.get("mode") and report.get("mode") != before:
        live.add("robot_mode", mode=report["mode"], was=before)
    happened = msg.get("event")
    if isinstance(happened, dict) and isinstance(happened.get("what"), str):
        clean = {}
        for key, value in list(happened.items())[:8]:
            if isinstance(value, (int, float, bool)) or value is None:
                clean[str(key)[:20]] = value
            else:
                clean[str(key)[:20]] = str(value)[:300]
        live.add("robot", **clean)


def went_out(device: dict | None, message: dict) -> None:
    """A message Rouh sent the robot (or would have: the device's filter comes after this)."""
    who = _whose(device)
    if who is None or not isinstance(message, dict):
        return
    kind = message.get("type")
    with _lock:
        live = _of(who)
        if kind == "stt":
            text = str(message.get("text") or "")
            if message.get("final"):
                live.transcribing, live.partial = False, ""
                live.add("heard", text=text)
            elif text != live.partial:
                live.transcribing, live.partial = True, text
                live.add("partial", text=text)
        elif kind == "state":
            value = str(message.get("value") or "")
            if value and value != live.state:
                live.state = value
                live.add("state", v=value)
            if value == "idle":
                live.writing = False
                live.tools.clear()
            elif value in ("thinking", "speaking"):
                live.waiting_until = 0.0
        elif kind == "tool_start":
            ident = str(message.get("id") or message.get("name") or "")
            name = str(message.get("name") or "a tool")
            live.tools[ident] = name
            live.add("tool", name=name, on=True, id=ident[:80],
                     label=str(message.get("label") or message.get("title") or "")[:160])
        elif kind == "tool_end":
            ident = str(message.get("id") or message.get("name") or "")
            name = live.tools.pop(ident, None) or str(message.get("name") or "a tool")
            live.add("tool", name=name, on=False, id=ident[:80], ok=not message.get("error"))
        elif kind == "assistant_delta":
            text = str(message.get("text") or "")
            if not live.writing:
                live.writing = True
            if text:
                live.add("delta", text=text)
        elif kind == "assistant_retract":
            live.add("retract")
        elif kind == "assistant_done":
            live.writing = False
            live.add("done", text=str(message.get("text") or ""))
        elif kind == "audio_start":
            live.voice_on = True
            live.voice_bytes = 0
            live.add("voice", on=True)
        elif kind == "audio_end":
            live.voice_on = False
            live.add("voice", on=False, bytes=live.voice_bytes)
        elif kind == "turn_end":
            live.writing = False
            live.tools.clear()
            live.add("turn_end", how=str(message.get("ended") or message.get("how") or "")[:20] or None)
        elif kind == "error":
            live.add("error", text=str(message.get("message") or "")[:300])


def sound_out(device: dict | None, size: int) -> None:
    """A piece of Rouh's voice sent to the robot: the first after a pause is the answer's first sound."""
    who = _whose(device)
    if who is None:
        return
    with _lock:
        live = _of(who)
        t = time.time()
        if t - live.voice_at > 1.5:
            live.add("sound_out")
        live.voice_at = t
        live.voice_bytes += int(size or 0)


def no_words(device: dict | None, seconds: float) -> None:
    """Rouh's speech to text found no words in what the robot sent."""
    who = _whose(device)
    if who is None:
        return
    with _lock:
        live = _of(who)
        live.transcribing = False
        live.add("no_words", s=round(float(seconds), 1))


def waiting_for_rest(device: dict | None, wait: float, mark: str) -> None:
    """Rouh's model said the question is not finished: Rouh says nothing and waits this long for the rest."""
    who = _whose(device)
    if who is None:
        return
    with _lock:
        live = _of(who)
        live.waiting_until = time.time() + float(wait)
        live.waiting_mark = str(mark or "")[:40]
        live.add("waiting", s=round(float(wait), 1), mark=live.waiting_mark)


def wait_over(device: dict | None, answering: bool) -> None:
    """The wait for the rest ended: by more words, or by running out (then what there is is answered)."""
    who = _whose(device)
    if who is None:
        return
    with _lock:
        live = _of(who)
        if live.waiting_until:
            live.waiting_until = 0.0
            live.add("wait_over", answering=bool(answering))


def own_echo(device: dict | None, text: str) -> None:
    who = _whose(device)
    if who is None:
        return
    with _lock:
        _of(who).add("own_echo", text=str(text or ""))


# --- what the wall reads -----------------------------------------------------------------------------------


def snapshot(user_id, since: int) -> dict:
    """Everything new for a wall that has seen up to `since`, and what is on now."""
    with _lock:
        live = _of(user_id)
        if since <= 0 or since > live.seq:
            got = live.events[-FIRST:]
        else:
            got = [e for e in live.events if e["seq"] > since]
        return {"boot": BOOT, "seq": live.seq, "now": round(time.time(), 3), "events": got, "on": live.now()}


def newest(user_id) -> int:
    with _lock:
        return _of(user_id).seq


async def wait(user_id, since: int, most: float = WAIT_S) -> dict:
    """The snapshot, once there is something after `since`, or after `most` seconds with nothing new.

    Polled every tenth of a second in this process: cheaper and simpler than a wake-up from every place that adds
    an event, and a tenth of a second is under what a person sees on a wall across a room.
    """
    end = time.monotonic() + max(0.0, min(most, 25.0))
    robot_seen = None
    while True:
        with _lock:
            live = _of(user_id)
            changed = live.seq != since
            robot_at = live.robot_at
        if robot_seen is None:
            robot_seen = robot_at
        # A new event, or a new robot report (its sound level moves without an event).
        if changed or robot_at != robot_seen or time.monotonic() >= end:
            return snapshot(user_id, since)
        await asyncio.sleep(0.1)


def forget_everything() -> None:
    """For a proof run: start again with nobody."""
    with _lock:
        _people.clear()
