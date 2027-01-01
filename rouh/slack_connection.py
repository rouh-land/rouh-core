"""The connection to the person's Slack: the app's manifest, the kept row, and the tokens checked and kept.

`manifest` and `create_url` make the app in Slack, with the scopes and events `rouh/slack.py` lists. `connection` is
the organisation's row, `token` opens one kept token, and `bot` and `user_client` are Slack's Web API with it.
`save`, `check` and `remove` are what Settings, Connections, Slack does, each token asked of Slack before it is
sealed; `public` is everything that page shows and `status_line` what a tool may say of it, never a token.

Every organisation's row at once (`connections`) stays in `rouh/slack.py`.

Used as `slack.<name>`, by Rouh's other Slack modules, its tools and its pages.

What a function here needs of Rouh's Slack, its neighbours in this file included, it asks `slack` for as it
runs. So a name put in place of one on `slack` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import json
import time
import urllib.parse
from typing import TYPE_CHECKING

from . import owner

if TYPE_CHECKING:
    from .slack_client import Client


# --- the manifest ----------------------------------------------------------------------------


def manifest() -> dict:
    """The app as Slack's manifest describes it: a bot user named Rouh, Socket Mode, and exactly
    the scopes and events above. Interactivity is off: Rouh only reads and writes messages."""
    from .slack import APP_ABOUT, APP_NAME, BOT_EVENTS, BOT_SCOPES, USER_EVENTS, USER_SCOPES

    return {
        "_metadata": {"major_version": 1, "minor_version": 1},
        "display_information": {"name": APP_NAME, "description": owner.say(APP_ABOUT)[:140],
                                "background_color": "#1d1f24"},
        "features": {
            "app_home": {"home_tab_enabled": False, "messages_tab_enabled": True,
                         "messages_tab_read_only_enabled": False},
            "bot_user": {"display_name": APP_NAME, "always_online": True},
        },
        "oauth_config": {"scopes": {"bot": list(BOT_SCOPES), "user": list(USER_SCOPES)}},
        "settings": {
            "event_subscriptions": {"bot_events": list(BOT_EVENTS), "user_events": list(USER_EVENTS)},
            "interactivity": {"is_enabled": False},
            "org_deploy_enabled": False,
            "socket_mode_enabled": True,
            "token_rotation_enabled": False,
        },
    }


def create_url() -> str:
    """Slack's "Create an app" with Rouh's manifest already filled in: one press makes the app."""
    from .slack import manifest

    return ("https://api.slack.com/apps?new_app=1&manifest_json="
            + urllib.parse.quote(json.dumps(manifest(), separators=(",", ":")), safe=""))


# --- the box and the row ---------------------------------------------------------------------


def _model():
    from .models import SlackConnection

    return SlackConnection


def connection(org_id: str):
    """The organisation's Slack app, or None."""
    from .slack import _model

    return _model().objects.filter(org_id=str(org_id)).first() if org_id else None


def _org(org_id: str | None) -> str:
    """Whose Slack: the one given, the speaker's, the only person's. Never a guess between two."""
    from .slack import NotSetUp

    if org_id:
        return str(org_id)
    from .tenancy import Tenancy, speaker

    who = speaker() or Tenancy().only_person()
    if who is None:
        raise NotSetUp("Whose Slack? Nobody is speaking.")
    return who.org_id


def token(conn, which: str) -> str:
    """One kept token, opened, for Rouh's own code to call Slack with: never shown or said."""
    from .slack import _box, NotSetUp, PAGE, TOKEN_WORDS

    sealed = getattr(conn, f"{which}_sealed", "") if conn is not None else ""
    if not sealed:
        raise NotSetUp(f"Slack's {TOKEN_WORDS[which]} is not set. It is added in Settings, "
                       f"Connections, Slack ({PAGE}).")
    return _box().open_(sealed)


def bot(conn) -> Client:
    from .slack import Client, token

    return Client(token(conn, "bot"))


def user_client(conn) -> Client | None:
    """The person's own token, for their own direct messages only; None when it is not set."""
    from .slack import Client, token

    return Client(token(conn, "user")) if conn is not None and conn.user_sealed else None


def _set(conn_id: int, **fields) -> None:
    from .slack import _model

    fields["updated_at"] = time.time()
    _model().objects.filter(id=conn_id).update(**fields)


def note_listening(org_id: str, state: str, said: str = "", **more) -> None:
    """How listening goes, for the page: "connecting", "listening", "waiting" or "off"."""
    from .slack import _model

    _model().objects.filter(org_id=str(org_id)).update(listening=state, listening_said=said[:300],
                                                      updated_at=time.time(), **more)


# --- the page: checking and keeping tokens ---------------------------------------------------


def _admin(who) -> None:
    from .slack import Refused

    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this organisation connects Slack.")


