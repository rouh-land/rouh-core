"""Slack's Web API, called with one token.

`Client` makes one call (`call`) or reads a listing page by page (`pages`), and waits out a 429 for as long as
Slack's Retry-After says. What Slack refuses is raised as `slack.SlackError`, which never holds a token.

Used as `slack.<name>`, by Rouh's other Slack modules, its tools and its pages.

What a function here needs of Rouh's Slack, its neighbours in this file included, it asks `slack` for as it
runs. So a name put in place of one on `slack` is the one used, and either module may be imported first.
"""
from __future__ import annotations

import json
import time


class Client:
    """Slack's Web API with one token. Every call is a form POST with the token as a Bearer header,
    as Slack takes for every method. A 429 is waited out for as long as its Retry-After says, up to
    `RETRY_MOST` seconds a time, and the call made again."""

    def __init__(self, token: str, *, api: str | None = None) -> None:
        from .slack import API

        self._token = token
        self.api = (api or API).rstrip("/")
        #: The scopes Slack said the token has, from the last answer that said.
        self.scopes: tuple[str, ...] = ()

    def __repr__(self) -> str:
        return f"slack.Client({self._token[:5]}…)"

    def call(self, method: str, **params) -> dict:
        import httpx
        from .slack import log, _retry_after, RETRY_MOST, SlackError, TIMEOUT

        data = {k: (json.dumps(v) if isinstance(v, (dict, list)) else str(v))
                for k, v in params.items() if v is not None and v != ""}
        tries = 0
        while True:
            tries += 1
            try:
                r = httpx.post(f"{self.api}/{method}", data=data, timeout=TIMEOUT,
                               headers={"Authorization": f"Bearer {self._token}"})
            except httpx.HTTPError as exc:
                raise SlackError("unreachable", f"Slack could not be reached ({type(exc).__name__})") from None
            if r.status_code == 429:
                wait = _retry_after(r.headers.get("Retry-After"))
                if tries > 6 or wait > RETRY_MOST:
                    raise SlackError("ratelimited", f"Slack is limiting {method}; tried {tries} times")
                log.info("slack: %s is rate limited; waiting %s s as Retry-After says", method, wait)
                time.sleep(wait)
                continue
            try:
                out = r.json()
            except ValueError:
                raise SlackError(f"http_{r.status_code}", f"Slack answered {method} with HTTP {r.status_code}") from None
            said = r.headers.get("x-oauth-scopes")
            if said is not None:
                self.scopes = tuple(s.strip() for s in said.split(",") if s.strip())
            if not isinstance(out, dict) or not out.get("ok"):
                error = str((out or {}).get("error") or "unknown_error") if isinstance(out, dict) else "unknown_error"
                raise SlackError(error, f"Slack said {error} to {method}")
            return out

    def pages(self, method: str, key: str, *, most: int = 0, **params):
        """Every item of a listing, page by page with its cursor."""
        cursor, seen = "", 0
        while True:
            got = self.call(method, **params, **({"cursor": cursor} if cursor else {}))
            for one in got.get(key) or []:
                yield one
                seen += 1
                if most and seen >= most:
                    return
            cursor = str(((got.get("response_metadata") or {}).get("next_cursor")) or "")
            if not cursor:
                return


def _retry_after(value) -> float:
    try:
        return max(1.0, float(value))
    except (TypeError, ValueError):
        return 30.0
