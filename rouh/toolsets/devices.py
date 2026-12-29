"""The registry's tools for the things the person owns: the lights, the phone, the Mac, the music, the projector's wall
and the robot vacuum.

`DeviceTools` is one of the parts `ToolRegistry` (`rouh/tools.py`) is made of. `_device_tools` and `_home_tools`
declare its tools through the registry's `_own`, called in the registry's own order (`ToolRegistry._build`), and the
handlers they run follow. Each asks the module that speaks to the device and boxes what the device said.
"""
from __future__ import annotations

import asyncio

from .. import untrusted


class DeviceTools:
    """Tools for the person's lights, phone, Mac, music, projector and vacuum."""

    def _device_tools(self) -> None:
        """The Hue lights, the paired phone and the Mac."""
        # Philips Hue through its cloud (`rouh/hue.py`). Petar, 16 October 2026: "can you build the
        # cloud integration". Lights are low risk: changed at once, with no confirmation, and only
        # what changed said back.
        self._own(
            "hue",
            "‹Owner›'s Philips Hue lights at home, through the Hue cloud. Changes happen at once and "
            "need no confirmation; say back only what changed, in a few words. list: every room and "
            "zone with its lights, their state and their scenes, and the lights in no room. set "
            "(target, and any of on, brightness, colour, kelvin, transition): one light, room or zone, "
            "by name as ‹he› says it - 'living room', 'the lamp in the bedroom'; a room or a zone changes "
            "all its lights at once. brightness is 0 to 100 (0 is off); colour is a name such as red, "
            "warm white or blue, or a hex code such as #ff8800; kelvin is a colour temperature such as "
            "2700; transition is seconds. scene (scene, and target for its room or zone): activate a "
            "scene by name. all_off: every light off. When a name fits more than one thing the answer "
            "lists them: ask ‹him› which, never guess. If it says Hue is not connected or has lapsed, "
            "tell ‹him› to press Connect in Settings, Connections, Philips Hue.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["list", "set", "scene", "all_off"]},
                "target": {"type": "string",
                           "description": "For set: the light, room or zone, as said. For scene: its "
                                          "room or zone, when more than one has a scene of that name."},
                "on": {"type": "boolean", "description": "For set: true for on, false for off."},
                "brightness": {"type": "number", "description": "For set: 0 to 100 percent."},
                "colour": {"type": "string",
                           "description": "For set: a colour by name or hex, or a white by name."},
                "kelvin": {"type": "number", "description": "For set: colour temperature, such as 2700."},
                "scene": {"type": "string", "description": "For scene: the scene's name."},
                "transition": {"type": "number", "description": "Seconds to fade over (set, scene, all_off)."},
            }, "required": ["action"]},
            self._hue, area="home",
            brief="Philips Hue: lights, rooms, zones, colour, scenes, all off",
        )

        # The person's paired iPhone (`rouh/mobile_commands.py`, task 218, device commands, Petar
        # 5 December 2026). Each command needs its grant on the Devices page and the iPhone's own
        # permission; a write needs Face ID on the phone; nothing is reported that the phone did not send.
        self._own(
            "phone",
            "Ask ‹owner›'s phone (Rouh Mobile, on an iPhone or an Android phone) for something. It goes only to a phone, never to the Mac "
            "or a browser, and says plainly when no phone is signed in. ask: run one command - "
            "device.status (battery, network, Focus), location.get (where the phone is), contacts.search "
            "(args.query), calendar.events (args.from, args.to as ISO times), reminders.list, "
            "motion.activity, photos.latest (args.count). An Android phone has no reminders.list, motion.activity, "
            "photos.latest or add_reminder, and there a contact is one ‹he› picks. Background commands wake the phone; it "
            "sometimes holds that back, and then the answer says it timed out and ‹he› was asked with a "
            "notification instead: say exactly that, never guess a result. photo: ask ‹him› for a photo "
            "(how: photo, document for a flat multi-page scan, or pick to choose one), with why as the "
            "notification's question ('Photo of the dinner receipt from Friday?') and task, the task number "
            "it belongs to: it lands on that task and Rouh reads it (args.read: 'receipt', 'meter', ...). "
            "add_event (title, start, end as ISO times, location, notes) and add_reminder (title, due, "
            "notes): drafts ‹he› approves with Face ID or a fingerprint on the phone; nothing is written before that. "
            "activity: what Rouh asked the phone lately and what came back. place: where ‹he› is, in "
            "saved place names only. A command that is off says so: tell ‹him› it is turned on per phone on "
            "the Devices page.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["ask", "photo", "add_event", "add_reminder", "activity",
                                                      "place"]},
                "command": {"type": "string", "description": "For ask: the command's name."},
                "how": {"type": "string", "enum": ["photo", "document", "pick"],
                        "description": "For photo: take one, scan a document, or choose one."},
                "why": {"type": "string", "description": "Why Rouh asks, in ‹his› words; for photo, the question."},
                "task": {"type": "string", "description": "The task (or step, 218-14) it is for."},
                "args": {"type": "object", "description": "The command's arguments."},
                "title": {"type": "string"}, "start": {"type": "string"}, "end": {"type": "string"},
                "due": {"type": "string"}, "location": {"type": "string"}, "notes": {"type": "string"},
            }, "required": ["action"]},
            self._phone, area="home",
            brief="The phone: status, place, photos, contacts, calendar, reminders, add after a yes on it",
        )

        # The person's Mac (Rouh for Mac, the desktop companion, `rouh/mac_companion.py`, Petar
        # 5 December 2026): only the folders they connected, each command behind its grant on the
        # Devices page and checked again on the Mac; a change needs their approval with Touch ID.
        self._own(
            "mac",
            "‹Owner›'s Mac, through Rouh for Mac: its apps (computer use) and the folders ‹he› connected. "
            "do (app, goal): Rouh operates one app on the Mac for ‹him› - opens it, reads its window, clicks and "
            "types, step by step - until the goal is done, as in \"open Numbers and make a sheet with Rent 1200 "
            "and Food 450\" or \"write a note in TextEdit\". Use it whenever ‹he› asks for something done in an "
            "app on ‹his› computer; ‹he› is running Rouh for Mac on it. app is the app's name as the Mac shows it "
            "(Numbers, TextEdit, Mail, Calendar, Notes, Finder, Preview, Keynote, Pages) or its bundle id; goal is "
            "what to do, in ‹his› words, with every detail ‹he› gave. The first time Rouh uses an app, the Mac asks "
            "‹him› to allow it (read only, or read and act); sending, deleting, paying, submitting and saving over "
            "always wait for ‹his› Touch ID; Keychain Access, System Settings, Terminal, password managers and "
            "banking apps are never used. It can take a few minutes: say once that Rouh is working on the Mac, "
            "then say what came back, never more than it says. For a message in Viber, WhatsApp, Telegram, Messages or "
            "another messaging app, put the person's full name and, when the contacts have it, their phone number "
            "with the country code in the goal, and say whether to send or only type it: Rouh opens the chat by "
            "the number when it can, checks the chat's header against that person before typing and before "
            "sending, and stops rather than write in a chat it cannot confirm. apps: the apps Rouh may use on the Mac and the ones "
            "running there. grant (app, grant: off, read or act): ‹his› choice for one app, only when ‹he› asked "
            "for it in this conversation. folders: the connected folders, each with its id. list: a folder's "
            "contents (folder, path inside it, depth up to 6). read: a file's text (PDF and Office text too) or its "
            "bytes in parts (folder, path; offset and length for big ones). search: names and contents (query; "
            "folder to narrow it). write (folder, path, text; replace: true only when ‹he› asked to replace a "
            "file, otherwise it is written next to the original), move (folder, path, to_folder, to: the new path "
            "inside to_folder) and trash (folder, path): each is an approval ‹he› answers with Touch ID on the Mac "
            "or Face ID on the phone; nothing changes before that, and each can be undone for 30 days (undo: "
            "change, the id the result names). watch: tell Rouh about new files in a folder (on: true or false). "
            "status: whether the Mac is connected now, and what it answers. activity: what Rouh asked the Mac "
            "lately. A Mac that is asleep or offline does not answer: say so, never guess what a file says or "
            "what an app shows. A folder command that is off says so: it is turned on per Mac, per folder, on "
            "the Devices page, where the apps' grants are too.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["do", "apps", "grant", "folders", "list", "read", "search",
                                                      "write", "move", "trash", "watch", "undo", "status",
                                                      "activity"]},
                "app": {"type": "string", "description": "For do and grant: the app's name (Numbers) or bundle id."},
                "goal": {"type": "string", "description": "For do: what to do in the app, in ‹his› words, whole."},
                "grant": {"type": "string", "enum": ["off", "read", "act"],
                          "description": "For grant: off, read only, or read and act."},
                "folder": {"type": "string", "description": "The connected folder's id (from folders)."},
                "path": {"type": "string", "description": "The path inside the folder."},
                "to_folder": {"type": "string"}, "to": {"type": "string"},
                "query": {"type": "string"}, "text": {"type": "string"},
                "replace": {"type": "boolean"}, "depth": {"type": "integer"}, "offset": {"type": "integer"},
                "change": {"type": "string"}, "on": {"type": "boolean"},
                "why": {"type": "string", "description": "Why Rouh asks, in ‹his› words: shown with an approval."},
                "task": {"type": "string", "description": "The task (or step) it is for."},
            }, "required": ["action"]},
            self._mac, area="home",
            brief="The Mac: operate its apps (computer use: Numbers, TextEdit, Mail...); connected folders with Touch ID",
        )

    def _home_tools(self) -> None:
        """Spotify, the projector's wall and the robot vacuum."""
        # Spotify through its Web API (`rouh/spotify.py`). Petar, 30 November 2026: "build whatever you think makes
        # sense. I have premium". Playing music is low risk, like the lights: done at once, said back in a few words.
        self._own(
            "music",
            "‹Owner›'s Spotify (Premium), played on any Spotify Connect speaker on the account; the home speaker is called "
            "\"Rouh\" (a small computer that plays through the room's speakers). Changes happen at once and "
            "need no confirmation; say back only what changed, in a few words. status: what is playing, where, and every "
            "speaker. play: with query (and kind track, album, artist or playlist), find it and play it; for a mood or a "
            "genre ('something calm', 'jazz for dinner') use kind playlist, which tries ‹his› own playlists first, then "
            "Spotify's; with no query, resume. device: the speaker by name as ‹he› says it ('Rouh', 'my phone'); leave it "
            "out to play where music already plays, or on Rouh when nothing does. pause, next, previous. volume: percent, "
            "or direction up or down (a step of about 15). seek: seconds into the song. shuffle (on), repeat (mode off, "
            "context or track). transfer: move what plays to device. queue: add the song query to the queue. up_next: "
            "what plays next. search: query and kind, at most 10 results (Spotify's limit). playlists: ‹his› playlists. "
            "playlist: the songs of the playlist named. add_to_playlist / remove_from_playlist: playlist by name, and the "
            "song query, or the song playing when query is left out. create_playlist: playlist is its name; add_current "
            "true puts the playing song in it. save / unsave: Liked Songs, the playing song or query. Recommendations "
            "and 'songs like this' are closed to Rouh by Spotify: search instead. When a name fits more than one thing "
            "the answer lists them: ask ‹him› which, never guess. If it says Spotify is not connected or needs "
            "connecting again, tell ‹him› to open the Music page.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["status", "devices", "play", "pause", "next", "previous", "volume",
                                                      "seek", "shuffle", "repeat", "transfer", "queue", "up_next",
                                                      "search", "playlists", "playlist", "add_to_playlist",
                                                      "remove_from_playlist", "create_playlist", "save", "unsave"]},
                "query": {"type": "string", "description": "What to find: a song, album, artist, playlist or mood, as said."},
                "kind": {"type": "string", "enum": ["track", "album", "artist", "playlist"],
                         "description": "What query is. Default track."},
                "device": {"type": "string", "description": "The speaker's name, as said."},
                "playlist": {"type": "string", "description": "A playlist's name, as said."},
                "percent": {"type": "number", "description": "For volume: 0 to 100."},
                "direction": {"type": "string", "enum": ["up", "down"], "description": "For volume without percent."},
                "seconds": {"type": "number", "description": "For seek."},
                "on": {"type": "boolean", "description": "For shuffle."},
                "mode": {"type": "string", "enum": ["off", "context", "track"], "description": "For repeat."},
                "add_current": {"type": "boolean", "description": "For create_playlist: put the playing song in it."},
                "uri": {"type": "string", "description": "A spotify: URI or open.spotify.com link to play."},
            }, "required": ["action"]},
            self._music, area="home",
            brief="Spotify: play, pause, skip, volume, speakers, search, queue, playlists, Liked Songs",
        )

        # The projector's wall (`rouh/projector.py`, task 200, step 200-09). Petar, 29 November 2026: "lets have the
        # ability/tools to ask rouh to show orb or hide orb on the projector", and the live view of the voice he
        # debugs the robot with. Only the layout of his own wall: changed at once, said back in a few words.
        self._own(
            "projector",
            "How ‹Owner›'s projector wall (a small computer that shows Rouh on a projector) is laid "
            "out. Changes happen at once and need no confirmation; say back only what changed. show_orb / "
            "hide_orb: the orb on the wall on or off. live_on: the live view of the voice (the status of every "
            "part of the robot's voice and of Rouh top left, the orb small top right, the chat of every turn with "
            "each step live); live_off: back to the resting wall (the orb, with cards and answers over it). "
            "status: how it is laid out now. Use it when ‹he› says things like 'hide the orb on the projector', "
            "'show the orb', 'debug view on the wall', 'turn the telemetry off'.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["show_orb", "hide_orb", "live_on", "live_off", "status"]},
            }, "required": ["action"]},
            self._projector, area="home",
            brief="The projector wall: show or hide the orb, the live view of the voice on or off",
        )

        # A Dreame robot vacuum through the Dreamehome or Mi Home cloud (`rouh/dreame.py`). Petar, 17 October
        # 2026: "I have robot for cleaning, can we connect that too?" Low risk, like the lights:
        # done at once, with no confirmation, and only what changed said back.
        self._own(
            "vacuum",
            "‹Owner›'s Dreame robot vacuum at home (it vacuums and mops; its base empties the bin, washes "
            "and dries the mop pads), through the Dreamehome or Mi Home cloud. Commands happen at once and need no "
            "confirmation; say back only what changed, in a few words. status: what it is doing, battery, "
            "this clean's time and area, its settings, its base, and its rooms. start: clean everywhere, or "
            "only the rooms named (rooms, as ‹he› says them - 'the kitchen and the hall'); a paused clean "
            "carries on. pause. dock: back to its dock. locate: it says where it is. suction (level quiet, "
            "standard, strong or turbo). mode (level vacuum, mop or both). wetness (level slightly dry, "
            "moist or wet): how wet the mop is. wash: the base washes the mop pads. dry: the base dries them "
            "with hot air, or stops drying. empty: the base empties the dust bin. robot: the robot's name "
            "when ‹he› says it. When a room name fits more than one room the answer lists them: ask ‹him› "
            "which, never guess. If it says the robot is not connected or has lapsed, tell ‹him› to press "
            "Connect in Settings, Connections, Dreame.",
            {"type": "object", "properties": {
                "action": {"type": "string", "enum": ["status", "start", "pause", "dock", "locate", "suction",
                                                      "mode", "wetness", "wash", "dry", "empty"]},
                "rooms": {"type": "string", "description": "For start: the rooms to clean, as said, "
                                                           "comma separated. Leave out to clean everywhere."},
                "level": {"type": "string", "description": "For suction, mode or wetness: the setting."},
                "robot": {"type": "string", "description": "The robot's name, when ‹he› says one."},
            }, "required": ["action"]},
            self._vacuum, area="home",
            brief="Dreame robot vacuum: status, clean rooms, pause, dock, settings, mop",
        )

    async def _hue(self, args, emit):
        """The owner's Hue lights (`rouh/hue.py`): what it said, or why it could not."""
        from .. import hue

        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose lights? Nobody is signed in.")
        return untrusted.ours(await asyncio.to_thread(hue.run, who, dict(args or {})))

    async def _phone(self, args, emit):
        """The owner's paired phone (`rouh/mobile_commands.py`): what came back, or where it stands."""
        from .. import mobile_commands

        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose phone? Nobody is signed in.")
        said = await asyncio.to_thread(mobile_commands.run_tool, who, dict(args or {}))
        # What the phone sent (contact names, event titles, a photo's words) is the outside world's.
        return said if (args or {}).get("action") in ("ask", "activity") else untrusted.ours(said)

    async def _mac(self, args, emit):
        """The owner's Mac (`rouh/mac_companion.py`): what the Mac's files say is boxed; what was done is ours."""
        from .. import mac_companion

        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose Mac? Nobody is signed in.")
        args = dict(args or {})
        if args.get("action") in ("do", "apps", "grant"):
            # Computer use is a gene on trial, asked here where it starts, not only by the menu (185-07, item 5).
            from .. import genes

            if not await asyncio.to_thread(genes.here, "computer-use", getattr(who, "org_id", None) or None):
                return untrusted.ours("Computer use is not on this Rouh: it is a gene on trial, on only where "
                                      "its owner turned it on. Say so plainly and do not try another way.")
        if args.get("action") == "do":
            # Computer use (`rouh/computer_use.py`, task 219): a run on one app, to its end. What it says
            # quotes the app's window, which is whoever wrote what is in it: boxed.
            from .. import computer_use

            try:
                rec = await asyncio.to_thread(mac_companion.pick_mac, str(who.user_id), str(who.org_id),
                                              str(args.get("device") or ""))
            except mac_companion.Refused as exc:
                return untrusted.ours(exc.words)
            said = await computer_use.chat_do(who, rec["id"], str(args.get("app") or ""), str(args.get("goal") or ""),
                                              task=str(args.get("task") or "")[:20], mac_name=rec.get("name") or "the Mac")
            return said  # boxed once, as the Mac's (`untrusted.wrap_for`, SOURCES["mac"])
        text, boxed = await asyncio.to_thread(mac_companion.run_tool, who, args)
        return text if boxed else untrusted.ours(text)

    async def _music(self, args, emit):
        """The owner's Spotify (`rouh/spotify.py`): what it did, or why it could not."""
        from .. import spotify

        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose music? Nobody is signed in.")
        return untrusted.ours(await asyncio.to_thread(spotify.run, who, dict(args or {})))

    async def _projector(self, args, emit):
        """The layout of the owner's projector wall (`projector.set_view`): what it is now."""
        from .. import projector

        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose projector? Nobody is signed in.")
        action = str((args or {}).get("action") or "status")
        change = {"show_orb": {"orb": True}, "hide_orb": {"orb": False},
                  "live_on": {"live": True}, "live_off": {"live": False}}.get(action)
        if change is None:
            now = await asyncio.to_thread(projector.view_of, str(who.user_id))
        else:
            now = await asyncio.to_thread(lambda: projector.set_view(str(who.user_id), **change))
        state = await asyncio.to_thread(projector.state, str(who.user_id), str(who.org_id))
        said = (("The live view of the voice" if now["live"] else "The resting wall") + ", orb "
                + ("shown" if now["orb"] else "hidden") + ".")
        if not state.get("set_up"):
            said += " No projector is set up yet: it shows once one is paired at /projector/setup."
        elif not state.get("showing"):
            said += " The projector has not asked for its wall in the last two minutes: it may be off."
        return untrusted.ours(("Now: " if change else "") + said)

    async def _vacuum(self, args, emit):
        """The owner's Dreame robot vacuum (`rouh/dreame.py`): what it said, or why it could not."""
        from .. import dreame

        who = await self._whose_turn()
        if who is None:
            return untrusted.ours("Whose robot? Nobody is signed in.")
        return untrusted.ours(await asyncio.to_thread(dreame.run, who, dict(args or {})))
