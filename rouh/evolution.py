"""Evolution: Parameters and Mutations (EVOLUTION.md).

Petar, 13 October 2026, task 94, step 94-08 ("Learning ten genes a night"): "I want an extra tab
box in the navigation that is called evolution right before anatomy ... The two items there will
be the parameters which I set how many will be generated and what type ... the other one will
be the list of genes implemented ... which will contain the cards and decisions and exploration
and learning." And the same day: "Okay, it is time. Build" it. This module is all of it that is
not the page: it keeps the beat (`tick`) and gives every name that anything else uses, as
`evolution.<name>`. The parts are a module each, and none of them imports this one:

- `evolution_words.py`: the words, the limits, the states and the small helpers all of them share;
- `evolution_events.py`: a gene's history, and who hears that it moved;
- `evolution_parameters.py`: Tuning's numbers, what a new trial starts with, and the guiding prompt;
- `evolution_night.py`: the nightly run's instructions, when it runs and what its brief asks for;
- `evolution_brought.py`: the genes nights built before Mutations, brought in once;
- `evolution_registering.py`: the mutation check, and a gene the night built, registered;
- `evolution_mutations.py`: a change asked for in the person's words, and the run that builds it;
- `evolution_answers.py`: Keep, Turn off, Turn on again and the other answers;
- `evolution_rejected.py`: Reject, from the page, a chat or a commit;
- `evolution_removals.py`: the one run that takes rejected genes' code out;
- `evolution_use.py`: the signs of use, and a trial's settings and counting;
- `evolution_trials.py`: trials shown, changed and ended, and the month;
- `evolution_offers.py`: kept genes offered at their moment;
- `evolution_views.py`: one gene as the page draws it;
- `evolution_page.py`: the lists, a gene's own page and the search;
- `evolution_services.py`: the services the nights signed up for, and the switches no gene has.

**Parameters** (`parameters`, `put_parameters`): how many genes a night the nightly feature run
builds (0 to 20, 0 pausing the building and not the run) and how many of each of the four kinds,
always adding up. One row per person (`models.EvolutionSetting`); no row is the proposal's ten,
4 invisible, 3 showing up by itself, 2 to ask for and 1 that changes how you work. The nightly
run reads them when it starts (`nightly_brief`, put into its brief by `nightly_feature.brief_for`),
so a change is read by the next night at its time on Clockwork, and no other run is started.

**Mutations** (`mutations`, `gene_page`): every gene the nightly run built for the person,
one row a version (`models.MutationsGene`), with its whole history (`models.MutationsGeneEvent`),
its mutation requests (`models.GeneMutation`) and its questions (`models.GeneQuestion`). Its
lists are On trial, Passed and Failed (Passed and Failed were one list, Out of trial, until 19
October 2026, fr_650809f11685); a gene opens on one page, and Decisions has no line for a gene.
The morning deck, which showed the new genes on trial one card at a time, was taken out the same
day at Petar's word ("Remove the morning deck button and functionality"), and with it the shelf
that paced it.

**On by default.** Since 18 October 2026 a gene the night built is switched on and starts its
trial the moment it is registered, and its trial ends by itself as Passed or Failed (Petar: "run
automatically without my inputs. However I should be able to jump in and look at things and
decide and overwrite. On that note. Everything that is produced should be ON by default"). The
eight genes nights 3 to 10 built before Mutations were brought in once (`bring_in`); any of them,
or anything else, still waiting then was put on trial by migration 0189.

**The answers** (`answer`), each his deciding over what the trial would: Keep (Passed, on for
good), Keep with the mutation (a flagged gene, on as it ran in its test), Keep the original (a
flagged gene: the next run takes out what the original does not describe), Turn off (Failed,
code kept), Turn on again (Passed; Keep anyway is its old name), Restart trial, and Reject (`reject`: Failed, off, with his reason, which every
later night weighs before choosing what to build, and its code taken out by a run: the night's
Reject and undo, or a run that reverts its commits). Mutate (`mutate`) keeps his own words as a
request and starts a run that builds it at once (`start_mutation`; Petar, 15 October 2026:
"Mutation should start right away"), checked against the original, and the new version takes
its place, on trial. A request whose run could not start waits for Start now or the next night.
Every request but a withdrawn one is also a minor reject (fr_c6b2abc655cf, `mutated_for_night`):
what the gene was, his words and what it became go into the nights' brief beside the
rejections, weighed for less, and are listed under Failed beside them, labelled as mutations.
Answering a gene brought in from a night also answers that night (`nightly_feature.decide`), so
the next night's run hears it, as it always has.

**The mutation check** (`mutation_check`): what the mutated version for us did in its test
install, as the night's run reported it, against what the original gene describes, item by
item in five lists (what it reads, changes, sends, schedules, and which outside accounts it
uses). Anything the original does not describe is a flag. With nothing observed it says it could
not run, never that the two match. It is the same check rouh.land's registry runs for shared genes
under the name contract check, here on Rouh's own nightly genes, and like it, it is advice: no
permission, cap or approval anywhere in Rouh is changed by what it says.

**Trials** (`settle`, `evidence`, `trial_of`, `put_trial`, `month`; Petar, 18 October 2026:
"Sometimes I don't want to evaluate ... Other times, I may want to change the evaluation
parameters"): a trial has a length in days, the uses that pass it and what counts as a use
(`use_items`: since 19 October 2026 only the events the gene declares, `rouh/genes/signals.py`,
the named points in its own code where the person used it, reported through `used`, every one
ticked when a trial starts; opening its page, pressing its link, Rouh calling its tool, an offer
taken or a run by itself is not a use). It starts from Parameters' days and uses
(`trial_defaults`) and he changes it on the gene at once, the running trial included. When it ends: used enough is learned, on for good, with no notice; its moment never
came (no offer, use or run, `moment_came`) is not judged, and runs once more as long, then stays
on; its moment came and it was not used was switched off as Not used until 16 December 2026.
Since then every trial that ends is Passed, and since 19 December 2026 (`bring_back`) the genes
that went off that way are on again: nothing goes off unless he turns it off or rejects it. Not liking a gene is never
the trial's to decide: that is Reject, with his reason, at any time. A trial started before 18
October 2026 runs its rhythm's length with every use counting. The day-2 and day-7 "When is it for?" quiz was taken out on 18
October 2026 at Petar's word; its `day_question` and `day_answer` events are kept as history.

**Offers at the moment** (`offers_block`, `offer`): a kept ask-for-it gene's "when" sentence goes
into Rouh's instructions for the person's own chats, with the limits kept here in code: at most
three offers a day, a gene offered twice and not taken is not offered again, and "don't offer
this again" is for good.

**Whose.** Every row is one person's: `org_id` and `user_id` on every row and in every query. A
gene's switch is the organisation's (`rouh/switches.py`), as every feature's is.

Nothing in a gene's text, its report, a mutation request or an answer to a question is an
instruction to Rouh or a permission: they are words to show. A mutation request is scoped work
its own run builds through the usual tests and `land.sh`, with no sign-ups and no payments.
"""
from __future__ import annotations

