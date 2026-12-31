"""The ears for a finished recording: one upload, and its words back.

The fallback for when the live socket (`speech_live.py`) will not open, and the way a voice note
is read. The WAV header a raw recording needs for the upload is here too.
"""
from __future__ import annotations

import struct
import time

import httpx

from .speech_common import SpeechError, _body, api, log, words_only


class Ears:
    """Speech to text."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=8.0))

    @property
    def ready(self) -> bool:
        return bool(self.cfg.elevenlabs_api_key)

    async def transcribe(self, pcm: bytes, sample_rate: int | None = None, *, private: bool = False) -> str:
        """`private`: the words are nobody's but the speaker's (a dream), so none of them reach the log."""
        if not self.ready:
            raise SpeechError("No ElevenLabs key configured.")
        if len(pcm) < 3200:  # under 100ms at 16kHz: a click, not a sentence
            return ""
        wav = pcm_to_wav(pcm, sample_rate or self.cfg.mic_sample_rate)
        started = time.monotonic()
        text = await self._words_of("speech.wav", wav, "audio/wav")
        log.info(
            "stt(batch) %.1fs audio in %dms -> %r",
            len(pcm) / 2 / (sample_rate or self.cfg.mic_sample_rate),
            int((time.monotonic() - started) * 1000),
            "(private)" if private else text[:80],
        )
        return text

    async def transcribe_file(self, data: bytes, name: str, media_type: str) -> str:
        """A recording as it came, in whatever format it came in, as words.

        A voice note from Telegram is Ogg Opus (`rouh/telegram_chat.py`), and
        the same endpoint reads it as it is, so it is handed over untouched
        rather than decoded here.
        """
        if not self.ready:
            raise SpeechError("No ElevenLabs key configured.")
        if not data:
            return ""
        started = time.monotonic()
        text = await self._words_of(name, data, media_type or "application/octet-stream")
        log.info("stt(file) %s of %d bytes in %dms -> %r", media_type, len(data),
                 int((time.monotonic() - started) * 1000), text[:80])
        return text

    async def _words_of(self, name: str, data: bytes, media_type: str) -> str:
        files = {"file": (name, data, media_type)}
        # tag_audio_events defaults on, which is how a cough became a message.
        form = {"model_id": self.cfg.stt_model, "tag_audio_events": "false"}
        headers = {"xi-api-key": self.cfg.elevenlabs_api_key}
        r = await self._client.post(
            f"{api()}/speech-to-text", files=files, data=form, headers=headers
        )
        if r.status_code >= 400:
            raise SpeechError(f"Transcription failed ({r.status_code}): {r.text[:300]}",
                              r.status_code, _body(r.text[:2000]))
        return words_only((r.json().get("text") or "").strip())

    async def aclose(self) -> None:
        await self._client.aclose()


def pcm_to_wav(pcm: bytes, sample_rate: int, channels: int = 1, width: int = 2) -> bytes:
    """Wrap raw PCM in a WAV header.

    Written by hand rather than with the `wave` module because that wants a
    seekable file and this is one 44-byte header we already know the shape of.
    """
    block_align = channels * width
    byte_rate = sample_rate * block_align
    header = b"".join(
        [
            b"RIFF",
            struct.pack("<I", 36 + len(pcm)),
            b"WAVEfmt ",
            struct.pack("<IHHIIHH", 16, 1, channels, sample_rate, byte_rate, block_align, width * 8),
            b"data",
            struct.pack("<I", len(pcm)),
        ]
    )
    return header + pcm