def _clean(which: str, value) -> str:
    from .slack import _PREFIX, Refused, _TOKEN, TOKEN_WORDS

    text = str(value or "").strip()
    if text.lower().startswith("bearer "):
        text = text[7:].strip()
    if not text:
        return ""
    if not text.startswith(_PREFIX[which]) or not _TOKEN.match(text):
        raise Refused(f"That is not a {TOKEN_WORDS[which]}: it starts {_PREFIX[which]}. Nothing was saved.")
    return text


def _check_bot(value: str) -> dict:
    from .slack import _and, APP_NAME, BOT_SCOPES, Client, Refused, SlackError

    c = Client(value)
    try:
        got = c.call("auth.test")
    except SlackError as exc:
        raise Refused(f"Slack does not accept that bot token ({exc.error}). Nothing was saved.") from None
    if not got.get("bot_id"):
        raise Refused("That token is not a bot token: copy the Bot User OAuth Token. Nothing was saved.")
    missing = [s for s in BOT_SCOPES if c.scopes and s not in c.scopes]
    if missing:
        raise Refused("That bot token is missing " + _and(missing) + ". Install the app again from "
                      "its OAuth & Permissions page, then copy the new token. Nothing was saved.")
    return {"team_id": str(got.get("team_id") or ""), "team_name": str(got.get("team") or ""),
            "team_url": str(got.get("url") or ""), "bot_user_id": str(got.get("user_id") or ""),
            "bot_name": str(got.get("user") or APP_NAME)}


def _check_user(value: str) -> dict:
    from .slack import _and, Client, IMPLICIT_USER_SCOPES, Refused, SlackError, USER_SCOPES

    c = Client(value)
    try:
        got = c.call("auth.test")
    except SlackError as exc:
        raise Refused(f"Slack does not accept that user token ({exc.error}). Nothing was saved.") from None
    if got.get("bot_id"):
        raise Refused("That is a bot token, not your user token: copy the User OAuth Token. Nothing was saved.")
    extra = [s for s in c.scopes if s not in USER_SCOPES and s not in IMPLICIT_USER_SCOPES]
    if extra:
        raise Refused("That user token can do more than read your own direct messages ("
                      + _and(extra) + "). Rouh never acts as you, so make it with only "
                      + _and(list(USER_SCOPES)) + ". Nothing was saved.")
    missing = [s for s in USER_SCOPES if c.scopes and s not in c.scopes]
    if missing:
        raise Refused("That user token is missing " + _and(missing) + ". Nothing was saved.")
    return {"team_id": str(got.get("team_id") or ""), "slack_user_id": str(got.get("user_id") or ""),
            "slack_user_name": str(got.get("user") or "")}


def _check_app(value: str) -> None:
    from .slack import Client, Refused, SlackError

    try:
        Client(value).call("apps.connections.open")
    except SlackError as exc:
        if exc.error in ("invalid_auth", "not_authed", "missing_scope", "not_allowed_token_type"):
            raise Refused("Slack does not accept that app-level token for Socket Mode ("
                          f"{exc.error}). Make one with the connections:write scope. Nothing was saved.") from None
        raise Refused(f"Slack could not check that app-level token ({exc.error}). Nothing was saved.") from None


def save(who, *, bot_token: str = "", user_token: str = "", app_token: str = "") -> dict:
    """Check each token given with Slack and keep it, sealed; or refuse them all, saying why."""
    from .slack import _admin, _box, _check_app, _check_bot, _check_user, _clean, log, _model, public, Refused

    _admin(who)
    given = {"bot": _clean("bot", bot_token), "user": _clean("user", user_token),
             "app": _clean("app", app_token)}
    bot_token = user_token = app_token = ""
    if not any(given.values()):
        raise Refused("Paste a token first.")
    m = _model()
    row = m.objects.filter(org_id=who.org_id).first()
    fields: dict = {}
    if given["bot"]:
        fields.update(_check_bot(given["bot"]))
    team = fields.get("team_id") or (row.team_id if row is not None else "")
    if given["user"]:
        found = _check_user(given["user"])
        if team and found["team_id"] != team:
            raise Refused("That user token is for another Slack workspace than Rouh's bot. Nothing was saved.")
        fields.update(slack_user_id=found["slack_user_id"], slack_user_name=found["slack_user_name"])
        fields.setdefault("team_id", found["team_id"])
    if given["app"]:
        _check_app(given["app"])
    if row is not None and fields.get("team_id") and row.team_id and fields["team_id"] != row.team_id:
        raise Refused(f"That token is for another workspace than the one connected ({row.team_name}). "
                      "Disconnect first to move Rouh to another workspace. Nothing was saved.")
    now = time.time()
    for which, value in given.items():
        if value:
            fields[f"{which}_sealed"] = _box().seal(value)
            fields[f"{which}_last4"] = value[-4:]
    given = {}
    fields.update(saved_at=now, checked_at=now, updated_at=now, user_id=str(who.user_id))
    if row is None:
        row = m.objects.create(org_id=who.org_id, made_at=now, **fields)
    else:
        m.objects.filter(id=row.id, org_id=who.org_id).update(**fields)
    log.info("slack: tokens checked and saved for org %s by user %s", who.org_id, who.user_id)
    return public(who)


