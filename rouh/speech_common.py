"""What speaking and listening share: where ElevenLabs is, its errors, and a transcript cleaned.

`speech_output.py` (Voice), `speech_input.py` (Ears) and `speech_live.py` (LiveEars) stand on
this; everybody else imports from `rouh/speech.py`, which names all of it.
"""
from __future__ import annotations

import logging
import re

#: One log for the whole of speech, under the name it has always had.
log = logging.getLogger("rouh.speech")


def api() -> str:
    """Where ElevenLabs is, read as each request is made.

    The address belongs to `speech.API` and to nothing else, so one set there from outside is the
    one every request uses. Imported here, inside, because `speech.py` imports this module.
    """
    from . import speech

    return speech.API


class SpeechError(RuntimeError):
    """ElevenLabs did not answer. `status` and `body` are its own, when it answered at all, so a key it
    turned away or an account with no credit is said plainly (`said`, `rouh/key_trouble.py`)."""

    def __init__(self, message: str, status: int | None = None, body=None):
        super().__init__(message)
        self.status_code = status
        self.body = body

    def said(self, doing: str = "speak") -> str:
        """For the screen: no credit or a refused key in plain words with where to fix it, else the error."""
        from . import key_trouble

        return key_trouble.said(self, key_trouble.ELEVENLABS, doing) or str(self)[:200]

    def button(self) -> dict | None:
        from . import key_trouble

        return key_trouble.button(self, key_trouble.ELEVENLABS)


def _body(text: str):
    """ElevenLabs' answer as JSON where it is JSON (``{"detail": {"status": "quota_exceeded", ...}}``)."""
    try:
        import json

        got = json.loads(text)
    except ValueError:
        return text
    if isinstance(got, dict) and isinstance(got.get("detail"), dict):
        return {"error": got["detail"]}
    return got


# "[background noise]", "[clicking]", "[sniffs]". The transcriber labels sounds
# it heard but could not turn into words. They are not something a person said,
# and passing one on as if it were makes the assistant answer a cough.
_EVENT_TAG = re.compile(r"\[[^\]]{1,40}\]")


def words_only(text: str) -> str:
    """The transcript with sound labels removed. Empty if there were no words."""
    if not text:
        return ""
    stripped = _EVENT_TAG.sub(" ", text)
    stripped = " ".join(stripped.split())
    # A stray bit of punctuation left behind by a removed tag is not speech.
    if not any(ch.isalnum() for ch in stripped):
        return ""
    return stripped
