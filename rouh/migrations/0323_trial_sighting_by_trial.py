"""A try's sightings found by an index rather than a scan of every sighting (`rouh/trials/`).

Petar, 20 December 2026: every page of the testing suite loads in under a second. A try's page, its row in a
tester's or a journey's list, and every count by try read its sightings by try, and with no index by try each
reading scanned all 48 thousand of them, about 6 ms a try: 1.2 s of the longest try's page alone.
And the problems' counts (where they stand, how bad, which page) read from a narrow index of their own rather than
the 28 MB of the problems' words. Two indexes, added: nothing is rewritten and the running code is unaffected."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0322_model_defaults_codex_fallback'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='trialsighting',
            index=models.Index(fields=['org_id', 'user_id', 'trial_id'], name='trial_sighting_trial'),
        ),
        migrations.AddIndex(
            model_name='trialproblem',
            index=models.Index(fields=['org_id', 'user_id', 'status', 'verdict', 'how_bad', 'screen'],
                               name='trial_problem_counts'),
        ),
    ]
