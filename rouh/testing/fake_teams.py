"""A stand-in for Microsoft's sign-in (Entra ID) and Microsoft Graph's Teams endpoints (`rouh/teams.py`).

    python -m rouh.testing.fake_teams --port 8771

Point Rouh at it with ROUH_TEAMS_LOGIN=http://127.0.0.1:8771 and
ROUH_TEAMS_GRAPH=http://127.0.0.1:8771/v1.0 (a test world: ROUH_TEST_TEAMS_LOGIN and
ROUH_TEST_TEAMS_GRAPH, `tests/e2e/conftest.py`). It knows one app (`CLIENT_ID`, `TENANT_ID`,
`CLIENT_SECRET`), signs anybody in with one press on its own page, checks the PKCE verifier, and
serves a small made-up organisation: two teams with channels and messages, and three chats.

    GET  /_calls        every call it was sent, newest last (tokens never included)
    POST /_noadmin      grant tokens without ChannelMessage.Read.All, as a tenant without admin consent
    POST /_expire       every access token refused from now on, so a refresh is needed
    POST /_lapse        every refresh token refused from now on
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLIENT_ID = "3f2a9c1e-5b7d-4e8a-9c21-6d0f4b8a7e13"
TENANT_ID = "8b1d4c2a-0e6f-4a3b-b5c7-1f9e2d8a6c40"
CLIENT_SECRET = "Fk8Q~stand.in-secret-value-0001"
ME = {"id": "u-alex", "displayName": "Alex Example", "mail": "alex@northwind.example",
      "userPrincipalName": "alex@northwind.example"}

STATE = {"codes": {}, "access": set(), "refresh": set(), "noadmin": False, "calls": [], "posted": []}
LOCK = threading.Lock()
ALL = ("User.Read offline_access Team.ReadBasic.All Channel.ReadBasic.All ChannelMessage.Read.All "
       "ChannelMessage.Send Chat.Read ChatMessage.Send openid profile")


def _msg(mid, who, text, when, *, replies=None, kind="message", subject=None, chat=None, chan=None):
    m = {"id": mid, "messageType": kind, "createdDateTime": when, "subject": subject,
         "from": {"user": {"id": "u-" + who.split()[0].lower(), "displayName": who}},
         "body": {"contentType": "html", "content": text}, "attachments": []}
    if chat:
        m["chatId"] = chat
    if chan:
        m["channelIdentity"] = {"teamId": chan[0], "channelId": chan[1]}
    if replies is not None:
        m["replies"] = replies
    return m


TEAMS = [{"id": "t-ops", "displayName": "Operations"}, {"id": "t-sales", "displayName": "Sales"}]
CHANNELS = {
    "t-ops": [{"id": "19:general-ops@thread.tacv2", "displayName": "General", "membershipType": "standard"},
              {"id": "19:launch@thread.tacv2", "displayName": "Launch", "membershipType": "standard"}],
    "t-sales": [{"id": "19:general-sales@thread.tacv2", "displayName": "General", "membershipType": "standard"},
                {"id": "19:pricing@thread.tacv2", "displayName": "Pricing", "membershipType": "private"}],
}
CH_MSGS = {
    ("t-ops", "19:launch@thread.tacv2"): [
        _msg("1764900000001", "Mira Calden", "<p>Launch moves to <b>Thursday</b>. Agreed?</p>", "2026-12-04T09:00:00Z",
             subject="Launch date", chan=("t-ops", "19:launch@thread.tacv2")),
        _msg("1764900000002", "Jonas Field", "<p>Docs are ready, <at id=\"0\">Alex Example</at> please check.</p>",
             "2026-12-04T10:30:00Z", chan=("t-ops", "19:launch@thread.tacv2")),
        _msg("1764900000003", "System", "<systemEventMessage/>", "2026-12-04T10:31:00Z", kind="systemEventMessage"),
    ],
    ("t-sales", "19:pricing@thread.tacv2"): [
        _msg("1764900000101", "Lena Moraes", "<p>New price list attached.</p>", "2026-12-03T08:00:00Z",
             chan=("t-sales", "19:pricing@thread.tacv2")),
    ],
}
REPLIES = {
    "1764900000001": [_msg("1764900000011", "Alex Example", "<p>Yes, Thursday works.</p>", "2026-12-04T09:05:00Z"),
                      _msg("1764900000012", "Jonas Field", "<p>Agreed.</p>", "2026-12-04T09:07:00Z")],
}
CHATS = [
    {"id": "19:alex_mira@unq.gbl.spaces", "chatType": "oneOnOne", "topic": None,
     "members": [{"userId": "u-alex", "displayName": "Alex Example"}, {"userId": "u-mira", "displayName": "Mira Calden"}]},
    {"id": "19:board@thread.v2", "chatType": "group", "topic": "Board prep",
     "members": [{"userId": "u-alex", "displayName": "Alex Example"}, {"userId": "u-jonas", "displayName": "Jonas Field"},
                 {"userId": "u-lena", "displayName": "Lena Moraes"}]},
    {"id": "19:meeting_x@thread.v2", "chatType": "meeting", "topic": "Weekly sync",
     "members": [{"userId": "u-alex", "displayName": "Alex Example"}]},
]
CHAT_MSGS = {
    "19:alex_mira@unq.gbl.spaces": [
        _msg("1764800000001", "Mira Calden", "<p>Can you send me the Q4 numbers?</p>", "2026-12-05T07:10:00Z",
             chat="19:alex_mira@unq.gbl.spaces")],
    "19:board@thread.v2": [
        _msg("1764800000101", "Lena Moraes", "<p>Board deck v3 is in the folder.</p>", "2026-12-02T15:00:00Z",
             chat="19:board@thread.v2")],
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _json(self, code: int, body) -> None:
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _redirect(self, url: str) -> None:
        self.send_response(302)
        self.send_header("Location", url)
        self.end_headers()

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _note(self, method: str, path: str, extra=None) -> None:
        with LOCK:
            STATE["calls"].append({"method": method, "path": path, "at": time.time(), **(extra or {})})

    def _authed(self) -> bool:
        tok = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
        if tok not in STATE["access"]:
            self._json(401, {"error": {"code": "InvalidAuthenticationToken", "message": "Access token has expired."}})
            return False
        return True

    # -- GET --------------------------------------------------------------------------------

    def do_GET(self):  # noqa: N802
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        path = u.path
        if path == "/_calls":
            return self._json(200, STATE["calls"])
        if path == "/_posted":
            return self._json(200, STATE["posted"])
        m = re.match(r"^/([^/]+)/oauth2/v2\.0/authorize$", path)
        if m:
            self._note("GET", path, {"client_id": q.get("client_id"), "scope": q.get("scope")})
            if q.get("client_id") != CLIENT_ID or m.group(1) != TENANT_ID:
                return self._page(400, "<h1>Sign in</h1><p>AADSTS700016: Application not found in the directory.</p>")
            code = secrets.token_urlsafe(16)
            with LOCK:
                STATE["codes"][code] = {"challenge": q.get("code_challenge"), "redirect": q.get("redirect_uri")}
            back = q["redirect_uri"] + "?" + urllib.parse.urlencode({"code": code, "state": q.get("state", "")})
            deny = q["redirect_uri"] + "?" + urllib.parse.urlencode({
                "error": "access_denied", "state": q.get("state", ""),
                "error_description": "AADSTS65004: User declined to consent to access the app."})
            return self._page(200, f"""<h1>Microsoft (stand-in)</h1><p>Sign in to Rouh as {html.escape(ME['mail'])}</p>
