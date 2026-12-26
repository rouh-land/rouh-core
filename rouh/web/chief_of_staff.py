"""Settings, Behaviour, Mini Me, over the web (`rouh/chief_of_staff.py`, `rouh/chief_score.py`).

``GET /api/settings/chief-of-staff``: the choices, how good the drafts are and where they fail, the newest cases, and
the notes on the owner's taste, newest first; ``?before=<id>`` gives only the notes older than that one,
``?cases=1&before=<id>&did=<what they did>&step=<where it failed>`` a page of cases, and ``?case=<id>`` one whole.
``POST`` ``{"on": bool}``, ``{"when": "always" | "work"}``, ``{"auto": bool}``, ``{"bar": 50..99}`` or ``{"note": id, "wrong": bool}``, one at a time: answers the page.

``POST /api/chief-of-staff/feedback`` ``{"draft": id, "words": "..."}``: what the owner thought of a drafted message.
It goes to the drafter and nowhere else: not into the chat, not to the worker. Answers ``{"ok", "again"}``, `again`
when the same moment is being drafted once more.
``POST /api/chief-of-staff/correct`` ``{"draft": id}``: there was indeed nothing for the owner to do. Nothing is sent and
nothing starts. Answers ``{"ok"}``.
``POST /api/chief-of-staff/hold`` ``{"draft": id}``: Stop, or the owner touched the draft: it is not sent by itself. Answers ``{"ok"}``.
The owner's alone: the chats a draft is made in are theirs.
"""
from __future__ import annotations

from asgiref.sync import sync_to_async
from django.http import HttpRequest

from rouh import chief_of_staff as chief
from rouh import chief_score

from .comments import NO_STORE
from .common import answer, body_of, only, refuse, who


@only("POST")
async def feedback(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(chief.is_owner)(me):
        return refuse("Only this Rouh's owner has drafts here.", 403)
    body = body_of(request)
    draft, words = body.get("draft"), body.get("words")
    if not isinstance(draft, int) or isinstance(draft, bool) or not isinstance(words, str) or not words.strip():
        return refuse("Write what you thought of the draft first.", 400)
    if len(words.strip()) > chief.FEEDBACK_CHARS:
        return refuse(f"That is too long to keep whole. Make it at most {chief.FEEDBACK_CHARS:,} characters.", 400)
    from rouh.chief_drafter import Desk

    done = await Desk.told(me, draft, words)
    if done is None:
        return refuse("That draft is not here any more.", 404)
    return answer({"ok": True, "again": bool(done["again"])}, headers=NO_STORE)


@only("POST")
async def correct(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(chief.is_owner)(me):
        return refuse("Only this Rouh's owner has drafts here.", 403)
    draft = body_of(request).get("draft")
    if not isinstance(draft, int) or isinstance(draft, bool):
        return refuse("Say which one was correct.", 400)
    from rouh.chief_drafter import Desk

    if not await Desk.right(me, draft):
        return refuse("That is not here any more.", 404)
    return answer({"ok": True}, headers=NO_STORE)


@only("POST")
async def hold(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(chief.is_owner)(me):
        return refuse("Only this Rouh's owner has drafts here.", 403)
    draft = body_of(request).get("draft")
    if not isinstance(draft, int) or isinstance(draft, bool):
        return refuse("Say which draft.", 400)
    from rouh.chief_drafter import Desk

    # Gone already is no failure of the press: what became of it is on the screen.
    return answer({"ok": await Desk.hold(me, draft)}, headers=NO_STORE)


@only("GET", "POST")
async def page(request: HttpRequest):
    me = await sync_to_async(who)(request)
    if me is None:
        return refuse("Sign in to Rouh first.", 401)
    if not await sync_to_async(chief.is_owner)(me):
        return refuse("Only this Rouh's owner has drafts here.", 403)
    if request.method == "POST":
        body = body_of(request)
        note, on, when, auto, bar = (body.get(k) for k in ("note", "on", "when", "auto", "bar"))
        if note is not None:
            if not isinstance(note, int) or not isinstance(body.get("wrong"), bool):
                return refuse("Say which note, and whether it is wrong.", 400)
            if not await sync_to_async(chief.wrong)(me, note, body["wrong"]):
                return refuse("That note is not here any more.", 404)
        elif isinstance(on, bool) or when in chief.WHEN or isinstance(auto, bool) or (
                isinstance(bar, int) and not isinstance(bar, bool) and chief.BAR_LEAST <= bar <= chief.BAR_MOST):
            await sync_to_async(chief.put)(me, on, when, auto, bar)
            from rouh.chief_drafter import Desk

            if on is False:
                await Desk.switched_off(me)
            else:
                await Desk.settings_changed(me)
        else:
            return refuse("Nothing to change was sent.", 400)
    from rouh import claude_plan

    await claude_plan.know()
    try:
        before = max(0, int(request.GET.get("before") or 0))
        one = max(0, int(request.GET.get("case") or 0))
    except ValueError:
        return refuse("before and case are numbers.", 400)
    if one:
        got = await sync_to_async(chief_score.case)(me, one)
        return answer(got, headers=NO_STORE) if got else refuse("That one is not here any more.", 404)
    if request.GET.get("cases"):
        return answer(await sync_to_async(chief_score.cases)(
            me, before, str(request.GET.get("did") or ""), str(request.GET.get("step") or "")), headers=NO_STORE)
    if before:
        return answer(await sync_to_async(chief.taste)(me, before), headers=NO_STORE)
    return answer(await sync_to_async(chief.page)(me), headers=NO_STORE)


__all__ = ["correct", "feedback", "hold", "page"]
