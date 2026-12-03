# Free Chat: the brief

## Petar's words (3 December 2026, by voice)

> I want to try something new. Can I have an experimental chat that doesn't use API for messages but uses claude code run. i want users though to have the same interface as normal chat, but behind it should run as a claude code session. we need a separate section for that. a link should say "Free Chat" and we can put it all the way up next to the eye, demo feature in the navigation until we confirm it works or not. basically we should be able to pass context, options etc.

Petar, the same day, after the first build: "I want other people to put their own subscriptions to use it for their purposes."
And with it, Anthropic's rules for Claude Code (code.claude.com/docs/en/legal-and-compliance): only the person signs in, with their own subscription, to the unmodified Claude Code program; Rouh offers no Claude login of its own, routes nobody through somebody else's plan, and collects, keeps or passes on no Claude credential.
Usage limits and "Third-party apps now draw from your extra usage" are shown plainly, never retried on another account.

## What this is

A chat that looks and works like Rouh's normal chat, but every answer comes from a Claude Code session on the person's Claude plan instead of from the per-message API.
The first message starts the session, every later message carries the same session on, so it remembers.
It is an experiment: one link at the top of the navigation, marked demo, easy to take away.

## Who comes here, and how often

Every person with an account on a Rouh, each with their own Claude subscription; the owner first, at a desk most days while it is being tried, sometimes from a phone.
A handful of free chats at first, maybe 20 after a few weeks.

## The journeys it must make obvious and quick

1. Open Free Chat from the top of the navigation and ask something.
2. Ask a follow-up that needs the earlier answer.
3. Stop an answer that is going the wrong way.
4. Come back later (a reload, another device) and carry on the same session.
5. Change what the session gets: the model, how hard it thinks, where it works, what it may do, who I am, extra instructions.
6. Start a fresh free chat, or go back to an older one.
7. See plainly when Claude Code cannot be reached, and what to do.
8. Connect my own Claude subscription, the first time, by signing in to Claude Code myself.
9. See plainly when my subscription has hit a limit, and when it resets.

## Freedom

Reuse the normal chat wherever it already does the job; add only what the engine change needs.
Where Free Chat's own list and options live is open.

## Must keep

- The normal chat's interface: message list, composer, streamed answer, tool lines, Stop and Escape, attachments where they work.
- The link that says "Free Chat", at the very top of the navigation next to the eye, marked as a demo feature.
- Free chats kept and listed apart from normal chats, never in Search or the chat lists.
- A session that resumes after a reload.
- Options passed into the session: model, thinking, working folder, permissions, tools (browser), context about the person, extra instructions.
- Defaults that match a normal chat, so nothing has to be set first.
- One switch that turns the whole feature off.
- Each person's own subscription, connected by Claude Code's own sign-in; nothing of the login seen or kept by Rouh.
- Limits shown in the chat as Claude Code says them.

## Style

Rouh's existing chat column, dark (the main page is dark only), its tokens, type and buttons.
Desk first, and it must work on a phone at 390 px.

## Inputs

- Screenshots of today's chat column and navigation head (taken in a test world, made-up data).
- Real counts: a chat's answer is 1 to 60 tool calls; a session id is a 36-character id; 4 Claude models to pick; 5 thinking levels.

## The settled words

Free Chat (the section and the link), free chat (one conversation), session, Claude Code, Options, Demo.
