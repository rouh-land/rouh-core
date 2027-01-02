"""The keys and settings of the services this Rouh uses, typed into Settings, never into a chat or a file.

Petar, 12 November 2026, when a new Mac Rouh told its owner to edit ``stack.env`` for Telegram:
"this should be done for all such integrations and connections. we should be able to save it in
there. in the settings. just like the cloudflare setup, you paste the code there, not in the chat
and not in the file on the computer directly".

So every service that needed a line in the settings file (``stack.env`` on a Mac, ``.env`` on a
server, `deploy/stack/settings.env.example`) has its fields in Anatomy, Connections, Keys
(`rouh/web/service_keys.py`, `keyspage.js`), built the way Cloudflare's page is (`rouh/cloudflare.py`):

- **Typed there, and nowhere else.** A value leaves the page in one POST, straight to the core.
  It is never in a chat, a model's prompt, a tool result, a log line, an event or an answer: the
  page is told whether a secret is set, its last four and when, and is shown back only what is no
  secret (a chat id, an address, a voice).
- **Checked first, where the service has a way to ask.** Each service asks its own API whether the
  values work (`Service.check`) before anything is kept; a refusal says what is wrong in words and
  keeps nothing. A secret left empty when the others are changed keeps the one already kept.
- **Sealed, and the organisation's.** One row per value, `ServiceKey`, sealed with this instance's
  key, keyed by the organisation, which is this installation's own (`DEFAULT_ORG_ID`): these are
  the installation's services, the way its settings file was, and only that organisation's
  administrators change them.
- **Taken up at once, with no Stop and Start.** Every place that uses one of these reads it when
  it calls, from the process's settings (`config`) or its environment, so `apply` puts what is
  kept there - a kept value wins over the settings file's, and a value taken away gives the
  settings file's back - on every save, at start (`runtime.startup`) and in a command's own
  process (`manage.py`). A service that holds something built from its key gets it again
  (`Service.after`).

The settings file still works as it always did, beneath what is kept here: an installer may
keep writing it. Nothing in this module gives the worker, a job or the model a way to read or
write any of it.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

log = logging.getLogger("rouh.service_keys")

PAGE = "/anatomy/connections/keys"
#: The organisation whose values the installation uses.
HOLD_SECONDS = 30.0
TIMEOUT = 15.0


class Refused(ValueError):
    """Not saved, with why in words a person can read: never a value that was typed."""


@dataclass(frozen=True)
class Field:
    name: str                     # the settings file's own name for it
    label: str
    secret: bool = True
    required: bool = True
    placeholder: str = ""
    hint: str = ""
    config: str = ""              # the attribute of `config` that holds it, if any


@dataclass(frozen=True)
class Service:
    id: str
    name: str
    what: str                     # what Rouh does with it, one line
    steps: tuple = ()             # where to get it, step by step
    fields: tuple = ()
    check: Callable | None = None  # (values) -> (values, said); raises Refused
    after: Callable | None = None  # () -> None: rebuild what was made from the old values
    page: str = ""                # a page of its own that sets it instead (Telegram)
    restart: str = ""             # what still waits for a restart, if anything
    links: tuple = field(default_factory=tuple)
    #: Shown on the page only to a Rouh that already has it set (`listed`): a service of one
    #: owner's own, such as the meeting library, which a new install has no use for (task 98, G16).
    only_if_set: bool = False


# --- the checks: each asks the service itself, and says nothing of what was typed -------------

def _scrub(text: str, values: dict) -> str:
    for v in values.values():
        if v and len(v) >= 6:
            text = text.replace(v, "…")
    return text


def _http(method: str, url: str, **kw):
    import httpx

    try:
        return httpx.request(method, url, timeout=TIMEOUT, **kw)
    except httpx.HTTPError as exc:
        # The kind only: httpx puts the address, which may hold a key, in its words.
        raise Refused(f"The service could not be reached from this Rouh ({type(exc).__name__}). "
                      "Nothing was saved; try again in a moment.") from None


async def _check_telegram(v: dict) -> tuple[dict, str]:
    from . import telegram_bot
    from .config import config

    try:
        username, chat = await telegram_bot.check(v.get("ROUH_TELEGRAM_BOT_TOKEN", ""),
                                                  v.get("ROUH_TELEGRAM_CHAT_ID", ""), config.telegram_api_base)
    except telegram_bot.Refused as exc:
        raise Refused(str(exc)) from None
    return {**v, "ROUH_TELEGRAM_CHAT_ID": chat}, (f"@{username} wrote to chat {chat}" if username
                                                    else f"the bot wrote to chat {chat}")


def _after_telegram() -> None:
    from . import telegram_bot

    telegram_bot.forget_held()


async def _check_app(module, v: dict) -> tuple[dict, str]:
    try:
        return await module.check(v)
    except module.Refused as exc:
        raise Refused(str(exc)) from None


async def _check_discord(v: dict) -> tuple[dict, str]:
    from . import discord_chat

    return await _check_app(discord_chat, v)


async def _check_signal(v: dict) -> tuple[dict, str]:
    from . import signal_chat

    return await _check_app(signal_chat, v)


async def _check_whatsapp(v: dict) -> tuple[dict, str]:
    from . import whatsapp_chat

    return await _check_app(whatsapp_chat, v)


async def _check_imessage(v: dict) -> tuple[dict, str]:
    from . import imessage_chat

    return await _check_app(imessage_chat, v)


def _eleven_status(r) -> str:
    try:
        d = r.json().get("detail")
        return str(d.get("status") or d.get("code") or "") if isinstance(d, dict) else ""
    except Exception:  # noqa: BLE001
        return ""


def _check_voice(v: dict) -> tuple[dict, str]:
    from . import speech
    from .config import config

    key = v["ELEVENLABS_API_KEY"]
    want = v.get("ROUH_VOICE_ID", "")
    r = _http("GET", speech.API + "/voices", headers={"xi-api-key": key})
    if r.status_code in (401, 403) and _eleven_status(r) == "missing_permissions":
        # A key made for speech alone may not list the account's voices, so it is
        # checked the way Rouh uses it: one short word, spoken with the voice asked for.
        return v, _check_voice_by_speaking(key, want or _DEFAULTS.get("voice_id") or config.voice_id)
    if r.status_code in (401, 403):
        raise Refused("ElevenLabs did not accept that key. Copy it again from elevenlabs.io, "
                      "Developers, API Keys.")
    if r.status_code >= 400:
        raise Refused(f"ElevenLabs answered {r.status_code}. Nothing was saved.")
    voices = {str(x.get("voice_id")): str(x.get("name") or "") for x in (r.json().get("voices") or [])}
    if want and voices and want not in voices:
        # The account's list holds only its own and added voices; a voice of ElevenLabs'
        # library can still speak with this key, so it is asked before it is refused.
        _check_voice_by_speaking(key, want)
        return v, "the key works, with a voice that is not in this account's list but speaks"
    return v, f"the key works{', with the voice ' + voices[want] if want in voices else ''}"


def _check_voice_by_speaking(key: str, voice: str) -> str:
    from . import speech
    from .config import config

    r = _http("POST", f"{speech.API}/text-to-speech/{voice}/stream",
              params={"output_format": "pcm_16000"}, headers={"xi-api-key": key},
              json={"text": "Hi.", "model_id": config.tts_model})
    status = _eleven_status(r)
    if r.status_code in (401, 403) and status != "missing_permissions":
        raise Refused("ElevenLabs did not accept that key. Copy it again from elevenlabs.io, "
                      "Developers, API Keys.")
    if r.status_code in (401, 403):
        raise Refused("That key may not turn text into speech. In elevenlabs.io, Developers, API Keys, "
                      "give it Text to Speech.")
    if r.status_code in (400, 404) and "voice" in status:
        raise Refused("ElevenLabs has no voice with that id for this key. Copy the id again from "
                      "elevenlabs.io, Voices.")
    if r.status_code >= 400:
        raise Refused(f"ElevenLabs answered {r.status_code}. Nothing was saved.")
    return "the key speaks with that voice"


def _check_twilio(v: dict) -> tuple[dict, str]:
    """Twilio's own answer about the account, with the SID and token typed (`rouh/calls/`)."""
    from .calls.adapters.twilio_relay import api_base

    sid = v["TWILIO_ACCOUNT_SID"].strip()
    if not sid.startswith("AC") or len(sid) != 34:
        raise Refused("An Account SID starts with AC and is 34 letters long. Copy it again from "
                      "console.twilio.com, Account Info.")
    r = _http("GET", f"{api_base()}/2010-04-01/Accounts/{sid}.json", auth=(sid, v["TWILIO_AUTH_TOKEN"].strip()))
    if r.status_code in (401, 403):
        raise Refused("Twilio did not accept that Account SID and Auth Token. Copy both again from "
                      "console.twilio.com, Account Info.")
    if r.status_code >= 400:
        raise Refused(f"Twilio answered {r.status_code}. Nothing was saved.")
    kind = str(r.json().get("type") or "")
    return v, "the account answers" + (" (a trial account: it can only call numbers verified there)"
                                       if kind == "Trial" else "")


