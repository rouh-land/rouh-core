"""fal: one key for many media models, asked through its queue.

‹owner›, 5 December 2026: "Video: Kling for cheap clips, Veo for premium ones with dialogue." And,
in the same list, model choice for media through one aggregator, fal being the usual one: one key
for GPT Image, Nano Banana, FLUX, Kling and Veo. This file is where fal's queue is asked, by video
clips (`rouh/video.py`), and anything else that waits in fal's queue; pictures are asked of fal at
once by `rouh/imaging_fal.py`, through the same recording client (`llmlog.fal_client`), so both are written
down, priced and held to the spending limit the same way.

How fal is asked (fal.ai/docs, "Queue", read 5 December 2026)
-------------------------------------------------------------

- **Submit.** `POST <fal's queue>/<endpoint>` (`llmlog.FAL_QUEUE`) with the model's own arguments as JSON and
  `Authorization: Key <key>`. The answer is the request's id and the addresses of its status, its
  result and its cancel, which are used as given: fal says an address built from the whole endpoint
  answers 405.
- **Wait.** `GET <status_url>` says `IN_QUEUE`, `IN_PROGRESS` or `COMPLETED`; a clip takes from
  under a minute to a few. `on_status` is told each change, so the page can say what it is doing.
- **Result.** `GET <response_url>`: the model's output, such as `{"video": {"url": ...}}`. The file
  is on fal's own storage, which expires, so what Rouh keeps it downloads (`download`).

What is written down and what is paid
--------------------------------------

Every submit is a row of `llm_requests` (`llmlog.fal_client`), whoever asked, with the model, the
words, the arguments and the price. fal's answer says no price, so the caller says it
(`cost_usd`, worked out from fal's own price list in `rouh/costs.py`), and the spending limit is
checked with it before the submit goes out (`spending_limit.gate`): a clip that would take the day
or the month past its limit is refused before it is paid for, in words the person can act on. A
request that fails after it was taken costs nothing (fal bills what it made), and its row says so
(`llmlog.fal_settled`).

The key
-------

The organisation's own, typed on the Models page and kept sealed (`providerkeys.key("fal")`), or
this installation's `FAL_KEY`. There is never anybody else's.
"""
from __future__ import annotations

import asyncio
import logging
import time

import httpx

from . import llmlog

log = logging.getLogger("rouh.fal")

PROVIDER = llmlog.FAL
#: Where fal's keys are made, for the words when there is none.
WHERE = "https://fal.ai/dashboard/keys"
#: How long one request may take, queue and all. A clip of Veo at its best is a few minutes; one
#: that has not finished in this long is not coming.
TIMEOUT = 900.0
#: How often its status is read: often at first, then less.
POLLS = (2.0, 2.0, 3.0, 3.0, 5.0)
POLL_MOST = 8.0


class Failed(Exception):
    """A request fal could not do, with `said` the sentence the person reads, and whether trying
    again could help."""

    def __init__(self, said: str, *, retry: bool = False) -> None:
        super().__init__(said)
        self.said = said
        self.retry = retry


def key(org_id: str | None = None, cfg=None) -> str:
    """The key to ask fal with, for this organisation, or "" for none."""
    from .config import config as default

    cfg = cfg or default
    got = ""
    try:
        from . import providerkeys

        got = providerkeys.key(PROVIDER, org_id, cfg)
    except Exception:                                  # noqa: BLE001 - the installation's own, then
        log.debug("fal's key could not be read from the organisation's keys", exc_info=True)
    return got or str(getattr(cfg, "fal_api_key", "") or "")


def ready(cfg=None, org_id: str | None = None) -> bool:
    """Whether fal can be asked here."""
    return bool(key(org_id, cfg))


def why_not() -> str:
    return ("Video clips are made through fal, and this Rouh has no fal key. Add one on the Models "
            f"page, or FAL_KEY in the server's settings; keys are made at {WHERE}.")


def base(cfg=None) -> str:
    """Where the queue is asked: fal's own, or the stand-in `config.fal_base_url` names, which
    answers pictures at once and the queue alike (`rouh/testing/fake_fal.py`)."""
    from .config import config as default

    cfg = cfg or default
    return (str(getattr(cfg, "fal_base_url", "") or "") or llmlog.FAL_QUEUE).rstrip("/")


