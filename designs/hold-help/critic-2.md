# Critic, round 2: direction A, "one gesture"

Read: brief, journeys, states, the design guide, the prototype's code, and every screenshot in `.design/shots/designs/` and `.design/shots/states/`.

## 0. Works as delivered

- **BLOCKER: the big blue "Hold me" does nothing when it is pressed rather than held.** In the Help popup and on the last setup step it is the one filled button, and Help moves focus straight onto it. A quick tap only flickers the ripple. Enter or Space from the keyboard does nothing at all, and no word tells the person what went wrong. A newcomer's first act on a filled button is to tap it, so the practice fails exactly where it is meant to teach. The fix: on a short release, the line beside it says "Keep holding until it fills." With Enter or Space it shows the practice result, and says that with a keyboard you press ? then Enter on anything.
- **QUALITY: `#empty` does not open its state.** `drawMost()` runs before the address is read, so emptying `DATA.most` afterwards never redraws. Both empty screenshots show the full list of five, so "Nothing held yet" has never been seen. Call `drawMost()` after the address states, or from `go('about')`.
- No script errors in the states shot. The ripple, the card, the hint, the lost line and the practice result all render.

## 1. Journeys

| # | Journey | Measured | Target | Verdict |
|---|---|---|---|---|
| 1 | Hold to learn (phone) | 1 hold of 480 ms, a ripple, then a card fixed above the message box with no scrolling. Name plus 1-2 sentences, and the Guide link when there is one. | 1 hold, 2 s | Met |
| 2 | Learn at a desk | Resting the pointer for 1 s gives one line plus "Hold it for more." (0 clicks). A long click gives the card (1). ? then a click, or ? then Enter on the focused thing, gives the card. Tab focus sets `aria-description`. | 0-1 click | Met |
| 3 | Ask Help | 1 press opens the popup: the ways for this device, a practice button, then Open the Guide and Close. | 1 press, 5 s | Met by hold. Missed by tap and keyboard, see the blocker above. |
| 4 | Practise while setting up | 1 hold gives "That is it. Hold anything else the same way." | 1 hold, 5 s | Met by hold, with the same tap and keyboard gap |
| 5 | Reminded | A small pill line with a Close, on a gap of 0, 1, 2, 4 and 7 days, at most 5 times, and never once learned. | 0-1 press | Met |
| 6 | Seem lost | After A-B-A-B within a minute: "Looking for something? Hold any name in the menu to see what is behind it." Once a day, never once learned. | 0-1 press | Met |
| 7 | Owner's most held | About you is 1 press. The list with counts and bars shows with no scrolling at 1440 and at 390. | 1 press, 3 s | Met |
| 8 | Ask Rouh in chat | Not shown, and the prototype cannot show it. The registry is shaped to be read by the chat, with a name, a say and a route. | 1 message | Not testable here. Prove it in the build. |

## 2. Must keep

- **Holds that already do something:** present. The opt-out list in `OWN` covers draggable rows, `data-hold-own` (hold to talk), text fields, images, video, and links inside a paragraph or list item. The script confirms that holding Hold to talk opens no card. Text in paragraphs and cards is never caught, because the climb looks for a button, a nav row or a heading. Navigation links do lose the phone's link preview on purpose, which states.md allows (it protects links in an answer).
  - **QUALITY:** in the real app, a drag row or a picture that is not `draggable="true"` or `<img>` (a sortable handle, a CSS background picture) would be caught by a nearby button. Make the opt-out a marked attribute that the build's control check also reads, rather than a list of selectors.
- **The Guide one link away:** present. The card has "Read more in the Guide" when the entry has a route, and the Help popup has "Open the Guide".
- **The (?) beside a page's name stays and carries the tip:** present (`#spot`): "Tip: hold anything to see what it does."
- **Reminders are small lines, closeable, never a modal, and stop once learned:** present (`#learned` shows none).
- **Keyboard and screen readers:** partly present. There is ? plus Enter, a focus move to Close, `aria-description` on focus, and an All keys sheet.
  - **QUALITY:** `aria-description` is set only inside `focusin`, so a screen reader may already have spoken the control before the attribute exists. Set it when the page draws.
  - **QUALITY:** the explain bar says "Click anything" and the desk Help lists only mouse ways. Neither tells a keyboard user to press Tab to the thing and then Enter.
- **Every control has an entry, and a check fails without one:** present in principle. A control with no entry still shows its own name, with "Rouh has no explanation of this yet." The failing check is a build matter and is not shown.

## 3. Structure

This is a real rethink, not a restyle. One card answers every way in: a hold, a long click, ? then a click, the (?) icon and the Help practice. One registry feeds the card, the one-line hint, the screen-reader description and the owner's count. Help becomes a popup that teaches the gesture and lets the person try it, as the owner asked, with the Guide below.

