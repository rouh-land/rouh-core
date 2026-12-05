# Brief: Phone (Anatomy, Connections, Phone)

## The request, word for word
Petar, 5 December 2026: "rouh can you build voice calling. I will give you the spec" - with the spec "Rouh Phone: Rented Voice with Multiple Vendors".
From the spec: "The Phone page shows, per vendor: last successful real call (time and recording link), pass rate over 7 days, latency, cost per minute. No recording, no green." And open question 6: "Phone page design: where the routing lists, vendor health and lab results live in Rouh's settings."

## What it is
One page for Rouh's phone line: whether Rouh answers calls and on which number, who called and what they left, each call's transcript, the voice vendors (one built, five planned) with health and proof, the routing lists, the call lab, and the setup. A section of Anatomy, Connections, at /anatomy/connections/calls, like Microsoft Teams and iMessage beside it.

## Who comes, how often
The owner: daily once calls come (messages), weekly to check the line, a few times while setting up and proving the milestones. An administrator sets it up.

## Journeys
See journeys.md (7).

## Freedom
The page structure is free. Fixed: the data and its names (call, message, vendor, routing, lab, milestone, answering), the spec's per-vendor facts and "no recording, no green".

## Must keep
1. Whether Rouh answers calls, and its number.
2. Messages taken: who, when, gist, number.
3. Every call, opening to its transcript and what was done.
4. Per vendor: maturity, health, last real call with recording, 7-day lab pass rate, latency (p50/p95), cost per minute; green only with a recording.
5. Routing lists per job with why a vendor is skipped.
6. The lab: run a call, scenarios, last results with pass or fail and why.
7. The milestones and what proves each, with which is proved.
8. Setup: owner numbers, hand-over number, greeting, what is kept and how long; Twilio's keys live on the Keys page (linked), never typed here.
9. The addresses to give a vendor (voice webhook, status webhook, brain endpoint) with Copy.

## Style
Rouh's tokens only, one accent, as the Teams section. Dark and light. States are a word with a shape, never colour alone.

## Real counts
Today: 0 calls, 0 messages, 1 vendor built (Twilio ConversationRelay), 5 planned, 7 milestones, 3 lab scenarios. A busy line: 30 calls listed, 20 messages.

## Settled words
"Rouh answers calls" (the switch), "Messages", "Calls", "Voice vendors", "Routing", "Call lab", "Milestones", "Run a lab call", "Wire this number", "Check now".
