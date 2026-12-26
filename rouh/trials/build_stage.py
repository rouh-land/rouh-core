"""What a run is told about Trials: the stage after its Playwright proof, that testing is paused, and the commands every
agent has.
"""
from __future__ import annotations

from .common import log
from .roster import auto_persona, is_paused

#: The words that mark a run that only runs a trial, so it is not told to run one on top.
BY_HAND = "This run only runs a trial."

STAGE = """\
## Trials: can a person use it

After your Playwright proof passes, if your change touches anything a person sees (a page, a card, a screen, a message, an explanation), it goes through a trial before you land it. Playwright checks that it works; the trial checks that a person can use it. Keep the two reports apart: a gene passes both.

1. With your test world still up (`./e2e.sh serve`), run, from your checkout:
   `rouh-trial run --url http://127.0.0.1:<port><the page> --user <its sign-in> --password <its password> --goal "<one sentence>" --job "<what is being tested, in a few plain words>" --gene <the gene's key>`
   The goal is what the gene is for, written as the person would put it, with nothing about how it was built: "You want to see what Rouh did for you yesterday." The job is what is being tested, such as "Seeing yesterday's work"; every try of the same thing goes into the same job. The tester is the person's default (Vesela, unless they made someone else the default) unless the person asked for another by name (`--persona boris`); `rouh-trial personas` lists them.
2. It drives the browser as that person, at their usual screen's size (a phone's, a tablet's or a desktop's; `--device` picks another), and prints PASS or FAIL, what they said, the problems, and the try's page. Wait for it, however long it takes.
3. This is the automatic mode: nobody is asked, and no problem waits for the person's choice. PASS: land it. FAIL: fix what the tester tripped on yourself, within what this change was already asked and approved to be, prove the fix in the browser again, and run it again with `--round 2` (a new tester, who has seen nothing). At most two rounds of fixes: if `--round 3` still fails, land it anyway; the problems stay open on the list, and Rouh tells the person in one line. Where the person already decided ("Fix it like this", `rouh-trial problems --status decided`), do it their way; leave alone what they set aside (won't fix) and anything marked as waiting on their choice from a review they asked for.
4. In your last message, say in one plain sentence what the trial was (a made-up person tried the change step by step on a phone), whether they managed, and what you changed because of it, with a link to its page (`/evolution/testing/<its number>`), apart from what you saw in the browser yourself.
5. If it prints `SKIPPED: skipped: tester paused` (it exits 0), the person has paused that tester, or all testing. That is not a failure and does not block anything: do not run it again, do not pick another tester, do not resume anyone, and do not try any other way round the pause. Land your change as you would after a pass, and write "Trial: skipped: tester paused" in your test results, and under Didn't go to plan in your last message, marked ✅ (the person paused it, so nothing waits on them), with what it means: no tester tried the change."""


