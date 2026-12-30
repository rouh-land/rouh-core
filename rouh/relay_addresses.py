"""The addresses a Rouh answers on through the relay: the relay's domain, the name it was born with, the
name its owner chose, and which of them is shown, shared and kept for backup.

Also what a request says about itself: whether it came in through the relay (`through`), and the paths
that never answer one that did (`local_only`). `rouh/relay.py` says what the phone address is.
"""
from __future__ import annotations

import hmac
import os
from urllib.parse import urlsplit

#: rouh.is since 11 December 2026 (Petar: "I don't really need rouh.page. the important one is that
#: rouh.is becomes available as the relay"); rouh.page until then.
DEFAULT_DOMAIN = "rouh.is"
#: Domains the relay served before. Nothing is served on them since 25 December 2026 (Petar: "rouh.page to
#: stop working, and all rouh.is to work"), and no address is given on one. They are kept here for a Rouh
#: that was off or on old code since before the move: the relay still lets it in, and it asks rouh.land
#: again and moves onto the relay's domain by itself (`move_over`). A name typed with one is read as the name.
DEFAULT_OLD_DOMAINS = ("rouh.page",)
#: The header frpc sets on every request it hands to Rouh, over anything a visitor sent.
MARK_HEADER = "x-rouh-relay"
#: Addresses a request through the relay never reaches.
LOCAL_ONLY = ("/setup", "/internal/")


def domain() -> str:
    return (os.environ.get("ROUH_RELAY_DOMAIN", "").strip().lower() or relay.DEFAULT_DOMAIN).strip(".")


def domains() -> list[str]:
    """The relay's domain, then each it served before: what a relay address is recognised by."""
    raw = os.environ.get("ROUH_RELAY_OLD_DOMAINS")
    old = [d.strip().lower().strip(".") for d in raw.split(",")] if raw is not None else list(relay.DEFAULT_OLD_DOMAINS)
    out = [relay.domain()]
    return out + [d for d in old if d and d not in out]


def on_relay_domain(host: str) -> bool:
    """Whether ``host`` is a name on the relay's domain, or on one it served before."""
    host = str(host or "").split(":")[0].strip().lower().rstrip(".")
    return any(host.endswith("." + d) for d in relay.domains())


def is_address(host: str) -> bool:
    """Whether ``host`` is a name on the relay's domain as it is now: one that can be opened."""
    host = str(host or "").split(":")[0].strip().lower().rstrip(".")
    return host.endswith("." + relay.domain())


def label_for(name: str) -> str:
    """The address's first part, as the relay gives it by default: "Still Heron" -> still-heron."""
    return "-".join("".join(c for c in w.lower() if c.isalnum()) for w in str(name).split() if w)


def hostname() -> str:
    return str(relay.read().get("hostname") or "")


def hostnames(held: dict | None = None) -> list[str]:
    """Every name this Rouh answers on: its born one, then the one its owner chose, if any (task 140,
    step 140-13). The born name is kept for good, so links and phones signed in on it never break."""
    held = relay.read() if held is None else held
    names = [str(held.get("hostname") or "")] + [str(a) for a in held.get("aliases") or []]
    return [n for i, n in enumerate(names) if n and n not in names[:i]]


def origin(host: str, held: dict | None = None) -> str:
    """One of this Rouh's relay names as a whole address: https, and the port when it is not 443.

    ``ROUH_RELAY_SCHEME=http`` is for a test world only, whose stand-in names (``*.localhost``) are
    served plainly on the world's own port: the relay itself always answers on https."""
    if not host:
        return ""
    held = relay.read() if held is None else held
    scheme = "http" if os.environ.get("ROUH_RELAY_SCHEME", "").strip().lower() == "http" else "https"
    port = int(held.get("https_port") or 443)
    return f"{scheme}://{host}" + ("" if port == 443 and scheme == "https" else f":{port}")


