"""Trials: numbers are taken from a counter that only goes up, so a try, a journey, a job or a problem never gets
a number that was given before, even after the one that had it was taken out (Petar, 2 December 2026). A person's
counter starts, the first time it is used, from the highest number they have now."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0297_trial_outside_screens'),
    ]

    operations = [
        migrations.CreateModel(
            name='TrialCounter',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('kind', models.TextField()),
                ('last', models.IntegerField(default=0)),
            ],
            options={'db_table': 'trial_counters'},
        ),
        migrations.AddConstraint(
            model_name='trialcounter',
            constraint=models.UniqueConstraint(fields=('org_id', 'user_id', 'kind'), name='trial_counter_one'),
        ),
    ]
