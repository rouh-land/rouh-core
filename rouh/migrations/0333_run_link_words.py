"""The link to a finished job's own page, renamed in the messages and notices already kept.

Petar, 25 December 2026, of "More on the run's page": "this doesn't mean anything to normal
people", and he chose "Coding details". A job known to have written code says that; any other says
"See how it was done", which is true of every job (`run_report.run_words`).

A job is known to have written code when its notice names the commit it put live, or when it
worked in a repository of code and its report says the work was kept, saved again or not saved.
"""
import re

from django.db import migrations

OLD = "[More on the run's page](/run/"
RUN = re.compile(r"\[More on the run's page\]\(/run/([^)\s]+)\)")
JOB = re.compile(r"job:([^:]+):")
NO_CODE = re.compile(r"(?:^|/)(?:workspace|assistant|scratch)/?$")
#: What Rouh itself writes in the report of a job whose code is there and not on main or not live.
UNSAVED = re.compile(r"Its work could not be saved|Its work is being saved again|It is not live yet"
                     r"|It ended with work that is not on main|It is saved on ")


def words(coded):
    return "Coding details" if coded else "See how it was done"


def rename(apps, schema_editor):
    message = apps.get_model("rouh", "TranscriptMessage")
    notice = apps.get_model("rouh", "Notice")
    run = apps.get_model("rouh", "Run")

    coded = set()
    for key in notice.objects.filter(kind="job").exclude(deployed="").values_list("key", flat=True):
        found = JOB.match(key)
        if found:
            coded.add(found.group(1))
    rows = list(message.objects.filter(notice=True, content__contains=OLD).only("id", "content"))
    ids = {found for row in rows for found in RUN.findall(row.content)}
    in_code = {r for r, where in run.objects.filter(id__in=ids).values_list("id", "workspace")
               if where and not NO_CODE.search(where)}
    for row in rows:
        if UNSAVED.search(row.content):
            coded.update(in_code.intersection(RUN.findall(row.content)))
    for row in rows:
        row.content = RUN.sub(lambda m: f"[{words(m.group(1) in coded)}](/run/{m.group(1)})", row.content)
    message.objects.bulk_update(rows, ["content"], batch_size=200)

    told = []
    for row in notice.objects.filter(kind="job").exclude(links=[]).only("id", "links"):
        ours = [one for one in row.links if isinstance(one, dict) and one.get("to") == "run"]
        for one in ours:
            one["label"] = words(str(one.get("href") or "").rsplit("/", 1)[-1] in coded)
            one["title"] = "Open what the job did, step by step, and how it ended"
        if ours:
            told.append(row)
    notice.objects.bulk_update(told, ["links"], batch_size=200)


class Migration(migrations.Migration):
    dependencies = [("rouh", "0332_chief_feedback")]
    operations = [migrations.RunPython(rename, migrations.RunPython.noop)]
