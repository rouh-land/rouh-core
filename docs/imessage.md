# iMessage: setting up the Mac

Rouh talks iMessage through a Mac, because only a Mac can speak iMessage and Rouh runs on Linux.
This is the same way Hermes Agent does it: a free, open-source server called BlueBubbles runs on the Mac, and Rouh talks to it over the internet.
OpenClaw used BlueBubbles too, and has since moved to `imsg`, a tool that must run on the same Mac as the agent, which does not fit a Rouh on a server.

The Rouh side is `rouh/imessage_chat.py`, with what it shares with Discord, Signal and WhatsApp in `rouh/chat_apps.py`.
It is set up on one page: Anatomy, Connections, iMessage (`/anatomy/connections/imessage`).

## What it does once it is on

- You write to Rouh's Apple ID from your iPhone, and each message is a turn in General, answered back on iMessage.
- A trusted contact you link on the page, by their number or Apple ID address, may write to Rouh too: each message is handled like their email, within what they may do, and answered on iMessage.
- Anybody else is dropped, unread, and written in the log only as which number or address it came from.
- Group chats are passed over: only direct messages are read.
- Rouh sends an iMessage to anybody you name when you ask (`send_imessage`), after telling you who it goes to and what it says, through the same sending gate as email and Slack.
- With BlueBubbles' Private API on: Rouh shows "typing", marks your messages read, can write first to somebody it has never written to, and can unsend what it sent from What Rouh did, for two minutes (Apple's own Undo Send, macOS 13 or later).
- Pictures and voice notes are not read yet: the sender is told to type it.

## What you need

- A Mac that stays on and awake. A Mac mini is ideal; a spare MacBook with the lid open and sleep turned off works too.
- An Apple ID of Rouh's own, such as a new iCloud address. **Never your own Apple ID**: on your own, every message anybody sends you would reach Rouh, and your messages to Rouh would be messages to yourself. Rouh refuses to save a Mac that is signed in as one of your own numbers or addresses.

## On the Mac, step by step

1. **A macOS user of Rouh's own (recommended).** System Settings, Users & Groups, Add User. Log in as that user for the steps below. This keeps Rouh's messages apart from yours if the Mac is also yours.
2. **Sign Messages in with Rouh's Apple ID.** Open Messages, sign in, and in Messages, Settings, iMessage, tick the address so people can reach it. Send it one message from your iPhone to check it arrives.
3. **Install the BlueBubbles server** from https://bluebubbles.app/install and open it. It asks for **Full Disk Access** (to read the messages) and **Accessibility** (to send them): give both in System Settings, Privacy & Security.
4. **Set a strong password** in BlueBubbles, Settings. This password is what Rouh uses; keep it long.
5. **Give it an address Rouh can reach.** In BlueBubbles, Settings, Proxy Service, pick **Cloudflare** (free, no account) or ngrok, and copy the address it shows, such as `https://something.trycloudflare.com`. The free Cloudflare address changes when the Mac restarts: then paste the new one on the page and press Save. For an address that never changes, use a Cloudflare tunnel on your own domain, or Tailscale Funnel.
6. **Keep it awake.** System Settings, Energy (or Battery), turn on "Prevent automatic sleeping" and "Start up automatically after a power failure". In BlueBubbles, Settings, turn on "Start on login" and "Keep Mac awake".
7. **Optional, for the extras: the Private API.** Follow https://docs.bluebubbles.app/private-api. It needs System Integrity Protection partly turned off, which is why it is optional: everything above works without it, only typing, read receipts, Undo Send and writing first to somebody new need it.

## On Rouh

1. Open Anatomy, Connections, iMessage.
2. Paste the BlueBubbles address and password, and give your own iPhone number (with its country code) and, if you send iMessages from it too, your Apple ID address, separated by a comma.
3. Press **Save**. Rouh checks the Mac answers, that it is not signed in as you, and writes "Rouh is connected to iMessage" to your iPhone to prove it can. Then it puts its own webhook on the Mac, so new messages reach Rouh at once. There is nothing to copy into BlueBubbles.
4. Write to Rouh's Apple ID from your iPhone. The page says Listening, and when it last heard and answered.

## How it stays safe

- The password and everything else is set on the page only, checked with the Mac and sealed; never in a chat.
- BlueBubbles signs nothing it posts, so Rouh's webhook address carries a token Rouh made, and a post without it is refused.
  Even with it, a post only names a message: Rouh reads that message back from the Mac with the password and uses only what the Mac says, so a post made up elsewhere does nothing.
- Rouh also asks the Mac for anything newer every half minute, so a message that came while Rouh was restarting is still answered, once.

## When something is wrong

- **The page says "Not reading" with "could not be reached":** the Mac is asleep, BlueBubbles is closed, or its address changed. Wake it, open BlueBubbles, and if the address changed, paste the new one and Save.
- **"did not take that password":** copy it again from BlueBubbles, Settings.
- **"signed in to iMessage as you":** sign Messages on that Mac in with Rouh's own Apple ID.
- **Rouh cannot write to somebody new:** without the Private API, the Mac can only write in a conversation that already exists. Turn the Private API on, or have them write first.
