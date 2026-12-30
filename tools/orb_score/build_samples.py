# SPDX-License-Identifier: Apache-2.0
"""Build the instruments of the orb's own music, `rouh/static/orb_score/`.

Rouh's own piece for the open orb (`rouh/static/app/orb_score.js`) is played on
real recordings: a soft upright piano, a harp, violin, viola and cello sections,
a contrabass and a French horn. All of them come from the Versilian Community
Sample Library, VSCO 2 Community Edition, CC0 1.0 (public domain dedication),
pinned to one commit, as the Cornfield Chase arrangement's are
(`tools/orb_cornfield/build_samples.py`, whose download and MP3 writing this
uses).

What makes these sound played rather than looped: a held note is kept for up to
six seconds before it repeats, longer than the piece holds almost any, and its
loop is crossfaded over a whole second; every recording's true pitch is measured
and written down to the cent, so the instruments are in tune with each other;
the quiet takes are used, whose tone is the warm one; and the room's hum under
a struck or plucked note is taken out, which a soft note turned up would bring
with it.

    python3 -m venv /tmp/os && /tmp/os/bin/pip install numpy soundfile lameenc
    /tmp/os/bin/python tools/orb_score/build_samples.py [--raw <folder of wavs>]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import tempfile

import numpy as np
import soundfile as sf

_spec = importlib.util.spec_from_file_location(
    "orb_cornfield_samples", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "orb_cornfield", "build_samples.py"))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

RATE = 32000
#: Held notes: the loop's start and its longest end, the crossfade into the start, seconds.
LOOP_FROM, LOOP_TO, XFADE, TAIL = 1.6, 6.0, 1.0, 0.15
RMS = 0.12


def _notes(pattern: str, names: str) -> list[str]:
    return [pattern.format(n) for n in names.split()]


#: Each instrument: its files, whether it is held, and how long a ringing one is kept, seconds.
INSTRUMENTS = {
    "piano": {"hold": False, "keep": 5.0, "notes": _notes("Keys/Upright Piano/Player_dyn2_rr1_{}.wav", "008 012 016 020 024 028 032")},
    "harp": {"hold": False, "keep": 4.0, "notes": _notes("Strings/Harp/KSHarp_{}_mf.wav", "D2 A2 E3 B3 F4 C5 G5")},
    "violins": {"hold": True, "notes": _notes("Strings/Violin Section/susVib/VlnEns_susVib_{}_v1.wav", "D3 A3 E4 B4")},
    "violas": {"hold": True, "notes": _notes("Strings/Viola Section/susvib/ViolaEns_susvib_{}_v1_1.wav", "G2 D3 A3")},
    "cellos": {"hold": True, "notes": _notes("Strings/Cello Section/susvib/susvib_{}_v1_1.wav", "G1 D2 A2 E3 B3")},
    "basses": {"hold": True, "notes": _notes("Strings/Solo Contrabass/SusVib/BKCtbss_SusVib_{}_v1_rr1.wav", "F#0 C1 F#1")},
    "horn": {"hold": True, "notes": _notes("Brass/F Horn/sus/MOHorn_sus_{}_v1_1.wav", "G1 D2 A2")},
}


def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """By the spectrum, so nothing above what the new rate can hold folds back as a hiss."""
    n = int(round(len(x) * dst / src))
    spec = np.fft.rfft(x)[: n // 2 + 1]
    edge = int(len(spec) * 0.04)
    spec[-edge:] *= np.linspace(1, 0, edge)
    return np.fft.irfft(spec, n) * n / len(x)


def pitch(x: np.ndarray, near: float | None = None) -> float:
    """The note a recording sounds, as MIDI with its cents, from the steady part of it."""
    part = x[int(0.4 * RATE): int(2.0 * RATE)]
    part = part * np.hanning(len(part))
    spec = np.abs(np.fft.rfft(part, 1 << 19))
    ac = np.fft.irfft(spec ** 2)[: RATE // 25]
    lo = RATE // 1700
    peaks = [i for i in range(lo, len(ac) - 1) if ac[i] > ac[i - 1] and ac[i] >= ac[i + 1]]
    top = max(ac[i] for i in peaks)
    lag = next(i for i in peaks if ac[i] > 0.86 * top)
    # Sharpened on the spectrum: the strongest line within a quarter tone of the first few partials.
    f0, best = RATE / lag, []
    for k in (1, 2, 3, 4):
        a, b = (int(f0 * k * m / RATE * (1 << 19)) for m in (0.975, 1.026))
        i = a + int(np.argmax(spec[a:b]))
        best.append((spec[i], i * RATE / (1 << 19) / k))
    w = sum(p for p, _ in best)
    return 69 + 12 * float(np.log2(sum(p * f for p, f in best) / w / 440))


def clean(x: np.ndarray, midi: float) -> np.ndarray:
    """The room taken out from under and between the note's own tones: everything well under its
    lowest tone goes, and so does the haze between its partials, whose level the recording's
    own quietest bins say (a spectral gate, softly, a tenth of a second at a time)."""
    f0 = 440 * 2 ** ((midi - 69) / 12)
    n, hop = 4096, 1024
    win = np.hanning(n + 1)[:-1]
    pad = np.concatenate([np.zeros(n), x, np.zeros(n)])
    freqs = np.fft.rfftfreq(n, 1 / RATE)
    low = np.clip((freqs / f0 - 0.6) / 0.25, 0, 1)
    frames = np.array([np.fft.rfft(pad[i: i + n] * win) for i in range(0, len(pad) - n, hop)])
    mag = np.abs(frames)
    ringing = mag[mag.sum(axis=1) > 0]
    floor = np.percentile(ringing, 20, axis=0)
    # Smoothed over the partials, whose own bins are never quiet.
    k = max(3, int(2.2 * f0 / freqs[1]))
    floor = np.array([np.percentile(floor[max(0, i - k): i + k + 1], 30) for i in range(len(floor))])
    gain = np.clip((mag - 1.6 * floor) / (mag + 1e-12), 0.12, 1) * low
    out = np.zeros(len(pad))
    for j, i in enumerate(range(0, len(pad) - n, hop)):
        out[i: i + n] += np.fft.irfft(frames[j] * gain[j]) * win
    return (out / 1.5)[n: n + len(x)]


def shape(x: np.ndarray, hold: bool, keep: float) -> tuple[np.ndarray, list[float] | None]:
    x = x[base.onset(x):]
    if not hold:
        x = x[: int(keep * RATE)].copy()
        x *= RMS / max(1e-6, float(np.sqrt(np.mean(x[: int(1.0 * RATE)] ** 2))))
        fade = int(1.5 * RATE)
        x[-fade:] *= np.linspace(1, 0, fade) ** 2
        return x, None
    # A player ends the note: the loop ends before the level starts to go.
    env = np.sqrt(np.convolve(x ** 2, np.ones(RATE // 4) / (RATE // 4), mode="same"))
    body = float(np.median(env[int(0.8 * RATE): int(2.5 * RATE)]))
    held = np.nonzero(env > body * 0.6)[0][-1] / RATE
    end = min(LOOP_TO, held - 0.35, len(x) / RATE - 0.2)
    if end < LOOP_FROM + XFADE + 0.4:
        raise SystemExit(f"a held note is only {held:.1f} s long")
    a, b, f, t = (int(v * RATE) for v in (LOOP_FROM, end, XFADE, TAIL))
    # Evened along its length, gently, so the loop's two ends meet at one level.
    x = x[: b + t].copy()
    x[int(0.5 * RATE):] *= np.clip(body / env[int(0.5 * RATE): b + t], 0.6, 1.7) ** 0.7
    x *= RMS / max(1e-6, float(np.sqrt(np.mean(x[int(0.5 * RATE):] ** 2))))
    out = x.copy()
    ramp = np.linspace(0, np.pi / 2, f)
    out[b - f: b] = x[b - f: b] * np.cos(ramp) + x[a - f: a] * np.sin(ramp)
    out[b: b + t] = out[a: a + t]
    return out, [round(a / RATE, 4), round(b / RATE, 4)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=None)
    ap.add_argument("--out", default=os.path.join("rouh", "static", "orb_score"))
    args = ap.parse_args()
    raw = args.raw or tempfile.mkdtemp(prefix="vsco-")
    os.makedirs(raw, exist_ok=True)
    os.makedirs(args.out, exist_ok=True)
    base.RATE, base.KBPS = RATE, 56
    blob = bytearray()
    manifest = {"source": "VSCO 2 Community Edition (CC0 1.0), " + base.VSCO, "rate": RATE, "instruments": {}}
    for name, inst in INSTRUMENTS.items():
        zones = []
        for path in inst["notes"]:
            x, sr = sf.read(base.fetch(path, raw), always_2d=True)
            x = resample(x.mean(axis=1), sr, RATE)
            midi = pitch(x[base.onset(x):])
            if not inst["hold"]:
                x = clean(x, midi)
            y, loop = shape(x, inst["hold"], inst.get("keep", 0))
            data = base.mp3(y)
            zones.append({"midi": round(midi, 2), "at": len(blob), "size": len(data), "loop": loop})
            blob += data
            print(f"{name:8s} {os.path.basename(path):40s} {midi:6.2f}  {len(y) / RATE:4.1f} s  loop {loop}")
        manifest["instruments"][name] = {"hold": inst["hold"], "zones": zones}
    with open(os.path.join(args.out, "samples.bin"), "wb") as fh:
        fh.write(blob)
    with open(os.path.join(args.out, "samples.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
        fh.write("\n")
    print(f"samples.bin {len(blob) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
