"""One module per voice vendor; the only place a vendor's wire format is known (`contract.Adapter`).

`VENDORS` lists every vendor of the spec in its build order. Only those with an adapter class are
built; the rest are shown on the Phone page as planned, and routing never picks them.
"""
from __future__ import annotations

from .twilio_relay import TwilioRelay

ADAPTERS = {"twilio": TwilioRelay}

#: (id, name, how Rouh is the brain, build order) - the spec's "Vendors at launch".
VENDORS = (
    ("twilio", "Twilio ConversationRelay", "per-call WebSocket", 1),
    ("elevenlabs", "ElevenLabs Agents", "OpenAI-compatible endpoint", 2),
    ("vapi", "Vapi", "OpenAI-compatible endpoint", 3),
    ("retell", "Retell", "per-call WebSocket", 4),
    ("telnyx", "Telnyx AI Assistants", "OpenAI-compatible endpoint", 5),
    ("dial", "Dial", "its own model with Rouh's tools (mode B)", 6),
)
NAMES = {v[0]: v[1] for v in VENDORS}


def adapter(vendor: str):
    cls = ADAPTERS.get(vendor)
    return cls() if cls else None
