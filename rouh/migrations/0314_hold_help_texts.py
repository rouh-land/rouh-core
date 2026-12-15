"""Hold for help: the owner's own words over Rouh's, and every correction kept
(`rouh/models/holdhelp.py`). Two new tables only, so the code before it runs unchanged."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0313_control_room'),
    ]

    operations = [
        migrations.CreateModel(
            name='HoldHelpText',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('key', models.TextField()),
                ('say', models.TextField(blank=True, default='')),
                ('line', models.TextField(blank=True, default='')),
                ('updated_at', models.FloatField(default=0)),
                ('updated_by', models.TextField(blank=True, default='')),
            ],
            options={
                'db_table': 'hold_help_text',
                'constraints': [models.UniqueConstraint(fields=('org_id', 'key'), name='hold_help_text_one')],
            },
        ),
        migrations.CreateModel(
            name='HoldHelpEdit',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('key', models.TextField()),
                ('field', models.TextField(default='say')),
                ('was', models.TextField(blank=True, default='')),
                ('now', models.TextField(blank=True, default='')),
                ('rouh', models.TextField(blank=True, default='')),
                ('first', models.TextField(blank=True, default='')),
                ('how', models.TextField(default='typed')),
                ('started_at', models.FloatField(default=0)),
                ('at', models.FloatField(default=0)),
            ],
            options={
                'db_table': 'hold_help_edit',
                'indexes': [models.Index(fields=['org_id', 'at'], name='hold_help_edit_when'),
                            models.Index(fields=['org_id', 'key'], name='hold_help_edit_key')],
            },
        ),
    ]