def check(who) -> tuple[dict, str]:
    """Each kept token asked of Slack again. (the page, what was found wrong or "")."""
    from .slack import _admin, _check_app, _check_bot, _check_user, connection, public, Refused, _set, token

    _admin(who)
    row = connection(who.org_id)
    if row is None:
        raise Refused("Slack is not connected.")
    wrong = []
    for which, test in (("bot", _check_bot), ("user", _check_user), ("app", _check_app)):
        if getattr(row, f"{which}_sealed"):
            try:
                test(token(row, which))
            except Refused as exc:
                wrong.append(str(exc).replace(" Nothing was saved.", ""))
    _set(row.id, checked_at=time.time())
    return public(who), " ".join(wrong)


def remove(who) -> dict:
    """Forget every token. They still work at Slack until the app is removed there."""
    from .slack import _admin, log, _model, public

    _admin(who)
    _model().objects.filter(org_id=who.org_id).update(
        bot_sealed="", bot_last4="", user_sealed="", user_last4="", app_sealed="", app_last4="",
        listening="off", listening_said="Disconnected in Settings.", updated_at=time.time())
    log.info("slack: tokens removed for org %s by user %s", who.org_id, who.user_id)
    return public(who)


def _when(ts) -> str:
    from . import clock

    return clock.moment(ts).strftime("%-d %b %Y, %H:%M") if ts else ""


def _and(items: list) -> str:
    items = [str(i) for i in items]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def counts(org_id: str) -> dict:
    from .models import SlackConversation, SlackMessage
    from .slack import _readable_q

    return {"conversations": SlackConversation.objects.filter(org_id=org_id).filter(
                _readable_q()).count(),
            "messages": SlackMessage.objects.filter(org_id=org_id).count()}


def _readable_q():
    from django.db.models import Q

    return Q(is_member=True) | Q(private=True)


def public(who) -> dict:
    """Everything the page shows, for the person's organisation. Never a token."""
    from .slack import BOT_SCOPES, connection, counts, create_url, _PREFIX, USER_SCOPES, _when

    row = connection(who.org_id)
    base = {"admin": bool(getattr(who, "is_admin", False)), "create_url": create_url(),
            "bot_scopes": list(BOT_SCOPES), "user_scopes": list(USER_SCOPES)}
    if row is None:
        return {**base, "connected": False, "tokens": {k: None for k in _PREFIX}}
    tokens = {k: ({"last4": getattr(row, f"{k}_last4")} if getattr(row, f"{k}_sealed") else None)
              for k in _PREFIX}
    mine = str(row.user_id) == str(who.user_id)
    return {
        **base,
        "connected": bool(row.bot_sealed and row.app_sealed),
        "tokens": tokens,
        "team": row.team_name, "team_url": row.team_url, "bot": row.bot_name,
        "for": row.slack_user_name if row.user_sealed else "",
        "for_you": mine,
        "saved": _when(row.saved_at),
        "listening": row.listening or "", "listening_said": row.listening_said,
        "since": _when(row.connected_at) if row.listening == "listening" else "",
        "heard": _when(row.heard_at),
        "backfill": {**(row.backfill or {}),
                     "finished": _when((row.backfill or {}).get("finished_at"))},
        **counts(who.org_id),
    }


def status_line(who) -> str:
    """What a tool may say about the connection, in a sentence or two."""
    from .slack import PAGE, public

    d = public(who)
    if not d["tokens"]["bot"]:
        return f"Slack is not connected. ‹Owner› connects it in Settings, Connections, Slack ({PAGE})."
    out = [f"Rouh's Slack app is in the {d['team'] or 'connected'} workspace as @{d['bot'] or 'Rouh'}"]
    out.append(f"reading {d['for']}'s own direct messages too" if d["for"] else
               "without ‹owner›'s user token, so not ‹his› own direct messages")
    said = {"listening": f"listening since {d['since']}", "connecting": "connecting",
            "waiting": f"not listening ({d['listening_said'] or 'waiting to try again'})",
            "off": "not listening"}.get(d["listening"], "not listening yet")
    return (", ".join(out) + f"; {said}. It keeps {d['messages']} message"
            f"{'' if d['messages'] == 1 else 's'} from {d['conversations']} conversation"
            f"{'' if d['conversations'] == 1 else 's'}.")
