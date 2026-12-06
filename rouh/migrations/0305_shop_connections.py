"""Sign in with Shop (`rouh/shop_mcp.py`, `rouh/models/shop.py`).

Petar, 6 December 2026: buying through Shopify inside Rouh with Shop MCP. One new table: each
person's own Shop account, its tokens sealed. Nothing existing changes.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0304_phone_calls'),
    ]

    operations = [
        migrations.CreateModel(
            name='ShopConnection',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('org_id', models.TextField()),
                ('user_id', models.TextField()),
                ('access_sealed', models.TextField(blank=True, default='')),
                ('access_expires_at', models.FloatField(default=0)),
                ('refresh_sealed', models.TextField(blank=True, default='')),
                ('scopes', models.TextField(blank=True, default='')),
                ('account_name', models.TextField(blank=True, default='')),
                ('account_email', models.TextField(blank=True, default='')),
                ('connected_at', models.FloatField(default=0)),
                ('refreshed_at', models.FloatField(default=0)),
                ('reached_at', models.FloatField(default=0)),
                ('lapsed_at', models.FloatField(default=0)),
                ('lapsed_said', models.TextField(blank=True, default='')),
                ('made_at', models.FloatField(default=0)),
                ('updated_at', models.FloatField(default=0)),
            ],
            options={
                'db_table': 'shop_connections',
                'constraints': [models.UniqueConstraint(fields=('org_id', 'user_id'), name='shop_connections_one')],
            },
        ),
    ]
