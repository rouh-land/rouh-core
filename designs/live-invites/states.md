# States: Live, Connect and Invites sent

MUST
1. No invite sent yet: Invites sent shows a designed empty state that points at the form.
2. Ten waiting invites and twenty ended: the list stays a list, ended behind Show ended (20).
3. An invite made before links were kept: no Copy or QR; the row says so and offers Withdraw.
4. Finder, exact match: one row drops down (name ·tag, address, the person's name if known, Connected or not). Partial or unknown: nothing at all, no "not found".
5. A picked Rouh already connected: the button says it is connected already; no second invite.
6. No expiry chosen: the line says "No expiry. Still works once."
7. Phone, 390 px: long names and addresses wrap, chips wrap, no sideways scroll.
8. Twelve silos with long names: the Silo select holds them.

SHOULD
- A link withdrawn a moment ago moves to ended without a reload.
- An expired invite moves to ended by itself.
- A replaced invite says by which.
