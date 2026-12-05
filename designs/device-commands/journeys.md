# Journeys (Rouh's draft, from the spec and today's Devices section)

1. **Let Rouh do something without asking** (most frequent after pairing). Starts: the phone's card. Question: "Can Rouh
   check my battery without bothering me?" Data: each command's current mode. Action: set device.status to Allowed.
   Target: 2 clicks, 5 s, from the card.
2. **What did Rouh do with my phone?** (most frequent later) Starts: the card, or a notification that says Rouh asked.
   Question: "What did Rouh ask, why, and what went back?" Data: activity: time, command, why, task, result, state.
   Action: read, open the task. Target: 1 click to the list, the newest visible without scrolling.
3. **Turn something off.** Starts: the activity list or the grants. Question: "Stop Rouh reading my contacts." Action:
   set it Off, with Undo. Target: 2 clicks, 5 s.
4. **Is the phone reachable right now?** Starts: the card. Question: "Will a background request get through?" Data: the
   answer or a clean timeout. Action: Ask for its status now. Target: 1 click, answer within 26 s, said in words.
5. **Set up Home and Office.** Starts: Devices. Question: "Tell me when I get home." Action: add a place by name and
   coordinates, send the places to the phone. Target: under 1 minute for one place.
6. **Why was a request refused?** Starts: Rouh's chat said "off on the Devices page". Data: that command's mode and its
   refused entry in the activity. Target: find the row in 1 click.
