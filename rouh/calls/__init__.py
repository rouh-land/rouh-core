"""Rouh Phone: phone calls with the hard part rented from voice vendors, every decision Rouh's own.

Petar, 5 December 2026: "rouh can you build voice calling. I will give you the spec" - the spec
"Rouh Phone: Rented Voice with Multiple Vendors" (task 62, step 14 held an earlier, unbuilt design for
outbound calls; where the two differ, the spec wins). `docs/phone-calls.md` has the whole of it.

- `contract.py`: the one vendor adapter contract every vendor implements; Rouh core calls only it.
- `adapters/`: one module per vendor, and the only place a vendor's wire format is known. No vendor
  SDK is imported anywhere: an adapter speaks the vendor's REST and socket protocol itself.
- `brain.py`: the one call brain every vendor feeds, per call: who the caller is, what they may
  get, what is said, which tool runs. Asks the model the Models page gives the "phone" use.
- `record.py`: the normalized call record and the setup.
- `routing.py`: the ordered vendor lists per job, with health, lab results and caps.
- `lab.py`: the call lab, the only proof that counts: real calls over the public phone network.
"""
