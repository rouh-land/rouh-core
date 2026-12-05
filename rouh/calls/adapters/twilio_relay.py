"""Twilio, with ConversationRelay: the first vendor (spec, build order 1).

Twilio carries the call and does the speech, the turn-taking and the interruptions; Rouh writes every
word. A call to Rouh's Twilio number posts to `/hooks/phone/twilio/voice`; Rouh answers with TwiML
that connects the call to ConversationRelay with Rouh's own socket for that one call
(`/phone/brain/ws/<call id>?k=<token>`, the token signed with the brain's secret for that call only).
Over the socket Twilio sends what the caller said (`prompt`), when they spoke over Rouh (`interrupt`),
keys they pressed (`dtmf`); Rouh streams back `text` tokens and, to end, `end`
(https://www.twilio.com/docs/voice/conversationrelay/websocket-messages).

No Twilio SDK: the REST API is asked with httpx, with the Account SID and Auth Token from the Keys
page, read at each call and never logged. Every webhook's `X-Twilio-Signature` is checked first
(HMAC-SHA1 of the address and the sorted form, with the Auth Token,
https://www.twilio.com/docs/usage/webhooks/webhooks-security); one that does not check is dropped.
`ROUH_TWILIO_API` points a test world at a stand-in (`rouh/testing/fake_twilio.py`).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import time
import urllib.parse
from xml.sax.saxutils import quoteattr

from .. import brain, contract, record
from ..contract import (ANSWERED, ENDED, FAILED, RINGING, Artifacts, BadSignature, Capabilities, Event,
                        Health, Hook, NotSetUp, Reply, VendorError)

log = logging.getLogger("rouh.calls.twilio")

SID = "TWILIO_ACCOUNT_SID"
TOKEN = "TWILIO_AUTH_TOKEN"
VERSION = "2010-04-01"
TIMEOUT = 15.0
VOICE_HOOK = "/hooks/phone/twilio/voice"
STATUS_HOOK = "/hooks/phone/twilio/status"
END_HOOK = "/hooks/phone/twilio/relay-end"
PLAIN = "You have reached Rouh. Nobody can take your call right now. Goodbye."

STATUS = {"queued": RINGING, "initiated": RINGING, "ringing": RINGING, "in-progress": ANSWERED,
          "answered": ANSWERED, "completed": ENDED, "busy": FAILED, "failed": FAILED,
          "no-answer": FAILED, "canceled": FAILED}


def api_base() -> str:
    return (os.environ.get("ROUH_TWILIO_API") or "https://api.twilio.com").rstrip("/")


def keys() -> tuple[str, str]:
    from rouh import service_keys

    return service_keys.value(SID).strip(), service_keys.value(TOKEN).strip()


def signature(token: str, url: str, params: dict) -> str:
    """Twilio's signature of a webhook: HMAC-SHA1 over the address and each form field, sorted."""
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode("utf-8"), hashlib.sha1).digest()).decode()


def ws_base(http_base: str) -> str:
    return "wss://" + http_base.split("://", 1)[1] if http_base.startswith("https://") else \
        "ws://" + http_base.split("://", 1)[-1]


def _xml(*parts: str) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"


