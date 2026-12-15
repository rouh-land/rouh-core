# Critic round 1: hold for help, direction A (one gesture)

Reviewed: brief.md, journeys.md, states.md, the prototype `a-one-gesture/index.html` (read in full), and every screenshot in `.design/shots/designs/` and `.design/shots/states/`.
The shell is a stand-in; the help layer is what is judged.

## 0. Works as delivered

- No script error seen; every state screenshot shows its state (card, Help popup, explain bar, ripple, held card).
- **QUALITY** - "All keys" in the explain bar has no handler: a press that does nothing. Not a main action, but it is the only control in that bar besides Stop. Wire it to a list of keys, or take it out.
- **QUALITY** - The `hint` screenshot does not show the hint. The card from the earlier hold is still open, and the code refuses a hint while a card is open (`if (!hit || OPEN) return`), so the one picture meant to prove the resting-pointer journey shows a card and a highlighted Synapse row with no hint. Re-shoot with no card open.

## 1. Journeys

| # | Journey | Clicks to answer | Target | Verdict |
|---|---|---|---|---|
| 1 | Hold to learn (phone) | 1 hold (480 ms), card opens at the foot area, answer visible without scrolling | 1 hold, 2 s | Met |
| 2 | Learn at a desk | Long click: 1. `?` then click: 1 key + 1 click. Resting pointer: 0 (not proven, see above). Tab focus for a screen reader: **not built** - no control carries the entry's line (`aria-describedby` or similar), and focus shows nothing. Only `?` then Tab then Enter reaches a card from the keyboard. | 0-1 click, 2 s, and the same line on Tab focus | **BLOCKER** - the screen-reader part of the journey is missing |
| 3 | Ask Help | 1 press, popup says how help works on this device, practice button, Open the Guide below | 1 press, 5 s | Met |
| 4 | Practise while setting up | Not drawn. The practice button exists inside Help and could be reused, but the setup screen's last step is not shown. | 1 hold, 5 s | **QUALITY** - draw it, even as one frame |
| 5 | Be reminded until it sticks | 0-1 press: the tip line is there with Close | 0-1 press | Met on look; fails on "until it sticks" (see MUST 7) |
| 6 | Seem lost, get one hint | Not drawn and not in the code: there is no lost hint at all | 0-1 press | Folded into the MUST 7 blocker |
| 7 | Owner finds naming problems | "What people hold most" sits on the Clockwork page, where every person would see it, not on About you as the brief says | 1 press to About you, 3 s | **QUALITY** - move it into an About you frame so the target can be counted |
| 8 | Ask Rouh in chat | Not a screen; nothing to judge | 1 message | n/a |

## 2. Must keep

- **BLOCKER** - "Holds that already do something on a phone keep working": the exclusion list is `textarea, input, select, [contenteditable], p, img, .answer-link`. Nothing excludes a row that drags (`[draggable]`, a drag handle) or hold-to-talk, and the microphone (Dictate) has a registry entry, so holding it opens a card instead of talking. Separately, `.hl-candidate` (the `-webkit-touch-callout: none` rule) is never applied to anything, so on an iPhone a hold on a navigation row (an `<a>`) would raise the system link preview and the help card together. Name the controls that own their hold and show them passing through.
- Guide one link away: present. "Read more in the Guide" in the card when the entry has a lesson; "Open the Guide" in Help.
- (?) beside a page's name stays, and its card adds "Tip: hold anything to see what it does." Present.
- Reminders are a small closable line, never a modal: present. "Stop once learned": not built (MUST 7).
- Keyboard and screen-reader users have a way in: keyboard yes (`?`, Enter, Escape, focus to Close); screen reader only partly (see Journey 2). Counted under the Journey 2 blocker.
- Every control has an entry, with a check: the fallback card for an unknown button exists; the check itself is not a screen.

## 3. Structure

A real rethink, not a restyle: one gesture with one card, three desk ways in that all end at the same card, the old Help link turned into a popup that teaches the gesture and lets you try it in place. The (?) icons become one more door into the same card. This is the right shape for the brief.

