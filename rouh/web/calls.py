"""Rouh Phone's addresses (`rouh/calls/`).

The Phone page, at /anatomy/connections/calls (`callspage.js`):

    GET  /api/settings/calls               the whole page: setup, vendors, routing, calls, lab, milestones
    GET  /api/settings/calls/call?id=      one call with its transcript
    GET  /api/settings/calls/recording?id= its recording, fetched from the vendor with the keys
    POST /api/settings/calls/setup         an administrator changes the setup
    POST /api/settings/calls/check         every built vendor's health, now, with the numbers in its account
    POST /api/settings/calls/number        {vendor, ref}: wire a number already in the account to Rouh
    POST /api/settings/calls/lab           {scenario}: place one lab call now

The vendors' own, open in the gate because each checks the vendor's signature first and drops an
unsigned request before it reads anything (spec, "Adapter rules"):

    POST /hooks/phone/twilio/voice         a call to Rouh's number: TwiML back
    POST /hooks/phone/twilio/status        a call's status changed
    POST /hooks/phone/twilio/relay-end     ConversationRelay's session ended: hand over, or hang up
    POST /hooks/phone/twilio/whisper       what the person a call is handed to hears first

And the call brain's OpenAI-compatible endpoint, for the vendors that ask that way (ElevenLabs, Vapi,
Telnyx), with the brain's secret as its Bearer token:

    POST /phone/brain/v1/chat/completions

The socket ConversationRelay opens is in `rouh/project/asgi.py` (`adapters.twilio_relay.RelaySocket`).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import time

from django.http import HttpRequest, HttpResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt

from .clock import _signed_in, their_clock
from .common import answer, body_of, only, public_base, refuse
from .google import Meter

log = logging.getLogger("rouh.web.phone")
NO_STORE = {"Cache-Control": "no-store"}
meter = Meter(20, 60.0)
hooks_meter = Meter(240, 60.0)


async def _me(request):
    return await asyncio.to_thread(_signed_in, request)


async def _page(request, me) -> dict:
    from rouh.calls import page

    return await asyncio.to_thread(page.public, me, public_base(request))


@only("GET")
@their_clock
async def settings_page(request: HttpRequest):
    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    return answer(await _page(request, me), headers=NO_STORE)


@only("GET")
async def call(request: HttpRequest):
    from rouh.calls import page

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    try:
        got = await asyncio.to_thread(page.call_detail, me, str(request.GET.get("id") or ""))
    except page.Refused as exc:
        return refuse(str(exc), 404)
    return answer(got, headers=NO_STORE)


@only("GET")
async def recording(request: HttpRequest):
    """One call's recording, played on the page: fetched from the vendor with its keys, never linked to it."""
    from rouh.calls import contract, record
    from rouh.calls.adapters import adapter

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    row = await asyncio.to_thread(record.call, str(request.GET.get("id") or ""))
    if row is None or row.org_id != str(me.org_id) or not row.recording_url:
        return refuse("There is no recording of that call.", 404)
    a = adapter(row.vendor)
    try:
        body = await a.recording(row.recording_url)
    except (contract.VendorError, contract.NotSupported, AttributeError) as exc:
        return refuse(str(exc) or "The recording could not be fetched.", 502)
    return HttpResponse(body, content_type="audio/mpeg", headers={"Cache-Control": "private, max-age=3600"})


async def _do(request, work):
    from rouh.calls import contract, page

    me = await _me(request)
    if me is None:
        return refuse("Sign in first.", 401)
    body = body_of(request)
    try:
        said = await work(me, body)
    except (page.Refused, ValueError) as exc:
        return refuse(str(exc), 400, **(await _page(request, me)))
    except (contract.NotSetUp, contract.VendorError, contract.NotSupported) as exc:
        return refuse(str(exc), 409, **(await _page(request, me)))
    except Exception:  # noqa: BLE001
        log.exception("a phone setting change failed")
        return refuse("That could not be done. Try again.", 500, **(await _page(request, me)))
    return answer({"ok": True, "said": said, **(await _page(request, me))}, headers=NO_STORE)


@only("POST")
@their_clock
async def save(request: HttpRequest):
    from rouh.calls import page

    async def go(me, body):
        return await asyncio.to_thread(page.save, me, body)
    return await _do(request, go)


@only("POST")
@their_clock
async def check(request: HttpRequest):
    from rouh.calls import page, record
    from rouh.calls.adapters import ADAPTERS

    async def go(me, body):
        if meter.too_many("check:" + str(me.user_id)):
            raise page.Refused("That is too many checks. Wait a minute.")
        row = await asyncio.to_thread(record.setup, me.org_id)
        health = dict(row.health or {})
        said, numbers = [], []
        for vid, cls in ADAPTERS.items():
            a = cls()
            if not a.configured():
                said.append(f"{a.name}: its keys are not on the Keys page yet.")
                health.pop(vid, None)
                continue
            h = await a.health()
            health[vid] = {"ok": h.ok, "said": h.said, "at": time.time()}
            said.append(f"{a.name}: {h.said}")
            numbers += [dict(n, vendor=vid) for n in h.numbers]
        row.health = health
        lab_ = dict(row.lab or {})
        lab_["numbers"] = numbers[:50]
        row.lab = lab_
        await asyncio.to_thread(row.save, update_fields=["health", "lab"])
        return " ".join(said)
    return await _do(request, go)


