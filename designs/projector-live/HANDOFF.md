# Handoff: the wall's live view of the voice (task 200, step 200-09)

Built into Rouh's code in the same change: `rouh/static/projector-live.js` and the live view's rules at the end of `rouh/static/projector.css` are `src/` here, unchanged (`build.py` makes the prototype from them).

## Journeys and targets (journeys.md)
1. Voice / sound / quiet: 0 presses, within 0.5 s (robot reports every 0.2 s while sound comes in; the wall's long poll answers within 0.1 s of a report).
2. Everything on now: 0 presses, every state at once, top left.
3. Transcribing and what came out: 0 presses, live.
4. Thinking, each tool, words, voice: 0 presses, each a row with its time from the end of the question.
5. Where it was lost: amber row, amber lamp with seconds left, status warning, within 5 s.
6. Many turns: scrolls by itself.
7. Orb shown / hidden, live view on / off: Rouh's `projector` tool, within 2 s (feed every 2 s; the live poll carries the layout too).

## Navigation
None: nothing on the wall is pressed. Two layouts, chosen by the person's setting `projector` ({live, orb}): the resting wall (unchanged) and the live view.

## Old page -> new home
Resting wall: unchanged when the live view is off. In the live view: a new card -> right column under the orb, five minutes; the caption band (heard / answer) -> the chat; the waiting job's big question -> resting wall only (the orb's red still shows it).

## Data the backend supplies (`/api/projector/live?since=N`, `rouh/walllive.py`)
`{boot, seq, now, on: {robot, robot_age, robot_live, linked, hearing, transcribing, waiting_for, thinking, tools, writing, voice_out, state}, events: [{seq, at, k, ...}], view: {live, orb}}`.
Event kinds: link, robot_mode, robot (what: wake, wake_dropped, no_link, no_light, ended, nothing, no_name, asleep_on_idle, gave_up, window, window_closed, stopped, late_answer), ear, partial, heard, no_words, waiting, wait_over, state, tool (id), delta, retract, done, sound_out, voice, turn_end, interrupt, own_echo, error.
The robot's report: `robot_status` over its /ws (rouh_voice.py `Telemetry`): mode, wake_ears, question_ears, deaf, sound, level, noise, voice_p, light, held, playing, stt_ok, for_s, event.

## Tokens
Dark (the wall, always): ground #000, stage #0b0f14, line #1f2731 (#27313d in the prototype), ink #eef2f7, dim #a3aebb, faint #6e7a88, accent #5ec2ff on #04121c, warn #f2b45e on #1d1405.
Light (a person's own light screen, prototype only; the wall forces dark): ground #f6f7f9, stage #fff, line #cfd6de, ink #0d1620, dim #45505c, faint #5d6874, accent #0b5f95 on #fff, warn #8a4b00 on #fff.

## Dropped, and why
- A full log on disk: the telemetry is a debugging aid, kept in memory, gone on restart (the wall says so).
- The live view on the person's own Rouh page: asked for the projector only.

## Open
- Fixing the lost questions themselves (200-08's first recommendation): not in this step; the view is there to see it.
