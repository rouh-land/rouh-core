"""Microsoft Teams through Microsoft Graph: the organisation's Microsoft app, each person's own
sign-in, and their teams, channels, chats and messages.

Petar, 5 December 2026: "can you integrate microsoft teams? I hear other agents have official
integrations/plugins. I want rouh to be able to connect too".

**The route.** Microsoft's own agent route for Teams is Microsoft Graph with delegated permissions:
its hosted Teams MCP server (Work IQ Teams, in Copilot Studio and Agent 365) signs a person in
through Microsoft Entra ID and calls Graph as them, and so do the community Teams MCP servers. That
server is Microsoft's, needs Microsoft 365 Copilot licences and the Frontier preview, and cannot be
pointed at a self-hosted Rouh. A Teams bot (Azure Bot Service and a Teams app manifest) needs an
Azure subscription and a public messaging endpoint, and still sees only the messages that mention
it, never a person's chats or history. So Rouh does what the official server does, itself: the
organisation registers one app in Microsoft Entra (Microsoft's admin centre for sign-ins), with
the delegated Microsoft Graph permissions in `PERMISSIONS`, and each person signs in to it with
Microsoft's own sign-in. Nothing on this server has to be reachable from outside but the redirect
address the person's own browser comes back to.

**The app.** Its application (client) id, directory (tenant) id and client secret are typed into
Settings, Connections, Microsoft Teams by an administrator. The secret is sealed
(`encryption.SecretBox`), as every credential Rouh keeps is; there is no server-wide app and no
fallback to one. One permission, ChannelMessage.Read.All, needs a tenant administrator's consent;
the page gives the administrator-consent link when Microsoft did not grant it (`missing`).

**The sign-in.** Connect sends the person to Microsoft's sign-in (`consent_url`, the authorization
code flow with PKCE (a one-time proof that the code is spent by the browser that asked for it)),
which comes back to `/auth/teams/callback` with a code; the code is changed for an access token
(about an hour) and a refresh token (`exchange`), both sealed. The access token is renewed by itself
before it ends, and again once if Graph refuses it (`Graph._send`); a refused refresh marks the
connection lapsed (`lapse`), which the page, Anatomy's board and the tools all say.

**What it does.** Reads are live Graph calls, nothing is kept: the teams and their channels, the
person's chats, a conversation's newest messages or one thread, Microsoft Search over messages, and
the message a Teams link points to. Sending posts a message or a reply **as the person**: Graph's
delegated route has no other sender, so `teams_send` is gated as sending (`rouh/gates.py`), said
first and posted only on their yes, exactly as with mail.

**Whose.** The app is the organisation's; the Microsoft account and its tokens are the one person's
who signed in, and every query names their organisation and them.

`ROUH_TEAMS_LOGIN` and `ROUH_TEAMS_GRAPH` point the sign-in and every Graph call at a stand-in
(`rouh/testing/fake_teams.py`); `ROUH_TEAMS_SIGN_IN` is the sign-in page alone, for a stand-in the
browser reaches at another address than Rouh does.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse

from .encryption import box as _box

log = logging.getLogger("rouh.teams")

#: Microsoft's sign-in (Entra ID), or a stand-in's in a test world.
LOGIN = os.environ.get("ROUH_TEAMS_LOGIN", "https://login.microsoftonline.com").rstrip("/")
#: Where the person's browser is sent to sign in: Microsoft's own address, unless set apart for a
#: stand-in the browser reaches at another address than Rouh does (the stack test).
SIGN_IN = os.environ.get("ROUH_TEAMS_SIGN_IN", LOGIN).rstrip("/")
#: Microsoft Graph, or a stand-in's.
GRAPH = os.environ.get("ROUH_TEAMS_GRAPH", "https://graph.microsoft.com/v1.0").rstrip("/")
PAGE = "/anatomy/connections/teams"
CALLBACK = "/auth/teams/callback"
ENTRA = "https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"
TIMEOUT = 20
#: How long before an access token ends that it is renewed.
RENEW_BEFORE = 300.0
#: Waits after a 429 or a 503 when Graph does not say how long, in seconds; then it gives up.
RETRIES = (1.0, 2.0, 4.0)
RETRY_MOST = 30.0
STATE_LIFE = 900.0
REACHED_EVERY = 60.0
#: The state an administrator-consent link carries: it changes nothing, so it needs no session.
CONSENT_STATE = "admin-consent"
LAPSED = "Microsoft would no longer renew Rouh's sign-in."
SECRET_LAPSED = ("Microsoft refused the Microsoft app's client secret: it may have expired. An administrator "
                 "makes a new one in Microsoft Entra and types it in under Microsoft app.")
#: How many messages a read gives at most (Graph's page for chat messages is 50).
MOST = 50

#: The delegated Microsoft Graph permissions Rouh asks for: the scope, what it lets Rouh do in a
#: few words, and whether a tenant administrator has to consent to it.
PERMISSIONS = (
    {"scope": "User.Read", "what": "who you are", "admin": False},
    {"scope": "offline_access", "what": "stay signed in", "admin": False},
    {"scope": "Team.ReadBasic.All", "what": "list your teams", "admin": False},
    {"scope": "Channel.ReadBasic.All", "what": "list their channels", "admin": False},
    {"scope": "ChannelMessage.Read.All", "what": "read and search channel messages", "admin": True},
    {"scope": "ChannelMessage.Send", "what": "post in a channel, on your yes", "admin": False},
    {"scope": "Chat.Read", "what": "read your chats", "admin": False},
    {"scope": "ChatMessage.Send", "what": "send in a chat, on your yes", "admin": False},
)
#: What Rouh cannot do while a permission is missing, said on the page and by the tools.
WITHOUT = {"ChannelMessage.Read.All": "read or search channel messages",
           "ChannelMessage.Send": "post in a channel", "Chat.Read": "read your chats",
           "ChatMessage.Send": "send in a chat", "Team.ReadBasic.All": "list your teams",
           "Channel.ReadBasic.All": "list channels"}
SCOPES = " ".join(p["scope"] for p in PERMISSIONS) + " openid profile"


def lapsed_line(why: str = "") -> str:
    return (f"Microsoft Teams needs connecting again: {why or LAPSED} ‹Owner› presses Connect again in "
            f"Settings, Connections, Microsoft Teams ({PAGE}).")


class Refused(ValueError):
    """Something typed into the page that cannot be kept, or a tool's ask that cannot be done."""


