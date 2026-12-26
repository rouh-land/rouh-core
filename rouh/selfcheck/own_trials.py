"""Rouh's own checks of the testers: what a pause holds back, one request one job, and numbers never
given twice.

`own.py` lists these checks and is what runs them; nothing here registers itself.
"""
from __future__ import annotations

from . import expect


def trials_pause_holds_back_only_automatic() -> None:
    """7 November 2026: Petar paused Vesela so builds stop trying every change on her, then asked for
    her to test one page, and the review was refused because she was paused. His words: "the pause is
    for automatically running her on all various developments. That should be separate from times I
    ask you specifically". This pauses a tester, then all testing, and asks `trials.start` for both
    kinds of try each time."""
    import uuid

    from rouh import models, trials

    who = trials._Whose("selfcheck-org", f"selfcheck-{uuid.uuid4().hex[:8]}")
    mine = {"org_id": who.org_id, "user_id": who.user_id}
    goal = "You want to see what your testers found."
    try:
        tester = trials.default_persona(who)
        for everyone in (False, True):
            if everyone:
                trials.set_paused(who, tester, False)
                trials.set_paused(who, "", True)
            else:
                trials.set_paused(who, tester, True)
            how = "all testing paused" if everyone else f"{tester} paused"
            try:
                trials.start(who, persona_id=tester, goal=goal, job_name="Pause check", by="selfcheck")
                expect(False, f"{how}: an automatic try was started")
            except trials.Paused:
                pass
            t = trials.start(who, persona_id=tester, goal=goal, job_name="Pause check", by="selfcheck", mode="review")
            expect(t["mode"] == "review" and t["state"] == "running",
                   f"{how}: the review the owner asked for came back {t['mode']}, {t['state']}")
            paused, by_all = trials.is_paused(who, tester)
            expect(paused and by_all == everyone, f"{how}: starting the review changed the pause")
    finally:
        models.Trial.objects.filter(**mine).delete()
        models.TrialJob.objects.filter(**mine).delete()
        models.TrialTester.objects.filter(**mine).delete()
        models.UserSetting.objects.filter(user_id=who.user_id).delete()


