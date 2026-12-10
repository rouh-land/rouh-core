"""The copies of a Rouh off its machine, encrypted, to Cloudflare R2 or any S3, and the nightly
copies they are made from.

The owner, 10 December 2026: "no backups should stay on computer. all backups should go to R2 If there
is one. if there is not, then keep those 2 backups on machine. Also give full flexibility in settings
about how many backups a person wants ... 'I want daily backups, 14 max, 4 weekly after those 14 and 2
monthly after those 14.'" So, with a bucket set up:

- **Every copy goes to the bucket.** Each nightly copy of the database (and each one the updater makes
  before an update, which it hands to the backups volume) is bundled and sent as soon as it is there,
  once a day rather than once a week (`due`).
- **Checked, then recorded.** What arrived is compared with what was sent (size and SHA-256), and read
  back from the bucket far enough to open with the password and be read as a bundle (`_read_back`). Only
  then is the copy written into `offsite_sent` (`rouh/models/offsite.py`), and the stack's backup part
  (`guard/bin/rouh-backup`) removes from the machine every nightly copy no newer than the newest one
  recorded there. A failed send records nothing, so the copy stays on the machine until a later one is
  checked in the bucket: there is never a moment with no copy at all.
- **Kept by day, week and month.** The bucket keeps the newest copy of each of the newest N days, then
  the newest of each of W weeks older than those, then of M months older than those (`keep_set`), the
  three numbers set on Anatomy, Meta, What Rouh keeps and runs (`lean.py`, offsite_daily, _weekly,
  _monthly). Until all three are confirmed there, the newest KEEP are kept, as before.

Without a bucket nothing changes: the nightly copies stay on the machine, as many as nightly_copies says.

Petar, 29 October 2026: the containers carry everything his own Rouh on a server does. The server
has a nightly pg_dump and a weekly encrypted copy to R2 (deploy/backup_offsite.py, systemd and the
host's PostgreSQL); a stack has neither, so:

- **Every night** the stack's backup part (guard/bin/rouh-backup, on PostgreSQL's own image, so its
  pg_dump is the server's own version) copies the database into the backups volume, which the core
  reads at ROUH_BACKUP_DIR. `nightly` says what is there.
- **Every day** (every week until 10 December 2026) the core (this file) takes the newest of those, makes one bundle of the Rouh with
  it (`rouh/bundle.py`: the database, both keys, the data directory, the workspace, and since 25
  November 2026 its own code with its whole git history and its update ledger, and since 9 December
  2026 the worker's part: the sessions behind every chat and run, the one program's data and the
  worker's sign-ins, which the worker streams to it, `one/backup.py`), encrypts it in
  age's format (`rouh/agefile.py`) for the password Rouh made or an age public key, and sends it
  to the bucket. The size and SHA-256 of what arrived are compared with what was sent, and it is
  read back (above); what the numbers no longer keep under the same prefix is deleted. Nothing outside the prefix is
  listed, read or deleted, and nothing readable ever reaches the bucket.

The core does it because the core is what holds what goes in: the keys, the data and the way out.
No other part gains a key or a way out, and no AI key is near it.

Set up in Rouh, step by step, on Anatomy, Meta, Copy off this machine (`rouh/offsite_setup.py`,
task 98, gap G18): Cloudflare R2 or Amazon S3, checked with the bucket, and locked with a password
Rouh makes and shows once. The values are kept sealed with the other keys (`rouh/service_keys.py`,
the service `offsite`); a settings file's still work, as a copy set up before that day does:

    ROUH_OFFSITE_PROVIDER   r2 or s3 (else read from the endpoint); ROUH_OFFSITE_REGION for S3
    ROUH_OFFSITE_ENDPOINT, ROUH_OFFSITE_BUCKET, ROUH_OFFSITE_KEY_ID, ROUH_OFFSITE_SECRET
    ROUH_OFFSITE_RECIPIENT  an age public key, age1... (its private half kept off this machine), or
    ROUH_OFFSITE_PASSPHRASE the password, a copy of it kept off this machine

Without them nothing is sent, and that is said plainly. To restore: download the newest
(`python manage.py offsite_backup fetch`), open it with the private key or the passphrase (the
stock `age -d`, or `python -m rouh.agefile decrypt`), and import the bundle into a fresh stack
(`linux_stack.py import`).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import socket
import threading
import time

log = logging.getLogger("rouh.offsite")

#: Copies kept in the bucket while the daily, weekly and monthly numbers are not all confirmed (`keep_set`).
KEEP = int(os.environ.get("ROUH_OFFSITE_KEEP") or 8)
#: A nightly copy older than this is not sent (one that old was missed, and a newer one is on its way).
FRESH_HOURS = 7 * 24
#: After a failure, the next try is this long after.
RETRY_HOURS = 6
SUFFIX = ".bundle.age"
NIGHTLY = re.compile(r"rouh-\d{8}-\d{6}\.dump")


class NotSetUp(RuntimeError):
    """The settings file does not say where the copy goes, or how it is locked: the reason."""


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def backup_dir() -> str:
    return _env("ROUH_BACKUP_DIR")


def work_dir() -> str:
    from .config import config

    return _env("ROUH_OFFSITE_WORK") or os.path.join(config.data_dir, "offsite")


def settings() -> dict:
    """Where the copy goes and how it is locked; NotSetUp, saying what is missing, otherwise."""
    s = {k: _env(f"ROUH_OFFSITE_{k.upper()}") for k in ("endpoint", "bucket", "key_id", "secret", "recipient", "passphrase",
                                                         "provider", "region")}
    if not any(s[k] for k in ("endpoint", "bucket", "key_id", "secret")):
        raise NotSetUp("no copy off this machine is set up: the owner sets one up in Anatomy, Meta, "
                       "Copy off this machine, with Cloudflare R2 or Amazon S3")
    missing = [f"ROUH_OFFSITE_{k.upper()}" for k in ("endpoint", "bucket", "key_id", "secret") if not s[k]]
    if missing:
        raise NotSetUp(f"the off-site copy is half set up: {', '.join(missing)} is not set (Anatomy, Meta, Copy off "
                       "this machine)")
    if bool(s["recipient"]) == bool(s["passphrase"]):
        raise NotSetUp("the off-site copy needs ROUH_OFFSITE_RECIPIENT (an age public key) or "
                       "ROUH_OFFSITE_PASSPHRASE, one of the two, to be encrypted with; nothing is sent unencrypted")
    s["prefix"] = prefix()
    return s


def prefix() -> str:
    """Where in the bucket this Rouh's copies go: nothing outside it is listed, read or deleted."""
    name = _env("ROUH_OFFSITE_NAME") or _env("ROUH_STACK_NAME") or socket.gethostname()
    return _env("ROUH_OFFSITE_PREFIX") or f"rouh-backups/{name}/"


