# The rouh.page outage of 10 December 2026, and what stops it now

The relay's domain is rouh.is since 11 December 2026, and nothing is served on rouh.page since 25 December 2026: each address below is now the same name on rouh.is, and the watches named here open `https://mailbox.rouh.is/v1/health`.

Petar, that evening: "This relay is a pretty important thing! People will go crazy if this happens with users."

## What happened

- At 16:21 CET a person's Rouh, running in Rouh for Mac, lost its line to the relay.
  frps (the relay) closed that name's listener, and from then on every visitor to its addresses (`thor.rouh.page`, and the born name behind it) was turned away at the TLS hello with the alert "unrecognized name".
  That alert is what frps sends for a name it has no line for.
- **The cause: the address had been turned off.**
  Found at the Mac that evening: Rouh's relay state (`/data/rouh/relay/state.json` in `rouh-core-1`) said `"on": false`, last changed at 15:21 UTC, the minute the address died, and frpc was not running at all.
  Everything else in it was fine (the certificate covered both names until 2027, the last outside check had passed).
  In Rouh's code exactly one thing writes `"on": false`: an administrator pressing Turn off on Your Rouh's URL card (`POST /api/settings/phone/off`, `relay.turn_off`).
  Not the data limit, not a health check, not the relay's judge, not the sign-in change: none of them touches it.
  Off stays off by design (the owner's choice survives restarts), which is why neither a colima restart nor a container restart brought it back; switching it on again did.
  The press itself said nothing anywhere: no notice, no line in the log, nothing on the card but "Off".
  Who pressed it, and from where, is in that core's own access log (`docker logs rouh-core-1 | grep phone/off`), asked for from the Mac.
- **The sign-in code did not do it, traced (10 December 2026).**
  Around 15:21 UTC Maria had pressed "Show sign-in code" and scanned the QR code it showed.
  That flow, end to end: the press (`POST /api/settings/phone/signin`, `relay.signin_link`) makes a random one-time code, kept only as its SHA-256 in the memory of the Rouh that made it, for ten minutes; the QR code holds `https://<that Rouh's own address>/phone/in?code=<code>`.
  Scanning it opens that link in the phone's browser, which reaches that Rouh through the relay like any visitor; `phone_in` takes the code once (`relay.take_signin`) and signs the phone in there, and nothing else.
  No step asks rouh.land or the relay anything, claims or moves an address, changes a relay pass, or tells any other Rouh anything, the person's other Rouhs included; a code cannot even reach another Rouh, since it exists only in the memory of the one that made it.
  The hop between one Rouh's own addresses (`/phone/hop`) only ever goes to that same Rouh's names.
  The setup API Rouh for Mac uses (`state`, `name`, `open`) has no way to close an address either.
  The logs agree: on the relay, 15:15 to 15:25 UTC, the only line for her names is frps closing `comfy-hawthorn`'s listener at 15:21:00 (frpc ended by Rouh, as a turn-off ends it), with no refused login, no takedown and no change of names; rouh.land's own log has nothing for her Rouh then (its two errors in that window, 15:19:42 and 15:20:30, were timeouts of the Gene Pool's catalogue).
  So the switch was a press of Turn off, on her Rouh's own Your Rouh card, where Turn off sat right beside Show sign-in code (and New sign-in code, once a code is shown) and, until this evening, closed the address at once without asking and without saying so.
  Who pressed it is in that Rouh's own access log only.
  `rouh/selfcheck/relay_switch.py` now holds both halves: a sign-in code, made and used, never changes an address's switch, names, pass or certificate; and a turn-off always keeps who, when and from where, and says so to Your Rouh's card and to Rouh for Mac.
- **Replaced (10 December 2026, by the cause above):** "The Rouh's last check-in at rouh.land was at the same moment, nothing was refused by the relay's judge, so the Linux machine inside the Mac (colima) had lost its network, and Stop then Start is the cure." The check-in and the line stopped together because frpc was stopped by the switch, not because the network went.
- Rouh for Mac said "Rouh: connected · All good" the whole time.
  Its headline looked only at whether the containers were running and healthy.
  Inside Rouh, the relay's supervisor said "connected" as long as frpc's own status page said its proxies were running, and checked the address from outside only every 10 minutes, without acting on a failure.
- Nobody was told.
  The outside watch written for the relay in October (rouh-land/rouh-relay, `relay/watch.py`) ran from the old server's systemd, which went away with the move to containers on 31 October 2026.
  Even before that it only knocked on ports 443 and 80, so it could never have seen a name turned away.
- The diagnosis that evening went wrong twice.
  A run concluded the Mac had gone offline (it had not: Rouh was running on it).
  Then "every rouh.page address fails" was concluded from `mgpepe.rouh.page` (retired by the rename to `pepe.rouh.page` on 9 December, so it stops answering by design) and from bare `rouh.page` (which never had a route).
  The relay itself was healthy throughout: `pepe.rouh.page` answered.

## What stops it now

0. **Nothing switches an address off silently.**
   **Replaced (10 December 2026, Petar: "Why do we have a turn off button? Shall we just remove it?"):** Turn off on the URL card, asking first.
   Now nothing that closes the address sits on the URL card or beside any everyday button.
   The one way left is an emergency card of its own at the foot of Your Rouh, "Close my Rouh to the internet", for a lost phone or a suspected break-in: it says what it does, asks ("Close <address> now? Nobody can reach your Rouh from outside until you turn it on again."), and only then closes it with Close it now.
   Turn on URL, on the URL card, opens it again.
   Checked the same evening: the Mac app (its setup API calls are state, name and open), the phone app, the first-run and setup screens and Anatomy have no other button that closes the address; Disconnect from rouh.land, which also stops the URL, opens a sheet that says so and asks first.
   When it is pressed, who, when and from where (through the address itself, or the computer's address) are kept, written to the log, and told to the owner at once, on the phone too, with the way to turn it on again.
   While it is off, Your Rouh's URL tile says "Off, turned off by <who>", the card says who turned it off and when, and the setup API's `off_said` says the same, so Rouh for Mac says "Your address is turned off" instead of "All good", and never restarts anything for it.

1. **The relay is opened from outside every minute, and its operator is told.**
   `rouh/relay_watch.py` opens `https://mailbox.rouh.page/v1/health` over TLS, with a certificate a phone trusts, the way a visitor comes.
   `mailbox` is the relay's own service, beside frps with its own frpc, so it never depends on anybody's computer.
   On the Rouh that operates the relay (`python manage.py relay_watch on`), two misses in a row (about two minutes) send one notice, on the screen and at once on the phone (Telegram), saying what broke in plain words ("turned away with unrecognized name: no route for that name", "the certificate", "did not answer in time", "refused").
   One more notice comes when it works again.
2. **The relay heals itself, and says what it did.**
   `relay/heal.py` in rouh-land/rouh-relay runs on the relay every minute (`rouh-relay-heal.timer`, as root).
   It checks frps's API, the judge, a Rouh's way in (TLS on 7000 against the relay's CA), a visitor's way in to `mailbox.rouh.page` (SNI on 443, `/v1/health`), and that every name frps holds as online actually routes.
   It restarts what is stuck (frps, the judge, the mailbox, or the mailbox's frpc, the last also when certbot renewed a certificate that frpc still serves the old copy of), at most once every 10 minutes per service, and checks again 15 seconds later.
   Each heal is written to `/var/lib/rouh-relay-heal/state.json` (no Rouh's name, address or secret), which the mailbox's `/v1/health` carries, so the operator's watch tells each heal on the phone: "The relay healed itself: restarted rouh-relay-frps, because ...".
   Proved on 10 December 2026 by stopping the mailbox's frpc on the relay: `mailbox.rouh.page` was turned away with "unrecognized name", and the watchdog restarted it and wrote the heal down.
3. **Every Rouh checks its own address from outside every minute, and heals its side.**
   `relay.CHECK_EVERY` is 60 seconds (was 600).
   After 2 misses `relay.reachable` is false, and nothing says "connected": Your Rouh's URL tile and card say "Can't be reached right now", with the reason, and that it is not the person's doing.
   After 3 misses frpc is started again (at most once every 10 minutes), also while frpc is stuck reconnecting.
   After 5 misses (about five minutes, so a landing's restart never does) the owner gets one notice, on the phone too, and one when it answers again.
   When the relay's own address fails as well, the words say that either the relay or this computer's way to the internet is down.
4. **Rouh for Mac says "All good" only when the address opens from outside, and heals the Linux machine.**
   Every 30 seconds the app reads Rouh's `reachable` (setup API, `reachable` and `reachable_said`) and opens the address and the relay's own address from macOS.
   When the address does not open, the menu, its icon and the home window say "Your address can't be reached right now", and that it is not the person's doing.
   When the Mac reaches the relay but not its own address for 3 minutes, the app starts Rouh and its Linux machine again, as Stop then Start did by hand, at most once every 30 minutes (rouh-land/rouh-mac, `AddressHealth`).
   This is Rouh for Mac 0.5.14 (tagged `mac-v0.5.14`, its Swift tests passed on GitHub's Mac).
   On 10 December 2026 its build waited, because the organisation's GitHub Actions budget ($100 a month, set to stop at the limit) was spent; it builds and reaches Macs as soon as the budget allows.
   The same evening Stop Rouh in the menu could not be confirmed (its confirmation hung on the menu's window, which closed when pressed); 0.5.15, on rouh-mac's branch `one/stop-confirm`, asks in an alert of the app's own instead.
   0.5.15 also says "Your address is turned off" when it is.
5. **How to tell next time.**
   The relay keeps the truth: `curl -s http://127.0.0.1:7400/api/proxy/https` on the relay lists each name, online or offline, with its last start and close.
   A name that is offline there while its owner's Rouh says it is running is that Rouh's line, not the relay.
   Test a live name (from Your Rouh), never a retired one or the bare domain.
   Before anything else, look at the Rouh's own switch: Your Rouh's URL card (or `"on"` in its relay state) says whether its address is turned off, and since this night, by whom.

## Later that evening: "offline again" at 22:29 Sofia time

- Petar, at Maria's Mac, signed Claude Code in at about 22:28 (Sofia time, CET+1); a minute later the page showed "Rouh could not be reached. Check that this device is online, then try again.", the Claude limits said Unavailable, and thor.rouh.page answered again at 23:06.
- What the relay shows: Maria's line (`comfy-hawthorn`) had no break from 20:07 CET until 22:04 CET (21:07 to 23:04 Sofia), and her core had run without a restart since 21:07 Sofia (`/healthz`, `started`).
  So at 22:29 her Rouh had not dropped off the relay.
  That toast is the page's plain words for any error that mentions a lost or refused connection (`plain_errors`, `rouh/static/app/new_here.js`), so it can come from a request inside Rouh that failed, not only from the device being offline.
  **What it was (found the same night):** her message carried three phone photos (7.9, 7.3 and 7.8 MB, about 23 MB) to a Claude Code chat, which goes from Rouh's core to the one program as one line on its control socket, pictures in base64 (about 31 MB).
  The socket read at most 8 MB a line, so the program closed the connection unread, the core got a reset, and the page said "Rouh could not be reached" four times over, once per retry ("The old answer is not in it").
  The fix (`one/web.py` SOCKET_LINE_LIMIT, 64 MB at 67e44566, 160 MB at 5b314036) was on main from 21:01 UTC but not yet released: her Rouh ran the release of 19:26 UTC (490b1dc9), and takes the next one by itself.
  Proved the same night: the same three photos in a Claude Code chat of a test world with the real one program were answered, and the real Claude read all three in one 31 MB message at full size, so the photos are not made smaller.
- What did cut every Rouh's line, hers included, was the relay's own watchdog: at 22:04 CET it restarted frps because "2 of 9 addresses frps holds as online are turned away", and the only thing turned away at that second was another Rouh reconnecting (its listener closed at 22:04:07).
  A restart of frps drops every Rouh's line for a few seconds and every open page has to reconnect.
  **Fixed the same night** (rouh-land/rouh-relay `relay/heal.py`, installed on the relay): a name counts as unrouted only when it is still turned away 20 seconds later and frps still holds it as online.
- From 19:00 to 20:07 CET Maria's frpc was started again about every two minutes (a new frpc each time); that stopped when her core restarted at 20:07 CET onto the evening's code, and did not come back.
- Rouh for Mac 0.5.15 (Stop Rouh can be confirmed again) did not build that evening because GitHub's Apple-chip Macs were not acquired ("The job was not acquired by Runner of type hosted"); mac-build.yml now takes the Mac to build on as an input, and 0.5.15 was built on an Intel Mac, which builds both chips the same way.
