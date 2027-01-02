"""Rouh's own checks: the list of them, in the order they run (`rouh/selfcheck/__init__.py`).

Each proves one thing a person would notice if it broke. What a check does is a function in the
module of its subject; its name, what it proves and whether it needs the database are here:

- `own_base.py`: the code runs on this base, and passes the checks every change passes.
- `own_chats.py`: what a chat is told, and what of it is sent.
- `own_dreams.py`: the dream journal's lock.
- `own_private.py`: the private sections of memory.
- `own_notion.py`: what an import from Notion keeps, and who can read it.
- `own_jobs.py`: handing work to a job, and the tool catalogue.
- `own_tasks.py`: tasks and goals.
- `own_notices.py`: notifications, the counts of what waits, and the Beats page.
- `own_pages.py`: a page framed on the canvas.
- `own_trials.py`: the testers.
- `own_mail.py`: the mail Rouh sends.
- `own_reach.py`: what a turn for somebody other than the owner may reach.
- `own_telegram.py`: the Telegram bot's key, and whom Rouh writes to there.

Those modules register nothing themselves: a check that is not listed here does not run. A new one
is written in its subject's module and listed here in the same commit. (`own_push.py` is not one of
them: it is a group of its own, named in `GROUPS`.)
"""
from __future__ import annotations

from . import check
from .own_base import (  # noqa: F401 - kept under their old names here
    CODE, SKIP, _free_port, _modules, build_checks, django_check, imports, migrate, migrations_agree,
    one_program, reads_only_what_it_wrote, server_starts,
)
from .own_chats import (
    all_off_tells_nothing_personal, chat_window_and_short_calls, fork_drops_carried_stops, new_rouh_routes_work,
    recall_and_save_apart, simple_chat_is_plain,
)
from .own_dreams import dream_page_talks_only_to_itself, a_dream_talk_says_only_what_it_can_show, dreams_in_memory_are_the_open_ones, dreams_are_only_ever_kept_sealed, a_shared_reading_is_a_copy_and_ends, the_way_back_needs_both_proofs
from .own_notion import notion_import_is_kept_sealed, notion_link_goes_only_to_notion, notion_page_talks_only_to_itself, notion_writes_one_thing_once, words_between_pages_keep_their_sender
from .own_private import private_therapy_is_met_by_nothing_ordinary
from .own_jobs import a_start_is_said_only_once_seen, a_stopped_job_is_never_done, codex_only_on_their_words, hand_over_at_once, tools_have_short_lines
from .own_mail import (  # noqa: F401 - kept under their old names here
    _LOCAL_SAMPLES, contacts_read_only_shared_comments, letters_to_people_come_from_one_address,
    no_local_addresses_in_mail)
from .own_notices import (
    beats_page_reads_approvals_and_cap, decisions_count_is_level, notices_bell_counts_all,
    a_notice_is_told_in_one_place, a_report_is_given_once, early_message_goes_with_the_brief,
    finished_work_is_quiet, undo_points_are_quiet,
)
from .own_pages import page_has_what_it_starts_with, page_pictures_linked, page_video_linked
from .own_reach import (
    others_are_told_nothing_of_the_owner, others_have_only_held_tools, others_never_reach_the_owners_session,
    others_read_only_what_is_theirs, others_remember_only_their_own, shared_page_changes_add_no_script,
)
from .moved_code import (
    left_out_comes_back, long_line_keeps_both_additions, record_keeps_what_went_live, split_leaves_nothing_out_in_silence,
    split_takes_its_own_lines,
)
from .bad_release import many_releases_behind, the_newest_that_passes
from .one_release import a_change_that_breaks_it_holds_nothing, a_release_is_fitted_as_it_ends, one_change_holds_nothing
from .urgent_track import urgent_carries_only_the_repair, urgent_reaches_a_stuck_rouh, urgent_reaches_every_rouh
from .own_telegram import telegram_key_in_every_copy, telegram_only_to_linked
from .own_tasks import links_name_their_task, made_task_keeps_other_tasks_chats, old_goal_still_listed, one_thing_picker_reads
from .own_trials import (
    trials_numbers_never_reused, trials_one_request_one_job, trials_pause_holds_back_only_automatic,
)


def _own(run, name: str, proves: str, *, needs_db: bool = False) -> None:
    """Puts one check on the list, in the group `own`: what it does, its name and what it proves."""
    check("own", name, proves, needs_db=needs_db)(run)


