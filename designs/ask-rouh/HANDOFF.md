# Handoff: Ask Rouh, like Spotlight

One bar, three places: the Mac (macOS's own glass), Rouh's window and a browser (this page's glass). Same shape, same words, same order.

## Shape

| | Desk | Phone |
|---|---|---|
| Bar | 56 px high, radius 28, 680 px wide with its buttons, 20% down the screen | 52 px, radius 26, 12 px from each side, 10% down |
| Words | 24 px on a 30 px line, one to five lines, then it scrolls | 16 px on a 26 px line |
| Buttons | two circles of 56 px, 10 px apart, beside the bar | 44 px, inside the bar's right corner |
| Files | chips of 44 px under the words, in line with them, 40% of the screen at most | from the bar's left edge |

## Tokens

| Token | Dark | Light (the Mac only) |
|---|---|---|
| Glass | `rgba(38,42,52,.5)`, blur 28, saturate 1.8, brightness .6 | macOS's own |
| Edge | `rgba(255,255,255,.2)` | macOS's own |
| Words | `rgba(255,255,255,.95)` | the system's label colour |
| Quiet words | `rgba(255,255,255,.64)` | the system's secondary label |
| Chip | `rgba(255,255,255,.11)` | the system's quaternary fill |
| Not sent | `#ffb3ac` | `#ffb3ab` in dark, `#b30d0d` in light |
| Held over | accent at 26% in the glass, a 2 px ring | the system's accent |

On the Mac: `NSGlassEffectView` from macOS 26, `NSVisualEffectView` (popover) before it. Every colour is the system's.

## What it does

- Enter sends and goes to the chat. Shift+Enter is a new line. Escape, a press outside and the key itself close it and keep what is in it.
- "Sending…" is said only after 0.6 s.
- Not sent: why, in the bar, with the words and files still there. Enter tries again and never asks twice.
- There is no Send, no answer, no New question, no title and no close button.
