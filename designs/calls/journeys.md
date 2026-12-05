# Journeys: Phone

Derived from the spec "Rouh Phone: Rented Voice with Multiple Vendors" (5 December 2026) and from the other Connections sections (Microsoft Teams, iMessage); none were named by the owner. The spec names what the page must show per vendor: "last successful real call (time and recording link), pass rate over 7 days, latency, cost per minute. No recording, no green."

1. **Who called, and did anybody leave a message?** (most frequent)
   Starts: a notice "Sam left a message by phone", or Connections, Phone.
   Question: "what did they want, and how do I reach them?" Answer: the headline sentence and the Messages list - who, when, the gist, their number.
   Target: 0 presses after the page opens (1 from the notice), 5 s, above the fold at 390 px.

2. **Read one call.** Starts: a call in the list, or the notice's link (`?call=`).
   Question: "what exactly was said, and what did Rouh do?" Answer: the transcript, what was done (message taken, ended, fallback), latency and cost.
   Target: 1 press, the transcript in 3 s.

3. **Does the phone work?** (most frequent, for the owner)
   Starts: the page. Question: "is Rouh answering calls, on which number, and is the vendor healthy?"
   Answer: the headline sentence (answering or not, the number, the vendor's state with a word and a shape) and the vendor table with "no recording, no green".
   Target: 0 presses, 3 s.

4. **Set it up the first time.**
   Starts: the page, nothing set up. Question: "what do I do first?"
   Answer: three numbered steps in order - Twilio's keys (on the Keys page, one link), pick the number that rings Rouh, turn answering on - each saying whether it is done.
   Target: each step 1 press from here; never a dead end.

5. **Prove it with the lab.**
   Starts: the page, a number wired. Question: "did a real call pass?"
   Answer: the milestones with what proves each, and the lab's last calls with pass or fail and why. Action: Run a lab call (picks a scenario).
   Target: 1 press to place one; its result appears in the list without reloading.

6. **Change who Rouh knows and what it says.**
   Action: the owner's own numbers, the number calls are handed to, the greeting, what is kept and for how long. Save.
   Target: 1 press to Save, the saved line said once.

7. **See which vendor takes calls, and why one is skipped.**
   Answer: the routing list per job (inbound, outbound, texts), each vendor in order with the reason it is skipped, if it is.
   Target: 0 presses after scrolling to it.