class NotSetUp(LookupError):
    """No Microsoft app for this organisation, or no Teams connection for this person."""


class Lapsed(RuntimeError):
    """The sign-in cannot be renewed."""


class TeamsError(Exception):
    """A call Microsoft refused or never answered, with a sentence that can be said."""


# --- the rows ---------------------------------------------------------------------------------

def _models():
    from .models import TeamsApp, TeamsConnection

    return TeamsApp, TeamsConnection


def app_of(org_id: str):
    return _models()[0].objects.filter(org_id=str(org_id)).first() if org_id else None


def connection(user_id: str, org_id: str):
    """This person's Teams connection, or None. Both ids, always."""
    if not (user_id and org_id):
        return None
    return _models()[1].objects.filter(user_id=str(user_id), org_id=str(org_id)).first()


def _set(conn, **fields) -> None:
    fields["updated_at"] = time.time()
    _models()[1].objects.filter(id=conn.id, user_id=conn.user_id, org_id=conn.org_id).update(**fields)
    for k, v in fields.items():
        setattr(conn, k, v)


def lapse(conn, why: str = LAPSED) -> None:
    _set(conn, lapsed_at=time.time(), lapsed_said=why)
    log.info("teams: connection %s for user %s lapsed", conn.id, conn.user_id)


# --- the app, typed into Settings -------------------------------------------------------------

_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_DOMAIN = re.compile(r"^[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63})+$")


def _admin(who) -> None:
    if not getattr(who, "is_admin", False):
        raise Refused("Only an administrator of this organisation sets up the Microsoft app.")


def save_app(who, *, client_id: str = "", tenant_id: str = "", client_secret: str = "") -> None:
    """Keep the organisation's Microsoft app: each field given replaces the one kept."""
    _admin(who)
    client_id, tenant_id = str(client_id or "").strip(), str(tenant_id or "").strip()
    secret = str(client_secret or "").strip()
    client_secret = ""
    row = app_of(who.org_id)
    if client_id and not _GUID.match(client_id):
        raise Refused("That does not look like an Application (client) ID: it is a GUID such as "
                      "00000000-0000-0000-0000-000000000000. Nothing was saved.")
    if tenant_id and not (_GUID.match(tenant_id) or _DOMAIN.match(tenant_id)):
        raise Refused("That does not look like a Directory (tenant) ID: a GUID, or the organisation's "
                      "domain such as example.onmicrosoft.com. Nothing was saved.")
    if secret and _GUID.match(secret):
        raise Refused("That looks like the secret's ID, not its Value. Copy the Value column. Nothing was saved.")
    if secret and not (8 <= len(secret) <= 300 and re.match(r"^\S+$", secret)):
        raise Refused("That does not look like a client secret's Value. Nothing was saved.")
    if row is None and not (client_id and tenant_id and secret):
        raise Refused("The client ID, the tenant ID and the client secret are all needed. Nothing was saved.")
    if not (client_id or tenant_id or secret):
        raise Refused("Type something to save first.")
    fields: dict = {"saved_by": str(who.user_id), "saved_at": time.time()}
    if client_id:
        fields["client_id"] = client_id.lower()
    if tenant_id:
        fields["tenant_id"] = tenant_id.lower()
    if secret:
        fields["secret_sealed"] = _box().seal(secret)
        fields["secret_last4"] = secret[-4:]
    secret = ""
    model = _models()[0]
    if row is None:
        model.objects.create(org_id=str(who.org_id), **fields)
    else:
        model.objects.filter(id=row.id, org_id=str(who.org_id)).update(**fields)
        if client_id or tenant_id:
            # Tokens of another app or tenant are no use: everybody connects again.
            _models()[1].objects.filter(org_id=str(who.org_id)).update(
                lapsed_at=time.time(), lapsed_said="The Microsoft app was changed.", updated_at=time.time())
    log.info("teams: app saved for org %s by user %s", who.org_id, who.user_id)


