# Phone calls (Rouh Phone)

Petar, 5 December 2026: "rouh can you build voice calling. I will give you the spec", with the spec "Rouh Phone: Rented Voice with Multiple Vendors".
Rouh rents the hard part of a call (carrier, speech recognition, turn-taking, interruptions, speech) from voice vendors, and keeps every decision in its own code.
The page is Anatomy, Connections, Phone calls (`/anatomy/connections/calls`, `callspage.js`, designs in `designs/calls/`).
It is not the older Connections, Phone (`rouh/relay.py`), which is using Rouh on your phone's browser.

## The parts

- `rouh/calls/contract.py`: the one vendor adapter contract (`Adapter`), with `NotSupported`, `BadSignature` and Rouh's own event names. Rouh core calls only it and never imports a vendor SDK.
- `rouh/calls/adapters/twilio_relay.py`: Twilio with ConversationRelay, the first vendor. REST over httpx, TwiML by hand, every webhook's `X-Twilio-Signature` checked first, and `RelaySocket`, the translator of ConversationRelay's socket protocol into the brain.
- `rouh/calls/brain.py`: the one call brain. Who the caller is (owner, trusted contact by a number the owner linked, or stranger), what the model is told, the tool marks (`[[message: ...]]`, `[[end]]`) stripped before anything is spoken and run by Rouh's code, the fallback line when the model has not started within 8 s, and telling the owner once the call ends.
- `rouh/calls/record.py`: the setup and the normalized call record (`phone_setups`, `phone_calls`).
- `rouh/calls/routing.py`: ordered vendor lists per job, skipping a vendor without keys, with a failed health check, with its last 3 lab calls failed, or over its monthly cap.
- `rouh/calls/lab.py`: the call lab: a real call from the lab's test number to Rouh's number, recorded, and a verdict read from Rouh's own stores.
- `rouh/web/calls.py`: the page's API, the vendors' webhooks (`/hooks/phone/twilio/...`), and the brain's OpenAI-compatible endpoint (`POST /phone/brain/v1/chat/completions`, Bearer the brain's secret) for ElevenLabs, Vapi and Telnyx.
- The per-call socket is `/phone/brain/ws/<call id>?k=<token>` (`rouh/project/asgi.py`), the token signed with the brain's secret for that one call and given only to the vendor in signed TwiML.
- Keys: Twilio's Account SID and Auth Token on Anatomy, Connections, Keys (`rouh/service_keys.py`, service `twilio`), sealed, read at each call, never logged.
- Model: the "phone" use on the Models page (Cheaper tier, for speed).
- `rouh/testing/fake_twilio.py` stands in for Twilio in test worlds and plays a whole ConversationRelay call into Rouh; it proves Rouh's side of the wire, never the phone network.

## Milestones

A milestone is done only when its proof passes over a real phone call on the public network.
Code, stand-ins and vendor dashboards never count.

| Milestone | State on 5 December 2026 |
|---|---|
| 1. Contract and lab | Built: contract, call record, Phone calls page, lab call. Waits on a Twilio account and two numbers (the owner's Action 526) for its real-call proof. |
| 2. Twilio ConversationRelay, inbound | Built ahead (brain socket, stranger and trusted profiles, take a message, tell the owner, interruptions, silence). Its proof is 3 nights of lab scenarios after milestone 1. |
| 3. Tools and transfer | Started: the transfer TwiML and whisper exist in the adapter; not offered to the model yet. |
| 4. ElevenLabs Agents | The OpenAI-compatible brain endpoint exists; no adapter yet. |
| 5 to 7 | Not started. |

## The spec's open questions, settled as defaults

1. **Who owns the vendor accounts.** Each Rouh uses its own keys, on its Keys page. A hosted sub-account scheme can come later; nothing here assumes one.
2. **A number per Rouh, or an add-on.** Opt-in: nothing rings until an administrator wires a number already in their Twilio account. Rouh never buys a number by itself (`provision_number(buy=True)` exists for a later press with its price said).
3. **Which model runs the brain.** The "phone" use on the Models page, Cheaper tier; one use for every vendor, so lab comparisons are fair.
4. **Recordings.** Default: keep the transcript, no recording; kept 90 days, then taken off (`record.forget_old`). Settable on the page. The lab's own calls are recorded, since "no recording, no green".
5. **The scripted lab caller.** For milestone 1, a Twilio call from the lab's own test number speaking the scenario's lines with `<Say>`. The spec's rented caller on another vendor comes with the second vendor, so it does not share failures with the vendor under test.
6. **Where the page lives.** Anatomy, Connections, Phone calls: the line, messages, calls, vendors with routing, the lab and milestones, the setup.

## Safety, as built

- A caller id can be faked, so until grant-checked look-ups come (milestone 3) every caller, the owner included, can only leave a message: the model's context holds nothing private about the owner.
- Every call starts by saying it is Rouh, an AI assistant (from the September design in task 62, step 14).
- The model asks for a tool with a mark; Rouh's code runs only the tools that caller's kind may have, and records a refused one.
- A lab call never notifies the owner; it only marks that it would have.
