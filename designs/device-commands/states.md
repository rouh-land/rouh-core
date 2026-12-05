# States

MUST
1. A phone with no activity yet: a sentence, not an empty box.
2. Ask for its status: waiting (up to 26 s, the button says "Asking..."), answered (the summary), timed out (the plain
   words that the person was asked with a notification), not reachable (push did not go).
3. 30 activity rows on a phone at 390 px: scrolls inside the card's list, no sideways scroll; long why wraps.
4. A command that is off is shown off, and a refused activity row says why.
5. Two phones: each card has its own grants and activity; places are shared.
6. A select changed: toast with Undo; a failed save says so and the select goes back.

SHOULD
- No saved places: a sentence and the form.
- A waiting-for-approval write shows "Waiting for your approval" with its Decision number.