def remove_app(who) -> None:
    _admin(who)
    _models()[0].objects.filter(org_id=str(who.org_id)).delete()
    log.info("teams: app removed for org %s by user %s", who.org_id, who.user_id)


# --- the sign-in -------------------------------------------------------------------------------

def callback_url(base: str) -> str:
    return base.rstrip("/") + CALLBACK


def new_state() -> str:
    return secrets.token_urlsafe(24)


def new_verifier() -> str:
    return secrets.token_urlsafe(48)


def _challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def consent_url(app, state: str, verifier: str, base: str) -> str:
    """Microsoft's own sign-in for this app, coming back to `callback_url(base)`."""
    q = {"client_id": app.client_id, "response_type": "code", "redirect_uri": callback_url(base),
         "response_mode": "query", "scope": SCOPES, "state": state, "prompt": "select_account",
         "code_challenge": _challenge(verifier), "code_challenge_method": "S256"}
    return f"{SIGN_IN}/{urllib.parse.quote(app.tenant_id)}/oauth2/v2.0/authorize?" + urllib.parse.urlencode(q)


def admin_consent_url(app, base: str) -> str:
    """The link a tenant administrator opens to agree to every permission for the organisation."""
    if app is None or not (app.client_id and app.tenant_id) or not base:
        return ""
    q = {"client_id": app.client_id, "scope": "https://graph.microsoft.com/.default",
         "redirect_uri": callback_url(base), "state": CONSENT_STATE}
    return f"{SIGN_IN}/{urllib.parse.quote(app.tenant_id)}/v2.0/adminconsent?" + urllib.parse.urlencode(q)


def _mask(said: str, *secret: str) -> str:
    for value in secret:
        if value and len(value) >= 6:
            said = said.replace(value, "[hidden]")
    return " ".join(str(said or "").split())[:300]


def _token_call(app, form: dict) -> dict:
    """POST to Microsoft's token endpoint for the app's tenant. A refused grant or client raises
    `Lapsed` (with why); Microsoft out of reach raises `TeamsError`."""
    import httpx

    secret = _box().open_(app.secret_sealed)
    body = {"client_id": app.client_id, "client_secret": secret, "scope": SCOPES, **form}
    url = f"{LOGIN}/{urllib.parse.quote(app.tenant_id)}/oauth2/v2.0/token"
    try:
        r = httpx.post(url, data=body, timeout=TIMEOUT, headers={"Accept": "application/json"})
    except httpx.HTTPError as exc:
        raise TeamsError(f"Microsoft's sign-in could not be reached ({type(exc).__name__}).") from None
    try:
        got = r.json()
    except ValueError:
        got = {}
    if r.status_code >= 300:
        error = str((got or {}).get("error") or r.status_code)
        said = str((got or {}).get("error_description") or "")
        log.warning("teams: token endpoint answered %s %s: %s", r.status_code, error,
                    _mask(said, secret, form.get("code", ""), form.get("refresh_token", "")))
        if error == "invalid_client":
            raise Lapsed(SECRET_LAPSED)
        if r.status_code in (400, 401):
            code = re.search(r"AADSTS\d+", said)
            raise Lapsed(f"Microsoft refused the sign-in ({code.group(0) if code else error}).")
        raise TeamsError(f"Microsoft's sign-in answered HTTP {r.status_code}.")
    if not isinstance(got, dict) or not got.get("access_token"):
        raise TeamsError("Microsoft's sign-in answered without an access token.")
    return got


def _scopes_of(said: str) -> str:
    """The granted scopes, without Graph's resource prefix when Microsoft puts it on."""
    return " ".join(s.rsplit("/", 1)[-1] for s in str(said or "").split())


def _token_fields(got: dict, now: float) -> dict:
    try:
        life = float(got.get("expires_in") or 3600)
    except (TypeError, ValueError):
        life = 3600.0
    out = {"access_sealed": _box().seal(str(got["access_token"])), "access_expires_at": now + life,
           "refreshed_at": now}
    if got.get("refresh_token"):
        out["refresh_sealed"] = _box().seal(str(got["refresh_token"]))
    if got.get("scope"):
        out["scopes"] = _scopes_of(got["scope"])
    return out


def exchange(app, code: str, verifier: str, base: str) -> dict:
    got = _token_call(app, {"grant_type": "authorization_code", "code": code,
                            "redirect_uri": callback_url(base), "code_verifier": verifier})
    return _token_fields(got, time.time())


_LOCKS: dict[int, threading.Lock] = {}
_LOCKS_LOCK = threading.Lock()


def _lock(conn_id: int) -> threading.Lock:
    with _LOCKS_LOCK:
        return _LOCKS.setdefault(conn_id, threading.Lock())