def _said_of(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(body, dict):
        inner = body.get("error")
        if isinstance(inner, dict):
            return str(inner.get("message") or "")
        detail = body.get("detail")
        if isinstance(detail, list):
            return "; ".join(str(d.get("msg") if isinstance(d, dict) else d) for d in detail)
        return str(detail or inner or body.get("message") or "")
    return ""


def _refused(response: httpx.Response) -> Failed:
    """A refused submit, in words."""
    from . import spending_limit

    try:
        body = response.json()
    except ValueError:
        body = {}
    inner = body.get("error") if isinstance(body, dict) else None
    if isinstance(inner, dict) and spending_limit.REFUSED in (inner.get("type"), inner.get("code")):
        return Failed(str(inner.get("message") or "Your spending limit is reached."))
    said = _said_of(response)
    code = response.status_code
    if code in (401, 403):
        return Failed("fal refused this Rouh's key. Check the fal key on the Models page.")
    if code == 402 or "balance" in said.lower() or "credit" in said.lower():
        return Failed("fal says the account has no credit left. Add credit at fal.ai/dashboard/billing.")
    if code == 422:
        return Failed(f"fal did not take what was asked: {said}" if said else
                      "fal did not take what was asked.")
    if code == 429 or code >= 500:
        return Failed("fal is busy or down just now. Try again in a minute.", retry=True)
    return Failed(f"fal could not do it: {said}" if said else f"fal could not do it (HTTP {code}).")


async def run(endpoint: str, arguments: dict, *, cfg=None, purpose: str = "", cost_usd: float | None = None,
              on_status=None, org_id: str = "", model: str = "", timeout: float = TIMEOUT) -> dict:
    """Ask fal's model at `endpoint` with `arguments`, wait for it, and return its result.

    `cost_usd` is what it will cost; when it is not said it is worked out from fal's price list
    (`costs.fal_cost`): it is the row's cost and what the spending limit is checked against first.
    `model` is the model as the caller names it, which for fal is its endpoint; the row is written
    under the endpoint either way. `on_status(state, position)` is awaited on each change of the
    queue's status: "queued" with the place in the queue, then "working".
    Raises Failed with the words to say.
    """
    secret = key(org_id or None, cfg)
    if not secret:
        raise Failed(why_not())
    endpoint = str(endpoint or "").strip("/")
    if cost_usd is None:
        from . import costs

        cost_usd = costs.fal_cost(endpoint, arguments)
    headers = {"Authorization": f"Key {secret}", "Content-Type": "application/json"}
    started = time.monotonic()
    async with llmlog.fal_client(timeout=httpx.Timeout(60.0, connect=15.0)) as client:
        with llmlog.about(purpose=purpose or None, org_id=org_id or None), \
                llmlog.priced_by_caller(cost_usd):
            try:
                answer = await client.post(f"{base(cfg)}/{endpoint}", json=arguments, headers=headers)
            except httpx.HTTPError as exc:
                raise Failed("fal could not be reached. Try again in a minute.", retry=True) from exc
        if answer.status_code >= 400:
            raise _refused(answer)
        said = answer.json()
        request_id = str(said.get("request_id") or "")
        status_url = str(said.get("status_url") or f"{base(cfg)}/{endpoint}/requests/{request_id}/status")
        result_url = str(said.get("response_url") or f"{base(cfg)}/{endpoint}/requests/{request_id}")
        cancel_url = str(said.get("cancel_url") or "")
        last = ""
        polls = 0
        try:
            while True:
                if time.monotonic() - started > timeout:
                    raise Failed("fal took too long and it was given up. Try again, or ask for a shorter "
                                 "clip.", retry=True)
                try:
                    st = await client.get(status_url, headers=headers)
                except httpx.HTTPError:
                    st = None
                body = st.json() if st is not None and st.status_code < 400 else {}
                state = str(body.get("status") or "")
                if state == "COMPLETED":
                    if body.get("error"):
                        raise Failed(f"fal could not make it: {body.get('error')}",
                                     retry=str(body.get("error_type") or "").lower() in ("", "runner_error",
                                                                                         "timeout"))
                    break
                now = "working" if state == "IN_PROGRESS" else "queued" if state == "IN_QUEUE" else last
                if now and now != last and on_status is not None:
                    try:
                        await on_status(now, body.get("queue_position"))
                    except Exception:                   # noqa: BLE001 - a word on screen is not the work
                        log.debug("a status could not be said", exc_info=True)
                last = now or last
                await asyncio.sleep(POLLS[polls] if polls < len(POLLS) else POLL_MOST)
                polls += 1
            got = await client.get(result_url, headers=headers)
            if got.status_code >= 400:
                said = _said_of(got)
                raise Failed(f"fal could not make it: {said}" if said else
                             f"fal could not make it (HTTP {got.status_code}).",
                             retry=got.status_code >= 500)
            result = got.json()
        except Failed as exc:
            llmlog.fal_settled(request_id, error=exc.said)
            raise
        except asyncio.CancelledError:
            if cancel_url:
                try:
                    await asyncio.shield(client.put(cancel_url, headers=headers))
                except (Exception, asyncio.CancelledError):  # noqa: BLE001 - stopping either way
                    pass
            llmlog.fal_settled(request_id, error="stopped before it was finished")
            raise
    return result if isinstance(result, dict) else {}


async def download(url: str, *, most: int = 500 * 1024 * 1024) -> tuple[bytes, str]:
    """A file fal made, fetched from its storage before it expires: (bytes, media type)."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0), follow_redirects=True) as client:
        try:
            got = await client.get(url)
        except httpx.HTTPError as exc:
            raise Failed("The finished file could not be fetched from fal. Try again.", retry=True) from exc
    if got.status_code >= 400:
        raise Failed(f"The finished file could not be fetched from fal (HTTP {got.status_code}).", retry=True)
    if len(got.content) > most:
        raise Failed("The finished file is too big to keep.")
    return got.content, got.headers.get("content-type", "").split(";")[0].strip()
