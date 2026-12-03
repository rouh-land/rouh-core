# Free Chat: structure

## Where things live

- **Navigation head**: a "Free Chat" pill with a small "Demo" tag, left of the eye (demo mode) and the house. Pressing it opens the newest free chat, or a new one when there is none. Its own address is `/free`, so Cmd-click opens it in a new tab.
- **The conversation column**, unchanged: head, messages, tool lines, composer, Stop, Escape, attachments.
- **Under the chat's head**, in a free chat only, in the place of the "Included content" strip: the Free Chat strip, "Claude Code · Opus 5.5 · Session carried on", the Demo tag, and two buttons: **Free chats** (a list, newest first, with New at its top) and **New**.
- **Composer line**: the model word (Auto, Smart, Cheap), Make a picture and Incognito are hidden in a free chat: they do not apply. **Options** opens the Free Chat options panel in the same place Chat Options opens.
- **Free Chat options panel** (above the box, as Chat Options): Model, Thinking, Works in, May, Tells it (Who I am and Rouh's rules; Headless browser), Extra instructions, and the session with Start a fresh session.

## Walking the journeys

1. Ask: navigation → Free Chat (1 press) → type → Enter. Met.
2. Follow up: type → Enter. Met.
3. Stop: Stop or Escape (1 press). Met.
4. Later: the chat's own address, or Free Chat (which opens the newest). Met.
5. Options: Options (1) → pick (1). Met.
6. Older: Free chats (1) → row (1). New: New (1). Met.
7. Not reachable: the error line in the chat. Met.
8. Connect: Connect (1) → Open Claude Code's sign-in (1) → its link, sign in at Claude → type the code, Enter (1) → Done (1). Met.
9. Limit: the answer says it. Met.

## Old page → new home

Nothing moves. Free chats are not in Search, the chat lists or General's list; they are only in the Free chats list.

## Must keep → where

| Must keep | Where |
|---|---|
| Normal chat interface | the conversation column, reused |
| Link "Free Chat" next to the eye, demo | navigation head |
| Kept and listed apart | Free chats list in the strip |
| Resumes after reload | session id kept on the chat; strip says so |
| Options into the session | Options panel |
| Defaults like a normal chat | panel starts on them; nothing to set |
| One switch off | Settings flag `ROUH_FREE_CHAT=0` hides the link and refuses the routes |
| Each person's own subscription | The strip's Connect, and "Your Claude subscription" first in the options panel: Claude Code's own sign-in in a small terminal |
| Limits shown plainly | Written into the answer in Claude Code's words, with the reset time |
