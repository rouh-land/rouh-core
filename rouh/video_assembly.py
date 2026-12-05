"""One finished video from the clips, pictures, music and voice-over in a chat.

Petar, 5 December 2026: "Assembly: combine clips, music and voice into one video. This is the
most work, and only worth it if Rouh users actually make videos." So this is the lean version:
one tool (`make_video` in `rouh/tools.py`) and this file, with no page of its own.

What goes in
------------

- **Clips and pictures**, in the order given: any video file in the chat (one the person attached,
  or one a video model made), and any picture, which is held on screen for a few seconds. Each is
  fitted into one frame size, with black bars rather than cropping, at 30 frames a second.
- **Music**, optionally: an audio file in the chat. It loops if it is shorter than the video, sits
  under everything else, and fades in and out. Rouh's other music is Spotify's, which may only be
  played, never put into a file, so it cannot be used here.
- **A voice-over**, optionally: words said in Rouh's own voice (the ElevenLabs voice every spoken
  answer has, `speech.Voice`, cut into sentences as `read_aloud` does), or an audio file in the
  chat. When it is longer than the pictures, the last frame is held until it ends.
- **The clips' own sound** stays, unless asked otherwise.

What comes out is one MP4 (H.264 and AAC, the one pair every browser and phone plays), kept in the
chat's files like a picture Rouh drew, with `made` saying what it was made from.

Where ffmpeg comes from
-----------------------

ffmpeg does the work. The base image has none, and a landed change never installs a library, so
the first video a Rouh makes installs the pinned `imageio-ffmpeg` (a Python package that carries
a static ffmpeg) into its extra environment with the protected core's `rouh-extra-pip`, the one
sanctioned place for a library a gene adds (`deploy/container/README.md`). A machine with its own
ffmpeg on the PATH, or `ROUH_FFMPEG` naming one, uses that instead and installs nothing.
"""
from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field

log = logging.getLogger("rouh.video_assembly")

#: The package that carries ffmpeg, installed into /extra the first time a video is made.
PACKAGE = "imageio-ffmpeg==0.6.0"
#: The most pieces one video is made of, and the longest it may run.
MOST_PIECES = 40
MOST_SECONDS = 15 * 60
#: How long a picture is held on screen when nothing says otherwise.
PICTURE_SECONDS = 3.0
#: The longest one assembly may take before it is stopped.
TIMEOUT = 30 * 60
FPS = 30
SIZES = {"wide": (1920, 1080), "tall": (1080, 1920), "square": (1080, 1080)}
#: The voice-over starts this far in, so the first word is not on the first frame.
VOICE_LEAD = 0.5
_install_lock = threading.Lock()


class VideoFailed(Exception):
    """A video could not be made, and `said` is the sentence the person reads."""

    def __init__(self, said: str) -> None:
        super().__init__(said)
        self.said = said


# --------------------------------------------------------------------------
# ffmpeg
# --------------------------------------------------------------------------

def _extra_site() -> str:
    py = f"python{sys.version_info[0]}.{sys.version_info[1]}"
    return os.path.join(os.environ.get("ROUH_EXTRA", "/extra"), py, "lib", py, "site-packages")


def _from_package() -> str:
    with contextlib.suppress(Exception):
        importlib.invalidate_caches()
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.isfile(exe):
            return exe
    return ""


def _installer() -> str:
    for one in (os.environ.get("ROUH_EXTRA_PIP", ""),
                os.path.join(os.environ.get("ROUH_GUARD_BIN", "/opt/rouh-guard/bin"), "rouh-extra-pip"),
                shutil.which("rouh-extra-pip") or ""):
        if one and os.path.isfile(one) and os.access(one, os.X_OK):
            return one
    return ""


