# The Mac release check

`mac-release-check.sh` is what a real Mac proves before Rouh for Mac is trusted to strangers, from the download on rouh.land to Rouh's first reply (task 176).
A person runs it by hand. They set Rouh up in the app as anybody would; the script watches from Terminal, times and checks each step, and then takes all of it off.
It is the Mac's equal of `deploy/windows/release-check`.

## Run it

In Terminal, not with sudo:

```bash
curl -fsSL https://raw.githubusercontent.com/rouh-land/rouh-core/main/deploy/mac/release-check/mac-release-check.sh -o /tmp/rouh-check.sh && bash /tmp/rouh-check.sh
```

It asks before it changes anything, and asks for a typed word before it removes Rouh.
At the end, `rouh-mac-check.txt` is in the home folder: one file to give to Rouh, with the user's, the computer's and people's email names, addresses, IP numbers and keys taken out.

## What the Mac needs

- macOS 14 or later, Apple chip or Intel, 8 GB of memory (16 better), 40 GB of free disk, plugged in.
- An account that may administer the Mac, and its password.
- No Rouh, and no trace of one, not even Rouh for Mac used only to connect to a Rouh elsewhere. The start item, port 8420 and /Applications are shared by every account of a Mac, so a second account is not enough: use another Mac.
- An email address with no rouh.land account, and an Anthropic or OpenAI API key (the first reply costs cents).

## What it changes, and how that is undone

| What | Afterwards |
|---|---|
| Rouh's Linux and everything in Rouh | Erased by the app's own Erase everything, which also tells rouh.land |
| The app, its start item, settings, logs, tools, keychain entries, macOS's permissions for it | Removed |
| Sleep and power settings, if Fix It for Me was pressed | Put back |
| `~/.colima` and the download caches of Colima and Lima | Removed when there were none; else only what is new |
| `rouh-mac-check.txt` | Delete it when you like |
| The rouh.land account and the API key | By hand; the script says where |

What was there before is written down in `~/Library/Application Support/RouhCheck/before`. Without that file it removes nothing.
Cut off half way: run the same line with ` --undo` at its end.

## What it checks

The download and Apple's approval of it, the app opening, the tools, the Linux machine, the start item, Rouh answering, the Linux not seeing the Mac's folders, the page listening on this Mac only, the release, the owner made, the key taken, the first reply, the Rouh's own web address, sleep and wake (asked first), the app never quitting unexpectedly (with macOS's reason in the file if it did), and the Mac as it was.

It never writes down what was said in the chat, only whether an answer came.

A person adds what a script cannot: a restart with Rouh installed (`--keep` leaves it; `--undo` removes it) and a phone through the relay after a night.

## How far the check itself is proved

On GitHub's Intel Macs, 26 December 2026, with a robot doing the person's part in the released app (`tests/install/mac_install.py`, started by hand: Actions, Mac install):

- **The whole of it**, macOS 15, Rouh for Mac 0.5.30: from the download to a right AI answer in the chat in 39 minutes, with a really emailed code and a real key, then everything taken off. 20 passed, sleep skipped.
- **To Rouh answering**, macOS 15 and 26: 15 of 15, set up and taken off.
- **Cut off and undone** with `--undo`, also with a Rouh that had an owner and a key.
- **Refusals:** beside a start item, an app or a folder of Rouh's it did not start and changed nothing.

Not proved: an Apple-chip Mac (GitHub's cannot run Rouh's Linux: virtualisation inside theirs is not supported), macOS's own window for the password (the robot's Mac lets it through), and sleep.

GitHub's ordinary Macs cost nothing for this public repository. On them the app sometimes says "Rouh is not answering yet" after the code or the key, for they are slow; pressing the button again goes on.

What it found at first: Rouh for Mac 0.4.0 to 0.5.29 stopped at its first window on a Mac whose graphics chip macOS 15 does not know, such as a virtual one. Fixed in 0.5.30.