def set_up() -> bool:
    try:
        settings()
        return True
    except NotSetUp:
        return False


def provider_of(s: dict) -> str:
    """Which of the two kinds of bucket offered (G18, 25 November 2026: "we should offer only s3, r2
    backups"): "r2" for Cloudflare R2, "s3" for Amazon S3, or "other" for an endpoint set by hand
    before then, which is kept working as it was."""
    said = (s.get("provider") or "").strip().lower()
    if said in ("r2", "s3"):
        return said
    host = re.sub(r"^https?://", "", (s.get("endpoint") or "").strip().lower()).split("/", 1)[0]
    if host.endswith(".r2.cloudflarestorage.com"):
        return "r2"
    if host.endswith(".amazonaws.com"):
        return "s3"
    return "other"


def region_of(s: dict) -> str:
    """The region a request is signed for: Amazon's own (from the setting, else its endpoint,
    s3.<region>.amazonaws.com), and "auto" for R2 and any other S3."""
    if (s.get("region") or "").strip():
        return s["region"].strip()
    if provider_of(s) == "s3":
        found = re.search(r"s3[.-]([a-z0-9-]+)\.amazonaws\.com", (s.get("endpoint") or "").lower())
        if found and found.group(1) not in ("external-1", "accelerate", "dualstack"):
            return found.group(1)
        return "us-east-1"
    return "auto"


def client(s: dict, *, quick: bool = False):
    import boto3
    from botocore.config import Config

    # Checksums only when an operation needs one; path-style addressing for R2 and any other S3,
    # which is what they take, and Amazon's own virtual-hosted style for Amazon S3.
    style = "virtual" if provider_of(s) == "s3" else "path"
    more = ({"connect_timeout": 5, "read_timeout": 10, "retries": {"max_attempts": 1, "mode": "standard"}} if quick
            else {"retries": {"max_attempts": 5, "mode": "standard"}})
    cfg = Config(s3={"addressing_style": style}, request_checksum_calculation="when_required",
                 response_checksum_validation="when_required", signature_version="s3v4", **more)
    return boto3.client("s3", endpoint_url=s["endpoint"], aws_access_key_id=s["key_id"],
                        aws_secret_access_key=s["secret"], region_name=region_of(s), config=cfg)


# --- the nightly copies (the backup part's) -----------------------------------------------------

def nightly() -> dict:
    """What the backup part has made: the newest copy and when, how many are kept, the last try."""
    root = backup_dir()
    if not root:
        return {"on": False, "human": "This Rouh keeps no nightly database copies of its own here "
                                      "(ROUH_BACKUP_DIR is not set; a server's own backups are the server's)."}
    daily = os.path.join(root, "daily")
    try:
        found = sorted(n for n in os.listdir(daily) if NIGHTLY.fullmatch(n))
    except OSError:
        found = []
    last = _read_json(os.path.join(daily, "last.json"))
    out: dict = {"on": True, "kept": len(found), "last_try": last}
    if found:
        newest = os.path.join(daily, found[-1])
        made = os.path.getmtime(newest)
        out.update(newest=found[-1], made_at=_stamp(made), bytes=os.path.getsize(newest))
        human = (f"The newest nightly copy of the database was made {_stamp(made)} ({_ago(made)}), "
                 f"{os.path.getsize(newest) / 1e6:.1f} MB; {len(found)} kept.")
    else:
        human = "No nightly copy of the database has been made yet."
    if last and not last.get("ok"):
        human += f" The last try, {last.get('at')}, failed: {last.get('error') or 'no reason given'}."
    out["human"] = human
    return out


def newest_nightly(max_hours: float = FRESH_HOURS) -> str:
    n = nightly()
    if not n.get("newest"):
        return ""
    path = os.path.join(backup_dir(), "daily", n["newest"])
    return path if time.time() - os.path.getmtime(path) < max_hours * 3600 else ""


# --- the copy off the machine ----------------------------------------------------------------------------

def status() -> dict:
    return _read_json(os.path.join(work_dir(), "last.json"))


def describe() -> dict:
    """What server_health says about the off-site copy."""
    try:
        settings()
    except NotSetUp as e:
        return {"on": False, "human": str(e)[0].upper() + str(e)[1:] + "."}
    last = status()
    good = last.get("last_good") or {}
    if good:
        human = f"The newest off-site copy was sent {good.get('at')}, {int(good.get('bytes') or 0) / 1e6:.1f} MB."
    else:
        human = "No off-site copy has been sent yet."
    if last and not last.get("ok"):
        human += f" The last try, {last.get('at')}, failed: {last.get('error')}."
    bucket = in_bucket()
    human += " " + bucket["human"]
    return {"on": True, "last": last, "bucket": bucket, "human": human}


#: How long what the bucket holds is believed before it is listed again.
BUCKET_LOOK_EVERY = 60 * 60


