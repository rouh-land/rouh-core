"""The registry's tools that share a task: its pages made public or taken down, a task or one page shared with one
person by email, and what is public or shared now; a testing run is shared by the same tools.

`SharingTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of: the handlers of `publish_task`,
`share_with_person` and `check_task_sharing`, then what they say of a testing run (`rouh/trialshare.py`), then the
reports. The tools are declared in `ToolRegistry._build`, and the registry holds the stores they read off `self`
(`self.shares`, `self.guests`) and turns a number into a folder (`_task_and_step`). How a task, a page and a kind of
private detail are said is in the plain functions at the end. What a trusted contact's case may share is in
`sharing_people.py`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

from .. import instructions, sharing, trialshare

#: The registry's own log, so its lines read the same wherever a tool lives.
log = logging.getLogger("rouh.tools")


class SharingTools:
    """Tools that share a task, a page or a testing run: the handlers and what they say."""

    # --- a task's pages, public ---------------------------------------------
    #
    # `publish_task` and `check_task_sharing`. Both are the Share button's own
    # store (`rouh/sharing.py`), the same rows, tokens and route, named by the
    # task rather than by one page. Everything that touches the database runs
    # in a thread, because Django's ORM refuses to be called from the event
    # loop, and every query in it names the person asking.

    async def _shared_scope(self, args):
        """What one of the sharing tools was asked about, or the sentence why not.

        ``(who, root, work, chosen, whole)``: whose pages these are, the
        workspace, what `steps.pages_in` says the task or step is, which of its
        pages this call is about, and whether that is all of them - it is
        unless ``pages`` narrowed it, or one page was named as the task.
        """
        from .. import steps
        from ..tenancy import Tenancy, speaker

        root = self._workspace()
        if not root:
            return ("The person's assistant workspace is not on this machine "
                    f"(looked for {getattr(self.cfg, 'assistant_repo', '') or 'nothing'}).")
        # The person on this connection, or the one account there is, which is
        # exactly the answer the Google tools use (`GoogleDesk.person`).
        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        if who is None:
            return ("I cannot tell whose pages these are: nobody is signed in to this "
                    "conversation and this install has more than one account. Nothing "
                    "was changed.")
        prefix = root.rstrip("/") + "/"

        def plain(said) -> str:
            said = str(said or "").strip()
            return (said[len(prefix):] if said.startswith(prefix) else said).strip("/")

        asked = plain(args.get("task"))
        if not asked:
            return "Say which task, by its number."
        wanted = args.get("pages")
        if isinstance(wanted, str):
            wanted = [wanted]
        only = [plain(p) for p in wanted if plain(p)] if isinstance(wanted, (list, tuple)) else []
        if asked.lower().endswith(sharing.SUFFIX) and "/" in asked:
            # One page named where the task belongs: that page, of whatever
            # task or step it is in.
            only.append(asked)
            asked = asked.rsplit("/", 1)[0]
        task, step, missing = await self._task_and_step(
            root, asked, "", " Call show_canvas with mode tasks to see what there is.")
        if missing:
            return missing
        try:
            work = await asyncio.to_thread(steps.pages_in, root, step or task)
        except steps.Refused as exc:
            return f"Refused. {exc}"
        chosen = work["pages"]
        if only:
            chosen, unknown = _pick_pages(chosen, only)
            if unknown:
                have = "; ".join(_page_said(p) for p in work["pages"]) or "none at all"
                return (f"{_work_said(work, subject=True)} has no page {', '.join(unknown)}. "
                        f"Its pages are: {have}.")
        return who, root, work, chosen, not only

    async def _publish_task(self, args, emit):
        """A task's pages made public, or taken down again, on the person's word."""
        access = str(args.get("access") or "on").strip().lower()
        access = {"public": "on", "true": "on", "yes": "on", "private": "off",
                  "false": "off", "no": "off"}.get(access, access)
        if access not in ("on", "off"):
            return "Refused. access is on, to make it public, or off, to take it down."
        run = trialshare.named(args.get("task"))
        if run is not None:
            return await self._publish_trial(run, access, sharing.agreed(args.get("agreed_to")), emit)
        got = await self._shared_scope(args)
        if isinstance(got, str):
            return got
        who, root, work, chosen, whole = got
        if access == "off":
            return await asyncio.to_thread(self._unpublish, who, work, chosen, whole)
        if not chosen:
            return (f"{_work_said(work, subject=True)} has nothing that can be made public: only "
                    "a built page can be, and it has none. A step written as notes on "
                    "Rouh has no page of its own. Nothing was changed.")
        got = await asyncio.to_thread(self._publish, who, root, work, chosen,
                                      sharing.agreed(args.get("agreed_to")))
        if isinstance(got, str):
            return got
        out, links, partly = got
        if links:
            spec = {
                "title": (f"Part of {_work_said(work, short=True)} is public" if partly
                          else f"{_work_said(work, subject=True, short=True)} is public"),
                "description": (f"the public links to {_work_said(work)}, which anyone who "
                                "has them can read without signing in"),
                "blocks": [
                    {"block": "text", "text": (
                        "Anyone who is sent one of these links can read that page "
                        "without signing in, and so can anybody they forward it to. "
                        "Only the pages went: the task's notes, its chat and the rest "
                        "of the workspace did not, and a visitor gets no Ask AI.")},
                    *({"block": "link", "text": said, "href": link} for said, link in links),
                ],
            }
            card_id, spec = await asyncio.to_thread(self._keep, spec)
            await emit({"type": "ui", "spec": spec})
            out += (f"\nThe {'link is' if len(links) == 1 else 'links are'} on the screen, "
                    f"on card {card_id}. Say that; never read a link out.")
        return out

    def _publish(self, who, root, work, chosen, agreed: set[str]):
        """Make these pages public, or the sentence saying why nothing was.

        Nothing goes out until everything that needs its own yes has had one:
        the scan runs first, over every page that is not already public and
        over the task's own notes, and a refusal publishes nothing at all
        rather than the pages that happened to be clean.
        """
        from .. import pages

        ready, already, refused = [], [], []
        for page in chosen:
            try:
                rel, title = sharing.shareable(root, page["rel"])
            except (pages.Refused, OSError) as exc:
                refused.append((page, str(exc) or "it could not be read"))
                continue
            row = self.shares.state(who, rel)
            (already if row else ready).append((page, row or title))
        if ready:
            files = [(page["rel"], f"the page {page['title']}") for page, _ in ready]
            found = sharing.sensitive(root, files + [_notes_of(work, root)])
            asked = [kind for kind in sharing.KINDS if kind in found and kind not in agreed]
            if asked:
                return (f"Nothing was published. {_work_said(work, subject=True)} holds what "
                        "is never made public without its own yes: "
                        + "; ".join(_found_said(kind, found[kind]) for kind in asked)
                        + ". Tell the person in plain words what it is and where it is, and "
                        "ask whether they are happy for that to be read by anyone with the "
                        "link. Only if they say yes to that point itself, "
                        "call publish_task again with agreed_to "
                        + json.dumps(sorted(agreed | set(asked)))
                        + ". It was found by looking for words, so say what it is, not "
                        "that it is certainly private.")
        base = getattr(self.cfg, "public_url", "")
        links, lines = [], []
        for page, title in ready:
            row = self.shares.share(who, page["rel"], title)
            log.info("sharing: %s is public, from the assistant", page["rel"])
            links.append((_page_said(page), sharing.link_for(base, row["token"])))
            lines.append(f"{_page_said(page)}: {links[-1][1]}")
        for page, row in already:
            links.append((_page_said(page), sharing.link_for(base, row["token"])))
            lines.append(f"{_page_said(page)}: {links[-1][1]} (already public; the same "
                         "link as before)")
        for page, why in refused:
            lines.append(f"{_page_said(page)}: not published. {why}")
        if not links:
            return (f"Nothing was published: {_work_said(work)}, has no page that may be. "
                    + " ".join(lines))
        # How much of it is public now, counting what earlier calls published
        # as well as this one: "task 6 is public" about one page of its eight
        # is how the other seven come to be assumed public too.
        # An explainer's parts are counted as the one page they make with its index.html.
        every = len([page for page in work["pages"] if not page.get("part_of")])
        public = len({row["rel"] for row in self.shares.mine(who)}
                     & {page["rel"] for page in work["pages"] if not page.get("part_of")})
        if public < every:
            head = (f"{public} of the {every} pages of {_work_said(work)}, "
                    + ("is" if public == 1 else "are") + " public now. Anyone who is sent "
                    "the link to one can read it without signing in")
        else:
            head = (f"{_work_said(work, subject=True)} is public now: anyone who is sent the "
                    "link can read " + ("its page" if every == 1 else f"its {every} pages")
                    + " without signing in")
        head += (", and so can anybody they forward it to. Its notes, its chat and the rest "
                 "of the workspace are not shared, and a visitor gets no Ask AI.")
        return head + "\n" + "\n".join(lines), links, public < every

    def _unpublish(self, who, work, chosen, whole: bool) -> str:
        """Take these pages down, and say how many links stopped letting strangers in.

        The whole task also takes down anything of it that is public and whose
        page is not there any more - moved, renamed or deleted since - because
        "take task 56 down" means nothing of it is public afterwards, not
        nothing that is still on disk.
        """
        rels = {page["rel"] for page in chosen}
        under = work["rel"] + "/"
        going = [row for row in self.shares.mine(who)
                 if row["rel"] in rels or (whole and row["rel"].startswith(under))]
        stopped = [row for row in going if self.shares.stop_token(who, row["token"])]
        if not stopped:
            return f"{_work_said(work, subject=True)} was not public, so nothing changed."
        for row in stopped:
            log.info("sharing: %s is not public any more, from the assistant", row["rel"])
        count = len(stopped)
        return (f"{_work_said(work, subject=True)} is not public any more: "
                + ("its link stopped letting strangers in just now, and anybody who opens it"
                   if count == 1 else
                   f"its {count} links stopped letting strangers in just now, and anybody who "
                   "opens one")
                + " is asked to sign in, and is let in only if it is shared with them. The "
                "link itself stays the same, so making it public again brings it back. A "
                "copy somebody already saved cannot be taken back.")

    async def _share_with_person(self, args, emit):
        """A task, or one page of it, shared with one person, and the email sent to them."""
        from .. import pages, taskshare
        from ..models import User
        from ..web import guests as web_guests

        email = sharing.clean_email(args.get("email"))
        if not email:
            return ("Nothing was shared: that is not an email address. Ask the person for "
                    "it exactly as it is.")
        page = str(args.get("page") or "").strip()
        run = trialshare.named(args.get("task")) or trialshare.named(page)
        if run is not None:
            # A testing run, shared the way a task is (`rouh/trialshare.py`).
            who = await self._trial_who()
            if isinstance(who, str):
                return who
            root, target = self._workspace(), trialshare.rel_of(run)
        else:
            got = await self._shared_scope({"task": args.get("task"),
                                            "pages": [page] if page else None})
            if isinstance(got, str):
                return got
            who, root, work, chosen, whole = got
            if whole:
                target = taskshare.PREFIX + work["rel"]
            elif len(chosen) == 1:
                target = chosen[0]["rel"]
            else:
                return ("Nothing was shared: name one page of it, or leave page out to share "
                        "the whole task.")
        try:
            rel, title = await asyncio.to_thread(sharing.shareable, root, target, who)
        except (pages.Refused, OSError) as exc:
            return f"Nothing was shared: {exc}"
        owner = await asyncio.to_thread(
            lambda: User.objects.filter(pk=who.user_id).first())
        if owner is not None and email == sharing.clean_email(owner.email):
            return "Nothing was shared: that is the person's own address."
        try:
            told = await web_guests.share_and_tell(
                who, web_guests._owner_name(owner) if owner is not None else "Somebody",
                rel, title, email, sharing.role_of(args.get("role")),
                message=web_guests.clean_message(args.get("message")))
        except ValueError as exc:
            return f"Nothing was shared: {exc}"
        log.info("sharing: %s was shared with a person (%s), from the assistant, %s", rel,
                 told.share["role"],
                 "and the letter went" if told.sent else "and the letter did not go")
        what = (title or rel) + " (" + _access_said(rel, told.share["role"]) + ")"
        if told.trouble:
            return (f"{what} is shared with {email}, but the email to them did not go: "
                    f"{told.trouble} Say that plainly: they will not know it is there until "
                    "somebody tells them.")
        return (f"Shared {what} with {email}, and an email with the link went to {email}"
                + ("" if told.has_account else
                   ": they sign in with rouh.land as that address, or create a rouh.land "
                   "account themselves if they have none, then open what was shared; no "
                   "account is made for them on this Rouh or on rouh.land")
                + ". Say in your reply that the email went, and to whom. It may land in "
                "their spam. Never read the link out.")

    async def _check_task_sharing(self, args, emit):
        """Whether a task's pages are public, and their links. Changes nothing."""
        run = trialshare.named(args.get("task"))
        if run is not None:
            return await self._trial_sharing_report(run)
        got = await self._shared_scope({"task": args.get("task")})
        if isinstance(got, str):
            return got
        who, root, work, chosen, _ = got
        return await asyncio.to_thread(self._sharing_report, who, root, work, chosen)

    async def _trial_who(self):
        """The speaker whose testing runs these are, or the sentence why not."""
        from ..tenancy import Tenancy, speaker

        who = speaker() or await asyncio.to_thread(Tenancy().only_person)
        if who is None:
            return ("I cannot tell whose testing run this is: nobody is signed in to this "
                    "conversation and this install has more than one account. Nothing was changed.")
        return who

    async def _trial_sharing_report(self, run: int) -> str:
        """Whether a testing run's link is public, and who it is shared with. Changes nothing."""
        from .. import pages

        who = await self._trial_who()
        if isinstance(who, str):
            return who
        rel = trialshare.rel_of(run)
        try:
            _, title = await asyncio.to_thread(sharing.shareable, self._workspace(), rel, who)
        except (pages.Refused, OSError) as exc:
            return str(exc)

        def report() -> str:
            base = getattr(self.cfg, "public_url", "")
            row = self.shares.state(who, rel)
            out = [f"{title} ({trialshare.address(run)})."]
            if row:
                out.append("Its link is public: anyone who has it can read the run without signing "
                           f"in, read only: {sharing.link_for(base, row['token'])}")
            else:
                out.append("It is not public: only the person, and the people it is shared with, "
                           "can open it.")
            people = [p for p in self.guests.everyone(who) if p["rel"] == rel]
            if people:
                out.append("Shared by email:")
                out += [f"- {p['email']}, {_access_said(rel, p['role'])}"
                        + ("" if p["joined"] else ", who has not opened it yet") for p in people]
            else:
                out.append("It is not shared with anybody by email.")
            if not row:
                found = sharing.sensitive_text(trialshare.readable(who, run))
                if found:
                    out.append("Making it public needs its own yes first for: "
                               + "; ".join(_found_said(kind, found[kind]) for kind in sharing.KINDS
                                           if kind in found)
                               + ". Name it out loud before asking whether to publish.")
            out.append("What is shared is the run as it is now, live: its steps, screenshots and "
                       "problems, never the person's other runs, decisions or talk with Rouh. If "
                       "the person wants a link, put it on the screen; never read it out.")
            return "\n".join(out)
        return await asyncio.to_thread(report)

    async def _publish_trial(self, run: int, access: str, agreed: set[str], emit) -> str:
        """A testing run's one link made public, or taken down again, on the person's word."""
        from .. import pages

        who = await self._trial_who()
        if isinstance(who, str):
            return who
        rel = trialshare.rel_of(run)
        try:
            _, title = await asyncio.to_thread(sharing.shareable, self._workspace(), rel, who)
        except (pages.Refused, OSError) as exc:
            return f"Nothing was changed: {exc}"
        if access == "off":
            if await asyncio.to_thread(self.shares.stop, who, rel):
                log.info("sharing: %s is not public any more, from the assistant", rel)
                return (f"{title} is not public any more: its link stopped letting strangers in "
                        "just now. The people it is shared with by email still open it. The link "
                        "stays the same, so making it public again brings it back. A copy somebody "
                        "already saved cannot be taken back.")
            return f"{title} was not public, so nothing changed."
        if await asyncio.to_thread(self.shares.state, who, rel) is None:
            found = await asyncio.to_thread(
                lambda: sharing.sensitive_text(trialshare.readable(who, run)))
            asked = [kind for kind in sharing.KINDS if kind in found and kind not in agreed]
            if asked:
                return ("Nothing was published. The testing run holds what is never made public "
                        "without its own yes: "
                        + "; ".join(_found_said(kind, found[kind]) for kind in asked)
                        + ". Tell the person in plain words what it is and where, and ask whether "
                        "they are happy for anyone with the link to read it. Only if they say yes "
                        "to that point itself, call publish_task again with agreed_to "
                        + json.dumps(sorted(agreed | set(asked))) + ".")
        row = await asyncio.to_thread(self.shares.share, who, rel, title)
        log.info("sharing: %s is public, from the assistant", rel)
        link = sharing.link_for(getattr(self.cfg, "public_url", ""), row["token"])
        spec = {"title": f"Testing run {run} is public",
                "description": f"the public link to {title}, which anyone who has it can read "
                               "without signing in",
                "blocks": [{"block": "text", "text": (
                    "Anyone who is sent this link can read the testing run, as it is each time they "
                    "open it, without signing in: its steps, screenshots and problems, read only. "
                    "Your other runs, decisions and talk with Rouh are not shared.")},
                    {"block": "link", "text": title, "href": link}]}
        card_id, spec = await asyncio.to_thread(self._keep, spec)
        await emit({"type": "ui", "spec": spec})
        return (f"{title} is public now: anyone who is sent the link can read it without signing "
                f"in, read only, and so can anybody they forward it to. {link}\nThe link is on the "
                f"screen, on card {card_id}. Say that; never read a link out.")

    def _sharing_report(self, who, root, work, chosen) -> str:
        return (self._public_report(who, root, work, chosen)
                + self._people_report(who, work))

    def _people_report(self, who, work) -> str:
        """Who the task, a task above it or one of its pages is shared with
        by email, and what each of them may do."""
        from .. import taskshare

        here = taskshare.PREFIX + work["rel"]
        lines = []
        for row in self.guests.everyone(who):
            rel = row["rel"]
            if rel == here:
                said = "the whole task"
            elif taskshare.is_task(rel) and (here + "/").startswith(rel + "/"):
                said = f"the task above it, {row['title'] or rel}"
            elif taskshare.is_task(rel) and rel.startswith(here + "/"):
                said = f"its subtask {row['title'] or rel}"
            elif not taskshare.is_task(rel) and rel.startswith(work["rel"] + "/"):
                said = f"the page {row['title'] or rel}"
            else:
                continue
            lines.append(f"{said}: shared with {row['email']}, "
                         f"{_access_said(rel, row['role'])}"
                         + ("" if row["joined"] else ", who has not opened it yet"))
        if not lines:
            return "\nIt is not shared with anybody by email."
        return "\nShared by email:\n" + "\n".join(lines)

    def _public_report(self, who, root, work, chosen) -> str:
        base = getattr(self.cfg, "public_url", "")
        mine = self.shares.mine(who)
        by_rel = {row["rel"]: row for row in mine}
        lines, private = [], []
        for page in chosen:
            row = by_rel.get(page["rel"])
            if row:
                lines.append(f"{_page_said(page)}: public, "
                             f"{sharing.link_for(base, row['token'])}")
            else:
                lines.append(f"{_page_said(page)}: not public")
                private.append(page)
        on_disk = {page["rel"] for page in work["pages"]}
        under = work["rel"] + "/"
        for row in mine:
            if row["rel"].startswith(under) and row["rel"] not in on_disk:
                lines.append(f"{row['title'] or row['rel']}: public, though its page is not "
                             f"there any more and the link says so, "
                             f"{sharing.link_for(base, row['token'])}")
        said = _work_said(work, subject=True)
        count, public = len(chosen), len(chosen) - len(private)
        if not count:
            head = (f"{said} has no built page, so there is nothing of it to be public. A "
                    "step written as notes on Rouh has no page of its own.")
        elif not public:
            head = (f"{said} is not public: "
                    + ("its page is only for somebody signed in to Rouh." if count == 1 else
                       f"none of its {count} pages can be read without signing in to Rouh."))
        elif not private:
            head = (f"{said} is public: "
                    + ("its page" if count == 1 else f"all {count} of its pages")
                    + " can be read by anyone who has the link, without signing in.")
        else:
            head = (f"{said} is partly public: {public} of its {count} pages can be read by "
                    "anyone who has the link, without signing in.")
        out = head + ("\n" + "\n".join(lines) if lines else "")
        if private:
            files = [(page["rel"], f"the page {page['title']}") for page in private]
            found = sharing.sensitive(root, files + [_notes_of(work, root)])
            if found:
                out += ("\nPublishing what is not public yet needs its own yes first for: "
                        + "; ".join(_found_said(kind, found[kind]) for kind in sharing.KINDS
                                    if kind in found)
                        + ". Name it out loud before asking whether to publish.")
            else:
                out += ("\nNothing in its notes or in those pages looked like money, health "
                        "detail or private contact details.")
        return out + "\nIf the person wants a link, put it on the screen; never read it out."