class TwilioRelay(contract.Adapter):
    id = "twilio"
    name = "Twilio ConversationRelay"
    maturity = "lab"

    def capabilities(self) -> Capabilities:
        return Capabilities(modes=(contract.MODE_A,), inbound=True, outbound=False, sms=False,
                            transfer=True, dtmf=True, recording=True, countries=("US",), wire="websocket")

    def configured(self) -> bool:
        sid, token = keys()
        return bool(sid and token)

    # --- REST ------------------------------------------------------------------------------
    async def _api(self, method: str, path: str, data: dict | None = None, params: dict | None = None) -> dict:
        import httpx

        sid, token = keys()
        if not (sid and token):
            raise NotSetUp("Twilio's Account SID and Auth Token are not on the Keys page yet.")
        url = f"{api_base()}/{VERSION}/Accounts/{sid}{path}"
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                r = await client.request(method, url, data=data, params=params, auth=(sid, token))
        except httpx.HTTPError as exc:
            raise VendorError(f"Twilio could not be reached ({type(exc).__name__}).") from None
        if r.status_code in (401, 403):
            raise VendorError("Twilio did not accept the Account SID and Auth Token.")
        if r.status_code >= 400:
            try:
                said = str(r.json().get("message") or "")[:200]
            except Exception:  # noqa: BLE001
                said = ""
            raise VendorError(f"Twilio answered {r.status_code}{': ' + said if said else ''}.")
        try:
            return r.json()
        except Exception:  # noqa: BLE001
            return {}

    async def health(self) -> Health:
        if not self.configured():
            return Health(False, "Twilio's keys are not on the Keys page yet.")
        try:
            acct = await self._api("GET", ".json")
            nums = await self._api("GET", "/IncomingPhoneNumbers.json", params={"PageSize": 50})
        except (VendorError, NotSetUp) as exc:
            return Health(False, str(exc))
        if str(acct.get("status") or "active") != "active":
            return Health(False, f"The Twilio account is {acct.get('status')}.")
        numbers = [{"ref": n.get("sid"), "number": n.get("phone_number"),
                    "voice_url": n.get("voice_url") or "", "name": n.get("friendly_name") or ""}
                   for n in nums.get("incoming_phone_numbers") or []]
        trial = str(acct.get("type") or "") == "Trial"
        said = f"Twilio answered: {len(numbers)} number{'s' if len(numbers) != 1 else ''} in the account"
        said += " (a trial account: it can only call numbers verified there)." if trial else "."
        return Health(True, said, numbers)

    async def provision_number(self, country: str, area: str = "", *, buy: bool = False, ref: str = "",
                               base: str = "") -> dict:
        """Wire a number already in the account to Rouh (`ref`), or, only with `buy`, buy one first.
        Buying spends money, so nothing on the page does it without the owner's own press."""
        if buy and not ref:
            found = await self._api("GET", f"/AvailablePhoneNumbers/{country or 'US'}/Local.json",
                                    params={"AreaCode": area} if area else {"PageSize": 1})
            avail = found.get("available_phone_numbers") or []
            if not avail:
                raise VendorError("Twilio has no number free there just now.")
            got = await self._api("POST", "/IncomingPhoneNumbers.json",
                                  data={"PhoneNumber": avail[0]["phone_number"]})
            ref = got.get("sid") or ""
        if not ref:
            raise VendorError("Pick a number from the account first.")
        wired = await self._api("POST", f"/IncomingPhoneNumbers/{ref}.json", data={
            "VoiceUrl": base + VOICE_HOOK, "VoiceMethod": "POST",
            "StatusCallback": base + STATUS_HOOK, "StatusCallbackMethod": "POST"})
        return {"ref": ref, "number": wired.get("phone_number") or ""}

    async def release_number(self, ref: str) -> None:
        await self._api("DELETE", f"/IncomingPhoneNumbers/{ref}.json")

    async def hangup(self, call_ref: str) -> None:
        await self._api("POST", f"/Calls/{call_ref}.json", data={"Status": "completed"})

    async def lab_call(self, *, from_number: str, to_number: str, base: str, hold_s: int = 20,
                       say: str = "") -> str:
        """The lab's caller: a call from the test number to Rouh's, recorded, saying `say` and waiting.
        Not `place_call`: it carries no goal and never speaks for the owner."""
        twiml = _xml('<Pause length="3"/>' + (f"<Say>{_text(say)}</Say>" if say else "")
                     + f'<Pause length="{int(hold_s)}"/><Hangup/>')
        got = await self._api("POST", "/Calls.json", data={
            "From": from_number, "To": to_number, "Twiml": twiml, "Record": "true",
            "StatusCallback": base + STATUS_HOOK + "?lab=1", "StatusCallbackMethod": "POST"})
        return got.get("sid") or ""

    async def fetch_artifacts(self, call_ref: str) -> Artifacts:
        c = await self._api("GET", f"/Calls/{call_ref}.json")
        recs = await self._api("GET", f"/Calls/{call_ref}/Recordings.json")
        rec = (recs.get("recordings") or [{}])[0] if recs.get("recordings") else {}
        url = ""
        if rec.get("uri"):
            url = api_base() + str(rec["uri"]).replace(".json", ".mp3")
        price = c.get("price")
        return Artifacts(recording_url=url, duration_s=int(c.get("duration") or 0),
                         cost_usd=abs(float(price)) if price not in (None, "") else None)

    async def recording(self, url: str) -> bytes:
        """A call's recording, fetched with the account's keys: only from Twilio's own address."""
        import httpx

        sid, token = keys()
        if not url.startswith(api_base() + "/") or not (sid and token):
            raise VendorError("That recording is not Twilio's.")
        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                r = await client.get(url, auth=(sid, token))
        except httpx.HTTPError as exc:
            raise VendorError(f"Twilio could not be reached ({type(exc).__name__}).") from None
        if r.status_code >= 400:
            raise VendorError(f"Twilio answered {r.status_code} for the recording.")
        return r.content[: 40 * 1024 * 1024]

    # --- webhooks --------------------------------------------------------------------------
    def verify(self, hook: Hook) -> None:
        _, token = keys()
        got = hook.headers.get("x-twilio-signature") or hook.headers.get("X-Twilio-Signature") or ""
        if not token or not got:
            raise BadSignature("unsigned")
        if not hmac.compare_digest(signature(token, hook.url, hook.params), got):
            raise BadSignature("the signature did not check")

    async def handle_inbound(self, hook: Hook) -> Reply:
        self.verify(hook)
        p = hook.params
        to, frm = record.clean_number(p.get("To")), record.clean_number(p.get("From"))
        org = await asyncio.to_thread(record.org_of_number, to) or record.default_org()
        setup = await asyncio.to_thread(record.setup, org)
        user = await asyncio.to_thread(record.owner_of, org)
        caller = await asyncio.to_thread(brain.identify, org, frm)
        caller["number"] = frm
        lab = (record.clean_number((setup.lab or {}).get("test_number")) == frm) and bool(frm)
        row = await asyncio.to_thread(lambda: record.open_call(
            org_id=org, user_id=user, vendor=self.id, vendor_ref=str(p.get("CallSid") or ""),
            direction="inbound", from_number=frm, to_number=to, caller=caller, lab=lab,
            scenario=(setup.lab or {}).get("scenario", "") if lab else ""))
        base = hook.url.split("/hooks/", 1)[0]
        if not setup.answering:
            await asyncio.to_thread(record.change, row.call_id, answered_at=time.time(), outcome="plain")
            await asyncio.to_thread(record.add_line, row.call_id, "rouh", PLAIN)
            return Reply(_xml(f"<Say>{_text(PLAIN)}</Say><Hangup/>"))
        s = await brain.start(org_id=org, user_id=user, call_id=row.call_id, caller=caller, lab=lab)
        hello = await asyncio.to_thread(brain.greeting, org, caller, s.owner_name)
        token = await asyncio.to_thread(record.socket_token, org, row.call_id)
        ws = f"{ws_base(base)}/phone/brain/ws/{row.call_id}?k={token}"
        end = f"{base}{END_HOOK}?call={row.call_id}"
        relay = (f"<ConversationRelay url={quoteattr(ws)} welcomeGreeting={quoteattr(hello)} "
                 'welcomeGreetingInterruptible="any" interruptible="any" dtmfDetection="true" language="en-US">'
                 f'<Parameter name="call" value={quoteattr(row.call_id)}/></ConversationRelay>')
        return Reply(_xml(f"<Connect action={quoteattr(end)}>{relay}</Connect>"))

    async def relay_ended(self, hook: Hook) -> Reply:
        """ConversationRelay's session is over: hand the call over if Rouh asked to, else hang up."""
        self.verify(hook)
        data = {}
        with _quiet():
            data = json.loads(hook.params.get("HandoffData") or "{}")
        to = record.clean_number(data.get("transfer"))
        if to:
            whisper = str(data.get("whisper") or "")[:400]
            say = f'<Say>{_text("Putting you through now.")}</Say>'
            number = f"<Number>{to}</Number>"
            if whisper:
                q = urllib.parse.urlencode({"say": whisper})
                base = hook.url.split("/hooks/", 1)[0]
                number = f"<Number url={quoteattr(base + '/hooks/phone/twilio/whisper?' + q)}>{to}</Number>"
            return Reply(_xml(say + f"<Dial>{number}</Dial>"))
        return Reply(_xml("<Hangup/>"))

    async def on_call_event(self, hook: Hook) -> Event:
        self.verify(hook)
        p = hook.params
        price = p.get("CallPrice") or p.get("Price")
        return Event(vendor_ref=str(p.get("CallSid") or ""),
                     event=STATUS.get(str(p.get("CallStatus") or ""), RINGING),
                     duration_s=int(p.get("CallDuration") or p.get("Duration") or 0),
                     cost_usd=abs(float(price)) if price not in (None, "") else None,
                     recording_url=str(p.get("RecordingUrl") or ""),
                     error=str(p.get("ErrorCode") or ""))


