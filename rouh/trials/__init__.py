"""Trials: a made-up person tries a change the way a real one would, before it ships.

Petar, 4 November 2026: "Rouh is bad at human usability. What it builds tends to be complicated
and confusing, and its explanations are hard to read." So every change a person will see goes
through one more stage of gene therapy after its Playwright proof: a fresh tester who knows nothing
about Rouh's code, plans or words is handed a persona and a goal, and tries to reach it through a
real browser, at a phone's size, thinking out loud. Playwright says the change works; a trial says a
person can use it. Their reports are kept apart, and a gene passes both.

**The tester** is the model on the Smart tier (the use `trial_tester`, `rouh/modeldefaults.py`),
asked one step at a time through the LLM service, which asks Claude Code on the subscription for
every use of Trials and never the per-use API (Petar, 1 December 2026: "can you move testing trials
to claude code please?", `Use.claude_code`, `one/claude_ask.py`). Its whole context is its tester's profile (a row,
`TrialTester`, the person's own, written in the second person; the first two come from `personas/`), a short brief of what Rouh is to them (`BRIEF`, or `NEW_BRIEF` for a newcomer and for every try that begins on a site that is not Rouh, such as https://rouh.land), the goal in the
persona's own words, and how to test (`GUIDANCE`). It sees what a person sees and nothing else: the
screen as a picture, the words on it, and a number beside each thing that can be pressed or typed
in, with the words on that thing (`bin/rouh-trial`, which drives the browser). It never sees code,
the page's hidden labels, or an API.

**Where it runs.** The browser is driven where the app being tried is running: a run's own test
world (`./e2e.sh serve`) in its checkout. Each step is sent here (`/internal/trials`), where the
screenshot is kept, the tester is asked what it does next, and the step is written down. So the
person's database holds every trial, whichever run made it, and the model is the one the Models page
names.

**Problems accumulate.** Every confusing or bad moment becomes a problem on one list, with the
persona's own words, the screenshot, how bad it was (blocked, confused, annoyed, minor), the trial
and gene it came from, and when. The same problem seen again (the same screen and the same issue,
judged by the Smart model against the open problems, `trial_matcher`) raises its count and keeps the
new sighting instead of being added twice. The owner's own confusions go on the same list, from
`owner`: a term they ask the meaning of, or saying something in Rouh is confusing (`owner_said`).
A problem is closed, never by hand, when the wave of fixes the owner chose it for has finished (Petar,
22 November 2026: one try and one wave of fixes, with no second test), or when a later trial that passes
visits its screen without tripping on it; closed problems stay on the list with when and by which wave or
trial, and a later try that meets one again opens it again, as `reopen` does by hand.

**Jobs and discussions** (Petar, 4 November 2026, after "Terrible first version of trials"): every try
belongs to a job, what is being tested, and the list shows jobs; who tried each shows only once one is
opened. Every problem has what should have happened, what did and a suggested fix, and a thread where the
owner writes and Rouh answers (`say`, the use `trial_discuss`), from which it is set aside (won't fix,
with why), decided ("fix it like this", which the next round's builder reads), or sent as feedback to
Gene therapy (`set_verdict`). A problem set aside no longer fails a try.

**Pass** is the persona managing the goal with no blocked or confused problem. A failed trial is
fixed by the builder and tried again by a new tester (round 2, then 3); after round 3 the change
ships anyway, its problems stay open, and the owner is told once it is live (`shipped.py`).

Every row carries `org_id` and `user_id`, and every query names both.

**Where it is.** This file is the door: everything outside asks `rouh.trials`, and each part is a module beside it.
What they all stand on is in `common.py`. The testers: `roster.py` (who there is, and who is paused),
`tester_teams.py`, `tester_profiles.py` (their pages, and changing them) and `tester_prompt.py` (what they are told).
A try: `running.py` (step by step), `matching.py` (what it found, put on the list), `step_names.py`, `tries.py` (as it
is shown), `try_removal.py` and `by_hand.py` (one the person asked for). Jobs and journeys: `job_list.py`, and
`lookup.py` for one row by its number. Problems: `problem_list.py`, `problem_talk.py` (the discussion and the verdict),
and the waves of fixes, `fix_waves.py` and `fix_runs.py`. What models read: `model_lines.py` and `build_stage.py`
(what every run is told). The pages' bounded readings are `reading.py`.
"""
from __future__ import annotations

