"""Bring back your Rouh from its bucket: a new machine, the bucket's details and the copies' password,
and nothing else (task 225, gaps G1 and G2, 9 December 2026).

Petar, that day: "I wanted to use the Cloudflare, so I know the restore worked. I didn't want to
restore from the old Rouh disk." Until then the public installer could only start a blank Rouh, no
command fetched a copy from the bucket, and opening one needed `age` and a 34 GB download by hand. So:

    curl -fsSL https://rouh.land/install.sh | ROUH_BRING_BACK=bucket sh     a new machine
    rouh bring-back --from-bucket                                          the same, with rouh installed
    rouh install --bundle FILE                                             a bundle already opened

It asks (or reads from ROUH_OFFSITE_*, for a script) Cloudflare R2 or Amazon S3, the account or the
region, the bucket, its access key and secret, which Rouh when the bucket holds several, and the
password; then, before Rouh's stack first starts here:

1. the release made ready, nothing started (`linux_stack.py prepare`);
2. the newest copy read from the bucket and opened in one go, in a box of the release's base, its
   SHA-256 checked against what was sent (`linux_stack.py fetch`, `rouh/offsite.py`);
3. brought in (`linux_stack.py import`): the database, the keys, the settings it ran with, the files,
   the chats' sessions and the workspace, and its own code, checked by the protected core;
4. the opened bundle deleted, since it opens every saved login; then Rouh starts as itself, sending
   its copies on to the same bucket, locked with the same password.

Nothing of the answers is ever on a command line or in a log: they pass to the tools in the
environment, and the settings file (0600) keeps them for the copies to come.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from common import BOLD, OK, RESET, Stop, ask, can_ask, choose, heading, rouh_dir, say, stack_tool

#: What the copies' bucket and lock are, in the environment the tools read.
NEEDED = ("ROUH_OFFSITE_ENDPOINT", "ROUH_OFFSITE_BUCKET", "ROUH_OFFSITE_KEY_ID", "ROUH_OFFSITE_SECRET")
R2 = "https://{account}.r2.cloudflarestorage.com"
S3 = "https://s3.{region}.amazonaws.com"


def wanted(flag: bool) -> bool:
    """Whether this install brings a Rouh back from its bucket: --from-bucket, or ROUH_BRING_BACK=bucket
    given to the public installer (`curl ... | ROUH_BRING_BACK=bucket sh`)."""
    return flag or os.environ.get("ROUH_BRING_BACK", "").strip().lower() == "bucket"


def _env(k: str) -> str:
    return os.environ.get(k, "").strip()


def answers() -> None:
    """The bucket and the lock, into this process's environment: asked in the terminal, or taken from
    ROUH_OFFSITE_* when they are all given already."""
    if all(_env(k) for k in NEEDED) and (_env("ROUH_OFFSITE_PASSPHRASE") or _env("ROUH_OFFSITE_IDENTITY")):
        return
    if not can_ask():
        raise Stop("Bringing a Rouh back from its bucket asks for the bucket and the password: run it in a terminal, "
                   "or give ROUH_OFFSITE_ENDPOINT, _BUCKET, _KEY_ID, _SECRET and _PASSPHRASE.")
    heading("Your Rouh's copies: where they are")
    say("The bucket your Rouh sent its copies to, and the password they are locked with",
        "(Rouh showed it on Anatomy › Meta › Copy off this machine). Nothing you type is shown or kept anywhere but",
        f"this machine's settings file, {rouh_dir() / '.env'}, for Rouh's next copies.", "")
    if not _env("ROUH_OFFSITE_ENDPOINT"):
        kind = choose(f"  {BOLD}R{RESET} Cloudflare R2, or {BOLD}S{RESET} Amazon S3? [R/s] ", [("r2", ""), ("s3", "")], "r2")
        if kind == "r2":
            said = ask("  Your Cloudflare account ID (on the R2 page, or its S3 API address): ")
            found = re.search(r"([0-9a-f]{32})", said.lower())
            if not found:
                raise Stop("That is not a Cloudflare account ID: 32 letters and digits, as on the R2 page.")
            os.environ["ROUH_OFFSITE_ENDPOINT"] = R2.format(account=found.group(1))
            os.environ["ROUH_OFFSITE_PROVIDER"] = "r2"
        else:
            region = ask("  The bucket's region (for example eu-central-1): ").strip().lower()
            if not re.fullmatch(r"[a-z]{2}(-[a-z]+)+-\d", region):
                raise Stop(f"{region!r} is not an Amazon region, such as eu-central-1.")
            os.environ["ROUH_OFFSITE_ENDPOINT"] = S3.format(region=region)
            os.environ["ROUH_OFFSITE_PROVIDER"] = "s3"
            os.environ["ROUH_OFFSITE_REGION"] = region
    for key, words, hidden in (("ROUH_OFFSITE_BUCKET", "The bucket's name", False),
                               ("ROUH_OFFSITE_KEY_ID", "Its access key ID", False),
                               ("ROUH_OFFSITE_SECRET", "Its secret access key (not shown)", True)):
        if not _env(key):
            got = "".join(ask(f"  {words}: ", hidden=hidden).split())
            if not got:
                raise Stop("Nothing was given, so nothing changed.")
            os.environ[key] = got


def _password() -> None:
    if _env("ROUH_OFFSITE_PASSPHRASE") or _env("ROUH_OFFSITE_IDENTITY"):
        return
    got = ask("  The copies' password, or the path of your age key file if they are locked with one (not shown): ",
              hidden=True).strip()
    if not got:
        raise Stop("Nothing was given, so nothing changed.")
    key = Path(got).expanduser()
    if key.is_file() and "AGE-SECRET-KEY-" in key.read_text(errors="replace"):
        os.environ["ROUH_OFFSITE_IDENTITY"] = str(key.resolve())
    else:
        os.environ["ROUH_OFFSITE_PASSPHRASE"] = got


def _which() -> dict:
    """The Rouh in the bucket to bring back, and its newest copy (or ROUH_OFFSITE_COPY, by name)."""
    r = stack_tool("fetch", "--list", capture=True, timeout=600)
    out = (r.stdout or b"").decode(errors="replace").strip().splitlines()
    if r.returncode or not out:
        said = ((r.stdout or b"") + (r.stderr or b"")).decode(errors="replace").strip()
        raise Stop("The bucket could not be read: " + (said.splitlines()[-1] if said else "it did not answer")
                   + ". Check the bucket's name and its keys, and run this again.")
    rouhs = {p: c for p, c in (json.loads(out[-1]).get("rouhs") or {}).items() if c}
    if not rouhs:
        raise Stop("The bucket holds no copy of a Rouh (nothing under rouh-backups/).")
    names = sorted(rouhs)
    prefix = _env("ROUH_OFFSITE_PREFIX")
    if prefix and prefix not in rouhs:
        raise Stop(f"The bucket holds no copy under {prefix}.")
    if not prefix and len(names) == 1:
        prefix = names[0]
    if not prefix:
        if not can_ask():
            raise Stop("The bucket holds the copies of several Rouhs: say which with ROUH_OFFSITE_PREFIX ("
                       + ", ".join(names) + ").")
        say("", "The bucket holds the copies of these Rouhs:")
        for i, p in enumerate(names, 1):
            newest = rouhs[p][-1]
            say(f"  {i}  {p.rstrip('/').rsplit('/', 1)[-1]}: newest {newest['at']}, {newest['bytes'] / 1e9:.1f} GB")
        got = ask("  Which one? [1] ", default="1")
        if not got.isdigit() or not 1 <= int(got) <= len(names):
            raise Stop("That is not one of the numbers above.")
        prefix = names[int(got) - 1]
    copies = rouhs[prefix]
    want = _env("ROUH_OFFSITE_COPY")
    pick = next((c for c in copies if c["key"].endswith("/" + want)), None) if want else copies[-1]
    if pick is None:
        raise Stop(f"There is no copy {want} under {prefix}.")
    os.environ["ROUH_OFFSITE_PREFIX"] = prefix
    return pick


def bring_back(bundle: str = "") -> None:
    """Brings a Rouh back into this machine before its stack first starts: from its bucket, or from a
    bundle already opened. The release must be made ready first (`linux_stack.py prepare`)."""
    folder = rouh_dir() / "bring-back"
    folder.mkdir(mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    if bundle:
        path = Path(bundle).expanduser().resolve()
        if not path.is_file():
            raise Stop(f"There is no bundle at {path}.")
        made_here = False
    else:
        pick = _which()
        name = pick["key"].rsplit("/", 1)[-1].removesuffix(".age")
        say("", f"{OK} The newest copy of {pick['key'].split('/')[-2]}: sent {pick['at']}, {pick['bytes'] / 1e9:.1f} GB.")
        _password()
        path = folder / name
        made_here = True
        opened = folder / (name + ".opened.json")
        if path.is_file() and opened.is_file() and json.loads(opened.read_text()).get("key") == pick["key"]:
            say(f"{OK} It was read and opened already, on a try before this one: {path}")
        else:
            for stale in (path, opened):
                if stale.exists():
                    stale.unlink()
            heading("Reading your Rouh's copy from the bucket (the longest step: about a minute a GB)")
            more = ["--identity", _env("ROUH_OFFSITE_IDENTITY")] if _env("ROUH_OFFSITE_IDENTITY") else []
            r = stack_tool("fetch", str(path), "--key", pick["key"].rsplit("/", 1)[-1], *more, timeout=12 * 3600)
            if r.returncode or not path.is_file():
                raise Stop("The copy could not be read or opened; the words above say why. Nothing was brought in.")
            opened.write_text(json.dumps({"key": pick["key"]}) + "\n")
    heading("Bringing your Rouh in")
    r = stack_tool("import", str(path), timeout=12 * 3600)
    if r.returncode:
        raise Stop("Your Rouh could not be brought in; the words above say why. "
                   + (f"The opened copy is kept for the next try, readable by you alone: {path}. Delete it if you stop here."
                      if made_here else ""))
    if made_here:
        path.unlink()
        (folder / (path.name + ".opened.json")).unlink(missing_ok=True)
        say(f"{OK} Brought in. The opened copy is deleted: it opened every saved login.")
    else:
        say(f"{OK} Brought in. Delete {path} once Rouh is up: it opens every saved login.")
