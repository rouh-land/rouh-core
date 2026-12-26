#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rouh's voice on a robot of your own: talk to it, and it answers out loud.

It runs on a Raspberry Pi, or any other Linux computer, with a microphone and a speaker:

    sudo apt install -y python3-websocket alsa-utils
    python3 <this file>

Press Enter, say something, press Enter again. Press Enter while it speaks to stop it and talk.
Ctrl-C ends it. It only listens between your two presses.

ADDRESS and KEY below were filled in by your Rouh when you downloaded this file. The key lets this robot talk
to Rouh as you, so keep the file to yourself. It works until you press Disconnect in Rouh, on the Robot page (Settings, Connections, Robot).

To give it wheels, a head, a camera or a wake word, change this file: it is all of what a robot has to do to
talk to Rouh, and it does nothing else. One WebSocket carries it:

    to Rouh      {"type": "hello"}            once, first
                 {"type": "speech_start"}     then the microphone as binary frames: 16-bit PCM, mono, 16000 Hz
                 {"type": "speech_end", "finish": true}     that was all of the question
                 {"type": "interrupt"}        stop answering
    from Rouh    {"type": "stt", "text"}      what it heard
                 {"type": "audio_start", "sample_rate"}     then the voice as binary frames: 16-bit PCM, mono
                 {"type": "audio_end"}        that was all of the voice
                 {"type": "assistant_done", "text"}         the answer in words
"""
import json
import os
import queue
import subprocess
import sys
import threading
import time

try:
    import websocket  # the package python3-websocket
except ImportError:
    sys.exit("One thing is missing. Run this first:\n    sudo apt install -y python3-websocket alsa-utils")

ADDRESS = "{{ADDRESS}}"
KEY = "{{KEY}}"

MIC = ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", "16000"]
SPEAKER = ["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r"]
FRAME = 640  # 20 ms of the microphone


class Robot:
    def __init__(self):
        self.ws = None
        self.speaker = None  # what plays the answer now, and the sound waiting for it
        self.sound = None

    # --- Rouh ------------------------------------------------------------------------------------

    def send(self, **message):
        try:
            self.ws.send(json.dumps(message))
            return True
        except Exception:
            print("Not connected to Rouh just now. Try again in a moment.")
            return False

    def stay_connected(self):
        """Connect, listen to Rouh, and connect again whenever the line drops."""
        url = ADDRESS.replace("http", "ws", 1).rstrip("/") + "/ws"
        while True:
            try:
                self.ws = websocket.create_connection(
                    url, header=["Authorization: Bearer " + KEY], timeout=30,
                    suppress_origin=True, enable_multithread=True)
                self.ws.settimeout(None)
                self.ws.send(json.dumps({"type": "hello"}))
                self.listen_to_rouh()
            except (OSError, websocket.WebSocketException) as exc:
                print("Rouh can't be reached (%s). Trying again in 5 seconds." % exc)
            self.hush()
            time.sleep(5)

    def listen_to_rouh(self):
        while True:
            kind, data = self.ws.recv_data()
            if kind == websocket.ABNF.OPCODE_CLOSE:
                if int.from_bytes(data[:2], "big") == 4401:
                    print("Rouh no longer takes this file. Press Robot in Rouh's menu, download a new one, and run that.")
                    os._exit(1)
                print("The line to Rouh closed. Connecting again.")
                return
            if kind == websocket.ABNF.OPCODE_BINARY:
                if self.sound is not None:
                    self.sound.put(data)
                continue
            message = json.loads(data)
            what = message.get("type")
            if what == "ready":
                print("Connected to Rouh. Press Enter to talk.")
                if not (message.get("ears") and message.get("voice")):
                    print("Rouh's voice is off: add an ElevenLabs key in Rouh, under Settings, Connections, Keys.")
            elif what == "stt":
                print("You:  " + message.get("text", ""))
            elif what == "audio_start":
                self.hush()
                self.speak(message.get("sample_rate") or 24000)
            elif what == "audio_end" and self.sound is not None:
                self.sound.put(None)
            elif what == "assistant_done":
                print("Rouh: " + message.get("text", ""))
            elif what == "error":
                print("Rouh could not answer: " + str(message.get("message") or message.get("text") or ""))

    # --- the speaker -----------------------------------------------------------------------------

    def speak(self, rate):
        self.sound = queue.Queue()
        self.speaker = subprocess.Popen(SPEAKER + [str(rate)], stdin=subprocess.PIPE)
        threading.Thread(target=self.play, args=(self.speaker, self.sound), daemon=True).start()

    def play(self, speaker, sound):
        """On a thread of its own: a long answer arrives faster than it is spoken."""
        try:
            while (piece := sound.get()) is not None:
                speaker.stdin.write(piece)
            speaker.stdin.close()
        except (OSError, ValueError):
            pass  # hushed
        speaker.wait()

    def hush(self):
        speaker, self.speaker = self.speaker, None
        sound, self.sound = self.sound, None
        if speaker is not None:
            speaker.kill()
            sound.put(None)

    # --- the microphone --------------------------------------------------------------------------

    def hear(self, mic):
        while True:
            sound = mic.stdout.read(FRAME)
            if not sound:
                return
            try:
                self.ws.send_binary(sound)
            except Exception:
                return

    def talk(self):
        """From one Enter to the next."""
        self.hush()
        if not self.send(type="interrupt") or not self.send(type="speech_start"):
            return
        mic = subprocess.Popen(MIC, stdout=subprocess.PIPE)
        hearing = threading.Thread(target=self.hear, args=(mic,), daemon=True)
        hearing.start()
        try:
            input("Listening. Press Enter when you are done. ")
        finally:
            mic.terminate()
            hearing.join(2)
        self.send(type="speech_end", finish=True)


def main():
    robot = Robot()
    threading.Thread(target=robot.stay_connected, daemon=True).start()
    try:
        while True:
            input()
            robot.talk()
    except (KeyboardInterrupt, EOFError):
        robot.hush()


if __name__ == "__main__":
    main()