def trials_one_request_one_job() -> None:
    """2 December 2026: Petar asked for "one run with each" of Hades and Helia, and got Jobs 23 and 24, the same
    request made 3 ms apart, as Jobs 13 and 14 had been on 23 November after he first asked for one job: the job was
    looked for and then made, so two tries started at once both found nothing. His words: "those need to be one job
    ... this duplication is driving me crazy". This starts one try for each of two testers on threads of their own,
    held to begin together, and then merges two duplicates made the old way."""
    import threading
    import uuid

    from django.db import connections

    from rouh import models, trials

    who = trials._Whose("selfcheck-org", f"selfcheck-{uuid.uuid4().hex[:8]}")
    mine = {"org_id": who.org_id, "user_id": who.user_id}
    goal = "You want to see what the homepage offers you."
    request = {"source": "chat", "prompt": "make one run with each", "title": "Homepage: two testers",
               "key": f"chat:selfcheck:{uuid.uuid4().hex[:16]}"}
    try:
        testers = [t["id"] for t in trials.testers(who)][:2]
        expect(len(testers) == 2, f"two testers were wanted, and there are {len(testers)}")
        rounds, made, errors = 3, [], []
        for n in range(rounds):
            gate = threading.Barrier(len(testers))
            req = {**request, "key": request["key"] + f":{n}"}

            def one(pid, req=req, gate=gate, n=n):
                try:
                    gate.wait(timeout=20)
                    made.append(trials.start(who, persona_id=pid, goal=f"{goal} ({n})", job_name=f"Homepage look {n}",
                                             by="selfcheck", mode="review", request=req))
                except Exception as exc:  # noqa: BLE001 - said below
                    errors.append(f"{type(exc).__name__}: {exc}")
                finally:
                    connections.close_all()

            threads = [threading.Thread(target=one, args=(pid,)) for pid in testers]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)
        expect(not errors, f"a try could not start: {errors[:2]}")
        jobs = list(models.TrialRequest.objects.filter(**mine))
        expect(len(jobs) == rounds, f"{rounds} requests of two testers each made {len(jobs)} jobs")
        journeys = list(models.TrialJob.objects.filter(**mine))
        expect(len(journeys) == rounds, f"{rounds} requests of one journey each made {len(journeys)} journeys")
        for j in jobs:
            whole = trials.job_whole(who, j.number)
            got = sorted(a.get("persona") for jr in whole["journeys"] for a in jr.get("attempts") or [])
            expect(got == sorted(testers), f"job {j.number}'s tries were by {got}, not one by each of {testers}")

        # Duplicates made before the lock: two jobs of one key and two journeys of one name and goal.
        models.Trial.objects.filter(**mine).delete()
        models.TrialJob.objects.filter(**mine).delete()
        models.TrialRequest.objects.filter(**mine).delete()
        now = trials._now()
        reqs = [models.TrialRequest.objects.create(**mine, number=n, title="Homepage: two testers", key="chat:x:1",
                                                   source="chat", kind="manual", created_at=now + n / 1000,
                                                   updated_at=now) for n in (1, 2)]
        for n, (r, pid) in enumerate(zip(reqs, testers), start=1):
            j = models.TrialJob.objects.create(**mine, number=n, name="Homepage first look", goal=goal,
                                               request_id=r.id, created_at=now, updated_at=now)
            models.Trial.objects.create(**mine, number=n, persona=pid, goal=goal, job_id=j.id, mode="review",
                                        state="failed", created_at=now)
        got = trials.merge_duplicates(who)
        expect(got == {"jobs": [[1, [2]]], "journeys": [[1, [2]]]}, f"the merge said {got}")
        expect(models.TrialRequest.objects.filter(**mine).count() == 1, "the duplicate job is still there")
        expect(models.TrialJob.objects.filter(**mine).count() == 1, "the duplicate journey is still there")
        kept = models.TrialJob.objects.get(**mine)
        expect(sorted(models.Trial.objects.filter(**mine, job_id=kept.id).values_list("persona", flat=True))
               == sorted(testers), "a try was lost in the merge")
        expect(trials.merge_duplicates(who) == {"jobs": [], "journeys": []}, "a second merge found more to merge")
    finally:
        models.Trial.objects.filter(**mine).delete()
        models.TrialJob.objects.filter(**mine).delete()
        models.TrialRequest.objects.filter(**mine).delete()
        models.TrialTester.objects.filter(**mine).delete()
        models.UserSetting.objects.filter(user_id=who.user_id).delete()