@only("POST")
@their_clock
async def number(request: HttpRequest):
    from rouh.calls import page, record
    from rouh.calls.adapters import adapter

    async def go(me, body):
        if not me.is_admin:
            raise page.Refused("Only an administrator of this Rouh wires its number.")
        a = adapter(str(body.get("vendor") or "twilio"))
        if a is None:
            raise page.Refused("That vendor is not built yet.")
        got = await a.provision_number("US", ref=str(body.get("ref") or ""), base=public_base(request))
        row = await asyncio.to_thread(record.setup, me.org_id)
        row.number, row.number_vendor, row.number_ref = record.clean_number(got["number"]), a.id, got["ref"]
        await asyncio.to_thread(row.save, update_fields=["number", "number_vendor", "number_ref"])
        return (f"{row.number} now rings Rouh. It answers with the plain answering line until "
                "Rouh answers calls is turned on.")
    return await _do(request, go)


@only("POST")
@their_clock
async def lab_call(request: HttpRequest):
    from rouh.calls import lab, page

    async def go(me, body):
        if not me.is_admin:
            raise page.Refused("Only an administrator of this Rouh runs the lab.")
        if meter.too_many("lab:" + str(me.user_id)):
            raise page.Refused("That is too many lab calls. Wait a minute.")
        got = await lab.run(str(me.org_id), str(body.get("scenario") or "plain"), public_base(request))
        return f"The lab is calling Rouh's number now ({lab.SCENARIOS[got['scenario']]['name']}). Its result shows here when the call ends."
    return await _do(request, go)


# --- the vendors' webhooks --------------------------------------------------------------------

def _hook(request: HttpRequest):
    """The webhook as an adapter reads it, with the address the vendor signed: Rouh's public one."""
    from rouh.config import config
    from rouh.calls.contract import Hook

    base = (config.public_url or "").rstrip("/") or request.build_absolute_uri("/").rstrip("/")
    params = {k: request.POST.get(k) for k in request.POST} if request.method == "POST" else {}
    return Hook(url=base + request.get_full_path(), params=params,
                headers={k.lower(): v for k, v in request.headers.items()}, body=request.body)


def _xml(reply) -> HttpResponse:
    return HttpResponse(reply.body, status=reply.status, content_type=reply.content_type)


async def _twilio(request, work):
    from rouh.calls.adapters import adapter
    from rouh.calls.contract import BadSignature

    if hooks_meter.too_many("twilio"):
        return HttpResponse(status=429)
    a = adapter("twilio")
    try:
        return await work(a, _hook(request))
    except BadSignature as exc:
        log.info("a Twilio webhook was dropped: %s", exc)
        return HttpResponse(status=403)


@csrf_exempt
@only("POST")
async def twilio_voice(request: HttpRequest):
    async def go(a, hook):
        return _xml(await a.handle_inbound(hook))
    return await _twilio(request, go)


@csrf_exempt
@only("POST")
async def twilio_relay_end(request: HttpRequest):
    async def go(a, hook):
        return _xml(await a.relay_ended(hook))
    return await _twilio(request, go)


@csrf_exempt
@only("POST")
async def twilio_whisper(request: HttpRequest):
    from xml.sax.saxutils import escape

    async def go(a, hook):
        a.verify(hook)
        say = escape(str(request.GET.get("say") or "")[:400])
        return HttpResponse(f'<?xml version="1.0" encoding="UTF-8"?><Response><Say>{say}</Say></Response>',
                            content_type="text/xml")
    return await _twilio(request, go)


@csrf_exempt
@only("POST")
async def twilio_status(request: HttpRequest):
    from rouh.calls import brain, record
    from rouh.calls.contract import ANSWERED, ENDED, FAILED

    async def go(a, hook):
        ev = await a.on_call_event(hook)
        if request.GET.get("lab"):
            if ev.event in (ENDED, FAILED):
                asyncio.ensure_future(_lab_leg_done(a, ev))
            return HttpResponse(status=204)
        row = await asyncio.to_thread(record.call_by_ref, a.id, ev.vendor_ref)
        if row is None:
            return HttpResponse(status=204)
        if ev.error:
            await asyncio.to_thread(record.add_error, row.call_id, f"twilio {ev.error}")
        if ev.event == ANSWERED and not row.answered_at:
            await asyncio.to_thread(record.change, row.call_id, answered_at=time.time())
        if ev.event in (ENDED, FAILED):
            fields = {}
            if ev.cost_usd is not None:
                fields["cost_usd"] = ev.cost_usd
            if fields:
                await asyncio.to_thread(record.change, row.call_id, **fields)
            await brain.finish(row.call_id, outcome="failed" if ev.event == FAILED else "",
                               duration_s=ev.duration_s)
        return HttpResponse(status=204)
    return await _twilio(request, go)


