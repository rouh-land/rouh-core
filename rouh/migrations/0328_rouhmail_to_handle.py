from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("rouh", "0327_rouhmail_plan"),
    ]

    operations = [
        migrations.AddField(
            model_name="rouhmailmessage",
            name="to_handle",
            field=models.BooleanField(db_default=False, default=False),
        ),
    ]
