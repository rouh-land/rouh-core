#!/usr/bin/env python3
"""Rouh on a Linux machine: a signed release from rouh.land, checked, and put in place by one command.

What Rouh for Mac's updater does by itself (StackUpdater, in rouh-land/rouh-mac), for a Linux machine
the person looks after (task 158). Until 29 October 2026 that was steps 4, 6 and 7 of
INSTALL-LINUX.md done by hand, and nothing stopped a stack that failed its check from starting.

    linux_stack.py update [--dir DIR] [--release FILE]   the newest release of this Rouh's line
    linux_stack.py apply  [--dir DIR]                    the Rouh's own stack file again, after its check
    linux_stack.py back   [--dir DIR]                    the release before, on the images kept for it
    linux_stack.py status [--dir DIR]
    linux_stack.py prepare [--dir DIR] [--release FILE]  the newest release pulled and its stack written,
                                                       nothing started (for Bring back, before a first start)
    linux_stack.py restore [NAME] [--dir DIR]           a nightly copy of the database put back (the newest)
    linux_stack.py import BUNDLE [--dir DIR] [--release FILE]
                                                       an existing Rouh brought into a fresh stack
    linux_stack.py fetch FILE [--key NAME] [--dir DIR]  a copy off the machine read from its bucket
                                                       (ROUH_OFFSITE_*) and opened into FILE, for import
    linux_stack.py hardware [--dir DIR] [--recreate]   this machine's graphics card put in (or taken
                                                       out of) the stack in use, in place

An update, in this order; nothing is started before the last step, and a failure anywhere before
it changes nothing:

0. the settings file's run memory, when it is still the old default (fit_run_memory): moved to 8G,
   and on a machine with the memory an untouched worker given 10g for room; an update that finds no
   newer release makes the stack in use again with it, as `apply` does;
1. the release: rouh.land's newest of this Rouh's line (or --release FILE), its signature checked with
   the public key in mac_release.py beside this, then its shape (mac_release.check_release). One
   that is not newer than the release in use, or that failed here before, changes nothing;
2. its images pulled, beside the ones that run;
3. the database saved (pg_dump into DIR/backups, the two newest kept), when a release is in use and
   its stack runs PostgreSQL; once the update is healthy, and when Rouh sends its copies to a bucket off
   the machine, that copy is handed to the backup part's folder, which sends it on and keeps none here
   (`hand_to_bucket`);
4. the new base checked with this Rouh's own code and the release's own protected core (its
   check-base.sh, read out of the release's guard image), when the Rouh has code already;
5. the stack chosen: the Rouh's own stack folder, read out of its code volume, resolved by this
   machine's Compose sealed in a container that sees only that folder and the two settings files
   (so no file of the machine can be folded into it), and held to the release's own allow-list by
   the protected core's own check (stackpolicy.py), run out of the release's guard image, pinned by
   digest, with no network. Refused, the last of its own that passed; else the release's own;
6. that stack started, and every part waited for; not healthy, the release before and its stack
   are put back and started again.
7. healthy: the images no release kept here needs removed (the release in use and the one before, for
   `back`, are kept, and every image a container was made from), and what the update cleared - those
   images and the older saved databases - handed to Rouh, which writes it into What Rouh did with its
   nightly clean-up (rouh/disk_cleanup.py). Nothing else on the machine is touched.

The check runs out of the release's guard image, not out of this checkout or the Rouh's /code:
the Rouh can change its /code, and this checkout may be newer or older than the release, so the
only check that is surely the release's own is the one in the image its signature names.

DIR (~/rouh by default) holds the person's settings file, .env (INSTALL-LINUX.md, step 5), which
this never writes, and what this keeps: releases/ (current.json, previous.json, failed.json, each
checked again whenever it is read), stack/ (release.env, the release's reference.yml and policy,
the Rouh's own stack folder as last read and the last of it that passed, stack.json - the stack
in use, resolved, with the settings in it, so only its owner may read it - and applied.json, where
it came from and what was refused) and backups/.

Needs Python 3.12, openssl 3 and Docker with Compose; standard library only. Run it from a checkout
of rouh-core at the commit of a release, never from a main nobody checked: this file and
mac_release.py decide which releases are trusted.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mac_release  # noqa: E402

# The bundle an existing Rouh is exported as (rouh/bundle.py, standard library only), read from
# the checkout this runs from.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from rouh import bundle as rouh_bundle  # noqa: E402

#: How many jobs pg_restore runs at once when an existing Rouh is brought in.
IMPORT_JOBS = max(1, int(os.environ.get("ROUH_IMPORT_JOBS", "4") or 4))
#: The stack's name, its containers' and volumes' prefix: "rouh", unless ROUH_STACK_PROJECT names a
#: second stack on the same machine (the Creator Rouh's rehearsal beside the real one, task 161).
PROJECT = os.environ.get("ROUH_STACK_PROJECT", "rouh")
if not re.fullmatch(r"[a-z][a-z0-9]{0,30}", PROJECT):
    raise SystemExit(f"ROUH_STACK_PROJECT must be a short name of small letters and digits, not {PROJECT!r}")
CODE_VOLUME, EXTRA_VOLUME = f"{PROJECT}_code", f"{PROJECT}_extra"
#: What must run healthy, of those the stack has (Rouh for Mac's StackFiles.guardedServices), and
#: the parts that run once on each start and exit (StackFiles.oneShots).
WATCHED = ("core", "keyproxy", "guard", "worker", "checkdb", "postgres")
ONE_SHOTS = ("worker-perms", "guard-init", "code-install")
HEALTH_TIMEOUT = float(os.environ.get("ROUH_HEALTH_TIMEOUT", "600"))
LOOK_EVERY = float(os.environ.get("ROUH_LOOK_EVERY", "10"))
#: The Compose that resolves the Rouh's own stack file sees only these of this shell's settings,
#: so a ${VARIABLE} in it cannot take anything else of the person's environment into a container.
#: The most of the Rouh's own stack folder read out of its code volume.
MAX_OWN_STACK = 50 * 1024 * 1024
CLEAN_ENV = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "XDG_RUNTIME_DIR", "DOCKER_HOST", "DOCKER_CONFIG", "DOCKER_CONTEXT")}


#: The graphics card's device files a machine gives Rouh's worker (task 191, step 191-04): AMD's
#: compute (ROCm) and every card's render nodes. NVIDIA's need its container toolkit, not files.
GPU_DEVICES = ("/dev/kfd", "/dev/dri")


def gpu_devices(dev: str = "/dev") -> list[str]:
    """The card's device files this machine has."""
    return [p for p in (d.replace("/dev", dev, 1) for d in GPU_DEVICES) if os.path.exists(p)]


def gpu_groups(paths: list[str]) -> list[str]:
    """The groups that may open them (render, video), by number, as the worker's user gets them."""
    gids: set[int] = set()
    for p in paths:
        files = [p]
        if os.path.isdir(p):
            files = [os.path.join(p, n) for n in os.listdir(p) if not os.path.isdir(os.path.join(p, n))]
        for f in files:
            try:
                gid = os.stat(f).st_gid
            except OSError:
                continue
            if gid:
                gids.add(gid)
    return [str(g) for g in sorted(gids)]


def add_hardware(stack: dict, *, on: bool, dev: str = "/dev") -> str:
    """The worker given this machine's graphics card, or not, in a resolved stack, in place: its
    device files and the groups that open them. The machine does this, never the Rouh's own stack
    file, which the stack check refuses any device (stackpolicy.py). Which runs may open the card is
    the one program's (one/hardware.py): only the owner's own, while the switch is Unrestricted.
    Returns what it did, in words."""
    worker = (stack.get("services") or {}).get("worker")
    if not isinstance(worker, dict):
        return "This stack has no worker, so there is nothing to give the graphics card to."
    found = gpu_devices(dev)
    ours = {d.replace("/dev", dev, 1) for d in GPU_DEVICES} | set(GPU_DEVICES)
    devices = [d for d in worker.get("devices") or []
               if not (isinstance(d, dict) and (d.get("source") in ours or d.get("target") in GPU_DEVICES))]
    groups = [str(g) for g in worker.get("group_add") or []]
    card_groups = gpu_groups(found)
    groups = [g for g in groups if g not in card_groups]
    if on and found:
        for path in found:
            target = "/dev" + path[len(dev):] if path.startswith(dev) else path
            devices.append({"source": path, "target": target, "permissions": "rwm"})
        groups += card_groups
    if devices:
        worker["devices"] = devices
    else:
        worker.pop("devices", None)
    if groups:
        worker["group_add"] = groups
    else:
        worker.pop("group_add", None)
    if not found:
        return "This machine has no graphics card files (/dev/kfd, /dev/dri), so the worker has none."
    if not on:
        return "The graphics card is not given to Rouh's worker (ROUH_GPU=0; rouh access gpu on gives it)."
    return (f"The graphics card is given to Rouh's worker ({', '.join(found)}, groups {', '.join(card_groups) or 'none'}); "
            "only the owner's own runs open it, while the switch is Unrestricted.")


class Stop(Exception):
    """Nothing changed, for this reason."""


def say(line: str) -> None:
    print(line, flush=True)


def run(args: list[str], *, input: bytes | None = None, timeout: float = 1800, check: bool = False) -> subprocess.CompletedProcess:
    r = subprocess.run(args, input=input, capture_output=True, timeout=timeout, env=CLEAN_ENV)
    if check and r.returncode:
        raise Stop(f"{' '.join(args[:3])} failed: {(r.stderr or r.stdout).decode(errors='replace').strip()[-400:]}")
    return r


