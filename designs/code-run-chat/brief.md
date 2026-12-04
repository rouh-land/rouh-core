# Brief: the code run chat's controls

## The person's words
Petar, 4 December 2026, after the audit in task 216 (Hermes and OpenClaw against Rouh's code run chat):
"okay, fix all of those. and don't add extra "Allow / Always / Deny buttons in the chat before risky steps." asking beyond what we previously had on normal chats. ready? go"

The audit's chat controls, which both rivals have: talk while it answers (steer or queue), slash commands in the message box (/new, /compact, /model, /effort, /btw, /usage, /status), a line showing how full the conversation is and what it costs.

## What this is
The chat page's message box, in a chat answered by a live Claude Code session (Rouh's default chat since 3 December 2026). The person types, talks or sends files; Claude Code answers in the same session from one message to the next.

## Who comes here, and how often
The owner, all day, on a desk and on a phone. Every chat of theirs is a code run chat unless they turned on Answer with API. Long chats fill Claude Code's conversation; turns can run many minutes.

## The journeys (order: most frequent first)
See journeys.md. In short: glance at how full and how costly the session is; shorten it when it is nearly full; find the commands; run a command with nothing after it; run one with words after it; say something more while it answers; change who answers all chats.

## Freedom
Design around what the person does at the box. The existing slash list (Save this chat, Set up chat, Open the Guide) may be reorganised; the session line may live anywhere near the box.

## Must keep
- The message box, Send/Stop and Fork exactly where they are; the tools row and its wrapping rule (Send and Fork always on the first line).
- The existing slash list items and their behaviour (Enter does it, Escape goes back to writing, arrows move).
- "/ for more" in the box's grey words.
- Answer with API: one switch, for every chat of the person.
- Nothing new asks before Claude Code's own steps (no Allow / Always / Deny).
- Dark page, Rouh's tokens (`--panel`, `--line`, `--accent`, `--dim`, `--warn`), 44 px targets.

## Style
Rouh's own look: quiet, dense, dark. The line is information, not a banner; it speaks up only when the conversation is nearly full.

## Inputs (the real counts)
- Context windows: 200k tokens for most models, 1M for some.
- A session's list price grows by about $0.02 to $2 a message; typical day $1 to $30.
- Commands: 8 (/new, /compact, /model, /effort, /btw, /usage, /status, /help); the existing list: 3.

## Settled words
"Claude Code", "session", "conversation", "full", "at list prices" (the plan pays; nothing is billed per message), "Shorten" (= /compact), "Answer with API".
