"""The projector: the Robot chat full screen on a wall, shown by a small computer nobody touches.

Petar, 26 November 2026, in the Robot chat: he wants Rouh's screen on his home projector, which has
HDMI and no wireless, so a Raspberry Pi 3 sits behind it, plugged into its HDMI, and opens Rouh by itself
every time it is switched on. Asked for: "a projector or display mode in Rouh, meaning a full-screen view
with no clutter that follows the Robot chat and shows the cards Rouh puts on screen, readable from across
a room, and signed in safely for one device without Petar typing a password on the Pi".

So three things, and this module is the middle of all of them:

* **The wall, `/projector`** (`rouh/templates/rouh/projector.html`, `projector.js`). It rests on the orb,
  full screen, on black: the live picture of the work running now (`projector-orb.js`: the shapes, growth,
  fading and colours of the glass orb on Rouh's own page, ported to a 2D canvas, since a Raspberry Pi 3 has
  no WebGL 2), with each job's short name at its tip. A new card the Robot chat draws, or a new answer,
  comes up while the orb moves to the corner, stays about 30 seconds or as long as it takes to read, and
  goes, the orb coming back (a card is drawn by the canvas's own blocks, `app/cardblocks.js`, and the newest
  picture Rouh drew in the chat comes as a card of one picture, `picture_of`; task 200, 200-06); a job waiting
  for the person shows its question in big words (Petar, 27 November 2026: "not seeing the desktop, seeing something
  maybe orb tenticles by default unless I need to see a specific thing on screen"). It asks `feed` every
  two seconds; nothing on it can be pressed.
* **Its key.** The Pi signs in with a device key of the kind `display` (`rouh/devices.py`), made for that one
  Pi on the setup page and kept only as its hash. It reads this feed and nothing else, the WebSocket refuses
  it, and Turn off this projector ends it at once. The person's own signed-in browser reads the same feed
  with its cookie, which is how Preview it here works.
* **The setup file.** `setup_file` fills `deploy/projector/user-data.template`, a cloud-init file (the
  first-start settings Raspberry Pi OS reads from the SD card), with Rouh's address, the key and the
  installer (`deploy/projector/install.sh`). The Wi-Fi name and password are written into it by the setup
  page in the person's own browser and never reach Rouh (`projectorsetup.js`).

While a display has asked within `SHOWING_FOR` seconds, the Robot chat is told a projector is showing it
(`showing`, `rouh/robotchat.py`), so a card it draws there is seen rather than wasted.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import threading
import time
from pathlib import Path

log = logging.getLogger("rouh.projector")

#: The display key's name: one projector per person, so making a new setup file ends the old Pi's key.
NAME = "projector"
#: How many of the chat's newest rows the wall is sent, to find what was heard and what was answered.
ROWS = 12
#: Seconds after a display's last read that the Robot chat is still told a projector is showing it.
SHOWING_FOR = 120

_HERE = Path(__file__).resolve().parent.parent / "deploy" / "projector"
TEMPLATE = _HERE / "user-data.template"
INSTALLER = _HERE / "install.sh"

_seen: dict[str, float] = {}
_seen_lock = threading.Lock()


def saw(user_id: str) -> None:
    """A display of this person's has just asked for the wall."""
    with _seen_lock:
        _seen[str(user_id)] = time.time()


def showing(user_id: str) -> bool:
    """Whether a projector of this person's is showing their Robot chat right now."""
    with _seen_lock:
        at = _seen.get(str(user_id))
    return at is not None and time.time() - at < SHOWING_FOR


# --- the wall's feed -----------------------------------------------------------------------------------


def _text_of(row: dict) -> str:
    """The words of one transcript row as the page would draw them, plain."""
    for key in ("text", "content"):
        got = row.get(key)
        if isinstance(got, str):
            if key == "content" and got[:1] in "[{":
                try:
                    blocks = json.loads(got)
                except ValueError:
                    return got.strip()
                return _blocks_text(blocks)
            return got.strip()
    return ""


def _blocks_text(blocks) -> str:
    if isinstance(blocks, str):
        return blocks.strip()
    if isinstance(blocks, dict):
        blocks = [blocks]
    out = []
    for b in blocks or []:
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str):
            out.append(b["text"])
    return "\n".join(out).strip()


