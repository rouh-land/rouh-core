# States

MUST
1. Not on Claude Code (Answer with API, incognito, a free chat): no line; the list has only group 2 (or nothing, if that switch is off: then "/" opens nothing).
2. A new session (no numbers yet): "new session", no meter.
3. Nearly full (80% and over): the meter in the warning colour with the word "nearly full", and a Shorten button.
4. Long model name and a 1M window on a 390 px phone: the line fits on one row, the price may drop to a second row, never sideways scroll.
5. The list filtered to nothing: "Nothing by that name. Delete the slash to write a message."
6. While it answers: the line stays; the list still opens; a command typed while it answers waits for the answer (said in its row words? no: it is sent after the answer).
7. Group 2's switch off, Claude Code on: the list shows only the session commands.
8. **Replaced (4 December 2026, Petar: the price confuses people):** the line shows no price in any state; /usage says what the same use would cost on the API, as not a charge. Was: "$0.00 at list prices" shown on a fresh session.

SHOULD
- Exactly at 100% (Claude Code shortens by itself): the line shows the share after shortening, and the chat says it was shortened.
