# The Windows release check

`windows-release-check.ps1` is what a real Windows 11 computer proves before rouh.land offers Rouh to Windows, and again for each release (task 186).
GitHub's Windows machines cannot run WSL2, so a person runs it by hand on an ordinary Windows 11 PC.
The PC does not become a GitHub runner, and nothing of the check stays on it.

## Run it

In PowerShell, opened the usual way and not as administrator:

```powershell
irm https://raw.githubusercontent.com/rouh-land/rouh-core/main/deploy/windows/release-check/windows-release-check.ps1 -OutFile "$env:TEMP\rouh-check.ps1"; powershell -ExecutionPolicy Bypass -File "$env:TEMP\rouh-check.ps1"
```

It says what it will do and asks before it changes anything.
At the end, `rouh-windows-check.txt` is on the Desktop: one file to give to Rouh, with the user's name, the computer's name and the setup code taken out.

## What the PC needs

- Windows 11, 64-bit Intel, AMD or Arm.
- 8 GB of memory, 16 better: Rouh's Linux takes up to half while the check runs.
- 40 GB of free disk while it runs.
- Virtualisation (VT-x or AMD-V) on in the firmware. Most Windows 11 PCs have it on; the check says so if not.
- No Rouh on it, and nothing running in WSL: quit Docker Desktop first.
- About an hour, mostly unattended, and about 2.5 GB of downloads. The hour is an estimate until it has run once.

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
- **A Rouh:** it does not start where there is one, or a kept copy of one, and it never removes one that somebody has set up.

## What it checks

1. **From empty:** install.ps1 as a person runs it, then from Windows: the Linux is WSL 2, no Windows drive inside, no Windows program runs from inside, no general sudo, systemd and Docker up, `.wslconfig`, the task at sign-in, `http://127.0.0.1:8420` answering in Windows, no owner yet, the setup address opening, Landlock in WSL's kernel, the worker running as a user, the nightly timer.
2. **Left alone** for 15 minutes (`-IdleMinutes`): still answering.
3. **Update**, and **Back** when there is a release before.
4. **Sleep and wake**, asked first: two minutes, then answering again. Skipped, not passed, when Windows' log shows the PC never slept.
5. **Keep my data**, then install again: a mark left in the workspace and the database's tables come back.
6. **Wipe my data**, and the PC as it was before.

A person adds what a script cannot: a restart of Windows with Rouh installed (`-KeepAfter` leaves it; `-Undo` removes it), Rouh for Windows' `.msi` once it is signed (SmartScreen, the tray icon, its menu), and a real phone through the relay after a night.

## How far the check itself is proved

At GitHub on real Windows, Intel (its 40 GB disk rule lowered, for the machine's size) and Arm, in Windows PowerShell 5.1, with rouh.land's real installer and signed image and a stand-in for `wsl.exe`: a whole run, the refusals, a failing installer, a run cut off and undone, and a Rouh somebody had set up. Not proved: anything WSL itself does, switching WSL on, and sleep.

`.github/workflows/windows-release-check.yml` can run the same script on a self-hosted runner. None is registered and none is needed.