def refresh(conn, *, force: bool = False):
    """Renew the access token once, even when several calls want it at once. Microsoft hands back
    a new refresh token each time, and the old one must never be used twice."""
    with _lock(conn.id):
        fresh = connection(conn.user_id, conn.org_id)
        if fresh is None or not fresh.refresh_sealed:
            raise NotSetUp("Microsoft Teams is not connected.")
        if fresh.lapsed_at:
            raise Lapsed(lapsed_line(fresh.lapsed_said))
        if fresh.access_sealed != conn.access_sealed or (
                not force and fresh.access_expires_at - time.time() > RENEW_BEFORE):
            return fresh
        app = app_of(fresh.org_id)
        if app is None or not app.secret_sealed:
            raise NotSetUp("The Microsoft app is not set up in Settings, Connections, Microsoft Teams.")
        try:
            got = _token_call(app, {"grant_type": "refresh_token",
                                    "refresh_token": _box().open_(fresh.refresh_sealed)})
        except Lapsed as exc:
            lapse(fresh, str(exc) if str(exc) == SECRET_LAPSED else LAPSED)
            raise Lapsed(lapsed_line(fresh.lapsed_said)) from None
        _set(fresh, **_token_fields(got, time.time()))
        return fresh


# --- Graph ------------------------------------------------------------------------------------

def _retry_after(value, tries: int) -> float:
    try:
        return max(0.5, float(value))
    except (TypeError, ValueError):
        return RETRIES[min(tries, len(RETRIES) - 1)]


def _graph_error(r) -> str:
    try:
        e = (r.json() or {}).get("error") or {}
    except ValueError:
        e = {}
    code = str(e.get("code") or f"HTTP {r.status_code}")
    msg = " ".join(str(e.get("message") or "").split())[:200]
    return f"{code}: {msg}" if msg else code


class Graph:
    """One person's Microsoft Graph, with their delegated token, renewed when near its end or
    refused once."""

    def __init__(self, conn, *, sleep=time.sleep) -> None:
        self.conn = conn
        self._sleep = sleep

    def _fresh(self) -> None:
        if self.conn.lapsed_at:
            raise Lapsed(lapsed_line(self.conn.lapsed_said))
        if self.conn.access_expires_at - time.time() <= RENEW_BEFORE:
            self.conn = refresh(self.conn)

    def _once(self, method: str, url: str, body):
        import httpx

        headers = {"Authorization": "Bearer " + _box().open_(self.conn.access_sealed),
                   "Accept": "application/json"}
        tries = 0
        while True:
            try:
                r = httpx.request(method, url, headers=headers, json=body, timeout=TIMEOUT)
            except httpx.HTTPError as exc:
                raise TeamsError(f"Microsoft Graph could not be reached ({type(exc).__name__}).") from None
            if r.status_code not in (429, 503, 504) or tries >= len(RETRIES):
                return r
            wait = _retry_after(r.headers.get("Retry-After"), tries)
            if wait > RETRY_MOST:
                raise TeamsError(f"Microsoft asks Rouh to wait {int(wait)} seconds before calling again.")
            self._sleep(wait)
            tries += 1

    def _send(self, method: str, path: str, body=None, params: dict | None = None) -> dict:
        self._fresh()
        url = path if path.startswith("http") else GRAPH + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        r = self._once(method, url, body)
        if r.status_code == 401:
            self.conn = refresh(self.conn, force=True)
            r = self._once(method, url, body)
        if r.status_code >= 400:
            log.info("teams: %s %s answered %s", method, urllib.parse.urlsplit(url).path, r.status_code)
            if r.status_code == 401:
                raise TeamsError("Microsoft refused Rouh's sign-in for this call (" + _graph_error(r) + ").")
            if r.status_code == 403:
                raise TeamsError("Microsoft did not allow that (" + _graph_error(r) + ")."
                                 + _missing_said(self.conn))
            if r.status_code == 404:
                raise Refused("Microsoft Teams has no such conversation or message, or this account cannot see it.")
            raise TeamsError("Microsoft Teams answered " + _graph_error(r) + ".")
        if time.time() - (self.conn.reached_at or 0) > REACHED_EVERY:
            _set(self.conn, reached_at=time.time())
        if r.status_code == 204 or not r.content:
            return {}
        try:
            got = r.json()
        except ValueError:
            return {}
        return got if isinstance(got, dict) else {}

    def get(self, path: str, **params) -> dict:
        return self._send("GET", path, params={k: v for k, v in params.items() if v not in (None, "")})

    def post(self, path: str, body: dict) -> dict:
        return self._send("POST", path, body)

    def pages(self, path: str, *, most: int = 500, **params) -> list[dict]:
        """Every item of a list, following @odata.nextLink, up to `most`."""
        out: list[dict] = []
        got = self.get(path, **params)
        while True:
            out += [v for v in (got.get("value") or []) if isinstance(v, dict)]
            nxt = got.get("@odata.nextLink")
            if not nxt or len(out) >= most:
                return out[:most]
            got = self._send("GET", str(nxt))