def in_bucket(now: float | None = None) -> dict:
    """What the bucket itself holds under this Rouh's prefix: how many copies, and the newest's name,
    size and when it arrived. Petar, 5 November 2026: a backup counts when it is in the bucket, not
    when a status file says it was sent. Listed at most once an hour (kept in the work folder), with
    one quick try, so server_health never waits long on the bucket."""
    now = now or time.time()
    path = os.path.join(work_dir(), "bucket.json")
    seen = _read_json(path)
    if seen and now - float(seen.get("ts") or 0) < BUCKET_LOOK_EVERY:
        return seen
    try:
        s = settings()
        found = objects(client(s, quick=True), s)
    except NotSetUp as e:
        return {"ok": False, "ts": now, "human": str(e)}
    except Exception as e:  # noqa: BLE001 - said, and looked at again next time
        got = {"ok": False, "ts": now, "count": None,
               "human": f"The bucket could not be listed just now ({type(e).__name__}: {str(e)[:160]})."}
        _keep_bucket(path, got)
        return got
    if not found:
        got = {"ok": False, "ts": now, "count": 0, "human": "The bucket holds no off-site copy of this Rouh."}
    else:
        newest = found[-1]
        when = newest["LastModified"].astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        got = {"ok": True, "ts": now, "count": len(found), "newest": newest["Key"], "bytes": int(newest["Size"]),
               "arrived_at": when,
               "human": (f"In the bucket itself, looked at {_stamp(now)}: {len(found)} cop{'y' if len(found) == 1 else 'ies'}, "
                         f"the newest {newest['Key'].rsplit('/', 1)[-1]}, {int(newest['Size']) / 1e6:.1f} MB, "
                         f"arrived {when}.")}
    _keep_bucket(path, got)
    return got


def _keep_bucket(path: str, got: dict) -> None:
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(got, fh)
        os.replace(tmp, path)
    except OSError:
        pass


def due(now: float | None = None) -> bool:
    """Whether a copy is to be sent now: a bucket is set up, and the newest nightly copy of the database
    is not in it yet. After a failure, not again for RETRY_HOURS."""
    if not set_up():
        return False
    if sending():
        return False                         # carried on by carry_on, not started again
    now = now or time.time()
    last = status()
    if last and not last.get("ok") and now - float(last.get("ts") or 0) < RETRY_HOURS * 3600:
        return False
    newest = newest_nightly()
    return bool(newest) and not was_sent(os.path.basename(newest))


def was_sent(name: str) -> bool:
    """Whether the nightly copy `name`, or a newer one, is already checked in the bucket."""
    good = (status().get("last_good") or {}).get("dump") or ""
    if good and good >= name:
        return True
    try:
        from .models import OffsiteSent

        return OffsiteSent.objects.filter(name__gte=name).exists()
    except Exception:  # noqa: BLE001 - no database here: last.json alone says
        return False


def sent_names() -> list[str]:
    """The nightly copies recorded as checked in the bucket, oldest first (`offsite_sent`)."""
    try:
        from .models import OffsiteSent

        return sorted(OffsiteSent.objects.values_list("name", flat=True))
    except Exception:  # noqa: BLE001
        return []


def _record_sent(doc: dict, read_back: str) -> None:
    """The copy written down as checked in the bucket: from now on the backup part removes it, and every
    older nightly copy, from the machine (`guard/bin/rouh-backup`). Older rows than a month go."""
    from .models import OffsiteSent

    OffsiteSent.objects.update_or_create(name=doc["dump"], defaults={
        "key": doc["key"], "bytes": int(doc["bytes"]), "sha256": doc["sha256"], "read_back": read_back,
        "checked_at": time.time()})
    newest = OffsiteSent.objects.order_by("-name").values_list("name", flat=True)[:40]
    OffsiteSent.objects.exclude(name__in=list(newest)).filter(checked_at__lt=time.time() - 31 * 86400).delete()


#: How much of a copy is opened again from the bucket once it is sent, in bytes of the bundle.
READ_BACK = 4 << 20


class _Enough(Exception):
    """Enough of the copy was opened."""


class _Sink:
    def __init__(self) -> None:
        self.head, self.n = b"", 0

    def write(self, b: bytes) -> int:
        if len(self.head) < 512:
            self.head += b[:512 - len(self.head)]
        self.n += len(b)
        if self.n >= READ_BACK:
            raise _Enough
        return len(b)


def _read_back(s3, s: dict, doc: dict) -> str:
    """The copy just sent, read back from the bucket and opened with the password far enough to be read
    as a bundle (a tar). What was done, in words; RuntimeError when it does not open. A copy locked for a
    public key cannot be opened here, by design: its size and SHA-256 are what was checked."""
    if not s.get("passphrase"):
        return ""
    from . import agefile

    sink = _Sink()
    try:
        agefile.decrypt(_Pieces(s3, s["bucket"], doc["key"], int(doc["bytes"])), sink, passphrase=s["passphrase"])
    except _Enough:
        pass
    except agefile.AgeError as e:
        raise RuntimeError(f"the copy in the bucket does not open with the password: {e}") from None
    if sink.head[257:262] != b"ustar":
        raise RuntimeError("the copy in the bucket opens with the password, but what is in it is not a bundle")
    return f"opened with the password, its first {min(sink.n, READ_BACK) / 1e6:.0f} MB read as a bundle"


#: A copy is sent in parts this big (or bigger, so no copy needs more than 9,000 of the 10,000 an S3
#: upload may have), each kept by the bucket as it arrives, so a copy cut short goes on from its last part.
PART = 64 << 20
#: How many parts go up at once.
PARTS_AT_ONCE = 4
#: A copy cut short while it was being made is made again at the next start, at most this often a day.
REMAKES_A_DAY = 3


def run() -> dict:
    """One copy, now: the newest nightly copy, bundled with the keys, data and workspace,
    encrypted, sent and checked. Its result is kept (status) whatever happens.

    Task 225 (9 December 2026): a copy of a big Rouh takes the better part of an hour, and a landing
    starts the core again in it, which killed the copy with it (run 360c0a21 saw it). So a copy is
    two halves, each written down in sending.json as it goes: the encrypted file is made in the work
    folder (on the data volume, kept over a restart), then sent in parts the bucket keeps. Cut short
    while it was made, it is made again at the next start (`carry_on`); cut short while it was sent,
    it goes on from the parts the bucket already has. One at a time across processes too (a lock file),
    so a one-off container and the core never send two at once."""
    s = settings()
    work = work_dir()
    os.makedirs(work, mode=0o700, exist_ok=True)
    held = _hold(work)
    if held is None:
        raise RuntimeError("a copy is being sent already")
    try:
        try:
            result = _send(s, work)
        except Exception as e:
            last = status()
            _write_status(work, {"ok": False, "ts": time.time(), "at": _stamp(time.time()), "error": str(e)[:400],
                                 "last_good": last.get("last_good") or {}})
            raise
        _write_status(work, {"ok": True, "ts": time.time(), "at": result["at"], "error": "", "last_good": result})
        forget_bucket()
        return result
    finally:
        _release(held)


