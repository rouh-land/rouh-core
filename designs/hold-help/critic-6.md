# Critic, round 6: a-one-gesture

What I reviewed: the brief, the journeys, the states, the prototype's source, and every screenshot.
That means the designs set and all states (card, help, explain, spot, setup, about, empty, learned, lost, held, practised, practice-key, hint, and the holding crops), at desk and phone, dark and light.
I also drove the page in a headless Chromium, both as a touch phone at 390 px and as a desk at 1440 px.
No script errors were logged.

## 0. Works as delivered

- Round 5's blocker is fixed.
  Every new `pointerdown` now forgets a finished hold, so a hold's swallowed click can no longer eat the next press.
  I checked it three ways:
  - On a touch phone, a hold on Fork with no click after it, then one tap on Close, closes the card.
  - The same hold followed by one tap on Run now closes the card; the tap is not eaten.
  - At a desk, a long click on Fork (where the browser does send a click) keeps the card open, and the first click on Close shuts it.
- A hold on a link inside an answer opens nothing.
  Typing `?` into the message box types it and does not start explain mode.
  `?`, then Enter on a focused Run now, opens its card.
  A hold on Hold me inside Help shows the practice card.
- QUALITY (left over): focus is not given back.
  When Escape closes Help, focus lands on `body`.
  When Escape closes a card opened from the keyboard, focus also lands on `body`, not on the thing that was explained.
  A keyboard user has to start again from the top.
  On Escape, return focus to the Help button or to the explained element.

## 1. Journeys

| # | Gestures | Answer visible without scrolling | Target | Verdict |
|---|---|---|---|---|
| 1 Hold (phone) | 1 hold; the card sits above the message box; Close works on the first tap | yes | 1 hold, 2 s | met |
| 2 Desk | Rest 1 s gives one line; a long click, or ? then a click, gives the card; Tab gives `aria-description` | yes | 0-1 click | met |
| 3 Help | 1 press: the ways for this device, Hold me, and Open the Guide | yes (popover at a desk, sheet on a phone) | 1 press, 5 s | met |
| 4 Setup | 1 hold on Hold me, on step 4 of 4 | yes | 1 hold | met |
| 5 Reminder | A closable line at the foot | yes | 0-1 press | met |
| 6 Lost | "Looking for something? Hold any name in the menu..." | yes | 0-1 press | met |
| 7 Most held | 1 press on About you; the list is at the top | yes | 1 press | met |
| 8 Chat | Not visual; the handoff names the `what_is_this` tool, which reads the same registry | n/a | 1 message | met on paper |

## 2. Must keep

- **Holds the page already owns keep working:** present. `OWN` covers drag rows, hold-to-talk, links in text, pictures and typing boxes, and the touch callout is off only on our own controls.
- **The Guide one link away:** present. "Read more in the Guide" is on every card with a lesson, including the practice card, and "Open the Guide" is in Help.
- **The (?) says the tip:** present (spot state).
- **Reminders are small, closable, never a modal, and stop once learned:** present (learned state shows no line).
- **Keyboard and screen readers have a way in:** present. There is ? then click, Tab and Enter, `aria-description` and All keys. Focus return is the one gap (QUALITY, above).
- **Every control has an entry:** present. An unnamed button falls back to its own name, and the check sits in the build.

## 3. Structure

This is a real rethink, not a restyle.
There is one card for every way in, Help is a popup that teaches the gesture with a practice button, and reminders are spaced until the gesture is learned.

## 4. MUST states

1. A hold on text, a link, a picture or a drag row is left alone: handled (checked live on a link).
2. A hold that moves: handled (cancelled at 10 px).
3. A long card on a phone: handled (60vh, scrolls inside, held above the message box).
   QUALITY: the message box is assumed to be a fixed 128 px tall (`--composer-h`), so a box that grows with typing would sit under the card.
4. Near an edge at a desk: handled (the card's position is clamped).
5. A button with no entry: handled.
6. Help on a phone: handled (a sheet at the foot, a 44 px Hold me, Close and the Guide within thumb reach).
7. Learned: handled.
8. Explain, then Escape: handled.

SHOULD states:

- Reduced motion: handled.
- Hold again to close: handled.
- Empty Most held: handled ("Nothing held yet...").
- Offline counting: not shown (QUALITY).

## 5. Truth

The counts are 41/33/27/12/6 in About you, and the bars are scaled to the top count.
No other view shows counts, and nothing is invented beyond the made-up shell data.
No disagreements.

## 6. Visual discipline

There is one accent, the blue.
There are no semantic colours, no left-border cards, no gradients and no emoji.
Each view has one filled primary at most.

- QUALITY (left over): the explain bar sits over the very things a person wants to explain.
  At a desk it is top centre, over the page heading's (?) and the lead line.
  On a phone it covers Rouh, Help and the first row of the navigation (explain-phone).
  Move it to the foot, or push the page down.
- QUALITY (left over): with a reminder due, pressing ? shows the explain bar and the "Tip: hold anything" line together (checked live), which is two help messages at once.
  Hide the line while the bar is up.
- QUALITY (left over): on setup step 4, Hold me is the filled primary and Start talking is the plain button.
  The way on looks secondary, and a person may think the practice is required.
  Make Start talking the primary once the practice is done, or add "or skip it" to the line.
- POLISH: the Help popup's `h2` keeps the browser's default margins, leaving a tall empty band above "Hold anything to learn what it is". It is clearest on the phone sheet.
- POLISH: the resting hint for Runs opens straight below the row, over About you, and over the Calendar row beside it.
  Open it to the right of the rail.
- POLISH: Most held's bars stop at 460 px inside a full-width card, so the right half of the card is empty at a desk.
  "Only you, the owner, see this list" touches the last bar.
- POLISH: on the phone the reminder's × sits just after the text rather than at the right edge.
  Give the text `flex: 1`.
- POLISH: Help's "That is it. Hold anything else the same way." is never seen, because Help closes for the practice card.

## 7. Phone and themes

There is no sideways scrolling: `scrollWidth` is 390 in card, help, explain, spot, setup, about and lost.
The navigation wraps onto two lines, so nothing is hidden.
Nothing is cut off; the reminder line floating over the last bubble is acceptable because it can be closed.
Light and dark are both readable.
Dim text on panel-2 passes 4.5:1 in both themes, the accent links pass, and the holding ripple reads clearly in both.

## 8. Keep

One gesture and one card for everything, taught three times: by Help with a real Hold me, by the setup step, and by quiet, spaced reminders that stop once the person has held things on 3 days.
The ripple filling the held control is the single moment of motion, and it is right.

**a-one-gesture: 0 blockers. Verdict: ship (with the QUALITY fixes above: focus return on Escape, the explain bar's position, hiding the tip line during explain, and the setup step's primary).**