# Every name the rest of Rouh and `reading.py` read from here, wherever it now lives.
from .build_stage import (  # noqa: F401
    BY_HAND, STAGE, FOR_AGENTS, for_runs, PAUSED_STAGE, build_paused, _owner_who, stage_section,
)
from .by_hand import page_of_gene, by_hand_brief, run_by_hand  # noqa: F401
from .common import (  # noqa: F401
    USE, MATCH_USE, WRITE_USE, TALK_USE, NAME_USE, HOW_BAD, HOW_BAD_NAMES, MODES, MODE_NAMES, STATES, MOST_STEPS,
    ROUNDS, DEVICES, DEVICE_NAMES, DEVICE_SIZES, device_of, LOCAL_HOSTS, outside_url, page_of, Refused, NotFound,
    Paused, _Whose, _whose, _m, _now, _cut, screen_name, screen_key, shots_dir, _json_in, COUNTED, _number_next,
    _retire_numbers,
)
from .fix_runs import chosen, fix_brief, fix_chosen, _new_wave, _wave_run, _wave_ended  # noqa: F401
from .fix_waves import (  # noqa: F401
    WAVE_DONE, WAVE_FAILED, WAVE_LOST_AFTER, _wave_dict, _settle_wave, _close_by_wave, settle_waves, waves, _in_waves,
)
from .job_list import (  # noqa: F401
    _job_problems, job_dict, jobs, _one_at_a_time, _request_for, merge_duplicates, KINDS, kind_of, _request_summaries,
    _request_out, requests, job_whole, job, edit_job, journey_number, _job_for,
)
from .lookup import shot_key, _trial, _job, _request_row, _titled, request_title, _number, _job_no  # noqa: F401
from .matching import MATCH, _matches, _put_on_list  # noqa: F401
from .model_lines import (  # noqa: F401
    where_it_went, job_line, STATE_WORDS, tries_index, try_index_line, journey_index_line, page_of_index, page_said,
    line_for_model, problem_line,
)
from .problem_list import (  # noqa: F401
    VERDICTS, SET_ASIDE, STANDINGS, _verdict, _reason, standing, _Stand, local_numbers, _numbers_of, _note_counts,
    _reviewed_ids, problem_brief, problem_dict, _wave_of, _rank, _DECIDED, _standing_q, _seen_again, _awaiting_q,
    problem_query, _ranked, problems, problem_dicts, _problem, problem, _new_problem, _source_of, record,
    screen_name_of_key, sighting, reopen, screens, _worse, _CONFUSED, owner_said,
)
from .problem_talk import set_verdict, TALK, _talk_context, say, feedback_text  # noqa: F401
from .roster import (  # noqa: F401
    PERSONAS, DEFAULT_PERSONA, DEFAULT_SETTING, PAUSE_SETTING, SKIPPED, _header, ensure_testers, _tester_rows,
    tester_brief, personas, _tester, persona, persona_text, default_persona, auto_persona, set_default_persona,
    _tester_rows_light, paused_all, pause_state, set_paused, is_paused, _refuse_if_paused, _team_names, _tester_teams,
    is_tester_name, _names,
)
from .running import (  # noqa: F401
    FAILS, STALLED_AFTER, STALE_ENDING_AFTER, SWEEP_AT_ONCE, THINK_KEPT, ANSWERS_KEPT, TYPED_KEPT, BLIND_TYPED_KEPT,
    start, _history, _observation_text, step, _kept_refusals, _ending_now, _FINISHING, finish, close_stalled, _finish,
    broken, _close_got_past,
)
from .shipped import tell as tell_shipped  # noqa: F401
from .step_names import NAMES, _step_name, name_steps  # noqa: F401
from .tester_profiles import (  # noqa: F401
    SECTIONS, THEM, _key_for, _tester_counts, testers, testers_page, profile_sections, tester_tries, tester_read,
    persona_read, _clean_tester, add_tester, edit_tester, remove_tester, set_tester_team, DRAFT, draft_tester,
)
from .tester_prompt import (  # noqa: F401
    BRIEF, NEWCOMER, NEW_BRIEF, BLIND, BLIND_GUIDANCE, GUIDANCE, ENDING_NOW, system_for,
)
from .tester_teams import (  # noqa: F401
    _team_key, _team, is_team_name, team_members, team_dict, team, teams, team_line, _testers_named, team_create,
    team_rename, team_add, team_remove, team_delete, set_team_paused, team_keys,
)
from .tries import _Read, _Few, _Standings, trial_dict, TRIES_PAGE, listing, one, shot_path, counts  # noqa: F401
from .try_removal import delete_try, void_try, count_again, delete_run  # noqa: F401

__all__ = ["DEVICES", "DEVICE_NAMES", "DEVICE_SIZES", "device_of", "outside_url", "page_of", "BRIEF", "DEFAULT_PERSONA", "GUIDANCE", "HOW_BAD", "MATCH_USE", "NotFound", "Paused", "Refused", "SKIPPED",
           "STAGE", "PAUSED_STAGE", "USE", "build_paused", "paused_all", "pause_state", "set_paused", "is_paused",
           "broken", "close_stalled", "tell_shipped", "counts", "persona_read", "record", "reopen", "sighting", "default_persona", "finish", "listing", "one", "owner_said",
           "persona", "personas", "problem", "problems", "run_by_hand", "screen_key", "set_default_persona",
           "stage_section", "start", "step", "testers", "tester_read", "add_tester", "edit_tester", "remove_tester",
           "draft_tester", "jobs", "job", "edit_job", "delete_try", "delete_run", "journey_number", "void_try", "count_again", "where_it_went", "requests", "merge_duplicates", "job_whole", "KINDS", "request_title", "set_verdict", "say", "feedback_text", "VERDICTS", "MODES",
           "fix_chosen", "chosen", "teams", "team", "team_dict", "team_line", "set_team_paused", "is_team_name", "is_tester_name", "team_members", "team_keys", "team_create",
           "team_rename", "team_add", "team_remove", "team_delete", "set_tester_team"]