def _check_voyage(v: dict) -> tuple[dict, str]:
    from .synapse import ai

    r = _http("POST", ai.voyage_url(v.get("VOYAGE_ENDPOINT", "")),
              headers={"Authorization": "Bearer " + v["VOYAGE_API_KEY"]},
              json={"input": ["check"], "model": ai.VOYAGE_MODELS[0], "input_type": "query",
                    "output_dimension": ai.EMBED_DIMS})
    if r.status_code in (401, 403):
        raise Refused("Voyage AI did not accept that key. Copy it again from dashboard.voyageai.com, API keys.")
    if r.status_code >= 400:
        raise Refused(f"Voyage AI answered {r.status_code}. Nothing was saved.")
    return v, "the key made a vector"


def _check_youtube(v: dict) -> tuple[dict, str]:
    from . import youtube

    # The key in Google's header, never in the address, which httpx writes to the log.
    r = _http("GET", youtube.YOUTUBE_API + "/videos", params={"part": "id", "id": "jNQXAC9IVRw"},
              headers={"X-goog-api-key": v["YOUTUBE_API_KEY"]})
    if r.status_code in (400, 401, 403):
        raise Refused("Google did not accept that key for the YouTube Data API. In console.cloud.google.com, "
                      "turn on YouTube Data API v3 for its project and copy the key again.")
    if r.status_code >= 400:
        raise Refused(f"YouTube answered {r.status_code}. Nothing was saved.")
    return v, "the key reads YouTube"


def _check_apify(v: dict) -> tuple[dict, str]:
    from .config import config

    r = _http("GET", (config.apify_url or "https://api.apify.com").rstrip("/") + "/v2/users/me",
              headers={"Authorization": "Bearer " + v["APIFY_API_TOKEN"]})
    if r.status_code in (401, 403):
        raise Refused("Apify did not accept that token. Copy it again from console.apify.com, Settings, "
                      "API & Integrations.")
    if r.status_code >= 400:
        raise Refused(f"Apify answered {r.status_code}. Nothing was saved.")
    who = str(((r.json() or {}).get("data") or {}).get("username") or "")
    return v, f"the token is {who}'s" if who else "the token works"


def _after_apify() -> None:
    try:
        from . import linkedin, runtime
        from .config import config
    except Exception:  # noqa: BLE001 - outside the server there is nothing to rebuild
        return
    tools = getattr(runtime, "tools", None)
    if tools is None:
        return
    token = config.apify_api_token
    tools.apify = linkedin.Apify(token, config.apify_url or linkedin.APIFY_URL) if token else None
    if tools.apify is not None:
        tools._linkedin_tools()        # a name already declared is left as it is


def _check_brevo(v: dict) -> tuple[dict, str]:
    from .config import config

    sender = v.get("ROUH_MAIL_FROM", "")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", sender):
        raise Refused("Give the address Rouh's letters come from, such as rouh@example.com.")
    r = _http("GET", str(config.brevo_url or "https://api.brevo.com").rstrip("/") + "/v3/account",
              headers={"api-key": v["ROUH_BREVO_API_KEY"], "accept": "application/json"})
    if r.status_code in (401, 403):
        raise Refused("Brevo did not accept that key. Make one in app.brevo.com, Settings, SMTP & API, API keys.")
    if r.status_code >= 400:
        raise Refused(f"Brevo answered {r.status_code}. Nothing was saved.")
    return v, f"the key works; letters come from {sender}"


