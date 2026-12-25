# Handoff: Chief of Staff

Prototype: `a-his-side/index.html`, states by address (see the top of its script).

## Built as
- Chat: `rouh/static/app/chief.js` with `rouh/static/chief.css`. The draft or the wait is one node, `.cos`, always last in the conversation; a message sent for him is `.turn.user.cos-auto`; a run of them hides behind `.cos-fold`.
- Settings: `/anatomy/behaviour/chief-of-staff`, `rouh/static/chiefpage.js`.

## Data
`{type:"chief", draft: null | {id, report, state: trying|writing|ready, text?, about?}}` to every tab in the chat; the same object as `chief` on the report's row when a chat is read back; `chief_pick {draft, choice}` with the message he sends; `sent_for: true` on a message sent for him. Settings: `/api/settings/chief-of-staff`.

## Tokens
The chat's own, in both themes: `--accent` (dashed outline, the one filled button) with `--accent-ink`, `--line`, `--panel`, `--dim`, `--radius-s`. No new colour. Prototype light values: accent #0a6aa8, line #cdd3dc, dim #56616f; dark: accent #5ec2ff, line #2a323d, dim #98a5b6.
1.5 px dashed outline, solid while typed in and with no ring round it; the buttons always under the box, never over it (25 December 2026); 44 px buttons; label 12.5 px; 16 px in the edit box on a phone.

## Dropped, and why
A list of what waits (the Active bar has it); a chart of what he did with drafts (four small numbers); a mark on what he sent from a draft (sent, it is his).

## Open
How the notes on his taste are learned is designed after his chats are analysed; until then each is a reading of one case.
