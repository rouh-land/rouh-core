"""A stand-in for Twilio's REST API that also plays a ConversationRelay call into Rouh (`rouh/calls/`).

    python -m rouh.testing.fake_twilio --port 8781

Point Rouh at it with ROUH_TWILIO_API=http://127.0.0.1:8781 (a test world: ROUH_TEST_TWILIO_API,
`tests/e2e/conftest.py`). It knows one account (`SID`, `TOKEN`) with two numbers in it. A lab call
(`POST .../Calls.json` with Twiml) is played the way Twilio would: it posts a signed incoming-call
webhook to Rouh's voice hook, follows the TwiML it gets back - a plain <Say>, or <Connect> to
ConversationRelay, whose socket it opens and speaks into (setup, then the lab's lines as prompts,
reading Rouh's text tokens back) - then posts the signed status callbacks. Nothing here is a real
call: it proves Rouh's side of the wire, never the phone network (only the call lab does that).

    GET  /_calls     everything it was asked and everything Rouh said back on the socket, newest last
    POST /_dial      {from, to, say: [lines], base}: play an incoming call now, as if somebody rang
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree

SID = "AC" + "0" * 30 + "42"
TOKEN = "stand-in-auth-token-0001"
NUMBERS = [{"sid": "PN" + "1" * 32, "phone_number": "+15005550006", "friendly_name": "Rouh line",
            "voice_url": ""},
           {"sid": "PN" + "2" * 32, "phone_number": "+15005550007", "friendly_name": "Lab caller",
            "voice_url": ""}]
STATE = {"log": [], "calls": {}}
LOCK = threading.Lock()


def note(**what) -> None:
    with LOCK:
        STATE["log"].append({"at": time.time(), **what})
        del STATE["log"][:-300]


def sign(url: str, params: dict) -> str:
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    return base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()


def post_form(url: str, params: dict) -> tuple[int, str]:
    body = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": sign(url, params)})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def play(base: str, frm: str, to: str, lines: list[str], lab_sid: str = "", lab_status: str = "") -> None:
    """One incoming call to Rouh, played end to end."""
    from websockets.sync.client import connect

    sid = "CA" + secrets.token_hex(16)
    began = time.time()
    code, twiml = post_form(base + "/hooks/phone/twilio/voice",
                            {"CallSid": sid, "AccountSid": SID, "From": frm, "To": to, "CallStatus": "ringing",
                             "Direction": "inbound"})
    note(kind="voice", sid=sid, status=code, twiml=twiml[:600])
    heard: list[str] = []
    if code == 200 and "<ConversationRelay" in twiml:
        root = ElementTree.fromstring(twiml)
        relay = root.find(".//ConversationRelay")
        url = relay.get("url")
        heard.append(relay.get("welcomeGreeting") or "")
        with connect(url, open_timeout=10) as ws:
            ws.send(json.dumps({"type": "setup", "sessionId": "VX" + secrets.token_hex(8), "callSid": sid,
                                "from": frm, "to": to, "direction": "inbound",
                                "customParameters": {"call": relay.find("Parameter").get("value")}}))
            ended = False
            for line in lines + ["No, that's all. Thanks, bye."]:
                time.sleep(0.5)
                ws.send(json.dumps({"type": "prompt", "voicePrompt": line, "lang": "en-US", "last": True}))
                said, deadline = [], time.time() + 30
                while time.time() < deadline:
                    try:
                        m = json.loads(ws.recv(timeout=deadline - time.time()))
                    except TimeoutError:
                        break
                    if m.get("type") == "text":
                        said.append(m.get("token") or "")
                        if m.get("last"):
                            break
                    elif m.get("type") == "end":
                        ended = True
                        break
                heard.append("".join(said))
                note(kind="turn", sid=sid, caller=line, rouh="".join(said))
                if ended:
                    break
            if not ended:
                try:
                    m = json.loads(ws.recv(timeout=15))
                    ended = m.get("type") == "end"
                except Exception:  # noqa: BLE001
                    pass
        post_form(base + "/hooks/phone/twilio/relay-end?call=" + relay.find("Parameter").get("value"),
                  {"CallSid": sid, "AccountSid": SID, "HandoffData": json.dumps({"reason": "done"})})
    elif code == 200:
        heard += re.findall(r"<Say>(.*?)</Say>", twiml)
    took = max(1, int(time.time() - began))
    post_form(base + "/hooks/phone/twilio/status", {"CallSid": sid, "AccountSid": SID, "CallStatus": "completed",
                                                    "CallDuration": str(took), "From": frm, "To": to})
    with LOCK:
        STATE["calls"][sid] = {"duration": took, "price": "-0.0790", "heard": heard}
        if lab_sid:
            STATE["calls"][lab_sid] = {"duration": took, "price": "-0.0140", "recorded": True}
    if lab_sid and lab_status:
        post_form(lab_status, {"CallSid": lab_sid, "AccountSid": SID, "CallStatus": "completed",
                               "CallDuration": str(took)})
    note(kind="ended", sid=sid, heard=heard)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code: int, body) -> None:
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authed(self) -> bool:
        got = self.headers.get("Authorization") or ""
        want = "Basic " + base64.b64encode(f"{SID}:{TOKEN}".encode()).decode()
        return hmac.compare_digest(got, want)

    def _form(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode() if n else ""
        if self.headers.get("Content-Type", "").startswith("application/json"):
            return json.loads(raw or "{}")
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw).items()}

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/_calls":
            return self._json(200, STATE["log"])
        if not self._authed():
            return self._json(401, {"code": 20003, "message": "Authenticate"})
        pre = f"/2010-04-01/Accounts/{SID}"
        if path == pre + ".json":
            return self._json(200, {"sid": SID, "status": "active", "type": "Full", "friendly_name": "Lab"})
        if path == pre + "/IncomingPhoneNumbers.json":
            return self._json(200, {"incoming_phone_numbers": NUMBERS})
        if re.fullmatch(pre + r"/Recordings/RE\w+\.mp3", path):
            data = b"ID3" + b"\0" * 512   # a stand-in, not a real sound
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        m = re.fullmatch(pre + r"/Calls/(CA\w+)(/Recordings)?\.json", path)
        if m:
            c = STATE["calls"].get(m.group(1)) or {}
            if m.group(2):
                recs = ([{"sid": "RE" + m.group(1)[2:], "uri": f"{pre}/Recordings/RE{m.group(1)[2:]}.json"}]
                        if c.get("recorded") else [])
                return self._json(200, {"recordings": recs})
            return self._json(200, {"sid": m.group(1), "duration": str(c.get("duration", 0)),
                                    "price": c.get("price")})
        return self._json(404, {"message": "not here"})

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        form = self._form()
        if path == "/_dial":
            threading.Thread(target=play, args=(form["base"], form["from"], form["to"], form.get("say") or []),
                             daemon=True).start()
            return self._json(200, {"ok": True})
        if not self._authed():
            return self._json(401, {"code": 20003, "message": "Authenticate"})
        pre = f"/2010-04-01/Accounts/{SID}"
        m = re.fullmatch(pre + r"/IncomingPhoneNumbers/(PN\w+)\.json", path)
        if m:
            for n in NUMBERS:
                if n["sid"] == m.group(1):
                    n["voice_url"] = form.get("VoiceUrl", n["voice_url"])
                    note(kind="wired", number=n["phone_number"], voice_url=n["voice_url"])
                    return self._json(200, n)
            return self._json(404, {"message": "no such number"})
        if path == pre + "/Calls.json":
            lab_sid = "CA" + secrets.token_hex(16)
            status = form.get("StatusCallback", "")
            base = status.split("/hooks/", 1)[0]
            lines = re.findall(r"<Say>(.*?)</Say>", form.get("Twiml", ""))
            note(kind="lab_call", sid=lab_sid, frm=form.get("From"), to=form.get("To"), lines=lines)
            threading.Thread(target=play, args=(base, form.get("From"), form.get("To"), lines, lab_sid, status),
                             daemon=True).start()
            return self._json(201, {"sid": lab_sid, "status": "queued"})
        return self._json(404, {"message": "not here"})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8781)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"fake twilio on http://127.0.0.1:{a.port}  sid {SID}  token {TOKEN}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