def _notes_of(work: dict, root=None) -> tuple[str, str]:
    """The task's own record, for the scan: never published, and still looked at.

    The rule is about a task "whose AGENTS.md or pages" hold what needs its own
    yes, because notes that talk about the runway say what the task is about
    even when its page does not. The file is the task's AGENTS.md, or the
    CLAUDE.md of a folder that has only that (`rouh/instructions.py`).
    """
    name = (instructions.in_folder(os.path.join(str(root), work["task"])).name
            if root else instructions.NAME)
    return f"{work['task']}/{name}", "the task's own notes (which are not published)"


def _work_said(work: dict, subject: bool = False, short: bool = False) -> str:
    """A task or a step the way the person says it: "task 56, Garden shed plans".

    ``subject`` is for the start of a sentence: a capital, and the comma that
    closes the name, "Task 56, Garden shed plans, is public now". Never its
    folder: the person thinks in tasks and steps, and a path is an address for
    a machine.
    """
    said = f"{work['kind']} {work['number']}" + ("" if short else f", {work['name']}")
    if not subject:
        return said
    return said[:1].upper() + said[1:] + ("" if short else ",")


def _access_said(rel: str, role: str) -> str:
    """What a person something was shared with may do, in the words said back."""
    from .. import taskshare

    if role == sharing.DECIDE:
        return ("can decide: they decide for the person there, by email, and change its "
                "pages with Ask AI; money, sending, publishing and committing the person stay "
                "the person's")
    from .. import trialshare

    if role == sharing.EDIT and trialshare.is_trial(rel):
        return ("can edit: they read it and add notes to its problems, which appear in each "
                "problem's discussion on the person's page")
    if role == sharing.EDIT:
        return ("can edit: they can change its pages, and its subtasks' pages, with Ask AI"
                if taskshare.is_task(rel) else "can edit: they can change it with Ask AI")
    return "can view: read only"