_own(imports, "the code imports on this base",
     "every module of Rouh and of the one program imports with this base's libraries", needs_db=True)

_own(django_check, "Django's own checks pass", "Django finds nothing wrong with the project's settings and models")

_own(migrations_agree, "the models and the migrations agree",
     "no model has a change its migrations do not have", needs_db=True)

_own(reads_only_what_it_wrote, "a check reads only what it wrote itself",
     "a made-up word is found in any row a check wrote or changed, and no check goes through every row there is, so a release "
     "is checked in time on a large database too", needs_db=True)

_own(a_stopped_job_is_never_done, "a job that was stopped is never shown or told as done",
     "a job stopped before its turn was over is stopped, with why, in the one program, the job list, Active and what "
     "Rouh is told; one closed after it finished is done")

_own(a_start_is_said_only_once_seen, "a job is said to have started only once it was seen running",
     "a start that is running, queued, still being set up, failed or taken through a restart is each answered "
     "as what it is, one request never becomes two jobs, and a failed start is told in the chat")

_own(build_checks, "the checks every change passes, that run its code",
     "the checks of rouh/buildchecks.py that run the change's own code, on this copy of it: the page's "
     "types, the mail replay, every model call through the LLM service, nothing tied to the old server "
     "without saying why, the gene contract and the use signals. The same list land.sh and bin/rouh-land "
     "run before a change is handed over; the ones that read only git are rouh/codechanges.py's, before "
     "the protected core is asked (Petar, 28 November 2026: one build process)")

_own(new_rouh_routes_work, "a new Rouh hands research and real work to a job",
     "the rules a Rouh starts with when rouh.land has none to give (rouh/rule_defaults_fallback.json) "
     "tell a chat with assistant_job to hand research and longer work to it, and one without it to say "
     "plainly that such work cannot be started here")

_own(all_off_tells_nothing_personal, "a chat with Memory, Your rules and Tools off is told nothing about the person",
     "with all three switches of Chat Options off, the system prompt put together from the rules every Rouh "
     "starts with holds only who Rouh is, the clock and the rules about permission, privacy and safety: "
     "no name, no place, no goals, no description of the screen, the orb, mail, jobs or the workspace")

_own(simple_chat_is_plain, "Simple chat is plain talk with the model",
     "on Simple chat (Memory, Your rules and Rouh Tools off, LLM Tools on) no rule of Rouh's is told, built in "
     "or the person's, not even who Rouh is or the safety rules, except the turn marks of a spoken turn; no "
     "live context but the list of the model's own tools; Rouh's own tools are not offered and the web is")

_own(recall_and_save_apart, "Recall from memory and Save to memory are each their own switch",
     "with Recall off a chat declares no tool that reads what is kept and is told none; with Save off it "
     "declares no tool that keeps and is told no rule about keeping; the rules it is told name only the memory "
     "tools it has; a chat kept with the one Memory switch reads as both set the way it was")

_own(fork_drops_carried_stops, "a fork does not take up a turn stopped in the chat it came off",
     "what a fork carries of its parent has no stopped exchange in it - not the request, not what was said "
     "of it, not the stop note - and the parent's own messages keep all three")

_own(undo_points_are_quiet, "a change that went live quietly is not told, and one that did not go live is",
     "a change of Rouh's code that passed its checks and is an undo point makes no notification, and one "
     "the checks refused, or that failed, or that waits for a Rouh update still does")

_own(migrate, "the database migrates from empty", "every migration runs on an empty PostgreSQL", needs_db=True)

_own(made_task_keeps_other_tasks_chats, "a new task never takes another task's chat",
     "a job asked for in a fork of one task's chat leaves that fork where it is when its landing "
     "names a newer task, by its record file or by its own files, and a loose chat that asked "
     "for a task still becomes that task's chat", needs_db=True)

_own(old_goal_still_listed, "an old goal is still a goal after many newer tasks",
     "a task tagged a goal is on the goals list however many tasks and steps were made after "
     "it, so the Goals page and the goals tool never go empty because the workspace grew",
     needs_db=True)

_own(decisions_count_is_level, "the count on Now is the real count, and never left behind",
     "every decision waiting is counted, however many, and when the count moves without the "
     "desk saying so, the next sync tells every tab of the person's the new one", needs_db=True)

