# Brief: Music (Spotify, at /music)

## The owner's words (30 November 2026)

> "can we build integration with spotify? is it possible? how would it work? I know spotify is tricky and they don't give you full access to song files, just control of playlists through other places. we can still do that. maybe do a custom interface for music, and it actually plays through the installation that has access to music?"

> "okay build whatever you think makes sense. I have premium. let's go. I want to see it working and then I will customize the UI"

The plan agreed in the chat, for the screen: "a Music page in Rouh. It shows now playing (art, title, artist, progress), transport controls, volume, search, queue, playlists and a device picker. Keep it simple and clean, because Petar will restyle it himself."

## What this is

Music is a remote for the owner's Spotify inside Rouh.
Spotify plays the sound; Rouh tells it what to play and where, through Spotify's own Web API.
The place it plays at home is a speaker called "Rouh": a small open-source program on the Raspberry Pi behind the projector, which shows up in Spotify like any smart speaker.
Every other Spotify device on the account (the phone, the laptop, a TV) is a speaker too.
It is a panel inside Rouh, beside the chat; the same things can be said to Rouh out loud ("play something calm on Rouh").

## Who comes here, and how often

The owner, many times a day while music plays: a glance at what is playing, a skip, louder or quieter, often from a phone.
Less often: finding a song or a playlist to start, moving the music to another speaker, adding a song to a playlist.
Once: connecting Spotify (pasting the developer app's Client ID and signing in).

## The journeys it must make obvious and quick

In `journeys.md`, with targets. In short, by how often they happen:

1. What is playing, and where? (most frequent)
2. Pause, skip, back, louder or quieter (most frequent)
3. Play something: find a song, an album, an artist or a playlist and start it
4. Start one of my playlists
5. Move the music to another speaker
6. What is coming up, and add to it
7. Keep this song: save it, or add it to a playlist (or a new one)
8. Connect Spotify the first time

## Freedom

Design it around what the owner comes here to do. Sections, their names and their order are free.
Keep it simple and clean: the owner will restyle it himself, so plain structure and Rouh's tokens matter more than a bold look.

## Must keep (the only fixed things)

- Now playing: the cover, title, artist, album, the progress with both times, and the speaker it is on.
- Transport: Previous, Play/Pause, Next, Shuffle and Repeat; seeking by the progress bar.
- Volume, for the speaker playing (and a speaker that cannot change its volume says so).
- Speakers: every Spotify Connect device on the account, which one plays now, and moving the music to another with one press; the home speaker "Rouh" named as such, and what to do when it is not in the list.
- Search: tracks, albums, artists and playlists, at most 10 of each (Spotify's limit since February 2026); Play, Add to queue on a track.
- Queue: what plays next, and Add to queue.
- Playlists: the owner's playlists, play one, see its songs, make a new one, add the playing song, remove a song from one.
- Save the playing song to the library (Liked Songs), and see that it is saved.
- Connecting: the Client ID field, the exact redirect address to paste into Spotify's dashboard (with Copy), Connect, Disconnect, and what each needs, in plain words; "nothing is playing", "no speaker", "Spotify needs connecting again" and "not Premium" states.

## Style

Rouh's own design system: its dark tokens (`--bg`, `--panel`, `--line`, `--text`, `--dim`, `--accent` blue, `--good`, `--warn`, `--bad`), its system sans, its radius (14 and 9 px), its button style (`ctl`). Light tokens derived for the light check.
One page, a now-playing strip first (it is the answer to the most frequent question), then the parts below it.
All styles in one stylesheet with a short prefix (`mu-`), so the owner can restyle it in one place.
Desk first (the panel is about 830 px wide beside the chat at 1440), and it must work on a phone at 390 px.
Not Spotify's look or layout: no copy of its green, its fonts or its arrangement.

## Inputs, the real scale

- Playlists: the owner's account; a typical account has 20 to 80 (the design shows 24).
- Devices: usually 1 to 4 (Rouh, the phone, the laptop, sometimes a TV).
- Search: up to 10 per type.
- Queue: Spotify returns up to about 20 next items.

## Settled words

Music (the page), Speaker (a Spotify Connect device; "Rouh" is the home speaker), Playlist, Queue ("Up next"), Liked Songs (Spotify's own name for the library's songs), Connect Spotify.
