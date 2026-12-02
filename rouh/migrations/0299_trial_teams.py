"""Trials: teams of testers (Petar, 2 December 2026: "Then I want to be able to say what I want to test by team X not
person X"). A new table and one new column with an empty default: nothing existing is changed or removed."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0298_trial_counters'),
    ]

    operations = [
        migrations.CreateModel(
            name='TrialTeam',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('key', models.TextField()),
                ('name', models.TextField()),
                ('created_at', models.FloatField()),
                ('updated_at', models.FloatField()),
            ],
            options={'db_table': 'trial_teams'},
        ),
        migrations.AddConstraint(
            model_name='trialteam',
            constraint=models.UniqueConstraint(fields=('org_id', 'user_id', 'key'), name='trial_team_key_once'),
        ),
        migrations.AddField(
            model_name='trialtester',
            name='team',
            field=models.TextField(blank=True, default=''),
        ),
    ]