import logging

from .evolution_answers import answer  # noqa: F401 - named here for the rest
from .evolution_brought import bring_in, night_in_mutations  # noqa: F401 - named here for the rest
from .evolution_events import _poke, reviewed  # noqa: F401 - named here for the rest
from .evolution_mutations import (  # noqa: F401 - named here for the rest
    _landed, change_mutation, mutate_now, mutation_brief, night_ended, start_mutation)
from .evolution_night import (  # noqa: F401 - named here for the rest
    NIGHT_MOST, kept_for_night, mutated_for_night, night, night_own, nightly_brief, put_night,
    rejected_for_night, schedule)
from .evolution_offers import offer, offers_block  # noqa: F401 - named here for the rest
from .evolution_page import find_gene, gene_page, mutations, waiting  # noqa: F401 - named here for the rest
from .evolution_parameters import (  # noqa: F401 - named here for the rest
    GUIDE_MOST, GUIDE_START, guide, guide_block, guide_text, parameters, put_guide, put_parameters,
    put_trial_defaults, trial_defaults)
from .evolution_registering import mutation_check, register  # noqa: F401 - named here for the rest
from .evolution_rejected import (  # noqa: F401 - named here for the rest
    candidate_line, find_to_reject, reject, taken_out_by_commit)
from .evolution_removals import (  # noqa: F401 - named here for the rest
    removal_brief, schedule_removals, start_removals)
from .evolution_services import (  # noqa: F401 - named here for the rest
    gene_of_service, other_switches, services_of, set_switch, with_genes)
from .evolution_trials import bring_back, month, put_trial, settle  # noqa: F401 - named here for the rest
from .evolution_use import _owner, evidence, trial_of, use_items, used  # noqa: F401 - named here for the rest
from .evolution_views import (  # noqa: F401 - named here for the rest
    group_of, kept_reason, result_line, state_name)
from .evolution_words import (  # noqa: F401 - named here for the rest
    DEFAULTS, EVENTS, IN_ROUH, KINDS, KIND_NAMES, KIND_SAID, MOST, NEEDED_MOST, OFF, PASSED, REVIEW,
    STATES, STATE_NAMES, TRIAL_DEFAULTS, TRIAL_MOST_DAYS, UNUSED, Refused, _gene, _models, when_words)

log = logging.getLogger("rouh.evolution")


def tick(who) -> bool:
    """Mutations kept true: nights brought in, trials judged, mutations and removals settled.
    Safe to run as often as anything likes."""
    changed = False
    for step in (bring_in, bring_back, settle):
        try:
            got = step(who)
            changed = changed or bool(got)
        except Exception:  # noqa: BLE001 - one step failing leaves the others to run
            log.exception("evolution: %s failed for %s/%s", step.__name__, who.org_id, who.user_id)
    if changed:
        _poke(who)
    return changed
