"""The dream journal's page and its API (`rouh/dream_journal.py`).

    GET  /api/dream-journal/page             the journal's own document, drawn in a frame on Rouh's page at
                                             /dream-journal: none of Rouh's other scripts run in it
    GET  /api/dream-journal/state            its lock's public key and ways in, how pictures are drawn, what works here
    GET  /api/dream-journal/dreams?before=   a page of dreams: the open ones, and with the proof the locked ones too *
    GET  /api/dream-journal/dream?uid=       one dream (*)
    GET  /api/dream-journal/part?uid=&kind=&pic=  a dream's picture, wide or small; a locked one's is still sealed (*)
    GET  /api/dream-journal/drawn/<uid>/<kind>?pic=   an open dream's picture, as a picture
    GET  /api/dream-journal/pictures?uid=    every version of its picture: when, how and what was asked for (*)
    POST /api/dream-journal/pictures/choose  {"uid", "pic"}: put a version at its head (*)
    POST /api/dream-journal/pictures/delete  {"uid", "pic"}: delete a version for good (*)
    POST /api/dream-journal/write            {"uid", "dream", "rev"}: keep an open dream, new or changed
    POST /api/dream-journal/lock             {"uid"}: lock an open dream and all it has
    POST /api/dream-journal/bring            {"uid", "name", "body"}: a part of a locked one, on the way to being open *
    POST /api/dream-journal/unlock           {"uid", "dream", "rev"}: keep a locked one open, with all that was brought *
    POST /api/dream-journal/add              {"uid", "sealed", "day", "words"}: keep a locked dream; needs nothing opened.
                                             Its words are read once for its picture and kept nowhere
    POST /api/dream-journal/change           {"uid", "sealed", "rev"} *
    POST /api/dream-journal/delete           {"uid"} (*)
    POST /api/dream-journal/draw             {"uid", "how", "ask", "from", "words", "source"}: draw its picture, anew or a
                                             version changed; a locked one's words and version come along (*)
    POST /api/dream-journal/name             {"uid", "words"}: a title for one left without (*)
    GET  /api/dream-journal/talk?uid=        the talk that explores it: its themes, what was said, its readings (*)
    POST /api/dream-journal/say              {"uid", "said", "act"}: the next step of an open dream's talk, after words or a press
                                             (`dream_talk.do`), or {"working"} when it takes longer than a request may
    POST /api/dream-journal/ask              {"uid", "dream", "talk", "act", "notes"}: the next step of a locked one's, kept nowhere *
    POST /api/dream-journal/later            {"uid", "working"}: what came of it, or {"working"} again (*)
    POST /api/dream-journal/keep             {"uid", "sealed", "rev"}: a locked one's talk, sealed *
    POST /api/dream-journal/therapist        who leads the talks: {"name", "portrait", "manner", "approach", "own"} or {"original"}
    GET  /api/dream-journal/therapist/notes  what earlier talks about open dreams left
    POST /api/dream-journal/therapist/forget {"uid"}: what one of them left is not used again
    GET  /api/dream-journal/share?uid=       who can read its closing reading now (`rouh/dreamshare.py`) (*)
    POST /api/dream-journal/share/look       {"uid", "with", "of"}: the page as it would go out, kept nowhere (*)
    POST /api/dream-journal/share/give       {"uid", "what", "with", "of", "email" or "token"}: let a person in, make a link,
                                             show them what is shown now, or stop one (*)
    POST /api/dream-journal/share/paper      {"uid", "with", "of"}: the same page as a PDF, which a GET then hands over once (*)
    POST /api/dream-journal/hear             sound (16-bit, 16,000 a second) as words; neither is kept
    POST /api/dream-journal/settings         {"style", "model", "told"}
    POST /api/dream-journal/start            {"public_key", "proof_hash", "ways"}: give it a lock
    POST /api/dream-journal/pin              {"check"}: what the PIN opens, for the right check; tries are counted
    POST /api/dream-journal/back/challenge   what a sign-in passkey is asked to sign for the way back in
    POST /api/dream-journal/back/prove       {"password"} or {"passkey"}: who is asking, shown now, or from when it is believed
    POST /api/dream-journal/code             then: mail a code
    POST /api/dream-journal/back             {"code"}: then what opens it
    POST /api/dream-journal/ways/add         {"way"} *
    POST /api/dream-journal/ways/remove      {"id"} *
    POST /api/dream-journal/erase            every way in is lost: erase the lock and what is behind it in seven days

    GET  /api/dream-journal/private/state    the therapy memory (`rouh/private_memory.py`): whether it can be opened, and what opens it
    POST /api/dream-journal/private/open     {"key"}: open it with the key this device unsealed *
    POST /api/dream-journal/private/close    shut it
    POST /api/dream-journal/private/list     {"about", "before"}: what is in it, or what is about something *
    POST /api/dream-journal/private/one      {"id"}: one thing, whole *
    POST /api/dream-journal/private/gather   look through ordinary memory for earlier therapy, and move it here *
    POST /api/dream-journal/private/sort     {"id", "private"}: one it was not sure of *
    POST /api/dream-journal/private/back     {"id"}: one that was moved, back in ordinary memory *
    POST /api/dream-journal/private/delete   {"id"} *

    What was asked for is in the body, never in an address, which a server writes down.

    * asks for `X-Dream-Proof`, which only an opened journal can give; (*) does when the dream is a locked one.

Only ever the signed-in person's own (`who`), and nothing of a dream is logged, open or locked. The page's policy (`policy`) is part of the lock: only its own scripts run, and they can send to
`/api/dream-journal/` and to no other address, so not even a mistake in them could hand a dream on. Its document is
under /api/ because the copy a device keeps of Rouh's page for no connection (`sw.js`) never answers there.
"""
from __future__ import annotations

