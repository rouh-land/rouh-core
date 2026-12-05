"""The vendor adapter contract (spec, "Vendor adapter contract").

Every vendor is one `Adapter` subclass. Rouh core calls only these operations; an operation a vendor
cannot do raises `NotSupported`, and routing picks another vendor. Every webhook an adapter answers
checks the vendor's signature before it reads anything (`verify`), and an unsigned request is
dropped. An adapter reads its keys from the Keys page each time it calls (`service_keys.value`) and
never puts one in a log line, an error or an answer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: Rouh's own names for what happens to a call, whatever the vendor calls it.
RINGING, ANSWERED, ENDED, FAILED = "ringing", "answered", "ended", "failed"
EVENTS = (RINGING, ANSWERED, ENDED, FAILED)

#: How Rouh is the brain: A, the vendor sends every turn to Rouh; B, the vendor's model with Rouh's tools.
MODE_A, MODE_B = "A", "B"


class NotSupported(Exception):
    """This vendor cannot do that: routing tries the next one."""


class NotSetUp(Exception):
    """The vendor's keys are not on the Keys page yet, said in words."""


class VendorError(Exception):
    """The vendor refused or could not be reached, said in words with no key in them."""


class BadSignature(Exception):
    """A webhook whose signature did not check: dropped before anything in it is read."""


@dataclass(frozen=True)
class Capabilities:
    modes: tuple = ()
    inbound: bool = False
    outbound: bool = False
    sms: bool = False
    transfer: bool = False
    dtmf: bool = False
    recording: bool = False
    countries: tuple = ()
    #: How Rouh is the brain in mode A: "websocket" or "openai".
    wire: str = ""


@dataclass
class Hook:
    """A webhook as the adapter needs it: the address the vendor posted to, its form or JSON, its headers."""

    url: str
    params: dict
    headers: dict
    body: bytes = b""


@dataclass
class Reply:
    """What an adapter answers a webhook with."""

    body: str
    content_type: str = "text/xml"
    status: int = 200


@dataclass
class Event:
    """A vendor's call event in Rouh's words."""

    vendor_ref: str
    event: str
    duration_s: int = 0
    cost_usd: float | None = None
    recording_url: str = ""
    error: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class Artifacts:
    transcript: list = field(default_factory=list)
    recording_url: str = ""
    duration_s: int = 0
    cost_usd: float | None = None
    latency: dict = field(default_factory=dict)


@dataclass
class Health:
    ok: bool
    said: str
    numbers: list = field(default_factory=list)


class Adapter:
    """One vendor. Subclasses set `id`, `name` and override what the vendor can do."""

    id = ""
    name = ""
    #: "lab" until the call lab has passed it 3 nights running, then "working"; "planned" for none yet.
    maturity = "lab"

    def capabilities(self) -> Capabilities:
        return Capabilities()

    def configured(self) -> bool:
        return False

    # --- numbers and the vendor-side agent ---------------------------------------------------
    async def provision_number(self, country: str, area: str = "", *, buy: bool = False) -> dict:
        raise NotSupported(f"{self.name} cannot provide numbers here")

    async def release_number(self, ref: str) -> None:
        raise NotSupported(f"{self.name} cannot release numbers here")

    async def configure_agent(self, profile: dict) -> dict:
        raise NotSupported(f"{self.name} has no agent of its own to configure")

    # --- calls ---------------------------------------------------------------------------------
    async def place_call(self, to: str, goal: dict, limits: dict) -> str:
        raise NotSupported(f"{self.name} cannot place calls here")

    async def handle_inbound(self, hook: Hook) -> Reply:
        raise NotSupported(f"{self.name} does not answer calls here")

    async def transfer(self, call_ref: str, to_number: str, whisper: str) -> None:
        raise NotSupported(f"{self.name} cannot hand a call over here")

    async def send_dtmf(self, call_ref: str, digits: str) -> None:
        raise NotSupported(f"{self.name} cannot press keys here")

    async def hangup(self, call_ref: str) -> None:
        raise NotSupported(f"{self.name} cannot end a call from Rouh's side")

    # --- text ----------------------------------------------------------------------------------
    async def send_sms(self, to: str, text: str) -> str:
        raise NotSupported(f"{self.name} does not send texts here yet")

    def on_sms(self, hook: Hook) -> Reply:
        raise NotSupported(f"{self.name} does not take texts here yet")

    # --- events, what is left of a call, and health -------------------------------------------
    def verify(self, hook: Hook) -> None:
        """Raises `BadSignature` unless the vendor signed this webhook."""
        raise BadSignature("no way to check this vendor's signature")

    async def on_call_event(self, hook: Hook) -> Event:
        raise NotSupported(f"{self.name} sends no call events here")

    async def fetch_artifacts(self, call_ref: str) -> Artifacts:
        raise NotSupported(f"{self.name} keeps nothing of a call here")

    async def health(self) -> Health:
        return Health(False, f"{self.name} is not built yet")