<p>Rouh asks for: {html.escape(q.get('scope', ''))}</p>
<p><a id="accept" href="{html.escape(back)}">Accept</a> <a id="cancel" href="{html.escape(deny)}">Cancel</a></p>""")
        m = re.match(r"^/([^/]+)/v2\.0/adminconsent$", path)
        if m:
            self._note("GET", path)
            with LOCK:
                STATE["noadmin"] = False
            return self._redirect(q["redirect_uri"] + "?" + urllib.parse.urlencode(
                {"admin_consent": "True", "tenant": m.group(1), "state": q.get("state", "")}))
        if path.startswith("/v1.0/"):
            self._note("GET", path)
            if not self._authed():
                return None
            return self._graph_get(path[len("/v1.0"):], q)
        return self._json(404, {"error": {"code": "NotFound", "message": path}})

    def _page(self, code: int, body: str) -> None:
        raw = f"<!doctype html><html><head><title>Sign in to your account</title></head><body>{body}</body></html>".encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _graph_get(self, path: str, q: dict):
        path = urllib.parse.unquote(path)
        if path == "/me":
            return self._json(200, ME)
        if path == "/organization":
            return self._json(200, {"value": [{"displayName": "Northwind Example Ltd"}]})
        if path == "/me/joinedTeams":
            return self._json(200, {"value": TEAMS})
        m = re.match(r"^/teams/([^/]+)/channels$", path)
        if m:
            return self._json(200, {"value": CHANNELS.get(m.group(1), [])})
        if path == "/me/chats":
            return self._json(200, {"value": CHATS})
        m = re.match(r"^/teams/([^/]+)/channels/([^/]+)/messages(?:/([^/]+)(?:/replies(?:/([^/]+))?)?)?$", path)
        if m:
            if STATE["noadmin"]:
                return self._json(403, {"error": {"code": "Forbidden", "message": "Missing scope permissions on the request."}})
            msgs = CH_MSGS.get((m.group(1), m.group(2)), [])
            if m.group(3) is None:
                out = [dict(x, replies=REPLIES.get(x["id"], [])) for x in msgs]
                return self._json(200, {"value": list(reversed(out))})
            root = next((x for x in msgs if x["id"] == m.group(3)), None)
            if root is None:
                return self._json(404, {"error": {"code": "NotFound", "message": "No such message."}})
            if "/replies" not in path:
                return self._json(200, root)
            reps = REPLIES.get(root["id"], [])
            if m.group(4):
                hit = next((x for x in reps if x["id"] == m.group(4)), None)
                return self._json(200, hit) if hit else self._json(404, {"error": {"code": "NotFound"}})
            return self._json(200, {"value": reps})
        m = re.match(r"^/chats/([^/]+)/messages(?:/([^/]+))?$", path)
        if m:
            msgs = CHAT_MSGS.get(m.group(1), [])
            if m.group(2):
                hit = next((x for x in msgs if x["id"] == m.group(2)), None)
                return self._json(200, hit) if hit else self._json(404, {"error": {"code": "NotFound"}})
            return self._json(200, {"value": list(reversed(msgs))})
        return self._json(404, {"error": {"code": "NotFound", "message": path}})

    # -- POST -------------------------------------------------------------------------------

    def do_POST(self):  # noqa: N802
        u = urllib.parse.urlsplit(self.path)
        path = u.path
        raw = self._body()
        if path in ("/_noadmin", "/_expire", "/_lapse"):
            with LOCK:
                if path == "/_noadmin":
                    STATE["noadmin"] = True
                elif path == "/_expire":
                    STATE["access"].clear()
                else:
                    STATE["refresh"].clear()
            return self._json(200, {"ok": True})
        m = re.match(r"^/([^/]+)/oauth2/v2\.0/token$", path)
        if m:
            form = {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}
            self._note("POST", path, {"grant_type": form.get("grant_type")})
            if form.get("client_id") != CLIENT_ID or form.get("client_secret") != CLIENT_SECRET:
                return self._json(401, {"error": "invalid_client",
                                        "error_description": "AADSTS7000215: Invalid client secret provided."})
            if form.get("grant_type") == "authorization_code":
                with LOCK:
                    issued = STATE["codes"].pop(form.get("code", ""), None)
                verifier = form.get("code_verifier", "")
                want = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
                if not issued or issued["challenge"] != want or issued["redirect"] != form.get("redirect_uri"):
                    return self._json(400, {"error": "invalid_grant",
                                            "error_description": "AADSTS70008: The provided authorization code is invalid."})
            elif form.get("grant_type") == "refresh_token":
                if form.get("refresh_token") not in STATE["refresh"]:
                    return self._json(400, {"error": "invalid_grant",
                                            "error_description": "AADSTS700082: The refresh token has expired."})
                with LOCK:
                    STATE["refresh"].discard(form["refresh_token"])
            else:
                return self._json(400, {"error": "unsupported_grant_type"})
            access, refresh = "at-" + secrets.token_urlsafe(12), "rt-" + secrets.token_urlsafe(12)
            with LOCK:
                STATE["access"].add(access)
                STATE["refresh"].add(refresh)
            scope = ALL.replace("ChannelMessage.Read.All ", "") if STATE["noadmin"] else ALL
            return self._json(200, {"token_type": "Bearer", "expires_in": 3600, "access_token": access,
                                    "refresh_token": refresh,
                                    "scope": " ".join("https://graph.microsoft.com/" + s if s[0].isupper() else s
                                                      for s in scope.split())})
        if path.startswith("/v1.0/"):
            self._note("POST", path)
            if not self._authed():
                return None
            body = json.loads(raw or b"{}")
            p = urllib.parse.unquote(path[len("/v1.0"):])
            if p == "/search/query":
                words = str(((body.get("requests") or [{}])[0].get("query") or {}).get("queryString") or "").lower()
                pool = [x for v in CH_MSGS.values() for x in v] + [x for v in CHAT_MSGS.values() for x in v]
                hits = [{"summary": x["body"]["content"], "resource": x} for x in pool
                        if x.get("messageType") == "message" and all(w in x["body"]["content"].lower() for w in words.split())]
                return self._json(200, {"value": [{"hitsContainers": [{"hits": hits, "total": len(hits)}]}]})
            if re.match(r"^/(teams/[^/]+/channels/[^/]+|chats/[^/]+)/messages(/[^/]+/replies)?$", p):
                mid = str(int(time.time() * 1000))
                with LOCK:
                    STATE["posted"].append({"path": p, "body": body})
                return self._json(201, {"id": mid, "webUrl": "https://teams.microsoft.com/l/message/x/" + mid})
            return self._json(404, {"error": {"code": "NotFound", "message": p}})
        return self._json(404, {"error": {"code": "NotFound"}})


def serve(port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """Serve in a thread of this process (a check of one's own, and the stack test's stand-ins)."""
    srv = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8771)
    a = ap.parse_args()
    s = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"fake teams on http://127.0.0.1:{a.port}", flush=True)
    s.serve_forever()
