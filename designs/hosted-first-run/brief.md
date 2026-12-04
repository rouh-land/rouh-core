# Brief: a hosted Rouh's first run

## Petar's words (4 December 2026, task 214)
"okay so where are we. is it ready? did you try it once? is there a rouh running there? should I be trying to register a new person that pays?"

The job, from the brief Rouh wrote for it: build the "hosted first run" in rouh-core, switched on with ROUH_HOSTED=1. A hosted customer can't sit at the machine, and Rouh's first-run page today only answers "from this machine". So a customer needs to be able to set up their own Rouh through the browser, safely, with a one-time link from the control plane on rouh.land. Include "Bring back your copy" on that page: restore from the customer's own backup.

## What this is
The first screens a hosted customer sees: rouh.land rented them a Rouh of their own in a cell on our servers and showed them a one-time link to it. The link opens their Rouh's own first run, at its own address. They either set up a new Rouh, or bring back the Rouh they had, from the copy it kept in their own Cloudflare R2 or Amazon S3 bucket.

## Who comes here, and how often
Each customer, once, on a desk or a phone, straight from rouh.land after paying. A customer who brings back a copy comes once more, after a server was lost or when moving from a Rouh at home. Never Petar day to day.

## The journeys it must make obvious and quick
1. New customer: "I just paid; how do I start my Rouh?" Set up a new one.
2. Returning customer: "I have my Rouh's copy in my bucket; bring it back here."
3. "I typed something wrong": wrong keys, bucket or password, told at once on the same page.
4. "Is it coming?": the copy downloading and opening, with how much.
5. "Now what?": the copy is handed over; where their Rouh comes back and how to sign in.
6. "This link does not work": opened without its code, or after the Rouh was set up.

## Freedom
Design it around what the customer comes to do. The hosted first screen may differ from the home one (Independent makes no sense on a server we run).

## Must keep (the only fixed things)
- Connected Rouh as the way to set up a new Rouh, with what Connected gives (the existing card's list).
- The setup code: nothing before the owner is made works without it; nothing on the page shows it.
- Bring back needs: Cloudflare R2 or Amazon S3, the Account ID (R2) or region (S3), the bucket, the access key ID, the secret access key, and the copy's password.
- The promise: the keys and the password are used once to fetch and open the copy and kept nowhere, not by the Rouh's host (rouh.land) either.
- The copy replaces this new Rouh; the person signs in afterwards with the email and password they had.
- The words "Copy off this machine" (where the copy was set up) and "Bring back your copy".

## Style
Rouh's sign-in and first-run look as it is: dark ground #0b0d10, one blue accent #4c8dff, cards of 14 px radius, the step dots, system sans. Follow it; do not restyle the rest. Works at 390 px.

## The real counts
A copy is 50 MB to 5 GB (a Rouh's database, files, workspace and code). Downloading 1 GB takes about 10 to 60 s on a server; opening it as long again. The password Rouh made is 6 groups of 5 letters and digits (ABCDE-FGH23-...).

## Settled words
Connected Rouh; Bring back your copy; Copy off this machine; Cloudflare R2; Amazon S3; Account ID; Region; bucket; access key ID; secret access key; the copy's password; rouh.land.
