# Journeys: Devices (tier: full, a new screen)

Each starts on Devices, inside Rouh's own page: Machine > Devices in the menu, Anatomy > Connections > Devices, or the address /devices, which sends on to /anatomy/connections/devices (since 5 December 2026, step 218-13). Before that it was a page of its own.

1. **Pair my new phone** (most frequent). Question: how do I get Rouh on my phone? Data: the QR, the minutes left, then the phone that asked. Action: Add phone, scan with Rouh Mobile, Confirm. Target: 2 presses on the computer, under 60 s end to end.
2. **Is my phone getting Rouh's notifications?** (most frequent after pairing). Data: the phone's notifications state, its last notification and whether it arrived at the relay, last seen. Action: none, or Send a test. Target: the answer in the first sentence, 0 presses, 5 s; a test in 1 press.
3. **I lost my phone: cut it off now.** Data: which phone, last seen. Action: Remove, confirm. Target: 2 presses, 10 s; the page says it ends at the phone's next request.
4. **What may Rouh ask my phone for?** Data: five permissions per phone, on or off. Action: turn one on or off. Target: 1 press per permission, its state visible without opening anything else... (folded under the phone, 1 press to open).
5. **A phone I don't know asked to pair.** Data: its name, model, key print, when. Action: Refuse. Target: 1 press, 5 s.
6. **The code ran out before I scanned.** Data: "This code ran out". Action: Make a new code. Target: 1 press.
7. **Give the phone a name I recognise.** Action: Rename, type, save. Target: 3 presses, 10 s.

## Step 218-13 (small tier): Devices inside Rouh's layout

8. **Open Devices without leaving Rouh.** Question: where are my phones? Start: the menu, Machine > Devices, with a conversation open. Data: the Devices section in the canvas, the conversation still beside it. Action: one press. Target: 1 press, 2 s, the chat and the menu still there. Met.
9. **An old link to /devices still works.** Start: https://<rouh>/devices. Target: lands on Connections > Devices inside Rouh, 0 presses. Met.
Journeys 1, 3, 5 re-walked inside Rouh: Add phone, the QR (decoded from screenshots at 1440 and 390 px), Confirm with the key print, Remove with its sheet. Met.

## Task 221-01 (small tier): a Mac on Devices (Rouh for Mac, the desktop companion)

10. **Pair my Mac.** Question: how do I get Rouh for Mac on my Rouh? Start: Devices, Add phone or Mac. Data: the same one-time code, and under it "Pairing this Mac? Open the code in Rouh for Mac", with Open in Rouh for Mac (a rouh://pair link Rouh for Mac takes) and Copy link (to paste in its Pair window). Action: Add phone or Mac, Open in Rouh for Mac, then Confirm this Mac with its key print. Target: 3 presses on the computer, under 60 s. Met (proved with the companion's own code against a test Rouh; the press on a real Mac is not proved yet).
11. **What can Rouh reach on my Mac?** Data: the Mac's card: "Reaches: only the folders you connect in Rouh for Mac", last seen, paired; no phone notifications or phone permissions on it. Action: none. Target: 0 presses, 5 s. Met.
Must-keep touched: journeys 1, 3, 5 and 7 for phones are unchanged (phones keep their notifications line, Send a test and permissions); journey 3 (Remove) and 7 (Rename) work the same for a Mac, and Remove cuts the Mac's live line at once.

## Small change, 5 December 2026 (task 220, Rouh in Your Browser): a browser on Devices
Journeys this change touches (each starts on Devices, on a computer):
8. **Pair this browser.** Question: how do I connect Chrome? Data: the same one-time code. Action: Add phone (the pairing panel), Copy link, paste it into the extension's side panel, then Confirm here. Target: Copy is 1 press; the panel says the code also goes into Rouh in Your Browser.
9. **Is my browser connected, and where may Rouh act?** Data: Online or Offline now, and its sites with Off, Read only or Read and act. Target: 0 presses, on the browser's card.
10. **Turn a site down from Rouh.** Action: Make read only, or Turn off. Target: 1 press, with a toast; turning a site up stays in the extension.
Must keep it touches: Remove (unchanged), the key print on a waiting browser (unchanged, now naming Rouh in Your Browser).

## Small change, 6 December 2026 (task 218, step 218-23): pairing on the same phone

Rouh Mobile now signs people up and in on the phone itself, so the phone is often the only screen: there is
no computer to show a code. These journeys are added; the ones above are unchanged outside the app.

7. **Pair the phone I'm holding** (after a hosted Rouh's first run, or a sign-in, inside Rouh Mobile).
   "I'm in my Rouh on my phone. Make this phone get notifications."
   Starts: any page of Rouh in the app's web view that was not opened by a paired phone. Answer needed: that
   this phone is not paired, and one way to do it. Action: Pair this phone on the bar; the app takes the
   code by itself, comes back to Devices showing its key print; Confirm.
   Target: **2 taps, under 15 s**, no second screen. "Not now" hides the bar for the visit.
8. **New phone, old one gone** (a lost or replaced phone).
   "I set up my new phone. My old one shouldn't get anything any more."
   Starts: Confirm of the new phone in the app. Answer needed: which other phones are still paired, with
   model and last seen. Action: Remove beside the old one (and its confirm), then Done back to the app.
   Target: **3 taps**, under 20 s.

Must-keep touched: the key print and Confirm/Refuse before any phone is paired (never skipped in the app);
Remove keeps its confirm; nothing changes in a normal browser.
