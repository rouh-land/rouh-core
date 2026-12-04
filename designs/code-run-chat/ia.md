# Structure

- **The session line**, one row at the top of the message box form, above the box (where the attachment chips sit), only in a chat answered by Claude Code:
  `Claude Code · <model> · <meter> <n>% full` (no price since 4 December 2026: on a Claude plan nobody is billed it, so it misled; /usage says what the same use would cost on the API) and, from 80% full, a **Shorten** button at its end. A new session: `Claude Code · <model> · new session`. Hidden in every other chat. The line is plain words, not a button: the commands live in the list, so there is one way to each thing.
- **The slash list** (one list, over the box): two groups when the chat is on Claude Code.
  1. "This chat's Claude Code session": the 8 commands, each a row with the command and its words.
  2. "What you can do here": Save this chat, Set up chat, Open the Guide (as today, when that switch is on).
  Typing narrows both. A command that takes words fills the box with "/name " and closes the list; one that does not is sent at once.
- **Settings, Who answers**: the section is named "Who answers all your chats".
- Steering needs no new view: a message sent while it answers is drawn taken, as on the API chat (`steer_taken`).

Old place -> new home: the "/ for more" list -> the same list with a second group; Chat Options' session line ("Session ab12 · process …") stays in Settings.
Must keep -> where: Send/Stop/Fork untouched in the tools row; the existing three items in group 2; Answer with API in Settings.
