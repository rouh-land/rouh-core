"""The one picture a dream has becomes its first version, and the one at its head (`rouh/dream_stories.py`). A migration of
its own, because PostgreSQL changes no table in the transaction that has just moved its rows."""
from django.db import migrations


def first_versions(apps, schema_editor):
    Dream, Part, Picture = (apps.get_model("rouh", n) for n in ("Dream", "DreamPart", "DreamPicture"))
    for pk in Part.objects.filter(kind="big", picture=None).values_list("dream_id", flat=True):
        d = Dream.objects.get(pk=pk)
        one = Picture.objects.create(dream=d, how="first", by="", made_at=d.drawn_at or d.saved_at)
        Part.objects.filter(dream=d, kind__in=("big", "small"), picture=None).update(picture=one)
        Dream.objects.filter(pk=pk).update(chosen=one)


def back(apps, schema_editor):
    """Only the one at the head stays with the dream: what the code before this can hold."""
    Dream, Part, Picture = (apps.get_model("rouh", n) for n in ("Dream", "DreamPart", "DreamPicture"))
    for d in Dream.objects.exclude(chosen=None):
        Part.objects.filter(picture_id=d.chosen_id, kind__in=("big", "small")).update(picture=None)
        Dream.objects.filter(pk=d.pk).update(chosen=None)
    Picture.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [("rouh", "0351_dream_pictures")]

    operations = [migrations.RunPython(first_versions, back)]
