# Free Chat: handoff

One direction, `a-*` (the states of one prototype, built by `build.py` from `proto.html`): **the same chat, a different engine**.

## Journeys and targets

| # | Journey | Target | How the build meets it |
|---|---|---|---|
| 1 | Ask in Free Chat | 1 press, words in under 10 s | The Free Chat link beside the eye opens the newest free chat (or a new one) and closes the drawer; Claude Code's words stream into the ordinary bubble |
| 2 | Follow up | 0 extra presses | The chat's session id is kept on its row and every turn runs `claude --resume` with it |
| 3 | Stop it | 1 press | The ordinary Stop and Escape; the core closes its connection and the one program kills the process |
| 4 | Carry on later | 0 extra presses | The session is the chat's, in the database; a reload or another device carries it on; the strip names it |
| 5 | Change the options | 2 presses, saved at once | Chat Options in a free chat opens Free Chat options |
| 6 | New or older free chat | 2 presses | The strip's Free chats list (newest first) and New |
| 7 | Claude Code not reachable | 0 presses to know why | Rouh's own lasting error notice: "Claude Code could not answer: ..." with Fix it |

| 8 | Connect my subscription | 4 presses in Rouh, under 2 minutes | Connect on the strip opens the panel at "Your Claude subscription": three steps, Open Claude Code's sign-in, Claude Code's own words in a small terminal with its link, one line to type the code at its prompt |
| 9 | Hit a limit | 0 presses to know why | The answer ends with the limit as Claude Code said it, its reset time written out; nothing is tried again |

## Each person's own subscription, and how sign-in works

- **An administrator's free chat is one of their jobs** (Petar, 3 December 2026: "the free chat doesn't have access to everything ... should have access to the same things, no?"). It works in its own checkout of the live workspace, brought up to main before each message and landed after each answer (the answer ends with one line saying what was saved and whether it is live); it starts with the runs' permission mode, the machine's MCP servers (Rouh's tools, `read_rouh_link` among them), the workspace's settings, CLAUDE.md and skills; and Rouh knows it as job `free-<chat id>`, so `rouh-task` and Rouh's tools answer it without asking. A new chat of theirs starts on The workspace and Everything.
- **An administrator's free chats run on Rouh's own Claude Code connection** (Petar: "we are using the claude code for the code runs, that should be connected through the same thing"): the one signed in under Anatomy, Connections, which the code runs and the Trials use, in the worker's own Claude Code folder, whatever way it was signed in (a subscription, its token, or the installation's key). They are never asked to connect again; the panel says "Using Rouh's Claude Code connection", with a link to Connections. Everybody else's run on their own subscription, as below.

- Every Rouh user has their own Claude Code folder on the worker (`<one data>/free-chat/users/<user id>/claude`, mode 700), given to Claude Code as `CLAUDE_CONFIG_DIR`. Their free chats run only there, and their chats' own folders are under their id too.
- Before every turn the one program asks that folder's `claude auth status --json`. Not signed in, or signed in with an API key rather than a subscription, and the turn does not run: the chat says "Connect your Claude subscription". There is no fallback to the worker's, the owner's or another user's sign-in.
- A session's environment has no `ANTHROPIC_*` variable, no `CLAUDE_CODE_OAUTH_TOKEN` and no `CLAUDE_CODE_*` marker inherited from another Claude Code: it can be nobody's sign-in but the folder's, and it says nothing untrue about who is calling.
- Signing in is Claude Code's own `claude auth login --claudeai`, run by the one program in the person's folder. What it prints goes to the panel as it is (a small terminal, its address a link); the one line the person types goes to its prompt, as a terminal's keys do. Rouh has no login of its own, never asks for a password or token, and neither the core nor the program writes down or logs what passes through. Disconnect is `claude auth logout` in the same folder.
- Usage limits: Claude Code's rate-limit events that say the person is limited, its "trying again" notices, and an error result (a usage limit, a 429, "Third-party apps now draw from your extra usage") are written into the answer in Claude Code's words, with the reset time written out. Nothing is retried on another account.
- The workspace as a working folder is for an administrator only; everybody else's free chats work in their own folders.

## Navigation

- `#freeChatBtn` in `.sb-head`, before the eye (`#demoBtn`), a link to `/free` with a "Demo" tag.
- `/free` redirects to the newest free chat, making one when there is none; with `ROUH_FREE_CHAT=0` it is the switched-off page (`rouh/templates/rouh/free_off.html`).

## Old page to new home

Nothing moves. Free chats leave the chat lists and Search (`conversations.all_chats`, `searching`) and are listed only in the strip's Free chats.

## Views and states

- In a free chat (`body.chat-free`): `#freeStrip` in place of `#readingStrip`; `#freePop` in place of `#readingPop`; the model word, Make a picture, Incognito and "Chat is not set up yet" are not drawn.
- Stopped: the chat's own stopped line under the half answer (`Brain._abandon`); the session keeps what was done.
- Lost session: one line at the top of the answer, written into it, and a fresh session.
- Unreachable: Rouh's lasting error notice (the build uses the page's own notice rather than the prototype's inline box, which is how every failed turn is said).

## What the backend supplies

- `GET /api/freechat` `{enabled, chats: [{id, title, at, session}]}`; `POST {"start": true}` `{chat}`.
- `GET /api/freechat/<chat>` `{free, chat, options, session, model_used, turns, choices: {models, efforts, where, may}, defaults}`; `free: false` for any other chat (never a 404, which the browser logs as an error).
- `POST /api/freechat/<chat>` options, `{"fresh": true}` or `{"reset": true}`.
- One program: `claude_chat` (with `user`) and `claude_chat_event` pushes (`k`: session, text, tool, tool_done, limit, lost); `claude_account` (`do`: status, start, send, cancel, logout).
- `GET /api/freechat/account` `{connected, method, subscriptionType, email, screen, waiting, finished}`; `POST {do, line}`.

## Tokens

The main page is dark only, so the build uses its existing tokens: `--panel`, `--panel-2`, `--line`, `--line-soft`, `--text`, `--dim`, `--accent`, `--accent-soft`, `--accent-ink`, `--good`, `--radius-s`, `--shadow`.
The prototype carries a light set too (`proto.html`, `:root` under `prefers-color-scheme: light`), for the day the page has one.

## Dropped, and why

- A separate Demo tag in the strip: once is enough, in the navigation.
- The purple of the Demo tag: a second accent. It is drawn in the neutral grey.
- A bottom sheet for the options on a phone: a panel over the box, as Chat Options, with "scroll for more" in its foot.

## Open

- The strip does not yet change while a subscription is limited; the answer says it (critic round 7).

- Whether Free Chat stays (Petar's call after trying it); `ROUH_FREE_CHAT=0` turns it off.
- The worker's own network path: a session reaches Anthropic through the worker's proxy as every run does; with the `ANTHROPIC_*` variables gone it is not pointed at the key proxy's `/anthropic`, so the installation's key is never added to it.
- Rouh's own tools (mail, calendar and the rest) inside a free chat: the job gateway knows only runs, so a free chat has the headless browser and Claude Code's own tools only.
- A visible switch for `ROUH_FREE_CHAT` in Settings.
