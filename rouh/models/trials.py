"""Trials' tables (`rouh/trials/`): a made-up person tries a change the way a real one would, and
every moment they trip on is kept on one list of problems.

Petar, 4 November 2026: "Rouh is bad at human usability." Every row carries `org_id` and `user_id`,
and every query names both.
"""
from django.db import models


class Trial(models.Model):
    """One try: one persona, one goal, one fresh tester, from the first screen to the ending."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its number in this person's list of trials, shown as "Trial <number>".
    number = models.IntegerField()
    #: The persona's file name in `rouh/trials/personas/`, such as "vesela".
    persona = models.TextField()
    #: What the persona is trying to do, in one sentence in their own words.
    goal = models.TextField()
    #: What was tried, in a few plain words, such as "the Trials page".
    subject = models.TextField(blank=True, default="")
    #: The gene the change belongs to, when it is one gene's, and the address it began at.
    gene = models.TextField(blank=True, default="")
    page = models.TextField(blank=True, default="")
    #: 1 for the first try, 2 and 3 for the tries after a round of fixes.
    round = models.IntegerField(default=1)
    #: The first try of the same goal, when this one is a try after fixes.
    first_id = models.BigIntegerField(null=True, blank=True)
    #: queued (a run is on its way to it), running, passed, failed or broken (it could not finish).
    state = models.TextField(default="queued")
    #: yes, partly or no, at the end.
    managed = models.TextField(blank=True, default="")
    #: In the persona's own words: where they nearly gave up, and how it went.
    nearly_gave_up = models.TextField(blank=True, default="")
    ending = models.TextField(blank=True, default="")
    steps = models.IntegerField(default=0)
    seconds = models.FloatField(default=0)
    #: How many problems it found, and the reason it is broken when it is.
    problems = models.IntegerField(default=0)
    why = models.TextField(blank=True, default="")
    #: Who started it (a run, a job, the person) and the run doing it.
    by = models.TextField(blank=True, default="")
    run_id = models.TextField(blank=True, default="")
    #: The model that was the tester, as it answered.
    model = models.TextField(blank=True, default="")
    #: The screens it visited, by their address with numbers taken out (`trials.screen_key`).
    screens = models.JSONField(default=list, blank=True)
    #: The job it is a try of (`TrialJob.id`): what was being tested, which every try of it shares.
    job_id = models.BigIntegerField(null=True, blank=True)
    #: auto: a test while a feature is built, fixed by its builder and tried again, at most two rounds, then
    #: shipped, with nobody asked. review: one the owner asked for in their own words ("Have Vesela test
    #: this"): a report to read and discuss, and nothing is fixed until the owner chooses what.
    mode = models.TextField(default="auto")
    #: The screen it was tried on: phone (a phone's size, by touch) or desk (a desktop's, by mouse). Petar,
    #: 2 December 2026: one review by two testers, one on a phone and one on a desktop.
    device = models.TextField(default="phone")
    #: Not counted (Petar, 8 December 2026): a try that went into the wrong journey, or was started by mistake, is
    #: kept but left out of its journey's counts and result, with why and who said so. Empty: it counts.
    void_at = models.FloatField(null=True, blank=True)
    void_why = models.TextField(blank=True, default="")
    void_by = models.TextField(blank=True, default="")
    #: Its run was started for this try alone (`run_by_hand`), so Delete may stop that run; a job's own run,
    #: which tries several things, is never stopped by deleting one of them.
    run_alone = models.BooleanField(default=False)
    created_at = models.FloatField()
    started_at = models.FloatField(null=True, blank=True)
    ended_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "trials"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"], name="trial_number_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "created_at"], name="trial_whose_when")]


class TrialStep(models.Model):
    """One step of one trial: what the persona saw, thought and did, with the screen as it was."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    trial_id = models.BigIntegerField()
    n = models.IntegerField()
    at = models.FloatField()
    #: The address it was on, the screen's key, and its title as the browser showed it.
    url = models.TextField(blank=True, default="")
    screen = models.TextField(blank=True, default="")
    title = models.TextField(blank=True, default="")
    #: The screenshot's file name in the trial's folder, "" when none was kept.
    shot = models.TextField(blank=True, default="")
    see = models.TextField(blank=True, default="")
    think = models.TextField(blank=True, default="")
    #: What they did, in their words ("I press Run trial"), and as the browser did it.
    does = models.TextField(blank=True, default="")
    action = models.JSONField(default=dict, blank=True)
    #: On a screen new to them, the three answers: {"what", "how", "then", "clear": [bool, bool, bool]}.
    answers = models.JSONField(default=dict, blank=True)
    #: The problems they named at this step: [{"what", "said", "how_bad"}], put on the list at the end.
    found = models.JSONField(default=list, blank=True)
    #: A short name for what the tester was doing at this step, such as "Looking for the memory link":
    #: said by the tester as it steps, or written once afterwards for a try from before (`name_steps`).
    name = models.TextField(blank=True, default="")
    #: The model that answered this step, and each that refused it on the way (stop_reason "refusal"),
    #: in order: a refused answer is asked again once, then of the next provider on the use's list.
    model = models.TextField(blank=True, default="")
    refused = models.JSONField(default=list, blank=True)
    #: For each refusal on the way, what the model had written before its safeguards stopped it and why:
    #: [{"model", "category", "explanation", "request_id", "safety_stops", "said", "written": [text, ...]}]
    #: (`one/claude_ask.py`; Petar, 2 December 2026, task 212: "find out why opus refuses").
    refusals = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "trial_steps"
        constraints = [models.UniqueConstraint(fields=["trial_id", "n"], name="trial_step_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "trial_id"], name="trial_step_whose")]


class TrialProblem(models.Model):
    """One confusing or bad moment, seen once or many times, open until a trial gets past it."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its number in this person's list, shown as "Problem <number>".
    number = models.IntegerField()
    #: The screen's key (`trials.screen_key`) and its name as a person would say it.
    screen = models.TextField(blank=True, default="")
    screen_name = models.TextField(blank=True, default="")
    #: What goes wrong, in one plain line.
    what = models.TextField()
    #: blocked, confused, annoyed or minor: the worst any sighting of it was.
    how_bad = models.TextField(default="minor")
    #: "persona" when a trial found it, "owner" when the owner said it.
    source = models.TextField(default="persona")
    #: The personas who tripped on it (["vesela"]), and the gene it came from first.
    personas = models.JSONField(default=list, blank=True)
    gene = models.TextField(blank=True, default="")
    #: How many times it was seen.
    count = models.IntegerField(default=1)
    #: What the tester expected to happen, what happened instead, and a suggested fix, in plain words.
    expected = models.TextField(blank=True, default="")
    actual = models.TextField(blank=True, default="")
    fix = models.TextField(blank=True, default="")
    #: open or closed (fixed: the wave of fixes that worked on it finished, or a passing trial got past it).
    status = models.TextField(default="open")
    #: What the owner made of it, from its discussion: "" (not looked at), wont_fix (with `reason`),
    #: decided (with `decision`, "fix it like this", which the builder of the next round reads), or sent
    #: (to Gene therapy as feedback, `feedback_id`). Kept apart from `status`, which only a trial changes.
    verdict = models.TextField(blank=True, default="")
    decision = models.TextField(blank=True, default="")
    # Why it won't be fixed, as the owner wrote it with Won't fix (22 November 2026); "" for any other choice.
    reason = models.TextField(blank=True, default="")
    verdict_at = models.FloatField(null=True, blank=True)
    #: The verdict before 23 November 2026's change, when it was one that is no longer offered (not_a_problem,
    #: now wont_fix with the reason "Not a problem"), so migration 0276 can be undone; "" otherwise.
    verdict_was = models.TextField(blank=True, default="")
    feedback_id = models.TextField(blank=True, default="")
    closed_at = models.FloatField(null=True, blank=True)
    #: The trial that got past it, or "" when it was closed by hand, with the words why.
    closed_by = models.BigIntegerField(null=True, blank=True)
    closed_note = models.TextField(blank=True, default="")
    #: The wave of fixes (`TrialWave.id`) that fixed it, when a wave did: a problem counts as fixed as soon as its
    #: wave has finished, with no re-test (Petar, 22 November 2026).
    closed_wave = models.BigIntegerField(null=True, blank=True)
    first_at = models.FloatField()
    last_at = models.FloatField()

    class Meta:
        db_table = "trial_problems"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"], name="trial_problem_number_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "status"], name="trial_problem_whose_status"),
                   # Every count the testing pages show (where they stand, how bad, which page), read from this
                   # narrow index rather than the 28 MB of the problems' words (20 December 2026).
                   models.Index(fields=["org_id", "user_id", "status", "verdict", "how_bad", "screen"],
                                name="trial_problem_counts")]


class TrialSighting(models.Model):
    """One time one problem was seen: the words said then, and the screenshot, in the trial it was in."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    problem_id = models.BigIntegerField()
    #: The trial and its step, or null for the owner's own words in a chat.
    trial_id = models.BigIntegerField(null=True, blank=True)
    step = models.IntegerField(null=True, blank=True)
    #: The words, exactly as said, and how bad this one was.
    quote = models.TextField()
    how_bad = models.TextField(default="minor")
    source = models.TextField(default="persona")
    persona = models.TextField(blank=True, default="")
    #: The chat the owner said it in, when they did.
    chat = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "trial_sightings"
        indexes = [models.Index(fields=["org_id", "user_id", "problem_id"], name="trial_sighting_problem"),
                   # A try's own sightings, which its page, its row in every list and every count by try read
                   # (20 December 2026: without it each such reading scanned all 48 thousand, about 6 ms a try).
                   models.Index(fields=["org_id", "user_id", "trial_id"], name="trial_sighting_trial")]


class TrialTester(models.Model):
    """One made-up person who tries things: their whole profile, as they are told it before every try.

    Petar, 4 November 2026: "I need to be able to see and manage the people testing the software."
    Archived, never deleted, so an old try still says who did it."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Short and lower case, such as "vesela": how a tool, `rouh-trial --persona` and a try name them.
    key = models.TextField()
    name = models.TextField()
    age = models.IntegerField(null=True, blank=True)
    job = models.TextField(blank=True, default="")
    city = models.TextField(blank=True, default="")
    #: One line on who they are.
    short = models.TextField(blank=True, default="")
    #: phone or desk: what they mostly use.
    device = models.TextField(default="phone")
    #: her, him or them.
    them = models.TextField(default="them")
    #: Everything written about them, in Markdown, in the second person ("You are ..."), with a heading a
    #: section: exactly what the tester is told.
    profile = models.TextField(blank=True, default="")
    #: seed (one of the two every Rouh starts with), owner, or rouh (written by Rouh from a sentence).
    made_by = models.TextField(blank=True, default="owner")
    #: The key of the team they are on (`TrialTeam.key`), or "" for none. One team each, so it is always clear who
    #: is who (Petar, 2 December 2026: "I want to have separate people for separate jobs").
    team = models.TextField(blank=True, default="")
    #: When the owner paused them, or null: a paused tester starts no new try of any kind, and stays on the
    #: list and as the one who tries every change (Petar, 5 November 2026).
    paused_at = models.FloatField(null=True, blank=True)
    #: How many tries were skipped because they (or everyone) were paused, and the last time one was.
    skipped = models.IntegerField(default=0)
    skipped_at = models.FloatField(null=True, blank=True)
    archived_at = models.FloatField(null=True, blank=True)
    created_at = models.FloatField()
    updated_at = models.FloatField()

    class Meta:
        db_table = "trial_testers"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "key"], name="trial_tester_key_once")]


class TrialRequest(models.Model):
    """A job: one request the person gave, such as "test our guide with 10 journeys" (Petar, 22 November 2026:
    "JOB -> JOURNEYS (tries) -> ATTEMPTS (runs)"). It holds the words they started it with, and its journeys
    (`TrialJob`, each one goal a tester is asked to reach) point at it; each journey's attempts are its `Trial` rows.
    Called a job on every screen; `TrialJob` keeps its old name in the code and is a journey on the screen."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its number in this person's list, shown as "Job <number>".
    number = models.IntegerField()
    #: What it is called, in a few words, such as "Guide: 10 journeys".
    title = models.TextField()
    #: The person's own words that started it, as they wrote or said them: the start form's text, or what they
    #: said in the chat that asked for it. Empty when they are not known (a build's own test, or older data).
    prompt = models.TextField(blank=True, default="")
    #: chat (asked for in a conversation), form (the start form), run (a build's own test) or migrated.
    source = models.TextField(blank=True, default="")
    #: What ties the journeys of one request together while it is being started: the chat and its words, or the run.
    key = models.TextField(blank=True, default="")
    #: manual (the person started it: the start form, or asked for in a chat) or automatic (Rouh started it: the
    #: switch for automatic testing, a build's own tests after a change). Petar, 22 November 2026.
    kind = models.TextField(blank=True, default="automatic")
    created_at = models.FloatField()
    updated_at = models.FloatField()

    class Meta:
        db_table = "trial_requests"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"], name="trial_request_number_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "key"], name="trial_request_key")]


