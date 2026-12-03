# Free Chat: awkward states

## MUST

1. **First visit, no free chat yet**: Free Chat makes one; the empty chat says what it is in one line and has the box ready.
2. **Answer streaming with tool calls**: words arrive in the bubble, each tool call one line ("Read · notes.md", "Bash · ls -la"), Stop live.
3. **Stopped mid-answer**: the half answer stays with the stopped line under it; the next message carries the session on.
4. **Claude Code not reachable** (the one program down, or Claude Code not signed in): one error line in the chat in plain words, nothing spinning.
5. **Session could not be resumed** (its file gone): a fresh session starts by itself and the chat says so once.
6. **Options panel open on a phone at 390 px**: a sheet from the bottom, no sideways scroll, every control 44 px.
7. **Many free chats (20+)**: the list scrolls in its own box, newest first, titles cut with an ellipsis, never the page.
8. **Feature switched off**: no link, `/free` says it is off.

9. **Not connected** (a person's first visit, or after Disconnect): the strip says so with Connect; a message sent says in the chat to connect; nothing runs on anybody else's subscription.
10. **Signing in**: Claude Code's own words in a small terminal, its link pressable, one line to type at its prompt, Cancel.
11. **Limit reached**: the answer ends with the limit in Claude Code's words and when it resets; nothing is tried again.

## SHOULD

- A very long title in the head: one line, ellipsis.
- No API key set up: the "Chat is not set up yet" box is not shown in a free chat, which needs none.