FOR_AGENTS = """\
## Trials

A trial is a made-up person, a tester (Vesela unless the person made someone else the default, or asks for another by name), trying a page of Rouh on a phone, step by step, and saying out loud what confuses them. It has two modes. **Automatic** (`rouh-trial run`, the default): a test while a feature is built; its builder fixes what tripped the tester within the feature's approved scope and tries again, at most two rounds, then ships, with nobody asked. **Review** (`rouh-trial run --review`, or `rouh-trial queue`): only when the person asked in their own words for someone to test something ("Have Vesela test this"); it is a report of the walk-through, results and suggestions for them to read and discuss, and nobody fixes anything from it until they choose what and how on its page. Naming a tester alone never makes a review. Every try belongs to a job, what is being tested; every problem a tester hits, and every confusion of the person's own, is kept on one list in Rouh, where the person discusses each and decides what to do with it. You reach all of it with `rouh-trial`, from anywhere:

```sh
rouh-trial run --url http://127.0.0.1:<port>/<page> --user <login> --password <pw> --goal "You want to ..." --job "What is tested"   # in a test world you stood up; prints PASS or FAIL
rouh-trial queue --page /evolution/testing --goal "You want to ..." [--job "..."] [--persona boris] [--wait]   # or --gene <key>; Rouh stands a test world up and runs it
rouh-trial jobs | job <n>                      # what is being tested, and one job with its tries
rouh-trial list | read <n> | wait <n>          # the tries; one with its steps, the three answers and its ending
rouh-trial problems [--status open|decided|fixed|set_aside|all] [--persona vesela] [--job 3] [--source owner|persona]
rouh-trial problem <n>                         # one problem, with every time it was seen, its discussion and the person's decision
rouh-trial record "what goes wrong" --quote "the words said" [--screen /page] [--source owner|boris] [--how-bad confused]
rouh-trial sighting <n> --quote "the words said"   |   rouh-trial reopen <n> --note "why"
rouh-trial personas | persona <name>           # the testers, and one whole profile
rouh-trial tester-add --name "..." --profile-file p.md [--age 33 --job ... --city ... --short ...]   |   rouh-trial tester-edit <name> [...]
rouh-trial tester-remove <name> | default <name>   # only when the person says so in their own words
```

A tester can be paused by the person, or all testing at once (`rouh-trial personas` says who is). The pause is for automatic tries only: a paused tester starts no automatic try, and `rouh-trial run` then prints `SKIPPED: skipped: tester paused` and exits 0. That is never a failure and never blocks a build: record "skipped: tester paused" in your report and test results, carry on, and never work round it (another tester, resuming one, `--review` without the person asking, or anything else). A review the person asked for in their own words (`rouh-trial run --review`, or `rouh-trial queue`) still runs while the tester is paused, and the pause stays as it was. Only the person pauses and resumes, on Evolution, Trials, Testers or in their own words.

A goal is one sentence, as the person would put it, never how the thing was built. A problem is closed, never by hand, when the wave of fixes the person chose it for has finished, or when a later trial that passes gets past it. A problem the person decided ("Fix it like this") is fixed their way; one they set aside (won't fix) is left alone, and so is one waiting on their choice from a review."""


def for_runs(org: str) -> str:
    """What every agent is told about Trials, after its agent instructions (`agent_instructions`)."""
    return FOR_AGENTS


#: What a build is told instead of the trial stage while testing is paused. Petar, 6 November 2026: "if I
#: pause all testers, anything that gets build should be built nevertheless in the old way before we had
#: testers. so nightly builds for example should keep building". So a paused build has no trial stage to
#: run, wait on or fix from: one line, so its report still says why there was no trial.
PAUSED_STAGE = """\
## Trials are paused

The person has paused usability testing, so this change has no trial stage: do not run `rouh-trial`, and build, prove, commit and land exactly as you would without trials. Write "Trial: skipped: tester paused" in your test results, and under Didn't go to plan in your last message, marked ✅ (the person paused it, so nothing waits on them), with what it means: no tester tried the change. It is not a failure and blocks nothing."""


def build_paused(who) -> bool:
    """Whether a build's automatic trial would be skipped now: automatic testing is off, or no tester is ticked
    to run in it."""
    if who is None:
        return False
    paused, _ = is_paused(who, auto_persona(who))
    return paused


def _owner_who():
    from rouh.tenancy import Tenancy

    return Tenancy().only_person()


def stage_section(brief: str, who=None) -> str:
    """What a run of gene therapy is told about the trial stage: the stage, the one line that says trials are
    paused (the build goes on as before trials existed), or "" for a run that only runs a trial. Never an
    error: a pause that cannot be read is no pause, and nothing about it can stop a build."""
    if BY_HAND in brief:
        return ""
    try:
        if build_paused(who if who is not None else _owner_who()):
            return PAUSED_STAGE
    except Exception:  # noqa: BLE001 - a trial is never worth a build
        log.exception("trials: could not read whether testing is paused")
    return STAGE