class Machine:
    def __init__(self, root: Path):
        self.root = root
        self.settings = root / ".env"
        self.releases = root / "releases"
        self.stack = root / "stack"
        self.backups = root / "backups"
        for d in (self.releases, self.stack, self.backups):
            d.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(root, 0o700)
        self.release_env = self.stack / "release.env"
        self.reference = self.stack / "reference.yml"
        self.policy = self.stack / "stack-policy.json"
        self.own, self.own_good = self.stack / "own", self.stack / "own-good"
        self.stack_file = self.stack / "stack.json"
        self.applied = self.stack / "applied.json"
        self._user: str | None = None
        #: What this update cleared, for Rouh's nightly clean-up: {"what", "name", "bytes"} each.
        self.cleared: list[dict] = []

    # ------------------------------------------------------------ releases on disk

    def read_release(self, name: str) -> tuple[dict, bytes] | None:
        """A release kept here, checked again: a file changed on disk is trusted no more than the network."""
        f = self.releases / name
        if not f.exists():
            return None
        data = f.read_bytes()
        try:
            return mac_release.check_release(json.loads(data), kept=True), data
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            raise Stop(f"releases/{name} is not a release this trusts ({e}); nothing changed")

    def failed(self) -> list[int]:
        f = self.releases / "failed.json"
        return json.loads(f.read_text()) if f.exists() else []

    def mark_failed(self, version: int) -> None:
        (self.releases / "failed.json").write_text(json.dumps(sorted(set(self.failed()) | {version})) + "\n")

    def make_current(self, data: bytes) -> None:
        cur = self.releases / "current.json"
        if cur.exists():
            (self.releases / "previous.json").write_bytes(cur.read_bytes())
        cur.write_bytes(data)

    def fit_run_memory(self, machine: int | None = None) -> bool:
        """The settings file's untouched run memory moved to today's default (fit_run_memory), the
        file before kept beside it; whether it changed. Read by the stack when it is next made."""
        try:
            text = self.settings.read_text()
        except OSError:
            return False
        new, said = fit_run_memory(text, machine_memory() if machine is None else machine)
        if new == text:
            return False
        keep = self.settings.with_name(self.settings.name + time.strftime(".before-run-memory-%Y%m%d-%H%M%S"))
        shutil.copy2(self.settings, keep)
        os.chmod(keep, 0o600)
        tmp = self.settings.with_name(self.settings.name + ".new")
        tmp.write_text(new)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.settings)
        for line in said:
            say(f"The settings file: {line}; the one before is {keep.name}")
        return True

    # ------------------------------------------------------------ Compose

    def setting(self, key: str, default: str = "") -> str:
        """One line of the settings file, without its quotes; ``default`` when it has none."""
        try:
            text = self.settings.read_text()
        except OSError:
            return default
        got = re.findall(rf"(?m)^{re.escape(key)}=(.*)$", text)
        return got[-1].strip().strip("'\"") if got else default

    def gpu_on(self) -> bool:
        """Whether the machine gives the worker its graphics card: yes unless ROUH_GPU=0."""
        return self.setting("ROUH_GPU", "1") != "0"

    def profiles(self) -> list[str]:
        """``--profile edge`` when the owner turned a domain of their own on (``rouh domain``, task
        176, step 176-25): only then is the stack's edge part, with ports 80 and 443, in the stack
        at all, and the stack check holds it to the release's own and to a domain being set."""
        try:
            text = self.settings.read_text()
        except OSError:
            return []
        return ["--profile", "edge"] if re.search(r"(?m)^ROUH_DOMAIN=\S+", text) else []

    def compose(self, file: Path, *args: str, env: Path | None = None) -> list[str]:
        return ["docker", "compose", "--project-name", PROJECT, "-f", str(file), *self.profiles(),
                "--env-file", str(self.settings), "--env-file", str(env or self.release_env), *args]

    @staticmethod
    def release_env_text(r: dict, settings: Path) -> str:
        """release.env, as Rouh for Mac writes it (StackUpdater.releaseEnv)."""
        i = r["images"]
        lines = [f"# Made by linux_stack.py from the signed release {r['version']} (base {r['level']}). Never edited by hand.",
                 f"ROUH_BASE_IMAGE={i['base']}", f"ROUH_GUARD_IMAGE={i['guard']}", f"ROUH_POSTGRES_IMAGE={i['postgres']}",
                 f"ROUH_SETTINGS_FILE={settings}"]
        if (r.get("code") or {}).get("commit"):
            lines.append(f"ROUH_RELEASE_COMMIT={r['code']['commit']}")
        return "\n".join(lines) + "\n"

    def resolve(self, file: Path, env: Path | None = None) -> tuple[dict | None, str]:
        """The release's own stack file, which its signature vouches for, resolved here. With
        --no-env-resolution, as Rouh for Mac resolves, so an env_file stays visible to the check."""
        r = run(self.compose(file, "config", "--format", "json", "--no-env-resolution", env=env), timeout=120)
        return _resolved(r)

    def user(self) -> str:
        """Who a sealed container runs as to read this user's files: this user, or, with rootless
        Docker, which maps the container's root to this user, root."""
        if self._user is None:
            info = run(["docker", "info", "--format", "{{.SecurityOptions}}"], timeout=30).stdout.decode(errors="replace")
            self._user = "0:0" if "rootless" in info else f"{os.getuid()}:{os.getgid()}"
        return self._user

    def resolve_sealed(self, folder: Path, base: str) -> tuple[dict | None, str]:
        """The Rouh's own stack file, resolved by this machine's own Compose inside a sealed container
        on the release's base: no network, nothing written, and nothing of the machine to read but
        the stack's own folder and the two settings files, each at its own path. Compose reads any
        file a stack file names while it resolves (env_file, label_file, include, extends) and folds
        it in; here a file of the machine is simply not there, so such a stack cannot be resolved
        and is refused, and its contents never reach the resolved file (task 158).

        Returns (None, why) for a stack file that cannot be resolved; Stop when the sealed Compose
        cannot run at all, so a Docker that misbehaves never swaps the Rouh's stack."""
        plugin = run(["docker", "info", "--format",
                      '{{range .ClientInfo.Plugins}}{{if eq .Name "compose"}}{{.Path}}{{end}}{{end}}'], timeout=30)
        binary = plugin.stdout.decode(errors="replace").strip()
        if plugin.returncode or not binary.startswith("/"):
            raise Stop("this machine's Docker Compose could not be found to resolve Rouh's own stack file; nothing changed")
        seal = ["docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges:true", "--user", self.user(), "--tmpfs", "/tmp", "-e", "HOME=/tmp",
                "-v", f"{binary}:/opt/compose:ro", "-v", f"{folder}:{folder}:ro",
                "-v", f"{self.settings}:{self.settings}:ro", "-v", f"{self.release_env}:{self.release_env}:ro",
                # With an empty environment: the base image sets ROUH_PORT and forty other settings for
                # the core, and Compose takes the environment before the settings file, so a Rouh's own
                # ROUH_PORT was read as the image's 8021 (the Creator Rouh's rehearsal, task 161).
                "--entrypoint", "/usr/bin/env", base, "-i", "HOME=/tmp", "/opt/compose"]
        works = run(seal + ["version"], timeout=60)
        if works.returncode:
            raise Stop("this machine's Docker Compose could not run sealed on the release's base "
                       f"({(works.stderr or works.stdout).decode(errors='replace').strip()[-200:]}); nothing changed")
        r = run(seal + ["--project-name", PROJECT, "-f", str(folder / "compose.yml"), *self.profiles(), "--env-file", str(self.settings),
                        "--env-file", str(self.release_env), "config", "--format", "json", "--no-env-resolution"], timeout=120)
        return _resolved(r)

    # ------------------------------------------------------------ the Rouh's own stack

    def read_own(self, base: str, into: Path) -> bool:
        """The Rouh's own stack folder, out of its code volume. False when it has none; Stop when it
        has one that could not be read, so a Docker that misbehaves never swaps the Rouh's stack.

        Unpacked by Python's tarfile with the "data" filter: the Rouh writes this volume, so a
        path out of the folder, a link or a device in the archive is refused, not followed."""
        _wipe(into)
        if run(["docker", "volume", "inspect", CODE_VOLUME], timeout=30).returncode:
            return False
        got = run(["docker", "run", "--rm", "--network", "none", "-v", f"{CODE_VOLUME}:/code:ro", "--entrypoint", "sh", base,
                   "-c", "[ -f /code/deploy/stack/compose.yml ] || exit 3; tar -C /code/deploy/stack -cf - ."], timeout=120)
        if got.returncode == 3:
            return False
        if got.returncode or not got.stdout:
            raise Stop(f"Rouh's own stack folder could not be read ({got.stderr.decode(errors='replace').strip()[-300:]}); nothing changed")
        if len(got.stdout) > MAX_OWN_STACK:
            raise Stop(f"Rouh's own stack folder is over {MAX_OWN_STACK // 2**20} MB, which no stack folder needs; nothing changed")
        into.mkdir(parents=True, mode=0o700)
        try:
            with tarfile.open(fileobj=io.BytesIO(got.stdout)) as t:
                t.extractall(into, filter="data")
        except (tarfile.TarError, OSError) as e:
            say(f"The Rouh's own stack folder could not be unpacked ({e}); it is taken as refused")
            _wipe(into)
            return True
        return True

    def policy_check(self, guard: str, own: Path, resolved: dict, reference: dict) -> list[str]:
        """The protected core's own check, out of the release's guard image, against the release's
        allow-list: every refusal in a sentence, none when it may be applied. A check that could not
        run, or answered anything else, is a Stop: nothing changes, rather than the Rouh's own stack
        being swapped for the release's because of a Docker that misbehaved."""
        work = self.stack / "check"
        _wipe(work)
        work.mkdir(mode=0o700)
        (work / "own.json").write_text(json.dumps(resolved))
        (work / "reference.json").write_text(json.dumps(reference))
        (work / "stack-policy.json").write_text(self.policy.read_text())
        # Only what the check reads is mounted, read-only: these three, and the stack folder at its
        # own path, so a build's context in the resolved file names the same folder inside and out.
        # Rootless Docker maps the container's root to this user; elsewhere this user's own id reads them.
        user = self.user()
        try:
            r = run(["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
                     "--security-opt", "no-new-privileges:true", "--user", user,
                     "-v", f"{work}:{work}:ro", "-v", f"{own}:{own}:ro", "--entrypoint", "python", guard,
                     "-I", "/opt/rouh-guard/rouh_guard/stackpolicy.py", "check",
                     "--stack", str(own), "--reference", str(work / "reference.json"),
                     "--resolved", str(work / "own.json"), "--resolved-reference", str(work / "reference.json"),
                     "--policy", str(work / "stack-policy.json")], timeout=120)
        finally:
            _wipe(work)
        out = r.stdout.decode(errors="replace")
        refused = [line[len("refused: "):] for line in out.splitlines() if line.startswith("refused: ")]
        if r.returncode == 0 and "The stack file may be applied." in out:
            return []
        if r.returncode == 1 and refused:
            return refused
        raise Stop(f"the stack check could not run ({(r.stderr or r.stdout).decode(errors='replace').strip()[-300:]}); nothing changed")

    def prepare(self, r: dict) -> dict:
        """Chooses the stack for release r, the way Rouh for Mac's prepareStack does, and writes it as
        stack.json with r's release.env, reference and policy. Starts nothing."""
        self.release_env.write_text(self.release_env_text(r, self.settings))
        self.reference.write_text(r["compose"])
        self.policy.write_text(r["policy"])
        ref, why = self.resolve(self.reference)
        if ref is None:
            raise Stop(f"the release's own stack file: {why}")
        guard, base = r["images"]["guard"], r["images"]["base"]
        refused: list[str] = []
        chosen = None
        if self.read_own(base, self.own):
            own, why = self.resolve_sealed(self.own, base) if (self.own / "compose.yml").is_file() else (None, "it has no compose.yml")
            if own is None:
                refused = [f"Rouh's own stack file could not be read. {why}"]
            else:
                refused = self.policy_check(guard, self.own, own, ref)
                if not refused:
                    chosen = ("own", own)
                    _wipe(self.own_good)
                    _copy(self.own, self.own_good)
        if chosen is None and (self.own_good / "compose.yml").is_file():
            good, _ = self.resolve_sealed(self.own_good, base)
            if good is not None and not self.policy_check(guard, self.own_good, good, ref):
                chosen = ("last-good", good)
        source, stack = chosen or ("release", ref)
        # The machine's own hardware, which no stack file may ask for (task 191, step 191-04).
        say(add_hardware(stack, on=self.gpu_on()))
        self.stack_file.write_text(json.dumps(stack, indent=1))
        os.chmod(self.stack_file, 0o600)
        applied = {"source": source, "release": r["version"], "refused": refused, "at": int(time.time())}
        self.applied.write_text(json.dumps(applied, indent=1) + "\n")
        for line in refused:
            say(f"refused: {line}")
        say({"own": "The stack in use is Rouh's own.",
             "last-good": "Rouh's own stack file was refused; the last of its own that passed is used.",
             "release": "The stack in use is the release's own" + (", because Rouh's own was refused." if refused else ".")}[source])
        return applied

    # ------------------------------------------------------------ starting, and waiting

    def up(self) -> None:
        r = run(self.compose(self.stack_file, "up", "--detach", "--remove-orphans"), timeout=1800)
        if r.returncode:
            # Said, not swallowed: a part Compose would not start is the reason the wait that
            # follows ends unhealthy (the Creator Rouh's rehearsal, task 161).
            say("Compose did not start every part: "
                + (r.stderr or r.stdout).decode(errors="replace").strip().splitlines()[-1][-300:])

    def healthy(self) -> bool:
        stack = json.loads(self.stack_file.read_text())
        watched = [s for s in WATCHED if s in (stack.get("services") or {})]
        end = time.monotonic() + HEALTH_TIMEOUT
        while True:
            seen = _ps(run(self.compose(self.stack_file, "ps", "--all", "--format", "json"), timeout=60).stdout)
            if any(s in seen and seen[s].get("State") == "exited" and int(seen[s].get("ExitCode") or 0) != 0 for s in ONE_SHOTS):
                return False
            if all(seen.get(s, {}).get("State") == "running" and seen[s].get("Health") == "healthy" for s in watched):
                return True
            if time.monotonic() >= end:
                return False
            time.sleep(LOOK_EVERY)

    def keep(self) -> dict:
        """What prepare changes, kept to put back: the files, and the own stack folders a kept
        stack.json may build from."""
        kept = {f: f.read_bytes() if f.exists() else None for f in (self.stack_file, self.release_env, self.applied,
                                                                     self.reference, self.policy)}
        for d in (self.own, self.own_good):
            k = self.stack / f".kept-{d.name}"
            _wipe(k)
            if d.is_dir():
                _copy(d, k)
            kept[d] = k if d.is_dir() else None
        return kept

    def put_back(self, kept: dict) -> None:
        for f, data in kept.items():
            if isinstance(data, Path):
                _wipe(f)
                data.rename(f)
            elif data is None:
                _wipe(f) if f.is_dir() else f.unlink(missing_ok=True)
            else:
                f.write_bytes(data)

    def drop(self, kept: dict) -> None:
        for data in kept.values():
            if isinstance(data, Path):
                _wipe(data)

    # ------------------------------------------------------------ the database

    def backup(self, level: str) -> Path | None:
        """The database, saved before a switch. Found by Compose's own labels rather than by a stack
        file, so a machine set up by hand, which has none of this tool's yet, is saved too."""
        found = run(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
                     "--filter", "label=com.docker.compose.service=postgres"], timeout=30).stdout.decode().split()
        if not found:
            stack = json.loads(self.stack_file.read_text()) if self.stack_file.exists() else None
            if stack is not None and "postgres" not in (stack.get("services") or {}):
                say("No PostgreSQL in the stack in use: no database to save. Its data volumes are kept as they are.")
                return None
            raise Stop("Rouh's database is not running, so it could not be saved first; start Rouh, then update again. Nothing changed")
        box = found[0]
        out = self.backups / f"{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}-{level}.dump"
        inside = "/tmp/rouh-backup.dump"
        dump = run(["docker", "exec", box, "pg_dump", "-U", "rouh", "-d", "rouh", "-Fc", "-f", inside], timeout=3600)
        cp = run(["docker", "cp", f"{box}:{inside}", str(out)], timeout=3600) if not dump.returncode else dump
        run(["docker", "exec", box, "rm", "-f", inside], timeout=60)
        if cp.returncode or not out.is_file():
            out.unlink(missing_ok=True)
            raise Stop(f"Rouh's database could not be saved first ({(cp.stderr or cp.stdout).decode(errors='replace').strip()[-300:]}); nothing changed")
        os.chmod(out, 0o600)
        self.trim_backups()
        say(f"Saved Rouh's database to {out}")
        self.saved = out
        return out

    #: The database saved before this update, handed to the bucket after it (`hand_to_bucket`).
    saved: Path | None = None

    def _box(self, service: str) -> str:
        found = run(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
                     "--filter", f"label=com.docker.compose.service={service}"], timeout=30).stdout.decode().split()
        return found[0] if found else ""

    def offsite_in_use(self) -> bool:
        """Whether Rouh sends its copies to a bucket off this machine: one was checked there in the last
        eight days (offsite_sent, rouh/offsite.py). False whenever that cannot be read."""
        box = self._box("postgres")
        if not box:
            return False
        q = ("select case when to_regclass('public.offsite_sent') is null then 0 else (select count(*) from "
             "offsite_sent where checked_at > extract(epoch from now()) - 8 * 86400) end")
        r = run(["docker", "exec", box, "psql", "-U", "rouh", "-d", "rouh", "-Atqc", q], timeout=60)
        return not r.returncode and r.stdout.decode().strip() not in ("", "0")

    def hand_to_bucket(self) -> bool:
        """The owner, 10 December 2026: with a bucket, no backup stays on the machine, the ones made before
        an update included. So after a healthy update the database saved before it goes into the backup
        part's folder as a copy of its own (rouh-YYYYmmdd-HHMMSS.dump), where Rouh sends it to the bucket
        like a nightly copy, and the backup part removes it once it is checked there
        (guard/bin/rouh-backup). Without a bucket, or when it cannot be handed over, it stays here, the
        newest KEEP_BACKUPS kept. Whether it was handed over."""
        saved, self.saved = self.saved, None
        if saved is None or not saved.is_file() or not self.offsite_in_use():
            return False
        box = self._box("backup")
        stamp = re.match(r"(\d{8}-\d{6})-", saved.name)
        if not box or not stamp:
            return False
        name = f"rouh-{stamp.group(1)}.dump"
        with saved.open("rb") as fh:
            r = subprocess.run(["docker", "exec", "-i", "-u", "10001:10001", box, "sh", "-c",
                                'umask 077; d="${ROUH_BACKUP_DIR:-/backups}/daily"; cat > "$d/.$1.part" '
                                '&& mv -f "$d/.$1.part" "$d/$1" || { rm -f "$d/.$1.part"; exit 1; }', "sh", name],
                               stdin=fh, capture_output=True, timeout=3600, env=CLEAN_ENV)
        if r.returncode:
            say(f"The database saved before the update stays here: it could not be handed to the backup part "
                f"({(r.stderr or r.stdout).decode(errors='replace').strip()[-200:]})")
            return False
        saved.unlink()            # not "cleared": it is still on this disk, in the backups volume, until sent
        say(f"Handed the database saved before the update to the backup part as {name}: Rouh sends it to the "
            "bucket off this machine, and none stays here")
        return True

    #: Databases saved before an update, kept: the newest this many (the owner, 9 December 2026: the old
    #: drive held 30 GB of them, never removed).
    KEEP_BACKUPS = 2

    def trim_backups(self) -> list[dict]:
        """Only the newest KEEP_BACKUPS saved databases (``*.dump``) kept; anything else in the folder,
        a folder or a file of another kind, is not this tool's and is left. What went is in `cleared`."""
        dumps = sorted(p for p in self.backups.iterdir()
                       if p.name.endswith(".dump") and not p.name.startswith(".") and p.is_file() and not p.is_symlink())
        gone = []
        for old in dumps[:-self.KEEP_BACKUPS]:
            size = old.stat().st_size
            old.unlink()
            gone.append({"what": "backup", "name": old.name, "bytes": size})
            say(f"Removed {old.name}, an older saved database ({size / 2**30:.1f} GB)")
        self.cleared += gone
        return gone

    # ------------------------------------------------------------ old images

    def kept_refs(self) -> tuple[set[str], set[str]]:
        """The image references of the release in use and the one before (`back` needs its images), and
        the repositories they are in."""
        refs: set[str] = set()
        for name in ("current.json", "previous.json"):
            try:
                got = self.read_release(name)
            except Stop:
                got = None
            if got:
                refs |= {str(v) for v in (got[0].get("images") or {}).values() if v}
        return {_pinned(r) for r in refs}, {_repo(r) for r in refs}

    def prune_images(self) -> list[dict]:
        """After a healthy update: the images of the releases' own repositories that neither the release in
        use nor the one before names, and that no container (running or stopped) was made from, removed.
        Images of anything else on the machine are never looked at. What went is in `cleared`."""
        refs, repos = self.kept_refs()
        if not refs:
            return []
        used: set[str] = set()
        boxes = run(["docker", "ps", "-aq"], timeout=60).stdout.decode().split()
        if boxes:
            got = run(["docker", "inspect", "--format", "{{.Image}}", *boxes], timeout=120)
            used = {line.strip() for line in got.stdout.decode().splitlines() if line.strip()}
        ids = run(["docker", "images", "-q", "--no-trunc"], timeout=60).stdout.decode().split()
        gone = []
        for image_id in dict.fromkeys(ids):
            info = run(["docker", "image", "inspect", image_id], timeout=60)
            try:
                about = json.loads(info.stdout or b"[]")[0]
            except (ValueError, IndexError):
                continue
            names = list(about.get("RepoDigests") or []) + list(about.get("RepoTags") or [])
            mine = {_repo(n) for n in names}
            if not (mine & repos) or image_id in used or {_pinned(n) for n in names} & refs:
                continue
            size = int(about.get("Size") or 0)
            removed = run(["docker", "image", "rm", image_id], timeout=600)
            if removed.returncode:
                continue
            label = (names[0] if names else image_id).split("@")[0]
            gone.append({"what": "image", "name": label, "bytes": size})
            say(f"Removed an image no release here needs: {label} ({size / 2**30:.1f} GB)")
        self.cleared += gone
        return gone

    def hand_over_cleared(self) -> None:
        """What this update cleared, handed to Rouh's core (its data folder, host-cleanup.json), which
        writes it into What Rouh did with its nightly clean-up. Never stops an update."""
        if not self.cleared:
            return
        found = run(["docker", "ps", "-q", "--filter", f"label=com.docker.compose.project={PROJECT}",
                     "--filter", "label=com.docker.compose.service=core"], timeout=30).stdout.decode().split()
        if not found:
            return
        note = json.dumps({"at": time.time(), "cleared": self.cleared}).encode()
        got = run(["docker", "exec", "-i", "-u", "rouh", found[0], "sh", "-c",
                   "d=/data/rouh; [ -d \"$d\" ] || d=/data; cat > \"$d/host-cleanup.json.part\" && "
                   "mv \"$d/host-cleanup.json.part\" \"$d/host-cleanup.json\""], input=note, timeout=60)
        if got.returncode:
            say("What the update cleared could not be handed to Rouh: " + (got.stderr or b"").decode(errors="replace")[-200:])

    def code_check(self, r: dict, *, mark: bool = True) -> None:
        if run(["docker", "volume", "inspect", CODE_VOLUME], timeout=30).returncode:
            # A first install: the code comes with this start, so there is nothing older to check yet.
            return
            return
        i = r["images"]
        got = run(["docker", "run", "--rm", "--network", "none", "--entrypoint", "cat", i["guard"],
                   "/opt/rouh-guard/bin/check-base.sh"], timeout=120, check=True)
        script = self.stack / "check-base.sh"
        script.write_bytes(got.stdout)
        args = ["bash", str(script), "--base", i["base"], "--guard", i["guard"], "--code-volume", CODE_VOLUME,
                "--postgres", i["postgres"], "--name", "rouh-check"]
        if not run(["docker", "volume", "inspect", EXTRA_VOLUME], timeout=30).returncode:
            args += ["--extra-volume", EXTRA_VOLUME]
        c = run(args, timeout=3600)
        script.unlink(missing_ok=True)
        last = [line for line in c.stdout.decode(errors="replace").splitlines() if line.startswith("ROUH-CHECK ")]
        if not last:
            raise Stop(f"the check of base {r['level']} could not run ({(c.stderr or c.stdout).decode(errors='replace').strip()[-300:]}); "
                       "nothing changed, and it is tried again next time")
        if c.returncode:
            if mark:
                self.mark_failed(r["version"])
            raise Stop(f"base {r['level']} did not pass this Rouh's own checks, so nothing changed: {last[-1][:600]}")
        say(f"Base {r['level']} passed this Rouh's own checks")


