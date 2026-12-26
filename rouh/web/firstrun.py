"""The first run of a fresh installation: from nobody to a Rouh that answers, in the browser.

On the server an installation's owner is made by ``python manage.py setup``
(SETUP.md), typed by whoever installs it. In the containers
(`deploy/container/`) nobody types anything: the person starts the stack, from
Rouh for Mac or with ``docker compose up``, and Rouh's page takes them through
the first run, one thing per screen, each at its own address so Back, a reload
and a restart of Rouh land where the person was:

1. ``/setup/connect``: a Connected Rouh or an Independent Rouh, before
   anything about the person is asked, so they know whether what they fill in
   is for an account or not (Petar, 8 November 2026, task 176). Connected is on
   the left and the primary choice, Independent beside it, quieter (Petar,
   9 November 2026: "let connected be on the left and in different color button
   and border. Should be the primary choice."). Before the owner is made the
   choice is kept in the browser's session. Connected is the owner's rouh.land
   account: once the owner is made, rouh.land emails the address a six-digit
   code (`birth.ask_email_code`), and ``/setup/email`` ("Check your email")
   waits for it; only a right code (`birth.check_email_code`) goes on to the
   birth on the birth service (``ROUH_BIRTH_URL``, rouh.land unless an
   installation names its own), which is born straight into that account and
   given its official name (`birth.be_born` with the code's ticket), and asks
   the relay for its own phone address (`rouh/relay.py`). Step 176-20, Petar,
   9 November 2026: "Email verification moves before the birth, and it uses a
   code." Before it a link was emailed after the birth (step 176-16), which is
   still how Anatomy, You, Your account confirms a Rouh born with no account
   (`birth.ask_account`). Independent has none. Independent: no name, no keys, only the nickname its person
   gives it (Petar, 4 November 2026). If rouh.land cannot be reached, a Connected
   choice stays independent too, and is connected later on Your profile. What the
   independent kind is called is `birth.INDEPENDENT`, and nowhere else.
   Since 4 December 2026 Independent is not open (`birth.INDEPENDENT_OPEN`): its card stays,
   dimmed and labelled Coming soon, cannot be pressed, and a choice of it is refused here, on
   the email screen and in `setup_api.py`, so Connected is the only way through.
2. ``/setup/you``: first and last name, both required, email, and a password,
   whose rules are listed before typing and turn green as they are met. One
   account, the owner's alone (decisions 1 and 2), kept on this computer. The
   email is how the owner signs in; the password is the way in while this Rouh
   cannot send email yet (`rouh/signin.py`, 4 November 2026).
3. ``/setup/born``: born: Name (in orange, as on every later screen),
   Birthday and URL, each a plain line; or independent, "Your Rouh is ready". Either way it always answers
   to Rouh, and the owner may give it a nickname (changed any time on Anatomy,
   Rouh Land Account, Rouh profile).
4. ``/setup/brain``: an Anthropic, OpenAI or Google key, required, with each company's
   guide shown beside the box from the start and the key checked the moment it
   is pasted (decision 3).
5. ``/setup/mode``: how freely Rouh may act, Ask first (Restricted) or Unrestricted, with Ask first
   already picked, one line each and where to change it later (Petar, 16 December 2026, task 232,
   T1; `rouh/mode_intro.py`). Its Continue is the owner's own press of the switch. Not on the
   Creator Rouh, and asked once; the chat asks once more on the second day or at the third chat.
6. ``/setup/voice``: optional, and only while there is no ElevenLabs key (task 98,
   gap G13, 25 November 2026): what voice is, what ElevenLabs costs
   (`speech.SETUP_WORDS`, the same words the voice popup says), a box for the
   key, checked by ElevenLabs and kept the way Anatomy, Connections, Keys keeps
   it (`service_keys.save`), and Skip for now. The first run is already over
   when it shows: skipping it loses nothing, and voice is set up any time from
   the voice popup.

No screen shows, asks for or mentions recovery words or keys. The words were the
fourth screen until 4 November 2026.

Then General, the chat, with one message from Rouh already in it (`GREETING`)
rather than the empty welcome with things to try (Petar, 8 November 2026); the
chat takes over for a first reminder, Google, Telegram, the phone and getting to know the person
(decision 5; the built-in rule ``new-rouh``).

**The setup code.** Nobody ever types or sees it, and it is still what stops
whoever reaches the page first from taking the installation, because no
installation can tell for sure that only its own machine reaches it: a tunnel or
any port forward puts a Mac's page on the internet.

1. The containers' entrypoint writes a code into ``ROUH_FIRST_RUN_CODE_FILE``
   on a start that finds no owner, and ``python manage.py setup_link`` prints
   the whole address for anybody running Docker by hand. Rouh for Mac reads the
   file and opens ``/setup?code=...`` from every button, reading it afresh
   each time.
2. This page takes the code out of the address at once: a right one is kept in
   the browser's session and the browser is sent on, so it is never on the
   screen or in a bookmark.
3. Without it the page says in one line how to open it properly.

The code is also how the owner signs in again
from this machine, never the one that set this Rouh up: that one opens the first
run as often as it is asked (a reload, a second tab) until the owner is made, and
is dead from that moment (`retire_code`, `_spent`). A fresh code, which nobody
has used, takes its place in the file, signs the owner in once, and is replaced
by another. On a Linux server none is left in the file, because the ``rouh`` command
asks the core for a fresh one when it needs it (`end_code`). That is Rouh for Mac's Open Rouh, unchanged: it opens
the coded address for as long as the file is there. Signing in through the
birth service's accounts replaces it once that service offers them.

The way through is kept in the owner's own settings (``SETTING``), so an owner
made any other way - on a server, before this page - is never sent here.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time

from django.contrib.auth import alogin
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.validators import validate_email
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render

from . import claude_signin
from .common import client_ip

log = logging.getLogger("rouh.firstrun")

#: The setup code in an address of ours, as a log line carries it.
_CODE_IN_PATH = re.compile(r"(/setup\?(?:[^\s\"#]*&)?code=)[^&\s\"#]+")


class HideSetupCodes(logging.Filter):
    """Keep the setup code out of the log, which the docker group reads: until a new Rouh has its owner, whoever has
    the code can become it. Opening ``/setup?code=...`` put it in uvicorn's line for the request (found by the nightly
    whole install, 25 December 2026, task 196). The same shape as `password_reset.HideResetTokens`."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_CODE_IN_PATH.sub(r"\1(code)", one) if isinstance(one, str) else one for one in record.args)
        if isinstance(record.msg, str):
            record.msg = _CODE_IN_PATH.sub(r"\1(code)", record.msg)
        return True


PATH = "/setup"
#: The screens, in order, each at ``/setup/<screen>``.
SCREENS = ("connect", "you", "email", "born", "words", "brain")

#: Where a right code is kept once it has been taken out of the address.
SESSION_KEY = "firstrun_code"
#: Independent or Connected, chosen before the owner is made, kept in the session until then.
CHOICE_KEY = "firstrun_choice"
#: The owner's way through the screens, in their own settings (`UserSetting`).
SETTING = "first_run"

#: What the page says when it is opened without a right code: one line for each way Rouh runs.
OPEN_IT_PROPERLY = "Open Rouh from the Rouh menu bar app on your Mac: press Open Rouh."
WITH_DOCKER = "Running Docker yourself? Run this, then open the address it prints:"
LINK_COMMAND = "docker compose exec core python manage.py setup_link"

#: What Rouh has already said in General when the person first gets there (Petar, 8 November 2026,
#: task 176): their first name as they typed it. Since 1 December 2026 (workspace task 197, step 197-29) it
#: tells the story every other place tells (the line, the line under it and the safety line, decided in
#: step 197-15, "computer or server" as Petar asked in step 176-19), says plainly what waits for the
#: owner's yes (a change to Rouh's own code does not), and offers a first reminder, which needs nothing
#: connected, before the connections (the rule ``new-rouh``, version 3). On 2 December 2026 (step 197-43) its
#: words follow the story as decided again in 197-39: "sets that up", "can be taken back", "I draft; you send",
#: and no "pays" (with a card saved, the nightly run may pay for a service without asking).
GREETING = ("Hi {name}, I\u2019m {rouh}. Ask me anything you\u2019d ask an assistant, and anything about me too: "
            "\u201cWhere\u2019s what I asked yesterday?\u201d or \u201cHow do I connect my calendar?\u201d "
            "When you\u2019re lost, just ask me. Every chat in your Chats is still me, and I remember the others.")
#: Since 16 December 2026 it is this short invitation: Petar, after the first person other than him set up a Rouh of her
#: own and could not tell where to go, asked for the first message to make a new person feel "when I need help,
#: I just ask it": short, in Rouh's own name, inviting questions about anything and about Rouh itself, with
#: two concrete examples. What Rouh is and the first reminder are the rule ``new-rouh``'s now (version 4).
#: Since 17 December 2026 (Chats first, designs/chats-first/) it says once that every chat is Rouh and remembers
#: the others, now that General is one chat among the rest.
#: What the greeting answers, for the model alone: a conversation the model is sent starts with the person's
#: turn (`memory.repair_history`), so Rouh's first words are the answer to this note, the way a finished job's
#: report is answered (Petar, 9 November 2026, task 176: "the very first message that is sent doesn't get
#: attached to the conversation"). What to do next is the rule ``new-rouh`` (`rule_defaults_fallback.json`).
GREETED = ("{note} {name} has just finished setting up this Rouh and opened General for the first time. "
           "{kind} Your first message to them is the one below.]")
