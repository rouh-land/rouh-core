# Brief: the projector wall's live view of the voice (task 200, step 200-09)

## Petar's words (29 November 2026, 10:02 Sofia, task 200 side chat)
"since we are in for a long-term debugging session, I want to make a few modification to the visuals.
1. the orb should be small and in the top-right corner.
2. the status of what is going on, should be in the top left. should include exact things that are going on. is it sleeping, is it updating, is it executing, is the microphone on for wake up, or is the mic on for listening anything. is it responding etc. consider which of those are self-exclusive, and which are combined. I want to see all of them at all times (even the deactivated) and be obvious which ones are on/off
3. I want to see the chat going on. so as soon I speak, I want to see on my side voice icon to see if it recognizes voice at all compared to sounds and quietness. I want to see when the transcription is in progress and what comes out. I want to see when it is thinking and executing answers, and when it is answering in text and voice. everything that is happening should be immediately visible on the screen live.
4. chat should scroll automatically with multiple turns
5. lets have the ability/tools to ask rouh to show orb or hide orb on the projector.
basically I want to be setup to see the telemetrics live so I understand where the issue is."

## What this is
A second layout of the projector wall (rouh.is/projector, a Raspberry Pi 3 behind a ViewSonic at 1280x800, always dark, nothing pressed): the live telemetry of the robot's voice and of Rouh's answer, for a long debugging session. The resting wall (orb, cards and answers over it) stays as the other layout.

## Who comes here, and how often
Petar, from the sofa or standing in the room with the robot, looking at the wall while he talks to the robot. Many times an hour during the debugging session; glances of 1 to 5 seconds. Read across a room: letters at least 14 px on the 1280x800 wall.

## The journeys
See journeys.md (Petar's five points are the spine, in his order).

## Freedom
The layout of the live view is open. Its place: the orb top right, the status top left, the chat under them (his words).

## Must keep
- The resting wall as it is (orb, card with what was heard and the answer, five-minute hold, a waiting job's question), as the other layout.
- Pairing and the display key; nothing on the wall is pressed.
- A card Rouh shows still reaches the wall in the live view.
- Always dark on the projector; smooth on a Raspberry Pi 3 (no heavy effects, no blur, no big animated layers).
- Every state always on screen, lit or dark, plainly on or off (shape and fill, not colour alone).

## Style
The wall's own tokens (pure black ground, #5ec2ff accent, amber for trouble), its system sans. Dense but calm: a control-room panel, not a dashboard of cards.

## Inputs (the real counts)
- 200-08: 88 questions in 23.4 h; 57 lost as "Rouh heard no words", 33 with words written back; median 8.0 s from the end of a question to the first sound; words back 0.34 s median.
- Robot modes: asleep, listening, follow (the 4 s window after an answer), thinking, speaking, recording, no-link; stopped (held after a stop).
- Rouh's waits for the rest: 20 s (cut off) or 30 s (still thinking).

## Settled words
Asleep, Listening, Window (no wake word needed), Question sent (waiting for Rouh's answer; renamed from Waiting in round 1 so it is not read as Rouh's Waiting for rest), Speaking, Stopped, Offline; Wake word, Question, Deaf; Quiet, Sound, Voice; Ear open, Transcribing, Waiting for rest, Thinking, Running tool, Writing, Voice out; Robot linked, Wall live, Updating.