async def _lab_leg_done(a, ev) -> None:
    """The lab's own call ended: its recording and cost go on the call it made to Rouh's number."""
    from rouh.models import PhoneCall
    from rouh.calls import record

    await asyncio.sleep(5)
    try:
        art = await a.fetch_artifacts(ev.vendor_ref)
    except Exception:  # noqa: BLE001
        log.warning("the lab call's recording could not be fetched", exc_info=True)
        return

    def put():
        row = (PhoneCall.objects.filter(vendor=a.id, lab=True, recording_url="")
               .order_by("-started_at").first())
        if row is not None and time.time() - row.started_at < 3600:
            record.change(row.call_id, recording_url=art.recording_url,
                          cost_usd=row.cost_usd + float(art.cost_usd or 0))
    await asyncio.to_thread(put)


# --- the brain's OpenAI-compatible endpoint ---------------------------------------------------

def _chunk(cid: str, text: str = "", finish: str | None = None) -> bytes:
    body = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": "rouh-phone",
            "choices": [{"index": 0, "delta": ({"content": text} if text else {}), "finish_reason": finish}]}
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n".encode()


def _call_id_of(request, body: dict) -> str:
    extra = body.get("elevenlabs_extra_body") or body.get("metadata") or {}
    for v in (request.headers.get("X-Rouh-Call"), (extra or {}).get("call_id") if isinstance(extra, dict) else "",
              body.get("user")):
        if isinstance(v, str) and v.startswith("pc_"):
            return v
    return ""


@csrf_exempt
@only("POST")
async def brain_completions(request: HttpRequest):
    """One turn of a call, asked the OpenAI way: the caller's last words in, Rouh's words streamed out."""
    from rouh.calls import brain, record

    org = record.default_org()
    secret = await asyncio.to_thread(record.brain_secret, org)
    got = (request.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
    if not got or not hmac.compare_digest(got, secret):
        return refuse("Not this Rouh's phone brain secret.", 401)
    if hooks_meter.too_many("brain"):
        return refuse("Too many requests.", 429)
    body = body_of(request)
    msgs = [m for m in body.get("messages") or [] if isinstance(m, dict)]
    said = ""
    for m in reversed(msgs):
        if m.get("role") == "user":
            c = m.get("content")
            said = c if isinstance(c, str) else " ".join(p.get("text", "") for p in c or [] if isinstance(p, dict))
            break
    call_id = _call_id_of(request, body)
    if not call_id or await brain.session(call_id) is None:
        extra = body.get("elevenlabs_extra_body") or {}
        frm = record.clean_number((extra or {}).get("caller") if isinstance(extra, dict) else "")
        user = await asyncio.to_thread(record.owner_of, org)
        caller = await asyncio.to_thread(brain.identify, org, frm)
        caller["number"] = frm
        vendor = str(request.headers.get("X-Rouh-Vendor") or "openai-compatible")[:40]
        row = await asyncio.to_thread(lambda: record.open_call(
            org_id=org, user_id=user, vendor=vendor, vendor_ref=str(body.get("user") or "")[:80],
            direction="inbound", from_number=frm, to_number="", caller=caller))
        call_id = row.call_id
        await asyncio.to_thread(record.change, call_id, answered_at=time.time())
        await brain.start(org_id=org, user_id=user, call_id=call_id, caller=caller)
    cid = "chatcmpl-" + call_id
    queue: asyncio.Queue = asyncio.Queue()

    async def send(text: str, last: bool) -> None:
        if text:
            queue.put_nowait(text)

    async def run():
        try:
            got = await brain.reply(call_id, said, send)
            queue.put_nowait(("done", got))
        except Exception:  # noqa: BLE001
            log.exception("phone brain turn failed")
            queue.put_nowait(brain.FALLBACK)
            queue.put_nowait(("done", {"end": False}))

    task = asyncio.ensure_future(run())
    if not body.get("stream"):
        parts = []
        while True:
            item = await queue.get()
            if isinstance(item, tuple):
                break
            parts.append(item)
        await task
        return answer({"id": cid, "object": "chat.completion", "created": int(time.time()), "model": "rouh-phone",
                       "choices": [{"index": 0, "message": {"role": "assistant", "content": "".join(parts)},
                                    "finish_reason": "stop"}]}, headers={"X-Rouh-Call": call_id})

    async def stream():
        while True:
            item = await queue.get()
            if isinstance(item, tuple):
                yield _chunk(cid, finish="stop")
                yield b"data: [DONE]\n\n"
                break
            yield _chunk(cid, item)
        await task

    resp = StreamingHttpResponse(stream(), content_type="text/event-stream")
    resp["Cache-Control"] = "no-cache"
    resp["X-Rouh-Call"] = call_id
    return resp
