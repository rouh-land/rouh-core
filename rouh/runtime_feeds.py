"""The run feeds: what is running, as the task list and the orb are told of it.

Each part is a module of its own:

- `rouh/runtime_feeds_jobs.py`: the background workers' hooks (`crew_event`), the one list of runs every tab is
  sent (`task_list`), and the numbered work (`workspace_tasks`);
- `rouh/runtime_feeds_tree.py`: the work tree the orb is drawn from (`tree_snapshot`), pushed as it changes
  (`TreeFeed`);
- `rouh/runtime_feeds_own.py`: what Rouh itself is doing, on that tree (`OwnWork`);
- `rouh/runtime_feeds_one.py`: the one program's runs and its questions, over the connection kept open to it
  (`OneFeed`);
- `rouh/runtime_feeds_deploys.py`: a deploy of the one program, waited for and told to every tab
  (`watch_one_deploy`, `deploy_onto_a_landed_change`);
- `rouh/runtime_feeds_spend.py`: what it all costs (`spend_now`);
- `rouh/runtime_feeds_shared.py`: a list built once for every tab asking (`_built_once`), and what a run changed
  (`remember_what_it_changed`).

A job whose work will not go onto main is `rouh/runtime_conflicts.py`.

`runtime` gives every name here that anything else uses, as `runtime.<name>`. It imports this module as it
loads, so what the parts need of the process - its tabs, its crew, its memory - is imported from `runtime`
inside the function that uses it, and a name set on `runtime` is still the one it uses.
"""
from __future__ import annotations

from .runtime_feeds_deploys import deploy_onto_a_landed_change, watch_one_deploy  # noqa: F401
from .runtime_feeds_jobs import crew_event, task_list, wipe_test_jobs, workspace_tasks  # noqa: F401
from .runtime_feeds_one import OneFeed  # noqa: F401
from .runtime_feeds_own import OwnWork  # noqa: F401
from .runtime_feeds_shared import _built_once, remember_what_it_changed  # noqa: F401
from .runtime_feeds_spend import spend_now  # noqa: F401
from .runtime_feeds_tree import tree_snapshot, TreeFeed  # noqa: F401