def heard_and_said(rows: list[dict]) -> tuple[dict | None, dict | None]:
    """The newest thing the person said and Rouh's answer to it, from a chat's newest rows, oldest first.

    The answer is the newest of Rouh's rows after that question, and None while it is still to come.
    A note, a notice or a row with no words (a tool's line alone) is neither.
    """
    from . import robotchat

    heard = said = None
    for row in rows:
        if row.get("note") or row.get("notice"):
            continue
        text = _text_of(row)
        if not text:
            continue
        if row.get("role") == "user":
            spoken = text.startswith(robotchat.HEARD)
            if spoken:
                text = text[len(robotchat.HEARD):].strip()
            heard = {"id": row.get("id"), "text": text, "ts": row.get("ts"), "spoken": spoken}
            said = None
        elif row.get("role") == "assistant":
            said = {"id": row.get("id"), "text": text, "ts": row.get("ts")}
    return heard, said


def _picture_card(card: dict) -> dict:
    """A card as the wall needs it: what it shows, without where it is kept."""
    keep = ("card_id", "title", "description", "blocks", "at", "version", "versions")
    return {k: card.get(k) for k in keep if k in card}


#: The kinds of picture the wall is handed: what a browser draws and Pillow reads.
PICTURE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif")
#: The most a picture is sent to the wall at, which is its projector's own size (a ViewSonic at 1280x800).
PICTURE_MOST = (1280, 800)


def picture_of(rows: list[dict]) -> dict | None:
    """The newest picture Rouh put in the chat (`make_picture`, `change_picture`), as the wall needs it.

    Task 200, 27 November 2026: Petar asked the Robot chat for a picture of a mouse, it was drawn in the chat,
    and the wall never showed it. A picture Rouh draws is an attachment on its answer, not a card, and the wall
    read only cards and words. So the newest such picture is the wall's news too, as a card with one picture.
    """
    for row in reversed(rows):
        if row.get("role") != "assistant" or row.get("note") or row.get("notice"):
            continue
        for f in reversed(row.get("attachments") or []):
            if not isinstance(f, dict) or f.get("kind") != "image" or f.get("media_type") not in PICTURE_TYPES:
                continue
            made = f.get("made") if isinstance(f.get("made"), dict) else {}
            return {"id": str(f.get("id") or ""), "ts": row.get("ts"), "name": f.get("name"),
                    "prompt": str(made.get("prompt") or "")[:400],
                    "width": made.get("width"), "height": made.get("height")}
    return None


def _picture_as_card(pic: dict) -> dict:
    """A picture of the chat's as a card of one picture block, so the wall draws it as the canvas draws one."""
    from urllib.parse import quote

    block = {"block": "image", "src": "/api/projector/picture?id=" + quote(pic["id"]), "alt": pic.get("prompt") or ""}
    if pic.get("width") and pic.get("height"):
        block["width"], block["height"] = pic["width"], pic["height"]
    return {"card_id": "picture-" + pic["id"], "title": "", "blocks": [block], "at": pic.get("ts"), "picture": True}


def _when(value) -> float:
    """A card's or a row's time as seconds, whichever way it is written; 0 when it has none."""
    if isinstance(value, (int, float)):
        return float(value)
    if hasattr(value, "timestamp"):
        return float(value.timestamp())
    if isinstance(value, str) and value:
        try:
            return float(value)
        except ValueError:
            from datetime import datetime

            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return 0.0
    return 0.0


def picture_file(user_id: str, att_id: str) -> tuple[bytes, str] | None:
    """A picture of this person's Robot chat, made no bigger than the wall, as (bytes, media type); else None.

    Only a picture of their own Robot chat is read: the display key reads that chat and nothing else.
    """
    import io

    from PIL import Image

    from . import robotchat, runtime

    record = runtime.files.get(f"{robotchat.PREFIX}{user_id}", str(att_id or ""))
    if record is None or str(record.get("media_type") or "") not in PICTURE_TYPES:
        return None
    try:
        with Image.open(record["path"]) as im:
            im.thumbnail(PICTURE_MOST)
            out = io.BytesIO()
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                im.save(out, "PNG", optimize=False)
                return out.getvalue(), "image/png"
            im.convert("RGB").save(out, "JPEG", quality=86)
            return out.getvalue(), "image/jpeg"
    except (OSError, ValueError):
        log.warning("a picture of the Robot chat could not be read for the projector", exc_info=True)
        return None