def ffmpeg(install: bool = True) -> str:
    """The ffmpeg to run: ROUH_FFMPEG, the PATH's, the package's, or the package installed now.

    Raises VideoFailed when there is none and none can be put in place.
    """
    named = os.environ.get("ROUH_FFMPEG", "")
    if named and os.path.isfile(named):
        return named
    found = shutil.which("ffmpeg") or _from_package()
    if found or not install:
        if not found:
            raise VideoFailed("There is no ffmpeg here, so a video cannot be put together.")
        return found
    with _install_lock:
        found = _from_package()
        if found:
            return found
        tool = _installer()
        if not tool:
            raise VideoFailed("There is no ffmpeg on this machine, so a video cannot be put together. "
                              f"Install ffmpeg, or the Python package {PACKAGE}, and ask again.")
        log.info("installing %s into the extra environment for the first video", PACKAGE)
        try:
            r = subprocess.run([tool, "install", PACKAGE], capture_output=True, text=True, timeout=900)
        except subprocess.TimeoutExpired as exc:
            raise VideoFailed("Putting ffmpeg in place took too long. Ask again in a minute.") from exc
        if r.returncode:
            said = (r.stderr or r.stdout or "").strip().splitlines()
            log.warning("installing %s failed: %s", PACKAGE, "\n".join(said[-5:]))
            raise VideoFailed("ffmpeg could not be put in place, so no video was made"
                              + (f": {said[-1][:200]}" if said else "."))
        where = _extra_site()
        if os.path.isdir(where) and where not in sys.path:
            site.addsitedir(where)
        found = _from_package()
        if not found:
            raise VideoFailed("ffmpeg was installed and still could not be found. Ask again after Rouh restarts.")
        return found


# --------------------------------------------------------------------------
# What goes in
# --------------------------------------------------------------------------

@dataclass
class Piece:
    """One clip or picture, in the order it is shown."""
    path: str
    name: str = ""
    picture: bool = False
    seconds: float = 0.0          # a clip's own length, or how long a picture is held
    sound: bool = False           # whether a clip has a sound track
    width: int = 0
    height: int = 0


@dataclass
class Plan:
    pieces: list[Piece]
    music: str = ""
    voice: str = ""               # an audio file: the voice-over, said or given
    voice_seconds: float = 0.0
    music_volume: float = -1.0    # below zero: chosen by whether there is a voice-over
    clip_sound: bool = True
    shape: str = ""               # wide, tall, square, or "" for the first piece's own
    fades: bool = True
    notes: list[str] = field(default_factory=list)


_DURATION = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO = re.compile(r"Stream #\S+.*?Video:.*?(\d{2,5})x(\d{2,5})")
_AUDIO = re.compile(r"Stream #\S+.*?Audio:")


def probe(exe: str, path: str) -> dict:
    """What ffmpeg says a file holds: its length, its frame size, and whether it has sound."""
    try:
        r = subprocess.run([exe, "-hide_banner", "-nostdin", "-i", path], capture_output=True,
                           text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return {}
    text = r.stderr or ""
    out: dict = {"sound": bool(_AUDIO.search(text)), "video": False}
    if m := _DURATION.search(text):
        out["seconds"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    if m := _VIDEO.search(text):
        out.update(video=True, width=int(m.group(1)), height=int(m.group(2)))
    return out


def _size(plan: Plan) -> tuple[int, int]:
    if plan.shape in SIZES:
        return SIZES[plan.shape]
    first = next((p for p in plan.pieces if p.width and p.height), None)
    if first is None:
        return SIZES["wide"]
    w, h = first.width, first.height
    scale = min(1.0, 1920 / max(w, h))
    w, h = int(w * scale), int(h * scale)
    return max(2, w - w % 2), max(2, h - h % 2)


def _seconds(value: float) -> str:
    return f"{max(0.0, value):.3f}"


def command(exe: str, plan: Plan, out: str) -> tuple[list[str], float]:
    """The ffmpeg command that makes the video, and how long the video runs."""
    width, height = _size(plan)
    args = [exe, "-hide_banner", "-nostdin", "-y", "-loglevel", "error"]
    filters: list[str] = []
    pairs = ""
    total = 0.0
    for i, piece in enumerate(plan.pieces):
        if piece.picture:
            args += ["-loop", "1", "-framerate", str(FPS), "-t", _seconds(piece.seconds), "-i", piece.path]
        else:
            args += ["-i", piece.path]
        filters.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={FPS},format=yuv420p,"
            f"trim=duration={_seconds(piece.seconds)},setpts=PTS-STARTPTS[v{i}]")
        if piece.sound and plan.clip_sound and not piece.picture:
            filters.append(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                           f"atrim=duration={_seconds(piece.seconds)},asetpts=PTS-STARTPTS,"
                           f"apad=whole_dur={_seconds(piece.seconds)}[a{i}]")
        else:
            filters.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={_seconds(piece.seconds)}[a{i}]")
        pairs += f"[v{i}][a{i}]"
        total += piece.seconds
    n = len(plan.pieces)
    filters.append(f"{pairs}concat=n={n}:v=1:a=1[vcat][acat]")
    # A voice-over longer than the pictures holds the last frame until it ends.
    hold = max(0.0, (VOICE_LEAD + plan.voice_seconds + 0.5) - total) if plan.voice else 0.0
    length = total + hold
    if hold:
        filters.append(f"[vcat]tpad=stop_mode=clone:stop_duration={_seconds(hold)}[vlong]")
        filters.append(f"[acat]apad=whole_dur={_seconds(length)}[along]")
        vlast, alast = "[vlong]", "[along]"
    else:
        vlast, alast = "[vcat]", "[acat]"
    if plan.fades and length > 2:
        filters.append(f"{vlast}fade=t=in:st=0:d=0.5,fade=t=out:st={_seconds(length - 0.6)}:d=0.6[vout]")
        vlast = "[vout]"
    mix = [alast]
    index = n
    if plan.voice:
        args += ["-i", plan.voice]
        lead = int(VOICE_LEAD * 1000)
        filters.append(f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                       f"adelay={lead}|{lead}[voice]")
        mix.append("[voice]")
        index += 1
    if plan.music:
        volume = plan.music_volume if plan.music_volume >= 0 else (0.25 if plan.voice else 0.8)
        args += ["-stream_loop", "-1", "-i", plan.music]
        out_at = max(0.0, length - 2.0)
        filters.append(f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                       f"atrim=duration={_seconds(length)},asetpts=PTS-STARTPTS,volume={volume:.2f},"
                       f"afade=t=in:st=0:d=1,afade=t=out:st={_seconds(out_at)}:d=2[music]")
        mix.append("[music]")
        index += 1
    if len(mix) > 1:
        filters.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,"
                       f"alimiter=limit=0.95[aout]")
        alast = "[aout]"
    args += ["-filter_complex", ";".join(filters), "-map", vlast, "-map", alast,
             "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
             "-t", _seconds(length), out]
    return args, length


