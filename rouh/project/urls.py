"""Every address Rouh answers, and the view that answers it.

The same addresses the FastAPI app answered until 23 September 2026, plus
those that came with Django: `/admin/` (Django's own admin, for whoever manages
accounts), and the two a Django app always has, a 404 and a 500 that give
nothing of the machine away. Since 24 September 2026 the two a forgotten
password needs, `/login/forgot` and the link it emails,
`/login/reset/<uid>/<token>` (`rouh/web/reset.py`); since 4 November 2026 the
ways in after the email box (`rouh/web/auth.py`), and no Google sign-in.

**Order matters in three places.** `/api/feedback/send` and `/api/feedback/mine` come
before `/api/feedback`, Gene therapy's old address, which takes whatever an old page sends.
The page's own
addresses - `/`, `/one/`, `/tasks` and one per kind of object - are last,
because they are the widest.

The websocket is not here: it is `/ws`, routed by Channels in
`rouh/project/asgi.py`.
"""
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import path, re_path

from rouh import addressing, ai_companies, askai, filelinks, genes, onebridge, pages, picturelinks, sharing
from rouh.web import agent_instructions as agent_instructions_web
from rouh.web import link as link_web
from rouh.web import your_data as your_data_web
from rouh.web import anatomy as anatomy_web
from rouh.web import lean as lean_web
from rouh.web import backups as backups_web
from rouh.web import ask as ask_web
from rouh.web import gates as gates_web
from rouh.web import permissions as permissions_web
from rouh.web import silos as silos_web
from rouh.web import demo as demo_web
from rouh.web import dreame as dreame_web
from rouh.web import mcp as mcp_web
from rouh.web import new_connection as new_connection_web
from rouh.web import skills as skills_web
from rouh.web import claude_signin as claude_signin_web
from rouh.web import codex_signin as codex_signin_web
from rouh.web import subscriptions as subscriptions_web
from rouh.web import setup_api
from rouh.web import firstrun as firstrun_web
from rouh.web import phoneapi
from rouh.web import filesapi
from rouh.web import home as home_web
from rouh.web import hue as hue_web
from rouh.web import teams as teams_web
from rouh.web import calls as calls_web
from rouh.web import music as music_web
from rouh.web import greetings as greetings_web
from rouh.web import travel as travel_web
from rouh.web import travel_share as travel_share_web
from rouh.web import ideas as ideas_web
from rouh.web import shop as shop_web
from rouh.web import rmail as rmail_web
from rouh.web import rouhmail as rouhmail_web
from rouh.web import projector as projector_web
from rouh.web import mac_companion as mac_web
from rouh.web import mobile as mobile_web
from rouh.web import birth as birth_web
from rouh.web import landaccount as landaccount_web
from rouh.web import signin as signin_web
from rouh.web import relay as relay_web
from rouh.web import slack as slack_web
from rouh.web import notifications as notifications_web
from rouh.web.common import gene_here
from rouh.web import synapse as synapse_web
from rouh.web import actions as actions_web
from rouh.web import handholding as handholding_web
from rouh.web import call_detail as call_detail_web
from rouh.web import reply_timeline as reply_timeline_web
from rouh.web import (apple, assets, auth, boxes, brief, changes as changes_web, clock, cloudflare, comments, control,
                      decisions, defaults,
                      definitions, dream_journal as dream_journal_web, notion_import as notion_import_web,
                      chief_of_staff,
                      draftedits,
                      evolution as evolution_web, incubator as incubator_web, robotchat as robotchat_web, nightly_run as nightly_run_web, builtforyou as builtforyou_web, trials as trials_web, feedback as feedback_web, everychange as everychange_web, genelog as genelog_web, genepool as genepool_web, genes as genes_web,
                      heartbeat, payments, quests, receipts, services, watchlist as watchlist_web, shipping, signups, stats, thoughts,
                      google,
                      guests, highlights, location, reading, mail_alerts, mailboxes, mycard, offline, people, profile, relationships as relationships_web, reset,
                      rules,
                      signatures, sources, vocabulary,
                      
                      page_gdoc as page_gdoc_web, page_listen as page_listen_web, name_checks as name_checks_web, read_aloud as read_aloud_web, page_pdf as page_pdf_web, app_file as app_file_web,
                      pagestate as pagestate_web, sharedlist as sharedlist_web,
                      doc_on_page as doc_on_page_web, meeting_attach as meeting_attach_web, task_docs as task_docs_web, to_send as to_send_web, open_items as open_items_web, task_time as task_time_web, not_arrived as not_arrived_web, away_after as away_after_web, new_number as new_number_web, new_address as new_address_web, new_company as new_company_web, told_address as told_address_web, card_call as card_call_web, card_directions as card_directions_web, new_title as new_title_web, sig_address as sig_address_web, rouh_invited as rouh_invited_web, access_asked as access_asked_web, comment_asks as comment_asks_web, card_share as card_share_web, their_files as their_files_web, renewal as renewal_web, payment_failed as payment_failed_web, bank_changed as bank_changed_web, try_fit as try_fit_web, run_head as run_head_web, run_tools as run_tools_web, newcomer as newcomer_web, seen_once as seen_once_web, run_desk as run_desk_web, first_steps as first_steps_web, run_brief as run_brief_web, first_help as first_help_web, help_spots as help_spots_web, hold_help as hold_help_web, new_owner as new_owner_web, build_proof as build_proof_web, build_faster as build_faster_web, first_week as first_week_web, build_flow as build_flow_web, easy_start as easy_start_web, build_more as build_more_web, new_here as new_here_web, build_quick as build_quick_web, first_door as first_door_web, chathome as chathome_web, build_swift as build_swift_web, first_way as first_way_web, build_keen as build_keen_web, first_ease as first_ease_web, build_brisk as build_brisk_web, first_calm as first_calm_web, build_nimble as build_nimble_web, first_glad as first_glad_web, build_deft as build_deft_web, first_kind as first_kind_web, build_sure as build_sure_web, first_warm as first_warm_web, build_tidy as build_tidy_web, first_easy as first_easy_web, build_fine as build_fine_web, first_fond as first_fond_web, build_neat as build_neat_web, first_snug as first_snug_web, build_crisp as build_crisp_web, first_cosy as first_cosy_web, build_sharp as build_sharp_web, first_gentle as first_gentle_web, first_bright as first_bright_web, first_clear as first_clear_web, first_steady as first_steady_web, first_light as first_light_web, first_found as first_found_web, guide_ease as guide_ease_web, first_sure as first_sure_web, first_ready as first_ready_web, first_plain as first_plain_web, first_known as first_known_web, first_settled as first_settled_web, first_handy as first_handy_web, first_smooth as first_smooth_web, first_exact as first_exact_web, first_true as first_true_web, first_hour as first_hour_web, first_fair as first_fair_web, first_apt as first_apt_web, first_heed as first_heed_web, first_files as first_files_web, files_worked as files_worked_web, say_plainer as say_plainer_web, sign_request as sign_request_web, objecttreeapi, taskapi, telegram_account, service_keys as service_keys_web, trusted, views)


def _admin_sign_in(request, extra_context=None):
    """The admin's own sign-in page is Rouh's: there is one way in, and it is
    the one with the throttling on it (`rouh/web/auth.py`)."""
    return HttpResponseRedirect("/login?next=" + (request.GET.get("next") or "/admin/"))


def _section(name: str) -> str:
    """A section of Anatomy's address, without its first slash: `anatomy/<its group>/<name>`."""
    return f"{addressing.ANATOMY.lstrip('/')}/{genes.SECTIONS[name]}/{name}"


def gene_therapy_old_address(request, rest=""):
    """/gene-therapy, Feedback's address while it was Gene therapy (12 October to 23 November
    2026): the page with the Feedback panel open. Anything under it - what Gene therapy listed
    as All mutations - is Evolution > Mutations now, the one list of every change, with what
    Gene therapy was asked in it (Petar, 23 November 2026)."""
    query = request.META.get("QUERY_STRING", "")
    to = addressing.EVOLUTION + "/mutations" if (rest or "").strip("/") else addressing.FEEDBACK
    return HttpResponseRedirect(to + ("?" + query if query else ""))


def evolution_tuning_old_address(request):
    """/evolution/parameters, Tuning's address while it was called Parameters (until 21 November 2026)."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponseRedirect(addressing.EVOLUTION + "/tuning" + ("?" + query if query else ""))


def evolution_trials_old_address(request, rest=""):
    """/evolution/trials/..., Testing's address while it was called Trials (until 22 November 2026): a link
    kept in a chat or an email lands on the same page at /evolution/testing/..., with anything after the `?` kept."""
    query = request.META.get("QUERY_STRING", "")
    rest = (rest or "").strip("/")
    return HttpResponseRedirect(addressing.EVOLUTION + "/testing" + ("/" + rest if rest else "")
                                + ("?" + query if query else ""))


def evolution_library_old_address(request, rest=""):
    """/evolution/library, Mutations' address while it was the Gene library, and the Gene Pool's
    while it was one of its views, until 14 October 2026 (fr_a982710d30c7): an old link or bookmark
    lands on the same view at its new address, with anything after the `?` kept."""
    query = request.META.get("QUERY_STRING", "")
    rest = rest.strip("/")
    if rest == "pool" or rest.startswith("pool/"):
        to = addressing.EVOLUTION + "/" + rest
    else:
        to = addressing.EVOLUTION + "/mutations" + ("/" + rest if rest else "")
    return HttpResponseRedirect(to + ("?" + query if query else ""))


def sources_without_a_task(request):
    """/sources with no task after it, which was every checked page until 13 October 2026, when
    Petar took it out of the navigation (fr_fce8f51c00d6): sources belong to a task and are
    reached from it. An old link or bookmark lands in the task browser, with `?chat=` kept."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponseRedirect(addressing.BROWSER + ("?" + query if query else ""))


def browser_with_a_slash(request):
    """/tasks/, the task browser's address with a slash after it, which a person types or a
    bookmark keeps: the browser, with anything after the `?` kept, rather than Not found."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponseRedirect(addressing.BROWSER + ("?" + query if query else ""))


def clockwork_old_address(request):
    """/reminders, Clockwork's address until 8 October 2026: the same page at its new
    address, with the conversation beside it (`?chat=`) kept."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponseRedirect(addressing.CLOCKWORK + ("?" + query if query else ""))


def metabolism_old_address(request, tab=""):
    """/runs, Metabolism's address until 14 October 2026: the same page at its new
    address, on the same tab, with the conversation beside it (`?chat=`) kept."""
    query = request.META.get("QUERY_STRING", "")
    to = addressing.METABOLISM + ("/" + tab if tab in addressing.METABOLISM_TABS else "")
    return HttpResponseRedirect(to + ("?" + query if query else ""))


admin.site.login = _admin_sign_in
admin.site.site_header = "Rouh"
admin.site.site_title = "Rouh"
admin.site.index_title = "Accounts and organisations"

handler404 = "rouh.web.views.not_found"
handler500 = "rouh.web.views.server_error"

from rouh.web import chat_apps as chat_apps_web  # noqa: E402
from rouh.web import freechat as freechat_web  # noqa: E402
from rouh.web import apps_hosting as apps_web  # noqa: E402

