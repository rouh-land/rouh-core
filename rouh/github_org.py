"""Rouh's GitHub organisation, rouh-land (task 187).

The organisation that holds rouh-core and the images was called rouh-it until 16 November 2026,
when it was renamed rouh-land. For the rename every reader of GitHub took both names for a while
(stages 1 to 3); stage 4, on 17 November 2026, took the old name out of the code, so rouh-land is
the only one asked. GitHub still forwards rouh-it's addresses to rouh-land, because the owner holds
the old name with an empty organisation and no repository of ours is ever made in it: that is what
a Rouh on code from before the rename uses to reach its next update, which then knows rouh-land.

Every place that reads rouh-core on GitHub asks ``every`` for the address, with ``{org}`` filled in,
and ``read_json`` for a JSON answer.
"""
from __future__ import annotations

import json
import re
import urllib.request

#: The organisation's name.
NAME = "rouh-land"
#: The name, for a regular expression.
ANY = re.escape(NAME)


def org() -> str:
    """The name written where one is needed: a link a person follows, an address to fetch."""
    return NAME


def every(template: str) -> list[str]:
    """template with {org} filled in, as a list of the one address to try; as it is without {org}."""
    return [template.replace("{org}", NAME)]


def is_ours(remote: str, repo: str = "rouh-core") -> bool:
    """Whether a git remote names rouh-core (or repo) on GitHub."""
    return bool(re.search(rf"{ANY}/{re.escape(repo)}(\.git)?/?$", remote.strip()))


def _token() -> str:
    """The owner's own GitHub token, when one is kept in Settings (GitHub for your runs), else "".

    GitHub gives reads without a login 60 an hour for one internet address, shared by everything on the
    machine; a signed read has the owner's own 5,000. From 16 to 21 December 2026 the releases waited on
    reads that were refused for that limit (`code_release.main_checks`)."""
    try:
        from . import service_keys

        return service_keys.value("ROUH_RUNS_GITHUB_TOKEN")
    except Exception:  # noqa: BLE001 - read unsigned
        return ""


def read_json(template: str, *, headers: dict | None = None, timeout: float = 30,
              most: int = 4 * 1024 * 1024):
    """The JSON at template, {org} filled in, signed with the owner's GitHub token when one is kept and the
    address is GitHub's API (read again unsigned if GitHub refuses the token). Any other failure is raised."""
    import urllib.error

    url = every(template)[0]
    token = _token() if url.startswith("https://api.github.com/") else ""
    if token:
        req = urllib.request.Request(url, headers={**(headers or {}), "Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.loads(response.read(most))
        except urllib.error.HTTPError as exc:
            if exc.code != 401:
                raise
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read(most))
