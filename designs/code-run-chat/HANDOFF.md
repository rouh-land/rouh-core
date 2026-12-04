# Handoff: the code run chat's controls

Built into the real page on 4 December 2026 (task 216, step 216-02).

## Journeys and targets (all met in the real page, test world, stand-in Claude Code)
1. How full is it, what has it cost: the line over the box, 0 clicks.
2. Shorten a nearly full conversation: Shorten on the line from 80% full, 1 click; the chat says from what size to what size.
3. What can I do here: "/" opens one list, "This chat's Claude Code session" first.
4. A command with nothing after it: "/" then Enter or a click; answered in the chat; the list closes.
5. A command with words after it: picking it leaves "/model " in the box.
6. Say more while it answers: sent as usual, folded into the answer (`steer_taken`); a command waits for the answer.
7. Who answers all your chats: the Settings section's name.

## Where things live
- The line: `#ccLine` inside the box (`rouh/templates/rouh/index.html`), drawn by `rouh/static/app/codechat.js`, styles `.cc-*` in `app.css`. Right-aligned: the orb and the day's cost float over the box's left corner.
- The list: `rouh/static/app/easy_start.js` (one list, two groups; it now exists whenever Claude Code answers the chat, even with the slash_menu switch off).
- Data: `claude_code` on `ready` and `chat_switched`, and the `claude_code` message after each answer and command (`rouh/claude_code_chats.py` `line_of`, `status_of`; PROTOCOL.md).

## Tokens (dark-only page)
`--text` for the name, `--dim` for the rest, `--accent` for the meter, `--warn` for the meter and "nearly full" from 80%, `--line` for Shorten's border. 12 px text, 6 px meter, 44 px Shorten.

## Dropped, and open
- The 100% state is said by the server in the chat ("... by itself, as it was nearly full"); the line shows the size after.
- Stop with words in the box still steers (the page's own rule); unchanged.
