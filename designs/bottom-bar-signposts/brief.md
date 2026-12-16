# Brief: one bar at the foot of a phone, signposts for moved chats, and a new Rouh's first words

## The request, word for word (16 December 2026)

> 1. BOTTOM BAR (phone first; desktop too where it fits). Replace the current top-right chat/content switch button with one bar at the bottom of the screen, always in the same place: [☰ menu button] [Chat | <what's open> switch] [orb].
>  - The switch: "Chat" is a small fixed segment on the left (~20%); the right ~80% names what is open on the content side, dynamically: for a task its number then its title, truncated with an ellipsis ("131 Rouh's installer marketplace and Gene…"); otherwise the screen's name ("Settings", "Guide", etc.); when nothing has been opened yet, the task browser ("Your work"). The active side is filled. The shape and width never change, only the words. Swiping left/right does the same as pressing.
>  - The orb moves into the bar's right end: shows running work as now, turns red with a count when something needs the person; pressing it opens the orb as today.
>  - The menu keeps every destination with its submenus.
>  - Looks slim (~36-40px) but tap areas stay at least 44px.
> 2. SIGNPOSTS FOR AUTOMATIC MOVES. Whenever a chat automatically forks from the main/General chat, or is moved/filed into a task or project:
>  - The place it left keeps one line: "→ Continued in <name>" linking to it.
>  - The new place opens with "← From your conversation on <day>" linking back.
>  - A chat that was filed into a task does NOT disappear from the chat list: it stays where it was, with a small tag "📁 <task>" (shown highlighted as "now in <task>" for a short while after the move), and the task also lists it among its chats.
>  - The first time this happens for a person, Rouh adds one plain sentence in the chat saying what happened and that the conversation is still reachable.
> 3. THE VERY FIRST MESSAGE. A brand-new Rouh's first chat message (from Rouh, before the person writes) should make them feel "when I need help, I just ask it". Short, in Rouh's own name, inviting questions about anything including Rouh itself, with two concrete examples.

Why: the first real user outside Petar (a hosted Rouh) could not tell where to go or what was happening, did not understand automatic forks and moves, could not get back to chats or find what she asked days ago.
Nothing else from that discussion: no five-tab bar, no timeline, no desk and shelf, no Next button.

## What this is
The frame every screen of Rouh sits in on a phone: how a person moves between talking and looking at things, how they reach every other place, and how they keep their bearings when Rouh moves a conversation for them.

## Who comes here, and how often
A person new to Rouh, on a phone, several times a day, often unsure where they are. Petar, on his iPhone, all day.

## Journeys
See journeys.md (6 journeys; 1 and 2 most frequent).

## Freedom
The corner button, the orb's place above the text box and its double role as the menu button may all go. The chat's head, the transcript and the canvas pages themselves are not part of this.

## Must keep
- Every destination of the menu, with its groups and submenus, and its red-dot breadcrumbs.
- The orb as the live picture of what is running, opened over the whole screen by a press.
- A red mark when something needs the person, leading to it.
- Whatever is open on the content side stays open while the person is in the chat (a switch, never a close).
- The fork's own strip and its marks in the parent chat; a task's page listing its chats.
- The text box at the foot of the chat, above the keyboard when it is up.

## Style
Rouh's existing look: dark and light tokens of app.css, one accent (Rouh's blue), the same pill shapes as the chat's head. Slim and calm. Phone at 390 px first.

## Inputs
- Today's phone screens (taken in a test world, not committed): the Guide with the corner chat bubble and the 66 px orb-menu circle over the page; the chat with the same circle above the text box.
- Real counts: a task title can be 70+ characters; a person may have 0 to 40 jobs, of which 0 to 5 wait on them; a screen name can be as long as "Mutations (Changes) - Runs (Metabolism)".

## Settled words
Chat; Your work (the task browser, when nothing is open); Continued in; From your conversation on; now in.