def missing(conn) -> list[dict]:
    """The permissions Microsoft has not granted this connection, with what that stops."""
    if conn is None or not conn.scopes:
        return []
    have = {s.lower() for s in conn.scopes.split()}
    return [{"scope": p["scope"], "why": WITHOUT.get(p["scope"], p["what"]), "admin": p["admin"]}
            for p in PERMISSIONS if p["scope"] != "offline_access" and p["scope"].lower() not in have]


def _missing_said(conn) -> str:
    gone = missing(conn)
    if not gone:
        return ""
    return (" Microsoft has not granted " + ", ".join(m["scope"] for m in gone) + "; an administrator agrees for "
            f"the organisation in Settings, Connections, Microsoft Teams ({PAGE}).")


# --- connecting --------------------------------------------------------------------------------

def finish(who, code: str, verifier: str, base: str):
    """Back from Microsoft's sign-in: the tokens kept, who signed in read, what it reaches counted."""
    app = app_of(who.org_id)
    if app is None or not app.secret_sealed:
        raise NotSetUp("The Microsoft app is not set up yet.")
    fields = exchange(app, code, verifier, base)
    code = ""
    model = _models()[1]
    now = time.time()
    row = connection(who.user_id, who.org_id)
    blank = {"lapsed_at": 0.0, "lapsed_said": "", "connected_at": now, "reached_at": now, "updated_at": now}
    if row is None:
        row = model.objects.create(org_id=str(who.org_id), user_id=str(who.user_id), made_at=now, **fields, **blank)
    else:
        _set(row, **fields, **blank)
    g = Graph(row)
    me = g.get("/me", **{"$select": "id,displayName,mail,userPrincipalName"})
    org = ""
    try:
        orgs = g.get("/organization", **{"$select": "displayName"}).get("value") or []
        org = str((orgs[0] or {}).get("displayName") or "") if orgs else ""
    except (TeamsError, Refused):
        pass
    _set(g.conn, ms_user_id=str(me.get("id") or ""), name=str(me.get("displayName") or ""),
         email=str(me.get("mail") or me.get("userPrincipalName") or ""), org_name=org)
    try:
        _count(g)
    except (TeamsError, Refused) as exc:
        log.info("teams: connected, and the first count failed (%s)", exc)
    log.info("teams: user %s in org %s connected", who.user_id, who.org_id)
    return g.conn


def _count(g: Graph) -> dict:
    teams = g.pages("/me/joinedTeams", most=200, **{"$select": "id,displayName"})
    channels = 0
    for t in teams[:40]:
        try:
            channels += len(g.pages(f"/teams/{t['id']}/channels", most=500, **{"$select": "id"}))
        except (TeamsError, Refused):
            pass
    chats = g.pages("/me/chats", most=1000, **{"$top": 50, "$select": "id"})
    reach = {"teams": len(teams), "channels": channels, "chats": len(chats)}
    _set(g.conn, reach=reach, reached_at=time.time())
    return reach


def _reach_said(reach: dict) -> str:
    def n(k, one, many):
        v = int(reach.get(k) or 0)
        return f"{v} {one if v == 1 else many}"
    return f"{n('teams', 'team', 'teams')}, {n('channels', 'channel', 'channels')} and {n('chats', 'chat', 'chats')}"


def check(who) -> str:
    conn = connection(who.user_id, who.org_id)
    if conn is None:
        raise Refused("Microsoft Teams is not connected.")
    # A fresh token says the permissions as Microsoft grants them now, so an administrator's consent
    # given since the sign-in shows here without connecting again.
    conn = refresh(conn, force=True)
    reach = _count(Graph(conn))
    said = f"Microsoft Teams answered just now: {_reach_said(reach)}."
    gone = missing(conn)
    if gone:
        said += " Still waiting for an administrator: " + ", ".join(m["scope"] for m in gone) + "."
    return said


def disconnect(who) -> bool:
    gone, _ = _models()[1].objects.filter(user_id=str(who.user_id), org_id=str(who.org_id)).delete()
    log.info("teams: user %s in org %s disconnected", who.user_id, who.org_id)
    return bool(gone)


def _when(ts) -> str:
    from . import clock

    return clock.moment(ts).strftime("%-d %b %Y, %H:%M") if ts else ""


def public(who, base: str = "") -> dict:
    """Everything the page shows. Never a secret or a token."""
    app = app_of(who.org_id)
    conn = connection(who.user_id, who.org_id)
    out = {"admin": bool(getattr(who, "is_admin", False)), "callback": callback_url(base) if base else "",
           "permissions": [dict(p) for p in PERMISSIONS], "app": None, "connected": False,
           "consent_url": admin_consent_url(app, base), "missing": []}
    if app is not None:
        out["app"] = {"client_id": app.client_id, "tenant_id": app.tenant_id,
                      "secret_last4": app.secret_last4 if app.secret_sealed else "",
                      "ready": bool(app.client_id and app.tenant_id and app.secret_sealed)}
    if conn is not None:
        out.update(connected=bool(conn.access_sealed and not conn.lapsed_at), lapsed=bool(conn.lapsed_at),
                   lapsed_said=conn.lapsed_said,
                   account={"name": conn.name, "email": conn.email, "org": conn.org_name},
                   since=_when(conn.connected_at), reached=_when(conn.reached_at), reach=dict(conn.reach or {}),
                   missing=[{"scope": m["scope"], "why": m["why"]} for m in missing(conn)])
    return out