#: Which kind of Rouh the owner chose, said in that note: what the phone can reach depends on it.
KIND_SAID = {True: "It is a Connected Rouh: it has a rouh.land account and its own URL through rouh.land's relay.",
             False: "It is an Independent Rouh: it has no rouh.land account and no URL of its own."}

#: The companies whose key gives Rouh a brain on this page: their chats (and, for Anthropic and
#: OpenAI, their terminals). Google beside them since 7 December 2026 (Petar: "on the screen between
#: choosing claude and openai, add google"): its key answers the chats through `rouh/compat.py`, and
#: is kept as the organisation's own Google key, the one the Models page shows (`providerkeys.save`).
COMPANIES = {
    "anthropic": {"name": "Anthropic", "product": "Claude", "starts": "sk-ant-",
                  "console": "the Claude Console", "use": "key_check_anthropic"},
    "openai": {"name": "OpenAI", "product": "ChatGPT", "starts": "sk-",
               "console": "the OpenAI Platform", "use": "key_check_openai"},
    "google": {"name": "Google", "product": "Gemini", "starts": "AIza",
               "console": "Google AI Studio", "use": "key_check_google"},
}
#: How each company's key starts, to say which box a key pasted into the wrong one belongs in.
_LOOKS = (("sk-ant-", "anthropic", "an Anthropic"), ("AIza", "google", "a Google"), ("sk-", "openai", "an OpenAI"))


# --- the code ------------------------------------------------------------------------------------


def code_file() -> str:
    return os.environ.get("ROUH_FIRST_RUN_CODE_FILE", "").strip()


