# The Windows release check

`windows-release-check.ps1` is what a real Windows 11 computer proves before Windows stops being a preview on rouh.land, and again for each release (task 186).
A person runs it by hand on an ordinary Windows 11 PC, because it goes on to a first AI reply in the chat: that needs a sign-up, a real AI key and eyes on the screen.
GitHub's free Windows machine runs the same script without a person, every week and when the script changes (last section).
The PC does not become a GitHub runner, and nothing of the check stays on it.

## Run it

In PowerShell, opened the usual way and not as administrator:

```powershell
irm https://raw.githubusercontent.com/rouh-land/rouh-core/main/deploy/windows/release-check/windows-release-check.ps1 -OutFile "$env:TEMP\rouh-check.ps1"; powershell -ExecutionPolicy Bypass -File "$env:TEMP\rouh-check.ps1"
```

It says what it will do and asks before it changes anything.
At the end, `rouh-windows-check.txt` is on the Desktop: one file to give to Rouh, with the user's name, the computer's name, the setup code and anything shaped like a key taken out.
It says `PASSED` only when a real AI reply came and nothing failed.

## What the PC needs

- Windows 11, 64-bit Intel, AMD or Arm.
- 8 GB of memory, 16 better: Rouh's Linux takes up to half while the check runs.
- 40 GB of free disk while it runs.
- Virtualisation (VT-x or AMD-V) on in the firmware. Most Windows 11 PCs have it on; the check says so if not.
- No Rouh on it, and nothing running in WSL: quit Docker Desktop first.
- An Anthropic API key with credit, and the mail of p@rouh.land within reach for a 6-digit code.
- About 2.5 GB of downloads, and about 45 minutes, estimated: 13 minutes on GitHub's fast machine without the person's part, 15 minutes left alone, and slower downloads at home. The person is needed for about 10 of them: 1 at the start, and about 9 once it beeps.

## What it changes, and how that is undone

| What | Afterwards |
|---|---|
| A WSL Linux named "Rouh", `%LOCALAPPDATA%\Rouh`, and the task "Rouh keeps running" | Removed |
| `%USERPROFILE%\.wslconfig`, WSL's settings for every Linux on the PC | Put back byte for byte |
| WSL, when it was off or older than 2.0 (an administrator's yes, perhaps a restart) | Stays. `wsl --uninstall` removes it, when nothing else uses it |
| The text file on the Desktop, and the log in `%TEMP%` | Delete them when you like |

Cut off half way (the window closed, the power gone): run the same line with ` -Undo` at its end.

## Can it touch what is already on the PC?

- **Files:** no. Rouh's Linux has no Windows drive in it, which the check also proves.
- **Other WSL Linuxes:** it never opens, changes or removes them. They share two things with it: `.wslconfig`, and WSL itself, which the check restarts. So it does not start while one is running, and none, nor Docker Desktop, should be started until it ends.
- **A Rouh:** it does not start where there is one, or a kept copy of one, and it never removes one whose owner is not the test's own address.

## The person's part, and where the AI key goes

The script opens Rouh's own setup in the browser and says each next thing to do; it sees each stage inside Rouh, so nobody has to say "done".

1. Sign up as `test+windows@rouh.land`. rouh.land leaves that address out of its launch numbers (`launch.room.TESTS`), and its letters reach p@rouh.land. What the check downloads is not counted either.
2. Paste the AI key into Rouh's page, in a hidden field. **The script never asks for it, reads it or passes it on**; it only learns from Rouh that a key works. The key is in the test Rouh's own sealed store, and goes with it at Wipe.
3. Paste one sum, made up for this run, into the chat.

Before the key is given, the script puts this Rouh on its cheapest model, switches its background work off and sets its spending limit to 0.15 dollars, as the nightly Linux test does.

## What it checks

1. **From empty:** install.ps1 as a person runs it, then from Windows: the Linux is WSL 2, no Windows drive inside, no Windows program runs from inside, no general sudo, systemd and Docker up, `.wslconfig`, the task at sign-in, `http://127.0.0.1:8420` answering in Windows, no owner yet, the setup address opening, Landlock in WSL's kernel, the worker running as a user, the nightly timer.
2. **The first AI reply**, stage by stage: `person.account`, `person.birth`, `person.ai-key`, `person.question`, `ai.first-reply`. The last passes only when the chat shows the right sum **and** Rouh's own record has a finished answer of a model behind it, with its tokens. An error, an empty answer, a wrong answer or the right words with no model behind them fail.
3. **Rouh for Windows**, the signed `.msi`, when the person has downloaded it from https://rouh.land/start/#windows: signed by TwoGears EOOD through Microsoft and timestamped, installed, running, starting at sign-in, its icon and menu seen, removed again with Rouh still up. Whether Windows warned is written down.
4. **Left alone** for 15 minutes (`-IdleMinutes`): still answering.
5. **Update**, and **Back** when there is a release before.
6. **Sleep and wake**, asked first: two minutes, then answering again. Skipped, not passed, when Windows' log shows the PC never slept.
7. **Keep my data**, then install again: a mark left in the workspace and the database's tables come back.
8. **Wipe my data**, and the PC as it was before.

After 4, 5, 6 and 7, `*.same-chat` checks that it is the same Rouh, with the same question and answer in its chat and its key still there.

A person adds what a script cannot: a restart of Windows with Rouh installed (`-KeepAfter` leaves it; `-Undo` removes it), and a real phone through the relay after a night.

## Without a person, at GitHub

`.github/workflows/windows-release-check.yml` runs it with `-Yes` on GitHub's `windows-2025`, free for a public repository: real WSL2, real installer, real Rouh.
It leaves out the first AI reply, the app and sleep, so `ok` in its result is false by design and the run is green when nothing failed.
Its newest result is `hosted.json` on the branch `windows-checks`.

The same run takes Rouh for Windows, the app, from rouh.land's public address (`app-from-the-public.ps1`, since 27 December 2026):

- **clean**: WSL is taken off as on a new computer; the download, its signature, the install; the app switches WSL on by itself and reaches Rouh's setup page; all of it removed.
- **update**: the version before the newest is installed, sets Rouh up, and offers the newest; Install is pressed in its dialog, and the same Rouh answers in the newer app.
- **install**, on Arm: the download, its signature, the install, the app running, removed. GitHub's Arm machine has no WSL2.

`latest.json` on that branch is the whole run's answer, written also when a part broke off.
The launch room reads it (`rouh/launch_windows.py`): a failure, or more than a week without a run, is an item there and a notice, and a failure is looked into by itself.

## How far the check itself is proved

On 26 December 2026 at GitHub, on Windows Server 2025 with real WSL2 and Windows PowerShell 5.1 (run 51962373137). A stand-in for the person wrote into the real Rouh what a setup and a chat leave there; no AI was asked.

- A finished answer passed, and the same Rouh, chat and key were found after idle, update and Keep my data.
- A right answer with no model behind it, an error, no answer, and no question each failed, at their own stage.
- Cut off half way, `-Undo` left nothing.
- The day before, with a stand-in for `wsl.exe`: the refusals, a failing installer, and a Rouh of somebody else's left alone.

Not proved: a person's setup in a browser and a real AI's answer, Windows 11, switching WSL on, sleep, SmartScreen, the icon by the clock, Arm.
