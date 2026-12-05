# Brief: Microsoft Teams (Anatomy, Connections)

## The person's words

Petar, 5 December 2026, in a chat: "can you integrate microsoft teams? I hear other agents have official integrations/plugins. I want rouh to be able to connect too"

The build's brief added: on the same footing as Slack; connect a Microsoft 365 / Teams account through Microsoft's official route (an Entra ID app registration with Microsoft Graph delegated permissions, OAuth sign-in from Rouh's Connections screen); tools to list teams, channels and chats, read and search messages, send a message or reply (only on the owner's yes), and a reader for Teams message links. Where Microsoft's admin portal needs the owner's own hands (registering the app, admin consent), leave one clear step-by-step ask with the exact values to paste.

## What this is

One section of Anatomy, under Connections: `/anatomy/connections/teams`. It is where the organisation's Microsoft app (made in Microsoft Entra, Microsoft's admin centre for sign-ins) is typed in once, and where each person connects their own Microsoft 365 account so Rouh can read and, on their yes, post in Teams.

## Who comes, and how often

- The owner (an administrator): once to set up the Microsoft app, once to connect, then rarely: when Rouh says Teams needs connecting again, or to check it works.
- A person in the organisation who is not an administrator: once to connect, after the administrator set the app up.

## Journeys

See journeys.md. The two most frequent: "Is Teams connected, and what can Rouh reach?" and "Set it up the first time".

## Freedom

The section is new. Its layout, card order and words are free, inside Anatomy's frame (a heading row with a close button, a scrolling body, the chat beside it on a desk).

## Must keep

1. Whether Teams is connected, and as which Microsoft account.
2. Connect (to Microsoft's own sign-in), Connect again after a lapse, Check now, Disconnect.
3. The administrator's setup: the exact values to paste in Microsoft Entra (the redirect address, the delegated permissions), each copyable; and the fields for the application (client) ID, the directory (tenant) ID and the client secret.
4. The secret is never shown again: only that it is set and its last four characters.
5. A missing administrator consent says which permission waits and gives the consent link.
6. What Rouh will do: read and search when asked, and send only on the person's yes, as them (Microsoft's delegated route posts in the person's own name).
7. A person who is not an administrator sees that an administrator sets the app up.

## Style

Rouh's tokens (dark and light), one accent (Rouh's blue), Anatomy's quiet cards. Semantic colours only for state, with a word beside them.

## Real counts (made up, at a real scale)

A connected account sees 4 teams, 31 channels and 23 chats. Delegated permissions asked for: 8. One of them (ChannelMessage.Read.All) needs an administrator's consent.

## Settled words

- "Microsoft app" for the Entra app registration. "Microsoft Entra admin center" for the portal, as Microsoft names it.
- "Application (client) ID", "Directory (tenant) ID", "Client secret value": Microsoft's own labels, so they can be matched on its screen.
- "Connect", "Connect again", "Check now", "Disconnect", "Save", "Change", "Remove".
- "Agree for the organisation" for administrator consent.