def _check_reddit(v: dict) -> tuple[dict, str]:
    """A Reddit app's client id (and secret), asked for an app-only token (`rouh/reddit.py`)."""
    import uuid

    from . import reddit

    cid, secret = v.get(reddit.CLIENT_ID, ""), v.get(reddit.CLIENT_SECRET, "")
    data = ({"grant_type": "client_credentials"} if secret else
            {"grant_type": "https://oauth.reddit.com/grants/installed_client", "device_id": uuid.uuid4().hex[:30]})
    r = _http("POST", reddit.TOKEN_URL, data=data, auth=(cid, secret), headers={"User-Agent": reddit.USER_AGENT})
    try:
        ok = r.status_code == 200 and bool(r.json().get("access_token"))
    except ValueError:
        ok = False
    if not ok:
        raise Refused(f"Reddit did not accept that key (it answered {r.status_code}). Check its id, and its "
                      f"secret if it has one. {reddit.CLOSED}.")
    return v, "Reddit gave Rouh a token for that app"


def _check_shop_catalog(v: dict) -> tuple[dict, str]:
    """A Shopify Catalog API key, traded for an access token (`rouh/shop_catalog.py`)."""
    from . import shop_catalog

    if not shop_catalog.check_key(v.get(shop_catalog.CLIENT_ID, ""), v.get(shop_catalog.CLIENT_SECRET, "")):
        raise Refused("Shopify did not give a token for that key. Copy the client id and secret from the "
                      "Dev Dashboard, Catalogs, the key you made.")
    return v, "Shopify gave Rouh a token for that key"


def _check_shop_agent(v: dict) -> tuple[dict, str]:
    """A Shopify agent of the owner's own, instead of Rouh's checkout relay (`rouh/shop_checkout.py`,
    the second way): its published profile reads as a UCP profile, and its key gives a token."""
    from . import shop_catalog, shop_checkout

    url = v[shop_checkout.OWN_PROFILE].strip()
    if not url.startswith("https://"):
        raise Refused("The profile's address starts with https://.")
    try:
        r = _http("GET", url, headers={"Accept": "application/json"})
        doc = r.json() if r.status_code == 200 else {}
    except ValueError:
        doc = {}
    if not isinstance(doc, dict) or not isinstance(doc.get("ucp"), dict):
        raise Refused("That address does not answer with a UCP agent profile. Publish the profile first, "
                      "then give its exact address (Shopify follows no redirects).")
    if not shop_catalog.check_key(v.get(shop_checkout.OWN_ID, ""), v.get(shop_checkout.OWN_SECRET, "")):
        raise Refused("Shopify did not give a token for that key. Copy the client id and secret from the "
                      "Dev Dashboard, Catalogs, the key Shopify approved.")
    return {**v, shop_checkout.OWN_PROFILE: url}, "Shopify gave Rouh a token for that key and the profile reads"


def _after_shop_agent() -> None:
    from . import shop_checkout

    shop_checkout._own_agent.clear()
    shop_checkout.forget_status()


def _check_meetings(v: dict) -> tuple[dict, str]:
    url = re.sub(r"/api/v1/?$", "", v["MEETING_LIBRARY_URL"].strip().rstrip("/"))
    if not url.startswith("https://") and not url.startswith("http://127.0.0.1"):
        raise Refused("The library's address starts with https://.")
    # The change list: the one thing a library's service key may always read, as the sync does.
    r = _http("GET", url + "/api/v1/changes", params={"since": 0, "limit": 1},
              headers={"Authorization": "Bearer " + v["MEETING_LIBRARY_KEY"], "Accept": "application/json"})
    if r.status_code in (401, 403):
        raise Refused("The meeting library did not accept that key.")
    if r.status_code >= 400:
        raise Refused(f"The meeting library answered {r.status_code} at that address. Nothing was saved.")
    return {**v, "MEETING_LIBRARY_URL": url}, "the library answered with that key"


