"""Which of what automatic recall found goes first (`autorecall.run`): how much each kind of item says for its
tokens, the files that are never brought in, and the one order the look-ups' lists are put in.

Moved whole out of `autorecall.py`. Nothing here reads the database or asks a model."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .autorecall_lookups import Entity

#: Which items say most for their tokens, first: what happened (a meeting, an email, an event, a task, a note),
#: then a profile, then a chat or a card, then a file. Within a rank, nearest to now first.
KIND_RANK = {"vocabulary": 0, "meeting": 0, "mail": 0, "event": 1, "task": 1, "note": 1, "layer": 2, "doc": 3, "file": 4}
#: Never brought in: the task list Rouh writes out of its database, which names every task there is, so it
#: matches every name and says nothing about any of them; and a workspace file that is code or data (the
#: Control Room's cards.json, a page's index.html, a script), which names everything it lists and reads as
#: nothing a person said. Notes, documents and the rest of a task's files still come in.
NOISE = re.compile(r"(^file:|/)_tasks\.md$|^file:.*\.(json|jsonl|html?|css|m?js|ts|py|sh|csv|tsv|xml|ya?ml|svg|map|lock|"
                   r"jpe?g|png|gif|webp|heic)$", re.I)


def rank_of(row: dict) -> int:
    kind = str(row.get("kind") or "")
    key = str(row.get("source_key") or "")
    if kind == "doc" and key.startswith(("chat:", "card:")):
        return 2
    if kind == "doc" and key.startswith("file:"):
        return 4
    return KIND_RANK.get(kind, 3)


def _rank(ents: list[Entity], found: dict[int, list[str]], connected: list[str],
          ranks: dict[str, int] | None = None) -> tuple[list[str], dict]:
    """Best first: the named people's own cards and the named tasks, then what two or more named things share
    (the most first, then by `rank_of`; never a workspace file), then the best of what the connection walk found, in its order, then
    each thing's own, in turn."""
    ranks = ranks or {}
    hits: dict[str, set[int]] = {}
    for n, ids in found.items():
        for i in ids:
            hits.setdefault(i, set()).add(n)
    order: list[str] = []

    def put(i: str) -> None:
        if i not in order:
            order.append(i)

    for e in ents:
        if e.item and e.kind in ("person", "task"):
            put(str(e.item))
    # A workspace file is never put first for holding several named things: notes written about a meeting name
    # everybody in it, and it is the meeting that was asked about. It keeps its place among each thing's own.
    shared = [i for n in sorted(found) for i in found[n] if len(hits[i]) >= 2 and ranks.get(i, 3) < 4]
    for i in sorted(dict.fromkeys(shared), key=lambda i: (-len(hits[i]), ranks.get(i, 3))):
        put(i)
    for i in connected:
        put(i)
    rounds = max((len(v) for v in found.values()), default=0)
    for k in range(rounds):
        for n in sorted(found):
            if k < len(found[n]):
                put(found[n][k])
    return order, {i: sorted(v) for i, v in hits.items()}
