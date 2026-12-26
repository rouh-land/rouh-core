# Mini Me: two circles, and sending for you - handoff

The journeys are in `journeys.md`, the states in `states.md`, the prototype in `a-two-rings/index.html`.

## The row over the box

Left to right, always in these places: circle "Past", circle "This one", Feedback, Clear (Bring back in its place after it), Original draft or Back to my version while there is one.
At the right end, one at a time: Love it, Correct, or the pill "Sends in 7 Stop".
"Waits for you" stands before Love it only when the setting is on and the draft is sure enough but may not go.

| Part | Desk and phone |
|---|---|
| Row | 54 px high at least, gaps of 10 px |
| Circle | 38 px, number 11.5 px white, word under it 12 px in `--dim` |
| Room of the second circle | 52 px, so "This one" never pushes Feedback |
| Round buttons | the box's own `.tog`, 44 px to press |
| Pill | 44 px high; only the number changes each second. On a phone "Sends in 7" stands over "Stop", and "Waits for you" takes two lines |

After Stop the right end stays empty for 1.5 s, so a second press on the same spot is not Love it.

## Colours

| Token | Value | Used for |
|---|---|---|
| `--mm-red-is` | `#ff6257` | confidence under 50 |
| `--mm-yellow-is` | `#ffd34d` | from 50 up to the bar |
| `--mm-green-is` | `#63e6a8` | from the bar up |
| `--mm` when cleared | `--dim` at 45% | both circles after Clear |

Rouh is dark only; the circles carry their number, so colour is never the only sign.

## Settings

A card with the switch (off) and the bar as a slider on the circle's own three colours, 50 to 99, then one sentence with what that bar would have sent of the last drafts and what became of those.
A second card says what the confidence rests on, by kind of message.

## Data

`ChiefDraft` on the wire: `sure`, `sure_of`, `bar`, `sends_in`, `waits` (`PROTOCOL.md`).
Settings: `auto`, `bar`, and `sure` with `rests`, `drafts`, `answered`, `enough`, `would`.
