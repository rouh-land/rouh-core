"""A card for each purchase (`rouh/purchase_cards.py`).

Petar, 7 December 2026, task 222 ("do 1"): pay each purchase with a single-use virtual card
capped at that order's amount, so a mistake stops at that one order. Columns added only, each
with an empty default: nothing existing changes, and the code before this reads on unchanged.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0305_shop_connections'),
    ]

    operations = [
        migrations.AddField(model_name='paymentsettings', name='issuing',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='paymentsettings', name='issuing_said',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='paymentsettings', name='issuing_checked_at',
                            field=models.FloatField(default=0)),
        migrations.AddField(model_name='paymentsettings', name='issuing_currency',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='paymentsettings', name='issuing_holders',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='cardcharge', name='issued_id',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='cardcharge', name='issued_last4',
                            field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='cardcharge', name='issued_retired_at',
                            field=models.FloatField(blank=True, null=True)),
    ]