def _check_workspace(v: dict) -> tuple[dict, str]:
    from urllib.parse import quote, urlsplit, urlunsplit

    remote = v["ROUH_WORKSPACE_REMOTE"].strip()
    token = v.get("ROUH_WORKSPACE_REMOTE_TOKEN", "")
    if not remote.startswith("https://"):
        raise Refused("Give the repository's https address, such as https://github.com/you/workspace.git.")
    url = remote
    if token:
        parts = urlsplit(remote)
        url = urlunsplit(parts._replace(netloc=f"x-access-token:{quote(token, safe='')}@{parts.hostname}"))
    try:
        r = subprocess.run(["git", "ls-remote", "--heads", url], capture_output=True, text=True, timeout=30,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true"})
    except (OSError, subprocess.TimeoutExpired):
        raise Refused("The repository could not be reached from this Rouh. Nothing was saved.") from None
    if r.returncode != 0 and re.search(r"(?i)could not resolve|failed to connect|connection refused|timed out",
                                       r.stderr or ""):
        raise Refused("The repository could not be reached from this Rouh. Check its address. Nothing was saved.")
    if r.returncode != 0:
        raise Refused("The repository did not let Rouh in with that token. It needs Contents: read and "
                      "write on that one repository.")
    return v, "the repository answered"


def _check_offsite(v: dict) -> tuple[dict, str]:
    from . import offsite

    if bool(v.get("ROUH_OFFSITE_RECIPIENT")) == bool(v.get("ROUH_OFFSITE_PASSPHRASE")):
        raise Refused("Give one of the two to lock the copies with: an age public key (age1...) or a "
                      "long passphrase. Nothing is sent unlocked.")
    recipient = v.get("ROUH_OFFSITE_RECIPIENT", "")
    if recipient and not recipient.startswith("age1"):
        raise Refused("An age public key starts with age1.")
    s = {"endpoint": v["ROUH_OFFSITE_ENDPOINT"], "bucket": v["ROUH_OFFSITE_BUCKET"],
         "key_id": v["ROUH_OFFSITE_KEY_ID"], "secret": v["ROUH_OFFSITE_SECRET"],
         "provider": v.get("ROUH_OFFSITE_PROVIDER", ""), "region": v.get("ROUH_OFFSITE_REGION", "")}
    try:
        offsite.client(s).list_objects_v2(Bucket=s["bucket"], MaxKeys=1)
    except Exception as exc:  # noqa: BLE001 - its words, never the keys
        raise Refused("The bucket did not let Rouh in with those keys "
                      f"({type(exc).__name__}). They need Object Read & Write on that bucket.") from None
    return v, "the bucket answered"


# --- GitHub for the owner's own runs (task 191) ---------------------------------------------
#
# Petar, 20 November 2026: "why do we need to update rouh-open? this should be a default
# functionality for all rouhs that get setup from scratch". The switch on the Permissions page
# hands GitHub as the owner to their own Unrestricted runs from a standing token the key proxy
# keeps (`guard/rouh_guard/keyproxy.py`, ``github_standing.json`` in the keys volume), which until
# then only a command on the owner's Mac could put there. Now it is typed here once: checked with
# GitHub, sealed like every key on this page, and written into the keys volume for the key proxy,
# readable by its group only and by no run. A token the host's own `rouh-grant standing github`
# put there is left alone unless one is typed here, and is never taken away from here.

GITHUB_RUNS_FILE = "github_standing.json"
GITHUB_RUNS_STANDING = "standing_access.json"
#: Written into the file, so this page takes away only what it put there.
GITHUB_RUNS_SOURCE = "keys-page"


def _github_api() -> str:
    return (os.environ.get("ROUH_GITHUB_API") or "https://api.github.com").rstrip("/")


def _check_github_runs(v: dict) -> tuple[dict, str]:
    token = v["ROUH_RUNS_GITHUB_TOKEN"]
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{8,512}", token):
        raise Refused("That is not a GitHub token. Copy it again from github.com, Settings, Developer settings.")
    r = _http("GET", _github_api() + "/user", headers={"Authorization": "Bearer " + token,
                                                       "Accept": "application/vnd.github+json",
                                                       "User-Agent": "rouh-keys"})
    if r.status_code in (401, 403):
        raise Refused("GitHub did not accept that token. Make a new one at github.com, Settings, "
                      "Developer settings, and paste it again.")
    if r.status_code >= 400:
        raise Refused(f"GitHub answered {r.status_code}. Nothing was saved.")
    login = str((r.json() or {}).get("login") or "")
    return {**v, "ROUH_RUNS_GITHUB_LOGIN": login}, f"GitHub knows it as {login}" if login else "GitHub took it"


def _keys_dir() -> str:
    return os.environ.get("ROUH_KEYS_DIR", "/keys")


def _write_keys_file(name: str, text: str) -> None:
    """Into the keys volume whole or not at all, for the key proxy's group only (0640)."""
    from . import run_access

    path = os.path.join(_keys_dir(), name)
    tmp = f"{path}.{os.getpid()}.new"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        os.chown(tmp, -1, run_access.KEYS_GROUP)
    except OSError:
        pass
    os.chmod(tmp, 0o640)
    os.replace(tmp, path)


def sync_github_runs() -> str:
    """The token kept here, in the keys volume where the key proxy reads it; or, with none kept
    here, the one this page put there taken out. Says what it did, in words (never the token)."""
    import json

    folder = _keys_dir()
    if not os.path.isdir(folder):
        return "no keys volume here"
    token, login = value("ROUH_RUNS_GITHUB_TOKEN"), value("ROUH_RUNS_GITHUB_LOGIN")
    path = os.path.join(folder, GITHUB_RUNS_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            have = json.load(fh)
    except (OSError, ValueError):
        have = None
    have = have if isinstance(have, dict) else None
    try:
        with open(os.path.join(folder, GITHUB_RUNS_STANDING), encoding="utf-8") as fh:
            standing = json.load(fh)
    except (OSError, ValueError):
        standing = {}
    standing = standing if isinstance(standing, dict) else {}
    if token:
        if have and have.get("token") == token and have.get("source") == GITHUB_RUNS_SOURCE and (
                (standing.get("github") or {}).get("login") == login):
            return "already there"
        _write_keys_file(GITHUB_RUNS_FILE, json.dumps({"token": token, "login": login, "source": GITHUB_RUNS_SOURCE,
                                                       "since": int(time.time())}))
        standing["github"] = {"login": login, "since": int(time.time()), "source": GITHUB_RUNS_SOURCE}
        standing.setdefault("servers", [])
        standing.update(format=1, written=int(time.time()))
        _write_keys_file(GITHUB_RUNS_STANDING, json.dumps(standing, indent=1) + "\n")
        log.info("the standing GitHub token for the owner's runs is in the keys volume")
        return "written"
    if have and have.get("source") == GITHUB_RUNS_SOURCE:
        try:
            os.remove(path)
        except OSError:
            pass
        if (standing.get("github") or {}).get("source") == GITHUB_RUNS_SOURCE:
            standing["github"] = None
            standing.update(written=int(time.time()))
            _write_keys_file(GITHUB_RUNS_STANDING, json.dumps(standing, indent=1) + "\n")
        log.info("the standing GitHub token this page kept is out of the keys volume")
        return "taken out"
    return "nothing of this page's there"


def _after_github_runs() -> None:
    sync_github_runs()


SERVICES: tuple[Service, ...] = (
    Service("telegram", "Telegram bot", "The bot Rouh writes to your phone with, and you write to Rouh through.",
            fields=(Field("ROUH_TELEGRAM_BOT_TOKEN", "Bot token", placeholder="123456789:AAH..."),
                    Field("ROUH_TELEGRAM_CHAT_ID", "Chat id", secret=False, required=False,
                          placeholder="Found by itself")),
            check=_check_telegram, after=_after_telegram, page="/anatomy/connections/telegram"),
    # Discord, Signal and WhatsApp (task 98, gap G24, `rouh/chat_apps.py`): each set on its own page in
    # Connections, with its steps; listed here too, like Telegram.
    Service("discord", "Discord bot", "A bot of Rouh's own on Discord: you write to it, Rouh answers there.",
            steps=("At https://discord.com/developers/applications press New Application, name it, then open Bot "
                   "and press Reset Token. Copy the token.",
                   "Put the bot in a server you are in: OAuth2, URL Generator, tick bot, open the address it "
                   "makes and pick your server. Or, under Installation, install it to your own account.",
                   "In Discord, turn on Developer Mode (Settings, Advanced), right-click your own name and Copy "
                   "User ID.",
                   "Paste both here and press Save. The bot writes to you to prove it can."),
            fields=(Field("ROUH_DISCORD_BOT_TOKEN", "Bot token", placeholder="MTA...xyz"),
                    Field("ROUH_DISCORD_OWNER_ID", "Your Discord user id", secret=False,
                          placeholder="123456789012345678"),
                    Field("ROUH_DISCORD_BOT_NAME", "The bot", secret=False, required=False,
                          placeholder="Found by itself")),
            check=_check_discord, page="/anatomy/connections/discord"),
    Service("signal", "Signal", "A Signal number of Rouh's own: you write to it, Rouh answers there.",
            steps=("Run signal-cli beside Rouh: the container bbernhard/signal-cli-rest-api, with MODE=native, "
                   "where this Rouh can reach it. Its address goes here.",
                   "Get a number nobody uses Signal on: a spare SIM, or a landline for a voice code. Register it "
                   "with Signal in the box under the fields.",
                   "Give your own Signal number and press Save. Rouh writes to you on Signal to prove it can."),
            fields=(Field("ROUH_SIGNAL_API", "signal-cli's address", secret=False,
                          placeholder="http://signal-cli:8080"),
                    Field("ROUH_SIGNAL_NUMBER", "Rouh's Signal number", secret=False, placeholder="+44 7700 900123"),
                    Field("ROUH_SIGNAL_OWNER", "Your own Signal number", secret=False,
                          placeholder="+44 7700 900456")),
            check=_check_signal, page="/anatomy/connections/signal"),
    Service("whatsapp", "WhatsApp (Business Cloud API)", "Rouh's own WhatsApp Business number, through Meta's "
            "official Cloud API: you write to it, Rouh answers there.",
            steps=("At https://business.facebook.com make or pick your business, then at "
                   "https://developers.facebook.com/apps make an app of the type Business and add WhatsApp to it.",
                   "In WhatsApp, API Setup, add a phone number of Rouh's own (not one WhatsApp is on already) and "
                   "copy its phone number id. Meta charges per conversation: add a way to pay there.",
                   "In Business Settings, System users, make one, give it the app with "
                   "whatsapp_business_messaging, and generate a token that does not expire. Copy it.",
                   "From the app's Settings, Basic, copy the App secret. Give your own WhatsApp number, and press "
                   "Save. Then give Meta the webhook below."),
            fields=(Field("ROUH_WHATSAPP_TOKEN", "Access token", placeholder="EAAG..."),
                    Field("ROUH_WHATSAPP_PHONE_ID", "Phone number id", secret=False, placeholder="106540352242922"),
                    Field("ROUH_WHATSAPP_APP_SECRET", "App secret"),
                    Field("ROUH_WHATSAPP_OWNER", "Your own WhatsApp number", secret=False,
                          placeholder="+44 7700 900456"),
                    Field("ROUH_WHATSAPP_VERIFY_TOKEN", "Verify token, for Meta's webhook", secret=False,
                          required=False, placeholder="Made by itself"),
                    Field("ROUH_WHATSAPP_NUMBER", "Rouh's number", secret=False, required=False,
                          placeholder="Found by itself")),
            check=_check_whatsapp, page="/anatomy/connections/whatsapp"),
    # iMessage (Petar, 5 December 2026, `rouh/imessage_chat.py`): only a Mac speaks it, so through a
    # BlueBubbles server on a Mac signed in with an Apple ID of Rouh's own, as Hermes does. docs/imessage.md.
    Service("imessage", "iMessage (through a Mac)", "An Apple ID of Rouh's own on a Mac, through BlueBubbles: "
            "you write to it on iMessage, Rouh answers there, and sends iMessages for you when you ask.",
            steps=("On a Mac that stays on (a Mac mini is ideal), make a macOS user of Rouh's own and sign "
                   "Messages in there with an Apple ID of Rouh's own, never yours. Send it one iMessage to "
                   "check it works.",
                   "Install the BlueBubbles server from https://bluebubbles.app/install on that Mac, give it Full "
                   "Disk Access and Accessibility as it asks, and set a strong password in its Settings.",
                   "Give it an address Rouh can reach over the internet: in BlueBubbles, Settings, Proxy Service, "
                   "pick Cloudflare or ngrok, or use Tailscale Funnel. Copy the address it shows.",
                   "For typing, read receipts, Undo Send and writing first to somebody new, turn on its Private "
                   "API (https://docs.bluebubbles.app/private-api). It works without it, with fewer of those.",
                   "Paste the address and the password here, give your own iPhone number (and your Apple ID "
                   "address if you send iMessages from it), and press Save. Rouh writes to you on iMessage to "
                   "prove it can, and puts its webhook on the Mac by itself."),
            fields=(Field("ROUH_IMESSAGE_URL", "BlueBubbles server's address", secret=False,
                          placeholder="https://your-mac.trycloudflare.com"),
                    Field("ROUH_IMESSAGE_PASSWORD", "BlueBubbles server's password"),
                    Field("ROUH_IMESSAGE_OWNER", "Your own iPhone number and Apple ID address", secret=False,
                          placeholder="+44 7700 900456, you@example.com"),
                    Field("ROUH_IMESSAGE_HOOK_TOKEN", "Webhook token", secret=False, required=False,
                          placeholder="Made by itself"),
                    Field("ROUH_IMESSAGE_ACCOUNT", "Rouh's Apple ID on the Mac", secret=False, required=False,
                          placeholder="Found by itself")),
            check=_check_imessage, page="/anatomy/connections/imessage"),
    Service("voice", "Voice (ElevenLabs)", "Rouh hears you and speaks its answers.",
            steps=("In elevenlabs.io, open Developers, API Keys, and make a key.",
                   "Paste it here. A voice id is optional: George is the voice without one."),
            fields=(Field("ELEVENLABS_API_KEY", "API key", placeholder="sk_...", config="elevenlabs_api_key"),
                    Field("ROUH_VOICE_ID", "Voice id", secret=False, required=False,
                          placeholder="JBFqnCBsd6RMkjVDRZzb", config="voice_id")),
            check=_check_voice),
    # Rouh Phone (Petar, 5 December 2026, `rouh/calls/`): Twilio carries calls and speech with
    # ConversationRelay, Rouh writes every word. Its number, calls and lab are on Connections, Phone calls.
    Service("twilio", "Phone calls (Twilio)", "Rouh's own phone number: it answers calls, takes messages and "
            "tells you, with every word its own.",
            steps=("At https://console.twilio.com make an account (or sign in) and add a way to pay: a trial "
                   "account can only call numbers verified in it.",
                   "On the console's front page, under Account Info, copy the Account SID and the Auth Token.",
                   "Paste both here and press Save. Then on Connections, Phone calls, pick the number that rings Rouh."),
            fields=(Field("TWILIO_ACCOUNT_SID", "Account SID", secret=False, placeholder="AC..."),
                    Field("TWILIO_AUTH_TOKEN", "Auth Token")),
            # Typed here, on Keys, with its steps; Connections, Phone calls links here for it.
            check=_check_twilio),
    Service("voyage", "Search by meaning (Voyage AI)", "Synapse finds what you mean, not only your words.",
            steps=("In dashboard.voyageai.com, open API keys and make one.",),
            fields=(Field("VOYAGE_API_KEY", "API key", placeholder="pa-...", config="voyage_api_key"),
                    Field("VOYAGE_ENDPOINT", "Address, for a MongoDB Atlas key", secret=False, required=False,
                          placeholder="Voyage AI's own", config="voyage_endpoint")),
            check=_check_voyage),
    Service("youtube", "YouTube search", "Rouh searches YouTube and reads its videos.",
            steps=("In console.cloud.google.com, turn on YouTube Data API v3, then Credentials, Create "
                   "credentials, API key.",),
            fields=(Field("YOUTUBE_API_KEY", "API key", placeholder="AIza...", config="youtube_api_key"),),
            check=_check_youtube),
    Service("apify", "LinkedIn look-ups (Apify)", "Rouh looks people up on LinkedIn before you meet them.",
            steps=("In console.apify.com, open Settings, API & Integrations, and copy the personal API token.",),
            fields=(Field("APIFY_API_TOKEN", "API token", placeholder="apify_api_...", config="apify_api_token"),),
            check=_check_apify, after=_after_apify),
    Service("reddit", "Reddit search", "There is nothing for you to do here. Rouh can seldom search Reddit, because "
            "Reddit usually turns it away and has given out no new keys since 31 October 2026; Rouh tells you when that "
            "happens. Only a key from before helps, until Reddit ends them all in March 2027.",
            steps=("If you have a key from before, register it at https://developers.reddit.com/app-registration. "
                   "From 12 January 2027 Reddit turns away keys that are not registered.",
                   "Paste its client id and its secret here."),
            fields=(Field("REDDIT_CLIENT_ID", "Client id", secret=False),
                    Field("REDDIT_CLIENT_SECRET", "Secret", required=False)),
            check=_check_reddit),
    Service("shopify_catalog", "Shopify Catalog", "Rouh finds products in Shopify's catalog at higher limits. "
            "Search works without a key, at Shopify's lowest limits.",
            steps=("At https://dev.shopify.com/dashboard open Catalogs and press Get an API key; name it and "
                   "press Create.",
                   "Paste its client id and client secret here."),
            fields=(Field("SHOPIFY_CATALOG_CLIENT_ID", "Client id", secret=False),
                    Field("SHOPIFY_CATALOG_CLIENT_SECRET", "Client secret")),
            check=_check_shop_catalog),
    Service("shopify_agent", "Shopify checkout with your own agent",
            "Leave this empty: Rouh then pays for Shopify purchases through Rouh's own shared checkout "
            "service. Fill it in only to pay with a shopping agent of your own that Shopify has approved. "
            "Whenever Shopify will not let an agent pay, Rouh buys on the shop's own checkout page instead.",
            steps=("For an agent Shopify has approved to finish checkouts. To ask for approval, or to check "
                   "whether you have it, write to Shopify's developer support at https://shopify.dev/support.",
                   "Put your agent's profile (the public file that tells Shopify who your agent is) at a secure "
                   "(https) web address of your own.",
                   "Give that address here, with the client id and secret of the key Shopify approved. The "
                   "Shopify Catalog key above is separate: it only makes searching faster."),
            fields=(Field("SHOPIFY_AGENT_PROFILE", "Agent profile address", secret=False,
                          placeholder="https://example.com/ucp-agent.json"),
                    Field("SHOPIFY_AGENT_CLIENT_ID", "Client id", secret=False),
                    Field("SHOPIFY_AGENT_CLIENT_SECRET", "Client secret")),
            check=_check_shop_agent, after=_after_shop_agent),
    Service("brevo", "Rouh's own letters (Brevo)", "Only for a Rouh that is not in a rouh.land account. rouh.land sends the emails of every other Rouh, from noreply@rouh.land.",
            steps=("In app.brevo.com, open Settings, SMTP & API, API keys, and make one.",
                   "Add the address the letters come from as a sender there, then give it here."),
            fields=(Field("ROUH_BREVO_API_KEY", "API key", placeholder="xkeysib-..."),
                    Field("ROUH_MAIL_FROM", "Letters come from", secret=False, placeholder="rouh@example.com",
                          config="mail_from"),
                    Field("ROUH_MAIL_FROM_NAME", "Their name", secret=False, required=False, placeholder="Rouh",
                          config="mail_from_name")),
            check=_check_brevo),
    Service("meetings", "Meeting library", "Your meetings' transcripts and summaries, read into Synapse.",
            fields=(Field("MEETING_LIBRARY_URL", "Address", secret=False, placeholder="https://notes.example.com"),
                    Field("MEETING_LIBRARY_KEY", "Key", placeholder="ml_..."),
                    Field("MEETING_LIBRARY_WEBHOOK_SECRET", "Webhook secret", required=False)),
            check=_check_meetings, only_if_set=True),
    Service("workspace", "Your workspace's own repository", "Your tasks and pages kept in a private repository "
            "of yours as well, level both ways.",
            steps=("Make a private repository, and a fine-grained token with Contents: read and write on it alone.",),
            fields=(Field("ROUH_WORKSPACE_REMOTE", "Repository", secret=False,
                          placeholder="https://github.com/you/workspace.git"),
                    Field("ROUH_WORKSPACE_REMOTE_TOKEN", "Token", required=False, placeholder="github_pat_...")),
            check=_check_workspace),
    Service("github_runs", "GitHub for your runs", "While Permissions is Unrestricted, your own runs use GitHub "
            "as you: they push, open pull requests and read your private repositories. No run ever sees the "
            "token, and nobody else's run gets it.",
            steps=("At github.com, open Settings, Developer settings, Personal access tokens, and make one: a "
                   "fine-grained token with the repositories and rights your runs need, or a classic one with "
                   "repo and workflow.",
                   "Paste it here once. The switch on Permissions decides when your runs get it."),
            fields=(Field("ROUH_RUNS_GITHUB_TOKEN", "Token", placeholder="github_pat_... or ghp_..."),
                    Field("ROUH_RUNS_GITHUB_LOGIN", "GitHub account", secret=False, required=False,
                          placeholder="Found by itself")),
            check=_check_github_runs, after=_after_github_runs),
    # Set up with its steps on its own page since 25 November 2026 (task 98, gap G18:
    # `rouh/offsite_setup.py`, Anatomy, Meta, Copy off this machine); kept here so the values
    # already saved, and a settings file's, are taken up as before.
    Service("offsite", "Copy off this machine", "Every day, an encrypted copy of everything, sent to "
            "Cloudflare R2 or Amazon S3.",
            page="/anatomy/meta/backups",
            fields=(Field("ROUH_OFFSITE_PROVIDER", "Kind", secret=False, required=False, placeholder="r2 or s3"),
                    Field("ROUH_OFFSITE_REGION", "Region", secret=False, required=False, placeholder="eu-central-1"),
                    Field("ROUH_OFFSITE_ENDPOINT", "Endpoint", secret=False,
                          placeholder="https://<account>.r2.cloudflarestorage.com"),
                    Field("ROUH_OFFSITE_BUCKET", "Bucket", secret=False, placeholder="rouh-backups"),
                    Field("ROUH_OFFSITE_KEY_ID", "Access key id"),
                    Field("ROUH_OFFSITE_SECRET", "Secret access key"),
                    Field("ROUH_OFFSITE_RECIPIENT", "age public key", secret=False, required=False,
                          placeholder="age1..."),
                    Field("ROUH_OFFSITE_PASSPHRASE", "Password", required=False)),
            check=_check_offsite),
)
BY_ID = {s.id: s for s in SERVICES}
NAMES = {f.name: (s, f) for s in SERVICES for f in s.fields}

#: The settings file's own values, as this process started with them, beneath what is kept here.
_FILE = {name: (os.environ.get(name) or "").strip() for name in NAMES}
_HELD: dict = {}
_LOCK = threading.Lock()


# --- the rows -------------------------------------------------------------------------------

def _org() -> str:
    from .tenancy import DEFAULT_ORG_ID

    return DEFAULT_ORG_ID


def _rows(fresh: bool = False) -> dict:
    """{name: (sealed, last4, saved_at)}, held briefly: `stored` is asked on every message sent."""
    now = time.monotonic()
    with _LOCK:
        held = _HELD.get("rows")
        if held and not fresh and now - held[0] < HOLD_SECONDS:
            return held[1]
    got: dict = {}
    try:
        from .models import ServiceKey

        for r in ServiceKey.objects.filter(org_id=_org()).values("name", "value_sealed", "last4", "saved_at"):
            got[r["name"]] = (r["value_sealed"], r["last4"], r["saved_at"])
    except Exception:                       # no database, or not yet migrated: the settings file's only
        log.debug("the service keys could not be read", exc_info=True)
        return {}
    with _LOCK:
        _HELD["rows"] = (now, got)
    return got


def stored(name: str) -> str:
    """The value kept in Settings for this name, or "" for none. For Rouh's own server code only:
    never into a prompt, a tool result, a log line or a message."""
    sealed = (_rows().get(name) or ("",))[0]
    if not sealed:
        return ""
    try:
        from .encryption import box

        return box().open_(sealed)
    except Exception:  # noqa: BLE001 - said without the value
        log.warning("the kept value of %s could not be opened with this Rouh's key", name)
        return ""


def value(name: str) -> str:
    """What this Rouh uses: the value kept in Settings, else the settings file's."""
    return stored(name) or _FILE.get(name, "")


def apply() -> None:
    """Every kept value into this process's settings and environment, and the settings file's back
    for one taken away. What each service reads when it calls, so nothing has to start again."""
    from .config import config

    from . import redaction

    with _LOCK:
        _HELD.pop("rows", None)
    redaction.hold([value(n) for n, (_s, f) in NAMES.items() if f.secret])
    for name, (_svc, f) in NAMES.items():
        v = value(name)
        if v:
            os.environ[name] = v
        else:
            os.environ.pop(name, None)
        if f.config:
            if v or f.required:
                setattr(config, f.config, v)
            else:
                # An optional one with nothing anywhere goes back to its built-in default.
                setattr(config, f.config, _DEFAULTS.get(f.config, v))


#: The built-in defaults of the optional settings, read once before anything is applied.
_DEFAULTS: dict = {}


def _remember_defaults() -> None:
    from .config import config

    for _s, f in NAMES.values():
        if f.config and f.config not in _DEFAULTS:
            _DEFAULTS[f.config] = getattr(config, f.config, "")


def _admin(who) -> None:
    from .tenancy import DEFAULT_ORG_ID

    if not getattr(who, "is_admin", False) or str(getattr(who, "org_id", "")) != DEFAULT_ORG_ID:
        raise Refused("Only an administrator of this Rouh's own organisation changes its keys.")


def _source(name: str) -> str:
    return "page" if _rows().get(name) else "settings_file" if _FILE.get(name) else ""


def _when(ts) -> str:
    if not ts:
        return ""
    from . import clock

    return clock.moment(ts).strftime("%-d %b %Y, %H:%M")


def _checks() -> dict:
    try:
        from .models import ServiceCheck

        return {r["service"]: r for r in ServiceCheck.objects.filter(org_id=_org()).values(
            "service", "checked_at", "ok", "said")}
    except Exception:  # noqa: BLE001
        return {}


def listed(s: Service) -> bool:
    """Whether the Keys page lists this service: always, unless it is one only a Rouh that
    already has it set keeps (`Service.only_if_set`)."""
    return not s.only_if_set or any(_source(f.name) for f in s.fields)


def public(who) -> dict:
    """Everything the page shows. Never a secret: that it is set, its last four and when."""
    rows = _rows(fresh=True)
    checks = _checks()
    out = []
    for s in SERVICES:
        if not listed(s):
            continue
        fields = []
        for f in s.fields:
            row = rows.get(f.name)
            src = _source(f.name)
            shown = {"name": f.name, "label": f.label, "secret": f.secret, "required": f.required,
                     "placeholder": f.placeholder, "hint": f.hint, "source": src, "set": bool(src),
                     "saved": _when(row[2]) if row else ""}
            if f.secret:
                shown["last4"] = row[1] if row else ""
            else:
                shown["value"] = value(f.name)
            fields.append(shown)
        c = checks.get(s.id) or {}
        out.append({"id": s.id, "name": s.name, "what": s.what, "steps": list(s.steps), "page": s.page,
                    "restart": s.restart, "fields": fields,
                    "set": all(x["set"] for x in fields if x["required"]),
                    "from_page": any(x["source"] == "page" for x in fields),
                    "check": {"at": _when(c.get("checked_at")), "ok": c.get("ok"), "said": c.get("said") or ""}
                    if c else None})
    return {"admin": bool(getattr(who, "is_admin", False)), "services": out}


def status_line() -> str:
    """What a tool may say of them: which are set and from where, never a value."""
    parts = []
    for s in SERVICES:
        if not listed(s):
            continue
        req = [f for f in s.fields if f.required]
        if all(value(f.name) for f in req):
            parts.append(f"{s.name}: set" + (" in Settings" if any(_rows().get(f.name) for f in s.fields)
                                             else " in the settings file"))
        else:
            parts.append(f"{s.name}: not set")
    return ("; ".join(parts) + f". The owner sets each in Anatomy, Connections, Keys ({PAGE}); Telegram's bot "
            "also on Anatomy, Connections, Telegram, Discord, Signal, WhatsApp and iMessage each on its own page there, and the model keys (Anthropic, OpenAI, Google, xAI) in Anatomy, "
            "Behaviour, Models. Each is pasted there, checked and used at once, with nothing to restart: never in a "
            "chat, never in a box, never by editing stack.env or any other file. Never ask for a key in a message.")


# --- saving ---------------------------------------------------------------------------------

def _clean(f: Field, text) -> str:
    v = str(text or "").strip()
    return "".join(v.split()) if f.secret else v


async def _run(check: Callable, values: dict):
    if inspect.iscoroutinefunction(check):
        return await check(values)
    return await asyncio.to_thread(check, values)


def _record(service: str, ok: bool | None, said: str) -> None:
    from .models import ServiceCheck

    ServiceCheck.objects.update_or_create(org_id=_org(), service=service,
                                          defaults={"checked_at": time.time(), "ok": ok, "said": said[:300]})


async def save(who, service: str, typed: dict) -> dict:
    """Check a service's values with the service, then keep them sealed and take them up at once;
    or refuse, saying why, and keep nothing. A secret left empty keeps the one already kept."""
    _admin(who)
    s = BY_ID.get(str(service or ""))
    if s is None:
        raise Refused("There is no such service here.")
    typed = typed if isinstance(typed, dict) else {}
    values: dict = {}
    for f in s.fields:
        v = _clean(f, typed.get(f.name))
        if not v and f.secret:
            v = await asyncio.to_thread(value, f.name)
        values[f.name] = v
    missing = [f.label for f in s.fields if f.required and not values[f.name]]
    if missing:
        raise Refused(f"Give the {' and the '.join(missing).lower()} first. Nothing was saved.")
    said = ""
    if s.check is not None:
        try:
            values, said = await _run(s.check, values)
        except Refused as exc:
            # Nothing is kept, the last check included: what is used now has not changed.
            log.info("the %s settings were refused by the service's check", s.id)
            raise Refused(_scrub(str(exc), values)) from None
        except Exception as exc:  # noqa: BLE001 - never says what was typed
            log.warning("the %s check failed (%s)", s.id, type(exc).__name__)
            raise Refused("The check could not be made. Nothing was saved; try again in a moment.") from None
    await asyncio.to_thread(_keep, who, s, values, said)
    values.clear()
    typed.clear()
    return {**(await asyncio.to_thread(public, who)), "said": f"{s.name} is set: {said}." if said
            else f"{s.name} is set."}


def _keep(who, s: Service, values: dict, said: str) -> None:
    from .encryption import box
    from .models import ServiceKey

    now = time.time()
    for f in s.fields:
        v = values.get(f.name, "")
        if v:
            ServiceKey.objects.update_or_create(
                org_id=_org(), name=f.name,
                defaults={"value_sealed": box().seal(v), "last4": v[-4:] if f.secret else "",
                          "saved_by": str(who.user_id), "saved_at": now})
        else:
            ServiceKey.objects.filter(org_id=_org(), name=f.name).delete()
    _record(s.id, True if s.check else None, said)
    apply()
    if s.after:
        try:
            s.after()
        except Exception:  # noqa: BLE001 - kept all the same; the log says what did not follow
            log.exception("what %s holds could not be made again with its new values", s.id)
    log.info("the %s settings were saved in Settings by user %s", s.id, who.user_id)


async def check_again(who, service: str) -> dict:
    """Ask the service again with what this Rouh uses now. Kept whatever it says."""
    _admin(who)
    s = BY_ID.get(str(service or ""))
    if s is None or s.check is None:
        raise Refused("That one has nothing to check.")
    values = {f.name: await asyncio.to_thread(value, f.name) for f in s.fields}
    if any(f.required and not values[f.name] for f in s.fields):
        raise Refused(f"{s.name} is not set, so there is nothing to check.")
    try:
        _v, said = await _run(s.check, values)
        ok, line = True, said
    except Refused as exc:
        ok, line = False, _scrub(str(exc), values)
    except Exception as exc:  # noqa: BLE001
        ok, line = False, f"the check could not be made ({type(exc).__name__})"
    values.clear()
    await asyncio.to_thread(_record, s.id, ok, line)
    return {**(await asyncio.to_thread(public, who)), "said": f"{s.name}: {line}.", "passed": ok}


def remove(who, service: str) -> dict:
    """Forget what was kept for a service here. The settings file's, if it has one, is used again."""
    _admin(who)
    s = BY_ID.get(str(service or ""))
    if s is None:
        raise Refused("There is no such service here.")
    from .models import ServiceCheck, ServiceKey

    ServiceKey.objects.filter(org_id=_org(), name__in=[f.name for f in s.fields]).delete()
    ServiceCheck.objects.filter(org_id=_org(), service=s.id).delete()
    if s.id == "telegram":
        from . import telegram_bot

        telegram_bot.forget()
    apply()
    if s.after:
        try:
            s.after()
        except Exception:  # noqa: BLE001
            log.exception("what %s holds could not be made again", s.id)
    log.info("the %s settings were removed from Settings by user %s", s.id, who.user_id)
    return public(who)


def start() -> None:
    """At start, and in a command's own process: what is kept, taken up."""
    _remember_defaults()
    try:
        from . import telegram_bot

        telegram_bot.carry_over()
    except Exception:  # noqa: BLE001
        log.debug("nothing carried over for Telegram", exc_info=True)
    apply()
    for s in SERVICES:
        if s.after:
            try:
                s.after()
            except Exception:  # noqa: BLE001
                log.debug("what %s holds was not made again at start", s.id, exc_info=True)