class TrialJob(models.Model):
    """A journey: one goal a tester is asked to reach on a screen or feature, tried again and again (its attempts are
    `Trial` rows). Belongs to the job that asked for it (`request_id`, a `TrialRequest`). Called a job until
    22 November 2026, which is why the code still names it so."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Its number in this person's list, shown as "Job <number>".
    number = models.IntegerField()
    #: What it is called, such as "Sign up and sign in for the first time".
    name = models.TextField()
    #: What the tester is asked to do, in one sentence as they would put it.
    goal = models.TextField(blank=True, default="")
    #: What it covers, in a line or two.
    covers = models.TextField(blank=True, default="")
    #: The address it begins at, and the gene it belongs to when it is one gene's.
    page = models.TextField(blank=True, default="")
    gene = models.TextField(blank=True, default="")
    #: The job it belongs to (`TrialRequest`), null only before 22 November 2026's migration placed it.
    request_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.FloatField()
    updated_at = models.FloatField()

    class Meta:
        db_table = "trial_jobs"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "number"], name="trial_job_number_once")]


class TrialNote(models.Model):
    """One message in a problem's discussion: the owner's words, or Rouh's answer, or a decision made."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    problem_id = models.BigIntegerField()
    #: owner or rouh.
    who = models.TextField()
    #: said (words in the thread) or verdict (a decision, said in a line).
    kind = models.TextField(default="said")
    text = models.TextField()
    model = models.TextField(blank=True, default="")
    at = models.FloatField()

    class Meta:
        db_table = "trial_notes"
        indexes = [models.Index(fields=["org_id", "user_id", "problem_id"], name="trial_note_problem")]