import asyncio
import base64
import json
import secrets
from pathlib import Path

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from rouh import dream_journal as dj
from rouh import dream_recovery as dr
from rouh import dream_sessions
from rouh import dream_stories as ds
from rouh import dreamshare
from rouh import private_memory as pm
from rouh import private_moving, therapist as who_leads
from rouh.dream_talk import NoAnswer

from .common import answer, body_of, only, refuse, who

NO_STORE = {"Cache-Control": "no-store"}
#: The most sound heard at once: 30 seconds. The page cuts what is said into pieces shorter than that.
MOST_SOUND = 30 * 16000 * 2


#: The artwork of the night land and its two typefaces, `rouh/static/dreamart/`.
ART = tuple(sorted(p.stem for p in (Path(__file__).parents[1] / "static" / "dreamart").glob("*.webp")))


def policy(nonce: str, api: str, worklet: str) -> str:
    """What the page may do. `api` ends in a slash, so it covers the addresses under it and no others. `worklet` is
    the one file that hands the microphone's sound to the page, which cannot carry the nonce."""
    return "; ".join((
        "default-src 'none'", f"script-src 'nonce-{nonce}' {worklet}", f"style-src 'nonce-{nonce}'",
        f"connect-src {api}", "img-src 'self' data:", "font-src 'self'", "form-action 'none'", "base-uri 'none'", "frame-ancestors 'self'"))


@only("GET")
@ensure_csrf_cookie
async def page(request: HttpRequest):
    from rouh.templatetags.rouh_assets import asset

    nonce, here, worklet = secrets.token_urlsafe(18), f"{request.scheme}://{request.get_host()}", asset("mic-worklet.js")
    response = await asyncio.to_thread(render, request, "rouh/dream_journal.html", {
        "nonce": nonce, "worklet": worklet, "art": json.dumps({name: asset(f"dreamart/{name}.webp") for name in ART})})
    response["Content-Security-Policy"] = policy(nonce, f"{here}/api/dream-journal/", here + worklet.partition("?")[0])
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=(), browsing-topics=()"
    response["Cross-Origin-Opener-Policy"] = "same-origin"
    return response