def feed(user_id: str) -> dict:
    """What the wall shows for this person: their Robot chat's newest card, what was heard and said."""
    from . import artifacts, robotchat, runtime

    chat = f"{robotchat.PREFIX}{user_id}"
    memory = runtime.memory
    if memory.chat(chat) is None:
        rows: list[dict] = []
        last_id = None
    else:
        rows, _older = memory.transcript_page(chat, ROWS)
        last_id = memory.last_message_id(chat)
    heard, said = heard_and_said(rows)
    card = None
    if artifacts.enabled():
        try:
            got = artifacts.history(chat, memory.task_of(chat), None, 1)
            card = _picture_card(got[0]) if got else None
        except Exception:  # noqa: BLE001 - one card that cannot be read must not blank the wall
            log.warning("the newest card of %s could not be read", chat, exc_info=True)
    # The newest picture Rouh drew in the chat, when it is newer than the newest card: the wall's news then.
    pic = picture_of(rows)
    if pic is not None and pic["id"] and (card is None or _when(pic.get("ts")) >= _when(card.get("at"))):
        card = _picture_as_card(pic)
    turn = runtime.Turns.of(chat)
    live = turn.picture() if turn is not None else None
    answering = bool(live)
    # The words of an answer still being written, so the wall shows them as they come.
    so_far = str(live.get("said") or "").strip() if live else ""
    out = {"chat": chat, "title": robotchat.CHAT_TITLE, "heard": heard, "said": said, "card": card,
           "answering": answering, "so_far": so_far, "last_id": last_id}
    out["version"] = hashlib.sha256(json.dumps(out, sort_keys=True, default=str).encode()).hexdigest()[:16]
    # The work running now, for the orb the wall rests on (`projector-orb.js`). Outside the version, which
    # says only whether the card or the words changed: the orb moves all the time and is drawn on its own.
    out["tree"] = work_tree()
    # The person's own glass-orb settings, from the orb's cog on their screen, so the wall's orb draws with them
    # (task 200, 200-05). None when they never saved any: the wall uses the design's.
    out["orb3d"] = orb_settings(user_id)
    out["living"] = orb_living(user_id)
    # How the wall is laid out: the live view of the voice or the resting wall, the orb shown or not (200-09).
    out["view"] = view_of(user_id)
    out["now"] = time.time()
    return out


# --- how the wall is laid out: the voice's live view, and the orb shown or hidden (task 200, step 200-09) -----
#
# Petar, 29 November 2026, 10:02: "since we are in for a long-term debugging session ... the orb should be small and
# in the top-right corner ... the status of what is going on, should be in the top left ... I want to see the chat
# going on ... lets have the ability/tools to ask rouh to show orb or hide orb on the projector." So the wall has two
# layouts: the resting wall of 200-04 to 200-07 (the orb, and news over it), and the live view (`live`: the status
# of every part of the voice top left, the orb small top right, the chat of every turn with each of its steps). Kept
# as the person's own setting (`settings.PROJECTOR`), read by the wall with its feed, and changed by Rouh's
# `projector` tool when they say so ("show the orb", "hide the orb", "the debug view off").

#: The layout when the person never chose one: the resting wall, with the orb.
VIEW_DEFAULT = {"live": False, "orb": True}


def _identity(user_id: str):
    from types import SimpleNamespace

    from .models import User

    org_id = User.objects.filter(pk=user_id).values_list("org_id", flat=True).first()
    return None if org_id is None else SimpleNamespace(user_id=user_id, org_id=org_id)


def view_of(user_id: str) -> dict:
    """{"live": bool, "orb": bool}: how this person's wall is laid out."""
    from . import runtime, settings

    try:
        who = _identity(user_id)
        got = runtime.user_settings.get(who, settings.PROJECTOR) if who is not None else None
    except Exception:  # noqa: BLE001 - the wall as it was beats a blank one
        log.warning("the projector's layout could not be read", exc_info=True)
        got = None
    out = dict(VIEW_DEFAULT)
    if got:
        if "live" in got:
            out["live"] = bool(got["live"])
        if "orb" in got:
            out["orb"] = bool(got["orb"])
    return out


def set_view(user_id: str, live: bool | None = None, orb: bool | None = None) -> dict:
    """Change this person's wall's layout; the wall takes it within a second or two. The layout now."""
    from . import runtime, settings

    who = _identity(user_id)
    if who is None:
        raise ValueError("Nobody is signed in.")
    now = view_of(user_id)
    if live is not None:
        now["live"] = bool(live)
    if orb is not None:
        now["orb"] = bool(orb)
    runtime.user_settings.put(who, settings.PROJECTOR, {"live": int(now["live"]), "orb": int(now["orb"])})
    return now


