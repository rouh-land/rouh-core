"""Trials: one request is one job. Put back together the jobs and journeys that tries started side by side made
twice before `trials._one_at_a_time` held them apart (Petar, 2 December 2026: Jobs 23 and 24, "rouh.land homepage:
Hades and Helia review", one request made into two jobs 3 ms apart, as Jobs 13 and 14 were on 23 November).

Data only, for every person: each duplicate's journeys and attempts move to the first of its kind, with every finding
and verdict, and only the emptied duplicate job or journey goes (its title, words and goal are the first's own).
Going back leaves them together: nothing of theirs is lost to put back.
"""
from types import SimpleNamespace

from django.db import migrations


def merge(apps, schema_editor):
    from rouh import trials

    M = SimpleNamespace(Trial=apps.get_model("rouh", "Trial"), TrialJob=apps.get_model("rouh", "TrialJob"),
                        TrialRequest=apps.get_model("rouh", "TrialRequest"))
    people = set(M.TrialRequest.objects.values_list("org_id", "user_id").distinct())
    for org_id, user_id in sorted(people):
        got = trials.merge_duplicates(trials._Whose(org_id, user_id), models=M)
        if got["jobs"] or got["journeys"]:
            print(f"\n  trials of {user_id}: jobs merged {got['jobs']}, journeys merged {got['journeys']}")


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0294_trial_step_model'),
    ]

    operations = [
        migrations.RunPython(merge, migrations.RunPython.noop),
    ]
