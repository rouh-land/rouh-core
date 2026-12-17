# Chats first: handoff

The direction is `a-one-list/`.
It went through 3 critic rounds: 10 blockers, then 4, then 1, then 0 on the re-check (`loop-log.md`).
What was built from it, and where.

## What is built

| Part | Where |
|---|---|
| Chats: the strip, the list with sub-chats, the "New chat…" box | `rouh/static/app/chathome.js`, `rouh/static/chathome.css` |
| What the list is read from | `GET /api/chathome`, `rouh/chathome.py`, `rouh/web/chathome.py` |
| The phone opens on Chats; ‹ Chats in a chat's head | `chFrontDoor` in `chathome.js`, `#chatsBack` in `index.html` |
| "This belongs with …, so I've filed this chat in task N. It stays in your Chats too.", in the filed chat only, never in General (Petar the same day: General's "Continued in" line says it) | `signposts.filed`, from `conversations.promote` and `adopt_made_task` |
| A sub-chat Rouh makes by itself | its "Continued in sub-chat" mark in the parent, and main's one-time sentence in General (`signposts.first_move`), unchanged |
| File in a task… / File in another task… / Unfile; Rename on General | the chat menu, `chats.js` |
| The task page in order: Needs you, Sub-tasks, Chats about this, Pages; the "New chat about this task…" box | `objectindex.py`, `objectindex_panels.py`, `taskpage.js`, `taskbrowser.css`, `taskChat` in `cards.js` |
| Words | `hold_help.json`, `handholding.json` (the Guide), the page's own strings, the `chats-words` default rule, the first message of a new Rouh (`firstrun.GREETING`) |

## Tokens

Every colour is a token the page already has, so dark and light both follow from `app.css`.
The Chats column adds only its widths.

| Token | Value | Use |
|---|---|---|
| `--chome-w` | 280px, 248px under 1200px | the Chats column at a desk; the page is pushed right by it |
| `--bg-2` | page token | the column |
| `--panel` | page token | the strip, the box, a row under the pointer |
| `--accent-soft` | page token | the open chat's row |
| `--warn` | page token | "needs you": a dot and the words |
| `--user` | page token | "working": a dot and the word, never the accent of buttons |
| `--good` | page token | "done": a square dot and the word |
| `--accent` / `--accent-ink` | page tokens | the one filled button, the box's send |

Rows are at least 44px high, and every control shows a visible focus ring.
↳ is drawn as a mask, so it appears whatever fonts the phone has.

## The context a new task chat gets (decided here)

A chat started from the task's box is a new chat filed in the task, never a fork.
So it reads what a task's chat reads (`reading.py`, "What this chat is reading"): the task, its goal, its `AGENTS.md`, its notes and pages, and on a sub-task its parent task as background (`subtasknotes`).
It also gets the task's current decisions (`task_decisions`) and its files.
It carries no other chat's words.
The person can see and change all of this on the chat's "Included content" strip.
Why: the task's record is where its decisions are kept, and the words of an older chat are what made a forked task chat stale (the reason behind `task_decisions`).

## Left as is, on purpose

- The orb/menu circle keeps its place at the bottom left of the page. At a desk that place now starts to the right of Chats.
- The Chat | content pill on a phone is unchanged. Chats sits above it, and the pill still switches between the chat and what is open.
- A fork's carried context, its marks and its path (‹ 2 / 3 ›) all stay as they are. Only their names changed.
- Code names (fork, run, step, General) stay in the code.

## Fork only is gone (decided here)

From 5 December 2026, a chat's box only forked: Enter started a side chat, and Send was hidden.
Petar named this on 17 December 2026 as the thing about task chats to rethink.
With Chats first, every chat is an ordinary chat, carried on by opening it and typing.
So Enter sends in the chat, as Send does.
"New sub-chat from here", beside Send (⌘↩ or Ctrl+Enter), is the one deliberate way to branch.
What a sub-chat carries over is unchanged.
The first trial showed why: a tester opened their chat, saw "Ask in a new sub-chat" in the box, and could not tell whether typing would carry it on.

## Replaced (17 December 2026, after Petar's nine points)

- **Replaced:** Chats is no longer a page of its own over the app (`.chome`, the `chome-on` class) nor a left column at a desk (`--chome-w`). It is the chat column's own screen while `html.chats-list` is on: the head says Chats with Search and Incognito, the list stands where the conversation was, and the chat's own parts are not drawn (`chathome.css`).
- **Replaced:** the "New chat…" box and its button (`#chomeBox`, `#chomeGo`) are gone: the composer every chat has starts the new chat (`listSend` in `controls.js`), and says "New chat…" on Chats (`hintPut` in `chats.js`).
- **Replaced:** the Needs you strip is gone; a chat that needs the person has the yellow "needs you" label on its row, as "done" is green.
- **Replaced:** three sub-chats then "+N more" became every sub-chat folded under "↳ N sub-chats". Each row: name and state, then 📁 task or "not filed", then the first line of the last message, markdown marks taken off (`_line` in `chathome.py`). General is named General.
- Search from Chats opens on the Chats pill (`findShow(true, 'chat')`). General's own conversation no longer draws its "Continued in sub-chat" lines, since they are under General in Chats.
