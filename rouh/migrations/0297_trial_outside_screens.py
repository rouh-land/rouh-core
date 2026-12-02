"""Trials: a page of a site that is not Rouh is its own screen, with its site in front (`rouh.land/`,
`rouh.land/synapse`, `github.com/rouh-land/rouh`), never Rouh's own path (Petar, 2 December 2026: Helia's try of
https://rouh.land said "(/)" at every step, and its problems were filed with those of Rouh's first screen).

Each step's address is kept as it was, so the old key is always the new one with its site taken off: the
reverse does exactly that. A problem moves to the outside screen only when every step it was seen at is on that
one outside screen; one also seen on a page of Rouh keeps the screen it has."""
import re

from django.db import migrations

LOCAL = ("127.0.0.1", "localhost", "0.0.0.0", "::1")


def _key(url: str) -> str:
    """`trials.screen_key` as it is on this day, frozen here."""
    raw = str(url or "").strip()
    host = ""
    m = re.match(r"^https?://([^/?#\s]+)", raw, flags=re.I)
    if m:
        h = m.group(1).rsplit("@", 1)[-1]
        bare = h.strip("[]") if h.startswith("[") else h.split(":")[0]
        if bare.lower() not in LOCAL:
            host = re.sub(r"^www\.", "", h.lower())
    path = re.sub(r"^[a-z]+://[^/?#]+", "", raw, flags=re.I).split("?", 1)[0].split("#", 1)[0]
    path = re.sub(r"(?<=/)(?:[A-Z]{2,5}-)?\d+(?=/|$)", "#", path or "/")
    path = path.rstrip("/") or "/"
    return host + path if host else path


#: A key this migration makes: a site, then its path, with no scheme (`file:///...` keys are older and stay).
SITED = r"^[^/:\s]+(:[0-9]+)?/"


def _bare(key: str) -> str:
    """The key without its site in front: what it was before."""
    k = str(key or "")
    if not re.match(SITED, k):
        return k
    i = k.find("/")
    return k[i:] if i >= 0 else "/"


def forward(apps, schema_editor):
    Step = apps.get_model("rouh", "TrialStep")
    Trial = apps.get_model("rouh", "Trial")
    Problem = apps.get_model("rouh", "TrialProblem")
    Sighting = apps.get_model("rouh", "TrialSighting")
    new_of = {}
    touched = set()
    for s in Step.objects.filter(url__iregex=r"^https?://").only("id", "trial_id", "n", "url", "screen"):
        k = _key(s.url)
        new_of[(s.trial_id, s.n)] = k
        if k != s.screen:
            Step.objects.filter(id=s.id).update(screen=k)
            touched.add(s.trial_id)
    for t in Trial.objects.filter(id__in=touched).only("id", "screens"):
        keys = []
        for k in (Step.objects.filter(trial_id=t.id).order_by("n").values_list("screen", flat=True)):
            if k not in keys:
                keys.append(k)
        Trial.objects.filter(id=t.id).update(screens=keys)
    where: dict = {}
    for pid, tid, n in Sighting.objects.exclude(step=None).values_list("problem_id", "trial_id", "step"):
        if (tid, n) in new_of:
            where.setdefault(pid, set()).add(new_of[(tid, n)])
        else:
            where.setdefault(pid, set()).add(None)
    for p in Problem.objects.filter(id__in=list(where)).only("id", "screen"):
        keys = where[p.id]
        if len(keys) == 1:
            k = next(iter(keys))
            if k and k != p.screen and re.match(SITED, k) and _bare(k) == (p.screen or "/"):
                Problem.objects.filter(id=p.id).update(screen=k)


def backward(apps, schema_editor):
    Step = apps.get_model("rouh", "TrialStep")
    Trial = apps.get_model("rouh", "Trial")
    Problem = apps.get_model("rouh", "TrialProblem")
    for s in Step.objects.filter(screen__regex=SITED).only("id", "screen"):
        Step.objects.filter(id=s.id).update(screen=_bare(s.screen))
    for t in Trial.objects.only("id", "screens"):
        keys = list(t.screens or [])
        bare = []
        for k in keys:
            b = _bare(k)
            if b not in bare:
                bare.append(b)
        if bare != keys:
            Trial.objects.filter(id=t.id).update(screens=bare)
    for p in Problem.objects.filter(screen__regex=SITED).only("id", "screen"):
        Problem.objects.filter(id=p.id).update(screen=_bare(p.screen))


class Migration(migrations.Migration):

    dependencies = [
        ('rouh', '0296_trial_device'),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]
