# Brief: Chats-first Rouh

## The request, word for word (17 December 2026)

> "Okay, let's see it. Time for implementation. And keep in mind, as you do this that we need a setup for the chats that are related to tasks. They currently behave in fork-only mode, but something there also needs to be rethought."
> Earlier: "I would like to get a nice interface that is optimized for that. Don't try to reuse our current screens - they were meant for fork and default chat."

The agreed points, from the same conversation (the mockup "Chats-first Rouh: a design from scratch"):

1. HOME = CHATS. The first screen on phone and desktop is the list of chats, newest first, with a box at the bottom, "New chat…". Typing there always starts a NEW chat; tapping a row is the only way to carry on an old one. Above the list one "Needs you · N" strip, showing what waits on the person and opening it. No filter row. Each row: title, last line, a state (working / needs you / done), a 📁 tag with the task's number and name when filed, and "1 job · 6 min" while a job runs. The orb/menu floating circle stays exactly as it is.
2. NO SPECIAL GENERAL. General is an ordinary chat in the list. Memory runs across all chats. The first message of a brand-new Rouh says once that every chat is still Rouh and it remembers the others.
3. FILING, NEVER MOVING. When Rouh files a chat in a task it says so in the chat ("This belongs with your bakery site, so I've filed this chat in task 131. It stays in your Chats too."). The chat never leaves the list. The person can unfile it or file it elsewhere.
4. SUB-CHATS replace forks in everything the person sees. A sub-chat sits under its parent in the list (↳). The parent shows "↳ Continued in sub-chat <name> → open"; the sub-chat's top shows "← From <parent>". The button is "New sub-chat from here". Rouh makes sub-chats only visibly and says so. What a fork carries over stays as it is.
5. CHAT SCREEN. One line at the top says where the chat lives (📁 131 › sub-task 02 · 1 sub-chat). Jobs appear in the conversation where they started, as one line: what, roughly how long, done ✓ or not. The Chat | content pill at the bottom stays.
6. TASK CHATS. A task has many chats, all ordinary chats filed in it. The task's page: Needs you, Sub-tasks, Chats about this (each opens it), Pages. Its box says "New chat about this task…" and starts a fresh chat already filed in the task with the task's context loaded, not a fork. Task and chat stay linked through the pill.
7. VOCABULARY, everywhere the person sees it: Steps → sub-tasks (131-02 stays). Fork → sub-chat. Run → job. General → just a chat.
8. Desktop: three columns, chat list | chat | content. Phone: list → chat → content, with the pill.

Ground rules: no new pop-ups or extra elements to make up for complexity, nothing that relies on asking Rouh for help, no feature removed. Check at 390 and 1440 px, an empty Rouh (a new person), a busy one, and a chat filed in a task with a sub-chat.

## Why
Maria, the first person other than Petar with a Rouh of her own, got lost: one General chat that forked by itself, and chats that moved into tasks without her seeing it. The fix is a plain list, one topic per chat, nothing hidden and nothing moving.

## What this is
The home of Rouh, on every device: what is going on in every conversation, what waits on the person, and the box to start something new; and the two screens it opens (a chat, a task).

## Who comes here, and how often
A person new to Rouh on a phone, several times a day. Petar, at a desk and on his iPhone, all day, with 30 to 300 chats.

## Freedom
The home screen, the chat list, its rows, the way a chat says where it lives, the task page's sections and its box are new. The conversation's own messages, the canvas and its pages, the menu and the orb circle are not part of this.

## Must keep
- The orb/menu floating circle, its place, its press (menu) and hold (orb).
- The Chat | content pill at the foot of a phone.
- Every chat reachable, General included, and a task's chats reachable from the task.
- Sub-chats (forks): made from any message, carrying their parent's context; their marks in the parent.
- Filing a chat in a task, unfiling it, filing it elsewhere.
- Search, the menu with all its destinations, red-dot breadcrumbs.
- Jobs: their state, what waits on the person (questions, decisions).
- A task's own page: its record, its sub-tasks and their pages.

## Style
Rouh's page as it is: its dark and light tokens in app.css, one accent (Rouh's blue), the pill shapes of the chat head. Calm, dense enough for 300 chats. Chat titles start with an emoji, which is the product's own convention, and the 📁 and ↳ marks are Petar's words; no other emoji.

## Inputs
- Today: a phone opens on the last screen (the Guide) with the circle and the pill; the chat list is only in Search.
- Real counts: 0 to 300 chats; titles up to 80 characters; 0 to 40 jobs, 0 to 5 waiting on the person; a task title can be 70+ characters; a chat can have 0 to 12 sub-chats.

## Settled words
Chats; New chat…; Needs you; working; needs you; done; sub-chat; New sub-chat from here; Continued in sub-chat; From; filed in; sub-task; job; New chat about this task…; Chats about this.
