"""The mouth: text to speech, one streamed request a sentence (`rouh/speech.py` says why)."""
from __future__ import annotations

import time
from typing import AsyncIterator

import httpx

from .speech_common import SpeechError, _body, api, log


def tunes_latency(model: str) -> bool:
    """Whether ElevenLabs takes `optimize_streaming_latency` for this model.

    The v4 models refuse the request outright (400 unsupported_model) when it is
    sent, so it goes only to the older ones, Flash and Turbo v2 among them.
    """
    return not (model or "").startswith("eleven_v4")


class Voice:
    """Text to speech."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=8.0))

    @property
    def ready(self) -> bool:
        return bool(self.cfg.elevenlabs_api_key and self.cfg.voice_id)

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        """Yield raw PCM16 mono at the configured rate for one sentence."""
        if not self.ready:
            raise SpeechError("No ElevenLabs key or voice id configured.")
        text = text.strip()
        if not text:
            return
        url = f"{api()}/text-to-speech/{self.cfg.voice_id}/stream"
        params = {"output_format": f"pcm_{self.cfg.tts_sample_rate}"}
        if tunes_latency(self.cfg.tts_model):
            params["optimize_streaming_latency"] = "3"
        body = {
            "text": text,
            "model_id": self.cfg.tts_model,
            "voice_settings": {"stability": 0.4, "similarity_boost": 0.75, "speed": 1.0},
        }
        headers = {"xi-api-key": self.cfg.elevenlabs_api_key, "accept": "audio/pcm"}
        started = time.monotonic()
        first = True
        async with self._client.stream(
            "POST", url, params=params, json=body, headers=headers
        ) as resp:
            if resp.status_code >= 400:
                detail = (await resp.aread()).decode("utf-8", "replace")[:300]
                raise SpeechError(f"Speech synthesis failed ({resp.status_code}): {detail}",
                                  resp.status_code, _body(detail))
            async for chunk in resp.aiter_bytes(4096):
                if first:
                    log.info("tts first byte in %dms", int((time.monotonic() - started) * 1000))
                    first = False
                if chunk:
                    yield chunk

    async def voices(self) -> list[dict]:
        headers = {"xi-api-key": self.cfg.elevenlabs_api_key}
        r = await self._client.get(f"{api()}/voices", headers=headers)
        r.raise_for_status()
        return [
            {"voice_id": v["voice_id"], "name": v.get("name")}
            for v in r.json().get("voices", [])
        ]

    async def aclose(self) -> None:
        await self._client.aclose()