async def _do(request: HttpRequest, run, *, wait: bool = False):
    """`run(person, proof)`, with each thing that can be wrong said in words. `wait`: it is a coroutine."""
    me = await asyncio.to_thread(who, request)
    if me is None:
        return refuse("Sign in first.", 401)
    proof = request.headers.get("X-Dream-Proof", "")[:200]
    try:
        got = await run(me, proof) if wait else await asyncio.to_thread(run, me, proof)
        return got if isinstance(got, HttpResponse) else answer(got, headers=NO_STORE)
    except dj.Locked as exc:
        return refuse(str(exc), 403)
    except dj.Wrong as exc:
        return refuse(str(exc), 429 if isinstance(exc, dj.Wait) else 403, wait_until=exc.wait_until)
    except dj.Clash as exc:
        return refuse(str(exc), 409)
    except pm.Kept as exc:
        return refuse(str(exc), 409)
    except pm.NoLock as exc:
        return refuse(str(exc), 428)
    except pm.Closed as exc:
        return refuse(str(exc), 423)
    except dj.Gone as exc:
        return refuse(str(exc), 404)
    except NoAnswer as exc:
        return refuse(str(exc), 503)
    except ValueError as exc:
        return refuse(str(exc), 400)


def _get(run):
    """A GET that answers `run(person, proof, query)`."""
    @only("GET")
    async def view(request: HttpRequest):
        return await _do(request, lambda me, proof: run(me, proof, request.GET))
    return view


def _post(run):
    """A POST that answers `run(person, proof, body)`."""
    @only("POST")
    async def view(request: HttpRequest):
        b = body_of(request)
        return await _do(request, lambda me, proof: run(me, proof, b))
    return view


@only("GET")
async def state(request: HttpRequest):
    async def run(me, proof):
        from rouh import codex_plan

        await codex_plan.know()   # whether the owner's ChatGPT plan can draw, which the page says
        return await asyncio.to_thread(dj.state, me)
    return await _do(request, run, wait=True)


one = _get(lambda me, proof, q: ds.one(me, proof, q.get("uid")))
talk = _get(lambda me, proof, q: ds.talk_of(me, proof, q.get("uid")))
pictures = _get(lambda me, proof, q: ds.versions(me, proof, q.get("uid")))
choose = _post(lambda me, proof, b: ds.choose(me, proof, b.get("uid"), b.get("pic")))
drop = _post(lambda me, proof, b: ds.drop(me, proof, b.get("uid"), b.get("pic")))
bring = _post(lambda me, proof, b: ds.bring(me, proof, b.get("uid"), b.get("name"), b.get("body")))
change = _post(lambda me, proof, b: dj.change(me, proof, b.get("uid"), b.get("sealed"), b.get("rev"), b.get("day")))
delete = _post(lambda me, proof, b: ds.delete(me, proof, b.get("uid")))
lock = _post(lambda me, proof, b: ds.lock(me, b.get("uid")))
unlock = _post(lambda me, proof, b: ds.unlock(me, proof, b.get("uid"), b.get("dream"), b.get("rev")))
keep = _post(lambda me, proof, b: ds.keep_talk(me, proof, b.get("uid"), b.get("sealed"), b.get("rev")))
therapist = _post(lambda me, proof, b: who_leads.change(me, b))
therapist_notes = _get(lambda me, proof, q: dream_sessions.kept(me, proof))
therapist_forget = _post(lambda me, proof, b: dream_sessions.forget(me, b.get("uid")))
settings = _post(lambda me, proof, b: ds.settings(me, b))
start = _post(lambda me, proof, b: dj.start(me, b))
pin = _post(lambda me, proof, b: dj.try_pin(me, b.get("check")))
ways_add = _post(lambda me, proof, b: dj.add_way(me, proof, b.get("way")))
ways_remove = _post(lambda me, proof, b: dj.remove_way(me, proof, b.get("id")))
erase = _post(lambda me, proof, b: dj.erase(me))