def assemble(plan: Plan, out: str, *, exe: str = "") -> float:
    """Make the video at `out`, and say how long it runs. Raises VideoFailed."""
    if not plan.pieces:
        raise VideoFailed("There are no clips or pictures to put into a video.")
    if len(plan.pieces) > MOST_PIECES:
        raise VideoFailed(f"A video is made of at most {MOST_PIECES} clips and pictures.")
    exe = exe or ffmpeg()
    for piece in plan.pieces:
        seen = probe(exe, piece.path)
        if not seen.get("video"):
            raise VideoFailed(f"{piece.name or 'One of the files'} is not a clip or a picture ffmpeg can read.")
        piece.width, piece.height = seen.get("width", 0), seen.get("height", 0)
        if piece.picture:
            piece.seconds = piece.seconds or PICTURE_SECONDS
        else:
            piece.seconds = float(seen.get("seconds") or 0.0)
            piece.sound = bool(seen.get("sound"))
            if piece.seconds <= 0:
                raise VideoFailed(f"{piece.name or 'One of the clips'} has no length ffmpeg can read.")
    for what, path in (("music", plan.music), ("voice-over", plan.voice)):
        if path:
            seen = probe(exe, path)
            if not seen.get("sound"):
                raise VideoFailed(f"The {what} file has no sound ffmpeg can read.")
            if what == "voice-over":
                plan.voice_seconds = float(seen.get("seconds") or plan.voice_seconds or 0.0)
    args, length = command(exe, plan, out)
    if length > MOST_SECONDS:
        raise VideoFailed(f"That would run {length / 60:.0f} minutes; a video here is at most "
                          f"{MOST_SECONDS // 60} minutes.")
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise VideoFailed("Putting the video together took too long, so it was stopped.") from exc
    if r.returncode or not os.path.isfile(out) or os.path.getsize(out) == 0:
        said = (r.stderr or "").strip().splitlines()
        log.warning("ffmpeg failed (%s): %s", r.returncode, "\n".join(said[-8:]))
        raise VideoFailed("ffmpeg could not put the video together"
                          + (f": {said[-1][:200]}" if said else "."))
    return length


# --------------------------------------------------------------------------
# In a chat
# --------------------------------------------------------------------------

def _kind(record: dict) -> str:
    media = str(record.get("media_type") or "")
    return media.split("/", 1)[0] if "/" in media else ""


def find(records: list[dict], wanted: str, kinds: tuple[str, ...]) -> dict | None:
    """One file of the chat by its id, its exact name, or a part of its name, newest first."""
    wanted = str(wanted or "").strip()
    mine = [r for r in records if _kind(r) in kinds]
    for r in reversed(mine):
        if wanted in (r.get("id"), r.get("name")):
            return r
    low = wanted.lower()
    return next((r for r in reversed(mine) if low and low in str(r.get("name") or "").lower()), None)


