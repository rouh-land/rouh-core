"""A try the person asked for: queued, and run by a run of its own."""
from __future__ import annotations

from .build_stage import BY_HAND
from .common import _m, _whose, device_of, log, outside_url, page_of, Refused
from .lookup import _job
from .running import broken, start
from .tries import one


def page_of_gene(key: str) -> str:
    """The address a gene's page opens at, from its manifest, or ""."""
    from rouh import genes

    for m in genes.read():
        if m.get("id") == key:
            return str(m.get("route") or "")
    return ""


def by_hand_brief(t: dict, name: str) -> str:
    link = f"/evolution/testing/{t['number']}"
    dev = device_of(t.get("device"))
    desk = f" --device {dev}"
    screen = {"desk": "a desktop's screen", "tablet": "a tablet's screen"}.get(dev, "a phone's screen")
    url = outside_url(t.get("page"))
    if url:
        # A site that is not Rouh (rouh.land): no test world, nothing to sign in to, and that address and no other.
        return "\n".join([
            f"‹Owner› asked for a review: a made-up person, {name}, tries {t['job_name'] or t['subject'] or url} the "
            f"way a real person would, on {screen}, with this goal: \"{t['goal']}\". {BY_HAND} It is a report for "
            "‹owner› to read and decide on: change no code, commit nothing, and fix nothing, whatever the tester finds.",
            "",
            f"It is a public site, not a page of Rouh: begin at {url} exactly, never at a test world or any page of "
            "Rouh's own, and stand no test world up.",
            f"1. Run `rouh-trial run --review --trial {t['number']} --url {url} --signed-out{desk}` from your checkout. "
            f"It drives the browser as {name} and asks Rouh's tester at every step. Wait for it to finish, however "
            "long it takes.",
            f"2. Read its first step with `rouh-trial read {t['number']}`: it must be on {url}. If it is not, say so "
            "plainly in your last message.",
            f"3. In your last message say, in two plain sentences, whether {name} managed it and what tripped them up, "
            f"give the review's page, {link}, and say that nothing is fixed until ‹owner› chooses what on that page.",
        ])
    return "\n".join([
        f"‹Owner› asked for a review: a made-up person, {name}, tries {t['job_name'] or t['subject'] or t['page'] or 'a page of Rouh'} the "
        f"way a real person would, with this goal: \"{t['goal']}\". {BY_HAND} It is a report for ‹owner› to read "
        "and decide on: change no code, commit nothing, and fix nothing, whatever the tester finds.",
        "",
        f"1. Stand up a test world with `./e2e.sh serve`, or one from `./e2e.sh serve --list` that has what "
        f"{t['page'] or 'the page'} needs, and note its address, sign-in and process id.",
        *([f"It begins at Rouh's first screen, {t['page'] or '/'}, unless the goal names another page of Rouh: then begin "
           "there, in step 2's --url, and say so."] if (t['page'] or '/') == '/' else []),
        f"2. Run `rouh-trial run --review --trial {t['number']} --url http://127.0.0.1:<port>{t['page'] or '/'} --user <its "
        f"sign-in> --password <its password>{desk}` from your checkout. It drives the browser as "
        f"{name} and asks Rouh's tester at every step. Wait for it to finish, however long it takes.",
        "3. Stop the world by its process id.",
        f"4. In your last message say, in two plain sentences, whether {name} managed it and what tripped them up, "
        f"give the review's page, {link}, and say that nothing is fixed until ‹owner› chooses what on that page.",
    ])


async def run_by_hand(who, *, persona_id: str = "", goal: str = "", page: str = "", subject: str = "",
                      gene: str = "", again: int | None = None, job_no=None, request: dict | None = None,
                      device: str = "") -> dict:
    """A trial the person asked for ("trial this page with Boris", or Run trial again on a trial's page):
    queued here, and run by a run that stands a test world up for it."""
    import asyncio

    from rouh import nightly_feature, owner

    if again:
        was = await asyncio.to_thread(one, who, again)
        persona_id = persona_id or was["persona"]
        goal, page, subject, gene = goal or was["goal"], page or was["page"], subject or was["subject"], gene or was["gene"]
        job_no = job_no or was.get("job")
        device = device or was.get("device") or ""
    if job_no:
        j = await asyncio.to_thread(_job, who, job_no)
        goal, page, gene = goal or j.goal, page or j.page, gene or j.gene
        job_no = j.number
    page = str(page or "").strip()
    if not page and gene:
        page = await asyncio.to_thread(page_of_gene, gene)
        if not page:
            raise Refused(f"The gene {gene} has no page of its own: say the address to begin at.")
    page = page_of(page)
    if not goal:
        raise Refused("Say what the person is trying to do there, in one sentence, as they would put it.")
    if not page:
        raise Refused("Say where the trial begins: a page's address in Rouh, or the gene whose page it is.")
    # A trial the owner asked for in their own words is a review: a report to read, never fixed by itself.
    t = await asyncio.to_thread(lambda: start(who, persona_id=persona_id, goal=goal, page=page, subject=subject,
                                              gene=gene, job_no=job_no, mode="review", request=request,
                                              device=device))
    name = t["persona_name"]
    try:
        if nightly_feature.hooks.start is None:
            raise RuntimeError("Rouh's runs are not ready")
        agent = await asyncio.to_thread(nightly_feature.engine, who)
        got = await nightly_feature.hooks.start(
            brief=owner.say(by_hand_brief(t, name), who), title=f"Trial {t['number']}: {name} tries {t['job_name'] or t['subject'] or 'a page'}",
            preset="improve_myself", agent=agent, use=nightly_feature.USE, org_id=str(who.org_id),
            one_fields={"browser_port": nightly_feature._free_port()})
    except Exception as exc:  # noqa: BLE001 - said, and the trial says why it never ran
        log.exception("trial %s could not be started", t["number"])
        await asyncio.to_thread(broken, who, t["number"], f"Its run could not be started: {exc}")
        raise Refused(f"The trial could not be started ({str(exc).strip().rstrip('.') or type(exc).__name__}).") from None
    run = str(got.get("id") or "")
    await asyncio.to_thread(lambda: _m().Trial.objects.filter(**_whose(who), number=t["number"]).update(
        run_id=run, run_alone=True))
    return {**t, "run_id": run, "said": f"Test run {t['number']} is starting: {name} will go through {t['job_name'] or t['subject'] or 'it'}"
                                         f" on a {t['device_name'].lower()}"
                                         + (f", at {t['page']}" if t.get("outside") else "") + ". "
                                         "It takes a few minutes. Nothing is fixed from it until you choose what."}
