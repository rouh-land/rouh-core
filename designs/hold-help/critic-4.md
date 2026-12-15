# Critic, round 4: direction A, "one gesture"

Read: the brief, journeys, states, the design guide, the prototype's code, and every screenshot in `.design/shots/designs/` (4) and `.design/shots/states/` (56).

## 0. Works as delivered

- No script errors in any state. The ripple, card, hint, explain bar, Help popup, tip line, lost line, Most held, the empty list and the learned state all render and respond.
- Round 3's misplacement is fixed. After a hold on Hold me in Help, the card now stands under the Help button instead of at 8, 8 (`practised-*-desk`). On a phone it sits above the message box (`practised-*-phone`).
- **BLOCKER: practising in Help still throws Help away, and with it the Guide.** `practised()` calls `show()`, `show()` calls `helpShow(false)`, and the comment ("In Help, which closes for it") says that is now on purpose. So on the first card a newcomer ever sees:
  - "Open the Guide" is gone, and the practice card has no `route`, so it shows no "Read more in the Guide" either. The Guide is now three presses away: Close, Help, Open the Guide. The must-keep list asks for the Guide one link away from the Help popup, and journey 3 ends on "or Open the Guide".
  - "That is it. Hold anything else the same way." and the solid blue border are set on a box nobody sees until Help is opened again.

  The smallest fix is to give the practice card a route to the Guide's help lesson, so "Read more in the Guide" shows on it. The better fix is the one round 3 asked for: when the hold comes from Help, leave Help open and show the card's words in the practice box (as the setup step does), with Open the Guide still under it.
- **QUALITY: the keyboard practice in Help drops focus.** Enter on Hold me runs `practised()`, which hides Help while Hold me has focus. `show()` is called without `'key'`, so focus does not move to Close and falls to the page body. A screen reader hears nothing. Pass `'key'` from the keyboard path.
- **QUALITY: ? then Enter on the setup step's Hold me still gives an empty card titled "Practice".** The practice hit from `entryOf` has no `say`, and this path does not count as practised. Give the practice entry words, and send ? + Enter on a `[data-practice]` to `practised()`.

## 1. Journeys

| # | Journey | Measured | Target | Verdict |
|---|---|---|---|---|
| 1 | Hold to learn (phone) | 1 hold of 480 ms, the ripple from 140 ms, then the card pinned above the message box: name, 1-2 sentences, Read more in the Guide, Close. No scrolling (`card-*-phone`, `held-*-phone`). | 1 hold, 2 s | Met |
| 2 | Learn at a desk | A resting pointer gives one line plus "Hold it for more." after 1 s, with no click (`hint-*`). A long click or ? then a click gives the card. `aria-description` is set when the page draws. | 0-1 click, 2 s | Met |
| 3 | Ask Help | 1 press shows the three ways, Hold me and Open the Guide (`help-*`). Practising then closes Help, and the Guide goes with it (section 0). | 1 press, 5 s | Answer met. Action after practising is broken: the Guide is three presses away. |
| 4 | Practise while setting up | 1 hold. Help is not involved, so the card stands by the button and the box says "That is it." | 1 hold, 5 s | Met by touch, mouse and Enter. ? + Enter gives an empty card (QUALITY). |
| 5 | Reminded | A pill with Close, on gaps of 0, 1, 2, 4 and 7 days. It hides after a hold and never shows once learned (`learned-*`). | 0-1 press | Met |
| 6 | Seem lost | After A-B-A-B within a minute: "Looking for something? Hold any name in the menu to see what is behind it." Once a day, never once learned (`lost-*`). | 0-1 press | Met |
| 7 | Owner's most held | 1 press on About you. Five rows with counts and bars, no scrolling at either width (`about-*`). | 1 press, 3 s | Met |
| 8 | Ask Rouh in chat | Not shown in a prototype. The registry has a name, words and a route a chat can read. | 1 message | Prove it in the build. |

## 2. Must keep

- **Holds that already do something keep working:** present. `OWN` gives way to drag rows, `data-hold-own` (Hold to talk), fields, pictures, video and links inside text.
- **The Guide one link away from every explanation with a lesson, and from the Help popup:** present on every card with a route and in Help. **Missing right after practising in Help** (the blocker).
- **The (?) stays and says "Tip: hold anything to see what it does.":** present (`spot-*`).
- **Reminders are small closeable lines, never a modal, and stop once learned:** present.
- **Keyboard and screen readers have a way in:** present. ? then a click or Tab and Enter, the All keys sheet, and `aria-description`. The desk Help line now reads "Or press ?, then click it, or Tab to it and press Enter." Good.
- **Every control has an entry, and a check fails without one:** shown in principle. An unregistered button gives its own name and "Rouh has no explanation of this yet." The check itself belongs to the build.