class TrialWave(models.Model):
    """One wave of fixes from one try: the problems the owner ticked, fixed together by one run.

    Petar, 22 November 2026: "a clearly visible button ... runs all of the chosen fixes at once as one
    batch. One such batch is a wave of fixes. Record each wave." A wave is the run Fix the ones I chose
    starts, written down: which problems, how each was to be fixed, and how the run ended."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    trial_id = models.BigIntegerField()
    #: Its number among this try's waves, shown as "Wave <number>".
    number = models.IntegerField()
    #: The problems in it by their numbers, and how each was to be fixed then: {"<number>": "decision"}.
    problems = models.JSONField(default=list, blank=True)
    decisions = models.JSONField(default=dict, blank=True)
    #: running, done or failed.
    state = models.TextField(default="running")
    #: The run doing it, and what it said it changed (or why it failed) once it ended.
    run_id = models.TextField(blank=True, default="")
    said = models.TextField(blank=True, default="")
    started_at = models.FloatField()
    ended_at = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "trial_waves"
        constraints = [models.UniqueConstraint(fields=["trial_id", "number"], name="trial_wave_number_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "trial_id"], name="trial_wave_whose")]


class TrialProblemNumber(models.Model):
    """A problem's number within one try: 1, 2, 3 ... in the order of the steps it was met at, then the order it
    was found (Petar, 22 November 2026: "number problems within their own trial"). Given once and kept, so it
    never changes when problems are added or taken away; a problem met in two tries has a number in each."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    trial_id = models.BigIntegerField()
    problem_id = models.BigIntegerField()
    n = models.IntegerField()

    class Meta:
        db_table = "trial_problem_numbers"
        constraints = [models.UniqueConstraint(fields=["trial_id", "problem_id"], name="trial_problem_number_one"),
                       models.UniqueConstraint(fields=["trial_id", "n"], name="trial_problem_number_n_once")]
        indexes = [models.Index(fields=["org_id", "user_id", "problem_id"], name="trial_problem_number_whose")]


