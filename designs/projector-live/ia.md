# Structure: the live view

One screen, no navigation (nothing on the wall is pressed). 1280x800:

```
+------------------------------------------------------+-----------+
| STATUS (top left)                                    |  ORB      |
|  Robot  [Asleep|Listening|Window|Question sent|Speaking|Stopped|Offline] (one of) |
|  Mic    (Wake word) (Question) (Deaf)        (each)  |  small    |
|  Sound  [Quiet|Sound|Voice] ====meter==== level/room |           |
|  Rouh   (Ear open)(Transcribing)(Waiting for rest 18 s)(Thinking)(Running tool: name)(Writing)(Voice out) (each) |
|  Links  (Robot linked)(Wall live)(Updating)  (each)  |           |
|  ▲ Robot is asleep while Rouh waits for the rest     (only while true)
|  Last turn: words back 0.3 s · first word 4.6 s · first sound 6.1 s       |
+------------------------------------------------------------------+
| CHAT (newest at the bottom, scrolls by itself)       [card, when one is news: right column under the orb] |
|                       [mic ||| Voice · transcribing · 10:02:03]  |
|                          "What is the weather tomorrow in ..."   |
| Rouh · thinking                                                  |
|  ● Thought 4.2 s   ● web_search · 1.2 s   ● Voice going out      |
|  Tomorrow in Sofia: sunny ...▌                                   |
|  first word +4.6 s · first sound +6.1 s                          |
|        ▲ Robot took Rouh's "idle" as no words and went to sleep  |
+------------------------------------------------------------------+
```

## Which states exclude each other, and which combine
- **Robot mode, exactly one:** Asleep (wake-word ears only) · Listening (a question) · Window (4 s after an answer, no wake word) · Question sent (Rouh answering) · Speaking (its speaker playing) · Stopped (held after a stop) · Offline (no report from the robot for 6 s, Rouh reachable). With Rouh out of reach, its last mode stays, dashed, as not known now. The robot's own `recording` shows as Listening.
- **Mic, each on its own:** Wake word (listening for "Rouh") · Question (sending sound to Rouh) · Deaf (hearing nothing while its own voice is in the room). In the Window both Wake word and Question are on; while speaking only Deaf.
- **Sound, exactly one:** Quiet · Sound (louder than the room, no voice) · Voice (its speech model hears a voice), with the level and the room's level.
- **Rouh, each on its own:** Ear open (taking a question's sound) · Transcribing (words being written) · Waiting for rest (with seconds left) · Thinking · Running tool (with its name) · Writing (the answer's words coming) · Voice out (its voice going to the robot). Thinking, Running tool, Writing and Voice out overlap in one answer.
- **Links, each on its own:** Robot linked (its socket to Rouh) · Wall live (this wall reaching Rouh) · Updating (Rouh unreachable: restarting on a deploy, or the network).

## Where things live
- Petar's point 1 → the orb, top right (projector-orb.js docks it there, small, at 10 frames a second).
- Point 2 → the status.
- Points 3 and 4 → the chat; the person's side on the right with the live microphone, Rouh's side on the left with every step.
- Point 5 → Rouh's `projector` tool (show_orb, hide_orb, live_on, live_off, status), the person's setting `projector`.
- The resting wall → unchanged, when the live view is off. A card in the live view → the right column under the orb, for five minutes, as on the resting wall.
- The waiting job's big question → only on the resting wall (the orb's red still shows it).
