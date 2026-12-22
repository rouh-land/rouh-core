"""The ears while somebody is still talking: one websocket for each utterance, and its life.

Opening, the audio that arrives before it is open, the partial words, the commit and the close.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import time
import urllib.parse

from .speech_common import SpeechError, log, words_only


class LiveEars:
    """Speech to text over a websocket, transcribing while the person is talking.

    The socket is opened the moment speech starts, which costs nothing because
    the person is still mid-sentence, and by the time they stop the words are
    already transcribed. That removes most of the pause between the end of a
    question and the start of the answer - the single most noticeable delay in
    a spoken assistant.

    Two settings here are not optional and were both learned the hard way:

    - `include_language_detection=true`. Without it the session silently assumes
      English and any Bulgarian comes back as an empty string. Not an error, just
      nothing.
    - `commit_strategy=manual`. The browser already decides when a turn ended.
      Letting the server decide as well means two voice detectors disagreeing,
      and the turn ends twice or not at all.
    """

    URL = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"

    def __init__(self, cfg, heard=None):
        self.cfg = cfg
        # The names this Rouh answers to for the person speaking (`birth.heard_names`): "Rouh",
        # its own name and the nickname they gave it, said to the transcriber with the product's
        # own words so a nickname is heard as itself. Read as the socket opens; never raises.
        self.heard = heard
        self._ws = None
        self._reader: asyncio.Task | None = None
        # Audio that arrived before the socket finished opening. Opening takes
        # 250 to 550 milliseconds, which is the first words of a sentence.
        # Dropping them was not a silent failure, it was worse: a short
        # Bulgarian question with its opening cut off was transcribed as
        # Russian, and answered in Russian, with no error anywhere.
        self._pending: list[bytes] = []
        self._failed = False
        # Did the socket do its job? Empty-because-silence and
        # empty-because-broken need different answers, and only this can tell
        # them apart. Treating silence as a failure is what made every quiet
        # moment fall through to the batch transcriber and come back as
        # "[background noise]", which was then answered as if it were speech.
        self.worked = False
        self.partial = ""
        self.final: asyncio.Future | None = None

    @property
    def ready(self) -> bool:
        return bool(self.cfg.elevenlabs_api_key)

    @property
    def live(self) -> bool:
        return self._ws is not None

    async def open(self, on_partial=None) -> None:
        import websockets

        # A language hint rather than pure detection. Bulgarian and Russian are
        # both Cyrillic and close enough that a short clip can go either way;
        # naming the two languages this assistant is actually spoken to removes
        # the choice. Leave the list empty to fall back to open detection.
        params = (
            f"?model_id={self.cfg.stt_realtime_model}"
            f"&audio_format=pcm_{self.cfg.mic_sample_rate}"
            "&include_language_detection=true"
            "&commit_strategy=manual"
        )
        if self.cfg.stt_language:
            params += f"&language_code={self.cfg.stt_language}"
            if self.cfg.stt_secondary_languages:
                params += f"&secondary_languages={self.cfg.stt_secondary_languages}"
        terms = [t.strip()[:20] for t in (self.cfg.stt_keyterms or "").split(",") if t.strip()]
        if self.heard is not None:
            try:
                names = await asyncio.to_thread(self.heard)
            except Exception:  # noqa: BLE001 - the product's own words are still said
                names = []
            terms = list(dict.fromkeys([n.strip()[:20] for n in names if n.strip()] + terms))
        for term in terms[:50]:
            params += f"&keyterms={urllib.parse.quote(term)}"

        self.partial = ""
        self.final = asyncio.get_running_loop().create_future()
        try:
            self._ws = await asyncio.wait_for(
                websockets.connect(
                    self.URL + params,
                    additional_headers={"xi-api-key": self.cfg.elevenlabs_api_key},
                    max_size=4 * 1024 * 1024,
                    ping_interval=20,
                ),
                timeout=8,
            )
        except Exception:
            self._failed = True
            raise
        self._reader = asyncio.create_task(self._read(on_partial))
        # Everything said while we were connecting, in order, before anything new.
        pending, self._pending = self._pending, []
        for chunk in pending:
            await self._raw_send(chunk, False)

    async def _read(self, on_partial) -> None:
        try:
            async for raw in self._ws:
                try:
                    msg = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                kind = msg.get("message_type") or msg.get("type")
                if kind == "partial_transcript":
                    self.partial = words_only((msg.get("text") or "").strip())
                    if on_partial and self.partial:
                        await on_partial(self.partial)
                elif kind == "committed_transcript":
                    text = words_only((msg.get("text") or "").strip())
                    self.worked = True
                    if self.final and not self.final.done():
                        self.final.set_result(text)
                elif kind in _STT_ERRORS:
                    detail = msg.get("message") or msg.get("error") or kind
                    log.warning("realtime stt error: %s", detail)
                    if self.final and not self.final.done():
                        self.final.set_exception(SpeechError(f"Transcription: {detail}"))
        except Exception as exc:
            if self.final and not self.final.done():
                self.final.set_exception(SpeechError(str(exc)))

    # At 16 kHz this is 30 seconds, which is longer than any single utterance
    # and stops a socket that never opens from growing without limit.
    MAX_PENDING_BYTES = 16000 * 2 * 30

    async def send(self, pcm: bytes, commit: bool = False) -> None:
        if self._ws is None:
            if self._failed:
                return
            if sum(len(c) for c in self._pending) < self.MAX_PENDING_BYTES:
                self._pending.append(pcm)
            return
        await self._raw_send(pcm, commit)

    async def _raw_send(self, pcm: bytes, commit: bool) -> None:
        await self._ws.send(
            json.dumps(
                {
                    "message_type": "input_audio_chunk",
                    "audio_base_64": base64.b64encode(pcm).decode("ascii"),
                    "commit": commit,
                }
            )
        )

    async def finish(self, timeout: float = 6.0) -> str:
        """Commit, wait for the final transcript, and close."""
        started = time.monotonic()
        try:
            if self._ws is None:
                log.info("stt(realtime) socket never opened; partial %r", self.partial[:60])
                return self.partial
            # Flush whatever was buffered during the connect, then commit.
            pending, self._pending = self._pending, []
            for chunk in pending:
                await self._raw_send(chunk, False)
            await self._raw_send(b"\x00\x00", True)
            text = await asyncio.wait_for(self.final, timeout=timeout)
            log.info(
                "stt(realtime) committed in %dms -> %r",
                int((time.monotonic() - started) * 1000), text[:80],
            )
            return text
        except asyncio.TimeoutError:
            log.warning("realtime stt did not commit in time; using the last partial")
            return self.partial
        finally:
            await self.close()

    async def close(self) -> None:
        if self._reader and not self._reader.done():
            self._reader.cancel()
        if self._ws is not None:
            with contextlib.suppress(Exception):
                await self._ws.close()
        self._ws = None
        self._reader = None


_STT_ERRORS = {
    "auth_error", "quota_exceeded", "rate_limited", "commit_throttled",
    "queue_overflow", "resource_exhausted", "session_time_limit_exceeded",
    "chunk_size_exceeded", "insufficient_audio_activity", "transcriber_error",
    "input_error", "invalid_request", "unaccepted_terms", "error",
}
