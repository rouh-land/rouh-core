"""Ears and mouth.

**Mouth.** One HTTP request per sentence to ElevenLabs, streaming the audio back
as it is produced. The websocket endpoint exists and shaves off a little more,
but it adds a connection to keep alive, a flush protocol to get right and a
failure mode where the socket dies mid-sentence and the person hears half a
word. Since the brain already hands over whole sentences, a streamed request per
sentence gets most of the benefit for a fraction of the ways it can break.

**Ears.** Two implementations. `LiveEars` streams the microphone to a websocket
while the person is still speaking, so the transcript is ready the moment they
stop; that is the normal path and it removes roughly seven tenths of a second
from every spoken turn. `Ears` uploads the finished utterance in one request and
is the fallback for when the socket will not open.

Audio is PCM throughout. No MP3 anywhere, because decoding it in the browser
costs a frame of latency per chunk and the saving does not matter on a link that
is already carrying a voice.

This module is the door to all of it: the address, the setup's words, and every name the rest of
Rouh imports. `Voice` lives in `speech_output.py`, `Ears` in `speech_input.py`, `LiveEars` in
`speech_live.py`, and what they share in `speech_common.py`.
"""
from __future__ import annotations

import os

from .speech_common import SpeechError, _body, _EVENT_TAG, log, words_only  # noqa: F401 - named here for the rest
from .speech_input import Ears, pcm_to_wav  # noqa: F401
from .speech_live import _STT_ERRORS, LiveEars  # noqa: F401
from .speech_output import Voice, tunes_latency  # noqa: F401

#: Where ElevenLabs is. Overridable for the same reason `ANTHROPIC_BASE_URL`
#: is: a test that points this at `rouh.testing.fake_voice` exercises
#: speech unchanged - the same request, the same streaming, the same bytes
#: arriving at the page - while spending nothing and reaching no network. It
#: is never set on the server, so the default is what runs in production.
#: The trailing slash is taken off because every use of it appends a path with
#: one of its own, and a base url copied out of a browser usually carries one.
API = (os.environ.get("ELEVENLABS_BASE_URL")
       or "https://api.elevenlabs.io/v1").rstrip("/")


#: What the voice popup and the setup's voice step say while there is no ElevenLabs key (task 98,
#: gap G13, Petar, 25 November 2026: "add info about elevenlabs in the voice popup with prompt to set
#: it up"). One set of words for both, so the two never disagree. Prices from elevenlabs.io/pricing/api,
#: 25 November 2026.
SETUP_WORDS = {
    "head": "Voice is not set up yet",
    "said": "To talk to Rouh out loud and hear its answers, Rouh needs an ElevenLabs key. ElevenLabs is "
            "the company that turns your speech into words and reads Rouh's answers aloud.",
    "cost": "Its free plan gives about 10 minutes of Rouh speaking a month. Paid plans start at $6 a month "
            "for about 75 minutes, and hearing you costs about 20 cents an hour of talking. Typing always "
            "works, with no key.",
    "button": "Set up voice",
    "href": "/anatomy/connections/keys",
}


def setup_words() -> dict:
    return dict(SETUP_WORDS)