def status_line(who) -> str:
    """One sentence for a tool: connected as whom, or what to press."""
    conn = connection(who.user_id, who.org_id)
    if conn is None:
        return f"Microsoft Teams is not connected. ‹Owner› connects it in Settings, Connections, Microsoft Teams ({PAGE})."
    if conn.lapsed_at:
        return lapsed_line(conn.lapsed_said)
    said = f"Microsoft Teams is connected as {conn.name or conn.email}"
    if conn.reach:
        said += f", reaching {_reach_said(conn.reach)}"
    return said + "." + _missing_said(conn)


# --- reading -----------------------------------------------------------------------------------

_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<\s*(br|/p|/div|/li)\s*/?>", re.I)
_AT = re.compile(r"<at[^>]*>(.*?)</at>", re.I | re.S)


def plain(content: str, kind: str = "html") -> str:
    """A message body as plain words: tags out, mentions as @Name, breaks kept."""
    text = str(content or "")
    if kind == "html":
        text = _AT.sub(lambda m: "@" + _TAG.sub("", m.group(1)), text)
        text = _BREAK.sub("\n", text)
        text = _TAG.sub("", text)
        text = html.unescape(text)
    lines = [" ".join(ln.split()) for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def to_html(text: str) -> str:
    return "<p>" + "<br>".join(html.escape(ln) for ln in str(text).splitlines()) + "</p>"


def _author(m: dict) -> str:
    f = m.get("from") or {}
    for k in ("user", "application", "device"):
        who = f.get(k) or {}
        if who.get("displayName"):
            return str(who["displayName"])
    return "somebody"


def _stamp(iso: str) -> str:
    from . import clock
    import datetime as dt

    try:
        t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso or "")
    return clock.moment(t.timestamp()).strftime("%-d %b %H:%M")


def line(m: dict, *, where: str = "") -> str:
    """One message as a line: [its id] when, who: its words, its files, how many replies."""
    words = plain((m.get("body") or {}).get("content") or "", (m.get("body") or {}).get("contentType") or "html")
    files = [str(a.get("name") or "") for a in (m.get("attachments") or []) if a.get("name")]
    out = f"[{m.get('id')}] {_stamp(m.get('createdDateTime'))}{' in ' + where if where else ''}, {_author(m)}: "
    out += words.replace("\n", " / ") or ("(deleted)" if m.get("deletedDateTime") else "(no words)")
    if files:
        out += " [files: " + ", ".join(files) + "]"
    if m.get("subject"):
        out = out.replace(": ", f": ({m['subject']}) ", 1)
    return out


def _is_message(m: dict) -> bool:
    return str(m.get("messageType") or "message") == "message"


_CACHE: dict[int, tuple[float, dict]] = {}
CACHE_LIFE = 300.0


