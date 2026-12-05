# Structure: Devices

One page, /devices. A person has 0-3 phones; one page holds every journey without a second address.

1. **Headline sentence** (the verdict of journey 2): "Your iPhone gets Rouh's notifications. Last one 4 minutes ago." / "No phone is paired yet." / "Notifications can't reach your phones right now: they go to Telegram until the push relay answers."
2. **Add phone** (the one primary button, top right of the head; on a phone, under the headline).
3. **Pairing panel** (only while a pairing is open): the QR, the minutes left as a shrinking bar and words, three short steps; it turns into the **request** (phone name, model, key print, Confirm as the primary, Refuse) the moment a phone asks. Expired: "This code ran out" with Make a new code.
4. **Phones**: one block per paired phone: name, model, state (Paired / Removed, a shape and a word), Notifications line (on / off with why / last test result), last seen, paired since; actions: Send a test, Rename, Remove. Permissions folded under each phone (a disclosure with the count on: "Permissions: 0 of 5 on").
5. **How notifications travel** (one line under the list, with the relay's state): the push relay explained once.
6. **Removed** (folded): removed phones with the day; nothing to press.

Journey walk: 1 = Add phone (1) + Confirm (2). 2 = the headline (0). 3 = Remove (1) + Remove in the sheet (2). 4 = Permissions (1) + switch (2) - target revised to 2 presses (folded to keep the phone block short). 5 = Refuse (1). 6 = Make a new code (1). 7 = Rename (1), type, Save (2).

Must keep -> where: QR with time left -> pairing panel; confirm/refuse -> pairing panel request; name/model/paired/last seen/notifications -> phone block; rename/remove -> phone block actions; permissions -> phone block disclosure; test -> phone block; relay honesty -> headline + travel line.

## Moved inside Rouh (5 December 2026, step 218-13, small tier)

Petar: "can the devices be an embedded page as part of the entire framework? currently it seems like it loads totally separate page outside of our current layout".
Devices is now a section of Anatomy, Connections > Devices, at `/anatomy/connections/devices`, inside Rouh's own page: the conversation and the menu stay beside it, and Anatomy's head (Back to Connections, the name Devices, Close) replaces the page's own h1 and Back to Rouh.
Machine's Devices link opens it there; `/devices` sends on to it, so links already given out still work.
The section is the same: the verdict and Add phone, the QR whole on white with its 4-module quiet zone, the clock, the three steps and Close, the confirm with key print, the phones, permissions, Send a test, Rename, Remove.
It uses Rouh's tokens (`app.css`, dark) at Anatomy's type scale, and every class is `dv-`; the prototype's `build.py` stands Rouh's tokens in for it.