async def voice_over(text: str, cfg, into: str) -> float:
    """The words said in Rouh's own voice, written to `into` as a WAV; how long it runs."""
    from . import read_aloud, speech

    voice = speech.Voice(cfg)
    if not voice.ready:
        raise VideoFailed("There is no voice set up (an ElevenLabs key and voice), so the words "
                          "cannot be said. Attach a recording for the voice-over instead.")
    pcm = bytearray()
    try:
        async for chunk in read_aloud.stream(text, voice):
            pcm.extend(chunk)
    except speech.SpeechError as exc:
        raise VideoFailed(f"The voice-over could not be said: {exc}") from exc
    finally:
        with contextlib.suppress(Exception):
            await voice.aclose()
    if not pcm:
        raise VideoFailed("The voice-over came back silent.")
    rate = int(cfg.tts_sample_rate)
    with open(into, "wb") as fh:
        fh.write(speech.pcm_to_wav(bytes(pcm), rate))
    return len(pcm) / (2 * rate)


def file_name(title: str) -> str:
    words = re.sub(r"[^\w\s-]", "", str(title or "")).strip()
    words = re.sub(r"\s+", " ", words)[:60].strip() or "Video"
    return f"{words}.mp4"


async def make(args: dict, cfg, *, store, chat: str) -> dict:
    """Make one video from a tool's arguments, keep it in the chat, and return its record.

    `args`: clips (ids or names, in order; all the chat's clips when left out), picture_seconds,
    music (an audio file), voice_over (words) or voice_file (an audio file), music_volume,
    clip_sound, shape, title.
    """
    records = await asyncio.to_thread(store.listing, chat)
    wanted = [str(x) for x in (args.get("clips") or []) if str(x).strip()]
    pieces: list[Piece] = []
    if wanted:
        for one in wanted:
            r = find(records, one, ("video", "image"))
            if r is None:
                raise VideoFailed(f"There is no clip or picture called {one} in this chat.")
            pieces.append(Piece(path=r["path"], name=r.get("name") or "", picture=_kind(r) == "image"))
    else:
        pieces = [Piece(path=r["path"], name=r.get("name") or "") for r in records if _kind(r) == "video"]
        if not pieces:
            raise VideoFailed("There are no clips in this chat to put together. Attach them, "
                              "or name the pictures to use.")
    hold = args.get("picture_seconds")
    for p in pieces:
        if p.picture and isinstance(hold, (int, float)) and not isinstance(hold, bool):
            p.seconds = min(60.0, max(0.5, float(hold)))
    plan = Plan(pieces=pieces, clip_sound=args.get("clip_sound") is not False,
                shape=str(args.get("shape") or "") if args.get("shape") in SIZES else "")
    vol = args.get("music_volume")
    if isinstance(vol, (int, float)) and not isinstance(vol, bool):
        plan.music_volume = min(1.0, max(0.0, float(vol)))
    music = None
    if args.get("music"):
        music = find(records, str(args["music"]), ("audio", "video"))
        if music is None:
            raise VideoFailed(f"There is no music called {args['music']} in this chat. Attach the "
                              "audio file first.")
        plan.music = music["path"]
    said = str(args.get("voice_over") or "").strip()
    given = None
    if args.get("voice_file"):
        given = find(records, str(args["voice_file"]), ("audio",))
        if given is None:
            raise VideoFailed(f"There is no recording called {args['voice_file']} in this chat.")
        plan.voice = given["path"]
    exe = await asyncio.to_thread(ffmpeg)
    with tempfile.TemporaryDirectory(prefix="rouh-video-") as work:
        if said and not plan.voice:
            plan.voice = os.path.join(work, "voice.wav")
            plan.voice_seconds = await voice_over(said, cfg, plan.voice)
        out = os.path.join(work, "video.mp4")
        length = await asyncio.to_thread(assemble, plan, out, exe=exe)
        with open(out, "rb") as fh:
            data = fh.read()
    title = str(args.get("title") or "").strip()
    made = {"kind": "video", "seconds": round(length, 2),
            "from": [p.name for p in pieces][:MOST_PIECES],
            "music": (music or {}).get("name", ""),
            "voice": "said" if said and not given else (given or {}).get("name", ""),
            "words": said[:2000]}
    return await asyncio.to_thread(store.save, chat, file_name(title or "Video"), data, "video/mp4",
                                   made=made)


__all__ = ["MOST_PIECES", "MOST_SECONDS", "PACKAGE", "Piece", "Plan", "VideoFailed", "assemble",
           "command", "ffmpeg", "file_name", "find", "make", "probe", "voice_over"]
