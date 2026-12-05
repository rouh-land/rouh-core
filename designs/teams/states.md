# States: Microsoft Teams

## MUST

1. **Nothing set up, administrator** (`a-setup`): the four steps with Copy, the form, no Connect.
2. **Nothing set up, not an administrator** (`a-member`): one line that an administrator sets it up; nothing to press but nothing broken.
3. **App set up, not connected** (`a-ready`): Connect is the one primary button; the steps are folded.
4. **Connected, everything granted** (`a-connected`): the headline with counts, Check now, Disconnect.
5. **Connected, channel messages waiting for administrator consent** (`a-consent`): the line naming ChannelMessage.Read.All and Agree for the organisation.
6. **Lapsed** (`a-lapsed`): why, in one line, and Connect again.
7. **Back from Microsoft with an error** (`a-error`): Microsoft's reason said once, in words, above the cards.
8. **Long names on a phone** (`a-connected` at 390 px): a long account address and organisation name wrap, never push the page sideways.

## SHOULD

- The client secret field keeps nothing typed after Save or leaving the section.
- Copy says Copied for a moment.
