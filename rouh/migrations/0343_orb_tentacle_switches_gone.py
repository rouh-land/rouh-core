"""The two switches of the orb's "living" tentacles and its own score, taken off Other switches.

Both came with the change of 30 December 2026 that ‹owner› had taken back the same day: "I loved
the old ones ... fully revert that commit." Every Rouh that opened its page while it was live wrote
them, and a switch with nothing behind it is not listed. `orb_cornfield` is older and stays as it is.
"""

from django.db import migrations


def forwards(apps, schema_editor):
    apps.get_model("rouh", "FeatureSwitch").objects.filter(
        name__in=["orb_living_tentacles", "orb_own_score"]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("rouh", "0342_search_indexes"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