def _page_said(page: dict) -> str:
    """One page, named the way the person would find it: its step and its title."""
    if page.get("step"):
        return f"Step {page['step']}, {page['title']}"
    return f"{page['title']}, on the task itself"


def _found_said(kind: str, found: dict) -> str:
    """One kind of thing that needs its own yes, where it is and what it looked like."""
    examples = found.get("found") or []
    such = (", ".join(examples[:-1]) + " and " + examples[-1]) if len(examples) > 1 else \
        "".join(examples)
    return (f"{kind}, such as {such}, in " + " and in ".join(found.get("where") or []))


def _pick_pages(pages: list[dict], only: list[str]) -> tuple[list[dict], list[str]]:
    """The pages a call narrowed itself to, and whatever it named that is not one.

    Each name is a step's number ("56-01"), a step's folder, or one page's
    path. A bare "index.html" names nothing: every step has one, and a guess
    about which is how the wrong page goes public.
    """
    chosen, unknown = [], []
    for said in only:
        hits = [page for page in pages
                if said == page["rel"] or said == page["step"]
                or ("/" in said and page["rel"].endswith("/" + said))
                or page["rel"].startswith(said + "/") or f"/{said}/" in page["rel"]]
        if not hits:
            unknown.append(said)
        chosen += [page for page in hits if page not in chosen]
    # An explainer goes public whole: its parts open from inside its index.html
    # (`steps.pages_in`, ``part_of``).
    picked = {page["rel"] for page in chosen}
    chosen += [page for page in pages if page.get("part_of") in picked and page not in chosen]
    return [page for page in pages if page in chosen], unknown