def forget_bucket() -> None:
    """What the bucket holds is listed again next time: a copy was just sent, or the bucket changed."""
    for n in ("bucket.json", "bucket-list.json"):
        try:
            os.unlink(os.path.join(work_dir(), n))
        except OSError:
            pass


def _hold(work: str):
    """The lock that one copy at a time holds, across threads and processes alike; None when another has it."""
    import fcntl

    fd = os.open(os.path.join(work, "send.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def _release(fd) -> None:
    import fcntl

    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def busy() -> bool:
    """Whether a copy is being made or sent now, by this process or any other on the same data."""
    work = work_dir()
    if not os.path.isdir(work):
        return False
    fd = _hold(work)
    if fd is None:
        return True
    _release(fd)
    return False


def sending() -> dict:
    """The copy under way, or cut short and to be carried on: what sending.json says, {} for none."""
    return _read_json(os.path.join(work_dir(), "sending.json"))


def _note(work: str, doc: dict) -> None:
    tmp = os.path.join(work, ".sending.json")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, os.path.join(work, "sending.json"))


def _done(work: str) -> None:
    try:
        os.unlink(os.path.join(work, "sending.json"))
    except OSError:
        pass


def carry_on() -> dict | None:
    """At the core's start, and every hour after: a copy cut short is carried on. One cut while it was
    sent goes on from the parts the bucket has; one cut while it was made is made again (REMAKES_A_DAY);
    a sealed file nothing names is deleted. None when there was nothing to carry on or another process
    holds the lock; the copy's result otherwise (run)."""
    if not set_up():
        return None
    work = work_dir()
    if not os.path.isdir(work) or busy():
        return None
    doc = sending()
    named = doc.get("file") or ""
    for n in os.listdir(work):
        if n.startswith("rouh-bundle-code-") and os.path.isdir(os.path.join(work, n)):
            # The code's git bundle of a copy killed while it was made (about 0.5 GB each).
            import shutil

            shutil.rmtree(os.path.join(work, n), ignore_errors=True)
            continue
        if n.endswith(SUFFIX) and n != named:
            # What a copy killed before sending.json existed left behind (18 GB on 9 December 2026).
            try:
                os.unlink(os.path.join(work, n))
                log.info("deleted %s, left behind by a copy that was cut short", n)
            except OSError:
                pass
    if not doc:
        return None
    if doc.get("stage") == "making":
        today = time.strftime("%Y-%m-%d", time.gmtime())
        tries = doc.get("remade") if doc.get("remade_on") == today else 0
        if (tries or 0) >= REMAKES_A_DAY:
            return None
        log.info("the off-site copy started %s was cut short while it was made: made again", doc.get("at"))
        _note(work, {**doc, "remade_on": today, "remade": (tries or 0) + 1})
    else:
        log.info("the off-site copy %s was cut short while it was sent: carried on", doc.get("key"))
    return run()


def _send(s: dict, work: str) -> dict:
    doc = sending()
    sealed = os.path.join(work, doc.get("file") or "")
    if doc.get("stage") in ("sealed", "sending") and doc.get("file") and os.path.isfile(sealed) \
            and os.path.getsize(sealed) == doc.get("bytes") and doc.get("prefix") == s["prefix"]:
        log.info("carrying on with the off-site copy %s, %.1f MB", doc["key"], doc["bytes"] / 1e6)
    else:
        if doc.get("file") and os.path.exists(sealed):
            os.unlink(sealed)
        doc = _seal(s, work, remade=doc if doc.get("stage") == "making" else {})
    sealed = os.path.join(work, doc["file"])
    # The owner, 9 December 2026: the staging bundle is deleted after every upload attempt, failed or
    # not (bundles left by failed uploads held 18 GB, once 74 GB). So a try that fails deletes it, and
    # the part-sent upload in the bucket with it; the next try makes a fresh one. Only a copy cut off
    # with the process (a restart) leaves it, and the next start carries that on (`carry_on`).
    s3 = None
    try:
        s3 = client(s)
        _upload(s3, s, work, doc, sealed)
        head = s3.head_object(Bucket=s["bucket"], Key=doc["key"])
        if head["ContentLength"] != doc["bytes"] or (head.get("Metadata") or {}).get("sha256") != doc["sha256"]:
            raise RuntimeError(f"the bucket holds {head['ContentLength']} bytes of {doc['bytes']}; it is not trusted")
        try:
            read_back = _read_back(s3, s, doc)
        except Exception:
            # A copy that does not open is no copy: it is not left in the bucket to be counted as one.
            try:
                s3.delete_object(Bucket=s["bucket"], Key=doc["key"])
            except Exception:  # noqa: BLE001 - the next prune counts it as the oldest of its day
                log.info("the copy %s that did not open could not be deleted from the bucket", doc["key"])
            raise
        # Only now may the machine let go of its copy (and of every older one).
        _record_sent(doc, read_back)
    except Exception:
        _drop_attempt(s3, s, work, sending() or doc, sealed)
        raise
    gone = prune(s3, s)
    os.unlink(sealed)
    _done(work)
    log.info("the off-site copy is in %s, %d older one(s) deleted", doc["key"], len(gone))
    return {"ts": time.time(), "at": _stamp(time.time()), "key": doc["key"], "bytes": doc["bytes"], "sha256": doc["sha256"],
            "dump": doc["dump"], "deleted_old": gone, "carried_on": int(doc.get("carried_on") or 0),
            "read_back": read_back, **doc["about"]}


def _drop_attempt(s3, s: dict, work: str, doc: dict, sealed: str) -> None:
    """A failed try's staging bundle deleted, with its part-sent upload in the bucket. Never raises."""
    if s3 is not None and doc.get("upload_id"):
        try:
            s3.abort_multipart_upload(Bucket=s["bucket"], Key=doc["key"], UploadId=doc["upload_id"])
        except Exception as e:  # noqa: BLE001 - the bucket's own rule ends a part-sent upload in time
            log.info("the part-sent upload of %s could not be ended: %s", doc.get("key"), type(e).__name__)
    try:
        os.unlink(sealed)
    except OSError:
        pass
    _done(work)


#: What a copy keeps in the work folder between tries, never a staging bundle: the rest is left over.
WORK_KEEPS = ("last.json", "bucket.json", "bucket-list.json", "send.lock")


def clear_leftovers() -> list[dict]:
    """The nightly clean-up's part here (`rouh/disk_cleanup.py`): every staging bundle and scratch
    folder an earlier try left in the work folder deleted, unless a copy is being made or sent now.
    What went, each {"name", "bytes"}."""
    import shutil

    work = work_dir()
    if not os.path.isdir(work):
        return []
    held = _hold(work)
    if held is None:
        return []
    gone: list[dict] = []
    try:
        for n in sorted(os.listdir(work)):
            if n in WORK_KEEPS:
                continue
            path = os.path.join(work, n)
            if not (n.endswith(SUFFIX) or n.startswith("rouh-bundle-") or n in ("sending.json", ".sending.json")):
                continue
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs
                               if not os.path.islink(os.path.join(r, f)))
                    shutil.rmtree(path)
                else:
                    size = os.path.getsize(path)
                    os.unlink(path)
            except OSError:
                continue
            if not n.endswith(".json"):
                gone.append({"name": n, "bytes": size})
    finally:
        _release(held)
    return gone