def places(g: Graph, *, fresh: bool = False) -> dict:
    """The person's teams with their channels, and their chats with their members, read once
    every few minutes."""
    hit = _CACHE.get(g.conn.id)
    if hit and not fresh and time.time() - hit[0] < CACHE_LIFE:
        return hit[1]
    teams = []
    for t in g.pages("/me/joinedTeams", most=200, **{"$select": "id,displayName,description"}):
        try:
            chans = g.pages(f"/teams/{t['id']}/channels", most=500,
                            **{"$select": "id,displayName,membershipType,webUrl"})
        except (TeamsError, Refused):
            chans = []
        teams.append({"id": t["id"], "name": str(t.get("displayName") or ""),
                      "channels": [{"id": c["id"], "name": str(c.get("displayName") or ""),
                                    "kind": str(c.get("membershipType") or "standard")} for c in chans]})
    me = g.conn.ms_user_id
    chats = []
    for c in g.pages("/me/chats", most=300, **{"$top": 50, "$expand": "members",
                                                 "$orderby": "lastMessagePreview/createdDateTime desc"}):
        people = [str(p.get("displayName") or "") for p in (c.get("members") or [])
                  if str(p.get("userId") or "") != me and p.get("displayName")]
        kind = str(c.get("chatType") or "group")
        name = str(c.get("topic") or "") or (people[0] if kind == "oneOnOne" and people else ", ".join(people[:4]))
        chats.append({"id": c["id"], "name": name or "a chat", "kind": kind, "people": people})
    out = {"teams": teams, "chats": chats}
    _CACHE[g.conn.id] = (time.time(), out)
    return out


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[#@]", " ", str(s or "").lower()).split())


def find_place(g: Graph, said: str) -> dict:
    """A channel ("Team / Channel", "Team > Channel", "#Channel") or a chat (its topic, or a person's
    name for the one-on-one chat with them): {"kind": "channel"|"chat", ids, "label"}. Two that fit
    as well as each other are said back, never guessed between."""
    said = str(said or "").strip()
    if not said:
        raise Refused("Say which channel or chat.")
    p = places(g)
    team_said, chan_said = "", _norm(said)
    for sep in (" / ", " > ", "/", ">", ": "):
        if sep in said:
            team_said, chan_said = (_norm(x) for x in said.split(sep, 1))
            break
    found: list[tuple[int, dict]] = []
    for t in p["teams"]:
        if team_said and team_said not in _norm(t["name"]):
            continue
        for c in t["channels"]:
            cn = _norm(c["name"])
            score = 3 if cn == chan_said else 1 if chan_said and chan_said in cn else 0
            if score:
                found.append((score + (1 if team_said and _norm(t["name"]) == team_said else 0),
                              {"kind": "channel", "team_id": t["id"], "channel_id": c["id"],
                               "label": f"{t['name']} / {c['name']}"}))
    if not team_said:
        for c in p["chats"]:
            names = [_norm(c["name"])] + [_norm(x) for x in c["people"]]
            score = 3 if chan_said in names else 1 if any(chan_said and chan_said in n for n in names) else 0
            if score and c["kind"] == "oneOnOne":
                score += 1
            if score:
                found.append((score, {"kind": "chat", "chat_id": c["id"],
                                      "label": ("the chat with " + c["name"]) if c["kind"] == "oneOnOne"
                                      else f"the chat {c['name']}"}))
    if not found:
        raise Refused(f"Rouh sees no Teams channel or chat called {said}. teams_list lists them.")
    best = max(s for s, _ in found)
    top = [f for s, f in found if s == best]
    if len(top) > 1:
        raise Refused(f"Several fit {said}: " + "; ".join(f["label"] for f in top[:6]) + ". Say which.")
    return top[0]


def _place_path(place: dict) -> str:
    if place["kind"] == "chat":
        return f"/chats/{urllib.parse.quote(place['chat_id'], safe='')}/messages"
    return (f"/teams/{urllib.parse.quote(place['team_id'], safe='')}/channels/"
            f"{urllib.parse.quote(place['channel_id'], safe='')}/messages")


def listing(conn, *, what: str = "all") -> str:
    g = Graph(conn)
    p = places(g, fresh=True)
    out = []
    if what in ("all", "teams", "channels"):
        if not p["teams"]:
            out.append("No teams.")
        for t in p["teams"]:
            chans = ", ".join(c["name"] + ("" if c["kind"] == "standard" else f" ({c['kind']})") for c in t["channels"])
            out.append(f"Team {t['name']}: {len(t['channels'])} channel{'' if len(t['channels']) == 1 else 's'}"
                       + (f": {chans}" if chans else ""))
    if what in ("all", "chats"):
        out.append(f"{len(p['chats'])} chat{'' if len(p['chats']) == 1 else 's'}, latest first:")
        for c in p["chats"][:60]:
            kind = {"oneOnOne": "one-on-one", "group": "group", "meeting": "meeting"}.get(c["kind"], c["kind"])
            out.append(f"- {c['name']} ({kind}" + (f", with {', '.join(c['people'][:6])}" if c["kind"] != "oneOnOne" and c["people"] else "") + ")")
    return "\n".join(out)


def read(conn, *, where: str, thread: str = "", most: int = 20) -> dict:
    """The newest messages of a channel or chat, or one channel thread with its replies."""
    g = Graph(conn)
    place = find_place(g, where)
    most = max(1, min(int(most or 20), MOST))
    path = _place_path(place)
    if thread:
        if place["kind"] != "channel":
            raise Refused("A chat has no threads: read the chat itself.")
        root = g.get(f"{path}/{urllib.parse.quote(thread, safe='')}")
        replies = g.pages(f"{path}/{urllib.parse.quote(thread, safe='')}/replies", most=most, **{"$top": min(most, 50)})
        msgs = [root] + sorted(replies, key=lambda m: str(m.get("createdDateTime") or ""))
        return {"title": f"A thread in {place['label']}",
                "lines": [line(m) for m in msgs if _is_message(m)]}
    params = {"$top": min(most, 50)}
    msgs = g.get(path, **params).get("value") or []
    msgs = [m for m in msgs if isinstance(m, dict) and _is_message(m)][:most]
    msgs.sort(key=lambda m: str(m.get("createdDateTime") or ""), reverse=True)
    lines = []
    for m in msgs:
        ln = line(m)
        n = len(m.get("replies") or [])
        if place["kind"] == "channel" and n:
            ln += f" ({n} repl{'y' if n == 1 else 'ies'})"
        lines.append(ln)
    label = place["label"]
    return {"title": label[:1].upper() + label[1:], "lines": lines}


def search(conn, words: str, *, most: int = 25) -> dict:
    """Microsoft Search over the messages this person can see, in channels and chats."""
    words = " ".join(str(words or "").split())
    if not words:
        raise Refused("Say what words to find.")
    g = Graph(conn)
    size = max(1, min(int(most or 25), 50))
    got = g.post("/search/query", {"requests": [{"entityTypes": ["chatMessage"],
                                                  "query": {"queryString": words}, "from": 0, "size": size}]})
    hits = []
    for answer in got.get("value") or []:
        for container in answer.get("hitsContainers") or []:
            hits += container.get("hits") or []
    lines = []
    for h in hits[:size]:
        m = h.get("resource") or {}
        where = ""
        ident = m.get("channelIdentity") or {}
        if ident.get("channelId"):
            where = _channel_label(g, ident.get("teamId", ""), ident.get("channelId", ""))
        elif m.get("chatId"):
            where = _chat_label(g, m["chatId"])
        if not (m.get("body") or {}).get("content") and h.get("summary"):
            m = dict(m, body={"content": h["summary"], "contentType": "html"})
        lines.append(line(m, where=where))
    return {"count": len(lines), "lines": lines}


def _channel_label(g: Graph, team_id: str, channel_id: str) -> str:
    for t in places(g)["teams"]:
        for c in t["channels"]:
            if c["id"] == channel_id and (not team_id or t["id"] == team_id):
                return f"{t['name']} / {c['name']}"
    return "a channel"


def _chat_label(g: Graph, chat_id: str) -> str:
    for c in places(g)["chats"]:
        if c["id"] == chat_id:
            return ("the chat with " + c["name"]) if c["kind"] == "oneOnOne" else f"the chat {c['name']}"
    return "a chat"


# --- a Teams link ------------------------------------------------------------------------------

_LINK = re.compile(r"^https://teams\.(?:microsoft|cloud\.microsoft|live)\.com/l/message/([^/?#]+)/(\d+)", re.I)


def parse_link(url: str) -> dict:
    """A Teams message link, as Teams' "Copy link" gives it: the channel or chat, the message, and
    for a reply its thread. https://teams.microsoft.com/l/message/<channel or chat id>/<message id>
    ?groupId=<team id>&parentMessageId=<thread>&..."""
    url = str(url or "").strip()
    m = _LINK.match(url)
    if not m:
        raise Refused("That is not a Teams message link (https://teams.microsoft.com/l/message/...).")
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    first = lambda k: (q.get(k) or [""])[0]  # noqa: E731
    conv = urllib.parse.unquote(m.group(1))
    msg = m.group(2)
    team = first("groupId")
    parent = first("parentMessageId")
    context = first("context")
    chat = "chat" in context.lower() if context else not team
    if not chat and not team:
        raise Refused("That Teams link names a channel without its team (groupId); open it in Teams and copy the link again.")
    return {"conv": conv, "message": msg, "team": team, "parent": parent if parent and parent != msg else "",
            "chat": chat}


def open_link(conn, url: str) -> dict:
    """The message a Teams link points to, with its thread's replies when it is a channel post."""
    p = parse_link(url)
    g = Graph(conn)
    q = lambda s: urllib.parse.quote(s, safe="")  # noqa: E731
    if p["chat"]:
        m = g.get(f"/chats/{q(p['conv'])}/messages/{q(p['message'])}")
        return {"title": f"A message in {_chat_label(g, p['conv'])}", "lines": [line(m)]}
    base = f"/teams/{q(p['team'])}/channels/{q(p['conv'])}/messages"
    where = _channel_label(g, p["team"], p["conv"])
    if p["parent"]:
        root = g.get(f"{base}/{q(p['parent'])}")
        m = g.get(f"{base}/{q(p['parent'])}/replies/{q(p['message'])}")
        return {"title": f"A reply in a thread in {where}", "lines": [line(root) + "  (the thread's first message)", line(m)]}
    root = g.get(f"{base}/{q(p['message'])}")
    replies = g.pages(f"{base}/{q(p['message'])}/replies", most=20, **{"$top": 20})
    replies.sort(key=lambda r: str(r.get("createdDateTime") or ""))
    return {"title": f"A message in {where}", "lines": [line(x) for x in [root] + replies if _is_message(x)]}


# --- sending -----------------------------------------------------------------------------------

def send(conn, *, to: str, text: str, thread: str = "") -> dict:
    """Post `text` in a channel (or as a reply in one of its threads) or a chat, as the person."""
    text = str(text or "").strip()
    if not text:
        raise Refused("Say what the message says.")
    if len(text) > 20000:
        raise Refused("That message is too long for Teams.")
    g = Graph(conn)
    place = find_place(g, to)
    path = _place_path(place)
    if thread:
        if place["kind"] != "channel":
            raise Refused("A chat has no threads: send it to the chat without one.")
        path += f"/{urllib.parse.quote(thread, safe='')}/replies"
    got = g.post(path, {"body": {"contentType": "html", "content": to_html(text)}})
    return {"id": str(got.get("id") or ""), "where": place["label"], "url": str(got.get("webUrl") or "")}