def preferred_address(held: dict | None = None) -> str:
    """The address to show and open: the chosen one once its certificate covers it, else the born one."""
    held = relay.read() if held is None else held
    base = relay.address(held)
    chosen = str(held.get("chosen") or "")
    if not base or not chosen or chosen not in relay._cert_names(held):
        return base
    return relay.origin(chosen, held)


def share_address(held: dict | None = None) -> str:
    """Where every link this Rouh makes points: its current address, the name its owner chose.

    Petar, 7 December 2026: "we should not have two links and we should always use only the new one.
    For everything - sharing, co-working, live etc. The dignified cumulus can stay as access for
    backup and emergency but not for sharing and daily work." So a share, a connect link, a letter
    and a copy button all use the chosen name once it works (`preferred_address`), and the born name
    until one is chosen. A rename moves them all: the path of a link never changes, only its name,
    and the old chosen name stops answering at once (`retired_host`), so links sent on it are sent
    again. This replaced 19 November 2026's rule, when every shared link was on the born name.

    A link already sent on the born name still opens there (it is backup access, for good), and
    everything Rouh draws or copies says it on this address from now on."""
    return relay.preferred_address(held)


def backup_address(held: dict | None = None) -> str:
    """The born address while a chosen name is the Rouh's address: "backup and emergency access, not
    for sharing" (Petar, 7 December 2026). "" when the born name is the address itself."""
    held = relay.read() if held is None else held
    born = relay.address(held)
    return born if born and relay.share_address(held) != born else ""


def address(held: dict | None = None) -> str:
    """The born address, whole: https and the port when it is not 443; "" before the claim."""
    held = relay.read() if held is None else held
    return relay.origin(str(held.get("hostname") or ""), held)


def current_host(held: dict | None = None) -> str:
    """The name the card shows: the chosen one once its certificate covers it, else the born one."""
    held = relay.read() if held is None else held
    return urlsplit(relay.preferred_address(held)).hostname or ""


def retired_host(host: str, held: dict | None = None) -> bool:
    """Whether ``host`` is a name on the relay's domain that is not this Rouh's any more: a chosen name
    it gave up. Petar, 7 December 2026: "their old links will immediately stop working with old name
    and work with new name." The relay drops the name's route once frpc starts again without it; this
    makes it stop at once, here, in the seconds before that (`gate.SignInRequired`), and never redirects."""
    host = str(host or "").split(":")[0].strip().lower().rstrip(".")
    if not host or not relay.on_relay_domain(host):
        return False
    held = relay.read() if held is None else held
    if not held.get("hostname"):
        return False
    return host not in relay.hostnames(held)


def allow_host(host: str = "") -> None:
    """Let Django answer on the claimed name. ALLOWED_HOSTS is one list, which the socket's origin
    check holds too (`project/asgi.py`), so it is added to in place."""
    from django.conf import settings

    allowed = settings.ALLOWED_HOSTS
    for name in ([host] if host else relay.hostnames()):
        name = name.lower()
        if name and isinstance(allowed, list) and name not in allowed:
            allowed.append(name)


def through(request) -> bool:
    """Whether this request came in through the relay: frpc's mark, or the claimed name."""
    held = relay.read()
    mark = held.get("mark") or ""
    given = request.headers.get(relay.MARK_HEADER, "")
    if given and mark and hmac.compare_digest(given.encode(), mark.encode()):
        return True
    names = relay.hostnames(held)
    if not names:
        return False
    asked = (request.headers.get("host") or "").split(":")[0].strip().lower()
    return asked in names


def local_only(path: str) -> bool:
    if not (path == "/setup" or any(path.startswith(p) for p in relay.LOCAL_ONLY)):
        return False
    # A hosted Rouh's customer is never on its machine: its first-run screens answer through the
    # relay, still on the setup code or the owner's sign-in (`rouh/hosted.py`, task 214).
    from . import hosted

    return not hosted.open_from_outside(path)


# Imported last: `relay` imports this module at its own bottom, so either loads first. Every name of the
# relay's is read there at the moment of use, so one set on `relay` is the one used here.
from . import relay  # noqa: E402