def _seal(s: dict, work: str, *, remade: dict) -> dict:
    """The bundle made and encrypted into the work folder; what sending.json says of it after."""
    from . import agefile, bundle, code_update, filestore, onebridge
    from .config import config

    dump = newest_nightly()
    if not dump:
        log.info("no copy sent: %s", nightly()["human"])
        raise RuntimeError("there is no nightly copy of the database from the last day to send yet"
                           if backup_dir() else
                           "this Rouh keeps no nightly copy of its database here, so there is nothing to send")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    name = f"{stamp}{SUFFIX}"
    sealed = os.path.join(work, name)
    doc = {"stage": "making", "file": name, "at": _stamp(time.time()), "prefix": s["prefix"],
           **{k: remade[k] for k in ("remade_on", "remade") if k in remade}}
    _note(work, doc)
    enc, django = bundle.find_encryption_key(config.data_dir), bundle.find_django_key(config.data_dir)
    code_dir = str(code_update.code_dir())
    # The bundle goes straight into the encryption through a pipe: nothing readable, and no key,
    # is ever written to a disk on the way.
    about: dict = {}
    failed: list[BaseException] = []
    r, w = os.pipe()

    def make() -> None:
        try:
            with os.fdopen(w, "wb") as into:
                about.update(bundle.make(into, dump=dump, data_dir=config.data_dir, workspace=config.assistant_repo,
                                         files_dir=filestore.root(),
                                         encryption_key=enc, django_key=django, made_by="the daily off-site copy",
                                         # Rouh's own code and its update ledger (task 98, gap G19).
                                         code_dir=code_dir, update_dir=str(code_update.folder()),
                                         work=work,
                                         # The worker's part: every chat's session, the one program's
                                         # list and runs, the worker's sign-ins, every checkout's unsaved
                                         # work (one/backup.py).
                                         worker=onebridge.worker_part,
                                         # The settings file and the rest of the keys volume (task 225).
                                         settings=bundle.own_settings(code_dir), keys_dir=bundle.own_keys_dir()))
        except BaseException as e:  # noqa: BLE001 - said by the thread that waits for it
            failed.append(e)

    maker = threading.Thread(target=make, name="offsite-bundle", daemon=True)
    maker.start()
    fd = os.open(sealed, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(r, "rb") as plain, os.fdopen(fd, "wb") as out:
            agefile.encrypt(plain, out, recipients=[s["recipient"]] if s["recipient"] else [],
                            passphrase=s["passphrase"])
    except BaseException:
        os.unlink(sealed)
        _done(work)
        raise
    finally:
        maker.join()
        enc = django = ""
    if failed:
        os.unlink(sealed)
        _done(work)
        raise RuntimeError(f"the bundle could not be made: {failed[0]}")
    size = os.path.getsize(sealed)
    doc = {"stage": "sealed", "file": name, "at": doc["at"], "prefix": s["prefix"], "key": s["prefix"] + name,
           "bytes": size, "sha256": bundle.sha256_of(sealed), "dump": os.path.basename(dump),
           "part": max(PART, -(-size // 9000)),
           "about": {"data_files": about["data_files"], "workspace_files": about["workspace_files"],
                     "store_files": about.get("store_files", 0),
                     "code": {k: (about.get("code") or {}).get(k) for k in ("head", "commits", "uncommitted", "ledger")},
                     "worker": {k: (about.get("worker") or {}).get(k)
                                for k in ("ok", "error", "files", "bytes", "claude_sessions", "unsaved")},
                     "settings": about.get("settings") or {}, "more_keys": about.get("more_keys") or []}}
    _note(work, doc)
    return doc


def _upload(s3, s: dict, work: str, doc: dict, sealed: str) -> None:
    """The sealed file sent in parts, carrying on an upload the bucket already has parts of."""
    from concurrent.futures import ThreadPoolExecutor

    bucket, key, size, part = s["bucket"], doc["key"], doc["bytes"], int(doc["part"])
    have: dict[int, str] = {}
    if doc.get("upload_id"):
        try:
            marker = 0
            while True:
                page = s3.list_parts(Bucket=bucket, Key=key, UploadId=doc["upload_id"], PartNumberMarker=marker)
                for p in page.get("Parts", []):
                    want = min(part, size - (p["PartNumber"] - 1) * part)
                    if p["Size"] == want:
                        have[p["PartNumber"]] = p["ETag"]
                if not page.get("IsTruncated"):
                    break
                marker = page["NextPartNumberMarker"]
            doc["carried_on"] = int(doc.get("carried_on") or 0) + 1
        except Exception as e:  # noqa: BLE001 - an upload the bucket no longer has: sent again from the start
            log.info("the bucket no longer has the upload of %s (%s): sending it from the start", key, type(e).__name__)
            doc.pop("upload_id", None)
            have = {}
    if not doc.get("upload_id"):
        made = s3.create_multipart_upload(Bucket=bucket, Key=key, Metadata={"sha256": doc["sha256"], "dump": doc["dump"]})
        doc["upload_id"] = made["UploadId"]
    doc["stage"] = "sending"
    _note(work, doc)
    count = max(1, -(-size // part))
    lock = threading.Lock()

    def one(n: int) -> None:
        with open(sealed, "rb") as fh:
            fh.seek((n - 1) * part)
            body = fh.read(part)
        got = s3.upload_part(Bucket=bucket, Key=key, UploadId=doc["upload_id"], PartNumber=n, Body=body)
        with lock:
            have[n] = got["ETag"]

    todo = [n for n in range(1, count + 1) if n not in have]
    log.info("sending the off-site copy, %.1f MB, to %s/%s: %d part(s) of %d to go", size / 1e6, bucket, key,
             len(todo), count)
    with ThreadPoolExecutor(max_workers=PARTS_AT_ONCE, thread_name_prefix="offsite-part") as pool:
        for f in [pool.submit(one, n) for n in todo]:
            f.result()
    s3.complete_multipart_upload(Bucket=bucket, Key=key, UploadId=doc["upload_id"], MultipartUpload={
        "Parts": [{"PartNumber": n, "ETag": have[n]} for n in range(1, count + 1)]})


def objects(s3, s: dict) -> list[dict]:
    got, token = [], None
    while True:
        kw = {"Bucket": s["bucket"], "Prefix": s["prefix"]}
        if token:
            kw["ContinuationToken"] = token
        page = s3.list_objects_v2(**kw)
        got += [o for o in page.get("Contents", []) if o["Key"].endswith(SUFFIX)]
        if not page.get("IsTruncated"):
            return sorted(got, key=lambda o: o["Key"])
        token = page["NextContinuationToken"]


def _when(o: dict) -> dt.datetime:
    """When a copy was made: from its name (2026-12-10T034046Z.bundle.age), else when it arrived."""
    name = o["Key"].rsplit("/", 1)[-1]
    try:
        return dt.datetime.strptime(name[:-len(SUFFIX)], "%Y-%m-%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        when = o.get("LastModified")
        if isinstance(when, dt.datetime):
            return when.astimezone(dt.timezone.utc)
        return dt.datetime.fromtimestamp(float(when or 0), dt.timezone.utc)


TIERS = (("daily", lambda t: t.date()), ("weekly", lambda t: tuple(t.isocalendar())[:2]),
         ("monthly", lambda t: (t.year, t.month)))


def tiers_of(found: list[dict], numbers: dict | None) -> dict[str, list[dict]]:
    """Which copies the bucket keeps, by why: the newest of each of the newest `daily` days, then the
    newest of each of `weekly` weeks older than the oldest daily one, then of `monthly` months older than
    the oldest weekly one (or daily, with no weekly). The newest copy is always kept. numbers None: the
    newest KEEP, as before 10 December 2026, all said as daily."""
    ordered = sorted(found, key=_when, reverse=True)
    out: dict[str, list[dict]] = {"daily": [], "weekly": [], "monthly": []}
    if not ordered:
        return out
    if numbers is None:
        out["daily"] = ordered[:KEEP]
        return out
    rest = ordered
    for tier, period in TIERS:
        want, seen = max(0, int(numbers.get(tier) or 0)), set()
        for o in rest:
            p = period(_when(o))
            if p in seen:
                continue
            if len(seen) >= want:
                break
            seen.add(p)
            out[tier].append(o)
        if out[tier]:
            # The next kind starts before the day (week) of the oldest copy kept here, not on it.
            oldest = _when(out[tier][-1])
            rest = [o for o in rest if _when(o) < oldest and period(_when(o)) != period(oldest)]
    if ordered[0] not in out["daily"]:
        out["daily"].insert(0, ordered[0])
    return out


def keep_set(found: list[dict], numbers: dict | None) -> set[str]:
    return {o["Key"] for kept in tiers_of(found, numbers).values() for o in kept}


def _numbers() -> dict | None:
    """The bucket's confirmed daily, weekly and monthly numbers (`lean.offsite_numbers`), or None."""
    try:
        from . import lean

        # A raise, or a lowering that removes nothing, takes effect now rather than at the daily sweep; a
        # lowering that would remove copies waits for the owner's press there.
        lean.settle(by="the copy off this machine", only=lean.OFFSITE_ITEMS)
        return lean.offsite_numbers()
    except Exception:  # noqa: BLE001 - no database here, or not set: keep as before
        return None


def prune(s3, s: dict) -> list[str]:
    """The copies in the bucket that the numbers no longer keep, deleted. Never one outside the prefix."""
    found = objects(s3, s)
    keep = keep_set(found, _numbers())
    old = [o for o in found if o["Key"] not in keep and o["Key"].startswith(s["prefix"])]
    for o in old:
        s3.delete_object(Bucket=s["bucket"], Key=o["Key"])
    return [o["Key"] for o in old]


def prune_now() -> list[str]:
    """The bucket brought to its numbers now (a lowering just confirmed on What Rouh keeps and runs).
    Nothing while a copy is being made or sent: that copy prunes when it is done."""
    if not set_up():
        return []
    work = work_dir()
    os.makedirs(work, mode=0o700, exist_ok=True)
    held = _hold(work)
    if held is None:
        return []
    try:
        if _numbers() is None:
            return []                         # only a copy itself keeps the newest KEEP, as before
        s = settings()
        gone = prune(client(s), s)
    finally:
        _release(held)
    forget_bucket()
    if gone:
        log.info("%d cop(ies) the bucket's numbers no longer keep were deleted from it", len(gone))
    return gone


def bucket_listing(now: float | None = None) -> list[dict] | None:
    """Every copy in the bucket under this Rouh's prefix, oldest first, as {key, bytes, ts}; listed at
    most once an hour (kept in the work folder), with one quick try. None when there is no bucket or it
    could not be listed."""
    now = now or time.time()
    path = os.path.join(work_dir(), "bucket-list.json")
    seen = _read_json(path)
    if seen and now - float(seen.get("ts") or 0) < BUCKET_LOOK_EVERY and isinstance(seen.get("copies"), list):
        return seen["copies"]
    try:
        s = settings()
        found = objects(client(s, quick=True), s)
    except Exception:  # noqa: BLE001 - not set up, or not reachable now
        return None
    got = [{"key": o["Key"], "bytes": int(o["Size"]), "ts": _when(o).timestamp()} for o in found]
    got.sort(key=lambda c: c["ts"])
    _keep_bucket(path, {"ts": now, "copies": got})
    return got


def _as_objects(listed: list[dict]) -> list[dict]:
    return [{"Key": c["key"], "Size": c["bytes"], "LastModified": c["ts"]} for c in listed]


def held_by_tier(numbers: dict | None = None) -> dict[str, list[dict]] | None:
    """What the bucket holds now, by daily, weekly and monthly, as {key, bytes}; None when it cannot be
    listed. By the numbers given (the confirmed ones, which only read; None: the newest KEEP)."""
    listed = bucket_listing()
    if listed is None:
        return None
    got = tiers_of(_as_objects(listed), numbers)
    return {t: [{"key": o["Key"], "bytes": int(o["Size"])} for o in kept] for t, kept in got.items()}


def would_go(numbers: dict) -> list[dict] | None:
    """The copies in the bucket that these numbers would no longer keep, as {key, bytes}; None when the
    bucket cannot be listed."""
    listed = bucket_listing()
    if listed is None:
        return None
    found = _as_objects(listed)
    keep = keep_set(found, numbers)
    return [{"key": o["Key"], "bytes": int(o["Size"])} for o in found if o["Key"] not in keep]


def fetch(to: str, key: str = "") -> dict:
    """The newest copy (or key), downloaded as it is, still encrypted, and checked against the
    SHA-256 it was sent with."""
    from . import bundle

    s = settings()
    s3 = client(s)
    if not key:
        found = objects(s3, s)
        if not found:
            raise RuntimeError("there is no off-site copy in the bucket yet")
        key = found[-1]["Key"]
    if not key.startswith(s["prefix"]):
        raise RuntimeError(f"{key} is not under this Rouh's prefix, {s['prefix']}")
    fd = os.open(to, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    s3.download_file(s["bucket"], key, to)
    want = (s3.head_object(Bucket=s["bucket"], Key=key).get("Metadata") or {}).get("sha256")
    if bundle.sha256_of(to) != want:
        raise RuntimeError("the downloaded copy does not match the SHA-256 it was sent with")
    return {"key": key, "to": to, "bytes": os.path.getsize(to), "sha256": want}


# --- bringing a copy back from the bucket (task 225, gaps G1 and G2) ---------------------------------
#
# Run by `linux_stack.py fetch` in a box of the release's base (which has boto3 and cryptography),
# with nothing but the bucket's details and the password: no Django, no database, no Rouh running.

#: Where every Rouh's copies are, one folder each (prefix()).
ROOT = "rouh-backups/"
#: How much of a copy is asked for at a time, each piece tried again on its own when the line drops.
PIECE = 32 << 20


def rouhs_in(s3, s: dict) -> list[str]:
    """The Rouhs whose copies the bucket holds, as their prefixes (rouh-backups/<name>/)."""
    got, token = [], None
    while True:
        kw = {"Bucket": s["bucket"], "Prefix": ROOT, "Delimiter": "/"}
        if token:
            kw["ContinuationToken"] = token
        page = s3.list_objects_v2(**kw)
        got += [p["Prefix"] for p in page.get("CommonPrefixes", [])]
        if not page.get("IsTruncated"):
            return sorted(got)
        token = page["NextContinuationToken"]


class _Pieces:
    """A copy in the bucket read in order, a piece at a time, each piece asked for again when the line
    drops (the first reading of 9 December 2026 streamed it whole and failed on short reads), and the
    SHA-256 of what came worked out on the way."""

    def __init__(self, s3, bucket: str, key: str, size: int, progress=None):
        import hashlib

        self.s3, self.bucket, self.key, self.size, self.progress = s3, bucket, key, size, progress
        self.at, self.buf, self.h, self.said = 0, b"", hashlib.sha256(), 0

    def _next(self) -> bytes:
        end = min(self.size, self.at + PIECE) - 1
        for attempt in range(8):
            try:
                body = self.s3.get_object(Bucket=self.bucket, Key=self.key, Range=f"bytes={self.at}-{end}")["Body"].read()
                if len(body) == end - self.at + 1:
                    break
            except Exception as e:  # noqa: BLE001 - the line, the bucket: tried again a little later
                if attempt == 7:
                    raise RuntimeError(f"the copy could not be read from the bucket at {self.at} ({type(e).__name__})") from e
            time.sleep(min(60, 2 ** attempt))
        else:
            raise RuntimeError(f"the bucket kept giving a short piece of the copy at {self.at}")
        self.at += len(body)
        self.h.update(body)
        if self.progress and (self.at - self.said >= (1 << 30) or self.at == self.size):
            self.said = self.at
            self.progress(self.at, self.size)
        return body

    def readline(self, limit: int = -1) -> bytes:
        while b"\n" not in self.buf[:limit if limit > 0 else None] and self.at < self.size \
                and (limit < 0 or len(self.buf) < limit):
            self.buf += self._next()
        cut = self.buf.find(b"\n", 0, limit if limit > 0 else len(self.buf))
        n = cut + 1 if cut >= 0 else (min(limit, len(self.buf)) if limit > 0 else len(self.buf))
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read(self, n: int = -1) -> bytes:
        while (n < 0 or len(self.buf) < n) and self.at < self.size:
            self.buf += self._next()
        n = len(self.buf) if n < 0 else n
        out, self.buf = self.buf[:n], self.buf[n:]
        return out


def open_from_bucket(s: dict, key: str, to: str, *, passphrase: str = "", identities=(), progress=None) -> dict:
    """The copy at key read from the bucket and opened into to, a new file only its owner reads: the
    bundle, ready for `linux_stack.py import`. Its SHA-256 is checked against the one it was sent with,
    and every piece of it against age's own check as it is opened; anything wrong deletes what was made.
    Downloaded and opened in one go, so the disk holds the bundle once, not twice."""
    from . import agefile

    s3 = client(s)
    head = s3.head_object(Bucket=s["bucket"], Key=key)
    size, want = int(head["ContentLength"]), (head.get("Metadata") or {}).get("sha256", "")
    fd = os.open(to, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    pieces = _Pieces(s3, s["bucket"], key, size, progress)
    try:
        with os.fdopen(fd, "wb") as out:
            try:
                agefile.decrypt(pieces, out, identities=list(identities), passphrase=passphrase)
            except agefile.AgeError as e:
                if pieces.at <= PIECE:
                    raise RuntimeError("the password (or key) does not open this copy: " + str(e)) from None
                raise RuntimeError(f"the copy is damaged after {pieces.at} bytes: {e}") from None
        pieces.read()                                   # to its end, for the SHA-256
        if want and pieces.h.hexdigest() != want:
            raise RuntimeError("the copy read from the bucket is not the one that was sent (its SHA-256 differs)")
    except BaseException:
        try:
            os.unlink(to)
        except OSError:
            pass
        raise
    return {"key": key, "bytes": size, "sha256": want, "to": to, "plain_bytes": os.path.getsize(to)}


# --- small helpers ------------------------------------------------------------------------------

def _read_json(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_status(work: str, data: dict) -> None:
    tmp = os.path.join(work, ".last.json")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, os.path.join(work, "last.json"))


def _stamp(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _ago(ts: float) -> str:
    hours = (time.time() - ts) / 3600
    if hours < 1:
        n = max(1, int(hours * 60))
        return f"{n} minute{'s' if n != 1 else ''} ago"
    if hours < 48:
        return f"{int(hours)} hour{'s' if int(hours) != 1 else ''} ago"
    return f"{int(hours / 24)} days ago"


# --- what is kept where, for the Backups page ---------------------------------------------------

def kept_where() -> dict:
    """What the Backups page says is kept where: on this machine (the nightly copies, and those made
    before an update) and in the bucket (by day, week and month), with the words to say it."""
    from . import lean

    on = set_up()
    here = lean.copies_here()
    sent = sent_names()
    newest_sent = sent[-1] if sent else ""
    try:
        local_keep = lean.choice("nightly_copies")["days"] or 1
    except Exception:  # noqa: BLE001
        local_keep = 1
    machine: dict = {"has": here is not None, "count": len(here or []),
                     "bytes": sum(h["bytes"] for h in here or []), "keep": int(local_keep)}
    if here is None:
        machine["said"] = "This Rouh keeps no nightly copies of its own here: the server's own backups are the server's."
    elif on:
        machine["said"] = ("With a bucket, copies do not stay here: each nightly copy goes to your bucket and is removed "
                           "from this machine once it is checked there. Until then it waits here, so there is always a copy "
                           "somewhere.")
        lagging = [h for h in here if newest_sent and h["name"] <= newest_sent]
        machine["in_bucket_too"] = len(lagging)
        if lagging:
            machine["lagging"] = (f"{len(lagging)} of the copies here {'is' if len(lagging) == 1 else 'are'} already in your "
                                  "bucket. This machine's backup part removes them once it has its next update.")
    else:
        machine["said"] = (f"The newest {local_keep} nightly {'copy stays' if local_keep == 1 else 'copies stay'} here. "
                           "Set up a bucket above and none will.")
    before = ("Before each update the database is copied first. With a bucket, that copy goes to the bucket like the "
              "nightly ones and does not stay here." if on else
              "Before each update the database is copied first; the newest 2 of those stay on this machine.")
    bucket: dict = {"on": on}
    if on:
        try:
            chosen = lean.offsite_numbers(applied=False)
            confirmed = lean.offsite_numbers()
        except Exception:  # noqa: BLE001
            chosen = confirmed = None
        bucket.update(numbers=chosen, confirmed=bool(chosen) and chosen == confirmed)
        held = held_by_tier(confirmed or chosen)
        if held is not None:
            bucket["held"] = {t: {"count": len(v), "bytes": sum(c["bytes"] for c in v)} for t, v in held.items()}
            listed = bucket_listing() or []
            bucket["count"], bucket["bytes"] = len(listed), sum(c["bytes"] for c in listed)
            one = listed[-1]["bytes"] if listed else 0
            if chosen and one:
                n = chosen["daily"] + chosen["weekly"] + chosen["monthly"]
                bucket["full"] = {"copies": n, "bytes": one * n}
        if chosen:
            bucket["said"] = (f"Your bucket keeps a copy for each of the last {chosen['daily']} days, "
                              f"then {_count_said(chosen['weekly'], 'weekly')} and {_count_said(chosen['monthly'], 'monthly')} older than those.")
            if not bucket["confirmed"]:
                bucket["said"] += (" These take effect at the next copy" + (", or once you press to remove what they no "
                                   "longer keep on What Rouh keeps and runs" if confirmed or listed_any(bucket) else "")
                                   + (f"; until then the newest {KEEP} are kept." if not confirmed else "."))
    return {"machine": machine, "before_update": before, "bucket": bucket, "change": "/anatomy/meta/keeps"}


def listed_any(bucket: dict) -> bool:
    return bool(bucket.get("count"))


def _count_said(n: int, kind: str) -> str:
    return f"no {kind} copies" if not n else f"{n} {kind} {'copy' if n == 1 else 'copies'}"