_own(notices_bell_counts_all, "the count on the notifications bell is every one still to read",
     "the bell counts every notification still to read, not only those among the newest the "
     "list sends nor only the week's, and a notice asking a decision answered elsewhere is not "
     "counted",
     needs_db=True)

_own(finished_work_is_quiet, "a finished job that needs nothing calls the person to nothing",
     "it is kept as read and off the phone, while one that needs them, failed or left out its line is told as before",
     needs_db=True)

_own(a_notice_is_told_in_one_place, "a notice is told in one place, and clears when it is over",
     "dropped in on a screen somebody is at or sent to the phone, never both; Rouh's own with nothing to do is kept as read; "
     "a step or a stuck job that is over is read by itself",
     needs_db=True)

_own(a_report_is_given_once, "a job's report is given once",
     "a report written again with nothing asked in between is not said again: only what is new in it is, or nothing",
     needs_db=True)

_own(early_message_goes_with_the_brief, "a message sent to a job before it begins reaches it as it begins",
     "it is handed over with the brief, not after the work is done")

_own(beats_page_reads_approvals_and_cap,
     "the Beats page reads beats that asked for a yes, and says when the cap stops them",
     "a beat with an approval is listed with its decision, a day spent past the daily cap says "
     "plainly that beats are paused until tomorrow, and a beat is not started with too little "
     "of the cap left to finish", needs_db=True)

_own(one_thing_picker_reads, "the morning brief's focus picker is offered the projects",
     "the one thing's picker is handed every category, task and step at any depth out of the "
     "task browser's own rows, rather than told the projects could not be read", needs_db=True)

_own(links_name_their_task, "a link to anything of a task is answered with that task's number and icon",
     "a page of a step, a job, a decision, an action and a chat each lead back to the step or task they "
     "belong to, somebody else's decision and an address of nothing lead to none", needs_db=True)

_own(telegram_key_in_every_copy, "the Telegram bot's key comes back with a restore",
     "a bot whose key is only in the core's file is carried, sealed, into the database every backup holds, "
     "so it works with the file gone; and one that worked and is gone is told to the owner once",
     needs_db=True)

_own(telegram_only_to_linked, "Rouh writes on Telegram only to the owner and to linked contacts",
     "send_telegram reaches a trusted contact only when the owner's own turn asks, only at the account "
     "they linked and the owner confirmed, once, through the one outbox, as a row of What Rouh did",
     needs_db=True)

_own(server_starts, "Rouh's server starts and answers",
     "Rouh's server comes up on this base and its health page says ok", needs_db=True)

_own(one_program, "the one program starts its parts",
     "the one program's own modules and its page's Django application load")

_own(page_has_what_it_starts_with, "Rouh's page has every part its scripts start with",
     "every part the page's scripts reach for as they start, without looking whether it is there, is on "
     "the page or made by a script, so an update that brings half of a change never leaves a screen "
     "that is drawn and answers nothing")

_own(page_pictures_linked, "a page's pictures are not sent inside it on the canvas",
     "a page Rouh frames names its pictures by signed addresses of their own, fetched as they come into "
     "view, so a page of many screenshots stays small and draws at once (rouh/picturelinks.py); the "
     "address reads only pictures of the page's own task, for the day, and the copy kept for offline "
     "still has its pictures put in")

_own(page_video_linked, "a page's video plays on the canvas and its file links open",
     "a framed page names its <video>/<source> and its plain links to a video or subtitles by the same "
     "signed addresses as its pictures, puts a <track>'s small .vtt in, never puts a video in, and "
     "the address answers a player's Range with 206 (step 197-02's demo answered Not found.)")

_own(trials_pause_holds_back_only_automatic, "a paused tester still runs a review the owner asked for",
     "pausing a tester, or all testing, holds back only the automatic tries a build or a nightly run "
     "starts: a review the owner asked for still starts, and the pause stays exactly as it was",
     needs_db=True)

_own(trials_one_request_one_job, "testers started side by side for one request make one job",
     "a request that names several testers is one job: tries started for each at the same moment, as a chat's turn "
     "calls the tool once for each tester, go into the one job and the one journey, each try with its own tester, "
     "and duplicates made before are merged with every try kept",
     needs_db=True)

_own(trials_numbers_never_reused, "a number taken out is never given again, and a deleted run leaves nothing behind",
     "taking out the newest test run takes its steps, pictures, sightings and the problems only it found with "
     "it, keeps its journey, opens again what it closed, and the next run and problem get numbers higher than "
     "any given before, with a pictures folder of their own and nothing in it", needs_db=True)

