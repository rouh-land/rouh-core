# Brief: Devices (Rouh Mobile's home in Rouh)

## Petar's words
5 December 2026, with the spec "Rouh Mobile: Native App Spec": "build that. go. start do what you can, and I will join later to unblock you".
From the spec: "On desktop Rouh, the person opens Devices and chooses Add phone; Rouh shows a QR code valid for 5 minutes." "The app sends its public key, device name and push token with the pairing secret; Rouh asks the person to confirm on desktop, then stores the device." "Devices page in Rouh: list, rename, last seen, revoke. A revoked phone loses access at its next request and stops receiving pushes." "Each phone capability (location, contacts, calendar, camera, clipboard) is a grant Rouh holds per device, on top of the OS permission."

## What this is
The page in Rouh where the person pairs their phone with Rouh Mobile, sees whether it is reached, removes it, and says what Rouh may ask it for.

## Who comes here, and how often
The owner of a Rouh (Petar first), on a computer. Rarely: once to pair, again when a phone is new, lost, or notifications seem quiet. A few times a year, so every visit must explain itself in a sentence.

## The journeys
See journeys.md (7). The spine: pair a phone in under a minute; know at a glance whether the phone gets notifications; remove a lost phone at once.

## Freedom
No page exists today. Structure is free: one page or several, any order.

## Must keep
- Add phone: a QR that works once, for 5 minutes, with the time left visible.
- Confirm or refuse a phone that asked to pair, with the phone's name, model and a short print of its key.
- Each phone: name, model, paired since, last seen, whether notifications reach it.
- Rename and remove (revoke) each phone; remove takes effect at the phone's next request.
- Per-phone permissions: location, contacts, calendar, camera and photos, clipboard; all off until turned on.
- Send a test notification.
- An honest word when notifications cannot go (the push relay away): they go to Telegram meanwhile.

## Style
Rouh's own look for its standalone pages (the projector setup page's tokens: dark ground, one blue accent, system sans). Both themes. Desk first; works at 390 px.

## Real counts
A person has 0 to 3 phones; nearly always 0 or 1. Permissions: 5. A pairing waits at most 5 minutes. Names up to 60 characters.

## Settled words
Phone (not device, in the person's words), Add phone, Confirm, Refuse, Remove, Notifications, Permissions, Send a test, Rouh Mobile (the app), push relay (said once, explained: "the small service that hands notifications to Apple and Google, without being able to read them").
