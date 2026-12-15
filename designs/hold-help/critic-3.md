# Critic, round 3: direction A, "one gesture"

Read: the brief, journeys, states, the design guide, the prototype's code, and every screenshot in `.design/shots/designs/` (4) and `.design/shots/states/` (56).

## 0. Works as delivered

- No script errors in any state. The ripple, the card, the hint, the explain bar, the lost line, the empty list and the learned state all render.
- Round 2's blocker on Hold me is fixed. A short press now says "Keep the mouse button down until it fills." (or "Keep your finger on it"), and Enter says "On a keyboard: press ? outside a box, then Tab to anything and press Enter." (`practice-key-*`).
- **BLOCKER: holding Hold me in the Help popup throws Help away and drops the card in the top-left corner.** `practised()` calls `show()`, and `show()` calls `helpShow(false)` first. The Help popup is hidden before `place()` measures the button, so the button's rectangle is all zeros and the card lands at 8, 8. On a desk (`practised-dark-desk`, `practised-light-desk`) it sits over the brand, the Help button, the Schedule row and the page's name, far from where the mouse is. On both widths the Help popup is gone, and with it:
  - the practice box's "That is it. Hold anything else the same way." and its solid blue border, which are set and never seen;
  - "Open the Guide", which journey 3 and the must-keep list want one link below.

  This is the first card a newcomer ever sees, and it is the one moment the owner asked for. Fix: when the hold comes from the Help practice, keep Help open and show the result in place, as the setup step does. Either open the card beside the practice box with Help still under it, or show the card's words inside the practice box. Whichever you choose, measure the anchor before hiding anything.
- **QUALITY: a keyboard user can never finish the practice.** If they follow the line in the practice box, pressing ? closes Help (`explain(true)` calls `helpShow(false)`). If they press ? while focused on Hold me and then press Enter, they get a card titled "Practice" with no words, because the practice entry has no `say`. Give the practice entry its own words, and let ? followed by Enter on Hold me count as practised.

## 1. Journeys

| # | Journey | Measured | Target | Verdict |
|---|---|---|---|---|
| 1 | Hold to learn (phone) | 1 hold of 480 ms. The ripple starts at 140 ms. The card is pinned above the message box with its name, 1-2 sentences and the Guide link, and needs no scrolling (`card-*-phone`, `held-*-phone`). | 1 hold, 2 s | Met |
| 2 | Learn at a desk | Resting the pointer for 1 s gives one line plus "Hold it for more." with no click (`hint-*`). A long click gives the card. ? then a click gives the card. `aria-description` is set when the page draws. | 0-1 click, 2 s | Met |
| 3 | Ask Help | 1 press opens the ways, the practice and the Guide. A hold on Hold me then closes Help and misplaces the card (section 0). | 1 press, 5 s | Answer met. Action broken: the practice result and the Guide link vanish. |
| 4 | Practise while setting up | 1 hold. Help is not open here, so the card is placed by the button and the box turns "That is it." | 1 hold, 5 s | Met by mouse and touch. The keyboard user cannot finish (section 0). |
| 5 | Reminded | A pill with Close, shown on gaps of 0, 1, 2, 4 and 7 days. It hides on the first hold of the day and is never shown once learned (`learned-*` has no line). | 0-1 press | Met |
| 6 | Seem lost | After A-B-A-B within a minute: "Looking for something? Hold any name in the menu to see what is behind it." Once a day, never once learned (`lost-*`). | 0-1 press | Met |
| 7 | Owner's most held | 1 press on About you. Five rows with counts and bars, no scrolling at 1440 or at 390 (`about-*`). | 1 press, 3 s | Met |
| 8 | Ask Rouh in chat | The prototype cannot show this. The registry carries a name, the words and a route, so a chat can read it. | 1 message | Not testable here. Prove it in the build. |

## 2. Must keep

- **Holds that already do something keep working:** present. `OWN` lets the page's own hold win for drag rows, `data-hold-own` (hold to talk), fields, pictures, video, and links in paragraphs and lists. The script confirms that holding Hold to talk opens no card. Paragraph text is never caught.
- **The Guide one link away:** present in every card that has a lesson, and in Help, except right after a practice in Help (the blocker above).
- **The (?) beside a page's name stays and says "Tip: hold anything to see what it does.":** present (`spot-*`).
- **Reminders are small closeable lines, never a modal, and stop once learned:** present.
- **Keyboard and screen readers have a way in:** present. There is ? plus click or Enter, focus moves to Close, `aria-description` is set when the page draws, and there is an All keys sheet.
  - **QUALITY:** the desk Help popup still lists only "Or press ? and then click it." The Tab-and-Enter way shows only after pressing Enter on Hold me. Make the third line "Or press ?, then click it or Tab to it and press Enter."
- **Every control has an entry, and a check fails without one:** shown in principle. A control with no entry gives its own name and "Rouh has no explanation of this yet." The failing check itself belongs to the build.