# ---------------------------------------------------------------- the run memory a settings file left at the old default

#: One run's memory went from 4G to 8G by default on 17 December 2026 (Petar: "Can we set it for
#: everybody to be default 8G? I don't want other people's work to fail too."), but a settings
#: file copied from the example before then says ONE_RUN_MEMORY_MAX=4G itself, so a new default
#: alone never reached it. An update moves the line on, but only where it is the example's own,
#: untouched: the value 4G under the example's comment that says "such as 4G". Any other value, or
#: a 4G line written without that comment, was set on purpose and is left as it is.
RUN_MEMORY_WAS = "# The most memory one run may hold, such as 4G; a run over it is ended, with"
RUN_MEMORY_NOW = "# The most memory one run may hold, such as 8G; a run over it is ended, with"
RUN_MEMORY = 8 << 30
#: The worker's own default and the comment the example puts right above it: a worker of 6g has
#: no room for a run of 8G beside the program, so on a machine with the memory for it the update
#: gives an untouched worker 10g, and on a smaller one the run gets what the worker leaves.
WORKER_MEMORY_COMMENT = "# Past 85% of it no run starts and the one left unwatched longest is closed."
WORKER_DEFAULT, WORKER_ROOMY = 6 << 30, 10 << 30
#: What the worker keeps besides its biggest run: the program and the runs left at their prompt
#: (one/scheduler.py, WORKER_KEEPS, which keeps a run to the same room whatever the file says).
WORKER_KEEPS = 2 << 30
#: The least memory a machine has for an untouched worker to be given 10g: 10g, about 2 GB for
#: the rest of the stack, and some for the machine itself. A machine sold as 16 GB says a little less.
MACHINE_FOR_ROOMY = 15 << 30