private_state = _get(lambda me, proof, q: pm.state(me, proof))
private_open = _post(lambda me, proof, b: pm.open_(me, proof, b.get("key")))
private_close = _post(lambda me, proof, b: pm.close(me))
private_list = _post(lambda me, proof, b: pm.listing(me, proof, about=str(b.get("about") or "")[:300], before=b.get("before") if isinstance(b.get("before"), int) else 0))
private_one = _post(lambda me, proof, b: pm.whole(me, proof, b.get("id")))
private_gather = _post(lambda me, proof, b: private_moving.gather(me, proof))
private_sort = _post(lambda me, proof, b: private_moving.sort(me, proof, b.get("id"), b.get("private") is True))
private_back = _post(lambda me, proof, b: private_moving.put_back(me, proof, b.get("id")))
private_delete = _post(lambda me, proof, b: pm.forget(me, proof, b.get("id")))


@only("GET")
async def dreams(request: HttpRequest):
    before = request.GET.get("before", "")[:40]

    async def run(me, proof):
        page_ = await asyncio.to_thread(ds.page, me, proof, before)
        await ds.again(me, page_)
        return page_
    return await _do(request, run, wait=True)


def _pic(request: HttpRequest) -> int:
    n = request.GET.get("pic", "")
    return int(n) if n.isascii() and n.isdigit() and len(n) < 18 else 0


@only("GET")
async def part(request: HttpRequest):
    def run(me, proof):
        body, sealed = ds.part(me, proof, request.GET.get("uid"), request.GET.get("kind", ""), _pic(request))
        return {"body": body, "sealed": sealed}
    return await _do(request, run)


@only("GET")
async def drawn(request: HttpRequest, uid: str, kind: str):
    """An open dream's picture as one. Kept by no browser, so that locking the dream leaves none behind."""
    def run(me, proof):
        body, sealed = ds.part(me, "", uid, kind if kind in ("big", "small") else "", _pic(request))
        return HttpResponse(base64.b64decode(body), content_type="image/webp", headers=NO_STORE)
    return await _do(request, run)


@only("POST")
async def write(request: HttpRequest):
    b = body_of(request)

    async def run(me, proof):
        rev = b.get("rev") if isinstance(b.get("rev"), int) else 0
        kept = await asyncio.to_thread(ds.write, me, b.get("uid"), b.get("dream"), rev)
        if not kept.pop("new", False):
            return kept
        return {**await ds.picture(me, "", b.get("uid"), by_itself=True), "new": True}
    return await _do(request, run, wait=True)


@only("POST")
async def add(request: HttpRequest):
    b = body_of(request)

    async def run(me, proof):
        kept = await asyncio.to_thread(dj.add, me, b.get("uid"), b.get("sealed"), b.get("day"))
        await ds.first(me, b.get("uid"), str(b.get("words") or ""))
        return kept
    return await _do(request, run, wait=True)


@only("POST")
async def draw(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda me, proof: ds.picture(me, proof, b.get("uid"), b, by_itself=b.get("by_itself") is True), wait=True)


@only("POST")
async def name(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda me, proof: ds.name(me, proof, b.get("uid"), str(b.get("words") or "")), wait=True)


@only("POST")
async def say(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda me, proof: ds.say(me, proof, b.get("uid"), str(b.get("said") or ""), b.get("act")), wait=True)


@only("POST")
async def ask(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda me, proof: ds.ask(me, proof, b.get("uid"), b.get("dream"), b.get("talk"), b.get("act"), b.get("notes")), wait=True)


@only("POST")
async def later(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda me, proof: ds.later(me, proof, b.get("uid"), b.get("working")), wait=True)


share = _get(lambda me, proof, q: dreamshare.state(me, proof, q.get("uid")))
share_look = _post(lambda me, proof, b: dreamshare.look(me, proof, b.get("uid"), b.get("with"), b.get("of")))


@only("POST")
async def share_give(request: HttpRequest):
    b = body_of(request)
    return await _do(request, lambda me, proof: dreamshare.give(me, proof, b), wait=True)