def _code() -> str:
    path = code_file()
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def new_code() -> str:
    """Write a fresh code in place of the old one, and give it back; "" when there is no file to write."""
    path = code_file()
    if not path:
        return ""
    code = secrets.token_urlsafe(18)
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".new.", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(code + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return code


#: Which code may sign the owner in, in `AppState`: the SHA-256 of the one written since they were made, or
#: "before" once the code of an installation with no owner yet was replaced at a start. Any other code in the
#: file while there is an owner is one that was there before them, so it may have been used to set this Rouh up.
FRESH_KEY = "setup_code_retired"
#: One use of a code at a time, so two requests with the same one cannot both sign in.
_USING = threading.Lock()


def _sum(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _fresh() -> str:
    from rouh.models import AppState

    return AppState.objects.filter(key=FRESH_KEY).values_list("value", flat=True).first() or ""


def _mark(said: str) -> None:
    from rouh.models import AppState

    AppState.objects.update_or_create(key=FRESH_KEY, defaults={"value": said})


def _spent(code: str) -> bool:
    """Whether this code was in the file before the owner was made: it set this Rouh up, and is dead."""
    return has_owner() and _fresh() != _sum(code)


def fresh_code() -> str:
    """Put a code nobody has used in the file, good for one sign-in once there is an owner."""
    code = new_code()
    if code and has_owner():
        _mark(_sum(code))
    return code


def live_code() -> str:
    """The code in the file, or a fresh one when there is none or it opens nothing any more."""
    code = _code()
    return code if code and not code_expired() and not _spent(code) else fresh_code()


def on_a_server() -> bool:
    """Set up by the Linux installer, whose ``rouh`` command asks the core for a code when it needs one
    (``manage.py setup_code``, ``setup_link``). Rouh for Mac reads the file instead, so there it always has one."""
    return code_hours() > 0


def forget_code() -> None:
    """Take the code out of its file."""
    try:
        os.unlink(code_file())
    except FileNotFoundError:
        pass


def end_code() -> None:
    """The code in the file has been used: on a server none is left, elsewhere a fresh one is written."""
    if not code_file():
        return
    if on_a_server():
        forget_code()
    else:
        fresh_code()


def retire_code() -> None:
    """The owner has just been made: the code that set this Rouh up is dead (Petar, 25 December 2026: "It should
    work only once and then be dead"). Never raises: the owner is made, and a code that could not be replaced
    is refused all the same (`_spent`), until the next start replaces it."""
    try:
        end_code()
    except Exception:  # noqa: BLE001 - the first run goes on
        log.exception("first run: the setup code could not be replaced after the owner was made")


def retire_old_code() -> bool:
    """At a start, before any request: end a code that opens nothing, and once, on an installation with no owner
    yet, the one that may be in a log from before `HideSetupCodes`, since it could claim the Rouh. Not a hosted
    Rouh's with no owner: its customer was shown the link with that code once (`rouh/hosted.py`)."""
    from rouh import hosted

    code = _code()
    if not code:
        return False
    if has_owner():
        if not _spent(code) and not code_expired():
            return False
        end_code()
    else:
        if _fresh() or hosted.enabled() or code_expired():
            return False
        new_code()
        _mark("before")
    log.info("first run: the setup code from before was replaced, so one in an old log opens nothing")
    return True


def _use(code: str) -> bool:
    """Whether this code signs the owner in, which ends it: only once, whoever else brings it."""
    with _USING:
        if not _right(code):
            return False
        end_code()
        return True


#: How long a setup code lasts while the Rouh has no owner (task 176, step 176-25): set by the Linux
#: installer to 24 hours, after Portainer's time window on the first claim, so a code that leaked
#: (an old terminal's scrollback, a log) is dead by the next day. ``rouh setup`` writes a new one.
#: Once there is an owner it is as long as a sign-in link ``rouh open`` or ``setup_link`` printed lasts.
#: Unset or 0, a code lasts until it is used, as Rouh for Mac has always had it.
CODE_HOURS_SETTING = "ROUH_SETUP_CODE_HOURS"


def code_hours() -> float:
    try:
        return max(0.0, float(os.environ.get(CODE_HOURS_SETTING, "").strip() or 0))
    except ValueError:
        return 0.0


def code_age() -> float | None:
    """Seconds since the code was written, None when there is none."""
    path = code_file()
    try:
        return max(0.0, time.time() - os.stat(path).st_mtime) if path else None
    except OSError:
        return None


def code_expired() -> bool:
    """A code older than its hours."""
    hours = code_hours()
    age = code_age()
    return bool(hours) and age is not None and age > hours * 3600


def _right(code: str) -> bool:
    expected = _code()
    if not (expected and code) or not hmac.compare_digest(code.encode(), expected.encode()):
        return False
    if code_expired():
        log.warning("first run: a setup code older than %s hours was refused", code_hours())
        return False
    if _spent(code):
        log.warning("first run: the code that set this Rouh up was refused, now that it has its owner")
        return False
    return True


def _kept(request: HttpRequest) -> str:
    """The right code this browser brought, kept in its session; "" when it brought none."""
    code = request.session.get(SESSION_KEY, "")
    return code if isinstance(code, str) and _right(code) else ""


def has_owner() -> bool:
    from rouh.models import User

    return User.objects.filter(is_active=True, is_guest=False).exists()


def the_owner():
    """The installation's owner: its first active account that is not a guest."""
    from rouh.models import User

    return User.objects.filter(is_active=True, is_guest=False).order_by("date_joined", "pk").first()


def open_now() -> bool:
    """Whether the first-run page is open: a code to check, and no owner yet."""
    return bool(_code()) and not has_owner()


def owner_way_in() -> dict | None:
    """How the owner of a containers' Rouh signs in, for the sign-in page; None elsewhere."""
    if not code_file():
        return None
    return {"mac": OPEN_IT_PROPERLY, "docker": WITH_DOCKER, "command": LINK_COMMAND}


# --- the owner's way through ---------------------------------------------------------------------


def record(user) -> dict:
    """What the owner has done of the first run, or {} for an owner who never had one."""
    from rouh.models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(user.pk), name=SETTING)
             .values_list("value", flat=True).first())
    try:
        held = json.loads(value) if value else {}
    except (TypeError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def _save(user, **changes) -> dict:
    from rouh.models import UserSetting

    held = record(user)
    held.update(changes)
    UserSetting.objects.bulk_create(
        [UserSetting(user_id=str(user.pk), org_id=user.org_id or "", name=SETTING,
                     value=json.dumps(held, ensure_ascii=False), updated_at=time.time())],
        update_conflicts=True, unique_fields=["user_id", "name"], update_fields=["org_id", "value", "updated_at"])
    return held


def unfinished(user) -> bool:
    """Whether this person is the owner part way through the first run."""
    if not getattr(user, "is_authenticated", False):
        return False
    held = record(user)
    # chose_later: Connected chosen after a birth with no first run (`relay.linked_later`), not a first run.
    return bool(held) and not held.get("done_at") and not held.get("chose_later")


def _born(user) -> bool:
    from rouh import birth, hosted

    row = birth.current(str(user.org_id))
    if row is None:
        return False
    # A hosted Rouh is born at its first start, with no account (`rouh/hosted.py`): its email code
    # is what puts it in its owner's rouh.land account, so it waits for that as any other does.
    return not hosted.enabled() or birth.in_account(row)


def next_screen(user) -> str:
    """The first screen this owner has not done, or "" when the first run is over (or never was)."""
    held = record(user)
    if not held or held.get("done_at") or held.get("chose_later"):
        return ""
    if "connected" not in held:
        return "connect"
    if held.get("connected") and held.get("email_wait") and not _born(user):
        return "email"
    if not held.get("named_at"):
        return "born"
    return "brain"


def next_path(user) -> str:
    screen = next_screen(user)
    return f"{PATH}/{screen}" if screen else "/"


def key_states(user) -> dict:
    """Each company's key as the brain screen shows it: "ok", "no_credit" or ""."""
    from rouh import providerkeys

    keys = record(user).get("keys") or {}
    out = {}
    for company in COMPANIES:
        state = (keys.get(company) or {}).get("state", "")
        # A key that works is one the chats really have.
        out[company] = state if state != "ok" or providerkeys.has(company, str(user.org_id)) else ""
    return out


def guiding(org_id: str) -> bool:
    """Whether the chat is to take the owner through the rest of setting up: the first run is
    finished, a few days ago at most (the built-in rule ``new-rouh``)."""
    owner = the_owner()
    if owner is None or str(owner.org_id or "") != str(org_id or ""):
        return False
    done = record(owner).get("done_at") or 0
    return bool(done) and time.time() - done < GUIDE_DAYS * 86400


#: How long after the first run the chat offers the next steps of setting up.
GUIDE_DAYS = 14


# --- the pages -----------------------------------------------------------------------------------


def _who(user):
    from rouh import runtime

    return runtime.tenancy.current(user)


def _zone_of(user):
    from rouh import clock
    from rouh.models import UserSetting

    value = (UserSetting.objects.filter(user_id=str(user.pk), name=clock.SETTING)
             .values_list("value", flat=True).first())
    try:
        name = (json.loads(value) or {}).get("zone") if value else ""
    except (TypeError, ValueError, AttributeError):
        name = ""
    return clock.zone_named(name) or clock.zone_named(os.environ.get("ROUH_DEFAULT_ZONE", "")) or clock.DEFAULT


def service_name() -> str:
    """The birth service a Rouh connects to, as the screens name it: the host of its address
    (`birth.defaults`, ``ROUH_BIRTH_URL``), "rouh.land" unless an installation names its own."""
    from urllib.parse import urlparse

    from rouh import birth

    host = (urlparse(birth.defaults()[0]).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _rouh_name(user) -> str:
    from rouh import birth

    row = birth.current(str(user.org_id))
    if row is not None:
        return row.name
    # A free Rouh has no name: what its owner calls it, else Rouh.
    return birth.nickname(str(user.org_id), str(user.pk)) or birth.EVERY_ROUH


def _render(request: HttpRequest, screen: str, *, status: int = 200, **values) -> HttpResponse:
    from rouh import birth

    values.setdefault("step", {"connect": 1, "you": 2, "email": 2, "born": 3, "brain": 4, "key": 4}.get(screen, 0))
    values.setdefault("independent", birth.INDEPENDENT)
    values.setdefault("independent_open", birth.INDEPENDENT_OPEN)
    values.setdefault("soon", birth.SOON)
    from rouh import hosted

    values.setdefault("hosted", hosted.enabled())
    values.setdefault("known_email", hosted.owner_email())
    response = render(request, "rouh/firstrun.html", {"screen": screen, **values}, status=status)
    response["Cache-Control"] = "no-store"
    # No other site is told this page's address. Not "no-referrer", which
    # makes the form's own post arrive from nowhere.
    response["Referrer-Policy"] = "same-origin"
    return response


#: What a hosted Rouh's page says when it is opened without a right code (`rouh/hosted.py`).
OPEN_HOSTED = ("Open this Rouh with the setup link from your account on {service}. If it is set up already, "
               "sign in instead; if not, ask {service} for a new link.")


def _not_open(request: HttpRequest, status: int = 200) -> HttpResponse:
    from rouh import hosted

    if hosted.enabled():
        return _render(request, "closed", status=status, hosted=True,
                       hosted_words=OPEN_HOSTED.format(service=service_name()))
    return _render(request, "closed", status=status, mac=OPEN_IT_PROPERLY, docker=WITH_DOCKER,
                   command=LINK_COMMAND)


#: The pages the setup code may send its owner on to, once signed in (``/setup?code=...&next=``).
#: Rouh for Mac's "Sign In" for a subscription opens Claude's or Codex's (a ChatGPT plan) page this way
#: (task 140, step 140-12: a Claude or an OpenAI plan, the person's choice).
AFTER_SIGN_IN = {"/setup/claude", "/setup/codex"}


def _go(where: str) -> HttpResponseRedirect:
    return HttpResponseRedirect(where, status=303)


async def setup(request: HttpRequest) -> HttpResponse:
    """``/setup``: where every button of Rouh for Mac lands, with the code in the address."""
    if request.method not in ("GET", "HEAD"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD"})
    given = request.GET.get("code", "")
    owner = await asyncio.to_thread(has_owner)
    if given:
        # Taken out of the address at once, whatever it is.
        if not await asyncio.to_thread(_right, given):
            log.warning("first run: a wrong setup code from %s", client_ip(request))
            return _go(PATH)
        if not owner:
            await request.session.aset(SESSION_KEY, given)
            return _go(f"{PATH}/connect")
        from rouh import hosted, relay

        if hosted.enabled() and relay.through(request):
            # A hosted Rouh's code never signs its owner in from the internet: once it has its owner,
            # they sign in with their email and password (`rouh/hosted.py`).
            log.warning("first run: a hosted Rouh's setup code from %s after its owner was made, refused",
                        client_ip(request))
            return _go("/login")
        # The owner, signed in from this machine; the code that did it is dead at once.
        if not await asyncio.to_thread(_use, given):
            return _go(PATH)
        person = await asyncio.to_thread(the_owner)
        await alogin(request, person, backend="rouh.accounts.CaseInsensitiveBackend")
        log.info("first run: the owner %s signed in with the setup code from %s", person.username, client_ip(request))
        where = await asyncio.to_thread(next_path, person)
        # Rouh for Mac's "Sign In" goes on to Claude's or Codex's page, once the first run is over.
        if where == "/" and request.GET.get("next") in AFTER_SIGN_IN:
            where = request.GET["next"]
        return _go(where)
    if not owner:
        if not code_file():
            raise Http404
        if await asyncio.to_thread(_kept, request):
            return _go(f"{PATH}/connect")
        return await asyncio.to_thread(_not_open, request)
    user = await request.auser()
    if not user.is_authenticated:
        return _go("/login")
    return _go(await asyncio.to_thread(next_path, user))


# --- 2. you --------------------------------------------------------------------------------------


def _you_values(choice: str, said: dict, problems: dict) -> dict:
    """What the you screen draws: what was typed, what was wrong, the password's rules from the
    start (`rouh/password_rules.py`), and which kind of Rouh was chosen, which the words follow.
    A hosted Rouh fills in the email its customer signed up with (`hosted.owner_email`), so the
    whole setup asks for it once (Petar, 7 December 2026: "one email for entire setup")."""
    from rouh import hosted, password_rules
    from rouh import site as _site

    known = hosted.owner_email()
    if known and "email" not in said:
        said = {**said, "email": known}
    return {"said": said, "problems": problems, "connected": choice == "connected",
            "service": service_name(), "known_email": known,
            "terms_url": _site.url("/terms/"), "privacy_url": _site.url("/privacy/"),
            "password_rules": password_rules.for_page({"email": said.get("email", "")}, username_is_email=True)}


def _make(request: HttpRequest, connected: bool = False) -> tuple[object | None, dict, dict]:
    """The owner, from the form: (the account, what was said, the problem with each field). Both
    names are asked for (Petar, 8 December 2026: "people have two names and we should request
    those"), and a Connected Rouh's owner agrees to rouh.land's Terms first, a tick kept with when."""
    from rouh import accounts, clock

    said = {k: " ".join((request.POST.get(k) or "").split())
            for k in ("first_name", "last_name", "email", "zone")}
    said["terms"] = request.POST.get("terms") == "yes"
    problems = {}
    if not said["first_name"]:
        problems["first_name"] = "Type your first name."
    if not said["last_name"]:
        problems["last_name"] = "Type your last name."
    if connected and not said["terms"]:
        problems["terms"] = f"Tick the box to agree to {service_name()}\u2019s Terms first."
    if not said["email"]:
        problems["email"] = "Type your email."
    else:
        try:
            validate_email(said["email"])
        except ValidationError:
            problems["email"] = "That doesn't look like an email address. Check it for a typing mistake."
    # A password, set once here: the way in while this Rouh cannot send email (4 November 2026). Once
    # it can, a link to the email is the way in and the password stays a quiet fallback.
    password, again = request.POST.get("password1") or "", request.POST.get("password2") or ""
    if not password:
        problems["password"] = "Choose a password, for when Rouh cannot email you yet."
    elif password != again:
        problems["password"] = "The two passwords are not the same."
    else:
        from django.contrib.auth.password_validation import validate_password

        from rouh.models import User

        try:
            validate_password(password, User(username=said["email"], email=said["email"],
                                              first_name=said["first_name"], last_name=said["last_name"]))
        except ValidationError as exc:
            problems["password"] = " ".join(exc.messages)
    if problems:
        return None, said, problems
    email = said["email"].lower()
    zone = clock.zone_named(said["zone"])
    try:
        # The same command a server's owner is made with, and the same rules. The password is
        # made up and thrown away at once: this owner signs in from this machine (`setup`).
        call_command("setup", username=email, email=email, first_name=said["first_name"],
                     last_name=said["last_name"], password=secrets.token_urlsafe(32),
                     zone=zone.key if zone else os.environ.get("ROUH_DEFAULT_ZONE", "").strip(),
                     no_migrate=True, verbosity=0)
    except CommandError as exc:
        return None, said, {"email": str(exc)}
    retire_code()
    user = accounts.get_user(email)
    user.set_password(password)
    user.save(update_fields=["password"])
    from rouh import signin

    signin.set_primary(user, email, source="setup")
    from rouh import site as _site

    _save(user, made_at=time.time(), zone=zone.key if zone else "",
          **({"terms_agreed_at": time.time(), "terms_url": _site.url("/terms/")} if connected else {}))
    log.info("first run: the owner %s was made from %s", email, client_ip(request))
    return user, said, {}


async def you(request: HttpRequest) -> HttpResponse:
    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD, POST"})
    if await asyncio.to_thread(has_owner):
        user = await request.auser()
        return _go(await asyncio.to_thread(next_path, user) if user.is_authenticated else "/login")
    if not code_file():
        raise Http404
    if not await asyncio.to_thread(_kept, request):
        if request.method == "POST":
            log.warning("first run: a setup without the right code from %s", client_ip(request))
        return await asyncio.to_thread(_not_open, request, 403 if request.method == "POST" else 200)
    choice = await request.session.aget(CHOICE_KEY)
    if choice == "own" and not _independent_open():
        # Chosen before Independent closed: it is chosen again, now from Connected alone.
        await request.session.apop(CHOICE_KEY, None)
        choice = None
    if choice not in ("connected", "own"):
        # Independent or Connected comes first, so the person knows what this is for.
        return _go(f"{PATH}/connect")
    if request.method != "POST":
        return await asyncio.to_thread(lambda: _render(request, "you", **_you_values(choice, {}, {})))
    user, said, problems = await asyncio.to_thread(_make, request, choice == "connected")
    if user is None:
        return await asyncio.to_thread(lambda: _render(request, "you", status=400,
                                                       **_you_values(choice, said, problems)))
    await request.session.apop(SESSION_KEY, None)
    await request.session.apop(CHOICE_KEY, None)
    await alogin(request, user, backend="rouh.accounts.CaseInsensitiveBackend")
    # Rouh's own scheduled work, for the owner just made, rather than at the next look.
    from rouh import runtime

    runtime.own_work_now()
    # The kind chosen before the owner was made: Connected asks for the email code now, and is born
    # once it is typed (step 176-20); Independent goes straight on.
    await asyncio.to_thread(_choose, user, choice == "connected")
    return _go(await asyncio.to_thread(next_path, user))


# --- the screens after it, all the owner's -------------------------------------------------------


async def _owner_at(request: HttpRequest, screen: str):
    """The signed-in owner, if this screen is theirs to see now; else where to send them."""
    user = await request.auser()
    if not user.is_authenticated:
        return None, _go("/login")
    nxt = await asyncio.to_thread(next_screen, user)
    if not nxt:
        return None, _go("/")
    # A screen already done may be gone back to; one not reached yet may not.
    if SCREENS.index(screen) > SCREENS.index(nxt):
        return None, _go(f"{PATH}/{nxt}")
    return user, None


# --- 1. independent or connected -----------------------------------------------------------------


def _choose(user, connected: bool) -> None:
    _save(user, connected=connected, chose_at=time.time(), email_wait=bool(connected))
    if not connected:
        # Independent: no birth, no name and no keys (4 November 2026).
        return
    # Connected: the owner's email is confirmed with a code before the birth (Petar, 9 November 2026,
    # task 176, step 176-20: "Email verification moves before the birth, and it uses a code"), so it
    # is born straight into its rouh.land account. The code goes now; the email screen waits for it.
    _send_code(user)


#: The email screen's own words for each refusal rouh.land gives (`birth.CodeRefused.why`).
CODE_WORDS = {
    "wrong": "That code is not right. Check the 6 digits in the email and type them again.",
    "expired": "That code has expired. Press Resend code for a new one.",
    "tries": "Too many wrong tries for that code. Press Resend code for a new one.",
    "replaced": "A newer code was sent since, and only the newest one works. Use the newest email, or press Resend code.",
    "used": "That code was used already. Press Resend code for a new one.",
    "unknown": "rouh.land does not know that code. Press Resend code for a new one.",
    "ticket": "Your email needs confirming again. Press Resend code for a new one.",
    "limit": "Too many codes went to this address in the last hour. Use the newest one, or try again later.",
    "mail": "rouh.land could not send the email just now. Try again in a few minutes.",
    "email": "That doesn't look like an email address. Check it for a typing mistake.",
}
UNREACHABLE = "rouh.land could not be reached just now. Try again in a moment."


def _code_words(exc, to: str = "", sent_at: float | None = None) -> str:
    """The words for a refusal, naming the birth service as this installation calls it."""
    return _said(exc, to, sent_at).replace("rouh.land", service_name())


def _said(exc, to: str = "", sent_at: float | None = None) -> str:
    from rouh import birth

    if isinstance(exc, birth.CodeRefused):
        if exc.why == "wrong" and exc.left:
            return CODE_WORDS["wrong"] + (f" {exc.left} tries left." if exc.left > 1 else " 1 try left.")
        if exc.why == "wait":
            # Only ever said while this Rouh holds the code that went (`_send_code`), so it is true.
            ago = f"{int(time.time() - sent_at)} seconds ago" if sent_at and 0 < time.time() - sent_at < 600 \
                else "a moment ago"
            return (f"The code sent to {to or 'this address'} {ago} still works: look for it, in spam too. "
                    f"A new one can be asked for in {_seconds(exc.seconds)}.")
        return CODE_WORDS.get(exc.why, str(exc))
    said = str(exc)
    return UNREACHABLE if "could not be reached" in said else said


def _seconds(n: int) -> str:
    n = max(int(n or 0), 1)
    return "1 second" if n == 1 else f"{n} seconds"


#: How many times Rouh asks again by itself when the first ask for a code was lost (step 140-14).
RETRIES = 3
#: rouh.land holds an address for about this long after a code goes (measured: 30 seconds).
HOLD_SECONDS = 32
#: The words while Rouh asks again by itself, kept for the screen with no count in them, so they
#: never go stale (Petar's photo, 12 November 2026: "You can ask for another in 2 seconds", long after).
LOST_WORDS = {
    "wait": ("rouh.land took the ask for a code to {to}, but its answer never reached this Rouh, so that "
             "code would not work here. Rouh asks for a new one by itself within a minute: use the email "
             "that comes after this."),
    "unreachable": ("rouh.land did not answer in time, so no code has gone yet. Rouh asks again by itself "
                    "within a minute. If two emails come, use the newest."),
    "mail": ("rouh.land could not send the email just now, so no code has gone yet. Rouh asks again by "
             "itself within a minute."),
}
GAVE_UP = ("The code could not be sent to {to} after {tries} tries. Press Send a new code to try again, or "
           "go on as an Independent Rouh and connect later.")
#: The same while Independent is not open yet (`birth.INDEPENDENT_OPEN`): there is no other way on.
GAVE_UP_CONNECTED = ("The code could not be sent to {to} after {tries} tries. Press Send a new code to try "
                     "again, in a few minutes if it still does not come.")


def _lost(exc) -> str:
    """Which kind of lost ask this is, when asking again later can mend it; else ""."""
    from rouh import birth

    if isinstance(exc, birth.CodeRefused):
        return exc.why if exc.why in ("wait", "mail") else ""
    return "unreachable" if "could not be reached" in str(exc) else ""


def _send_code(user, *, by_itself: int = 0) -> str:
    """Ask rouh.land to email the owner a new code; "" when it went, else what to say.

    When this Rouh holds no code it can use and the ask was lost on the way (no answer in time, or
    rouh.land counted a code whose answer never came here, or its mail was down), the screen says so
    plainly and Rouh asks again by itself, up to `RETRIES` times (task 140, step 140-14, 12 November
    2026: "I had to press send again multiple times to get that going")."""
    from rouh import birth, signin

    email = signin.primary(user) or (user.email or "")
    held = record(user)
    usable = bool(held.get("email_ticket")) and held.get("email_to") == email
    for attempt in (1, 2):
        try:
            got = birth.ask_email_code(email)
            break
        except birth.Refused as exc:
            log.info("first run: rouh.land did not email a code (%s): %s",
                     "a resend" if usable else f"no usable code, try {by_itself + 1}", exc)
            if (usable and attempt == 1 and isinstance(exc, birth.CodeRefused) and exc.why == "wait"
                    and exc.seconds <= 3):
                # Pressed a breath before the hold ends: wait those seconds rather than refuse.
                time.sleep(exc.seconds + 0.5)
                continue
            if usable:
                # A resend refused for now: the code before still works. Said once, not kept.
                return _code_words(exc, email, sent_at=held.get("email_sent_at"))
            kind = _lost(exc)
            if kind and by_itself < RETRIES:
                words = LOST_WORDS[kind].format(to=email)
                wait = (exc.seconds + 2) if kind == "wait" and getattr(exc, "seconds", 0) else HOLD_SECONDS
                _save(user, email_to=email, email_ticket="", email_problem=words.replace("rouh.land", service_name()),
                      email_retries=by_itself + 1)
                _again_later(user, email, wait, by_itself + 1)
                return words.replace("rouh.land", service_name())
            gave_up = GAVE_UP if birth.INDEPENDENT_OPEN else GAVE_UP_CONNECTED
            words = gave_up.format(to=email, tries=by_itself + 1) if kind else _code_words(exc, email)
            _save(user, email_to=email, email_ticket="", email_problem=words.replace("rouh.land", service_name()))
            return words.replace("rouh.land", service_name())
    _save(user, email_to=email, email_ticket=got["ticket"], email_sent_at=time.time(),
          email_minutes=got["minutes"], email_problem="", account_email=email)
    if by_itself:
        log.info("first run: the code went to %s when Rouh asked again by itself (try %d)", email, by_itself + 1)
    return ""


def _again_later(user, email: str, seconds: float, tries: int) -> None:
    """Ask rouh.land again in `seconds`, by itself, if the owner is still waiting on a code."""
    import threading

    def again() -> None:
        from django.db import close_old_connections

        close_old_connections()
        try:
            from rouh.models import User

            fresh = User.objects.filter(pk=user.pk).first()
            if fresh is None:
                return
            now = record(fresh)
            from rouh import signin

            if (not now.get("email_wait") or not now.get("connected") or now.get("email_ticket")
                    or (signin.primary(fresh) or fresh.email or "") != email):
                return  # A code came another way, the email changed, or the owner went on.
            _send_code(fresh, by_itself=tries)
        except Exception:  # noqa: BLE001 - a background ask never takes Rouh down
            log.exception("first run: asking rouh.land again for the email code failed")
        finally:
            close_old_connections()

    t = threading.Timer(max(float(seconds), 1.0), again)
    t.daemon = True
    t.start()


def _born_with(user, ticket: str) -> str:
    """The birth, with the confirmed code's ticket: born into the rouh.land account. "" when born."""
    from rouh import birth

    try:
        birth.connect(_who(user), email_ticket=ticket)
    except birth.Refused as exc:
        log.info("first run: the email is confirmed, but the birth did not go: %s", exc)
        return _code_words(exc)
    _save(user, email_wait=False, email_ticket="", email_problem="", account_problem="")
    # Its own address on the relay, asked for now, and open as soon as it is granted (Petar,
    # 8 November 2026: "the relay should be working immediately at the registration", `rouh/relay.py`).
    from rouh import relay

    if relay.enabled() and not relay.hostname():
        relay.claim_soon(user)
    return ""


def _check_code(user, typed: str) -> tuple[str, bool]:
    """The typed code: (what to say, whether it is born now)."""
    from rouh import birth

    from rouh import signin

    code = signin.code_in(typed)
    if len(code) != 6:
        return "Type the 6 digits from the email.", False
    held = record(user)
    ticket = held.get("email_ticket") or ""
    if not ticket:
        return CODE_WORDS["unknown"], False
    if held.get("email_confirmed") != ticket:
        try:
            birth.check_email_code(ticket, code)
        except birth.Refused as exc:
            return _code_words(exc), False
        _save(user, email_confirmed=ticket)
    bad = _born_with(user, ticket)
    if bad:
        return f"Your email is confirmed, but the birth did not go: {bad} Press Confirm again.", False
    return "", True


def _change_email(user, typed: str) -> str:
    """A new address for the owner, and a new code to it; "" when it went, else the problem."""
    from rouh import accounts, signin

    email = " ".join(str(typed or "").split()).lower()
    try:
        validate_email(email)
    except ValidationError:
        return "That doesn't look like an email address. Check it for a typing mistake."
    other = accounts.get_user(email)
    if other is not None and other.pk != user.pk:
        return "That email belongs to another account on this Rouh."
    if email != (user.email or "").lower():
        # The owner signs in with this address: it replaces the one typed before, which was wrong.
        user.username, user.email = email, email
        user.save(update_fields=["username", "email"])
        signin.set_primary(user, email, source="setup", keep_old=False)
    return _send_code(user)


def _email_values(user, **more) -> dict:
    held = record(user)
    return {"email_to": held.get("email_to") or "", "minutes": held.get("email_minutes") or 15,
            "sent": bool(held.get("email_ticket")), "service": service_name(),
            "problem": held.get("email_problem") or "", **more}


async def email(request: HttpRequest) -> HttpResponse:
    """``/setup/email``: "Check your email", the code rouh.land emailed, before a Connected birth."""
    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD, POST"})
    user, away = await _owner_at(request, "email")
    if away:
        return away
    if await asyncio.to_thread(next_screen, user) != "email":
        return _go(await asyncio.to_thread(next_path, user))
    if request.method != "POST":
        return await asyncio.to_thread(lambda: _render(request, "email", **_email_values(user)))
    do = request.POST.get("do", "")
    if do == "independent" and not _independent_open():
        from rouh import birth

        values = await asyncio.to_thread(_email_values, user, problem=birth.NOT_YET)
        return await asyncio.to_thread(lambda: _render(request, "email", status=409, **values))
    if do == "independent":
        # The email never came, or rouh.land cannot be reached: it goes on as Independent and can
        # connect later, in Anatomy, Your Rouh.
        await asyncio.to_thread(_save, user, connected=False, email_wait=False, email_ticket="")
        return _go(f"{PATH}/born")
    if do == "resend":
        bad = await asyncio.to_thread(_send_code, user)
        values = await asyncio.to_thread(_email_values, user, problem=bad,
                                         notice="" if bad else "A new code is on its way. Only the newest one works.")
        return await asyncio.to_thread(lambda: _render(request, "email", status=429 if bad else 200, **values))
    if do == "change":
        bad = await asyncio.to_thread(_change_email, user, request.POST.get("email", ""))
        values = await asyncio.to_thread(_email_values, user, problem=bad, changing=bool(bad),
                                         typed=request.POST.get("email", ""),
                                         notice="" if bad else "The code is on its way to your new address.")
        return await asyncio.to_thread(lambda: _render(request, "email", status=400 if bad else 200, **values))
    bad, born_now = await asyncio.to_thread(_check_code, user, request.POST.get("code", ""))
    if born_now:
        return _go(f"{PATH}/born")
    values = await asyncio.to_thread(_email_values, user, problem=bad, code_problem=True)
    return await asyncio.to_thread(lambda: _render(request, "email", status=400, **values))


def _independent_open() -> bool:
    from rouh import birth

    return birth.INDEPENDENT_OPEN


def _choices() -> tuple[str, ...]:
    """What ``/setup/connect`` takes: Connected, and Independent only once it is open."""
    return ("connected", "own") if _independent_open() else ("connected",)


async def connect(request: HttpRequest) -> HttpResponse:
    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD, POST"})
    if not await asyncio.to_thread(has_owner):
        # The very first screen: nothing about the person yet, so the choice waits in the session.
        if not code_file():
            raise Http404
        if not await asyncio.to_thread(_kept, request):
            if request.method == "POST":
                log.warning("first run: a choice without the right code from %s", client_ip(request))
            return await asyncio.to_thread(_not_open, request, 403 if request.method == "POST" else 200)
        if request.method == "POST" and request.POST.get("choice") in _choices():
            await request.session.aset(CHOICE_KEY, request.POST["choice"])
            return _go(f"{PATH}/you")
        held = await request.session.aget(CHOICE_KEY)
        return await asyncio.to_thread(_render, request, "connect", chosen=held or "",
                                       service=await asyncio.to_thread(service_name))
    # An owner made before the choice came first (before 8 November 2026) chooses here, after.
    user, away = await _owner_at(request, "connect")
    if away:
        return away
    if request.method == "POST":
        choice = request.POST.get("choice")
        if choice in _choices():
            await asyncio.to_thread(_choose, user, choice == "connected")
            return _go(await asyncio.to_thread(next_path, user))
    held = await asyncio.to_thread(record, user)
    chosen = "" if "connected" not in held else ("connected" if held["connected"] else "own")
    return await asyncio.to_thread(_render, request, "connect", chosen=chosen,
                                   service=await asyncio.to_thread(service_name))


# --- or: bring back your copy (a hosted Rouh only) -----------------------------------------------

RESTORE_PATH = f"{PATH}/restore"


def _restore_values(**more) -> dict:
    from rouh import hosted, offsite_setup

    state = hosted.restore_state()
    copy = state.get("copy") or {}
    total, got = int(copy.get("bytes") or 0), int(state.get("got") or 0)
    return {"restore": state, "service": service_name(),
            "kinds": {k: {"name": v["name"], "where": v["where"]} for k, v in offsite_setup.KINDS.items()},
            "copy_size": _size(total), "copy_got": _size(got),
            "copy_share": min(100, int(got * 100 / total)) if total else 0,
            "copy_made": _made(copy.get("made")), **more}


def _size(n: int) -> str:
    n = int(n or 0)
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.0f} MB"
    return f"{max(n, 0) / 1e3:.0f} kB"


def _made(at) -> str:
    from datetime import datetime, timezone

    try:
        when = datetime.fromtimestamp(float(at), timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return ""
    return f"{when.day} {when.strftime('%B %Y, %H:%M')} UTC"


def _bad_field(said: str) -> str:
    """Which field a refusal is about, to outline it: the words name it."""
    for word, field in (("password", "password"), ("keys", "keys"), ("Account ID", "where"), ("region", "where"),
                        ("bucket", "bucket")):
        if word in said:
            return field
    return ""


async def _restore_door(request: HttpRequest) -> HttpResponse | None:
    """Only a hosted Rouh with no owner yet, opened with its setup code; else where to go."""
    from rouh import hosted

    if not hosted.enabled():
        raise Http404
    if await asyncio.to_thread(has_owner):
        # Set up, or brought back: its owner signs in.
        return _go("/login")
    if not code_file():
        raise Http404
    if not await asyncio.to_thread(_kept, request):
        if request.method == "POST":
            log.warning("first run: a copy to bring back without the right code from %s", client_ip(request))
        return await asyncio.to_thread(_not_open, request, 403 if request.method == "POST" else 200)
    return None


async def restore(request: HttpRequest) -> HttpResponse:
    """``/setup/restore``: Bring back your copy, from the person's own R2 or S3 bucket (`rouh/hosted.py`)."""
    from rouh import hosted

    if request.method not in ("GET", "HEAD", "POST"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD, POST"})
    away = await _restore_door(request)
    if away:
        return away
    if request.method != "POST":
        return await asyncio.to_thread(lambda: _render(request, "restore", **_restore_values()))
    said = {k: (request.POST.get(k) or "").strip() for k in ("kind", "where", "bucket", "key_id")}
    try:
        await asyncio.to_thread(hosted.start_restore, said["kind"], said["where"], said["bucket"], said["key_id"],
                                request.POST.get("secret") or "", request.POST.get("password") or "")
    except hosted.Refused as exc:
        # What was typed comes back, but never the secret or the password.
        return await asyncio.to_thread(lambda: _render(request, "restore", status=400,
                                                       **_restore_values(problem=str(exc), said=said,
                                                                         bad=_bad_field(str(exc)))))
    log.info("first run: a copy is being brought back, from %s", client_ip(request))
    return _go(RESTORE_PATH)


async def restore_state(request: HttpRequest) -> HttpResponse:
    """``/setup/restore/state``: how bringing the copy back stands, for the page to follow."""
    from django.http import JsonResponse

    if request.method not in ("GET", "HEAD"):
        return HttpResponse(status=405, headers={"Allow": "GET, HEAD"})
    away = await _restore_door(request)
    if away:
        return JsonResponse({"state": "gone", "go": away["Location"] if away.has_header("Location") else ""},
                            status=200 if away.status_code in (302, 303) else 403)
    values = await asyncio.to_thread(_restore_values)
    state = values["restore"]
    return JsonResponse({"state": state.get("state", "none"), "said": state.get("said", ""),
                         "got": values["copy_got"], "size": values["copy_size"], "share": values["copy_share"]},
                        headers={"Cache-Control": "no-store"})


# --- 3. born -------------------------------------------------------------------------------------


def _born_values(user) -> dict:
    from rouh import birth
    from rouh.models import RouhNickname

    row = birth.current(str(user.org_id))
    zone = _zone_of(user)
    from datetime import datetime

    at = datetime.fromtimestamp(row.born_at, zone) if row else None
    nick = RouhNickname.objects.filter(org_id=str(user.org_id), user_id=str(user.pk)).first()
    from rouh import clock

    return {"name": row.name if row else "", "born": row is not None,
            "born_day": f"{at.day} {at.strftime('%B %Y')}" if at else "",
            "born_time": at.strftime("%H:%M") if at else "", "born_place": clock.place(zone),
            "names": {"first": getattr(nick, "first_name", "") if nick else "",
                      "last": getattr(nick, "last_name", "") if nick else "",
                      "nickname": nick.nickname if nick else ""},
            "connected": bool(record(user).get("connected")), "registered": bool(row and row.registry_id),
            "service": service_name(), "owner_email": user.email or "",
            # No account box any more: a Connected Rouh is born with its email confirmed by a code
            # (step 176-20), so there is nothing left to check in the email.
            **_access_values(_address_at_birth(user))}


def _access_values(address: str) -> dict:
    """The born screen's ID and Access URL (Petar, 8 December 2026: "no url, instead, ID of the Rouh.
    Then we should have an access url"): the ID is the born address's first part, and the box holds the
    owner's own chosen name, if one is chosen already."""
    from rouh import relay

    held = relay.read() if address else {}
    chosen = str(held.get("chosen") or "")
    dom = relay.domain()
    return {"address": address, "rouh_id": address.split(".", 1)[0] if address else "", "relay_domain": dom,
            "access": chosen[: -len(dom) - 1] if chosen.endswith("." + dom) else ""}


def _choose_access(user, typed: str) -> str:
    """The Access URL typed on the born screen, taken on rouh.land (`relay.choose_name`): "" when it is
    taken or left empty, else the words to say why not. Empty keeps whatever it has: the ID's address
    always answers, and a name chosen before stays until it is changed in Anatomy, Your Rouh."""
    from rouh import relay

    if not relay.plain_name(typed):
        return ""
    try:
        free = relay.name_free(typed)
        if not free.get("available"):
            return free.get("why") or f"{free.get('address')} is taken. Try another."
        if free.get("yours"):
            return ""
        relay.choose_name(typed, user)
    except relay.Refused as exc:
        return str(exc)
    return ""


def _welcome_letter(user, values: dict, nickname: str) -> None:
    """The born screen's Next: rouh.land emails the owner everything the screen showed (Petar, 8 December
    2026: "An email should be sent with all this information upon clicking next"). Off the request, so
    Next never waits on rouh.land's mail; a letter that could not go is written down, not shown."""
    from rouh import relay

    def send():
        try:
            relay.address_letter(user, {"nickname": nickname,
                                        "birthday": f"{values['born_day']}, {values['born_time']} ({values['born_place']})"})
            log.info("first run: rouh.land emailed the born letter to the owner")
        except Exception as exc:  # noqa: BLE001 - a letter is never worth a failed Next
            log.warning("first run: the born letter could not be sent: %s", exc)
        finally:
            from django.db import connection

            connection.close()

    threading.Thread(target=send, name="born-letter", daemon=True).start()


def _address_at_birth(user) -> str:
    """The phone address the claim at birth got, waiting a moment for it; "" for none."""
    from rouh import relay

    if not record(user).get("connected") or not relay.enabled():
        return ""
    relay.claim_waited(BORN_WAITS)
    return relay.hostname()


#: How long the born screen waits for the claim at birth before it draws without the address.
BORN_WAITS = 4.0


def _name_it(user, nickname: str) -> None:
    """The nickname, the only name asked for here: it always answers to Rouh, and a first and last
    name for it are not asked for in the setup (Petar, 8 November 2026). Any it has are kept."""
    from rouh import birth
    from rouh.models import RouhNickname

    nick = RouhNickname.objects.filter(org_id=str(user.org_id), user_id=str(user.pk)).first()
    birth.set_human_names(_who(user), first=getattr(nick, "first_name", "") if nick else "",
                          last=getattr(nick, "last_name", "") if nick else "", nickname=nickname)
    _save(user, named_at=time.time())


async def born(request: HttpRequest) -> HttpResponse:
    from rouh import birth

    user, away = await _owner_at(request, "born")
    if away:
        return away
    if request.method == "POST":
        values = await asyncio.to_thread(_born_values, user)
        nickname, typed = request.POST.get("nickname", ""), request.POST.get("access", "")
        values["names"] = {**values["names"], "nickname": nickname}
        if values["rouh_id"]:
            bad = await asyncio.to_thread(_choose_access, user, typed)
            if bad:
                return await asyncio.to_thread(_render, request, "born", access_problem=bad, status=400,
                                               **{**values, "access": typed})
        try:
            await asyncio.to_thread(_name_it, user, nickname)
        except birth.Refused as exc:
            return await asyncio.to_thread(_render, request, "born", problem=str(exc), status=400,
                                           **{**values, "access": typed})
        if values["rouh_id"]:
            await asyncio.to_thread(_welcome_letter, user, values, " ".join(nickname.split()))
            # The next screen says the address was kept, and where the letter goes (trial 1252).
            return _go(f"{PATH}/brain?from=born")
        return _go(f"{PATH}/brain")
    return await asyncio.to_thread(_render, request, "born", **await asyncio.to_thread(_born_values, user))


# --- 4. a brain ----------------------------------------------------------------------------------


class Check:
    """What a pasted key came to: whether it works, and what to say."""

    def __init__(self, state: str, said: str = ""):
        self.state, self.said = state, said


def _shape(company: str, key: str) -> str:
    """What is wrong with how a pasted key looks, before anybody is asked, or ""."""
    c = COMPANIES[company]
    if not key:
        return f"Paste your {c['name']} key."
    for head, other, said in _LOOKS:
        if key.startswith(head):
            if other != company:
                return (f"That looks like {said} key. Go back and tap {COMPANIES[other]['name']} to paste "
                        "it there.")
            break
    if not key.startswith(c["starts"]):
        return (f"That isn't a {c['name']} key: they start with {c['starts']}. Copy the key again from "
                f"{c['console']}.")
    if len(key) < 30 or len(key) > 400:
        return f"That is only part of a key. Copy the whole key from {c['console']} and paste it again."
    return ""


def no_credit_words(company: str) -> str:
    return (f"Your key is right, but your {COMPANIES[company]['name']} account has no credit yet. "
            "Buy credit (step 2 of the guide), then press Check again.")


def _status(exc: BaseException) -> int:
    return int(getattr(exc, "status_code", 0) or 0)


def _no_credit(exc: BaseException) -> bool:
    from rouh import llm

    said = llm.failure(exc).lower()
    return ("credit balance" in said or "insufficient_quota" in said or "exceeded your current quota" in said
            or getattr(exc, "code", "") == "insufficient_quota")


def _bad_key(exc: BaseException) -> bool:
    """Google answers a key it does not know with 400 "API key not valid", not with 401."""
    from rouh import llm

    said = llm.failure(exc).lower()
    # The OpenAI-shaped client sometimes keeps only the second sentence, "Please pass a valid API key".
    return _status(exc) == 400 and ("api key not valid" in said or "pass a valid api key" in said)


def _model_list_failure(company: str, exc: BaseException) -> Check:
    """What the company's model-list failure says about a pasted key."""
    import anthropic
    import openai

    from rouh import llm

    c = COMPANIES[company]
    if isinstance(exc, (anthropic.AuthenticationError, openai.AuthenticationError)) or _bad_key(exc):
        return Check("wrong", f"{c['name']} doesn't know this key. It may have a typing mistake, or it "
                              f"was deleted (revoked) in {c['console']}. Copy it again, or make a new one.")
    if isinstance(exc, (anthropic.PermissionDeniedError, openai.PermissionDeniedError)):
        return Check("wrong", f"{c['name']} knows this key but won't let it be used. In {c['console']}, "
                              "make a new key with every permission, and paste that one.")
    if isinstance(exc, (anthropic.APIConnectionError, openai.APIConnectionError, asyncio.TimeoutError)):
        return Check("unreached", f"Rouh couldn't reach {c['name']}. Check this computer's internet "
                                  "connection, then press Check again.")
    return Check("unreached", f"{c['name']} didn't answer properly ({llm.failure(exc)}). Wait a "
                              "minute, then press Check again.")


def _key_trial_failure(company: str, exc: BaseException) -> Check:
    """What the trial question's failure says about the key and its credit."""
    import anthropic
    import openai

    from rouh import llm

    c = COMPANIES[company]
    if isinstance(exc, (anthropic.APIStatusError, openai.APIStatusError)):
        if _bad_key(exc):
            return _model_list_failure(company, exc)
        if _no_credit(exc):
            return Check("no_credit", no_credit_words(company))
        if _status(exc) == 429:
            # Busy, not broken: the key and the credit are there.
            return Check("ok")
        return Check("unreached", f"{c['name']} took the key, but its model said: {llm.failure(exc)}.")
    if isinstance(exc, (anthropic.APIConnectionError, openai.APIConnectionError, asyncio.TimeoutError)):
        return Check("unreached", f"Rouh couldn't reach {c['name']}. Check this computer's internet "
                                  "connection, then press Check again.")
    return Check("unreached", f"Rouh couldn't ask {c['name']}: {exc}.")


async def check_key(company: str, key: str, user) -> Check:
    """Ask the company about this key: its list of models first, which proves the key, then one
    word from its cheapest model, through the LLM service, which proves there is credit.
    Nothing is kept here."""
    import anthropic
    import openai

    from rouh import llm, llmlog
    from rouh.config import config
    from rouh.providerkeys import ENV_FIELD

    c = COMPANIES[company]
    who = await asyncio.to_thread(_who, user)
    with llmlog.about(who, purpose=c["use"], subject=company):
        if company == "anthropic":
            client = llmlog.client(key, max_retries=0)
        elif company == "google":
            client = llmlog.compat_client("google", key, config.google_base_url, max_retries=0)
        else:
            client = llmlog.openai_client(key, max_retries=0)
        try:
            await asyncio.wait_for(client.models.list(), 30)
        except (anthropic.APIStatusError, openai.APIStatusError,
                anthropic.APIConnectionError, openai.APIConnectionError, asyncio.TimeoutError) as exc:
            return _model_list_failure(company, exc)
    # The key, and only this key, for the one question: the chats are not given it until it works.
    trial = copy.copy(config)
    setattr(trial, ENV_FIELD[company], key)
    # Google's key is the organisation's own once kept, and that one would win over the trial's:
    # an organisation with no row is asked here, so only the pasted key is.
    org = "first-run-key-check" if company == "google" else None
    try:
        await llm.ask(c["use"], messages="Reply with the word OK.", max_tokens=16, who=who,
                      cfg=trial, timeout=45, org_id=org)
    except (anthropic.APIStatusError, openai.APIStatusError,
            anthropic.APIConnectionError, openai.APIConnectionError, asyncio.TimeoutError, llm.Cannot) as exc:
        return _key_trial_failure(company, exc)
    return Check("ok")


def _hold(user, company: str, key: str) -> None:
    """A right key with no credit yet, kept sealed for Check again, and given to nothing."""
    from rouh.encryption import box

    held = record(user)
    pending = dict(held.get("pending") or {})
    pending[company] = box().seal(key)
    keys = dict(held.get("keys") or {})
    keys[company] = {"state": "no_credit", "last4": key[-4:], "at": time.time()}
    _save(user, pending=pending, keys=keys)


def _held(user, company: str) -> str:
    from rouh.encryption import box

    sealed = (record(user).get("pending") or {}).get(company)
    try:
        return box().open_(sealed) if sealed else ""
    except Exception:
        return ""


def _works(user, company: str, key: str) -> None:
    """A key that works: Rouh's chats have it from this moment (`claude_signin.keep_key`), or for
    Google, as the organisation's own Google key (`providerkeys.save`), the one the Models page shows."""
    if company == "google":
        from rouh import providerkeys

        providerkeys.save(str(user.org_id), "google", key, by=str(getattr(user, "username", "") or ""))
    else:
        claude_signin.keep_key(key, company)
    held = record(user)
    pending = dict(held.get("pending") or {})
    pending.pop(company, None)
    keys = dict(held.get("keys") or {})
    keys[company] = {"state": "ok", "last4": key[-4:], "at": time.time()}
    _save(user, pending=pending, keys=keys)
    log.info("first run: a working %s key was kept", COMPANIES[company]["name"])


async def _terminal_on_key() -> None:
    """Claude Code on the Anthropic key too, when it is not signed in another way yet; never in the way."""
    try:
        status = await claude_signin._status()
        if claude_signin.state_of(status) == "signed_out":
            await claude_signin._ask("api_key", timeout=15, on=True)
    except Exception:  # the worker may not be there yet: /setup/claude does it later
        log.info("first run: Claude Code was not switched to the key now")


def key_ends(user) -> dict:
    """The last four characters of each company's key that works, for the page to say it is saved."""
    states = key_states(user)
    keys = record(user).get("keys") or {}
    return {company: str((keys.get(company) or {}).get("last4") or "") for company in COMPANIES
            if states.get(company) == "ok"}


def _brain_values(user, works: str = "") -> dict:
    states = key_states(user)
    return {"name": _rouh_name(user), "keys": states, "ends": key_ends(user),
            # The company whose key was just checked and kept: the page says so, once (trial 1198:
            # "I tapped Check it and got sent back with no 'Key works'").
            "works": COMPANIES[works] if works in COMPANIES and states.get(works) == "ok" else None,
            "claude_later": claude_signin.enabled(), "hold_help": _hold_help_on(user)}


def _hold_help_on(user) -> bool:
    """Whether the last step practises hold for help (`rouh/hold_help.py`): "Hold this button"."""
    from rouh import switches

    try:
        return switches.on(hold_help_switch(), str(user.org_id))
    except Exception:  # a first run never fails over a practice button
        return False


def hold_help_switch() -> str:
    from rouh import hold_help

    return hold_help.SWITCH


def _greet(user) -> None:
    """Rouh's first words, already in General when the person lands there, so the first page after
    the setup is the chat and not the empty welcome (Petar, 8 November 2026, task 176). Once only.

    A real exchange of General, in the same rows and the same shape as any answer: Rouh's words are
    the assistant's reply to a note from Rouh's own software (`Memory.add_message`, ``note=True``),
    which the page never draws and the model reads. So the greeting is in the history every later
    turn is sent, whichever model and tier answers. It was a notice until 9 November 2026, which the
    page draws and the model is never sent, and the next "how do I do that?" was answered as if
    nothing had been said."""
    from rouh import conversations, runtime, turnmarks

    if record(user).get("greeted_at"):
        return
    name = (getattr(user, "first_name", "") or "").strip() or _greeting_fallback(user)
    try:
        memory = runtime.memory
        # The greeting is the first chat of this Rouh (there is no General since 17 December 2026).
        general = conversations.fresh("\N{WAVING HAND SIGN} Welcome")
        kind = KIND_SAID[bool(record(user).get("connected"))]
        asked = memory.add_message(general, "user", GREETED.format(note=turnmarks.NOTE, name=name, kind=kind),
                                   note=True)
        memory.add_message(general, "assistant",
                           [{"type": "text", "text": GREETING.format(name=name, rouh=_rouh_named())}],
                           root=asked)
        memory.set_active_chat(general)
    except Exception:                               # noqa: BLE001 - the setup is over either way
        log.exception("first run: the greeting could not be written into General")
        return
    _save(user, greeted_at=time.time())


def _rouh_named() -> str:
    """The Rouh's own name, as its first message says it ("I'm Wren."), or Rouh before it has one."""
    from rouh import signin

    try:
        name = signin.rouh_name()
    except Exception:                               # noqa: BLE001 - its name is a nicety, not the greeting
        name = ""
    return "Rouh" if not name or name == "your Rouh" else name


def _greeting_fallback(user) -> str:
    return (getattr(user, "username", "") or "there").split("@")[0]


async def brain(request: HttpRequest) -> HttpResponse:
    from rouh import code_update, rescuepage

    user, away = await _owner_at(request, "brain")
    if away:
        return away
    if request.method == "POST" and request.POST.get("do") == "done":
        states = await asyncio.to_thread(key_states, user)
        if "ok" in states.values():
            await asyncio.to_thread(_save, user, done_at=time.time())
            await asyncio.to_thread(_greet, user)
            return _go(await asyncio.to_thread(after_done, user))
    values = await asyncio.to_thread(_brain_values, user, request.GET.get("works", ""))
    if request.GET.get("from") == "born" and not values.get("works"):
        values["kept"] = await asyncio.to_thread(_kept_address, user)
        values["service"] = service_name()
        # The way in when the screen is broken, told before anything breaks (Petar, 26 December 2026).
        values["recovery"] = (await asyncio.to_thread(rescuepage.link, request.build_absolute_uri("/"))).split("://")[-1]
        if values["recovery"]:
            await asyncio.to_thread(code_update.know, rescuepage.KNOWN)
    return await asyncio.to_thread(_render, request, "brain", **values)


def _kept_address(user) -> dict:
    """The address the born screen kept, said once on the next screen: the chosen one, else the ID's."""
    from rouh import relay

    held = relay.read()
    address = str(held.get("chosen") or "") or relay.hostname()
    return {"address": address, "to": user.email or ""} if address else {}


# --- 5. Ask first or Unrestricted (task 232, T1) -------------------------------------------------


def after_done(user) -> str:
    """Where Start talking goes: the question of how freely Rouh may act, while it has not been asked
    (`rouh/mode_intro.py`), then the voice step or the chat."""
    from rouh import mode_intro

    try:
        if mode_intro.setup_due(_who(user)):
            return f"{PATH}/mode"
    except Exception:  # noqa: BLE001 - the setup is over either way; the chat asks again later
        log.exception("first run: whether to ask about the mode could not be told")
    return after_brain()


def _mode_values(user, **more) -> dict:
    from rouh import handholding, mode_intro

    name = _rouh_name(user)
    return {"name": name, "words": mode_intro.SETUP, "title": mode_intro.SETUP["title"].split("{name}"), "guide": handholding.lesson_route(mode_intro.LESSON),
            "picked": "restricted", **more}


async def mode(request: HttpRequest) -> HttpResponse:
    """``/setup/mode``: Ask first or Unrestricted, Ask first already picked, for the owner once the first
    run is over (Petar, 16 December 2026, task 232, T1). Continue is the owner's own press of the switch
    (`unrestricted.OwnerPress.of`), either way, so the mode is theirs and not the default."""
    from rouh import mode_intro, unrestricted

    user = await request.auser()
    if not user.is_authenticated:
        return _go("/login")
    owner = await asyncio.to_thread(the_owner)
    if owner is None or owner.pk != user.pk:
        return _go("/")
    if await asyncio.to_thread(next_screen, user):
        return _go(await asyncio.to_thread(next_path, user))
    me = await asyncio.to_thread(_who, user)
    if not await asyncio.to_thread(mode_intro.setup_due, me):
        return _go(after_brain())
    if request.method != "POST":
        return await asyncio.to_thread(_render, request, "mode", **await asyncio.to_thread(_mode_values, user))
    chose = request.POST.get("mode") or ""
    if chose not in unrestricted.MODES:
        return await asyncio.to_thread(_render, request, "mode", status=400,
                                       **await asyncio.to_thread(_mode_values, user, problem="Pick one of the two."))

    def press():
        made = unrestricted.OwnerPress.of(request, me)
        unrestricted.flip(made, chose, how=unrestricted.PERMANENT if chose == unrestricted.UNRESTRICTED else "",
                          where="the setup")
        mode_intro.setup_answered(me, chose)

    try:
        await asyncio.to_thread(press)
        from rouh import run_access

        await run_access.now()
    except unrestricted.NotAPress as exc:
        return await asyncio.to_thread(_render, request, "mode", status=403,
                                       **await asyncio.to_thread(_mode_values, user, problem=str(exc), picked=chose))
    except Exception:  # noqa: BLE001 - said plainly, and the log has why
        log.exception("first run: the mode could not be set")
        return await asyncio.to_thread(_render, request, "mode", status=500,
                                       **await asyncio.to_thread(_mode_values, user, picked=chose,
                                                                 problem="That could not be saved. Try again."))
    log.info("first run: the owner chose %s, from %s", chose, client_ip(request))
    return _go(after_brain())


# --- 6. a voice, optional ------------------------------------------------------------------------


def after_brain() -> str:
    """Where Start talking goes: the voice step while there is no ElevenLabs key, else the chat."""
    from rouh.config import config

    return "/" if config.elevenlabs_api_key else f"{PATH}/voice"


def _voice_values(user, **more) -> dict:
    from rouh import speech

    return {"name": _rouh_name(user), "words": speech.setup_words(), **more}


async def voice(request: HttpRequest) -> HttpResponse:
    """``/setup/voice``: the optional voice step, for the owner once the first run is over."""
    from rouh import service_keys
    from rouh.config import config

    user = await request.auser()
    if not user.is_authenticated:
        return _go("/login")
    owner = await asyncio.to_thread(the_owner)
    if owner is None or owner.pk != user.pk:
        return _go("/")
    if await asyncio.to_thread(next_screen, user):
        return _go(await asyncio.to_thread(next_path, user))
    if request.method == "POST" and request.POST.get("do") == "skip":
        await asyncio.to_thread(_save, user, voice_skipped_at=time.time())
        return _go("/")
    if request.method != "POST":
        if config.elevenlabs_api_key:
            return _go("/")
        return await asyncio.to_thread(_render, request, "voice", **await asyncio.to_thread(_voice_values, user))
    key = " ".join(str(request.POST.get("key") or "").split())
    if not key:
        return await asyncio.to_thread(_render, request, "voice", status=400,
                                       **await asyncio.to_thread(_voice_values, user,
                                                                 problem="Paste your ElevenLabs key first, or press Skip for now."))
    try:
        await service_keys.save(await asyncio.to_thread(_who, user), "voice", {"ELEVENLABS_API_KEY": key})
    except service_keys.Refused as exc:
        return await asyncio.to_thread(_render, request, "voice", status=400,
                                       **await asyncio.to_thread(_voice_values, user, problem=str(exc)))
    log.info("first run: a working ElevenLabs key was kept, from %s", client_ip(request))
    return _go("/")


async def company_key(request: HttpRequest, company: str, how: bool = False) -> HttpResponse:
    """``/setup/brain/<company>``: paste a key and have it checked; with ``/how``, the guide too."""
    if company not in COMPANIES:
        raise Http404
    user, away = await _owner_at(request, "brain")
    if away:
        return away
    c = COMPANIES[company]
    states = await asyncio.to_thread(key_states, user)
    values = {"company": company, "c": c, "name": await asyncio.to_thread(_rouh_name, user),
              "state": states.get(company, ""), "how": how,
              "ends": (await asyncio.to_thread(key_ends, user)).get(company, "")}
    if request.method != "POST":
        if values["state"] == "no_credit":
            values["problem"] = no_credit_words(company)
        return await asyncio.to_thread(_render, request, "key", **values)
    if request.POST.get("do") == "again":
        key = await asyncio.to_thread(_held, user, company)
        if not key:
            return await asyncio.to_thread(_render, request, "key", status=400, problem=f"Paste your {c['name']} key again.",
                                           **{**values, "state": ""})
    else:
        # A key pasted with what was around it, or into the other company's box, is cleaned and
        # checked as its own company's (`rouh/new_owner.py`, key_clean); off, it is what was typed.
        from rouh import new_owner

        own, key, _moved = await asyncio.to_thread(new_owner.tidy, company, request.POST.get("key") or "", user)
        if own in COMPANIES and own != company:
            company, c = own, COMPANIES[own]
            values.update(company=company, c=c, state=states.get(company, ""))
        shape = _shape(company, key)
        if shape:
            return await asyncio.to_thread(_render, request, "key", status=400, problem=shape, **values)
    got = await check_key(company, key, user)
    log.info("first run: a pasted %s key came back %s, from %s", c["name"], got.state, client_ip(request))
    if got.state == "ok":
        await asyncio.to_thread(_works, user, company, key)
        if company == "anthropic":
            await _terminal_on_key()
        return _go(f"{PATH}/brain?works={company}")
    if got.state == "no_credit":
        await asyncio.to_thread(_hold, user, company, key)
        values["state"] = "no_credit"
    return await asyncio.to_thread(_render, request, "key", status=400, problem=got.said, **values)


async def company_how(request: HttpRequest, company: str) -> HttpResponse:
    return await company_key(request, company, how=True)