def _bytes(value: str) -> int | None:
    """A size as Compose and the one program read it (6g, 8G, 6144m, 512MiB, a plain number of
    bytes), in bytes; None when it is not one."""
    m = re.fullmatch(r"\s*['\"]?(\d+(?:\.\d+)?)\s*([kmgt]?)i?b?['\"]?\s*", value, re.I)
    if not m:
        return None
    return int(float(m.group(1)) * {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30, "t": 1 << 40}[m.group(2).lower()])


def _gb(n: int) -> str:
    return f"{n >> 30}G" if n % (1 << 30) == 0 else f"{n >> 20}M"


def machine_memory(meminfo: str = "/proc/meminfo") -> int:
    """This machine's memory, in bytes; 0 when it cannot be read."""
    try:
        for line in Path(meminfo).read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return 0


def run_memory_room(worker: int) -> int:
    """The most one run may hold in a worker of ``worker`` bytes (one/scheduler.py run_memory_room)."""
    return max(worker - WORKER_KEEPS, worker // 2)


def fit_run_memory(text: str, machine: int) -> tuple[str, list[str]]:
    """The settings file's text with an untouched ONE_RUN_MEMORY_MAX moved to 8G and, where an
    untouched worker has no room for that and the machine has, the worker given 10g; with what
    changed, in words. Nothing to change: the same text and no words.

    Untouched is the example's own line under the example's own comment: 4G, the default until 17
    December 2026, or 8G, the default since, when the worker has no room for it. A worker is
    untouched when it is 6g right under the example's comment, or has no line at all.
    """
    lines = text.splitlines()
    run_at = [i for i, line in enumerate(lines) if line.startswith("ONE_RUN_MEMORY_MAX=")]
    if not run_at:
        return text, []
    i = run_at[-1]
    value = lines[i].split("=", 1)[1].strip().strip("'\"")
    above = lines[max(0, i - 5):i]
    if value.upper() == "4G" and RUN_MEMORY_WAS in above:
        old = True
    elif value.upper() == "8G" and RUN_MEMORY_NOW in above:
        old = False
    else:
        return text, []
    worker_at = [j for j, line in enumerate(lines) if line.startswith("ROUH_WORKER_MEMORY=")]
    worker_value = lines[worker_at[-1]].split("=", 1)[1] if worker_at else ""
    worker = _bytes(worker_value) if worker_value.strip() else WORKER_DEFAULT
    if worker is None:
        return text, []
    worker_untouched = (not worker_at or not worker_value.strip()
                        or (worker == WORKER_DEFAULT and worker_at[-1] > 0 and lines[worker_at[-1] - 1] == WORKER_MEMORY_COMMENT))
    said: list[str] = []
    if run_memory_room(worker) < RUN_MEMORY and worker_untouched and machine >= MACHINE_FOR_ROOMY:
        if worker_at:
            lines[worker_at[-1]] = f"ROUH_WORKER_MEMORY={WORKER_ROOMY >> 30}g"
        else:
            lines.append(f"ROUH_WORKER_MEMORY={WORKER_ROOMY >> 30}g")
        said.append(f"The worker may hold {WORKER_ROOMY >> 30}g, not {_gb(worker).lower()}, so a run of 8G has room "
                    f"beside the program (this machine has {(machine + (1 << 29)) >> 30} GB)")
        worker = WORKER_ROOMY
    want = min(RUN_MEMORY, run_memory_room(worker) // (1 << 30) << 30)
    if old and want > (4 << 30):
        lines[i] = f"ONE_RUN_MEMORY_MAX={_gb(want)}"
        lines[max(0, i - 5) + above.index(RUN_MEMORY_WAS)] = RUN_MEMORY_NOW
        said.append(f"One run may hold {_gb(want)}, not 4G, the old default"
                    + ("" if want == RUN_MEMORY else f": all a worker of {_gb(worker).lower()} has room for"))
    # A worker too small for more, on a machine too small for a bigger one, keeps 4G as it is: the
    # program would keep a run to that room anyway (one/scheduler.py run_memory_max).
    if not said:
        return text, []
    return "\n".join(lines) + ("\n" if text.endswith("\n") else ""), said


# ---------------------------------------------------------------- the commands


def switch(m: Machine, r: dict, *, going_back: str) -> bool:
    """Puts release r's stack in place and starts it. Healthy: True, and what was kept is dropped.
    Not healthy, or anything going wrong on the way, even an interruption: what was there before is
    put back and started again, and False (or the error) comes back. going_back names what runs then."""
    kept = m.keep()
    started = False
    try:
        m.prepare(r)
        started = True
        m.up()
        if m.healthy():
            m.drop(kept)
            return True
    except BaseException:
        m.put_back(kept)
        if started:
            say(f"Stopped part way; {going_back} is started again")
            m.up()
        raise
    m.put_back(kept)
    m.up()
    say(f"Not healthy within {int(HEALTH_TIMEOUT // 60)} minutes; {going_back} runs again: "
        + ("every part is healthy" if m.healthy() else "not every part is healthy"))
    return False


#: The signed release of the newest base, on rouh-core's GitHub Releases: base.yml puts the very file it
#: sent rouh.land there as release.json, on the release it marks as GitHub's latest.
GITHUB_RELEASE = os.environ.get("ROUH_GITHUB_RELEASE_FILE") or \
    f"https://github.com/{mac_release.ORG}/rouh-core/releases/latest/download/release.json"


def github_release() -> bytes:
    req = urllib.request.Request(GITHUB_RELEASE, headers={"User-Agent": mac_release.UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read(4 * 1024 * 1024)
    except (urllib.error.URLError, OSError) as e:
        raise mac_release.FetchError(f"{GITHUB_RELEASE} could not be read ({getattr(e, 'reason', e)})") from None


def newest_release(release_file: str | None, line: str) -> tuple[dict, bytes]:
    """rouh.land's newest release of the line (or the file given), its signature and shape checked."""
    if release_file:
        data = Path(release_file).read_bytes()
    else:
        # The same signed releases, at the address that names no platform (task 186: Linux and
        # Windows read /release/); /mac/release/ only when rouh.land does not answer that yet.
        try:
            data = json.dumps(mac_release._get(f"/release/{line}.json")).encode()
        except mac_release.FetchError:
            try:
                data = json.dumps(mac_release._get(f"/mac/release/{line}.json")).encode()
            except mac_release.FetchError as e:
                # rouh.land does not answer (task 98, gap G21): the same signed file, from the newest
                # base release on rouh-core's GitHub Releases, checked below exactly as rouh.land's.
                try:
                    data = github_release()
                except mac_release.FetchError as also:
                    raise Stop(f"refused: rouh.land did not hand out the newest release: {e}; "
                               f"and GitHub's could not be read: {also}; nothing changed")
                say(f"rouh.land did not answer ({e}); took the signed release from GitHub")
    try:
        new = mac_release.check_release(json.loads(data))
    except (ValueError, KeyError, json.JSONDecodeError) as e:
        raise Stop(f"refused: the release is not one this trusts ({e}); nothing changed")
    if new.get("channel") != mac_release.CHANNEL:
        raise Stop(f"refused: a release of the channel {new.get('channel')!r}, not {mac_release.CHANNEL!r}; nothing changed")
    return new, data


def update(m: Machine, release_file: str | None) -> int:
    cur = m.read_release("current.json")
    if cur is None and (m.root / "release.json").exists():
        # A machine set up by hand (INSTALL-LINUX.md before this): its release, if it is one, is the one in use.
        data = (m.root / "release.json").read_bytes()
        try:
            cur = mac_release.check_release(json.loads(data), kept=True), data
            say(f"Taken as the release in use: release.json, base {cur[0]['level']}")
        except (ValueError, KeyError, json.JSONDecodeError):
            cur = None
    # Before the release is read, so a machine already up to date takes it too, below.
    fitted = m.fit_run_memory()
    new, data = newest_release(release_file, cur[0]["line"] if cur else mac_release.CHANNEL)
    if cur and new["line"] != cur[0]["line"]:
        raise Stop(f"refused: a release of line {new['line']}, and this Rouh is on line {cur[0]['line']}; nothing changed")
    if cur and new["version"] <= cur[0]["version"]:
        say(f"Up to date: base {cur[0]['level']}, release {cur[0]['version']}")
        # The settings file changed: the stack in use is made again with it, as `apply` does.
        return apply(m) if fitted and (m.releases / "current.json").exists() else 0
    if new["version"] in m.failed():
        raise Stop(f"release {new['version']} failed here before and is not tried again; nothing changed")
    say(f"Updating to base {new['level']}, release {new['version']}, from base {cur[0]['level']}" if cur else
        f"Downloading Rouh: base {new['level']}, release {new['version']}")

    next_env = m.stack / "release.next.env"
    next_env.write_text(m.release_env_text(new, m.settings))
    next_ref = m.stack / "reference.next.yml"
    next_ref.write_text(new["compose"])
    try:
        run(m.compose(next_ref, "pull", "--quiet", env=next_env), check=True)
    finally:
        next_env.unlink(missing_ok=True)
        next_ref.unlink(missing_ok=True)
    if cur:
        m.backup(new["level"])
    m.code_check(new)
    if not cur:
        # A first start: nothing to go back to, and its first start may take longer than the wait.
        m.prepare(new)
        m.up()
        m.make_current(data)
        well = m.healthy()
        if not well:
            # A first start fills the database and the worker's home, and a part can be refused
            # once while another is still on its way: started once more, and waited for again.
            say("Not every part is healthy yet: starting the stack once more")
            m.up()
            well = m.healthy()
        say(f"Started base {new['level']} (release {new['version']}): " + ("every part is healthy" if well else
            f"not every part is healthy after {int(HEALTH_TIMEOUT // 60)} minutes; `status` and Compose's logs say more"))
        return 0
    if not (m.releases / "current.json").exists():
        (m.releases / "current.json").write_bytes(cur[1])   # the hand-set-up machine's, so it becomes previous.json
    if switch(m, new, going_back=f"base {cur[0]['level']}"):
        m.make_current(data)
        say(f"Updated to base {new['level']} (release {new['version']}): every part is healthy")
        after_update(m)
        return 0
    m.mark_failed(new["version"])
    return 1


def _repo(ref: str) -> str:
    """An image reference's repository: without its digest, or its tag (a colon after the last slash)."""
    ref = ref.split("@", 1)[0]
    head, _, tail = ref.rpartition("/")
    return f"{head}/{tail.split(':', 1)[0]}" if head else tail.split(":", 1)[0]


def _pinned(ref: str) -> str:
    """An image reference as Docker lists it: ``repository@digest`` when it has a digest (its tag left
    out), else as it is."""
    return f"{_repo(ref)}@{ref.split('@', 1)[1]}" if "@" in ref else ref


def after_update(m: Machine) -> None:
    """After a healthy update: the database saved before it sent on to the bucket (when there is one), old
    images removed and what went handed to Rouh. Never undoes the update."""
    try:
        m.hand_to_bucket()
    except Exception as e:  # noqa: BLE001 - the copy stays here, the newest two kept
        say(f"The database saved before the update stays here: {e}")
    try:
        m.prune_images()
    except Exception as e:  # noqa: BLE001 - the update went through; the images wait for the next one
        say(f"Old images were not removed this time: {e}")
    try:
        m.hand_over_cleared()
    except Exception as e:  # noqa: BLE001
        say(f"What the update cleared could not be handed to Rouh: {e}")


def prepare_only(m: Machine, release_file: str | None) -> int:
    """The newest release's images pulled and its stack written, and nothing started: for a kept
    Rouh brought back into a fresh machine before its first start (``rouh install``, Bring back)."""
    if m.read_release("current.json") is not None:
        raise Stop("this machine runs a Rouh already: prepare is only for before a first start")
    new, _ = newest_release(release_file, mac_release.CHANNEL)
    say(f"Getting base {new['level']} (release {new['version']}) ready, without starting it")
    m.release_env.write_text(m.release_env_text(new, m.settings))
    m.reference.write_text(new["compose"])
    run(m.compose(m.reference, "pull", "--quiet"), check=True)
    m.prepare(new)
    return 0


def hardware_cmd(m: Machine, recreate: bool) -> int:
    """The graphics card put in, or taken out of, the stack in use, in place, keeping everything
    else in it; with ``--recreate`` the worker started again on it (every run in it is carried on)."""
    if not m.stack_file.is_file():
        raise Stop("there is no stack in use here yet: run update first")
    stack = json.loads(m.stack_file.read_text())
    before = json.dumps(stack, sort_keys=True)
    said = add_hardware(stack, on=m.gpu_on())
    say(said)
    if json.dumps(stack, sort_keys=True) == before:
        say("The stack in use already says so.")
    else:
        backup = m.stack_file.with_name(f"stack.json.before-hardware-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(m.stack_file, backup)
        tmp = m.stack_file.with_name("stack.json.new")
        tmp.write_text(json.dumps(stack, indent=1))
        os.chmod(tmp, 0o600)
        os.replace(tmp, m.stack_file)
        say(f"The stack in use is changed; the one before is {backup.name}.")
    # Compose recreates the worker only when what it runs differs from the file, so asking again
    # is safe, and a worker that never took an earlier change takes it now.
    if not recreate:
        say("The worker takes it when it is next started (rouh update, or this again with --recreate).")
        return 0
    r = run(m.compose(m.stack_file, "up", "--detach", "--no-deps", "worker"), timeout=900)
    if r.returncode:
        say("The worker could not be started on it: "
            + (r.stderr or r.stdout).decode(errors="replace").strip()[-300:])
        return 1
    say("The worker was started again with it.")
    return 0


def apply(m: Machine) -> int:
    cur = m.read_release("current.json")
    if cur is None:
        raise Stop("no release in use yet: run update first")
    m.fit_run_memory()
    before = m.stack_file.read_bytes() if m.stack_file.exists() else None
    kept = m.keep()
    try:
        m.prepare(cur[0])
    except BaseException:
        m.put_back(kept)
        raise
    if before == m.stack_file.read_bytes():
        m.drop(kept)
        say("Nothing to start: the stack in use is the same.")
        return 0
    m.put_back(kept)
    if switch(m, cur[0], going_back="the stack before"):
        say("Applied: every part is healthy")
        return 0
    return 1


def back(m: Machine) -> int:
    cur, prev = m.read_release("current.json"), m.read_release("previous.json")
    if not cur or not prev:
        raise Stop("there is no release before this one to go back to")
    if prev[0]["version"] in m.failed():
        raise Stop(f"the release before, base {prev[0]['level']}, failed here; there is nothing to go back to")
    if switch(m, prev[0], going_back=f"base {cur[0]['level']}"):
        m.mark_failed(cur[0]["version"])
        (m.releases / "current.json").write_bytes(prev[1])
        (m.releases / "previous.json").write_bytes(cur[1])
        say(f"Back on base {prev[0]['level']}. Base {cur[0]['level']} is not taken again by itself.")
        return 0
    say(f"Base {prev[0]['level']} did not come up healthy, so Rouh stays on base {cur[0]['level']}")
    return 1


def status(m: Machine) -> int:
    cur = m.read_release("current.json")
    if not cur:
        say("No release in use yet.")
        return 0
    say(mac_release.describe_release(cur[0]))
    if m.applied.exists():
        a = json.loads(m.applied.read_text())
        say(f"  the stack in use: {a['source']}" + "".join(f"\n  refused: {x}" for x in a.get("refused") or []))
    return 0


def restore(m: Machine, name: str) -> int:
    """A nightly copy of the database put back: the core stopped, the copy restored by the backup
    part (guard/bin/rouh-backup restore), and the core started again."""
    if not m.stack_file.exists():
        raise Stop("no stack in use yet: run update first")
    stack = json.loads(m.stack_file.read_text())
    if "backup" not in (stack.get("services") or {}):
        raise Stop("the stack in use has no backup part, so it has no nightly copies to put back")
    run(m.compose(m.stack_file, "stop", "core"), timeout=300, check=True)
    try:
        r = run(m.compose(m.stack_file, "exec", "-T", "backup", "/opt/rouh-guard/bin/rouh-backup", "restore",
                          name or "newest"), timeout=3600)
        say((r.stdout + r.stderr).decode(errors="replace").strip()[-1200:])
    finally:
        run(m.compose(m.stack_file, "up", "--detach"), timeout=1800)
    if r.returncode:
        say("Nothing was put back; Rouh runs on as it was.")
        return 1
    say("Rouh is started again on the database as it was then: " + ("every part is healthy" if m.healthy() else
        "not every part is healthy yet; `status` and Compose's logs say more"))
    return 0


#: Run by the base image, as root in a box with no network, with the bundle on its stdin: the two
#: keys put where the core's start expects them, with the owner and mode it gives them
#: (guard/bin/rouh-core-entrypoint), the data directory and the workspace into core-data, the store
#: of files into one-run (/run/one/files in the stack) and the worker's part (bundle version 3: the
#: chats' sessions, the one program's data, the worker's sign-ins) into worker-home, every file
#: given to rouh (10001, the core's and the worker's user alike). Unpacked with tarfile's "data" filter, so nothing in a bundle can reach
#: outside the two folders; nothing of a key is ever printed.
PLACE = r"""
import os, sys, tarfile
TOP = sys.argv[1]
DATA, KEYS = "/data", "/keys"
DATA_DIR, WORKSPACE = DATA + "/rouh", DATA + "/workspace"
# The one store of files (rouh/filestore.py), /run/one/files in the stack, in the one-run volume; and
# the worker's home, the worker-home volume (one/backup.py), mounted here at these two.
ONE_RUN, HOME = "/one-run", "/worker-home"
FILES_DIR = ONE_RUN + "/files"
places = {TOP + "/data/": DATA_DIR, TOP + "/workspace/": WORKSPACE, TOP + "/files/": FILES_DIR,
          TOP + "/worker/home/": HOME,
          # The worker's files with long names in a copy made before 9 December 2026, 13:30 UTC (bundle
          # versions 3 and 4), which kept their name in the worker's own tar, home/..., at the top.
          "home/": HOME}
names = {DATA_DIR: "data", WORKSPACE: "workspace", FILES_DIR: "files", HOME: "worker"}
# An absolute link is made again only when it points where that part's own container keeps what it
# points at: Rouh's data (/data), the store of files (/run/one/files), the worker's home and /run/one.
# A chat's attachment in the data directory is a link into the store of files (rouh/filestore.py):
# until task 225 (gap G-13, 9 December 2026) the data directory's were left out, 17 of Mozart's, so
# those attachments did not open after a restore although their files came back.
LINKS_TO = {DATA_DIR: ("/data/", "/run/one/files/"), WORKSPACE: ("/data/", "/run/one/files/"),
            FILES_DIR: ("/run/one/files/",), HOME: ("/home/rouh/", "/run/one/")}
for d in (DATA, DATA_DIR, WORKSPACE):
    os.makedirs(d, exist_ok=True)
    os.chmod(d, 0o750)
os.makedirs(FILES_DIR, exist_ok=True)
os.chmod(FILES_DIR, 0o2770)
os.chown(KEYS, 10001, 10002)
os.chmod(KEYS, 0o750)
counts = {"data": 0, "workspace": 0, "files": 0, "worker": 0, "keys": 0, "links": 0}
# Each link left out, by where it was and where it pointed: said, never only counted.
left_out = []


def leave_out(m, root):
    counts["links"] += 1
    left_out.append("%s/%s -> %s" % (names.get(root, root), m.name, m.linkname or "?"))


# A task folder's `files`, Rouh's link into its file store (rouh/filestore.py), is a link to an
# absolute path, which tarfile's data filter refuses. One that points inside /data, where every
# stack keeps its store, is made again as it was; any other absolute link is left out, and
# counted. True when the member was dealt with here.
def store_link(m, root):
    if not (m.issym() and os.path.isabs(m.linkname)):
        return False
    name = os.path.normpath(m.name)
    target = os.path.normpath(m.linkname)
    if name.startswith("..") or os.path.isabs(name) or not any(
            (target + "/").startswith(p) for p in LINKS_TO.get(root, ())):
        leave_out(m, root)
        return True
    dest = os.path.join(root, name)
    parent = os.path.dirname(dest)
    os.makedirs(parent, exist_ok=True)
    real_root = os.path.realpath(root)
    if os.path.realpath(parent) != real_root and not os.path.realpath(parent).startswith(real_root + os.sep):
        leave_out(m, root)
        return True
    if os.path.islink(dest):
        os.unlink(dest)
    elif os.path.lexists(dest):
        leave_out(m, root)
        return True
    os.symlink(target, dest)
    counts[names[root]] += 1
    return True


def keep(path, src, mode):
    tmp = path + ".new"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(src.read().strip() + b"\n")
    os.chown(tmp, 10001, 10001)
    os.chmod(tmp, mode)
    os.replace(tmp, path)
    counts["keys"] += 1


RESTORE = DATA_DIR + "/restore"
CODE_FILES = {TOP + "/code/" + n: n for n in ("code.bundle", "code.json", "ledger.json", "update.json", "settings.json")}
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as t:
    for m in t:
        if m.name in CODE_FILES and m.isfile():
            # Rouh's own code and its update ledger (task 98, gap G19): kept aside in the data directory,
            # nothing of it run, until it is put in the code volume and checked.
            os.makedirs(RESTORE, mode=0o700, exist_ok=True)
            m.name = CODE_FILES[m.name]
            t.extract(m, RESTORE, filter="data")
            counts["code"] = counts.get("code", 0) + 1
        elif m.name == TOP + "/keys/encryption.key":
            keep(KEYS + "/encryption.key", t.extractfile(m), 0o400)
        elif m.name == TOP + "/keys/django-secret.key":
            keep(DATA_DIR + "/django-secret.key", t.extractfile(m), 0o600)
        elif m.name.startswith(TOP + "/keys/more/") and m.isfile():
            # The rest of the keys volume (bundle version 4, task 225 gap G8): the model keys, the
            # owner's grants and the servers' logins, as the key proxy and the core read them.
            name = m.name[len(TOP + "/keys/more/"):]
            if name and "/" not in name and not name.startswith(".") and name != "encryption.key":
                tmp = KEYS + "/" + name + ".new"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "wb") as out:
                    out.write(t.extractfile(m).read())
                os.chown(tmp, 10001, 10002)
                os.chmod(tmp, (m.mode & 0o640) or 0o440)
                os.replace(tmp, KEYS + "/" + name)
                counts["keys"] += 1
        else:
            for prefix, root in places.items():
                if m.name.startswith(prefix):
                    m.name = m.name[len(prefix):]
                    if m.islnk() and m.linkname.startswith(prefix):
                        m.linkname = m.linkname[len(prefix):]
                    if store_link(m, root):
                        break
                    try:
                        t.extract(m, root, filter="data")
                    except tarfile.FilterError:
                        # A link that leads out of its part, or anything else the data filter refuses:
                        # left out and named, never the whole import stopped for it.
                        leave_out(m, root)
                        break
                    counts[names[root]] += 1
# The workspace's own remote, if it had one (GitHub, on a server), is kept under another name: in a
# stack, origin is the stack's own main, which the core's start makes from this workspace.
# Named by --git-dir, and with the search for a repository stopped at the volume, so git never
# looks above the workspace for one: a .git that is not a repository changes nothing at all.
if os.path.isdir(WORKSPACE + "/.git"):
    import subprocess
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": DATA}
    git = ["git", "-c", "safe.directory=*", "--git-dir", WORKSPACE + "/.git", "--work-tree", WORKSPACE]
    real = subprocess.run(git + ["rev-parse", "--absolute-git-dir"], capture_output=True, text=True, env=env)
    if real.returncode == 0 and real.stdout.strip() == os.path.realpath(WORKSPACE + "/.git") and \
            subprocess.run(git + ["remote", "get-url", "origin"], capture_output=True, env=env).returncode == 0:
        subprocess.run(git + ["remote", "rename", "origin", "before-import"], capture_output=True, env=env)
for root in (DATA_DIR, WORKSPACE, ONE_RUN, HOME):
    for here, dirs, files in os.walk(root):
        for n in [here] + [os.path.join(here, x) for x in dirs + files]:
            os.lchown(n, 10001, 10001)
os.chown(DATA, 10001, 10001)
for line in left_out[:40]:
    print("left out: " + line)
if len(left_out) > 40:
    print("left out: and %d more" % (len(left_out) - 40))
print("%(keys)d key(s), %(data)d entries of the data directory, %(workspace)d of the workspace, "
      "%(files)d of the store of files and %(worker)d of the worker's home (chats' sessions, runs)" % counts
      + (", %(links)d link(s) to elsewhere left out" % counts if counts["links"] else ""))
"""


#: Run by the base image, as root in a box with no network, with core-data at /data and the stack's
#: empty code volume at /code: Rouh's own code out of the bundle's `git bundle`, with every
#: branch, tag and commit it had, checked out at the commit it was at, given to rouh; the record of the
#: release it was installed from put back in .git, and the update ledger beside its data. Nothing of
#: it runs here: the release's protected core checks it next (task 98, gap G19).
FILL_CODE = r"""
import json, os, shutil, subprocess, sys
RESTORE, CODE, UPDATE = "/data/rouh/restore", "/code", "/data/rouh/code-update"
about = json.load(open(RESTORE + "/code.json"))
if os.listdir(CODE):
    sys.exit("the code volume is not empty")
git = ["git", "-c", "safe.directory=*", "-c", "init.defaultBranch=main", "-C", CODE]
def run(*args):
    r = subprocess.run(git + list(args), capture_output=True, text=True)
    if r.returncode:
        sys.exit("git " + args[0] + ": " + (r.stderr or r.stdout).strip()[-300:])
    return r.stdout.strip()
subprocess.run(["git", "init", "-q", CODE], check=True, capture_output=True)
run("fetch", "-q", "--update-head-ok", RESTORE + "/code.bundle", "+refs/*:refs/*")
branch = about.get("branch") or ""
if branch:
    run("symbolic-ref", "HEAD", "refs/heads/" + branch)
    run("reset", "-q", "--hard", about["head"])
else:
    run("checkout", "-q", "--detach", about["head"])
if run("rev-parse", "HEAD") != about["head"]:
    sys.exit("the code is not at the commit the bundle names")
if about.get("installed"):
    json.dump(about["installed"], open(CODE + "/.git/rouh-installed.json", "w"))
json.dump({"head": about["head"], "branch": branch, "commits": about.get("commits"),
           "made_at": os.environ.get("MADE_AT", "")}, open(CODE + "/.git/rouh-restored.json", "w"))
os.makedirs(UPDATE, exist_ok=True)
for src, dst in (("ledger.json", "ledger.json"), ("settings.json", "settings.json"), ("update.json", "state.json")):
    if os.path.isfile(RESTORE + "/" + src) and not os.path.exists(UPDATE + "/" + dst):
        doc = json.load(open(RESTORE + "/" + src))
        if dst == "state.json":
            # What an update was doing at the moment of the copy is not under way here.
            for k in ("pending", "busy", "continue_update", "run", "ride"):
                doc.pop(k, None)
        json.dump(doc, open(UPDATE + "/" + dst, "w"))
for root in (CODE, UPDATE):
    for here, dirs, files in os.walk(root):
        for n in [here] + [os.path.join(here, x) for x in dirs + files]:
            os.lchown(n, 10001, 10001)
print(run("log", "-1", "--format=%h %s"))
"""


def import_code(about: dict, project: str, base: str, guard: str, check) -> bool:
    """Rouh's own code out of the bundle (version 2), put in the fresh stack's code volume and checked
    by the release's own protected core, as an update is checked, before anything runs on it. True
    when it passed and is the code the stack starts with; False, said plainly, when the bundle has no
    code or the code did not pass: then the code volume is left empty, the stack starts on the newest
    tested Rouh as any new stack does, and the code is kept in core-data at rouh/restore/code.bundle.
    `check` is the check of a code volume (Machine.code_check)."""
    code = about.get("code") or {}
    if not code.get("head"):
        say("The bundle holds no code of its own (it was made before 25 November 2026): the stack starts on the "
            "newest tested Rouh.")
        return False
    vol, data, extra = f"{project}_code", f"{project}_core-data", f"{project}_extra"
    if not run(["docker", "volume", "inspect", vol], timeout=30).returncode:
        raise Stop(f"the stack {project} has a code volume already; nothing more changed")
    for name, v in (("code", vol), ("extra", extra)):
        run(["docker", "volume", "create", "--label", f"com.docker.compose.project={project}",
             "--label", f"com.docker.compose.volume={name}", v], timeout=60, check=True)
    say(f"Putting Rouh's own code in: {code.get('commits', 0)} commits, at {str(code['head'])[:12]}")
    r = run(["docker", "run", "--rm", "--network", "none", "--user", "0:0", "--cap-drop", "ALL",
             "--cap-add", "CHOWN", "--cap-add", "DAC_OVERRIDE", "--cap-add", "FOWNER",
             "--security-opt", "no-new-privileges:true", "-e", f"MADE_AT={about.get('made_at', '')}",
             "-v", f"{data}:/data", "-v", f"{vol}:/code",
             "--entrypoint", "python", base, "-I", "-c", FILL_CODE], timeout=1800)
    if r.returncode:
        run(["docker", "volume", "rm", vol], timeout=60)
        say(f"Rouh's own code could not be put in ({(r.stderr or r.stdout).decode(errors='replace').strip()[-300:]}): "
            "the stack starts on the newest tested Rouh, and the code is kept in core-data at rouh/restore/code.bundle.")
        return False
    # The libraries its genes added, held to the base's own pins, as the first start does for new code.
    gv = f"{project}-restore-guard"
    run(["docker", "volume", "create", gv], timeout=60)
    try:
        run(["docker", "run", "--rm", "--network", "none", "--user", "0:0", "--cap-drop", "ALL", "--cap-add", "CHOWN",
             "--cap-add", "DAC_OVERRIDE", "--cap-add", "FOWNER", "-v", f"{gv}:/out",
             "--entrypoint", "/opt/rouh-guard/bin/rouh-guard-install", guard, "/out"], timeout=300, check=True)
        lib = run(["docker", "run", "--rm", "--user", "0:0", "-v", f"{gv}:/opt/rouh-guard:ro", "-v", f"{vol}:/code:ro",
                   "-v", f"{extra}:/extra", "--entrypoint", "python3", base,
                   "/opt/rouh-guard/bin/rouh-code-install", "--extra-only", "/code"], timeout=1800)
        if lib.returncode:
            say("The libraries its own code adds could not all be put in; the check says whether it runs without them.")
    finally:
        run(["docker", "volume", "rm", gv], timeout=60)
    try:
        check()
    except Stop as e:
        run(["docker", "volume", "rm", vol], timeout=60)
        say(f"Rouh's own code did not pass the protected core's check, so it does not run: {e}. The stack starts "
            "on the newest tested Rouh instead, and the code is kept in core-data at rouh/restore/code.bundle.")
        return False
    say("Rouh's own code passed the protected core's check: the stack starts on it, its database is brought up "
        "to it on the first start, and the ordinary update takes it on to any newer release.")
    return True


def import_bundle(path: Path, compose: list[str], project: str, base: str, *, wait: float = 300) -> dict:
    """An existing Rouh's bundle (rouh/bundle.py) put into a fresh stack before its first start: its
    database restored into the stack's PostgreSQL, its encryption key into the keys volume as
    encryption.key, its Django key, data directory and workspace into core-data. compose is the
    stack's own Compose command (its files and settings files), project its name, base the
    release's base image. PostgreSQL runs only while the database is put in; nothing else starts."""
    try:
        about = rouh_bundle.read_about(str(path))
        say(f"The bundle is {rouh_bundle.describe(about)}.")
        rouh_bundle.check_dump(str(path), about)
        rouh_bundle.check_code(str(path), about)
    except rouh_bundle.NotABundle as e:
        raise Stop(f"{path} cannot be brought in: {e}; nothing changed")
    if not about.get("encryption_key"):
        say("It holds no encryption key: the Rouh it came from had sealed nothing, or kept its key elsewhere. "
            "Anything sealed in its database will not open here.")
    there = run(["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"], timeout=30).stdout.split()
    if there:
        raise Stop(f"the stack {project} has containers already: a Rouh is brought in only before a stack's first "
                   "start. Nothing changed")
    # The worker's home and /run/one too (bundle version 3: the chats' sessions, the one program's data,
    # the store of files): a stack that has them has run already.
    fresh = ("pgdata", "keys", "core-data", "worker-home", "one-run")
    for vol in fresh:
        if not run(["docker", "volume", "inspect", f"{project}_{vol}"], timeout=30).returncode:
            raise Stop(f"the stack {project} has its {vol} volume already, so it is not a fresh one: a Rouh is brought "
                       "in only before a stack's first start. Nothing changed (to start afresh and lose what is there: "
                       f"docker volume rm {' '.join(f'{project}_{v}' for v in fresh)})")
    for vol in fresh:
        run(["docker", "volume", "create", "--label", f"com.docker.compose.project={project}",
             "--label", f"com.docker.compose.volume={vol}", f"{project}_{vol}"], timeout=60, check=True)

    say("Putting the database in")
    run(compose + ["up", "--detach", "--no-deps", "postgres"], timeout=600, check=True)
    try:
        end = time.monotonic() + wait
        while _ps(run(compose + ["ps", "--all", "--format", "json", "postgres"], timeout=60).stdout).get(
                "postgres", {}).get("Health") != "healthy":
            if time.monotonic() > end:
                raise Stop("PostgreSQL did not come up to take the database; the three volumes are left as they are")
            time.sleep(3)
        # Into the container whole first, so pg_restore reads a file it can seek in, with several jobs
        # at once (a 14 GB database: 10 minutes with four, against more than twice that with one).
        restore_sh = ("set -e; f=/tmp/rouh-import.dump; trap 'rm -f $f' EXIT; cat > $f; "
                      f"pg_restore -U rouh -d rouh --no-owner --no-privileges -j {IMPORT_JOBS} $f")
        with tarfile.open(path, mode="r:") as t, tempfile.TemporaryFile() as err:
            p = subprocess.Popen(compose + ["exec", "-T", "postgres", "sh", "-c", restore_sh], stdin=subprocess.PIPE,
                                 stdout=subprocess.DEVNULL, stderr=err, env=CLEAN_ENV)
            try:
                shutil.copyfileobj(t.extractfile(rouh_bundle.DUMP), p.stdin, 1 << 20)
            finally:
                p.stdin.close()
            code = p.wait(timeout=7200)
            err.seek(0)
            said = err.read().decode(errors="replace")
        errors = [line for line in said.splitlines() if "error:" in line]
        if code and not errors:
            raise Stop(f"the database could not be put in: {said.strip()[-400:]}")
        if errors:
            # Every one written down, never only counted.
            (Path(os.environ.get("ROUH_IMPORT_LOG_DIR") or tempfile.gettempdir()) / f"{project}-import-errors.txt").write_text(
                "\n".join(errors) + "\n")
        # Two things a server may have that PostgreSQL's image has not, each with Rouh's own way
        # round it: ParadeDB's pg_search (Rouh ranks its words in PostgreSQL itself,
        # rouh/synapse/search.py), and Hunspell's Bulgarian dictionary files (Synapse's word forms
        # fall back to plain lower-casing, as migration 0062 does on any machine without them).
        bulgarian = [line for line in errors if "tsearch_data" in line or "bg_hunspell" in line]
        other = [line for line in errors if line not in bulgarian
                 and not any(w in line for w in ("pg_search", "bm25", "paradedb", "schema \"pdb\""))]
        if other:
            raise Stop(f"{len(errors)} part(s) of the database could not be put in, so it is not brought in: "
                       + " | ".join(other[:4])[:900])
        if bulgarian:
            fix = ("DO $$ BEGIN IF to_regnamespace('synapse') IS NOT NULL AND NOT EXISTS (SELECT 1 FROM pg_ts_dict d "
                   "JOIN pg_namespace n ON n.oid = d.dictnamespace WHERE n.nspname = 'synapse' AND d.dictname = 'bg_hunspell') "
                   "THEN CREATE TEXT SEARCH DICTIONARY synapse.bg_hunspell (TEMPLATE = pg_catalog.simple); "
                   "IF EXISTS (SELECT 1 FROM pg_ts_config c JOIN pg_namespace n ON n.oid = c.cfgnamespace "
                   "WHERE n.nspname = 'synapse' AND c.cfgname = 'bg') THEN ALTER TEXT SEARCH CONFIGURATION synapse.bg "
                   "ALTER MAPPING FOR word, hword, hword_part WITH synapse.bg_hunspell, simple; END IF; END IF; END $$;")
            r = run(compose + ["exec", "-T", "postgres", "psql", "-v", "ON_ERROR_STOP=1", "-U", "rouh", "-d", "rouh", "-c", fix],
                    timeout=120)
            if r.returncode:
                raise Stop(f"Synapse's Bulgarian word forms could not be set up without their dictionary: "
                           f"{(r.stderr or r.stdout).decode(errors='replace').strip()[-300:]}")
            say("Synapse's Bulgarian word forms are plain lower-casing here: this PostgreSQL has no Hunspell "
                "Bulgarian dictionary.")
        if len(errors) > len(bulgarian):
            say(f"The database is in, but for {len(errors) - len(bulgarian)} part(s) of pg_search, which this PostgreSQL "
                "has not; Rouh ranks its words without it.")
    finally:
        run(compose + ["stop", "postgres"], timeout=300)
        run(compose + ["rm", "--force", "postgres"], timeout=300)

    say("Putting the keys and the files in")
    with open(path, "rb") as src:
        r = subprocess.run(["docker", "run", "--rm", "-i", "--network", "none", "--user", "0:0", "--cap-drop", "ALL",
                            "--cap-add", "CHOWN", "--cap-add", "DAC_OVERRIDE", "--cap-add", "FOWNER",
                            "--security-opt", "no-new-privileges:true",
                            "-v", f"{project}_keys:/keys", "-v", f"{project}_core-data:/data",
                            "-v", f"{project}_one-run:/one-run", "-v", f"{project}_worker-home:/worker-home",
                            "--entrypoint", "python", base, "-I", "-c", PLACE, rouh_bundle.TOP],
                           stdin=src, capture_output=True, timeout=7200, env=CLEAN_ENV)
    if r.returncode:
        raise Stop(f"the keys and files could not be put in: {r.stderr.decode(errors='replace').strip()[-400:]}")
    said = r.stdout.decode(errors="replace").strip().splitlines()
    say(f"Brought in: the database, and {said[-1] if said else 'the files'}.")
    for line in said[:-1]:
        if line.startswith("left out: "):
            say("  " + line)
    return about


#: Settings of the new machine's own that a carried settings file never changes: its database's new
#: password (the import makes the database with it) and its first start's code.
KEEP_HERE = ("POSTGRES_PASSWORD", "ROUH_INSTALL_CODE", "ROUH_SETUP_CODE_HOURS", "ROUH_SETTINGS_FILE")
#: The copy's own bucket and lock, which the person gives a restore (`fetch`): written in afterwards,
#: so the Rouh brought back carries on sending its copies to the same place, locked the same way.
OFFSITE = ("ROUH_OFFSITE_PROVIDER", "ROUH_OFFSITE_REGION", "ROUH_OFFSITE_ENDPOINT", "ROUH_OFFSITE_BUCKET",
           "ROUH_OFFSITE_KEY_ID", "ROUH_OFFSITE_SECRET", "ROUH_OFFSITE_PASSPHRASE", "ROUH_OFFSITE_PREFIX")


def carried_settings(path: Path) -> str | None:
    """The settings file a bundle carries (version 4), None for one made before it did."""
    try:
        with tarfile.open(path, mode="r:") as t:
            try:
                return t.extractfile(rouh_bundle.SETTINGS).read().decode("utf-8", "replace")
            except KeyError:
                return None
    except (tarfile.TarError, OSError):
        return None


def offsite_answers(settings: Path | None = None) -> dict:
    """What `fetch` was given for the bucket: this process's environment (never a command line), and
    for what it does not hold, what `rouh bring-back` saved in this machine's settings file (gap G-10,
    9 December 2026: `fetch` run by hand read only the environment, and stopped)."""
    saved = dict((k, v) for k, _line, v in _settings_pairs(settings.read_text())) if settings and settings.is_file() else {}
    out = {}
    for k in OFFSITE:
        value = os.environ.get(k, "").strip() or _unquoted(saved.get(k, "")).strip()
        if value:
            out[k] = value
    return out


def _unquoted(value: str) -> str:
    """A settings file's value as Compose reads it: _quoted's single or double quotes taken off."""
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1]
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1].replace("\\n", "\n").replace('\\"', '"').replace("$$", "$").replace("\\\\", "\\")
    return v


def _settings_pairs(text: str) -> list[tuple[str, str, str]]:
    """Each KEY=value line of a settings file: its key, its line as written, and its value read as Compose reads it."""
    out = []
    for line in text.splitlines():
        found = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
        if found:
            out.append((found.group(1), line, found.group(2)))
    return out


def _quoted(value: str) -> str:
    if value == value.strip() and not any(c in value for c in "'\"$#\\\n `"):
        return value
    if "'" not in value and "\n" not in value:
        return f"'{value}'"
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("$", "$$") + '"'


def merge_settings(settings: Path, carried: str, *, offsite: dict | None = None) -> str:
    """The carried settings file put into this machine's (the one the stack reads), before anything starts:
    every setting it carries replaces this machine's, but KEEP_HERE; then the bucket and lock `fetch` was
    given. The file before is kept beside it, and the result is the owner's alone. Says what it did."""
    before = settings.read_text() if settings.is_file() else ""
    lines = before.splitlines()
    index: dict[str, int] = {}
    for i, line in enumerate(lines):
        found = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", line)
        if found:
            index[found.group(1)] = i
    took = 0
    for key, line, _v in _settings_pairs(carried):
        if key in KEEP_HERE:
            continue
        if key in index:
            lines[index[key]] = line
        else:
            index[key] = len(lines)
            lines.append(line)
        took += 1
    for key, value in (offsite or {}).items():
        line = f"{key}={_quoted(value)}"
        if key in index:
            lines[index[key]] = line
        else:
            index[key] = len(lines)
            lines.append(line)
    if before:
        keep = settings.with_name(settings.name + time.strftime(".before-bring-back-%Y%m%d-%H%M%S"))
        fd = os.open(keep, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(before)
    tmp = settings.with_name(settings.name + ".new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, settings)
    os.chmod(settings, 0o600)
    return (f"The settings it ran with are in this machine's settings file: {took} of them"
            + (", and the bucket and the lock of its copies" if offsite else "")
            + (f" (the file before is {keep.name})" if before else "") + ".")


#: Run by the release's base image, which has boto3 and cryptography, with the bucket's details and the
#: lock in its environment and this checkout's rouh/ read-only at /opt/rouh-core: lists the Rouhs and
#: their copies in the bucket, or opens one copy into /out (rouh/offsite.py, open_from_bucket).
FETCH = r"""
import json, os, sys
sys.path.insert(0, "/opt/rouh-core")
from rouh import offsite
e = lambda k: os.environ.get(k, "").strip()
s = {"endpoint": e("ROUH_OFFSITE_ENDPOINT"), "bucket": e("ROUH_OFFSITE_BUCKET"), "key_id": e("ROUH_OFFSITE_KEY_ID"),
     "secret": e("ROUH_OFFSITE_SECRET"), "provider": e("ROUH_OFFSITE_PROVIDER"), "region": e("ROUH_OFFSITE_REGION"),
     "prefix": e("ROUH_OFFSITE_PREFIX")}
what = sys.argv[1]
try:
    if what == "list":
        s3 = offsite.client(s)
        rouhs = offsite.rouhs_in(s3, s)
        out = {"rouhs": {}}
        for p in rouhs:
            out["rouhs"][p] = [{"key": o["Key"], "bytes": int(o["Size"]),
                                "at": o["LastModified"].strftime("%Y-%m-%d %H:%M UTC")}
                               for o in offsite.objects(s3, {**s, "prefix": p})]
        print(json.dumps(out))
    else:
        ident = []
        if e("ROUH_OFFSITE_IDENTITY_FILE"):
            from rouh import agefile
            ident = agefile.identities_in(open(e("ROUH_OFFSITE_IDENTITY_FILE")).read())
        said = lambda at, size: print(f"  read {at / 1e9:.1f} of {size / 1e9:.1f} GB", file=sys.stderr, flush=True)
        got = offsite.open_from_bucket(s, sys.argv[2], "/out/" + sys.argv[3], passphrase=e("ROUH_OFFSITE_PASSPHRASE"),
                                       identities=ident, progress=said)
        print(json.dumps(got))
except Exception as ex:
    print(json.dumps({"error": str(ex)[:500] or type(ex).__name__}))
    sys.exit(3)
"""


def fetch_box(base: str, args: list[str], *, out: Path | None = None, network: str = "", identity: str = "",
              user: str = "", timeout: float = 4 * 3600) -> dict:
    """FETCH run in a box of base: the answer it printed, or Stop with what it said. Nothing of the
    bucket's keys or the lock is on a command line: the box is handed their names, and takes their
    values from this process's environment."""
    core = Path(__file__).resolve().parents[2]
    cmd = ["docker", "run", "--rm", "--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges:true", "--user", user or f"{os.getuid()}:{os.getgid()}",
           "-e", "HOME=/tmp", "-v", f"{core / 'rouh'}:/opt/rouh-core/rouh:ro"]
    if network:
        cmd += ["--network", network]
    if out is not None:
        cmd += ["-v", f"{out}:/out"]
    env = dict(CLEAN_ENV)
    for k in (*OFFSITE, "ROUH_OFFSITE_RECIPIENT"):
        if os.environ.get(k):
            cmd += ["-e", k]
            env[k] = os.environ[k]
    if identity:
        cmd += ["-v", f"{Path(identity).resolve()}:/run/identity.txt:ro", "-e", "ROUH_OFFSITE_IDENTITY_FILE=/run/identity.txt"]
    cmd += ["--entrypoint", "python", base, "-I", "-c", FETCH, *args]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=None, env=env)
    try:
        said, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        raise Stop("reading the copy from the bucket took too long; nothing was brought in")
    text = said.decode(errors="replace").strip().splitlines()
    try:
        got = json.loads(text[-1]) if text else {}
    except ValueError:
        got = {"error": (text[-1] if text else "")[:300]}
    if p.returncode or got.get("error"):
        # What went wrong in its own words: a wrong password is not the bucket's fault (task 225, G-10).
        said = str(got.get("error") or "the bucket did not answer")
        raise Stop(said[:1].upper() + said[1:])
    return got


def fetch_cmd(m: Machine, to: str, key: str, release_file: str | None, network: str = "", identity: str = "",
              listing: bool = False) -> int:
    """A copy in the bucket (ROUH_OFFSITE_* in this process's environment; ROUH_OFFSITE_PREFIX picks the
    Rouh, key one copy, else its newest) read and opened into the file to, in a box of the release's
    base, ready for `import`. `--list` prints what the bucket holds instead, as JSON."""
    # The bucket and the lock from the environment, or from what `rouh bring-back` saved (G-10).
    os.environ.update(offsite_answers(m.settings))
    base = ""
    if m.release_env.is_file():
        base = (re.findall(r"(?m)^ROUH_BASE_IMAGE=(.*)$", m.release_env.read_text()) or [""])[-1].strip()
    if not base:
        r, _ = newest_release(release_file, mac_release.CHANNEL)
        base = r["images"]["base"]
        run(["docker", "pull", "--quiet", base], timeout=1800, check=True)
    held = fetch_box(base, ["list"], network=network, user=m.user())
    if listing or to == "--list":
        print(json.dumps(held))
        return 0
    if not to:
        raise Stop("say which file to open the copy into (a new one), or --list for what the bucket holds")
    rouhs = held.get("rouhs") or {}
    prefix = os.environ.get("ROUH_OFFSITE_PREFIX", "").strip()
    if not prefix:
        if len(rouhs) != 1:
            raise Stop("the bucket holds the copies of " + (f"{len(rouhs)} Rouhs ({', '.join(rouhs)})" if rouhs else "no Rouh")
                       + ": say which with ROUH_OFFSITE_PREFIX")
        prefix = next(iter(rouhs))
    copies = rouhs.get(prefix) or []
    if not copies:
        raise Stop(f"the bucket holds no copy under {prefix}")
    pick = next((c for c in copies if c["key"] == key or c["key"].rsplit("/", 1)[-1] == key), None) if key else copies[-1]
    if pick is None:
        raise Stop(f"there is no copy {key} under {prefix}")
    dest = Path(to).expanduser().resolve()
    if dest.exists():
        raise Stop(f"{dest} is there already; give a new file")
    free = shutil.disk_usage(dest.parent).free
    if free < pick["bytes"] * 1.05:
        raise Stop(f"the copy is {_size(pick['bytes'])} and {dest.parent} has {_size(free)} free")
    say(f"Reading {pick['key']} ({_size(pick['bytes'])}, sent {pick['at']}) from the bucket, and opening it")
    got = fetch_box(base, ["open", pick["key"], dest.name], out=dest.parent, network=network, identity=identity,
                    user=m.user())
    say(f"Opened, and checked against what was sent: {dest} ({_size(got.get('plain_bytes', 0))}). "
        "It opens every saved login: it is deleted once it is brought in.")
    return 0


def _size(n: float) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.0f} MB"


def import_cmd(m: Machine, bundle: str, release_file: str | None) -> int:
    if m.read_release("current.json") is not None:
        raise Stop("this machine runs a Rouh already (releases/current.json): an existing Rouh is brought in only "
                   "before a stack's first start. Nothing changed")
    path = Path(bundle).expanduser().resolve()
    if not path.is_file():
        raise Stop(f"there is no bundle at {path}")
    r, _ = newest_release(release_file, mac_release.CHANNEL)
    say(f"Into a stack on base {r['level']} (release {r['version']})")
    m.release_env.write_text(m.release_env_text(r, m.settings))
    m.reference.write_text(r["compose"])
    for image in (r["images"]["postgres"], r["images"]["base"]):
        run(["docker", "pull", "--quiet", image], timeout=1800, check=True)
    carried = carried_settings(path)
    if carried is not None:
        said = merge_settings(m.settings, carried, offsite=offsite_answers(m.settings))
        say(said)
    about = import_bundle(path, m.compose(m.reference), PROJECT, r["images"]["base"])
    import_code(about, PROJECT, r["images"]["base"], r["images"]["guard"], lambda: m.code_check(r, mark=False))
    if os.environ.get("ROUH_BY_ROUH_COMMAND") == "1":
        return 0                    # `rouh` starts it next, and says how to sign in
    say("Start it with: linux_stack.py update. Its owner is the one it had; to sign in, open the address that "
        f"`docker compose -p {PROJECT} -f ~/rouh/stack/stack.json exec core python manage.py setup_link` prints. "
        "Delete the bundle once Rouh is up: it opens every saved login.")
    return 0


# ---------------------------------------------------------------- small helpers


def _resolved(r: subprocess.CompletedProcess) -> tuple[dict | None, str]:
    if r.returncode:
        return None, f"Compose could not read it: {(r.stderr or r.stdout).decode(errors='replace').strip()[-300:]}"
    try:
        return json.loads(r.stdout), ""
    except json.JSONDecodeError:
        return None, "Compose did not answer with JSON"


def _ps(out: bytes) -> dict:
    """compose ps --format json: one JSON array, or one object a line, by Compose's version."""
    text = out.decode(errors="replace").strip()
    rows = json.loads(text) if text.startswith("[") else [json.loads(x) for x in text.splitlines() if x.strip()]
    return {row.get("Service"): row for row in rows}


def _wipe(p: Path) -> None:
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    elif p.exists() or p.is_symlink():
        p.unlink()


def _copy(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, symlinks=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="linux_stack.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=str(Path.home() / "rouh"), help="the folder of this Rouh's settings and releases")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("update").add_argument("--release", help="a signed release file, instead of rouh.land's newest")
    sub.add_parser("apply")
    sub.add_parser("prepare").add_argument("--release", help="a signed release file, instead of rouh.land's newest")
    sub.add_parser("back")
    sub.add_parser("status")
    sub.add_parser("restore").add_argument("name", nargs="?", default="", help="a copy rouh-backup list names; the newest without")
    imp = sub.add_parser("import")
    imp.add_argument("bundle", help="a bundle made by manage.py export_rouh (rouh/bundle.py)")
    imp.add_argument("--release", help="a signed release file, instead of rouh.land's newest")
    fe = sub.add_parser("fetch", help="a copy off the machine read from its bucket and opened, for import "
                                      "(the bucket and the lock in ROUH_OFFSITE_*)")
    fe.add_argument("to", nargs="?", default="", help="the file to open it into, a new one")
    fe.add_argument("--list", dest="listing", action="store_true", help="print what the bucket holds, as JSON, and stop")
    fe.add_argument("--key", default="", help="one copy by its name; the newest without")
    fe.add_argument("--release", help="a signed release file, instead of rouh.land's newest")
    fe.add_argument("--network", default="", help=argparse.SUPPRESS)
    fe.add_argument("--identity", default="", help="an age key file, for copies locked with an age key")
    hw = sub.add_parser("hardware", help="this machine's graphics card put in the stack in use, or taken out (ROUH_GPU=0)")
    hw.add_argument("--recreate", action="store_true", help="and start the worker again on it")
    a = ap.parse_args(argv)
    root = Path(a.dir).expanduser().resolve()
    # Docker's -v takes "folder:folder:ro", so a colon or a comma in the folder's name would be read as more.
    if not re.fullmatch(r"[A-Za-z0-9._/ -]+", str(root)):
        say(f"Put the folder somewhere with a plain name (letters, digits, . _ - / and spaces): {root}")
        return 2
    if a.cmd != "status" and not (root / ".env").is_file():
        say(f"There is no settings file at {root / '.env'}: INSTALL-LINUX.md, step 5.")
        return 2
    m = Machine(root)
    try:
        return {"update": lambda: update(m, a.release), "apply": lambda: apply(m), "back": lambda: back(m),
                "status": lambda: status(m), "restore": lambda: restore(m, a.name),
                "prepare": lambda: prepare_only(m, a.release),
                "import": lambda: import_cmd(m, a.bundle, a.release),
                "fetch": lambda: fetch_cmd(m, a.to, a.key, a.release, a.network, a.identity, a.listing),
                "hardware": lambda: hardware_cmd(m, a.recreate)}[a.cmd]()
    except Stop as e:
        say(str(e))
        return 1
    except subprocess.TimeoutExpired as e:
        say(f"{' '.join(map(str, e.cmd[:3]))} took too long; what was there before is in place again")
        return 1


if __name__ == "__main__":
    sys.exit(main())