urlpatterns = [
    # --- signing in -----------------------------------------------------------
    path("login", auth.login),
    path("login/link/<str:token>", auth.link),
    path("login/help", auth.help_page),
    path("login/passkey/options", auth.passkey_options),
    path("login/passkey/verify", auth.passkey_verify),
    path("login/forgot", reset.forgot),
    path("login/reset/<str:uid>/<str:token>", reset.follow),
    path("login/common-passwords", reset.common_passwords),
    path("logout", auth.logout),
    # A fresh installation's first run (`rouh/web/firstrun.py`): the code, then one screen at a
    # time, each at its own address; the first is open until there is an owner, the rest are the
    # owner's until the first run is over.
    path("setup", firstrun_web.setup),
    path("setup/you", firstrun_web.you),
    path("setup/connect", firstrun_web.connect),
    path("setup/restore", firstrun_web.restore),
    path("setup/restore/state", firstrun_web.restore_state),
    path("setup/email", firstrun_web.email),
    path("setup/born", firstrun_web.born),
    path("setup/brain", firstrun_web.brain),
    path("setup/voice", firstrun_web.voice),
    path("setup/mode", firstrun_web.mode),
    path("setup/brain/<str:company>", firstrun_web.company_key),
    path("setup/brain/<str:company>/how", firstrun_web.company_how),
    # The same first run for Rouh for Mac's native screens, as JSON, with the setup code as a bearer
    # token (`rouh/web/setup_api.py`, task 140, step 140-13).
    path("setup/api/state", setup_api.get_state),
    path("setup/api/you", setup_api.you),
    path("setup/api/kind", setup_api.kind),
    path("setup/api/email", setup_api.email),
    path("setup/api/born", setup_api.born),
    path("setup/api/key", setup_api.key),
    path("setup/api/plan", setup_api.plan),
    path("setup/api/done", setup_api.done),
    path("setup/api/name", setup_api.name),
    path("setup/api/names", setup_api.names),
    path("setup/api/address/email", setup_api.address_email),
    path("setup/api/open", setup_api.open_rouh),
    path("setup/api/forget", setup_api.forget),
    path("setup/api/password", setup_api.password),
    path("setup/api/codex", setup_api.codex),
    # Then Claude Code's sign-in, in the containers only (`rouh/web/claude_signin.py`).
    # The phone address: its HTTP-01 check and the QR code's sign-in (`rouh/web/relay.py`).
    path(".well-known/acme-challenge/<str:token>", relay_web.challenge),
    # Rouh Link: Rouhs working together (`rouh/web/link.py`, task 189). The card, the inbox, a
    # connect link opened in a browser and the A2A address are open; each checks what it is handed.
    path(".well-known/agent-card.json", link_web.agent_card),
    path(".well-known/agent.json", link_web.agent_card),
    path("link/in", link_web.inbox),
    path("link/a2a", link_web.a2a),
    path("link/join/<str:token>", link_web.join_page),
    path("link", link_web.connections_page),
    path("link/accept", link_web.accept_page),
    path("link/space/<str:sid>", link_web.space_page),
    path("live", link_web.connections_page),
    path("live/space/<str:sid>", link_web.space_page),
    path("api/link", link_web.api_state),
    path("api/link/invite", link_web.api_invite),
    path("api/link/invite/withdraw", link_web.api_invite_withdraw),
    path("api/link/lookup", link_web.api_lookup),
    path("api/link/accept", link_web.api_accept),
    path("api/link/connect", link_web.api_connect),
    path("api/link/settings", link_web.api_settings),
    path("api/link/calendars", link_web.api_calendars),
    path("api/link/grant", link_web.api_grant),
    path("api/link/handoff", link_web.api_handoff),
    path("api/link/find", link_web.api_find),
    path("link/money/<str:hid>", link_web.money_page),
    path("api/link/contact", link_web.api_contact),
    path("api/link/contact/<str:contact_id>", link_web.api_contact_line),
    path("api/link/peer/<str:label>", link_web.api_peer),
    path("api/link/peer/<str:label>/log", link_web.api_peer_log),
    path("api/link/spaces", link_web.api_space_new),
    path("api/link/spaces/<str:sid>", link_web.api_space),
    path("api/link/spaces/<str:sid>/ops", link_web.api_space_ops),
    path("api/link/spaces/<str:sid>/history", link_web.api_space_history),
    path("api/link/spaces/<str:sid>/cursor", link_web.api_space_cursor),
    path("api/link/spaces/<str:sid>/act", link_web.api_space_act),
    path("api/link/spaces/<str:sid>/log", link_web.api_space_log),
    path("phone/in", relay_web.phone_in),
    path("phone/hop", relay_web.phone_hop),
    path("setup/claude", claude_signin_web.page),
    path("setup/claude/state", claude_signin_web.state),
    # And Codex's, with a ChatGPT plan (`rouh/web/codex_signin.py`).
    path("api/subscriptions/<str:provider>", subscriptions_web.endpoint),
    path("setup/codex", codex_signin_web.page),
    path("setup/codex/state", codex_signin_web.state),
    path("healthz", views.healthz),

    # --- the page's own files ----------------------------------------------------
    path("a/<str:stamp>/<path:filename>", assets.asset),
    # The service worker, at the top so it looks after every address (`rouh/web/offline.py`).
    path("sw.js", offline.service_worker),
    # The tab's icon, which a browser asks the top of the site for (`assets.favicon`).
    path("favicon.ico", assets.favicon),
    path("static/<path:path>", assets.static_file),

    # --- demo mode: one switch that blurs the person's content everywhere (`rouh/web/demo.py`) ---
    path("api/demo", gene_here("demo-mode", reads=True)(demo_web.state)),
    path("api/demo/dots", gene_here("demo-mode")(demo_web.dots)),
    path("api/demo/preview", gene_here("demo-mode")(demo_web.preview)),
    path("api/demo/approvals", gene_here("demo-mode", reads=True)(demo_web.approvals)),
    path("api/demo/approve", gene_here("demo-mode")(demo_web.approve)),
    path("api/demo/copy", gene_here("demo-mode")(demo_web.copy)),
    path("api/demo/history", demo_web.history),

    # --- the machine, the spend, the stop --------------------------------------
    path("api/machine/load", views.machine_load_now),
    path("api/spend", views.spend_record),
    path("api/usage/daily", views.usage_by_day),
    path("api/usage/level", views.usage_level),
    path("api/usage/guest-cap", views.usage_guest_cap),
    path("api/usage/guest-limits", views.usage_guest_limits),
    path("api/usage/limit", views.usage_limit),
    path("api/usage/calls", views.usage_calls),
    path("api/usage/call", views.usage_call),
    path("api/turns/export", views.turns_export),
    path("api/stop", views.stop_the_turn),
    path("gaps", views.gaps_page),
    path("api/gaps", views.gaps_record),

    # --- the canvas and the workspace --------------------------------------------
    path("api/canvas/cards", views.canvas_cards),
    path("api/transcript", views.transcript_page),
    path("api/chat/call", call_detail_web.chat_call),
    path("api/canvas/card", views.canvas_card),
    path("api/canvas/drawn", views.canvas_drawn),
    path("api/canvas/image", views.canvas_image),
    # One of Rouh's own jobs on the canvas, and starting one that died again.
    path("api/job/<str:job_id>", views.job_page),
    path("api/job/<str:job_id>/restart", views.job_restart),
    path("api/workspace/index", views.workspace_index),
    # The Control room's slots at the top of the left column (`rouh/controlslots.py`).
    path("api/control/slots", control.control_slots),
    # Synapse's lab: the new memory, its datasets and its debugger (`rouh/synapse/`).
    re_path(r"^api/synapse/?(?P<rest>.*)$", synapse_web.api),
    # The meeting library says a meeting changed: signed, and open to it alone (`rouh/synapse/meetings.py`).
    path("api/hooks/meeting-library", synapse_web.meeting_library_hook),
    path("api/workspace/task", views.workspace_task),
    path("api/workspace/filing", views.workspace_filing),
    # Where a task's Move may put it (`rouh/moving.py`).
    path("api/workspace/destinations", views.workspace_destinations),
    path("api/workspace/file", views.workspace_file),
    path("api/workspace/folder", views.workspace_folder),
    path("api/workspace/step", views.workspace_step),
    path("api/one/deploy", views.deploy_the_one_program),

    # A file for the person's own browser, from an app that cannot save one (`rouh/web/app_file.py`).
    path("api/app-file", app_file_web.keep),
    path(filelinks.KEPT_ROUTE.lstrip("/") + "<str:token>/<str:name>", app_file_web.kept),
    # A task's working file, downloaded by the signed link beside it (`rouh/filelinks.py`).
    path(filelinks.ROUTE.lstrip("/") + "<str:token>/<str:name>", views.file_link),
    # A picture of a page on the canvas, by the signed address it was given (`rouh/picturelinks.py`).
    path(picturelinks.ROUTE.lstrip("/") + "<str:token>/<path:rel>", views.picture_link),

    # --- files attached in the chat -------------------------------------------------
    path("attachments/<str:session_id>", views.attach),
    path("attachments/<str:session_id>/<str:att_id>", views.attached),

    # --- the workspace's pages, Ask AI on them, and making one public ------------------
    re_path(r"^" + pages.ROUTE.lstrip("/") + r"(?P<path>.*)$", views.workspace_page),
    path(askai.ROUTE.lstrip("/") + "threads", views.askai_threads),
    path(askai.ROUTE.lstrip("/") + "threads/<int:thread_id>", views.askai_thread),
    path(askai.ROUTE.lstrip("/") + "undo", views.askai_undo),
    path(askai.ROUTE.lstrip("/") + "type", views.askai_type),
    # Comments pinned to one of the person's own pages (`rouh/web/comments.py`).
    path("api/comments", comments.for_owner),
    # Passages the person highlighted on one of their own pages (`rouh/web/highlights.py`).
    path("api/highlights", highlights.for_owner),
    # Passages explained in place on one of the person's own pages (`rouh/web/definitions.py`).
    path("api/definitions", definitions.for_owner),
    # A page's own settings, the person's choices on it (`rouh/web/pagestate.py`).
    path("api/page-state", pagestate_web.for_owner),
    # Ask Rouh to do it now: a job on the page's own waiting comments (`rouh/pagework.py`).
    path("api/page-state/work", pagestate_web.work),
    # A list a page shares among everybody who may change it (`rouh/sharedlist.py`).
    path("api/page-list", sharedlist_web.for_owner),
    # Every page's checked sources, and his word that one holds (`rouh/web/sources.py`).
    path("api/sources", sources.for_owner),
    # A page as a printable PDF from its own PDF button, and the notice when it is ready
    # (`rouh/web/page_pdf.py`, `rouh/page_pdf.py`).
    path("api/page-pdf", page_pdf_web.for_owner),
    path("api/paper", page_pdf_web.on_paper),
    path("api/card-call", card_call_web.pressed),
    path("api/card-directions", card_directions_web.pressed),
    path("api/contact-card/<str:contact>", card_share_web.vcard),
    path("api/contact-files/<str:contact>", their_files_web.listing),
    path("api/contact-files/<str:contact>/take-off", their_files_web.take_off),
    # Listen to this page, the speaker in a page's floating control (`rouh/web/page_listen.py`,
    # `rouh/page_listen.py`), carried by the canvas's relay.
    path("api/page-listen", page_listen_web.for_owner),
    # A message in the conversation read aloud, the speaker under it (`rouh/web/read_aloud.py`,
    # `rouh/read_aloud.py`).
    path("api/read-aloud", read_aloud_web.say),
    # A name's .ai and .com now, and its trade mark screening run, asked by a page through the
    # canvas's relay (`rouh/web/name_checks.py`, `rouh/name_checks.py`; task 149, step 149-02).
    path("api/name-checks", name_checks_web.for_owner),
    # A Google Doc of this page, the share icon's menu (`rouh/web/page_gdoc.py`, `rouh/page_gdoc.py`).
    path("api/page-gdoc", page_gdoc_web.for_owner),
    # What changed in a Google document a task's notes link to (`rouh/web/task_docs.py`).
    path("api/task-docs/changes", task_docs_web.changes),
    path("api/task-docs/names", task_docs_web.names),
    path("api/task-docs/add", task_docs_web.add),
    # Comments on the task's documents (`rouh/task_comments.py`, night 26).
    path("api/task-docs/comments", task_docs_web.comments),
    path("api/task-docs/apply-comments", task_docs_web.apply_comments),
    path("api/task-docs/rehearse", task_docs_web.rehearse_deck),
    path("api/task-docs/slide-picture", task_docs_web.slide_picture),
    path("api/task-docs/rehearsed", task_docs_web.rehearsed),
    path("api/to-send", to_send_web.press),
    path("api/open-items", open_items_web.press),
    path("api/task-time", task_time_web.press),
    # On the page?, beside What changed (`rouh/web/doc_on_page.py`, `rouh/doc_on_page.py`).
    path("api/task-docs/on-page", doc_on_page_web.on_page),
    # Attach to a meeting, on a document's line (`rouh/web/meeting_attach.py`, `rouh/meeting_attach.py`).
    path("api/task-docs/attach", meeting_attach_web.attach),
    # Evolution: Parameters and Mutations (`rouh/web/evolution.py`, `rouh/evolution.py`).
    path("api/evolution/parameters", evolution_web.parameters),
    path("api/evolution/night-preview", evolution_web.night_preview),
    path("api/evolution/mutations", evolution_web.mutations),
    # Every change to Rouh's code, Mutations' first view (`rouh/web/everychange.py`).
    path("api/evolution/changes", everychange_web.listing),
    path("api/evolution/changes/<int:change_id>/undo", everychange_web.undo),
    path("api/evolution/month", evolution_web.month),
    path("api/evolution/genes/<int:gene_id>", evolution_web.gene),
    path("api/evolution/genes/<int:gene_id>/answer", evolution_web.gene_answer),
    path("api/evolution/genes/<int:gene_id>/trial", evolution_web.gene_trial),
    path("api/evolution/genes/<int:gene_id>/mutate", evolution_web.gene_mutate),
    path("api/evolution/genes/<int:gene_id>/ask", evolution_web.gene_ask),
    path("api/evolution/mutations/<int:mutation_id>", evolution_web.mutation),
    path("api/evolution/switches", evolution_web.switch),
    # The Incubator: one list of ideas for new genes and mutations (`rouh/web/incubator.py`).
    path("api/incubator", incubator_web.listing),
    path("api/incubator/new", incubator_web.new),
    path("api/incubator/bulk", incubator_web.bulk),
    path("api/incubator/prefs", incubator_web.prefs),
    path("api/incubator/chat", incubator_web.chat),
    path("api/robot/chat", robotchat_web.chat),
    path("api/robot", robotchat_web.robot),
    path("api/robot/connect", robotchat_web.connect),
    path("api/robot/off", robotchat_web.off),
    # The projector: the Robot chat full screen on a wall, shown by a Raspberry Pi on a key of its own
    # (`rouh/projector.py`, `rouh/web/projector.py`).
    # Rouh Mobile (`rouh/mobile.py`, `rouh/web/mobile.py`, task 218): the Devices page for the signed-in
    # person, and the phone's own addresses, each checked by the phone's signature in its view.
    path("devices", mobile_web.page),
    path("api/devices/phones", mobile_web.phones),
    path("api/devices/phones/add", mobile_web.add),
    path("api/devices/approval-here", mobile_web.approval_here),
    path("api/devices/phones/<str:device_id>/commands", mobile_web.phone_commands),
    path("api/devices/phones/<str:device_id>/command", mobile_web.phone_command_grant),
    path("api/devices/phones/<str:device_id>/ask", mobile_web.phone_ask),
    path("api/devices/phones/<str:device_id>/apps", gene_here("computer-use", reads=True)(mobile_web.mac_apps)),
    path("api/devices/places", mobile_web.places_edit),
    path("api/devices/phones/<str:device_id>/<str:what>", mobile_web.act),
    path("api/mobile/pair", mobile_web.pair),
    path("api/mobile/pair/<str:device_id>", mobile_web.pair_state),
    path("api/mobile/session", mobile_web.session),
    path("api/mobile/push-token", mobile_web.push_token),
    path("api/mobile/me", mobile_web.me),
    path("api/mobile/unpair", mobile_web.unpair),
    path("api/mobile/commands/grants", mobile_web.commands_grants),
    path("api/mobile/commands/pending", mobile_web.commands_pending),
    path("api/mobile/commands/revoke", mobile_web.command_revoke),
    path("api/mobile/commands/<str:cmd_id>/result", mobile_web.command_result),
    path("api/mobile/commands/<str:cmd_id>/snooze", mobile_web.command_snooze),
    path("api/mobile/activity", mobile_web.phone_activity),
    path("api/mobile/places/event", mobile_web.place_event),
    path("api/mobile/location", mobile_web.location_report),
    path("api/mobile/notices/still", mobile_web.notices_still),
    path("api/mobile/notices/<str:ident>", mobile_web.notice),
    path("api/mobile/notices/<str:ident>/act", mobile_web.notice_act),
    path("api/mobile/notices/<str:ident>/reply", mobile_web.notice_reply),
    path("api/mobile/decisions/<str:ident>", mobile_web.decision),
    path("api/mobile/decisions/<str:ident>/answer", mobile_web.decision_answer),
    path("m/enter", mobile_web.enter),
    # Rouh for Mac, the desktop companion (`rouh/mac_companion.py`): signed by the Mac's device key.
    path("api/mobile/glance", mac_web.glance),
    path("api/mobile/send", mac_web.send),
    path("api/ask", ask_web.ask),
    path("api/mobile/ask", mac_web.ask),
    path("api/mobile/ask/files", mac_web.ask_files),
    path("api/mobile/ask/<str:ident>", mac_web.ask_state),
    path("api/mobile/events", mac_web.events),
    path("projector", projector_web.wall),
    path("projector/setup", projector_web.setup),
    path("api/projector/feed", projector_web.feed),
    path("api/projector/spotify", projector_web.spotify),
    path("api/projector/live", projector_web.live),
    path("api/projector/image", projector_web.image),
    path("api/projector/picture", projector_web.picture),
    path("api/projector/state", projector_web.state),
    path("api/projector/setup-file", projector_web.setup_file),
    path("api/projector/off", projector_web.off),
    path("api/projector/pair", projector_web.pair),
    path("api/projector/pair/take", projector_web.pair_take),
    path("api/projector/pair/claim", projector_web.pair_claim),
    path("api/incubator/scoring", incubator_web.scoring),
    path("api/incubator/gists", incubator_web.gists),
    path("api/incubator/<int:number>", incubator_web.idea),
    path("api/incubator/<int:number>/status", incubator_web.status),
    path("api/incubator/<int:number>/merge", incubator_web.merge),
    path("api/incubator/<int:number>/link", incubator_web.link),
    path("api/incubator/<int:number>/score", incubator_web.score),
    path("api/incubator/<int:number>/chat", incubator_web.idea_chat),
    path("api/incubator/<int:number>/feedback", incubator_web.feedback),
    # Trials: a made-up person tries a change, and the list of problems they trip on (`rouh/web/trials.py`).
    path("api/trials", trials_web.listing),
    path("api/trials/new", trials_web.new),
    path("api/trials/problems", trials_web.problems),
    path("api/trials/problems/<int:number>", trials_web.one_problem),
    path("api/trials/problems/<int:number>/say", trials_web.problem_say),
    path("api/trials/problems/<int:number>/verdict", trials_web.problem_verdict),
    path("api/trials/problems/<int:number>/report", trials_web.problem_report),
    path("api/trials/requests", trials_web.requests_list),
    path("api/trials/requests/<int:number>", trials_web.one_request),
    path("api/trials/jobs/<int:number>", trials_web.one_job),
    path("api/trials/jobs/<int:number>/run", trials_web.run_job),
    path("api/trials/testers", trials_web.testers),
    path("api/trials/testers/new", trials_web.new_tester),
    path("api/trials/testers/draft", trials_web.draft_tester),
    path("api/trials/testers/<str:key>", trials_web.one_tester),
    path("api/trials/testers/<str:key>/remove", trials_web.remove_tester),
    path("api/trials/testers/<str:key>/default", trials_web.default_tester),
    path("api/trials/testers/<str:key>/team", trials_web.tester_team),
    path("api/trials/testers/<str:key>/pause", trials_web.pause_tester),
    path("api/trials/pause", trials_web.pause_all),
    path("api/trials/teams", trials_web.teams),
    path("api/trials/teams/new", trials_web.team_new),
    path("api/trials/teams/<str:key>", trials_web.one_team),
    path("api/trials/teams/<str:key>/add", trials_web.team_add),
    path("api/trials/teams/<str:key>/remove", trials_web.team_remove),
    path("api/trials/teams/<str:key>/delete", trials_web.team_delete),
    path("api/trials/teams/<str:key>/pause", trials_web.team_pause),
    path("api/trials/<int:number>", trials_web.trial),
    path("api/trials/<int:number>/delete", trials_web.delete),
    path("api/trials/<int:number>/again", trials_web.again),
    path("api/trials/<int:number>/fix", trials_web.fix),
    path("api/trials/<int:number>/names", trials_web.names),
    path("api/trials/<int:number>/shot/<int:step>", trials_web.shot),
    # The nightly feature run as a feature of its own (`rouh/web/nightly_run.py`).
    path("api/evolution/nightly", nightly_run_web.page),
    # Built for you: the month of what Rouh built for its owner, and sharing it (`rouh/web/builtforyou.py`).
    path("api/evolution/built", builtforyou_web.page),
    path("api/evolution/nightly/first", nightly_run_web.first),
    path("api/evolution/nightly/morning", nightly_run_web.morning),
    # The gene log: every gene in this Rouh, its family, use, mark and evaluation (`rouh/web/genelog.py`).
    path("api/genes/log", genelog_web.listing),
    path("api/genes/genome", genelog_web.genome),
    path("api/genes/log/read", genelog_web.read),
    path("api/genes/log/<int:gene_id>", genelog_web.gene),
    path("api/genes/log/<int:gene_id>/mark", genelog_web.mark),
    path("api/genes/log/<int:gene_id>/evaluate", genelog_web.evaluate),
    path("api/genes/log/<int:gene_id>/turn", genelog_web.turn),
    path("api/genes/log/<int:gene_id>/remove", genelog_web.remove),
    path("api/genes/log/<int:gene_id>/draft", genelog_web.draft),
    path("api/genes/drafts/propose", genelog_web.propose),
    # A Rouh's birth: its own name, its keys, rouh.land (`rouh/web/birth.py`, task 141).
    path("api/rouh-land/account", landaccount_web.page),
    path("api/rouh-land/account/check", landaccount_web.check),
    path("api/rouh-land/account/confirm", landaccount_web.confirm),
    path("api/rouh-land/account/delete", landaccount_web.deletion),
    # Your data in plain formats, one zip (`rouh/web/your_data.py`, task 98, gap G22).
    path("api/your-data/export", your_data_web.export),
    # Signing in, from the signed-in side (`rouh/web/signin.py`): Anatomy, You, Account.
    path("api/sign-in/me", signin_web.me_state),
    path("api/sign-in/email", signin_web.change_email),
    path("api/sign-in/passkey/options", signin_web.passkey_options),
    path("api/sign-in/passkey/add", signin_web.passkey_add),
    path("api/sign-in/passkey/remove", signin_web.passkey_remove),
    path("api/birth", birth_web.page),
    path("api/birth/born", birth_web.born),
    path("api/birth/nickname", birth_web.nickname),
    path("api/birth/connect", birth_web.connect),
    path("api/birth/check", birth_web.check),
    path("api/birth/rotate", birth_web.rotate),
    path("api/birth/recover", birth_web.recover),
    path("api/birth/recover/started", birth_web.recover_started),
    path("api/birth/end", birth_web.end),
    path("api/birth/disconnect", birth_web.disconnect),
    path("api/birth/version-report", birth_web.version_report),
    path("api/birth/apps-report", birth_web.apps_report),
    # The Gene Pool, and choosing a gene for it (`rouh/web/genepool.py`).
    path("api/genes/log/<int:gene_id>/share", genepool_web.share),
    path("api/genes/log/<int:gene_id>/allow", genepool_web.allow),
    path("api/genes/pool", genepool_web.page),
    path("api/genes/pool/genes", genepool_web.genes),
    path("api/genes/pool/genes/<str:family>", genepool_web.genes),
    path("api/genes/pool/refresh", genepool_web.refresh),
    path("api/genes/pool/match", genepool_web.match),
    path("api/genes/pool/install", genepool_web.install),
    path("api/genes/pool/thanks", genepool_web.thanks),
    path("api/genes/pool/update", genepool_web.update),
    path("api/genes/pool/mode", genepool_web.mode),
    path("api/genes/pool/incoming", genepool_web.incoming),
    path("api/genes/pool/usage", genepool_web.usage),
    path("api/genes/pool/out", genepool_web.out),
    path("api/genes/pool/out/<int:gene_id>", genepool_web.out),
    path("api/genes/pool/out/<int:gene_id>/approve", genepool_web.approve),
    path("api/genes/pool/out/<int:gene_id>/decline", genepool_web.decline),
    path("api/genes/pool/out/<int:gene_id>/edit", genepool_web.edit),
    path(askai.ROUTE.lstrip("/") + "history", views.askai_history),
    path(askai.ROUTE.lstrip("/") + "keep", views.askai_keep),
    path(askai.ROUTE.lstrip("/") + "where", views.askai_where),
    path(askai.ROUTE.lstrip("/") + "option", views.askai_option),
    path("api/share", views.share),
    path("api/share/all", views.share_all),
    path("api/share/stop", views.share_stop),
    path("api/share/invite", guests.invite),
    path("api/share/remind", guests.remind),
    path("api/share/ends", guests.ends),
    path("api/share/meetings", guests.meetings),
    path("api/share/uninvite", guests.uninvite),
    path("api/share/large-on-api", guests.large_on_api),
    path(sharing.ROUTE.lstrip("/") + "<str:token>", views.public_page),

    # --- a page read by somebody who is not its owner (`rouh/web/guests.py`) ----------
    # A visitor to a public link that may be changed, and a person the page
    # was shared with by email: the same page and the same five routes under
    # each one's own token. `/join/` is the invitation, open to everybody like
    # `/p/`, because it is for somebody with no account yet.
    path(sharing.ROUTE.lstrip("/") + "<str:token>/page", guests.LINK["page"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/ask", guests.LINK["ask"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/threads", guests.LINK["threads"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/threads/<int:thread_id>",
         guests.LINK["thread"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/undo", guests.LINK["undo"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/type", guests.LINK["type"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/option", guests.LINK["option"]),
    path(sharing.ROUTE.lstrip("/") + "<str:token>/requests", guests.LINK["requests"]),
    # A shared testing run's screenshots (`rouh/trialshare.py`).
    path(sharing.ROUTE.lstrip("/") + "<str:token>/shot/<int:step>", guests.link_trial_shot),
    path("join/<str:token>", guests.join),
    path("shared", guests.shared_list),
    # Who is opening it, said by rouh.land (`rouh/landshare.py`): before `shared/<token>`.
    path("shared/in", guests.shared_in),
    path("shared/in/back", guests.shared_back),
    path("shared/<str:token>", guests.SHARED["view"]),
    path("shared/<str:token>/page", guests.SHARED["page"]),
    path("shared/<str:token>/ask", guests.SHARED["ask"]),
    path("shared/<str:token>/threads", guests.SHARED["threads"]),
    path("shared/<str:token>/threads/<int:thread_id>", guests.SHARED["thread"]),
    path("shared/<str:token>/undo", guests.SHARED["undo"]),
    path("shared/<str:token>/type", guests.SHARED["type"]),
    # A testing run shared with a person: its screenshots, and their notes on its problems.
    path("shared/<str:token>/shot/<int:step>", guests.shared_trial_shot),
    path("shared/<str:token>/note", guests.trial_note),
    # Comments on a page shared with a person. Not under `/p/`: a visitor to a
    # link is nobody, with no name to put on a comment (`rouh/comments.py`).
    path("shared/<str:token>/comments", comments.for_shared),
    # Everybody's highlights on it, for the same people as its comments.
    path("shared/<str:token>/highlights", highlights.for_shared),
    # And the passages explained on it, for the same people again.
    path("shared/<str:token>/definitions", definitions.for_shared),
    path("shared/<str:token>/option", guests.SHARED["option"]),
    path("shared/<str:token>/requests", guests.SHARED["requests"]),
    path("shared/<str:token>/subscription", guests.SHARED["subscription"]),
    # The page's shared list, and a name's checks, for a person it is shared with
    # (`rouh/web/sharedlist.py`). Not under `/p/`: a link's visitor has no list.
    # A shared watch list, for the person it is shared with (`rouh/web/watchlist.py`, step 202-03).
    path("shared/<str:token>/watch", watchlist_web.shared),
    path("shared/<str:token>/watch/<path:rest>", watchlist_web.shared),
    # A trip, for the person it is shared with (`rouh/web/travel_share.py`).
    path("shared/<str:token>/travel/<path:rest>", travel_share_web.shared),
    path("shared/<str:token>/list", sharedlist_web.for_shared),
    path("shared/<str:token>/checks", sharedlist_web.checks_shared),

    # --- Feedback (`rouh/web/feedback.py`): what the panel sends, and All feedback. What a page
    # loaded before 23 November 2026 sends, to Gene therapy's addresses, is a feedback too.
    path("api/feedback/send", feedback_web.send),
    path("api/feedback/mine", feedback_web.mine),
    path("api/feedback", feedback_web.old_address),
    path("api/gene-therapy", feedback_web.old_address),

    # --- Google: the organisation's client, and each person's connection ----------------
    path("api/reading", reading.reading_api),
    path("api/incognito", reading.incognito_api),
    # Free Chat: chats answered by a Claude Code session, a demo feature (`rouh/freechat.py`).
    path("free", freechat_web.page),
    path("api/freechat", freechat_web.chats),
    path("api/freechat/account", freechat_web.account),
    path("api/freechat/<str:chat>", freechat_web.one),
    path("api/settings/location", location.settings_location),
    path("api/settings/location/automatic", location.automatic),
    path("api/settings/location/forget", location.forget),
    path("api/settings/location/place", location.typed_place),
    path("api/settings/location/second", location.second_zone),
    path("api/settings/models", defaults.settings_models),
    path("api/settings/models/share", defaults.settings_models_share),
    path("api/settings/models/sent", defaults.settings_models_sent),
    path("api/settings/models/keys", defaults.settings_models_keys),
    path("api/models/vote", defaults.models_vote),
    path("api/settings/signatures", signatures.settings_signatures),
    path("api/settings/made-by", signatures.settings_made_by),
    path("api/settings/reply-timeline", reply_timeline_web.settings_reply_timeline),
    path("api/settings/google", google.settings_google),
    path("api/settings/google/client", google.save_client),
    path("api/settings/google/client/remove", google.remove_client),
    path("api/settings/google/calendars", google.calendars),
    path("api/settings/google/calendars/add", google.add_calendar),
    path("api/settings/google/calendars/remove", google.remove_calendar),
    path("auth/google/start", google.start),
    path("auth/google/callback", google.callback),
    path("auth/google/disconnect", google.disconnect),
    path("api/settings/mailboxes", mailboxes.settings_mailboxes),
    path("api/settings/mailboxes/disconnect", mailboxes.disconnect),
    path("auth/mailbox/start", mailboxes.start),
    path("api/brief/ghosts", mailboxes.brief_ghosts),
    path("api/brief/ghosts/mark", mailboxes.brief_ghosts_mark),
    path("api/brief/ghosts/send", mailboxes.brief_ghosts_send),
    path("api/brief/mail/message", mailboxes.brief_mail_message),

    # --- Apple Contacts: each person's own iCloud address book ---------------------------
    path("api/settings/apple", apple.settings_apple),
    path("api/settings/apple/sync", apple.sync_now),
    path("api/settings/apple/disconnect", apple.disconnect),
    path("api/people/<str:person_id>/photo", people.photo),
    path("api/people/<str:person_id>/addresses", people.addresses),
    path("api/people/<str:person_id>/addresses/silo", people.address_silo),
    path("api/people/<str:person_id>/addresses/land", people.address_land),
    # Relationships between contacts, on the contact card (rouh/relationships.py).
    path("api/people/<str:person_id>/relationships", relationships_web.relations),
    path("api/people/<str:person_id>/relationships/find", relationships_web.find),
    path("api/settings/profile", profile.settings_profile),
    path("api/settings/profile/password", profile.password),
    path("api/settings/my-card", mycard.settings_my_card),
    path("api/settings/my-card/search", mycard.search),
    path("api/settings/my-card/emails", mycard.emails),
    path("api/settings/my-card/land", mycard.land_emails),
    # Discord, Signal and WhatsApp (`rouh/web/chat_apps.py`, task 98 gap G24).
    path("api/chat-apps/signal/register", chat_apps_web.signal_register),
    path("api/chat-apps/signal/verify", chat_apps_web.signal_verify),
    path("api/chat-apps/<str:app>", chat_apps_web.page),
    path("api/chat-apps/<str:app>/link", chat_apps_web.link),
    path("api/chat-apps/<str:app>/unlink", chat_apps_web.unlink),
    path("hooks/whatsapp", chat_apps_web.whatsapp_hook),
    path("hooks/imessage", chat_apps_web.imessage_hook),
    # Apps: the person's apps, their servers, and setting one up (`rouh/web/apps_hosting.py`).
    path("api/apps", apps_web.listing),
    path("api/apps/check", apps_web.check),
    path("api/apps/add", apps_web.add),
    path("api/apps/agent", apps_web.agent),
    path("api/apps/<int:ident>/edit", apps_web.edit),
    path("api/apps/<int:ident>/remove", apps_web.remove),
    path("api/apps/<int:ident>/do", apps_web.do),
    path("api/apps/commands/<int:ident>", apps_web.command),
    path("api/apps/servers/new", apps_web.server_new),
    path("api/apps/servers/add", apps_web.server_add),
    path("api/apps/servers/<int:ident>/setup", apps_web.server_setup),
    path("api/apps/servers/<int:ident>/check", apps_web.server_check),
    path("api/apps/servers/<int:ident>/remove", apps_web.server_remove),
    path("api/apps/hostinger/token", apps_web.hostinger_token),
    path("api/apps/hostinger/forget", apps_web.hostinger_forget),
    path("api/apps/hostinger/vps", apps_web.hostinger_vps),
    path("api/apps/hostinger/setup", apps_web.hostinger_setup),
    re_path(r"^apps/join/(?P<code>[A-Za-z0-9_-]{20,100})$", apps_web.join),
    path("api/settings/keys", service_keys_web.page),
    path("api/settings/keys/save", service_keys_web.save),
    path("api/settings/keys/check", service_keys_web.check),
    path("api/settings/keys/remove", service_keys_web.remove),
    path("api/settings/telegram-account", telegram_account.settings_telegram_account),
    path("api/settings/telegram-account/code", telegram_account.code),
    path("api/settings/telegram-account/password", telegram_account.password),
    path("api/settings/telegram-account/disconnect", telegram_account.disconnect),

    # --- new mail, handed to Rouh the moment it arrives ------------------------------------
    path("api/settings/mail-alerts", mail_alerts.settings_alerts),
    path("api/settings/mail-alerts/on", mail_alerts.turn_on),
    path("api/settings/mail-alerts/off", mail_alerts.turn_off),
    path("api/settings/mail-alerts/topic", mail_alerts.topic),
    path("settings/mail-alerts/log", mail_alerts.decision_log),
    # Google's Pub/Sub posting a note that an inbox changed. No sign-in: the
    # token is the credential (`gate.py`, `rouh/mail_alerts.py`).
    path("hooks/gmail/<str:token>", mail_alerts.gmail_push),
    # Stripe's events, checked against the signing secret kept for the address.
    path("hooks/stripe/<str:token>", payments.stripe_event),
    # Trusted contacts, and each trusted contact's email as a case Petar
    # decides on (`rouh/web/trusted.py`, `rouh/mail_cases.py`).
    path("api/settings/trusted", trusted.trusted_contacts),
    path("api/settings/trusted/find", trusted.find),
    path("api/settings/grants", trusted.grants_panel),
    path("api/mail/approvals", trusted.approvals),
    path("api/mail/case/<str:key>", trusted.case_api),
    path("mail/not-arrived/<str:key>", not_arrived_web.open_it),
    path("mail/away-after/<str:key>", away_after_web.open_it),
    path("mail/new-number/<str:key>", new_number_web.add_it),
    path("mail/new-address/<str:key>", new_address_web.add_it),
    path("mail/new-company/<str:key>", new_company_web.change_it),
    path("mail/told-address/<str:key>", told_address_web.add_it),
    path("mail/new-title/<str:key>", new_title_web.change_it),
    path("mail/new-address-sig/<str:key>", sig_address_web.add_it),
    path("mail/rouh-invited/<str:key>", rouh_invited_web.put_it_on),
    path("mail/access-asked/<str:key>", access_asked_web.let_in),
    path("mail/comment-asks/<str:key>", comment_asks_web.answer_it),
    path("mail/renewal/<str:key>", renewal_web.open_it),
    path("mail/payment-failed/<str:key>", payment_failed_web.open_it),
    path("mail/bank-changed/<str:key>", bank_changed_web.open_it),
    path("api/try-fit", try_fit_web.pressed),
    path("api/run-head", run_head_web.used),
    path("api/run-tools", run_tools_web.used),
    path("api/newcomer", newcomer_web.used),
    path("api/seen-once", seen_once_web.seen),
    path("api/run-desk", run_desk_web.used),
    path("api/first-steps", first_steps_web.used),
    path("api/run-brief", run_brief_web.used),
    path("api/first-help", first_help_web.used),
    path("api/help-spots", help_spots_web.act),
    path("api/hold-help", hold_help_web.act),
    # Help texts: the owner's own words for each, and every correction (`rouh/web/hold_help.py`).
    path("api/hold-help/texts", hold_help_web.texts),
    path("api/hold-help/corrections", hold_help_web.corrections),
    path("api/hold-help/export", hold_help_web.export),
    path("api/new-owner", new_owner_web.used),
    path("api/build-proof", build_proof_web.used),
    path("api/build-faster", build_faster_web.used),
    path("api/first-week", first_week_web.used),
    path("api/build-flow", build_flow_web.used),
    path("api/build-flow/later", build_flow_web.later),
    path("api/easy-start", easy_start_web.used),
    path("api/easy-start/chat", easy_start_web.chat),
    path("api/easy-start/chat-file", easy_start_web.chat_file),
    path("api/build-more", build_more_web.used),
    path("api/build-more/trouble", build_more_web.trouble),
    path("api/new-here", new_here_web.used),
    path("api/build-quick", build_quick_web.used),
    path("api/build-quick/drop", build_quick_web.drop),
    path("api/build-quick/owner", build_quick_web.owner),
    path("api/build-quick/slow", build_quick_web.slow),
    path("api/first-door", first_door_web.used),
    path("api/chathome", chathome_web.home),
    path("api/build-swift", build_swift_web.used),
    path("api/build-swift/changes", build_swift_web.changes),
    path("api/first-way", first_way_web.used),
    path("api/build-keen", build_keen_web.used),
    path("api/first-ease", first_ease_web.used),
    path("api/build-brisk", build_brisk_web.used),
    path("api/first-calm", first_calm_web.used),
    path("api/build-nimble", build_nimble_web.used),
    path("api/first-glad", first_glad_web.used),
    path("api/build-deft", build_deft_web.used),
    path("api/first-kind", first_kind_web.used),
    path("api/build-sure", build_sure_web.used),
    path("api/first-warm", first_warm_web.used),
    path("api/build-tidy", build_tidy_web.used),
    path("api/first-easy", first_easy_web.used),
    path("api/build-fine", build_fine_web.used),
    path("api/first-fond", first_fond_web.used),
    path("api/build-neat", build_neat_web.used),
    path("api/build-neat/files", build_neat_web.files),
    path("api/first-snug", first_snug_web.used),
    path("api/first-snug/qr", first_snug_web.qr),
    path("api/build-crisp", build_crisp_web.used),
    path("api/build-crisp/genes", build_crisp_web.genes),
    path("api/first-cosy", first_cosy_web.used),
    path("api/build-sharp", build_sharp_web.used),
    path("api/build-sharp/problems", build_sharp_web.problems),
    path("api/build-sharp/changes", build_sharp_web.changes),
    path("api/first-gentle", first_gentle_web.used),
    path("api/first-bright", first_bright_web.used),
    path("api/first-clear", first_clear_web.used),
    path("api/first-steady", first_steady_web.used),
    path("api/first-light", first_light_web.used),
    path("api/first-light/jobs", first_light_web.jobs),
    path("app.webmanifest", first_light_web.manifest),
    path("share-in", first_light_web.share_in),
    path("api/first-found", first_found_web.used),
    path("api/guide-ease", guide_ease_web.used),
    path("api/first-sure", first_sure_web.used),
    path("api/first-ready", first_ready_web.used),
    path("api/first-plain", first_plain_web.used),
    path("api/first-known", first_known_web.used),
    path("api/first-settled", first_settled_web.used),
    path("api/first-settled/page-words", first_settled_web.page_words),
    path("api/first-handy", first_handy_web.used),
    path("api/first-handy/files", first_handy_web.files),
    path("api/first-smooth", first_smooth_web.used),
    path("api/first-exact", first_exact_web.used),
    path("api/first-true", first_true_web.used),
    # Night 85's genes for a newcomer's first hour (`rouh/first_hour.py`).
    path("api/first-hour", first_hour_web.used),
    path("api/first-hour/connections", first_hour_web.connections),
    # Night 86's genes for a newcomer's first hour (`rouh/first_fair.py`).
    path("api/first-fair", first_fair_web.used),
    # Night 87's genes for a newcomer's first hour (`rouh/first_apt.py`).
    path("api/first-apt", first_apt_web.used),
    path("api/first-apt/phone", first_apt_web.phone),
    # Night 88's genes for a newcomer's first hour (`rouh/first_heed.py`).
    path("api/first-heed", first_heed_web.used),
    # Night 89's genes: the files a newcomer has (`rouh/first_files.py`).
    path("api/work-files", files_worked_web.used),
    path("api/work-files/quotes", files_worked_web.quotes),
    path("api/work-files/grid", files_worked_web.grid),
    path("api/work-files/inside", files_worked_web.inside),
    path("api/work-files/inside/file", files_worked_web.inside_file),
    path("api/first-files", first_files_web.used),
    path("api/first-files/facts", first_files_web.facts),
    path("api/first-files/words", first_files_web.words),
    path("api/first-files/given", first_files_web.given),
    path("api/say-plainer", say_plainer_web.pressed),
    path("mail/sign-request/<str:key>", sign_request_web.open_it),
    path("mail/case/<str:key>", trusted.case),
    path("mail/case/<str:key>/trace", trusted.case_trace),
    path("mail/case/<str:key>/request/<int:request_id>", trusted.case_request),
    path("mail/case/<str:key>/ask", trusted.case_ask),
    path("mail/case/<str:key>/file/<str:file_id>", trusted.case_file),
    path("mail/case/<str:key>/file/<str:file_id>/page/<int:page>", trusted.case_file),
    path("mail/case/<str:key>/attachment/<str:part>", trusted.case_attachment),
    path("mail/case/<str:key>/fixes", trusted.case_fixes),
    path("mail/case/<str:key>/state", trusted.case_state),
    path("mail/case/<str:key>/fix/<int:fix_id>/<str:act>", trusted.case_fix),

    # --- every rule Rouh follows: the Rules page (`rouh/web/rules.py`) ------------------
    path("api/rules", rules.page),
    path("api/rules/add", rules.add),
    path("api/rules/edit", rules.edit),
    path("api/rules/delete", rules.delete),
    path("api/rules/enable", rules.enable),
    path("api/rules/switch", rules.switch),
    path("api/rules/group", rules.group),
    path("api/rules/restore", rules.restore),
    path("api/rules/history", rules.history),
    path("api/rules/apply", rules.apply),
    path("api/rules/useful", rules.useful),
    path("api/rules/standard", rules.standard),
    path("api/rules/targets", rules.targets),
    path("api/rules/told", rules.told),
    # --- the person's Vocabulary in Synapse Master: its page (`rouh/web/vocabulary.py`) -------
    path("api/vocabulary", vocabulary.page),
    path("api/vocabulary/add", vocabulary.add),
    path("api/vocabulary/edit", vocabulary.edit),
    path("api/vocabulary/delete", vocabulary.delete),
    # What every agent Rouh starts is told first: the Agent instructions page
    # (`rouh/web/agent_instructions.py`).
    path("api/agent-instructions", agent_instructions_web.page),
    path("api/agent-instructions/add", agent_instructions_web.add),
    path("api/agent-instructions/preview", agent_instructions_web.preview),
    path("api/agent-instructions/issued", agent_instructions_web.issued),
    # Reminders and goals (`rouh/web/clock.py`).
    path("api/reminders", clock.reminders_list),
    path("api/reminders/save", clock.reminders_save),
    path("api/reminders/act", clock.reminders_act),
    path("api/reminders/read", clock.reminders_read),
    path("api/clock", clock.clock_rows),
    path("api/counts", clock.counts),
    path("api/goals", clock.goals_list),
    path("api/goals/save", clock.goals_save),
    path("api/goals/step", clock.goals_step),
    path("api/goals/revise", clock.goals_revise),
    # The heartbeat (`rouh/web/heartbeat.py`).
    path("api/job-requests", views.job_requests),
    path("api/heartbeat", heartbeat.page),
    path("api/heartbeat/act", heartbeat.act),
    path("api/heartbeat/answer", heartbeat.answer_one),
    path("api/heartbeat/approvals", heartbeat.approvals),
    path("api/heartbeat/work", heartbeat.work),
    path("api/heartbeat/beats", heartbeat.beats),
    path("api/heartbeat/beats/<int:ident>", heartbeat.one_beat),
    # Decisions: everything waiting on the person, from every source (`rouh/web/decisions.py`).
    path("api/decisions", decisions.listing),
    path("api/decisions/<int:ident>", decisions.one),
    # By its number, the only name a decision has (`rouh/decision_numbers.py`).
    re_path(r"^api/decisions/at/(?P<ref>\d+)$", decisions.at),
    path("api/decisions/<int:ident>/act", decisions.act),
    re_path(r"^api/decisions/of/(?P<source>[a-z]+)/(?P<source_id>.+)$", decisions.of_source),
    # Your part: the hands-on things only the person can do (`rouh/web/actions.py`).
    path("api/actions", actions_web.listing),
    re_path(r"^api/actions/at/(?P<ref>\d+)$", actions_web.at),
    path("api/actions/<int:ident>/act", actions_web.act),
    # Handholding: the guided way into Rouh (`rouh/web/handholding.py`).
    path("api/handholding", handholding_web.page),
    path("api/handholding/progress", handholding_web.progress),
    # The quests the heartbeat carries (`rouh/web/quests.py`).
    path("api/quests", quests.listing),
    path("api/quests/<int:number>", quests.page),
    path("api/quests/<int:number>/act", quests.act),
    path("api/quests/<int:number>/ledger", quests.ledger),
    # Receipts: every receipt and invoice in the mail, by month (`rouh/web/receipts.py`).
    path("api/receipts", receipts.listing),
    path("api/receipts/zip", receipts.bundle),
    path("api/receipts/file", receipts.one_file),
    # Thoughts: the person's own thoughts, in their words (`rouh/web/thoughts.py`).
    # Notifications: every one ever kept, to find, read, follow and clear (`rouh/web/notifications.py`).
    path("api/notifications", notifications_web.listing),
    path("api/notifications/act", notifications_web.act),
    path("api/notifications/undo", notifications_web.undo),
    path("api/notifications/one", notifications_web.one),
    path("notifications/go/<int:ident>", notifications_web.go),
    path("api/thoughts", thoughts.listing),
    path("api/thoughts/new", thoughts.add),
    path("api/thoughts/<int:ident>", thoughts.one),
    path("api/thoughts/<int:ident>/archive", thoughts.archive),
    path("api/thoughts/<int:ident>/link", thoughts.link),
    path("api/thoughts/<int:ident>/enrich", thoughts.enrich),
    # The box: what the person keeps from the model, sealed (`rouh/web/boxes.py`).
    path("api/box", boxes.listing),
    path("api/box/new", boxes.add),
    path("api/box/<int:ident>", boxes.one),
    path("api/box/<int:ident>/delete", boxes.delete),
    # The dream journal: a document of its own, framed at /dream-journal; open dreams, and locked ones only as sealed
    # text (`rouh/web/dream_journal.py`).
    path("api/dream-journal/page", dream_journal_web.page),
    path("api/dream-journal/drawn/<str:uid>/<str:kind>", dream_journal_web.drawn),
    path("api/dream-journal/ways/add", dream_journal_web.ways_add),
    path("api/dream-journal/ways/remove", dream_journal_web.ways_remove),
    path("api/dream-journal/dream", dream_journal_web.one),
    path("api/dream-journal/state", dream_journal_web.state),
    path("api/dream-journal/dreams", dream_journal_web.dreams),
    path("api/dream-journal/part", dream_journal_web.part),
    path("api/dream-journal/write", dream_journal_web.write),
    path("api/dream-journal/lock", dream_journal_web.lock),
    path("api/dream-journal/unlock", dream_journal_web.unlock),
    path("api/dream-journal/add", dream_journal_web.add),
    path("api/dream-journal/change", dream_journal_web.change),
    path("api/dream-journal/delete", dream_journal_web.delete),
    path("api/dream-journal/draw", dream_journal_web.draw),
    path("api/dream-journal/name", dream_journal_web.name),
    path("api/dream-journal/bring", dream_journal_web.bring),
    path("api/dream-journal/pictures", dream_journal_web.pictures),
    path("api/dream-journal/pictures/choose", dream_journal_web.choose),
    path("api/dream-journal/pictures/delete", dream_journal_web.drop),
    path("api/dream-journal/talk", dream_journal_web.talk),
    path("api/dream-journal/say", dream_journal_web.say),
    path("api/dream-journal/ask", dream_journal_web.ask),
    path("api/dream-journal/keep", dream_journal_web.keep),
    path("api/dream-journal/later", dream_journal_web.later),
    path("api/dream-journal/therapist", dream_journal_web.therapist),
    path("api/dream-journal/therapist/notes", dream_journal_web.therapist_notes),
    path("api/dream-journal/therapist/forget", dream_journal_web.therapist_forget),
    path("api/dream-journal/share", dream_journal_web.share),
    path("api/dream-journal/share/look", dream_journal_web.share_look),
    path("api/dream-journal/share/give", dream_journal_web.share_give),
    path("api/dream-journal/share/paper", dream_journal_web.share_paper),
    path("api/dream-journal/hear", dream_journal_web.hear),
    path("api/dream-journal/settings", dream_journal_web.settings),
    path("api/dream-journal/start", dream_journal_web.start),
    path("api/dream-journal/pin", dream_journal_web.pin),
    path("api/dream-journal/code", dream_journal_web.code),
    path("api/dream-journal/back", dream_journal_web.back),
    path("api/dream-journal/back/challenge", dream_journal_web.back_challenge),
    path("api/dream-journal/back/prove", dream_journal_web.back_prove),
    path("api/dream-journal/erase", dream_journal_web.erase),
    path("api/dream-journal/private/state", dream_journal_web.private_state),
    path("api/dream-journal/private/open", dream_journal_web.private_open),
    path("api/dream-journal/private/close", dream_journal_web.private_close),
    path("api/dream-journal/private/list", dream_journal_web.private_list),
    path("api/dream-journal/private/one", dream_journal_web.private_one),
    path("api/dream-journal/private/gather", dream_journal_web.private_gather),
    path("api/dream-journal/private/sort", dream_journal_web.private_sort),
    path("api/dream-journal/private/back", dream_journal_web.private_back),
    path("api/dream-journal/private/delete", dream_journal_web.private_delete),
    path("api/notion-import/page", notion_import_web.page),
    path("api/notion-import/state", notion_import_web.state),
    path("api/notion-import/plan", notion_import_web.plan),
    path("api/notion-import/pages", notion_import_web.pages),
    path("api/notion-import/read", notion_import_web.read),
    path("api/notion-import/mine", notion_import_web.mine),
    path("api/notion-import/thing", notion_import_web.thing),
    path("api/notion-import/inside", notion_import_web.inside),
    path("api/notion-import/leaf", notion_import_web.leaf),
    path("api/notion-import/five", notion_import_web.five),
    path("api/notion-import/find", notion_import_web.find),
    path("api/notion-import/understand", notion_import_web.understand),
    path("api/notion-import/is", notion_import_web.is_),
    path("api/notion-import/yes", notion_import_web.yes),
    path("api/notion-import/shut", notion_import_web.shut),
    path("api/notion-import/apart", notion_import_web.apart),
    path("api/notion-import/whole", notion_import_web.whole),
    path("api/notion-import/unfix", notion_import_web.unfix),
    path("api/notion-import/picture", notion_import_web.picture),
    path("api/notion-import/pictures", notion_import_web.pictures),
    path("api/notion-import/sealed", notion_import_web.sealed),
    path("api/notion-import/look", notion_import_web.look),
    path("api/notion-import/choose", notion_import_web.choose),
    path("api/notion-import/claude", notion_import_web.claude),
    path("api/notion-import/claude-stop", notion_import_web.claude_stop),
    path("api/notion-import/take", notion_import_web.take),
    path("api/notion-import/put-back", notion_import_web.put_back),
    path("api/notion-import/start", notion_import_web.start),
    path("api/notion-import/undo", notion_import_web.undo),
    path("api/notion-import/again", notion_import_web.again),
    path("api/notion-import/problems", notion_import_web.problems),
    path("api/notion-import/locked", notion_import_web.locked),
    path("api/notion-import/keys", notion_import_web.keys),
    path("api/notion-import/begin", notion_import_web.begin),
    path("api/notion-import/link", notion_import_web.link),
    path("api/notion-import/part", notion_import_web.part),
    path("api/notion-import/finish", notion_import_web.finish),
    path("api/notion-import/lock", notion_import_web.lock),
    path("api/notion-import/free", notion_import_web.free),
    path("api/notion-import/delete", notion_import_web.delete),
    # The watch list: the films and shows the person keeps (`rouh/web/watchlist.py`).
    path("api/watch", watchlist_web.listing),
    path("api/watch/search", watchlist_web.search),
    path("api/watch/tonight", watchlist_web.tonight),
    path("api/watch/new", watchlist_web.add),
    path("api/watch/restore", watchlist_web.restore),
    path("api/watch/<int:number>", watchlist_web.one),
    path("api/watch/<int:number>/tick", watchlist_web.tick),
    path("api/watch/<int:number>/front", watchlist_web.front),
    path("api/watch/<int:number>/again", watchlist_web.again),
    path("api/watch/<int:number>/move", watchlist_web.move),
    path("api/watch/<int:number>/refresh", watchlist_web.refresh),
    path("api/watch/<int:number>/delete", watchlist_web.delete),
    path("api/watch/<int:number>/poster", watchlist_web.poster),
    path("api/watch/<int:number>/where", watchlist_web.where),
    path("api/watch/logo/<str:name>", watchlist_web.logo),
    path("api/watch/people", watchlist_web.people),
    path("api/watch/rouh-for", watchlist_web.rouh_for),
    # A list another person's Rouh shares with this one (`rouh/watch_link.py`, step 202-10).
    path("api/watch/away/<int:aid>", watchlist_web.away),
    path("api/watch/away/<int:aid>/<path:rest>", watchlist_web.away),
    path("api/watch/lists/new", watchlist_web.list_new),
    path("api/watch/lists/<int:list_id>", watchlist_web.list_one),
    path("api/watch/lists/<int:list_id>/<str:act>", watchlist_web.list_one),
    # Payments: the card vault and Stripe (`rouh/web/payments.py`).
    path("api/settings/services", services.page),
    path("api/settings/services/state", services.state),
    path("api/settings/services/delete", services.delete),
    # Anatomy's status board: what needs attention in each of its groups (`rouh/web/anatomy.py`).
    path("api/anatomy", anatomy_web.board),
    # Anatomy, Meta, What Rouh keeps and runs (`rouh/web/lean.py`, `rouh/lean.py`).
    path("api/anatomy/keeps", lean_web.page),
    path("api/anatomy/keeps/default", lean_web.default),
    path("api/anatomy/keeps/confirm", lean_web.confirm),
    path("api/anatomy/keeps/preset", lean_web.preset),
    # Anatomy, Meta, Copy off this machine (`rouh/web/backups.py`, `rouh/offsite_setup.py`).
    path("api/anatomy/backups", backups_web.page),
    path("api/anatomy/backups/password", backups_web.password),
    path("api/anatomy/backups/saved", backups_web.saved),
    path("api/anatomy/backups/send", backups_web.send),
    path("api/anatomy/backups/stop", backups_web.stop),
    path("api/anatomy/backups/secret", backups_web.secret),
    path("api/anatomy/backups/ask", backups_web.ask),
    # Anatomy, Behaviour, Permission gates (`rouh/web/gates.py`, `rouh/gates.py`).
    path("api/anatomy/gates", gates_web.page),
    # Anatomy, Behaviour, Permissions: the mode switch and What Rouh did (`rouh/web/permissions.py`).
    path("api/permissions", permissions_web.page),
    path("api/permissions/undo", permissions_web.undo),
    path("api/permissions/intro", permissions_web.intro),
    path("api/permissions/browser", permissions_web.browser),
    path("api/permissions/host", permissions_web.host),
    path("api/settings/stats", stats.page),
    path("api/settings/stats/events", stats.event_log),
    path("api/nav/tap", stats.tap),
    path("api/events", stats.take),
    path("api/payments", payments.page),
    path("api/payments/card", payments.card),
    path("api/payments/card/delete", payments.card_delete),
    path("api/payments/card/silo", payments.card_silo),
    path("api/payments/card/caps", payments.card_caps),
    path("api/payments/card/entity", payments.card_entity),
    path("api/payments/entity", payments.entity),
    path("api/payments/entity/delete", payments.entity_delete),
    path("api/payments/charge/void", payments.charge_void),
    path("api/payments/charge/paid", payments.charge_paid),
    path("api/payments/stripe", payments.stripe_key),
    path("api/payments/stripe/delete", payments.stripe_delete),
    path("api/payments/webhook", payments.webhook),
    path("api/payments/issuing", payments.issuing),
    # Shipping options in the person's favourite order (`rouh/web/shipping.py`).
    path("api/shipping", shipping.page),
    path("api/shipping/option", shipping.option),
    path("api/shipping/option/delete", shipping.option_delete),
    path("api/shipping/option/active", shipping.option_active),
    path("api/shipping/order", shipping.order),
    path("api/shipping/move", shipping.move),
    path("api/shipping/situation", shipping.situation),
    path("api/shipping/situation/delete", shipping.situation_delete),
    path("api/shipping/recipient", shipping.recipient),
    # Sign-ups the person authorized the live browser to make (`rouh/web/signups.py`).
    path("api/settings/signups", signups.page),
    path("api/settings/signups/allow", signups.allow),
    path("api/settings/signups/password", signups.password),
    path("api/settings/signups/withdraw", signups.withdraw),
    # The emails the person changed before Send, recorded (`rouh/web/draftedits.py`).
    path("api/settings/draft-edits", draftedits.page),
    path("api/settings/chief-of-staff", chief_of_staff.page),
    # What the owner thought of a drafted message, for the drafter alone (`rouh/chief_of_staff.py`).
    path("api/chief-of-staff/feedback", chief_of_staff.feedback),
    path("api/chief-of-staff/correct", chief_of_staff.correct),
    # Stop, or a press on the draft: it is the owner's to send.
    path("api/chief-of-staff/hold", chief_of_staff.hold),
    # Cloudflare's API tokens, one a zone, typed in and sealed (`rouh/web/cloudflare.py`).
    # Meta, Changes: this Rouh's code, its undo points and its protected core (`rouh/web/everychange.py`).
    path("api/settings/changes", changes_web.page),
    path("api/settings/changes/undo", changes_web.undo),
    # Rouh's updates: ride along, update when pressed, or its own path (`rouh/code_update.py`).
    path("api/settings/updates", changes_web.updates),
    path("api/settings/updates/mode", changes_web.updates_mode),
    path("api/settings/updates/now", changes_web.updates_now),
    path("api/settings/updates/unstuck", changes_web.updates_unstuck),
    path("api/settings/updates/details", changes_web.updates_details),
    # Connections, Phone: the address on the relay, on or off, and the phone's sign-in (`rouh/web/relay.py`).
    path("api/settings/phone", relay_web.page),
    path("api/settings/phone/on", relay_web.turn_on),
    path("api/settings/phone/off", relay_web.turn_off),
    path("api/settings/phone/claim", relay_web.claim),
    path("api/settings/phone/signin", relay_web.signin),
    path("api/settings/phone/name", relay_web.name),
    path("api/settings/phone/names", relay_web.names),
    path("api/settings/cloudflare", cloudflare.page),
    path("api/settings/cloudflare/token", cloudflare.token),
    path("api/settings/cloudflare/check", cloudflare.check),
    path("api/settings/cloudflare/remove", cloudflare.remove),
    path("api/settings/cloudflare/zone", cloudflare.zone),
    path("api/settings/cloudflare/zone/forget", cloudflare.zone_forget),
    # Rouh's own Slack app: its three tokens, typed in and sealed (`rouh/web/slack.py`).
    path("api/settings/slack", slack_web.page),
    path("api/settings/slack/tokens", slack_web.tokens),
    path("api/settings/slack/check", slack_web.check),
    path("api/settings/slack/remove", slack_web.remove),
    # Philips Hue through its cloud: the organisation's Hue app, and each person's sign-in to
    # their own Hue account and its bridge (`rouh/web/hue.py`).
    path("api/settings/hue", hue_web.page),
    path("api/settings/hue/app", hue_web.save_app),
    path("api/settings/hue/app/remove", hue_web.remove_app),
    path("api/settings/hue/check", hue_web.check),
    path("api/settings/hue/link", hue_web.link),
    path("api/settings/hue/disconnect", hue_web.disconnect),
    path("auth/hue/start", hue_web.start),
    path("auth/hue/callback", hue_web.callback),
    # Microsoft Teams through Microsoft Graph: the organisation's Microsoft app and each person's
    # own Microsoft 365 sign-in (`rouh/web/teams.py`).
    path("api/settings/teams", teams_web.page),
    path("api/settings/teams/app", teams_web.save_app),
    path("api/settings/teams/app/remove", teams_web.remove_app),
    path("api/settings/teams/check", teams_web.check),
    path("api/settings/teams/disconnect", teams_web.disconnect),
    path("auth/teams/start", teams_web.start),
    path("auth/teams/callback", teams_web.callback),
    # Rouh Phone: rented voice from several vendors, the call brain Rouh's own (`rouh/calls/`,
    # `rouh/web/calls.py`). The hooks check the vendor's signature; the brain its own secret.
    path("api/settings/calls", gene_here("phone-calls")(calls_web.settings_page)),
    path("api/settings/calls/call", gene_here("phone-calls")(calls_web.call)),
    path("api/settings/calls/recording", gene_here("phone-calls")(calls_web.recording)),
    path("api/settings/calls/setup", gene_here("phone-calls")(calls_web.save)),
    path("api/settings/calls/check", gene_here("phone-calls")(calls_web.check)),
    path("api/settings/calls/number", gene_here("phone-calls")(calls_web.number)),
    path("api/settings/calls/lab", gene_here("phone-calls")(calls_web.lab_call)),
    path("hooks/phone/twilio/voice", gene_here("phone-calls")(calls_web.twilio_voice)),
    path("hooks/phone/twilio/status", gene_here("phone-calls")(calls_web.twilio_status)),
    path("hooks/phone/twilio/relay-end", gene_here("phone-calls")(calls_web.twilio_relay_end)),
    path("hooks/phone/twilio/whisper", gene_here("phone-calls")(calls_web.twilio_whisper)),
    path("phone/brain/v1/chat/completions", gene_here("phone-calls")(calls_web.brain_completions)),
    # A Dreame robot vacuum through the Dreamehome cloud: each person's own Dreamehome account, and
    # the robot for the Home page (`rouh/web/dreame.py`).
    path("api/settings/dreame", dreame_web.page),
    path("api/settings/dreame/connect", dreame_web.connect),
    path("api/settings/dreame/check", dreame_web.check),
    path("api/settings/dreame/answer", dreame_web.answer_check),
    path("api/settings/dreame/cancel", dreame_web.cancel),
    path("api/settings/dreame/disconnect", dreame_web.disconnect),
    path("api/home/vacuum", dreame_web.vacuum),
    # MCP servers: each person's own, tested, kept sealed and opened live (`rouh/web/mcp.py`).
    path("api/settings/mcp", mcp_web.page),
    path("api/settings/mcp/test", mcp_web.test),
    path("api/settings/mcp/save", mcp_web.save),
    path("api/settings/mcp/check", mcp_web.check),
    path("api/settings/mcp/enabled", mcp_web.enabled),
    path("api/settings/mcp/ask-first", mcp_web.ask_first),
    path("api/settings/mcp/remove", mcp_web.remove),
    # Add another, in each category of Connections (`rouh/web/new_connection.py`).
    path("api/settings/new-connection", new_connection_web.endpoint),
    # Skills from ClawHub and the Hermes Skills Hub: searched, checked, installed, removed (`rouh/web/skills.py`).
    path("api/settings/skills", skills_web.page),
    path("api/settings/skills/search", skills_web.search),
    path("api/settings/skills/look", skills_web.look),
    path("api/settings/skills/install", skills_web.install),
    path("api/settings/skills/remove", skills_web.remove),
    path("api/settings/skills/restore", skills_web.restore),
    path("api/settings/skills/find", skills_web.find),
    path("api/settings/skills/build", skills_web.build),
    path("api/settings/skills/rebuild", skills_web.rebuild),
    path("api/settings/skills/report", skills_web.report),
    path("api/settings/skills/offer", skills_web.offer),
    # The Home page's lights: the whole home, and one press (`rouh/web/home.py`).
    path("api/home/lights", home_web.lights),
    # Music: the owner's Spotify, through its Web API, with the sign-in's way there and back (`rouh/web/music.py`).
    # Rouh's own address on rouhmail.com, in Settings, and rouh.land's nudge that mail waits (`rouh/web/rouhmail.py`).
    path("api/settings/rouh-address", rouhmail_web.page),
    path("api/settings/rouh-address/check", rouhmail_web.check),
    path("api/settings/rouh-address/name/look", rouhmail_web.look),
    path("api/settings/rouh-address/name", rouhmail_web.choose),
    path("api/settings/rouh-address/plan", rouhmail_web.plan),
    path("api/settings/rouh-address/key", rouhmail_web.key),
    path("api/settings/rouh-address/restore", rouhmail_web.restore),
    path("api/rouhmail/wake", rouhmail_web.wake),
    # Rmail, the inbox of that address (`rouh/web/rmail.py`).
    path("api/rmail", rmail_web.listing),
    path("api/rmail/threads", rmail_web.threads),
    path("api/rmail/act", rmail_web.act),
    path("api/rmail/sender", rmail_web.sender),
    path("api/rmail/reply", rmail_web.reply),
    path("api/rmail/write", rmail_web.write),
    path("api/rmail/file/<int:message>/<int:part>", rmail_web.file),
    # Ideas: things Rouh can do for the person, and the ones they hid (`rouh/web/ideas.py`).
    path("api/ideas", ideas_web.page),
    path("api/ideas/hidden", ideas_web.hidden),
    # Travel: a packing list for each trip (`rouh/web/travel.py`).
    path("api/travel", travel_web.page),
    path("api/travel/list", travel_web.whole),
    re_path(r"^api/travel/read/(?P<key>[0-9a-f]{16})$", travel_web.told),
    path("api/travel/thing/<int:number>", travel_web.thing),
    path("api/travel/people", travel_share_web.people),
    path("api/travel/<int:number>", travel_web.one),
    path("api/travel/<int:number>/people", travel_share_web.party),
    re_path(r"^api/travel/(?P<number>[0-9]{1,9})/(?P<rest>with/[0-9]{1,12}|see/[a-z0-9]{1,24}|half/[a-z0-9/]{1,60}|leave)$", travel_share_web.own),
    re_path(r"^api/travel/(?P<number>[0-9]{1,9})/poster/(?P<shape>tall|wide)$", travel_web.poster),
    # Birthdays and name days: ready messages and present ideas (`rouh/web/greetings.py`).
    path("api/greetings", greetings_web.page),
    path("api/greetings/people", greetings_web.people),
    path("api/greetings/find", greetings_web.find),
    path("api/greetings/person", greetings_web.person),
    path("api/greetings/<int:number>", greetings_web.one),
    path("api/greetings/picture/<str:name>", greetings_web.picture),
    path("api/music", music_web.music),
    path("api/music/queue", music_web.queue),
    path("api/music/search", music_web.search),
    path("api/music/playlists", music_web.playlists),
    path("api/music/playlist", music_web.playlist),
    path("api/music/cover", music_web.cover),
    path("api/music/app", music_web.save_app),
    path("api/music/disconnect", music_web.disconnect),
    path("auth/spotify/start", music_web.start),
    path("auth/spotify/callback", music_web.callback),
    # Sign in with Shop, for buying through Shop MCP inside Rouh, by way of Rouh's relay (`rouh/web/shop.py`).
    path("auth/shop/start", shop_web.start),
    path("auth/shop/callback", shop_web.callback),
    path("api/shop/disconnect", shop_web.disconnect),
    # The account's silos and the source rules that label things with them (`rouh/web/silos.py`).
    path("api/settings/silos", silos_web.page),
    path("api/settings/silos/add", silos_web.add),
    path("api/settings/silos/change", silos_web.change),
    path("api/settings/silos/move", silos_web.move),
    path("api/settings/silos/remove", silos_web.remove),
    path("api/settings/silos/rule", silos_web.rule),
    # Shared genes from a registry, and the lab they arrive in (`rouh/web/genes.py`).
    path("api/settings/genes", genes_web.page),
    path("api/settings/genes/registry", gene_here("genes", reads=True)(genes_web.registry)),
    path("api/settings/genes/registry/forget", gene_here("genes")(genes_web.registry_forget)),
    path("api/settings/genes/check", gene_here("genes")(genes_web.check)),
    path("api/settings/genes/install", gene_here("genes")(genes_web.install)),
    path("api/settings/genes/switch", gene_here("genes")(genes_web.switch)),
    path("api/settings/genes/update", gene_here("genes")(genes_web.update)),
    path("api/settings/genes/remove", gene_here("genes")(genes_web.remove)),
    path("api/settings/genes/lab", genes_web.lab),
    path("api/settings/genes/file", genes_web.file),
    path("api/settings/genes/nav", genes_web.nav),
    # The morning brief (`rouh/web/brief.py`).
    path("api/brief", brief.brief_today),
    path("api/brief/make", brief.brief_make),
    path("api/brief/one-thing", brief.brief_one_thing),
    path("api/brief/refactoring/<int:number>/undo", brief.brief_refactor_undo),
    path("api/brief/event", brief.brief_event),
    path("api/brief/contacts", brief.brief_contacts),
    path("api/brief/birthday/link", brief.brief_birthday_link),
    path("api/brief/event/answer", brief.brief_event_answer),
    path("api/brief/event/prep", brief.brief_event_prep),
    path("api/brief/event/raise", brief.brief_event_raise),
    path("api/brief/event/raise/correct", brief.brief_event_raise_correct),
    path("api/brief/calendar", brief.brief_calendar),
    path("api/brief/past", brief.brief_past),
    path("api/brief/history/topics", brief.brief_history_topics),
    path("api/brief/slack/dismiss", brief.brief_slack_dismiss),
    path("api/brief/owed", brief.brief_owed),
    path("api/brief/no_notes", brief.brief_no_notes),
    path("api/brief/others_changed", brief.brief_others_changed),
    path("api/brief/shared_with_you", brief.brief_shared_with_you),
    path("api/brief/not_opened", brief.brief_not_opened),
    path("api/brief/new_comments", brief.brief_new_comments),
    path("api/brief/talk_deck", brief.brief_talk_deck),
    path("api/brief/not_handed", brief.brief_not_handed),
    path("api/brief/task_dates", brief.brief_task_dates),
    path("api/brief/my_word", brief.brief_my_word),
    path("api/brief/answer_waiting", brief.brief_answer_waiting),
    path("api/brief/flight_open", brief.brief_flight_open),
    path("api/brief/invite_missing", brief.brief_invite_missing),
    path("api/brief/no_place", brief.brief_no_place),
    path("api/brief/not_said_yes", brief.brief_not_said_yes),
    path("api/brief/not_answered", brief.brief_not_answered),
    path("api/brief/gone_quiet", brief.brief_gone_quiet),
    path("api/brief/raise_attached", brief.brief_raise_attached),
    path("api/brief/next_meeting", brief.brief_next_meeting),
    path("api/brief/day/<str:day>", brief.brief_day),
    path("api/settings/brief", brief.settings_brief),
    # Rouh offline: this device's copy, a part at a time, and the one outbox (`rouh/web/offline.py`).
    path("api/offline/pack/<str:part>", offline.pack),
    path("api/offline/outbox", offline.outbox),
    # A task's status and summary from outside Rouh, with a key (`rouh/web/taskapi.py`).
    path("api/task", taskapi.api_task),

    # --- this machine's own callers --------------------------------------------------
    path("internal/crew-event", views.crew_event),
    path("internal/outbox", views.outbox_note),
    path("internal/nightly", views.nightly_tool),
    path("internal/casefix", views.case_fix_tool),
    path("internal/refactoring", views.refactor_tool),
    path("internal/codeupdate", views.code_update_tool),
    path("internal/synapse-night", views.synapse_night_tool),
    path("internal/jobtools", views.job_tools_tool),
    # A job's Claude Code on a model of your own server (`rouh/local_runs.py`).
    path("internal/localmodel/<path:rest>", views.local_model_messages),
    path("internal/task", taskapi.internal_task),
    # The list of files, for a job, a run or a terminal (`rouh/web/filesapi.py`, `bin/rouh-files`).
    path("internal/files", filesapi.internal_files),
    path("internal/incubator", incubator_web.internal),
    path("internal/trials", trials_web.internal),
    path("internal/objecttree", objecttreeapi.internal_objecttree),
    path("internal/agent-instructions", agent_instructions_web.internal),
    path("internal/run-hardware", agent_instructions_web.internal_hardware),
    path("internal/boxes/collect", boxes.collect),
    path("internal/boxes/shredded", boxes.shredded),
    path("internal/wipe-test-jobs", views.wipe_test_jobs),
    path("internal/phone", phoneapi.internal_phone),

    # --- managing accounts ----------------------------------------------------------------
    path("admin/", admin.site.urls),

    # --- the one page, at every address it is drawn at --------------------------------
    path("", views.index),
    path("one/", views.index),
    # The one program's own pages, through Rouh, where no nginx sends them to it (the containers,
    # `rouh/onebridge.py`); 404 where it is not set up, which nginx never lets reach here anyway.
    re_path(r"^one/(?P<rest>.+)$", onebridge.http),
    path(addressing.BROWSER.lstrip("/"), views.index),
    path(addressing.BROWSER.lstrip("/") + "/", browser_with_a_slash),
    path(addressing.WEB.lstrip("/"), views.index),
    path(addressing.CLOCKWORK.lstrip("/"), views.index),
    # Clockwork's address until 8 October 2026, which links on phones and in chats still name.
    path(addressing.REMINDERS_OLD.lstrip("/"), clockwork_old_address),
    path(addressing.GOALS.lstrip("/"), views.index),
    # Feedback: the page with its panel open, and All feedback; and Gene therapy's address.
    path(addressing.FEEDBACK.lstrip("/"), views.index),
    path(addressing.FEEDBACK_MINE.lstrip("/"), views.index),
    path(addressing.GENE_THERAPY_OLD.lstrip("/"), gene_therapy_old_address),
    re_path(r"^" + addressing.GENE_THERAPY_OLD.lstrip("/") + r"/(?P<rest>.+)$", gene_therapy_old_address),
    path(addressing.CONTROL.lstrip("/"), views.index),
    path(addressing.SYNAPSE.lstrip("/"), views.index),
    re_path(r"^" + addressing.SYNAPSE.lstrip("/") + r"/[0-9a-f-]{36}$", views.index),
    # The attempts to make Synapse better, and one of them (`rouh/synapse/improvements.py`).
    re_path(r"^" + addressing.SYNAPSE.lstrip("/") + r"/improvements(/\d+)?$", views.index),
    # The person's Vocabulary (`rouh/vocabulary.py`, `rouh/web/vocabulary.py`).
    re_path(r"^" + addressing.SYNAPSE.lstrip("/") + r"/vocabulary$", views.index),
    # A dataset's Dreams page, one night on it, and what waits (`rouh/synapse/dreaming.py`).
    re_path(r"^" + addressing.SYNAPSE.lstrip("/") + r"/[0-9a-f-]{36}/dreams(?:/(?:\d+|waiting))?$", views.index),
    # Metabolism, every run, on its everyday work or its mutations, and its address
    # while it was Runs.
    path(addressing.METABOLISM.lstrip("/"), views.index),
    re_path(r"^" + addressing.METABOLISM.lstrip("/") + r"/(?:everyday|mutations|chats)$", views.index),
    path(addressing.RUNS_OLD.lstrip("/"), metabolism_old_address),
    re_path(r"^" + addressing.RUNS_OLD.lstrip("/") + r"/(?P<tab>everyday|mutations)$",
            metabolism_old_address),
    path(addressing.BRIEF.lstrip("/"), views.index),
    # Every brief kept, and one of them by its day (`rouh/web/brief.py`).
    re_path(r"^" + addressing.BRIEF.lstrip("/") + r"/(?:past|\d{4}-\d{2}-\d{2})$", views.index),
    path(addressing.HEARTBEAT.lstrip("/"), anatomy_web.old_address),
    path(addressing.QUESTS.lstrip("/"), views.index),
    path(addressing.DECISIONS.lstrip("/"), views.index),
    # One in focus, by its number (`rouh/decision_numbers.py`).
    re_path(r"^" + addressing.DECISIONS.lstrip("/") + r"/\d+$", views.index),
    # Your part, and one action by its number (`rouh/actions.py`).
    path(addressing.ACTIONS.lstrip("/"), views.index),
    re_path(r"^" + addressing.ACTIONS.lstrip("/") + r"/\d+$", views.index),
    # The Guide, and one of its lessons (`rouh/handholding.py`); and every address from while it
    # was Handholding, sent on to the same place under /guide.
    path(addressing.GUIDE.lstrip("/"), views.index),
    re_path(r"^" + addressing.GUIDE.lstrip("/") + r"/(?P<page>[a-z0-9-]+)$", handholding_web.address),
    re_path(r"^" + addressing.GUIDE.lstrip("/") + r"/(?P<page>[a-z0-9-]+)/(?P<lesson>[a-z0-9-]+)$",
            handholding_web.lesson_address),
    re_path(r"^" + addressing.HANDHOLDING.lstrip("/") + r"(?P<rest>(?:/[a-z0-9-]+){0,2})/?$",
            handholding_web.old_address),
    re_path(r"^" + addressing.QUESTS.lstrip("/") + r"/\d+$", views.index),
    path(addressing.RECEIPTS.lstrip("/"), views.index),
    path(addressing.APPS.lstrip("/"), views.index),
    # One app, setting up a server, the moving plan and adding an app, each its own address
    # (designs/apps/ia.md), so a notice about one app opens it.
    re_path(r"^" + addressing.APPS.lstrip("/") + r"/(?P<rest>[a-z0-9-]{1,40})$", views.index),
    path(addressing.HOME.lstrip("/"), views.index),
    path(addressing.MUSIC.lstrip("/"), views.index),
    path(addressing.DREAM_JOURNAL.lstrip("/"), views.index),
    path(addressing.NOTION.lstrip("/"), views.index),
    # Rmail, and every list, conversation and sender in it, which its page reads out of the address.
    re_path(r"^" + addressing.RMAIL.lstrip("/") + r"(?:/(?P<rest>[a-z-]{1,20}(?:/.{0,400})?))?$", views.index),
    # Travel (the trips ahead), one trip, its door list, past trips, a new trip and the master list (`rouh/travel.py`).
    path(addressing.TRAVEL.lstrip("/"), views.index),
    re_path(r"^" + addressing.TRAVEL.lstrip("/") + r"/(?:[1-9][0-9]{0,8}(?:/door|/with/(?:[0-9]{1,12}|all)|/see/[a-z0-9]{1,24})?|new|list(?:/[0-9]{1,12})?|past|trips)$", views.index),
    # Birthdays and name days, one person's day, and who Rouh writes for (`rouh/greetings.py`).
    path(addressing.BIRTHDAYS.lstrip("/"), views.index),
    re_path(r"^" + addressing.BIRTHDAYS.lstrip("/") + r"/(?:[1-9][0-9]{0,8}|people)$", views.index),
    # Ideas, and the page with one idea's sheet open (`rouh/web/ideas.py`).
    path(addressing.IDEAS.lstrip("/"), views.index),
    re_path(r"^" + addressing.IDEAS.lstrip("/") + r"/(?P<idea>[a-z0-9-]{1,60})$", ideas_web.address),
    path(addressing.AGENT_INSTRUCTIONS.lstrip("/"), views.index),
    # The Rules page, and one of its groups or its What Rouh was told (`addressing.RULES`).
    path(addressing.RULES.lstrip("/"), views.index),
    re_path(r"^" + addressing.RULES.lstrip("/") + r"/[a-z]{2,20}$", views.index),
    path(addressing.MAIL_APPROVALS.lstrip("/"), views.index),
    # A task's or a step's sources, by its folder; with none, the task browser.
    path(addressing.SOURCES.lstrip("/"), sources_without_a_task),
    re_path(r"^" + addressing.SOURCES.lstrip("/") + r"/(?P<rest>.+)$", views.index),
    # Evolution's three pages: Parameters; Mutations, its views and one gene (with the old views'
    # and the morning deck's addresses, which the page sends on); and the Gene Pool and one family
    # of it. And Mutations' address while it was the
    # Gene library, with the Pool one of its views, sent on to where each is now.
    path(addressing.EVOLUTION.lstrip("/"), views.index),
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/(?:tuning|mutations|pool|incubator|nightly|testing|testing/problems|built|built/\d{4}-\d{2})$", views.index),
    # Testing's address while it was called Trials, until 22 November 2026: every page of it sent on.
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/trials(?P<rest>/.*)?$", evolution_trials_old_address),
    # Tuning's address while it was called Parameters, until 21 November 2026.
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/parameters/?$", evolution_tuning_old_address),
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/testing/(?:\d{1,6}|(?:job|journey|jobs)/\d{1,6}|problem/\d{1,6}|testers|testers/new"
            r"|tester/[a-z0-9]{1,40}(?:/edit)?|teams|team/[a-z0-9-]{1,40}|how)$", views.index),
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/incubator/(?:INC-)?\d{1,6}$", views.index),
    re_path(r"^" + addressing.EVOLUTION.lstrip("/")
            + r"/mutations/(?:changes|new|trial|passed|failed|unused|month|genome|out|review|rouh|off|rejected|week|deck|log|log/\d+"
            + r"|gene/\d+(?:/(?:essence|trial|versions|history|card|mutations|decisions|questions|learning))?)$",
            views.index),
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/pool/(?:[0-9a-f]{1,16}|yours|yours/\d+|outgoing|outgoing/\d+|incoming|find)$", views.index),
    re_path(r"^" + addressing.EVOLUTION.lstrip("/") + r"/library(?P<rest>/.*)?$",
            evolution_library_old_address),
    path(addressing.THOUGHTS.lstrip("/"), views.index),
    path(addressing.NOTIFICATIONS.lstrip("/"), views.index),
    path(addressing.BOX.lstrip("/"), views.index),
    # One box in focus, by its number.
    re_path(r"^" + addressing.BOX.lstrip("/") + r"/\d+$", views.index),
    # The watch list, and one title on it by its number.
    path(addressing.WATCH.lstrip("/"), views.index),
    re_path(r"^" + addressing.WATCH.lstrip("/") + r"/\d+$", views.index),
    # A list another person's Rouh shares, and one title on it: /watch/a<list>, /watch/a<list>-<number> (step 202-10).
    re_path(r"^" + addressing.WATCH.lstrip("/") + r"/a\d+(-\d+)?$", views.index),
    # One thought in focus, by its number.
    re_path(r"^" + addressing.THOUGHTS.lstrip("/") + r"/\d+$", views.index),
    path(addressing.OFFLINE.lstrip("/"), views.index),
    # A quest's page by its record, as long-running work was addressed for its first day.
    path(addressing.WORK.lstrip("/") + "/<int:ident>", quests.old_address),
    # Anatomy (`rouh/web/anatomy.py`): its status board, each of its groups' pages, and a
    # section of one, the page scrolled to it, all from the gene manifests (`genes.anatomy`).
    # A section moved to another group has no old address (`genes.MOVED`), with one exception:
    # rouh.land's own return address, which rouh.land's site has written into it
    # (`addressing.ROUH_LAND_RETURN`), answered only when rouh.land sends a code back on it.
    path(addressing.ROUH_LAND_RETURN.lstrip("/"), anatomy_web.rouh_land_return),
    path(addressing.ANATOMY.lstrip("/"), views.index),
    re_path(r"^" + addressing.ANATOMY.lstrip("/") + r"/(?:" + "|".join(genes.ANATOMY_IDS) + r")$", views.index),
    *[path(_section(name), views.index) for name in genes.SECTIONS],
    # A section that is a page outside Anatomy now (`genes.WENT`): its old address lands on that page.
    *[path(f"{addressing.ANATOMY.lstrip('/')}/{group}/{name}", anatomy_web.old_address, {"rest": name})
      for name, (group, _) in genes.WENT.items()],
    # Services was Meta's for a day, until 15 October 2026, when Petar put it in Money beside
    # Payments: a link from that day lands where it is now.
    path(addressing.ANATOMY.lstrip("/") + "/meta/services", anatomy_web.old_address, {"rest": "services"}),
    # Rmail was a group of its own from 24 to 26 December 2026; it is a connection now.
    path(addressing.ANATOMY.lstrip("/") + "/rouh-mail", anatomy_web.old_address, {"rest": "rouh-address"}),
    path(addressing.ANATOMY.lstrip("/") + "/rouh-mail/rouh-address", anatomy_web.old_address, {"rest": "rouh-address"}),
    # One AI company's page, its plan and its key (`rouh/ai_companies.py`).
    re_path(r"^" + _section("ai") + r"/(?:" + "|".join(ai_companies.IDS) + r")$", views.index),
    # Mini Me was Chief of Staff for a few hours of 25 December 2026, and reports of that day link to it.
    path(addressing.ANATOMY.lstrip("/") + "/behaviour/chief-of-staff", anatomy_web.old_address, {"rest": "mini-me"}),
    # Robot was in Connections for a few hours of 26 December 2026, and reports of that day link to it.
    path(addressing.ANATOMY.lstrip("/") + "/connections/robot", anatomy_web.old_address, {"rest": "robot-setup"}),
    # One trusted contact, opened from the list in its section, or the grants they can be given.
    re_path(r"^" + _section("trusted-contacts") + r"/(?:\d+|grants)$", views.index),
    # The beats filtered to one piece of work, or to the heartbeat's own.
    re_path(r"^" + _section("beats") + r"/(?:\d+|heartbeat)$", views.index),
    # The heartbeat's settings, a view of its own beside Today and the beats (`heartbeatpage.js`).
    path(_section("heartbeat") + "/settings", views.index),
    # Add another, from one category of Connections (`addconnectionpage.js`).
    re_path(r"^" + _section("add") + r"/[a-z]{2,20}$", views.index),
    # Stats' Event log tab (`statspage.js`).
    path(_section("stats") + "/events", views.index),
    # One shared gene's page, by its registry id, <publisher>/<name> (`genespage.js`).
    re_path(r"^" + _section("gene-pool") + r"/[a-z0-9][a-z0-9_-]{0,62}/[a-z][a-z0-9-]{1,62}$", views.index),
    # Settings' addresses until 14 October 2026, and the heartbeat's own for a day before that,
    # each sent on to the section it named (`anatomy.old_address`).
    path(addressing.SETTINGS.lstrip("/"), anatomy_web.old_address),
    re_path(r"^" + addressing.SETTINGS.lstrip("/") + r"/(?P<rest>.+)$", anatomy_web.old_address),
    *[re_path(r"^" + kind + r"/(?P<rest>.*)$", views.index) for kind in addressing.KINDS],
]
