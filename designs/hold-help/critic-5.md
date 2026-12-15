# Critic, round 5: a-one-gesture

What I reviewed: the brief, the journeys, the states, the prototype's source, every screenshot (the designs set and all twelve states, at desk and phone, dark and light, plus the holding and hint crops).
I also served the page and drove it in a headless Chromium.
The page logs no script error (only a missing favicon).
A hold on a drag row opens nothing, a hold that moves 15 px opens nothing, and ? then Escape turns explain mode on and off cleanly.

## 0. Works as delivered

- **BLOCKER: after a touch hold, the next press is eaten.**
  The `click` handler throws away the next click whenever `H.shown` is set, and `H` is only reset by a `click` or by a `pointerdown` on something that has an entry.
  On a phone a long press often sends no click when the finger lifts (the context menu was suppressed).
  I reproduced it: a touch hold on Fork with no click after it, then a real click on the card's Close.
  The card stayed open, and only the second press closed it.
  The same thing happens to the first tap on anything without an entry: a link in an answer, the message box, the reminder's close.
  Journey 1 ends with Close doing nothing on the first press.
  Fix: forget the hold on every `pointerdown`, or only swallow a click that comes within about 300 ms of the release, on the element that was held.
- QUALITY: focus is not given back.
  When Escape closes Help, focus is not returned to the Help button.
  When a keyboard-opened card is closed with Escape, focus falls to `body`, because the focused Close is hidden under it.
  Only Help's own Close button gives focus back.

## 1. Journeys

| # | Clicks / gestures | Answer visible without scrolling | Target | Verdict |
|---|---|---|---|---|
| 1 Hold (phone) | 1 hold (480 ms), and the card sits just above the message box | yes | 1 hold, 2 s | met, but see the BLOCKER above on closing it |
| 2 Desk | rest 1 s gives the one-line hint; a long click or ? and a click gives the card; Tab gives `aria-description` | yes | 0-1 click | met |
| 3 Help | 1 press: the ways for this device, a practice button and Open the Guide | yes, desk and phone sheet | 1 press, 5 s | met |
| 4 Setup practice | 1 hold on Hold me, step 4 of 4 | yes | 1 hold | met |
| 5 Reminder | a closable line at the foot, with gaps of 0/1/2/4/7 days and at most 5 | yes | 0-1 press | met |
| 6 Lost | "Looking for something? Hold any name in the menu..." once a day | yes | 0-1 press | met |
| 7 Most held | 1 press on About you, and the list sits at the top of the page | yes | 1 press | met |
| 8 Chat | not shown in the prototype; it is backend only | n/a | 1 message | not shown (QUALITY: say in the handoff how chat reads the same entry) |

## 2. Must keep

- Holds that already do something keep working. The `OWN` selector covers draggable rows, hold-to-talk, links in text, images and the message box. Drag and the moving hold were checked live. Present.
- The Guide is one link away: "Read more in the Guide" appears on cards that have a lesson, and "Open the Guide" in Help. Present.
- The (?) stays and says the tip. The spot state shows "Tip: hold anything to see what it does." Present.
- Reminders are small, closable lines, never a modal, and stop once learned. The learned state shows no line. Present.
- Keyboard and screen-reader users have a way in: ? then click, Tab and Enter, `aria-description`, and All keys. Present, apart from the focus slips under 0.
- Every control has an entry. A button with no entry falls back to its own name plus "Rouh has no explanation of this yet." The build check itself is not visual. Present.

## 3. Structure

This is a real rethink: one card for every way in, Help turned into a popup that teaches the gesture, and reminders that run on a schedule until it is learned.
It is not a restyle of the old (?) cards.

## 4. MUST states

1. A hold on text, a link, a picture or a drag row is left to the phone: handled (checked live on a drag row).
2. A hold that moves: handled (cancelled at 10 px; checked live).
3. A long card on a phone: handled (`max-height: 60vh`, scrolls inside, held above the message box).
   The message box's height is a fixed `--composer-h: 128px`, so a message box grown by typing would sit under the card. QUALITY.
4. Near an edge at a desk: handled (placement is clamped, and the hint too).
5. A button with no entry: handled.
6. Help on a phone: handled (a sheet at the foot, a 44 px practice button, Close and the Guide in thumb reach).
7. Learned: handled (no line in the learned state).
8. Explain, then Escape: handled (checked live).

SHOULD states, all QUALITY-level: reduced motion gives a plain fill (handled); a second hold closes the card (handled); the empty Most held says its line (handled); offline counting is not shown.

## 5. Truth

The counts agree in every view: 41/33/27/12/6, and the bars are scaled to the top one.
"Counted for everyone" and "Only you, the owner, see this list" agree with each other.
Nothing is invented beyond the made-up shell data.
No disagreement.

## 6. Visual discipline

There is one accent, the blue.
There is no semantic colour, no left-border card, no gradient and no emoji.
Each view has at most one primary button.

- QUALITY: at a desk, explain mode's bar sits at the top centre, over the page heading's (?) and the lead line.
  On a phone it covers the whole navigation.
  Those are exactly the things a person wants to click while explaining.
  Put it at the foot, or beside the rail, or push the page down.
- QUALITY: in explain mode the "Tip: hold anything" reminder stays up beside the bar, so two help messages show at once.
  Hide the line while the bar is up.
- QUALITY: on setup step 4, Hold me is the filled primary and Start talking is a plain full-width button.
  The way forward looks less important than the practice, and a person may think they must hold before they can continue.
  Either make Start talking the primary once the practice is done, or say "or skip" in the practice text.
- POLISH: the Help popup's `h2` keeps the browser's default margins, which leaves a tall empty band above the heading (very visible on the phone sheet).
- POLISH: the resting hint opens straight below a navigation row and covers the next row (Runs hides About you).
  Open it to the right of the rail.
- POLISH: on Most held, "Only you, the owner, see this list" sits right against the last bar.
  The bars stop at 440 px inside a full-width card, so the right half of the card is empty at a desk.
- POLISH: on the phone the reminder line stretches the full width, but its close × sits right after the text with dead space beyond it.
  Give the text `flex: 1` so the × goes to the edge.
- POLISH: after a practice hold inside Help, Help closes, so its "That is it" confirmation is never seen there.
  The card stands in for it, which is fine; the dead copy could go.

## 7. Phone and themes

There is no sideways scrolling at 390 px.
The navigation wraps onto two lines, so nothing is hidden.
Nothing is cut off apart from the reminder line, which floats over the last bubble of the transcript; that is acceptable because it can be closed.
Light and dark are both readable: dim text is about 6:1 on panel-2 in dark and about 7:1 in light, and the accent links pass.
The holding ripple reads well in both themes.

## 8. Keep

One card and one gesture for everything, taught three times: by the Help popup with a real "Hold me" to practise on, by the setup step, and by quiet, closable reminders that stop once the person has held things on 3 days.
The ripple that fills the held control is the right single moment of motion.

**a-one-gesture: 1 blocker (the next press is eaten after a touch hold, so Close does nothing on the first tap). Verdict: fix.**