def orb_living(user_id: str) -> bool:
    """Whether the orb's branches are drawn in the living shape here, as on Rouh's page (`rouh/web/views.py`)."""
    from . import switches
    from .models import User

    try:
        org_id = User.objects.filter(pk=user_id).values_list("org_id", flat=True).first()
        return org_id is not None and switches.on("orb_living_tentacles", org_id)
    except Exception:  # noqa: BLE001 - the older shape beats a blank wall
        log.warning("the orb's shape for the projector could not be read", exc_info=True)
        return False


def orb_settings(user_id: str) -> dict | None:
    """This person's glass-orb settings as saved from the orb's cog (`settings.ORB3D`), or None."""
    from types import SimpleNamespace

    from . import runtime, settings
    from .models import User

    try:
        org_id = User.objects.filter(pk=user_id).values_list("org_id", flat=True).first()
        if org_id is None:
            return None
        return runtime.user_settings.get(SimpleNamespace(user_id=user_id, org_id=org_id), settings.ORB3D)
    except Exception:  # noqa: BLE001 - the orb drawn with the design's settings beats a blank wall
        log.warning("the orb settings for the projector could not be read", exc_info=True)
        return None


#: The most nodes of the work tree the wall is sent: a Raspberry Pi 3 draws them thirty times a second.
TREE_NODES = 400


def _trimmed(node: dict, budget: list[int], depth: int = 0) -> dict | None:
    """One node of the work tree as the wall's orb needs it: what it is, its state and when, and a waiting
    job's question."""
    if budget[0] <= 0 or not isinstance(node, dict):
        return None
    budget[0] -= 1
    out = {k: node[k] for k in ("id", "kind", "state", "opened_at", "closed_at", "ms") if node.get(k) is not None}
    label = node.get("label")
    if isinstance(label, str) and label:
        out["label"] = label[:80]
    # A job waiting for the person: its question, which the wall shows in big words.
    asking = node.get("asking")
    if isinstance(asking, str) and asking and node.get("state") == "waiting":
        out["asking"] = asking[:400]
    kids = []
    if depth < 8:
        for kid in node.get("children") or []:
            got = _trimmed(kid, budget, depth + 1)
            if got is not None:
                kids.append(got)
    if kids:
        out["children"] = kids
    return out


def work_tree() -> dict | None:
    """Everything running now, as the orb on Rouh's own page draws it, trimmed for the wall; None if unreadable."""
    from . import runtime

    try:
        return _trimmed(runtime.tree_snapshot(), [TREE_NODES])
    except Exception:  # noqa: BLE001 - the orb going still must never blank the wall
        log.warning("the work tree could not be read for the projector", exc_info=True)
        return None


# --- its key and its setup file -----------------------------------------------------------------------


def state(user_id: str, org_id: str) -> dict:
    """Whether this person has a projector, and when it last asked for the wall."""
    from . import devices

    live = [d for d in devices.listed(user_id, org_id)
            if d.get("kind") == "display" and d.get("name") == NAME and not d.get("revoked_at")]
    d = live[-1] if live else None
    return {"set_up": d is not None,
            "created_at": d.get("created_at") if d else None,
            "last_seen_at": d.get("last_used_at") if d else None,
            "showing": showing(user_id) if d else False}


def make(user_id: str, org_id: str, origin: str) -> str:
    """A new key for this person's projector (ending the one before) and the setup file that carries it.

    The file still has the Wi-Fi name, password, country and time zone to be filled in by the setup page,
    in the person's browser, so they never pass through Rouh.
    """
    from . import devices

    origin = str(origin or "").strip().rstrip("/")
    if not origin.startswith(("https://", "http://")):
        raise ValueError("Rouh's address starts with https://.")
    key, _rec = devices.add(user_id, org_id, NAME, kind="display")
    return setup_file(origin, key)


def setup_file(origin: str, key: str) -> str:
    def b64(text: str) -> str:
        return base64.b64encode(text.encode("utf-8")).decode("ascii")

    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("{{URL_B64}}", b64(origin))
            .replace("{{KEY_B64}}", b64(key))
            .replace("{{INSTALL_B64}}", b64(INSTALLER.read_text(encoding="utf-8"))))


