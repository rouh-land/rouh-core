# The rouh.page outage of 10 December 2026, and what stops it now

Petar, that evening: "This relay is a pretty important thing! People will go crazy if this happens with users."

## What happened

- At 16:21 CET a person's Rouh, running in Rouh for Mac, lost its line to the relay.
  frps (the relay) closed that name's listener, and from then on every visitor to its addresses (`thor.rouh.page`, and the born name behind it) was turned away at the TLS hello with the alert "unrecognized name".
  That alert is what frps sends for a name it has no line for.
- The Rouh's last check-in at rouh.land was at the same moment.
  Nothing was refused by the relay's judge for it afterwards.
  So the Rouh itself had stopped reaching out: the Linux machine inside the Mac (colima) had lost its network.
  Stop Rouh, then Start Rouh, which starts that machine again, is the cure.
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
5. **How to tell next time.**
   The relay keeps the truth: `curl -s http://127.0.0.1:7400/api/proxy/https` on the relay lists each name, online or offline, with its last start and close.
   A name that is offline there while its owner's Rouh says it is running is that Rouh's line, not the relay.
   Test a live name (from Your Rouh), never a retired one or the bare domain.
