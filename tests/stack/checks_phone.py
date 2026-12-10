"""CONTAINERS.md: Rouh Phone (`rouh/calls/`, docs/phone-calls.md).

What the containers must carry for a phone call: the Phone calls page's own API for the owner,
Twilio's webhooks open past the sign-in yet refusing anything not signed with the account's
Auth Token, and the call brain's OpenAI-style endpoint refusing a caller without its secret.
A real call over the public network is a person's check (`phone.calls.real`).
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from smoke import Stack, check, expect


def _raw(s: Stack, path: str, data: bytes, headers: dict) -> int:
    """A vendor's request from outside: no cookie, straight at the published port."""
    req = urllib.request.Request(s.url + path, data=data, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


@check("phone.calls")
def phone_calls(s: Stack) -> None:
    code, body, _ = s.get("/api/settings/calls")
    expect(code == 200, f"the Phone calls page's API answered {code}: {body[:300]}")
    page = json.loads(body)
    expect("twilio" in json.dumps(page.get("vendors")), f"the Phone calls page lists no Twilio: {body[:300]}")

    form = urllib.parse.urlencode({"CallSid": "CA" + "0" * 32, "From": "+15550100001",
                                   "To": "+15550100002"}).encode()
    kind = {"Content-Type": "application/x-www-form-urlencoded"}
    for hook in ("voice", "status", "relay-end"):
        path = f"/hooks/phone/twilio/{hook}"
        got = _raw(s, path, form, kind)
        expect(got == 403, f"an unsigned Twilio {hook} webhook was answered {got}, not refused")
        got = _raw(s, path, form, {**kind, "X-Twilio-Signature": "Zm9yZ2Vk"})
        expect(got == 403, f"a forged Twilio {hook} webhook was answered {got}, not refused")

    ask = json.dumps({"model": "rouh", "stream": True,
                      "messages": [{"role": "user", "content": "Hello?"}]}).encode()
    js = {"Content-Type": "application/json"}
    got = _raw(s, "/phone/brain/v1/chat/completions", ask, js)
    expect(got == 401, f"the call brain answered a caller with no secret {got}")
    got = _raw(s, "/phone/brain/v1/chat/completions", ask, {**js, "Authorization": "Bearer not-the-secret"})
    expect(got == 401, f"the call brain answered a wrong secret {got}")
