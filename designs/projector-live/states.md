# States

## MUST
1. **The lost question (200-08):** Rouh waits 20 s for the rest, the robot goes to sleep. Amber line in the chat, amber "Waiting for rest" lamp with the seconds left, status warning "Robot is asleep while Rouh waits for the rest" while both hold. (Prototype: the second turn.)
2. **Nothing said yet / Rouh just restarted:** the log is empty: a designed line "Nothing said yet. Say "Rouh" ...". After a restart: "Rouh restarted: the log starts again here".
3. **The robot's voice program is off or restarting:** no report for 6 s: Robot mode "Offline", Mic and Sound all dark, "no report" beside the meter.
4. **Rouh unreachable (deploy, network):** Wall live dark, Updating lit (amber, triangle); the chat keeps what it had.
5. **Many turns:** at most 40 turns and 400 rows kept, the oldest fade off the top; newest always visible.
6. **A long answer:** wraps in Rouh's side, up to 86% of the width; the chat scrolls to keep its end in view.
7. **A tool that fails:** its row in amber with a triangle, "· failed".
8. **A card arrives in the live view:** shown in the right column under the orb for five minutes; the chat narrows beside it.

## SHOULD
- A turn typed into the Robot chat (no voice): the person's side says "Not by voice".
- A wake word dropped by its checks: an amber line with the score and why.
- A phone or narrow preview: one column, orb above the status.
