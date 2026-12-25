# Handoff: Ask Rouh, like Spotlight

One bar, three places: the Mac (macOS's own glass), Rouh's window and a browser (this page's glass). Same shape, same words, same order.

The look is the one of 0.5.24. The owner, 25 December 2026, after using it: "Much better design. This is perfect. I love it. The looks are there." So the glass, the mark, the sizes and the words in the empty bar stay as they were there; what changed is what the bar does.

## Shape

| | Desk | Phone |
|---|---|---|
| Bar | 60 px high, radius 30, 680 px wide with its buttons, 18% down the screen | 52 px, radius 26, 12 px from each side, 10% down |
| Words | 22 px on a 28 px line, one to five lines, then it scrolls | 16 px on a 26 px line |
| Buttons | circles of 60 px, 10 px apart, beside the bar: voice while it is empty, files and images always | files and images, 44 px, inside the bar's right corner |
| Files | chips of 44 px under the words, in line with them, 40% of the screen at most | from the bar's left edge |

## Tokens

| Token | Dark | Light (the Mac only) |
|---|---|---|
| Glass | `rgba(24,29,38,.9)`, blur 12, saturate 1.6; the Mac: `#121829` at 62% over macOS's blur | `#ffffff` at 62% over macOS's blur |
| Edge | `rgba(255,255,255,.16)`; the Mac: `#4a5270` | `#c9d0e0` |
| Words | `--text`; the Mac: `#eef1fb` | `#121a33` |
| Quiet words | `#a4b0c0`; the Mac: `#a3abc8` | `#5d6684` |
| Chip | `rgba(255,255,255,.11)` | the system's quaternary fill |
| Not sent | `#ffb3ac`; the Mac: `#ff8f7e` | `#b3261e` |
| Held over | accent at 26% in the glass, a 2 px ring | the system's accent |

## What it does

- Enter sends and goes to the chat. Shift+Enter is a new line. Escape, a press outside and the key itself close it and keep what is in it.
- "Sending…" is said only after 0.6 s.
- Not sent: why, in the bar, with the words and files still there. Enter tries again and never asks twice.
- There is no Send, no answer, no New question, no title and no close button.