## 3. Structure

This is a real rethink, not a restyle. One card answers every way in: a hold, a long click, a resting pointer (as one line), ?, the (?) icon and the practice. One registry feeds the card, the hint, the screen-reader description and the owner's count. Help is now a popup that teaches the gesture and has you try it, with the Guide below, as the owner asked.

## 4. MUST states

1. A hold on text, a link in an answer, a picture or a drag row: **handled.**
2. A hold that moves: **handled.** 10 px of movement clears the timer and the ripple.
3. A long explanation at 390 px: **handled.** The card is pinned above the composer, at most 60 vh high, and scrolls inside itself.
4. A thing near the edge at a desk: **handled.** The Fork card is clamped inside the right edge and now sits above the composer instead of over it (`card-*-desk`). The practice card's corner placement is a separate bug, covered in section 0.
5. A button with no entry: **handled.**
6. Help on a phone: **handled.** It is a sheet at the foot, Hold me is 44 px, and Open the Guide and Close share one line within thumb reach (`help-*-phone`).
7. Learned: **handled.** No reminder line and no lost line.
8. Explain mode, then Escape: **handled.** At 390 px the bar now wraps to two lines and nothing is cut off.

SHOULD states (QUALITY only):

- Reduced motion: handled, as a plain fill.
- The same thing held twice: handled. The card shuts on the second completed hold.
- Most held when empty: handled now. "Nothing held yet. What people hold most shows here." (`empty-*`)
- **QUALITY:** offline holds are still counted only in memory.

## 5. Truth

- The counts agree everywhere: 41, 33, 27, 12 and 6, with bars in proportion. A hold adds to the same list. Nothing contradicts anything else.
- All figures are made-up shell data and are labelled as such. Nothing is invented on the help layer itself.

## 6. Visual discipline

- One accent (the blue) in both themes. No semantic colours in play, no left-border cards, no gradient washes and no emoji. Each view has one filled button, apart from the shell's own Send.
- The ripple now starts at 140 ms, so an ordinary click no longer flickers blue. Good.
- **QUALITY:** at 390 px the two-line explain bar covers the whole navigation: Help, Schedule, Decisions and Runs (`explain-*-phone`). Those rows are exactly what a person in explain mode wants to tap. Either put the bar at the foot, above the composer, at phone width, or push the page down while it shows.
- **POLISH:** the Help heading still sits under an empty band of about 30 px (the h2's default top margin), and at about 21 px it is louder than the cards it introduces. Zero its margin and make it 17 px, like the All keys sheet.
- **POLISH:** a mouse press on (?) moves focus to Close, so Close carries a heavy ring (`spot-*`). The same happens to Hold me when Help opens. Move focus only when the opening came from the keyboard, or rely on `:focus-visible` and do not focus in code after a pointer press.
- **POLISH:** at a desk the explain bar, fixed at top centre, covers the page name's (?) icon (`explain-*-desk`).
- **POLISH:** in the explain bar the Esc key cap touches the word "Stop". Give the button `gap: 6px`.
- **POLISH:** the explain bar and the tip line show at the same time and say the same thing. Hide the line while explain mode is on, as Help already does.
- **POLISH:** "Only you, the owner, see this list." still sits about 6 px under the last bar and reads as that bar's caption (`about-*`). Give it a 12-16 px top margin.
- **POLISH:** in dark, the dashed practice box on the setup step is barely visible (`setup-dark-*`). Use `--dimmer` for the dashes so the box reads as a place to try something.
- **POLISH:** "Hold anything" promises more than happens, since text, pictures and answer links deliberately do nothing. The desk line in Help could say "any button, icon or name", as the phone line already does.
- **POLISH:** the empty list puts a `<p>` inside the `<ol>`. Put it outside the list, or make it an `<li>`.

## 7. Phone and themes (390 px)

- No sideways scrolling in any state.
- The navigation wraps onto a second line, so no strip hides anything.
- Nothing is cut off. The explain bar now wraps.
- **POLISH:** the tip pill's Close still sits after the text rather than at the end of the pill (`a-one-gesture-*-phone`, `about-*-phone`). Give the `p` `flex: 1`. The lost line, whose text wraps, already looks right.
- Contrast passes in both themes. Dim text on panel-2 is about 6:1 in dark and about 7:1 in light. The light accent link and the white-on-accent button are each about 5:1. `--dimmer` on the rail is about 5.4:1 in both themes. The ripple's ring and fill show in both themes (`holding-*`).

## 8. Keep

One card for every way in, fed by one registry. The fill grows from under the finger, waits 140 ms so that clicks stay clean, then becomes the card. It never fights a hold the page already owns. Keep that, the Help popup that teaches by letting you try, and the plain "Keep holding until it fills" answer to a tap.

**Direction A: 1 blocker (holding Hold me in Help closes Help, losing "That is it" and the Guide link, and drops the card at the top-left corner). Verdict: fix.**
