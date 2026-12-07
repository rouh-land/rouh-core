# Handoff: the chat's buttons, circles and one line

## Journeys and targets
All seven in journeys.md, met in the prototype (critic round 7) and in the build: Dictate 1 press from any state; type 1 press; voice conversation 1 press; read every answer 1 press, the same state under answers and in Chat Settings; read one answer 1 press; Chat Settings 1 press from the open box; Fork 1 press, right after Dictate.

## What moved
| Thing | Before | Now |
|---|---|---|
| Dictate | in the voice panel | the box's right end, always, a microphone, right before Fork |
| Voice conversation (`#micBtn`) | in the voice panel, a microphone | its own round button, a wavy line; gives its place to Send once there is text; lit while on |
| Voice replies (`#voiceBtn`) | in the voice panel | under each answer beside Read this aloud (`.act-sayall`, On/Off), and a row in Chat Settings; the button itself stays in the page, unseen, as the setting's holder |
| Voice panel (speaking person) | on the box | gone; its no-key note opens from Dictate or the wave (`voiceNeedsKey`) |
| Attach | paperclip | a round +; still folds Make a picture into a small menu on a narrow phone |
| Point, picture, model, Settings, Incognito | always | once the box is opened |

## States
Idle (one line), open and empty, typing (Send in the wave's place), an answer being written (Stop on the idle line too), dictating (note above, box open), voice conversation on (wave lit, line stays one line), sound waiting for a press, no voice key, read answers aloud on and off, one answer being read (stop square).

The box is idle when it is empty, its words are not focused, nothing is attached or asked for, and no panel of it is open; a press inside the open box keeps it open, so a tool is never pulled from under the pointer (`composerShape`, app/transcript.js).

## Tokens, both themes
Rouh's own: `--panel`, `--panel-2`, `--line`, `--text`, `--dim`, `--accent`, `--accent-soft`, `--accent-ink`, `--bad`, each already defined for dark and light. New sizes: the box's circles 34 px at a desk (30 in a narrow column) and on a phone, each with a 44 px target on a phone (`::before` / `::after` insets); the head's circles stay `--top-chip` (38 on a phone). Box radius 24 px open, full when idle. Pills (Settings, the model) radius 999 px, the title pill's ground and border.

## Dropped, and why
The "off" badge on the voice conversation button: off is how it rests, not a fault. The speaking-person icon and its panel: every control it held has a place of its own now.

## Open
At a desk the head is a text title, not a pill, so "Settings looks like the title" holds on a phone, where the title is a pill. The desk head's circles (30 px) are not larger than the box's (34 px); the desk head was left as it is.

## Added the same day (Petar's follow-up)
- The box's corner radius is a button's radius plus the 6 px room round it (`--ctl-pad`), so the corner buttons sit concentric in the corners: 23 px for the 34 px buttons; the idle line is a full pill with the same 6 px room.
- The strips of forks that are not open beside the chat have half circles at the top and the foot.

## Second follow-up, the same day
- Incognito left the box: it is a large circle at the right end of General's head, beside the canvas button, and only in General (`#crumbProject.is-general`); other chats and forks do not show it.
- Settings keeps its sliders icon beside the word at every width.
- The wave stands first and the microphone after it, so the microphone is at the right end of the idle line; with text the wave gives way and the microphone stands right before Fork.
- The attach menu by the same rule as the box: pill rows 44 px tall, the menu's corners 22 + 6 = 28 px, the focus ring round.

## Third follow-up, the same day
- The idle line is a circle tall plus 6 px round it (48 px with the border); its words have no air of their own.
- Make a picture's settings: one row of 34 px pills that slides sideways on a phone, the close a 34 px circle held at the row's right end with the same 6 px to the box's edge; the Claude Code fullness line is always on the box's top edge, never through the row.
- The fork icon goes down: the branch leaves the line at the top and its arrow points right at the bottom.
