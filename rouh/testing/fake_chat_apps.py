"""A stand-in for Discord, Signal (signal-cli-rest-api), Meta's WhatsApp Cloud API and a Mac's BlueBubbles server.

The same idea as `fake_telegram.py` and `fake_slack.py`: a real HTTP server in front of the real clients
(`rouh/discord_chat.py`, `rouh/signal_chat.py`, `rouh/whatsapp_chat.py`), so what a check proves is what
went over the wire. Point a world at it with ``ROUH_TEST_DISCORD_API=http://127.0.0.1:<port>/discord`` and
``ROUH_TEST_WHATSAPP_API=http://127.0.0.1:<port>/graph``, and type ``http://127.0.0.1:<port>/signal`` as
signal-cli's address on the Signal page.

**Discord** (``/discord``): ``GET /users/@me`` for `DISCORD_TOKEN` only (any other token is 401), opening a
direct message (``POST /users/@me/channels``; a user id ending in 0 has no server in common with the bot,
and answers Discord's 50007), reading one (``GET /channels/<id>/messages?after=``) and writing in it.

**Signal** (``/signal``): ``/v1/about`` in native mode, ``/v1/accounts``, registering a number (a number
ending in 9 asks for a captcha first, as Signal does; the code is always `SIGNAL_CODE`), ``/v1/receive``,
``/v2/send`` and typing.

**WhatsApp** (``/graph``): the phone number `WA_PHONE_ID`, read with `WA_TOKEN` only, and sending messages.

**iMessage** (``/bluebubbles``, typed as the BlueBubbles server's address on the iMessage page): a BlueBubbles
server signed in as `BB_ACCOUNT`, with `BB_PASSWORD` (anything else is 401) and its Private API on; ping, server
info, a message by its guid, the query for newer ones, sending (``message/text`` and ``chat/new``), typing,
read, unsend, and webhooks (listed, added, deleted).

Knobs, each a POST with JSON:

- ``/_discord/say {"from", "text", "name"?}``: somebody writes to the bot in their direct message.
- ``/_signal/say {"from", "to", "text", "name"?, "group"?}``: somebody writes to Rouh's Signal number.
- ``/_whatsapp/say {"from", "text", "name"?, "rouh"}``: somebody writes to Rouh's WhatsApp number, and the
  stand-in posts Meta's webhook to ``<rouh>/hooks/whatsapp``, signed with `WA_APP_SECRET` (``"secret"``
  signs it with another); answers what Rouh answered.
- ``/_whatsapp/verify {"rouh", "token"}``: Meta's GET check of the webhook address.
- ``/_imessage/say {"from", "text", "group"?}``: somebody writes to Rouh's Apple ID; the message is kept for
  the query and posted, as BlueBubbles does, to every webhook added. Answers its guid.
- ``/_imessage/private {"on"}``: BlueBubbles' Private API on or off.

And ``GET /_sent``: everything sent by any of them, oldest first, as ``{"app", "to", "text"}`` (iMessage's
with its ``guid``, and ``"unsent": true`` once unsent).
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import itertools
import json
import time

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

DISCORD_TOKEN = "MTIzNDU2Nzg5MDEyMzQ1Njc4.GabCde.fake-discord-bot-token-for-tests-only"
DISCORD_BOT = {"id": "1234567890123456780", "username": "rouh_test_bot", "bot": True}
SIGNAL_CODE = "123456"
WA_TOKEN = "EAAGfakewhatsapptokenfortestsonly0123456789"
WA_PHONE_ID = "106540352242922"
WA_NUMBER = "+1 555-010-0199"
WA_APP_SECRET = "0123456789abcdef0123456789abcdef"

app = FastAPI()
SENT: list[dict] = []
_ids = itertools.count(1_300_000_000_000_000_000)
# Discord: channel id -> person; person -> channel; channel -> messages
DM_OF: dict[str, str] = {}
MESSAGES: dict[str, list[dict]] = {}
# Signal: registered numbers, pending codes, queued envelopes per number
SIG_ACCOUNTS: list[str] = []
SIG_PENDING: dict[str, str] = {}
SIG_QUEUE: dict[str, list[dict]] = {}


def _bot_ok(request: Request) -> bool:
    return request.headers.get("authorization", "") == "Bot " + DISCORD_TOKEN


def _no(status: int, message: str, code: int = 0):
    return JSONResponse({"message": message, "code": code}, status_code=status)


# --- Discord ---------------------------------------------------------------------------------

@app.get("/discord/users/@me")
async def d_me(request: Request):
    if not _bot_ok(request):
        return _no(401, "401: Unauthorized")
    return DISCORD_BOT


def _dm(person: str) -> str:
    for ch, who in DM_OF.items():
        if who == person:
            return ch
    ch = str(next(_ids))
    DM_OF[ch] = person
    MESSAGES[ch] = []
    return ch


@app.post("/discord/users/@me/channels")
async def d_open(request: Request):
    if not _bot_ok(request):
        return _no(401, "401: Unauthorized")
    body = await request.json()
    person = str(body.get("recipient_id") or "")
    return {"id": _dm(person), "type": 1, "recipients": [{"id": person}]}


@app.get("/discord/channels/{channel}/messages")
async def d_read(channel: str, request: Request, after: str = "", limit: int = 50):
    if not _bot_ok(request):
        return _no(401, "401: Unauthorized")
    if channel not in MESSAGES:
        return _no(404, "Unknown Channel", 10003)
    got = MESSAGES[channel]
    if after:
        got = [m for m in got if int(m["id"]) > int(after)]
        got = got[:limit]
    else:
        got = got[-limit:]
    return list(reversed(got))                         # newest first, as Discord gives them


@app.post("/discord/channels/{channel}/messages")
async def d_write(channel: str, request: Request):
    if not _bot_ok(request):
        return _no(401, "401: Unauthorized")
    if channel not in MESSAGES:
        return _no(404, "Unknown Channel", 10003)
    person = DM_OF[channel]
    if person.endswith("0"):
        return _no(403, "Cannot send messages to this user", 50007)
    body = await request.json()
    text = str(body.get("content") or "")
    if len(text) > 2000:
        return _no(400, "Invalid Form Body", 50035)
    m = {"id": str(next(_ids)), "type": 0, "content": text, "author": DISCORD_BOT, "channel_id": channel}
    MESSAGES[channel].append(m)
    SENT.append({"app": "discord", "to": person, "text": text})
    return m


@app.post("/discord/channels/{channel}/typing")
async def d_typing(channel: str):
    return Response(status_code=204)


@app.post("/_discord/say")
async def d_say(request: Request):
    body = await request.json()
    person = str(body["from"])
    ch = _dm(person)
    m = {"id": str(next(_ids)), "type": 0, "content": str(body.get("text") or ""), "channel_id": ch,
         "author": {"id": person, "username": str(body.get("name") or "someone"), "bot": False},
         "attachments": []}
    MESSAGES[ch].append(m)
    return {"ok": True, "channel": ch, "id": m["id"]}


# --- Signal ----------------------------------------------------------------------------------

@app.get("/signal/v1/about")
async def s_about():
    return {"versions": ["v1", "v2"], "build": 2, "mode": "native", "version": "0.90"}


@app.get("/signal/v1/accounts")
async def s_accounts():
    return SIG_ACCOUNTS


@app.post("/signal/v1/register/{number}")
async def s_register(number: str, request: Request):
    body = await request.json() if (await request.body()) else {}
    if number.endswith("9") and not body.get("captcha"):
        return JSONResponse({"error": "Captcha required for verification, use --captcha CAPTCHA"},
                            status_code=400)
    SIG_PENDING[number] = SIGNAL_CODE
    return Response(status_code=201)


@app.post("/signal/v1/register/{number}/verify/{code}")
async def s_verify(number: str, code: str):
    if SIG_PENDING.get(number) != code:
        return JSONResponse({"error": "Verify error: StatusCode: 403"}, status_code=400)
    SIG_PENDING.pop(number, None)
    if number not in SIG_ACCOUNTS:
        SIG_ACCOUNTS.append(number)
    return Response(status_code=201)


@app.get("/signal/v1/receive/{number}")
async def s_receive(number: str):
    if number not in SIG_ACCOUNTS:
        return JSONResponse({"error": "User " + number + " is not registered."}, status_code=400)
    got, SIG_QUEUE[number] = SIG_QUEUE.get(number, []), []
    return got


@app.post("/signal/v2/send")
async def s_send(request: Request):
    body = await request.json()
    if str(body.get("number")) not in SIG_ACCOUNTS:
        return JSONResponse({"error": "User is not registered."}, status_code=400)
    for to in body.get("recipients") or []:
        SENT.append({"app": "signal", "to": str(to), "text": str(body.get("message") or "")})
    return JSONResponse({"timestamp": str(int(time.time() * 1000))}, status_code=201)


@app.put("/signal/v1/typing-indicator/{number}")
async def s_typing(number: str):
    return Response(status_code=204)


@app.post("/_signal/say")
async def s_say(request: Request):
    body = await request.json()
    stamp = int(time.time() * 1000)
    data = {"timestamp": stamp, "message": str(body.get("text") or "")}
    if body.get("group"):
        data["groupInfo"] = {"groupId": "g1"}
    env = {"envelope": {"source": body["from"], "sourceNumber": body["from"], "sourceName": body.get("name") or "",
                        "timestamp": stamp, "dataMessage": data}, "account": body["to"]}
    SIG_QUEUE.setdefault(str(body["to"]), []).append(env)
    return {"ok": True}


# --- WhatsApp --------------------------------------------------------------------------------

def _wa_ok(request: Request) -> bool:
    return request.headers.get("authorization", "") == "Bearer " + WA_TOKEN


@app.get("/graph/{phone_id}")
async def w_number(phone_id: str, request: Request):
    if not _wa_ok(request):
        return JSONResponse({"error": {"message": "Invalid OAuth access token.", "code": 190}}, status_code=401)
    if phone_id != WA_PHONE_ID:
        return JSONResponse({"error": {"message": "Unsupported get request.", "code": 100}}, status_code=400)
    return {"display_phone_number": WA_NUMBER, "verified_name": "Rouh Test", "id": WA_PHONE_ID}


@app.post("/graph/{phone_id}/messages")
async def w_send(phone_id: str, request: Request):
    if not _wa_ok(request) or phone_id != WA_PHONE_ID:
        return JSONResponse({"error": {"message": "Invalid OAuth access token.", "code": 190}}, status_code=401)
    body = await request.json()
    if body.get("status") == "read":
        return {"success": True}
    text = str((body.get("text") or {}).get("body") or "")
    SENT.append({"app": "whatsapp", "to": "+" + str(body.get("to") or ""), "text": text})
    return {"messaging_product": "whatsapp", "contacts": [{"wa_id": body.get("to")}],
            "messages": [{"id": f"wamid.{next(_ids)}"}]}


@app.post("/_whatsapp/say")
async def w_say(request: Request):
    body = await request.json()
    sender = str(body["from"]).lstrip("+")
    payload = {"object": "whatsapp_business_account", "entry": [{"id": "WABA1", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": WA_NUMBER, "phone_number_id": WA_PHONE_ID},
        "contacts": [{"profile": {"name": body.get("name") or ""}, "wa_id": sender}],
        "messages": [{"from": sender, "id": f"wamid.in.{next(_ids)}", "timestamp": str(int(time.time())),
                      "type": "text", "text": {"body": str(body.get("text") or "")}}]}}]}]}
    raw = json.dumps(payload).encode()
    secret = str(body.get("secret") or WA_APP_SECRET)
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(str(body["rouh"]).rstrip("/") + "/hooks/whatsapp", content=raw,
                              headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig})
    return {"status": r.status_code}


@app.post("/_whatsapp/verify")
async def w_verify(request: Request):
    body = await request.json()
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(str(body["rouh"]).rstrip("/") + "/hooks/whatsapp",
                             params={"hub.mode": "subscribe", "hub.verify_token": body.get("token") or "",
                                     "hub.challenge": "challenge-1158"})
    return {"status": r.status_code, "text": r.text}


# --- iMessage, through BlueBubbles ------------------------------------------------------------

BB_PASSWORD = "bb-test-password-123"
BB_ACCOUNT = "rouh.test@icloud.example"
BB = {"private": True}
BB_MESSAGES: list[dict] = []
BB_HOOKS: list[dict] = []
_bb_ids = itertools.count(1)


def _bb_ok(request: Request) -> bool:
    return request.query_params.get("password") == BB_PASSWORD


def _bb(data, status: int = 200):
    if status >= 400:
        return JSONResponse({"status": status, "message": "Error", "error": {"type": "Error", "message": data}},
                            status_code=status)
    return JSONResponse({"status": status, "message": "Success", "data": data}, status_code=status)


def _bb_sent(chat: str, text: str) -> dict:
    guid = f"BB-SENT-{next(_bb_ids):05d}"
    SENT.append({"app": "imessage", "to": chat.split(";")[-1], "chat": chat, "text": text, "guid": guid})
    m = {"guid": guid, "text": text, "isFromMe": True, "dateCreated": int(time.time() * 1000),
         "handle": None, "chats": [{"guid": chat, "style": 45}], "attachments": []}
    BB_MESSAGES.append(m)
    return m


@app.get("/bluebubbles/api/v1/ping")
async def bb_ping(request: Request):
    return _bb("pong") if _bb_ok(request) else _bb("Unauthorized", 401)


@app.get("/bluebubbles/api/v1/server/info")
async def bb_info(request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    return _bb({"computer_id": "fake-mac", "os_version": "15.1", "server_version": "1.9.12",
                "private_api": BB["private"], "helper_connected": BB["private"], "proxy_service": "Cloudflare",
                "detected_icloud": BB_ACCOUNT, "detected_imessage": BB_ACCOUNT})


@app.get("/bluebubbles/api/v1/message/{guid}")
async def bb_message(guid: str, request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    m = next((x for x in BB_MESSAGES if x["guid"] == guid), None)
    return _bb(m) if m is not None else _bb("Message does not exist!", 404)


@app.post("/bluebubbles/api/v1/message/query")
async def bb_query(request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    body = await request.json()
    after = int(body.get("after") or 0)
    got = [m for m in BB_MESSAGES if m["dateCreated"] > after]
    return _bb(got[: int(body.get("limit") or 100)])


@app.post("/bluebubbles/api/v1/message/text")
async def bb_text(request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    body = await request.json()
    if body.get("method") == "private-api" and not BB["private"]:
        return _bb("iMessage Private API Helper is not connected!", 500)
    return _bb(_bb_sent(str(body.get("chatGuid") or ""), str(body.get("message") or "")))


@app.post("/bluebubbles/api/v1/chat/new")
async def bb_new_chat(request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    body = await request.json()
    to = (body.get("addresses") or [""])[0]
    return _bb({"guid": f"iMessage;-;{to}", "messages": [_bb_sent(f"iMessage;-;{to}", str(body.get("message") or ""))]})


@app.post("/bluebubbles/api/v1/chat/{chat}/typing")
@app.delete("/bluebubbles/api/v1/chat/{chat}/typing")
@app.post("/bluebubbles/api/v1/chat/{chat}/read")
async def bb_typing(chat: str, request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    return _bb(None) if BB["private"] else _bb("iMessage Private API Helper is not connected!", 500)


@app.post("/bluebubbles/api/v1/message/{guid}/unsend")
async def bb_unsend(guid: str, request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    if not BB["private"]:
        return _bb("iMessage Private API Helper is not connected!", 500)
    for one in SENT:
        if one.get("guid") == guid:
            one["unsent"] = True
            return _bb({"guid": guid, "dateRetracted": int(time.time() * 1000)})
    return _bb("Message does not exist!", 404)


@app.get("/bluebubbles/api/v1/webhook")
async def bb_hooks(request: Request):
    return _bb(BB_HOOKS) if _bb_ok(request) else _bb("Unauthorized", 401)


@app.post("/bluebubbles/api/v1/webhook")
async def bb_add_hook(request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    body = await request.json()
    hook = {"id": len(BB_HOOKS) + 1, "url": str(body.get("url") or ""), "events": body.get("events") or []}
    BB_HOOKS.append(hook)
    return _bb(hook)


@app.delete("/bluebubbles/api/v1/webhook/{ident}")
async def bb_drop_hook(ident: int, request: Request):
    if not _bb_ok(request):
        return _bb("Unauthorized", 401)
    BB_HOOKS[:] = [h for h in BB_HOOKS if int(h["id"]) != int(ident)]
    return _bb(None)


@app.post("/_imessage/say")
async def bb_say(request: Request):
    body = await request.json()
    who = str(body["from"])
    chat = "iMessage;+;chat9988776655" if body.get("group") else f"iMessage;-;{who}"
    m = {"guid": f"BB-IN-{next(_bb_ids):05d}", "text": str(body.get("text") or ""), "isFromMe": False,
         "dateCreated": int(time.time() * 1000), "handle": {"address": who, "service": "iMessage"},
         "chats": [{"guid": chat, "style": 43 if body.get("group") else 45}], "attachments": [],
         "associatedMessageGuid": None, "associatedMessageType": None}
    BB_MESSAGES.append(m)
    posted = []
    async with httpx.AsyncClient(timeout=10.0) as client:
        for hook in BB_HOOKS:
            try:
                r = await client.post(hook["url"], json={"type": "new-message", "data": m})
                posted.append(r.status_code)
            except httpx.HTTPError as exc:
                posted.append(type(exc).__name__)
    return {"guid": m["guid"], "posted": posted}


@app.post("/_imessage/private")
async def bb_private(request: Request):
    BB["private"] = bool((await request.json()).get("on"))
    return {"private": BB["private"]}


@app.get("/_sent")
async def sent():
    return SENT


def main(argv=None) -> None:
    import uvicorn

    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8098)
    a = p.parse_args(argv)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