def turn_off(user_id: str, org_id: str) -> int:
    """End this person's projector's key: the wall says it is not set up within two seconds."""
    from . import devices

    with _seen_lock:
        _seen.pop(str(user_id), None)
    return devices.revoke(user_id, org_id, NAME)


# --- pairing: a projector already running, given its key without a file -------------------------------
#
# Petar, 27 November 2026: his Pi was set up by hand with the desktop Raspberry Pi OS, not from the setup
# file, so it had no way to receive its key. Now the wall with no key asks for a pairing (`pair_start`):
# Rouh gives it a short code to show and a long secret ticket to keep. The person, signed in, types the
# code on the setup page (`pair_claim`); that makes the display key, ending any before it, and holds it for
# the ticket alone, which the wall collects once (`pair_take`) and keeps. The key never appears on any
# screen or in any message. Codes last ten minutes and are kept in memory only, as `_seen` is.

PAIR_FOR = 600
PAIR_MOST = 24
#: Letters and digits nobody misreads across a room: no 0/O, 1/I/L, 2/Z, 5/S, 8/B.
PAIR_LETTERS = "ACDEFGHJKMNPQRTUVWXY34679"
CLAIM_TRIES = 10

_pairs: dict[str, dict] = {}          # sha256 of the ticket -> {code, at, key}
_claims: dict[str, list[float]] = {}  # user id -> when their wrong codes were typed
_pairs_lock = threading.Lock()


def _ticket_id(ticket: str) -> str:
    return hashlib.sha256(str(ticket or "").encode()).hexdigest()


def _forget_old(now: float) -> None:
    for tid in [t for t, p in _pairs.items() if now - p["at"] > PAIR_FOR]:
        _pairs.pop(tid, None)


def code_of(text: str) -> str:
    """A code as typed, in its plain form: capitals, nothing but the code's own letters."""
    return "".join(c for c in str(text or "").upper() if c in PAIR_LETTERS)


def pair_start() -> dict:
    """A new pairing for a wall with no key: the code it shows and the ticket it keeps secret."""
    import secrets

    now = time.time()
    ticket = secrets.token_urlsafe(32)
    with _pairs_lock:
        _forget_old(now)
        while len(_pairs) >= PAIR_MOST:
            _pairs.pop(min(_pairs, key=lambda t: _pairs[t]["at"]))
        taken = {p["code"] for p in _pairs.values()}
        code = ""
        while not code or code in taken:
            code = "".join(secrets.choice(PAIR_LETTERS) for _ in range(6))
        _pairs[_ticket_id(ticket)] = {"code": code, "at": now, "key": None}
    return {"ticket": ticket, "code": code[:3] + "-" + code[3:], "expires_in": PAIR_FOR}


def pair_claim(user_id: str, org_id: str, typed: str) -> bool:
    """The person, signed in, typed the code their wall shows: make its key. False for a wrong or old code.

    Raises PermissionError after CLAIM_TRIES wrong codes in ten minutes, so a code cannot be guessed.
    """
    from . import devices

    code = code_of(typed)
    now = time.time()
    with _pairs_lock:
        _forget_old(now)
        tries = [t for t in _claims.get(str(user_id), []) if now - t < PAIR_FOR]
        _claims[str(user_id)] = tries
        if len(tries) >= CLAIM_TRIES:
            raise PermissionError("Too many wrong codes. Wait ten minutes, then try the code on the wall again.")
        tid = next((t for t, p in _pairs.items() if p["code"] == code and p["key"] is None), None)
        if tid is None or len(code) != 6:
            tries.append(now)
            return False
        _pairs[tid]["key"] = "making"
    try:
        key, _rec = devices.add(user_id, org_id, NAME, kind="display")
    except Exception:
        with _pairs_lock:
            if tid in _pairs:
                _pairs[tid]["key"] = None
        raise
    with _pairs_lock:
        if tid in _pairs:
            _pairs[tid]["key"] = key
    log.info("a projector was paired for user %s", user_id)
    return True


def pair_take(ticket: str) -> dict:
    """What the wall holding this ticket gets: its key once, then nothing; or that it must wait or start again."""
    tid = _ticket_id(ticket)
    with _pairs_lock:
        _forget_old(time.time())
        got = _pairs.get(tid)
        if got is None:
            return {"state": "gone"}
        key = got["key"]
        if key and key != "making":
            _pairs.pop(tid, None)
            return {"state": "paired", "key": key}
    return {"state": "waiting"}