- **QUALITY:** the setup practice only changes a sentence. The person learns the gesture but first sees the card they will get from it later, somewhere real. Let the practice hold open the real card about the practice button ("This is what a hold shows ..."), so the card's first appearance is in a safe place.

## 4. MUST states

1. A hold on text, a link in an answer, a picture or a drag row: **handled** (see section 2).
2. A hold that moves: **handled**. 10 px of movement clears the timer and the ripple.
3. A long explanation at 390 px: **handled**. The card is pinned above the composer at 60 vh, scrolls inside itself, and stops short of the message box in `#card` and `#spot` at phone width.
4. Near the edge at a desk: **handled**. The Fork card is clamped 8 px inside the right edge.
   - **QUALITY:** low on the screen, the card opens upwards, but by too little. At 1440 the Fork card lies over the message box and hides what was typed, while it explains "Sends what you typed". Put it above the composer's top edge, or beside the button.
5. A button with no entry: **handled**. It shows its own name, its `title` and "Rouh has no explanation of this yet."
6. Help on a phone: **handled**. A sheet at the foot, Hold me at 44 px, and Open the Guide and Close on one line within thumb reach.
7. Learned: **handled**. There is no reminder, and the lost hint checks `learned()` too.
8. Explain mode, then Escape: **handled** in code. Escape clears the bar, and the next click is ordinary. At 390 the bar is cut off, though (section 7).

SHOULD states:

- **Handled:** reduced motion is a plain fill.
- **Handled:** the same thing held twice closes the card. It closes when the second hold completes rather than on release, which is acceptable.
- **QUALITY:** the empty Most held list is written but never shown (section 0).
- **QUALITY:** being offline is not handled. Holds are counted in memory only.

## 5. Truth

- One view of counts: About you shows 41, 33, 27, 12 and 6, and the bars are in proportion. A new hold adds to the same list. Nothing disagrees.
- The figures are made-up shell data and are labelled as such in the code.
- **POLISH:** "Hold anything" is the owner's phrase, but text, pictures and answer links deliberately do nothing. The phone line in the Help sheet already says "any button, icon or name", and the desk line ("Hold the mouse button down on anything") could say the same.

## 6. Visual discipline

- One accent (the blue), used for the ripple, the practice button, links and the bars. No semantic colours, no left-border cards, no gradients and no emoji. The dashed practice box turning solid blue when done is a good, quiet use of state.
- One primary button per view: the setup screen and Help each have one (Hold me). On setup, Start talking is rightly the plain one.
- **QUALITY:** every ordinary quick click on any button starts the ripple's ring and fill for the length of the press. At a desk that is a blue flicker on every click of every control. Start the visible ripple about 120 ms into a press, so that only an actual hold draws it.
- **QUALITY:** on the setup step, the "Tip: hold anything" reminder line shows at the same time as the practice that teaches the same thing. Hide reminders while a practice is on screen.
- **POLISH:** the Help heading sits under a large empty band (the h2's default top margin plus the padding) and is louder than the rest of the popup. Zero the margin and bring it to about 17 px, like the All keys sheet.
- **POLISH:** opening Help with the mouse puts a heavy focus ring round Hold me, so it reads as already selected. Keep the move of focus, but only show the ring for keyboard opens.
- **POLISH:** "Only you, the owner, see this list." sits 10 px under the last bar and reads as that bar's caption. Give it the card's normal gap.
- **POLISH:** at a desk the explain bar, fixed at top centre, covers the page name's (?) icon.

## 7. Phone and themes (390 px)

- **BLOCKER: the explain bar is cut off at 390.** In `explain-light-phone`, "Stop" is clipped and its Esc key runs past the bar's border and off the screen, because of `white-space: nowrap` with three items. Let it wrap to two lines under about 480 px, or drop All keys and the kbd at that width.
- No sideways scrolling. The navigation wraps, so no strip hides anything.
- **POLISH:** the reminder pill at phone width spans the screen, but its Close sits right after the text, leaving an empty end (in `#lost` it is right). Give the text `flex: 1` so Close sits at the end.
- **POLISH:** the reminder line floats over the last row of content (Calendar, the first chat bubble). The content scrolls, so this is acceptable, but a bottom padding on the canvas equal to the line's height while it shows would stop it hiding the last row.
- Contrast: dim text on panel-2 is about 6:1 in dark. In light, dim is about 7:1, the accent link about 5:1, and white on the light accent about 5:1. Both themes read well, and the ripple's ring and fill show in both (`holding-*`).

## 8. Keep

One card for every way in, fed by one registry, with the ripple that grows from under the finger and then turns into the card. It answers the hold, never fires early and never fights a hold the page already owns. Keep that exact feel, and the Help popup that ends in a practice button reading "That is it."

**Direction A: 2 blockers (Hold me does nothing on a tap or from the keyboard; the explain bar is cut off at 390 px). Verdict: fix.**