def trials_numbers_never_reused() -> None:
    """2 December 2026: Helia's try 479 was taken out and her new try was given 479 again, because the next number
    was the highest left plus one, and a browser that had kept the old 479's pictures showed them on the new one.
    Petar: "make sure you never reuse an old number/old run for new one". This starts a run with a picture and a
    problem, takes it out, checks nothing of it is left, then starts another and checks its numbers are new."""
    import time as _time
    import uuid

    from rouh import models, trials

    who = trials._Whose("selfcheck-org", f"selfcheck-{uuid.uuid4().hex[:8]}")
    mine = {"org_id": who.org_id, "user_id": who.user_id}
    goal = "You want to see what the homepage offers you."
    folders = []
    try:
        tester = [t["id"] for t in trials.testers(who)][0]
        kept = trials.start(who, persona_id=tester, goal=goal + " (kept)", job_name="Kept journey", by="selfcheck",
                            mode="review")
        first = trials.start(who, persona_id=tester, goal=goal, job_name="Numbers check", by="selfcheck", mode="review")
        t = models.Trial.objects.get(**mine, number=first["number"])
        folder = trials.shots_dir(who, t.id)
        folders.append(folder)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "1.jpg").write_bytes(b"\xff\xd8 a picture")
        models.TrialStep.objects.create(**mine, trial_id=t.id, n=1, at=_time.time(), url="https://rouh.land/",
                                        screen=trials.screen_key("https://rouh.land/"), title="Home", shot="1.jpg")
        p = trials._new_problem(who, what="Says nothing of the price", screen="rouh.land/", screen_name="Home",
                                how_bad="confused", source="persona", personas=[tester])
        models.TrialSighting.objects.create(**mine, problem_id=p.id, trial_id=t.id, step=1, quote="what does it cost?",
                                            how_bad="confused", persona=tester, at=_time.time())
        models.Trial.objects.filter(id=t.id).update(state="failed")
        old_try, old_journey, old_problem = t.number, first["job"], p.number
        expect(old_try == kept["number"] + 1, f"the newest run was {old_try} after {kept['number']}")

        # A problem the run got past, seen by the kept run, is open again once the run is gone.
        kt = models.Trial.objects.get(**mine, number=kept["number"])
        q = trials._new_problem(who, what="Kept problem", screen="/", screen_name="Home", how_bad="minor",
                                source="persona", personas=[tester])
        models.TrialSighting.objects.create(**mine, problem_id=q.id, trial_id=kt.id, step=1, quote="hm",
                                            how_bad="minor", persona=tester, at=_time.time())
        models.TrialProblem.objects.filter(id=q.id).update(status="closed", closed_at=_time.time(), closed_by=t.id)

        gone = trials.delete_try(who, old_try)
        # Petar, 2 December 2026: deleting a journey's last run keeps the journey, with no run in it.
        expect(gone["journey"] == old_journey, f"it named journey {gone['journey']}, not its own {old_journey}")
        expect(models.TrialJob.objects.filter(**mine, number=old_journey).exists(),
               f"its journey {old_journey} went with its last run")
        expect(models.TrialProblem.objects.get(id=q.id).status == "open",
               "a problem the run had closed by getting past it is still closed")
        expect(not models.Trial.objects.filter(id=t.id).exists(), "the run's record is still there")
        expect(not models.TrialStep.objects.filter(trial_id=t.id).exists(), "the run's steps are still there")
        expect(not models.TrialSighting.objects.filter(trial_id=t.id).exists(), "the run's sightings are still there")
        expect(not models.TrialProblem.objects.filter(id=p.id).exists(), "the problem only it found is still there")
        expect(not folder.exists(), f"its pictures are still in {folder}")

        again = trials.start(who, persona_id=tester, goal=goal, job_name="Numbers check", by="selfcheck", mode="review")
        expect(again["number"] > old_try, f"the next run was given {again['number']}, after {old_try} was taken out")
        expect(again["job"] == old_journey, f"the next run of the kept journey went to {again['job']}, not {old_journey}")
        t2 = models.Trial.objects.get(**mine, number=again["number"])
        expect(t2.id != t.id, "the new run took the old run's record")
        folder2 = trials.shots_dir(who, t2.id)
        folders.append(folder2)
        expect(not folder2.exists() or not any(folder2.iterdir()), f"the new run has files it did not make in {folder2}")
        expect(trials.shot_path(who, again["number"], 1) is None, "the new run shows a picture of step 1 it never took")
        p2 = trials._new_problem(who, what="Another", screen="/", screen_name="Home", how_bad="minor", source="owner",
                                 personas=[])
        expect(p2.number > old_problem, f"the next problem was given {p2.number}, after {old_problem} went")
    finally:
        import shutil

        for f in folders:
            shutil.rmtree(f, ignore_errors=True)
        for name in ("Trial", "TrialStep", "TrialSighting", "TrialProblem", "TrialProblemNumber", "TrialJob",
                     "TrialRequest", "TrialTester", "TrialCounter"):
            getattr(models, name).objects.filter(**mine).delete()
        models.UserSetting.objects.filter(user_id=who.user_id).delete()
