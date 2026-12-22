# Handoff

Built in `rouh/static/app.css` (the last section), `app/composer_extras.js`, `app/transcript.js` and `app/controls.js`.

- **One switch.** `html.kb-up`, set only by `keyboardUp` in `app/controls.js`. Everything that steps aside hangs on it: the tabs at the foot, the side bars, the row under the title. Nothing else may measure the keyboard.
- **The box.** `+`, Settings, words, sub-chat, microphone, last spot. The last spot is the wave, Send or Stop. With words typed during an answer it is Send, and there is no Stop (the owner, 22 December 2026, after trying it).
- **An answer's row.** One line. The order is in the style sheet; what does not fit is behind More (`actsFit`).
- **The title.** Never moves. A tap on the box first makes the page as tall as the keyboard will leave it, then gives the box the focus (`makeRoom` in `app/controls.js`), so an iPhone has no reason to slide the window. Measured in the app on an iOS 26 simulator: 345 pixels of slide before, none after, through four openings and closings.
- **A finger on the box** moves only what can scroll in the box.

## Tokens

Rouh's own, unchanged, in both themes: `--panel-2`, `--line`, `--text`, `--dim`, `--accent`, `--accent-ink`, `--accent-soft`, `--bad`, `--shadow`, `--ctl-h` (34 px).
New: `--act` (an icon under a message: 34 px on a phone, 30 between two bars on the smallest, 26 at a desk) and `--act-sw` (its switch: 38, 32, 34).

## Measured, 430 by 932 with a keyboard of 347

Conversation seen while typing: 14.5 lines before and 18.9 after with one bar; 12.7 before and 18.9 after with two. Its width: 364 or 320 pixels before, 408 after.

## Corrected by the owner after trying it on the iPhone, 22 December 2026

Latest is round and blue, in the middle. Say it more simply and Read this aloud are always on the line. The level bar and the fullness line are where they were. No Stop above the box, and no notices about the switch. The words keep clear of the buttons under them.