_own(codex_only_on_their_words, "a job is Codex only when the person's own words ask for it",
     "the brief Rouh writes never makes a job Codex: a file name, a quoted run history or a model bar in "
     "it is not a request (Petar, 11 November 2026), while the person saying \"with openai astra\" or "
     "\"do this with Codex\" still starts Codex with that model, and agent claude said on purpose wins")

_own(contacts_read_only_shared_comments, "a contact's chat reads comments only on pages shared with them",
     "shared_page_comments is offered in a contact's case alone and page_comments never is; a page not shared "
     "is answered as one that is not there, and an answer others read gets none")
_own(no_local_addresses_in_mail, "no letter leaves with an address that opens only on this computer",
     "every way Rouh sends email moves or takes out links to 127.0.0.1, localhost and private networks, "
     "and refuses to send a letter that still holds one", needs_db=True)
_own(letters_to_people_come_from_one_address, "an invitation comes from one address, whatever mail is set up",
     "anything shared by email, a mention in a comment and a connect invite go through rouh.land, from "
     "noreply@rouh.land, and never another way when it says no")

_own(hand_over_at_once, "work going to a job is handed over at once, not looked into first",
     "every start tool (improve_myself, delegate_task, assistant_job, one_start) says to pass the person's "
     "words on at once and leave the investigating to the job, none says the worker cannot ask so the brief "
     "must be complete, read_rouh_log says not to read the log first when a job will fix it, and a chat turn "
     "that can start a job is told the same by its rules, with only a lookup that decides where the work goes "
     "allowed before it")

_own(tools_have_short_lines, "every tool has a short line of its own in the tool catalogue",
     "each of Rouh's tools is declared with a brief of a few plain words, under 140 characters, that the "
     "catalogue lists it by; tools share a brief only as one of the families, which the catalogue lists on "
     "one line naming every member; and the catalogue is the same text every time it is made")

_own(chat_window_and_short_calls,
     "an old chat is sent as its newest messages and a summary, and old tool calls short",
     "25 November 2026 (task 182): every chat but General was sent whole on every message, old tool "
     "calls and all. Now a chat's window keeps its newest turns and anything still open, and the turn's "
     "own context carries a cache mark.")

_own(others_have_only_held_tools, "somebody else's turn has only tools held to what is theirs",
     "no tool, listed, granted or added later, reaches a turn for a contact, a stranger or a guest unless "
     "rouh/turn_reach.py says what holds it to what is shared with them")

_own(others_never_reach_the_owners_session, "somebody else's message never reaches the owner's Claude Code",
     "a contact's or a stranger's message is answered by Rouh's own loop, never by the session with a shell and "
     "every file, and the owner's own chats still are")

_own(others_are_told_nothing_of_the_owner, "somebody else's turn is told nothing of the owner's",
     "of the live context in the prompt - goals, place, other chats, meetings, memory, the open page - none is in "
     "a turn for somebody else")

_own(others_remember_only_their_own, "somebody else's turn remembers only their own messages",
     "in a chat the owner talks in too, a contact's turn is sent that contact's own messages and Rouh's answers")

_own(others_read_only_what_is_theirs, "somebody else's turn reads only what is theirs",
     "mail they are on, a calendar given to them, their own contact and their own jobs; the owner reads all of it")

_own(shared_page_changes_add_no_script, "a change to a shared page adds nothing that runs",
     "somebody a page is shared with cannot put in a script, a frame, a form or a file from beside the page")

_own(split_takes_its_own_lines, "a release that splits a file keeps this Rouh's own lines in it",
     "a Rouh with changes of its own all through a large file takes a release that cuts that file into several, by "
     "itself and with no model: each own line stands once, where its code now is, with what it needs imported")

_own(split_leaves_nothing_out_in_silence, "an own change with no place in a split file is never dropped in silence",
     "it is handed over with the place its code went to, open to small edits, and an answer that leaves it out "
     "without saying why is refused")

_own(long_line_keeps_both_additions, "an own page address beside a release's new one does not stop an update",
     "both are kept with no model in a file that has a few very long lines, and a minified library is still copied whole")

_own(record_keeps_what_went_live, "a release that went live stays written down so",
     "a look at the update's record at that very moment never saves an older copy over it, so nothing is fitted twice or loses its undo point")