## 4. MUST states

1. Hold on text, answer link, picture: handled. Row that drags and hold-to-talk: **failed** (blocker above).
2. Hold that moves: handled, 10 px cancels the timer and the ripple.
3. Long explanation at 390: wraps, `max-height: 60vh` and scrolls inside. It does not cover the composer in the `held` phone shot, but only by luck: the card sits at `bottom: 150px` while the phone composer is not fixed, so the gap is not tied to the composer. Handled on the evidence, fragile.
4. Near the edge at a desk: handled; the Fork card is moved in to 8 px from the right edge.
5. Button with no entry: handled; it says its own name. The fallback wording "This button: Fork." is thin - say the name and "No explanation yet" so the owner knows it is missing.
6. **BLOCKER** - Help popup on a phone is not a sheet at the foot. It floats 150 px above the bottom over the page, with page content showing below it (help-dark-phone, help-light-phone). The practice button is 44 px and Close and Open the Guide are reachable, but the state asks for a foot sheet. The phone card has the same placement.
7. **BLOCKER** - Learned: `DATA.learned` is never read. The tip line always shows, nothing hides it after holds on 3 days, and there is no lost hint to suppress. Show the rule and a learned frame with no line.
8. Explain mode then Escape: handled; the bar goes and the next click is ordinary.

SHOULD (QUALITY only):
- Reduced motion: handled, plain fill.
- Same thing held twice toggles shut: not built; a second hold reopens the same card.
- Most held, empty: not built; no "Nothing held yet" text.
- Offline counting: not shown.

## 5. Truth

- Counts agree: Fork 41 before a hold, 42 in both `card` and `held` frames on desk and phone; bars rescale with the top count. No disagreement.
- The numbers are made-up sample data, labelled as such in the code. Fine for a prototype.

## 6. Visual discipline

- One accent (the blue) in both themes. Pass.
- No semantic colours in play. Pass.
- One primary per view: the practice "Hold me" is accent-filled while the Send arrow is also accent-filled. Send belongs to the shell; acceptable, but in the Help popup "Hold me" should be the only filled button in view. **POLISH**.
- No walls of text: card copy is 1-3 sentences. Pass.
- No left-border cards, gradient washes or emoji. Pass.
- **POLISH** - The Help popup's three "ways" share one identical concentric-circle icon, though the code names them hand, eye, key. Either draw three icons or drop them.
- **QUALITY** - On a desk the tip line stays up while the Help popup is open: two help surfaces saying the same thing at once. Hide the line while Help is open (on the phone the card simply sits on top of it, at the same position).
- **QUALITY** - The desk Fork card covers the message box's left edge (card-dark-desk); fine for a moment, but place it above the composer, not across it.

## 7. Phone and themes

- No sideways scrolling at 390. Pass.
- Navigation wraps (Synapse on a second line). Pass.
- Nothing cut off in the help layer. The tip line covers the first "Most held" row in the opening phone shot; it is fixed, so content scrolls under it, but a line floating mid-screen at `bottom: 150px` reads as stuck. **QUALITY** - tie it to the foot like the sheet.
- **QUALITY** - The explain bar on a phone wraps to three lines and covers the navigation (explain-dark-phone). There is no `?` key on a phone, so either keep explain mode off phones or make it one line.
- Light and dark both readable. The help layer passes 4.5:1 (dim on panel-2 about 6:1, link blue on white about 5.3:1). The shell's `--dimmer` group labels ("Now", "Work") are about 3.9-4.0:1 in both themes. **POLISH**, shell only, but fix it if it is the real token.

## 8. Keep

The single card reached by every way in, and the Help popup that teaches the gesture by letting you do it on the spot ("Hold me" filling, then "That is it. Hold anything else the same way."). That is the onboarding the owner asked for; keep it exactly.

---

Direction A: 4 blockers (hold-owning controls not excluded; screen-reader line on focus missing; phone Help not a foot sheet; learned state and lost hint not built). Verdict: fix.