@only("GET", "POST")
async def share_paper(request: HttpRequest):
    """POST makes the PDF; GET hands it over, once, to the window around this page, which knows how each app saves a file."""
    if request.method == "POST":
        b = body_of(request)
        return await _do(request, lambda me, proof: dreamshare.paper(me, proof, b), wait=True)

    def run(me, proof):
        got = dreamshare.fetch(me)
        if got is None:
            raise dj.Gone("Make the PDF again: it waits only a few minutes.")
        return HttpResponse(got[0], content_type="application/pdf", headers={**NO_STORE, "Content-Disposition": f'attachment; filename="{got[1]}"', "X-Content-Type-Options": "nosniff"})
    return await _do(request, run)


@only("POST")
async def hear(request: HttpRequest):
    """What was just said, as words. The sound goes to the company that hears for Rouh (`speech_input.Ears`), and
    neither it nor the words are written down here."""
    async def run(me, proof):
        from rouh import runtime
        from rouh.speech_input import SpeechError

        sound = request.body
        if len(sound) > MOST_SOUND or len(sound) % 2:
            raise ValueError("That was too long to hear at once.")
        try:
            return {"words": await runtime.ears.transcribe(sound, 16000, private=True)}
        except SpeechError:
            raise NoAnswer("Rouh could not hear that. Say it again, or type it.") from None
    return await _do(request, run, wait=True)


#: What this browser's session keeps between the steps of the way back in: the passkey challenge, and the first step done.
CHALLENGE, PROVEN = "dream_back_challenge", "dream_back_proven"


@only("POST")
async def back_challenge(request: HttpRequest):
    """What a sign-in passkey is asked to sign, for the first step of the way back in."""
    def run(me, proof):
        from rouh import passkeys

        from .auth import _rp

        ask_ = passkeys.b64url(secrets.token_bytes(32))
        request.session[CHALLENGE] = ask_
        return {"challenge": ask_, "rp": _rp(request)[0],
                "ids": [passkeys.b64url(bytes(c)) for c in dr._person(me.user_id).passkeys.values_list("credential_id", flat=True)[:20]]}
    return await _do(request, run)


@only("POST")
async def back_prove(request: HttpRequest):
    """The first step: the Rouh password, or a sign-in passkey, given now."""
    b = body_of(request)

    def run(me, proof):
        request.session.pop(PROVEN, None)
        row = None
        if isinstance(b.get("passkey"), dict):
            from .auth import passkey_row

            row = passkey_row(request, b["passkey"], CHALLENGE, checked=True)
            if row is None:
                raise dj.Wrong("That passkey did not work. Try it again, or use your password.")
        said, kept = dr.prove(me, password=str(b.get("password") or "")[:400], passkey=row)
        if kept:
            request.session[PROVEN] = kept
        return said
    return await _do(request, run)


@only("POST")
async def back(request: HttpRequest):
    """The last step: the mailed code. Works once for one first step."""
    b = body_of(request)

    def run(me, proof):
        got = dr.release(me, request.session.get(PROVEN), str(b.get("code") or "")[:80])
        request.session.pop(PROVEN, None)
        return got
    return await _do(request, run)


@only("POST")
async def code(request: HttpRequest):
    """Mail a code for the way back in to the address that signs this person in, and to no other."""
    async def run(me, proof):
        from rouh import signin

        org = str(me.org_id)
        to, code_ = await asyncio.to_thread(dr.new_code, me, await request.session.aget(PROVEN))
        name = await asyncio.to_thread(signin.rouh_name, org)
        routes = await asyncio.to_thread(signin.routes, org)
        # rouh.land's letter has words of its own, about signing in, so it goes last.
        route = await signin.send(org, to, "", code_, only=sorted(routes, key=lambda r: r == "rouh.land"), words=(
            "Your code for the dream journal",
            f"Your code to open the dream journal in {name}: {code_}\n\nType it where you asked for it. It works once, for the "
            "next 15 minutes.\n\nIf you did not ask for it, somebody else knows your Rouh password. Change it now, and give "
            "this code to nobody.\n"))
        if not route:
            await asyncio.to_thread(dr.no_code, me)
            raise NoAnswer("The email did not go out. Try again in a moment.")
        return {"ok": True}
    return await _do(request, run, wait=True)
