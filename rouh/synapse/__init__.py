"""Synapse, Rouh's memory (task 85, steps 85-01 and 85-02; task 217, step 217-02).

The design is the spec in the workspace, task 85's step 85-01 (one memory for Rouh), and the decision numbers
in the comments here (D1 to D93) are its. It began on 3 October 2026 as a lab nothing else read; it is Rouh's
memory now. Synapse Master, the owner's, is kept in step with every source (mail, calendar, meetings, contacts,
workspace files, tasks, chats, cards, Slack, thoughts, rules and the jobs Rouh runs) and is read by every chat:
each message's seeds (`messageseeds`), the automatic recall before a turn (`autorecall`), and the synapse_
tools. It holds the contacts (a contact is a person item) and the person's rules, notes and vocabulary. Jobs are
handed what it holds on their brief and their reports are kept in it (`jobmemory`). Dreaming runs every night
at 01:00 on Clockwork (`dreaming`), and the nightly self-test at 02:00 (`lab/nightly`).

What was taken from Mem0 on 4 December 2026 (task 217, step 217-02): which fact is current, known as an item is
read and everywhere it is read (`dreaming.note_from_reading`, layers and recall reading the notes); time phrases
and as-of answers (`when`); temporary facts that expire and a lock the tidy-up never touches; named things as
items and a third search signal (`named`); keep and skip rules per source; pictures read by a model that sees
(`vision`); a lift for what was used lately; and a profile of the owner (`layers`, `owner`).

What each part is:

- `numbers`   every starting number in the spec, each adjustable per dataset (D5)
- `db`        plain SQL over the `synapse` schema (migration 0062)
- `ai`        OpenAI: embeddings, the helper and answer models, and `decide` (D66)
- `trace`     every operation written down step by step, for the debugger
- `text`      passages, compact lines, quote checks
- `datasets`  the sets of data, each isolated, with its own side chat
- `ingest`    storing, editing and deleting an item, every step traced
- `search`    hybrid search, words and meaning fused (D36 to D39, D70)
- `walk`      the budgeted best-first traversal (D41 to D48, D71)
- `recall`    the pack, the rules, the checkpoint and the answer (D46, D50, D59)
- `layers`    thread, topic and profile layers, updated by diff (D53 to D55)
- `mapping`   the tiny map (D13 to D18)
- `learning`  usage feedback on link strengths (D57)
- `evaluate`  evaluation sets and runs, with and without decision models (D79)
- `seeds`     the example datasets, all fictional
- `when`      time phrases and as-of moments in a question
- `named`     named things besides people, as items, and the search signal they give
- `vision`    pictures read into words
- `jobmemory` memory for background jobs, at their start and at their end
- `worker`    the queue of ingest and layer jobs
- `chat`      the tools Rouh has in a dataset's side chat
- `sources/`  the connectors that bring things in: Gmail (`gmailsync`), Calendar (`calsync`), the meeting
              library (`meetings`), iCloud contacts (`contacts`), and files and mail read as items
              (`parsing`, `mailfiles`)
- `lab/`      the nightly self-improvement lab: `nightly`, `night`, `improvements`, `recalibrate` and the scale
              benchmark (`benchmark`)

Every module that moved into `sources/` or `lab/` is still reachable at its old path,
`rouh.synapse.<name>`, as the very same module object (`_OldPath` below), so nothing that imports it
changed with the move.
"""
import importlib
import importlib.abc
import importlib.util
import sys

#: Each module that moved, and the subpackage it lives in now.
MOVED = {"gmailsync": "sources", "calsync": "sources", "meetings": "sources", "contacts": "sources",
         "mailfiles": "sources", "parsing": "sources",
         "benchmark": "lab", "improvements": "lab", "nightly": "lab", "recalibrate": "lab"}


class _OldPath(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """`rouh.synapse.<name>` for a module that moved: the module at its new path, imported there once,
    never a second copy. Asked only after the ordinary finders found no file at the old path."""

    def find_spec(self, fullname, path=None, target=None):
        parent, _, name = fullname.rpartition(".")
        if parent != __name__ or name not in MOVED:
            return None
        return importlib.util.spec_from_loader(fullname, self)

    def create_module(self, spec):
        name = spec.name.rpartition(".")[2]
        module = importlib.import_module(f"{__name__}.{MOVED[name]}.{name}")
        spec.loader_state = module.__spec__
        return module

    def exec_module(self, module):
        # The import system has just put the old path's spec on it; the module keeps its own.
        module.__spec__ = module.__spec__.loader_state


if not any(isinstance(f, _OldPath) for f in sys.meta_path):
    sys.meta_path.append(_OldPath())


def __getattr__(name):
    """`rouh.synapse.<name>` as an attribute, for a module that moved, even before anything imported it there."""
    if name in MOVED:
        return importlib.import_module(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