class TrialCounter(models.Model):
    """The last number given out of one kind (a try, a journey, a job or a problem) for one person. It only ever
    goes up, and a number is taken from it, never worked out from the rows left: Petar, 2 December 2026, after a new
    try of Helia's got the deleted 479's number and showed its pictures: "make sure you never reuse an old number".
    """

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: The model whose number it is: Trial, TrialJob, TrialRequest or TrialProblem.
    kind = models.TextField()
    last = models.IntegerField(default=0)

    class Meta:
        db_table = "trial_counters"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "kind"], name="trial_counter_one")]


class TrialTeam(models.Model):
    """A team of testers, asked for together: "have team UX test this" starts one try for each member, in one job.

    Petar, 2 December 2026: "can we setup teams in the testing feature. I want to have separate people for separate
    jobs and it needs to be clear who is who ... Then I want to be able to say what I want to test by team X not
    person X." A tester is on one team at most (`TrialTester.team`); a team removed leaves its testers on none."""

    id = models.BigAutoField(primary_key=True)
    org_id = models.TextField()
    user_id = models.TextField()
    #: Short and lower case, such as "ux" or "rouh-product": how a tool and an address name it.
    key = models.TextField()
    #: What it is called, as the owner said it, such as "Rouh Product".
    name = models.TextField()
    created_at = models.FloatField()
    updated_at = models.FloatField()

    class Meta:
        db_table = "trial_teams"
        constraints = [models.UniqueConstraint(fields=["org_id", "user_id", "key"], name="trial_team_key_once")]
