"""The owner's consent to Codex on their own ChatGPT plan answering when the Claude plan cannot (task 182).

One nullable column, added: nothing is rewritten and the running code is unaffected (it never reads it)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0321_suggested_replies'),
    ]

    operations = [
        migrations.AddField(
            model_name='modeldefaults',
            name='codex_fallback',
            field=models.BooleanField(blank=True, default=None, null=True),
        ),
    ]
