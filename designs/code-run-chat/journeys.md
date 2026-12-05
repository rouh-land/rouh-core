# Journeys

Drafted by Rouh from Petar's words and the audit (task 216); nobody was asked.

1. **How full is it, what has it cost?** (most frequent) Starts: mid-chat, eyes on the box. Question: "is this session getting long, what has it used?" Data: model, share of the conversation window used (the price is on demand in /usage since 4 December 2026). Action: none, a glance. Target: 0 clicks, 2 s, on a desk and at 390 px.
2. **Shorten a nearly full conversation.** Starts: the line says it is nearly full (80% or more). Question: "should I shorten it?" Data: share used. Action: press Shorten on the line, or type /compact. Target: 1 click, 5 s; the chat says from what size to what size.
3. **What can I do here?** Starts: an empty box. Question: "what commands does this chat have?" Data: each command with its words. Action: type "/". Target: 1 keystroke, 3 s to read the list.
4. **Run a command with nothing after it** (/new, /compact, /usage, /status, /help). Action: "/" then arrows and Enter, or type it and Enter, or click it. Target: 2 to 3 keystrokes or 2 clicks, 3 s; the answer appears in the chat.
5. **Run a command with words after it** (/model, /effort, /btw). Action: pick it; the box holds "/model " with the cursor after it; type and Enter. Target: 1 pick + typing, the list never in the way of typing.
6. **Say more while it answers.** Starts: an answer being written. Action: type and send as usual. Target: 0 extra presses; the message is shown taken into the answer.
7. **Change who answers all my chats.** Starts: Settings beside the box. Question: "does this switch change only this chat?" Data: the section says it is all chats. Target: understood in 3 s.

Must keep touched: Send/Stop/Fork, the existing slash list items, "/ for more", Answer with API as one switch.

## Small change, 5 December 2026: fullness as a line on the box's edge

Petar: "Remove the line above my chat input that says Claude Code Opus 5.5 36% full ... The fullness of the chat, we should add as a 3 pixel thick horizontal line on the top edge of the fixed input area ... You can tap it, hover it and it will tell you 36% full then."
The model and "Claude Code" are on the chat's detailed debug page; the box loses the row they were on.

1. **How full is it?** Glance: the 3 px line on the top edge of the box (the composer's own top border on a phone), filled to the share. Exact share: hover on a desk, tap on a phone, says "36% full" and the tokens. Target: 0 clicks for a glance, 1 hover or tap and 2 s for the number, at 1440 and 390 px.
2. **Shorten a nearly full conversation.** From 80% the line and its words are amber; the words say "nearly full" and carry Shorten. Target: 2 presses (the line, then Shorten), 5 s; or type /compact. Claude Code still shortens by itself at 100%.

Must keep touched: Shorten at 80%, the warning colour, the slash list, Send/Stop/Fork, the orb and its day's cost clear of the words.