## 3. Structure

This is a real rethink, not a restyle. There is one card for every way in, one registry behind the card, the hint, the screen-reader line and the owner's count, and Help is now a popup that teaches by letting you try, with the Guide below it.

## 4. MUST states

1. A hold on text, an answer's link, a picture or a drag row: **handled.**
2. A hold that moves: **handled** (10 px clears it).
3. A long explanation at 390 px: **handled** (pinned above the composer, at most 60 vh, scrolls inside).
4. Near the edge at a desk: **handled.** The Fork card is clamped and sits above the composer (`card-*-desk`). The practice card now stands under Help.
5. A button with no entry: **handled.**
6. Help on a phone: **handled.** It is a sheet at the foot, Hold me is 44 px, and Open the Guide and Close share the thumb line (`help-*-phone`).
7. Learned: **handled.**
8. Explain mode, then Escape: **handled.**

SHOULD (QUALITY only):

- Reduced motion: handled.
- Held twice toggles shut: handled.
- Most held when empty: handled (`empty-*`).
- **QUALITY:** offline holds are still counted only in memory.

## 5. Truth

- The counts are the same everywhere: 41, 33, 27, 12 and 6, with bars in proportion, and a hold adds to the same list.
- Every figure is the shell's made-up data. Nothing is invented on the help layer itself.

## 6. Visual discipline

- One accent (the blue) in both themes. No semantic colours, left-border cards, gradient washes or emoji. Each view has one filled button, apart from the shell's Send.
- **QUALITY (carried over):** at 390 px the two-line explain bar still covers the whole navigation (`explain-*-phone`). Those rows are what a person in explain mode wants to tap. Put the bar at the foot above the composer at phone width, or push the page down.
- **POLISH (carried over):** the Help heading still has an empty band of about 30 px above it and is about 21 px, louder than everything in the popup (`help-*-desk`). Zero its margin and make it 17 px.
- **POLISH (carried over):** after a mouse press, focus is still moved in code to Close on the (?) card (`spot-*`) and to Hold me in Help (`help-*`), so both carry a heavy ring. Move focus only when the opening came from a key.
- **POLISH (carried over):** at a desk the explain bar sits over the page name's (?) (`explain-*-desk`).
- **POLISH (carried over):** "Stop" and the Esc key cap touch. Give the button a gap of 6 px.
- **POLISH (carried over):** the explain bar and the tip line show at once and say the same thing (`explain-*`). Hide the line in explain mode.
- **POLISH:** "Only you, the owner, see this list." is still close under the last bar (`about-*`). Give it 12-16 px above.
- **POLISH (carried over):** in dark, the setup step's dashed practice box is barely visible (`setup-dark-*`). Use `--dimmer` for the dashes.
- **POLISH:** the keyboard practice card ends with "Tip: hold anything to see what it does." (`practice-key-*`), which is the one way a keyboard person cannot use. Leave the tip off there.
- **POLISH (carried over):** the empty state puts a `<p>` inside the `<ol>`.

## 7. Phone and themes (390 px)

- No sideways scrolling in any state. The navigation wraps, so nothing is hidden. Nothing is cut off.
- **POLISH (carried over):** the tip pill's Close sits after the text rather than at the pill's end (`a-one-gesture-*-phone`, `about-*-phone`, `explain-*-phone`). Give the `p` `flex: 1`.
- Contrast passes in both themes. Dim text on panel-2 is about 6:1 in dark and 7:1 in light, the accent link and the white-on-accent button about 5:1 each, and the ripple's ring and fill show in both (`holding-*`).

## 8. Keep

Keep one card for every way in, fed by one registry. Keep the fill that grows from under the finger, waits 140 ms so a click stays clean, and never fights a hold the page already owns. Keep the Help popup that teaches by letting you try, and the plain "Keep the mouse button down until it fills." answer to a short press.

**Direction A: 1 blocker (practising in Help closes Help, and the practice card has no Guide link, so the Guide is three presses away). Verdict: fix.**