def _text(s: str) -> str:
    from xml.sax.saxutils import escape

    return escape(str(s or ""))


class _quiet:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return exc[0] is not None and issubclass(exc[0], Exception)


# --- the socket: ConversationRelay's protocol, translated to the brain -----------------------

#: How long the caller may be silent after Rouh has finished speaking before it asks once, then ends.
SILENT_S = 10.0
WORDS_PER_S = 2.6


def speech_s(text: str) -> float:
    """About how long Twilio takes to say this."""
    return min(20.0, 0.6 + len((text or "").split()) / WORDS_PER_S)


def _consumer_base():
    from channels.generic.websocket import AsyncWebsocketConsumer

    return AsyncWebsocketConsumer


class RelaySocket(_consumer_base()):
    """One call's ConversationRelay socket (`/phone/brain/ws/<call id>?k=<token>`)."""

    async def connect(self):
        self.call_id = str(self.scope["url_route"]["kwargs"].get("call_id") or "")
        q = urllib.parse.parse_qs((self.scope.get("query_string") or b"").decode())
        token = (q.get("k") or [""])[0]
        row = await asyncio.to_thread(record.call, self.call_id)
        ok = row is not None and not row.ended_at and await asyncio.to_thread(
            record.socket_token_ok, row.org_id, self.call_id, token)
        if not ok:
            log.info("a phone socket for %s was refused", self.call_id[:24])
            await self.close(code=4403)
            return
        self.task = None
        self.silence = None
        self.prompted = False
        self.ending = False
        await self.accept()

    async def disconnect(self, code):
        for t in (getattr(self, "task", None), getattr(self, "silence", None)):
            if t is not None and not t.done():
                t.cancel()
        if getattr(self, "call_id", ""):
            await brain.finish(self.call_id)

    async def _send(self, msg: dict) -> None:
        await self.send(text_data=json.dumps(msg))

    async def receive(self, text_data=None, bytes_data=None):
        try:
            msg = json.loads(text_data or "{}")
        except ValueError:
            return
        kind = msg.get("type")
        if kind == "setup":
            await self._setup(msg)
        elif kind == "prompt" and msg.get("last", True) and not self.ending:
            self.prompted = False
            self._stop_silence()
            self._cancel()
            self.task = asyncio.ensure_future(self._answer(str(msg.get("voicePrompt") or "")))
        elif kind == "interrupt":
            self._cancel()
            await brain.interrupted(self.call_id, str(msg.get("utteranceUntilInterrupt") or ""))
        elif kind == "dtmf":
            await asyncio.to_thread(record.add_action, self.call_id, "dtmf", digit=str(msg.get("digit") or "")[:4])
        elif kind == "error":
            await asyncio.to_thread(record.add_error, self.call_id, f"twilio: {str(msg.get('description') or '')[:200]}")

    async def _setup(self, msg: dict) -> None:
        s = await brain.session(self.call_id)
        row = await asyncio.to_thread(record.call, self.call_id)
        if s is None or row is None:
            await self._send({"type": "end"})
            return
        fields = {"answered_at": time.time()}
        if not row.vendor_ref and msg.get("callSid"):
            fields["vendor_ref"] = str(msg["callSid"])
        await asyncio.to_thread(record.change, self.call_id, **fields)
        hello = await asyncio.to_thread(brain.greeting, s.org_id, s.caller, s.owner_name)
        await asyncio.to_thread(brain.said_first, s, hello)
        self._wait_silence(speech_s(hello))

    def _cancel(self) -> None:
        if self.task is not None and not self.task.done():
            self.task.cancel()

    async def _answer(self, said: str) -> None:
        spoken: list[str] = []

        async def send(text: str, last: bool) -> None:
            if text:
                spoken.append(text)
            await self._send({"type": "text", "token": text, "last": bool(last)})

        try:
            got = await brain.reply(self.call_id, said, send)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("phone call %s: a reply failed", self.call_id[:24])
            await send(brain.FALLBACK, True)
            got = {"end": False, "fallback": True}
        took = speech_s("".join(spoken))
        if got.get("end"):
            await self._end_after(took)
        else:
            self._wait_silence(took)

    async def _end_after(self, seconds: float) -> None:
        self.ending = True
        await asyncio.sleep(seconds)
        await self._send({"type": "end", "handoffData": json.dumps({"reason": "done"})})

    def _stop_silence(self) -> None:
        if self.silence is not None and not self.silence.done():
            self.silence.cancel()
        self.silence = None

    def _wait_silence(self, speaking_s: float) -> None:
        self._stop_silence()
        self.silence = asyncio.ensure_future(self._silent(speaking_s + SILENT_S))

    async def _silent(self, wait: float) -> None:
        await asyncio.sleep(wait)
        if self.ending:
            return
        if not self.prompted:
            self.prompted = True
            await asyncio.to_thread(record.add_line, self.call_id, "rouh", brain.SILENCE_PROMPT)
            await asyncio.to_thread(record.add_action, self.call_id, "silence", said="prompted")
            await self._send({"type": "text", "token": brain.SILENCE_PROMPT, "last": True})
            self._wait_silence(speech_s(brain.SILENCE_PROMPT))
            return
        bye = "I'll let you go. Goodbye."
        await asyncio.to_thread(record.add_line, self.call_id, "rouh", bye)
        await asyncio.to_thread(record.add_action, self.call_id, "silence", said="ended")
        await self._send({"type": "text", "token": bye, "last": True})
        await self._end_after(speech_s(bye))