_own(urgent_carries_only_the_repair, "an urgent release holds the repair and nothing else",
     "made from the release that is out, never from main; a feature, a database change, a library or a rework may not ask for it, and a "
     "release that holds anything beside its repairs is not published")

_own(urgent_reaches_every_rouh, "an urgent release goes in ahead of the features, and the next release brings the rest",
     "on a Rouh as released and on one with changes of its own, whose lines stay; nothing is lost, told twice or hurried twice")

_own(urgent_reaches_a_stuck_rouh, "a stuck Rouh gets the repair by itself",
     "when the release as a whole cannot go in, the repair does, once, unless a change that waits touches the same file")

_own(a_release_is_fitted_as_it_ends, "a release is fitted as it ends, not change by change",
     "one whose later change reworks what an earlier, clashing one brought goes in the first time, with this Rouh's own line")

_own(a_change_that_breaks_it_holds_nothing, "an own change that breaks a release holds nothing back either",
     "it is set aside like one whose lines clash, and a release that fails by itself takes nothing of this Rouh's own out")

_own(the_newest_that_passes, "a release that fails here by itself holds back only what came after the fault",
     "a check or a database change that does not pass: the newest release that does goes in, the makers are told, and the next one goes in from there")

_own(many_releases_behind, "a Rouh two hundred changes behind is on the newest in one go",
     "its own lines kept, one undo point and one restart")

_own(one_change_holds_nothing, "one change never holds a release back",
     "when no model can fit a clash, the release goes in with only the own change that clashes set aside, and that one comes back by itself")

_own(left_out_comes_back, "what an update left out of this Rouh's own code is put back",
     "a change that Unstuck left out whole is laid where its code now is, once, through the protected core")

_own(dream_page_talks_only_to_itself, "the dream journal's page can hand a dream to nobody",
     "the page runs its own two scripts and nothing else, and may send only to its own addresses")

_own(a_shared_reading_is_a_copy_and_ends, "a shared dream reading is a copy, and ends",
     "only what its owner chose goes out, never the talk or earlier therapy, and stopping it, or locking or deleting the "
     "dream, leaves nothing that opens", needs_db=True)

_own(dreams_are_only_ever_kept_sealed, "dreams are only ever kept sealed",
     "words that are not sealed are refused, a journal that is not opened gives and changes nothing, and one person's "
     "journal never answers another", needs_db=True)

_own(a_dream_talk_says_only_what_it_can_show, "a talk about a dream says only what it can show",
     "its themes are planned before the first question, a claim nobody's words support is left out, a line called wrong is not "
     "used again, and a locked dream's talk is told nowhere", needs_db=True)
_own(dreams_in_memory_are_the_open_ones, "open dreams are in memory and locked ones are not",
     "an open dream is found in memory by its owner alone; locked or deleted, no table holds a word of it, also when it "
     "was being read at that moment", needs_db=True)

_own(private_therapy_is_met_by_nothing_ordinary, "private therapy is met by nothing ordinary",
     "a rare word kept in the therapy memory is in no table, search or query of a job, a sync does not bring it back, and the "
     "therapist finds it once its owner has opened it", needs_db=True)

_own(notion_page_talks_only_to_itself, "the page of an import from Notion can hand a title to nobody",
     "the page runs its own two scripts and nothing else, and may send only to its own addresses and the lock's")

_own(words_between_pages_keep_their_sender, "a page in a frame is heard in Safari too",
     "no script sends a message to another page as the last thing a function gives back, which Safari says came from the wrong page")

_own(notion_writes_one_thing_once, "one thing in Notion is one row, and two of one name say what sets them apart",
     "a page of an import stands twice, or is lost")

_own(notion_link_goes_only_to_notion, "an export is fetched only from Notion",
     "a pasted link, and every redirect after it, is followed only over https on Notion's own addresses, and is never logged")

_own(notion_import_is_kept_sealed, "an import from Notion is only ever kept encrypted, and its intimate pages locked",
     "no title or word of it is in plain in the database or on the disk, a page named for therapy opens only with the lock, "
     "another person reaches none of it, no backup holds it, and a deleted one is gone", needs_db=True)

_own(the_way_back_needs_both_proofs, "a forgotten PIN is only reset by its owner",
     "locked dreams open again only for a Rouh password or passkey given now and then a mailed code, a new password waits "
     "three days, and the owner is told every time", needs_db=True)
