# Handoff

Built in `rouh/static/app.css` (the last section), `app/composer_extras.js`, `app/transcript.js` and `app/controls.js`.

- **One switch.** `html.kb-up`, set only by `keyboardUp` in `app/controls.js`. Everything that steps aside hangs on it: the tabs at the foot, the side bars, the row under the title. Nothing else may measure the keyboard.
- **The box.** `+`, Settings, words, voice conversation, Dictate, sub-chat, last place. The last place is Send with something in the box, Stop while an answer is written and it is empty, and nothing otherwise.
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

The + menu, the same day ("make it like Anthropic's Claude setup"): one menu over the button, Camera, Photos, Files, a line, Make a picture. Camera is live in the keyboard's room (`footRoom`, `camOpen`); Photos is iOS's own grid in the same room where Rouh's iPhone app draws it (`rouhPick`, rouh-mobile), and the phone's own chooser anywhere else, since no page can read the photo library or skip iOS's Photo Library or Choose Files; Files opens at once.
