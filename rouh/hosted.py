"""A hosted Rouh: a customer's whole Rouh in a cell on a server we rent, set up from their own browser.

Task 214, step 214-11 (4 December 2026). Petar: "is it ready? did you try it once? is there a rouh
running there? should I be trying to register a new person that pays?" The control plane on rouh.land
makes a cell (rouh-land `hosted/`: a virtual machine with Rouh's own stack in it, started with
``ROUH_HOSTED=1`` in its settings file) and shows its owner a one-time link once. Everything else is
this Rouh's own first run (`rouh/web/firstrun.py`), with three differences, all only while
``ROUH_HOSTED`` is on:

1. **An address before an owner.** At home the first run answers only on the computer it runs on
   (`relay.local_only`), and a Connected Rouh gets its address on the relay at its birth, after its
   owner is made. A hosted customer is never on the cell, so here the Rouh is born at its first
   start, Connected with no account yet (`birth.be_born`), and claims its address on the relay at
   once (`relay.claim`), before anybody has set it up (`prepare_soon`). The setup link is that
   address with the setup code (`setup_link`, which ``manage.py setup_link`` prints and the cell's
   helper hands to the control plane, which shows it once).
2. **The first run through the relay.** The first-run screens (``/setup`` and the pages after it,
   never the native ``/setup/api/``) answer a request through the relay (`open_from_outside`). Before
   the owner exists they still need the setup code, kept in the browser's session from the link;
   after, they need the owner signed in, as anywhere. What the code may never do from outside is
   sign an owner in: once this Rouh has its owner the link is dead from the internet, and its owner
   signs in with their email and password like on any Rouh (`firstrun.setup`).
3. **Bring back your copy.** Before anything is set up, the person can bring back the copy of their
   own Rouh they keep in their own Cloudflare R2 or Amazon S3 bucket (Anatomy, Meta, Copy off this
   machine, `rouh/offsite.py`). This Rouh finds the newest copy in the bucket, checks the password
   opens it before downloading it, downloads it, opens it with that password, checks it is a Rouh
   (`bundle.read_about`), and leaves it in the drop folder with ``ready.json``, where the cell's
   helper (rouh-land `hosted/cell/rouh-cell-helper.py`, `import_once`) replaces this Rouh with it
   and starts it. The bucket's keys and the password are used here and kept nowhere: not in a
   file, not in the database, not in a log; the helper, the cell server and rouh.land never see
   either. What arrives is the Rouh it was, with its owner, its sign-in and its own address.

The first run's Connected step still confirms the owner's email with a code from rouh.land; for a
Rouh born at its first start, that puts the registration it already has into the owner's account
(`birth.connect`, as `firstrun._born_with` calls it), so the email screen is not skipped
(`in_account`).
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time

log = logging.getLogger("rouh.hosted")

#: The switch, in the cell's settings file, written by the cell's first start.
SETTING = "ROUH_HOSTED"
#: Where an opened copy is left for the cell's helper: the top of the core's data volume
#: (``core-data``, /data in the core), which the helper reads as root in the cell.
IMPORT_DIR_SETTING = "ROUH_HOSTED_IMPORT_DIR"
DEFAULT_IMPORT_DIR = "/data/hosted-import"
#: This Rouh's own account of bringing a copy back; the helper writes ``result.json`` beside it.
RESTORE_FILE = "restore.json"
#: How long to wait between tries for the birth and the address, growing to the most.
FIRST_WAIT, MOST_WAIT = 10.0, 300.0


#: The email the customer signed up with on rouh.land, written into the settings by the cell's first
#: start (rouh-land `hosted/userdata.py`, `owner_email`): the first run fills it in rather than asking
#: for it again (Petar, 7 December 2026: "one email for entire setup").
EMAIL_SETTING = "ROUH_HOSTED_EMAIL"


def enabled() -> bool:
    return (os.environ.get(SETTING) or "").strip().lower() in ("1", "true", "yes", "on")


def owner_email() -> str:
    """The email this hosted Rouh's customer signed up with, or "" when it is not hosted or none came."""
    if not enabled():
        return ""
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    email = (os.environ.get(EMAIL_SETTING) or "").strip().lower()
    if not email:
        return ""
    try:
        validate_email(email)
    except ValidationError:
        log.warning("hosted: %s is not an email address; the first run asks for one", EMAIL_SETTING)
        return ""
    return email


def _org() -> str:
    from .tenancy import DEFAULT_ORG_ID

    return DEFAULT_ORG_ID


class _StandIn:
    """Who acts for the owner before there is one: only the birth and the claim, at the first start."""

    is_admin = True
    is_authenticated = False
    hosted_stand_in = True
    pk = None
    email = ""

    @property
    def org_id(self) -> str:
        return _org()


def stand_in() -> _StandIn:
    return _StandIn()


def is_stand_in(user) -> bool:
    return bool(getattr(user, "hosted_stand_in", False))


def before_owner() -> bool:
    """Hosted, and nobody has set it up yet."""
    if not enabled():
        return False
    from .web import firstrun

    return not firstrun.has_owner()


def born() -> bool:
    from . import birth

    return birth.current(_org()) is not None


def in_account() -> bool:
    """Whether its registration on rouh.land is in an account: the first run's email code did it."""
    from . import birth

    return birth.in_account(birth.current(_org()))


def open_from_outside(path: str) -> bool:
    """Whether a first-run address answers through the relay here: the browser's screens, never the
    native app's (``/setup/api/``, Rouh for Mac's, on a bearer code) or the internal addresses."""
    if not enabled():
        return False
    return path == "/setup" or (path.startswith("/setup/") and not path.startswith("/setup/api/"))


# --- 1. an address before an owner ---------------------------------------------------------------


_PREPARING: threading.Thread | None = None
_STATE: dict = {"tries": 0, "said": "", "at": 0.0}


def prepare_once() -> str:
    """Born and claimed, if not yet: "" when the address is there, else what is still missing."""
    from . import birth, relay, tenancy

    tenancy.ensure_organisation(_org())
    if not born():
        birth.be_born(stand_in())
        log.info("hosted: born before its owner, as %s", birth.current(_org()).name)
    if not relay.hostname():
        got = relay.claim(stand_in())
        if got.get("state") != "granted":
            return f"the relay has not given the address yet: {got.get('said') or 'pending'}"
    return ""


def _prepare_loop() -> None:
    from django.db import connection

    wait = FIRST_WAIT
    try:
        while before_owner():
            _STATE["tries"] += 1
            _STATE["at"] = time.time()
            try:
                missing = prepare_once()
            except Exception as exc:  # noqa: BLE001 - asked again, and said by setup_link
                missing = f"{type(exc).__name__}: {exc}"
                log.warning("hosted: the address before the owner is not there yet (try %s): %s",
                            _STATE["tries"], missing)
            _STATE["said"] = missing
            if not missing:
                log.info("hosted: the setup address is ready")
                return
            time.sleep(wait)
            wait = min(wait * 2, MOST_WAIT)
    finally:
        connection.close()


def prepare_soon() -> None:
    """At the start of a hosted Rouh with no owner: its birth and its address, in a thread of their
    own, tried again until they are there (rouh.land or the relay may not answer at the first go)."""
    global _PREPARING
    if not enabled():
        return
    if _PREPARING is not None and _PREPARING.is_alive():
        return
    _PREPARING = threading.Thread(target=_prepare_loop, name="hosted-prepare", daemon=True)
    _PREPARING.start()


def may_open_before_owner() -> bool:
    """The relay opens the address of a hosted Rouh with no owner once it is born (`relay.open_by_itself`)."""
    return enabled() and born()


class NotReady(RuntimeError):
    """No setup link to give yet, with the reason in words."""


def setup_link() -> str:
    """The one-time address that opens this hosted Rouh's first run from anywhere: its address on the
    relay with the setup code. NotReady while there is none, and once it has its owner."""
    from . import relay
    from .web import firstrun

    if firstrun.has_owner():
        where = relay.share_address()
        raise NotReady("This hosted Rouh has its owner already. They sign in at "
                       f"{where + '/login' if where else 'its address'} with their email and password.")
    where = relay.address()
    if not where:
        said = _STATE.get("said") or (relay.read().get("claim_error") or "")
        raise NotReady("This hosted Rouh's address on the relay is not ready yet"
                       + (f" ({said})" if said else "") + ". It is asked for by itself; try again in a minute.")
    code = firstrun._code() or firstrun.new_code()
    if not code:
        raise NotReady("This Rouh has no setup code (ROUH_FIRST_RUN_CODE_FILE is not set).")
    return f"{where}/setup?code={code}"


# --- 3. bring back your copy ---------------------------------------------------------------------


class Refused(ValueError):
    """What is wrong with what was typed, or with the copy, in words for the page."""


def import_dir() -> str:
    return (os.environ.get(IMPORT_DIR_SETTING) or "").strip() or DEFAULT_IMPORT_DIR


def _read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            held = json.load(fh)
        return held if isinstance(held, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: str, data: dict) -> None:
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".w.", dir=folder)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def _mark(state: str, **more) -> dict:
    data = {"state": state, "at": time.time(), **more}
    _write(os.path.join(import_dir(), RESTORE_FILE), data)
    return data


def restore_state() -> dict:
    """How bringing a copy back stands, for the page: this Rouh's own steps, then the helper's word
    once it has taken the copy (``result.json``: done, or failed with why)."""
    mine = _read(os.path.join(import_dir(), RESTORE_FILE))
    helper = _read(os.path.join(import_dir(), "result.json"))
    if helper and float(helper.get("at") or 0) >= float(mine.get("at") or 0) - 5:
        if helper.get("state") == "failed":
            return {"state": "failed", "said": "Your copy could not be brought in: "
                    + str(helper.get("error") or "the cell said no more") + ". This is a fresh Rouh."}
        if helper.get("state") == "refused":
            return {"state": "failed", "said": str(helper.get("error") or "The copy was refused.")}
    if mine.get("state") in ("finding", "fetching", "opening") and time.time() - float(mine.get("at") or 0) > 900 \
            and not (_RESTORING and _RESTORING.is_alive()):
        # A restart cut it off: nothing is going on any more.
        return {"state": "failed", "said": "Bringing your copy back stopped part way, when Rouh restarted. Try again."}
    return mine or {"state": "none"}


def busy() -> bool:
    return restore_state().get("state") in ("finding", "fetching", "opening", "handed")


def _bucket(kind: str, where: str, bucket: str, key_id: str, secret: str) -> dict:
    from . import offsite_setup

    if kind not in offsite_setup.KINDS:
        raise Refused("Choose Cloudflare R2 or Amazon S3.")
    try:
        endpoint, region = offsite_setup.endpoint(kind, where)
        name = offsite_setup._bucket_name(bucket)
    except offsite_setup.Refused as exc:
        raise Refused(str(exc)) from None
    key_id, secret = (key_id or "").strip(), (secret or "").strip()
    if not key_id or not secret:
        raise Refused("Paste both the access key ID and the secret access key.")
    return {"endpoint": endpoint, "bucket": name, "key_id": key_id, "secret": secret, "provider": kind,
            "region": region}


def _words_for(exc: Exception, kind: str) -> str:
    """A bucket's refusal, in words, never with a key."""
    from . import offsite_setup

    name = offsite_setup.KINDS[kind]["name"]
    resp = getattr(exc, "response", None)
    code = str(((resp or {}).get("Error") or {}).get("Code") or "") if isinstance(resp, dict) else ""
    if code == "NoSuchBucket":
        return f"{name} has no bucket by that name. Check its name" + (" and the region." if kind == "s3" else
                                                                         " and the Account ID.")
    if code in ("InvalidAccessKeyId", "SignatureDoesNotMatch", "AccessDenied", "403", "Forbidden",
                "AuthorizationHeaderMalformed", "PermanentRedirect", "301"):
        return (f"{name} did not let these keys read the bucket ({code}). Check the two keys, and that they "
                "may read this bucket.")
    return f"{name} could not be reached, or did not answer as a bucket does ({code or type(exc).__name__})."


def find_copy(s3, s: dict) -> dict:
    """The newest copy of a Rouh in the bucket: any ``*.bundle.age``, wherever Rouh put it (a copy
    is kept under the name of the machine it was made on, which is not this one)."""
    from . import offsite

    newest, token = None, None
    while True:
        kw = {"Bucket": s["bucket"]}
        if token:
            kw["ContinuationToken"] = token
        page = s3.list_objects_v2(**kw)
        for o in page.get("Contents", []):
            if o["Key"].endswith(offsite.SUFFIX) and (newest is None or o["LastModified"] > newest["LastModified"]):
                newest = o
        if not page.get("IsTruncated"):
            break
        token = page["NextContinuationToken"]
    if newest is None:
        raise Refused("There is no copy of a Rouh in that bucket: Rouh's copies end in .bundle.age. "
                      "Check it is the bucket your Rouh sent its copies to.")
    return newest


def _passwords(typed: str) -> list[str]:
    """The password as typed, and as Rouh wrote it (capitals, no spaces), if that differs."""
    plain = (typed or "").strip()
    tidy = re.sub(r"\s+", "", plain).upper()
    return [p for p in dict.fromkeys([plain, tidy]) if p]


def _opening_password(head: bytes, typed: str) -> str:
    """Which form of the password opens the copy, read from its first bytes; Refused if none does."""
    import io

    from . import agefile

    try:
        stanzas, _, _ = agefile._read_header(io.BytesIO(head))
    except agefile.AgeError:
        raise Refused("That file is not a copy Rouh made: it is not locked the way Rouh locks its copies.") from None
    for p in _passwords(typed):
        try:
            agefile._file_key(stanzas, [], p)
            return p
        except agefile.AgeError:
            continue
    if not any(s[0][:1] == ["scrypt"] for s in stanzas):
        raise Refused("That copy is locked with a key file, not a password. Bring it back on a computer with "
                      "the key, with linux_stack.py import.")
    raise Refused("That password does not open the copy. It is the one Rouh showed you once when you set "
                  "up Copy off this machine: 6 groups of 5 letters and digits.")


def _address_in(path: str) -> str:
    """The address the Rouh in a bundle had on the relay (its data directory's ``relay/state.json``,
    the name its owner chose before the one it was born with), where it answers once it is back; ""."""
    import tarfile

    from . import bundle

    try:
        with tarfile.open(path, mode="r:") as t:
            member = t.extractfile(f"{bundle.DATA}/relay/state.json")
            held = json.loads(member.read()) if member else {}
    except (KeyError, tarfile.TarError, OSError, ValueError):
        return ""
    host = str(held.get("chosen") or held.get("hostname") or "").strip().lower()
    return host if re.fullmatch(r"[a-z0-9.-]{3,253}", host) else ""


_RESTORING: threading.Thread | None = None
_LOCK = threading.Lock()


def start_restore(kind: str, where: str, bucket: str, key_id: str, secret: str, password: str) -> dict:
    """Check what was typed against the bucket and the copy at once (so a wrong key or password is
    said on the page, not minutes later), then fetch and open the copy in a thread of its own.
    The keys and the password live only in that thread's memory."""
    global _RESTORING
    if not enabled():
        raise Refused("Bringing a copy back here is only for a hosted Rouh.")
    if not before_owner():
        raise Refused("This Rouh is set up already, so a copy cannot replace it from here.")
    if not (password or "").strip():
        raise Refused("Type the password that locks your copy.")
    s = _bucket(kind, where, bucket, key_id, secret)
    from . import offsite

    with _LOCK:
        if _RESTORING is not None and _RESTORING.is_alive():
            raise Refused("A copy is being brought back already. Wait for it on this page.")
        try:
            s3 = offsite.client(s, quick=True)
            found = find_copy(s3, s)
            head = s3.get_object(Bucket=s["bucket"], Key=found["Key"], Range="bytes=0-4095")["Body"].read()
        except Refused:
            raise
        except Exception as exc:  # noqa: BLE001 - said in words, never with a key
            raise Refused(_words_for(exc, kind)) from None
        opens = _opening_password(head, password)
        copy = {"key": found["Key"], "bytes": int(found.get("Size") or 0),
                "made": found["LastModified"].timestamp() if hasattr(found["LastModified"], "timestamp") else 0}
        _mark("fetching", copy=copy, got=0)
        _RESTORING = threading.Thread(target=_restore, args=(s, copy, opens), name="hosted-restore", daemon=True)
        _RESTORING.start()
    return copy


def _restore(s: dict, copy: dict, password: str) -> None:
    from . import agefile, bundle, offsite

    drop = import_dir()
    os.makedirs(drop, mode=0o700, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    sealed = os.path.join(drop, f".incoming-{secrets.token_hex(6)}.age")
    opened = os.path.join(drop, f".opening-{secrets.token_hex(6)}")
    final = os.path.join(drop, f"rouh-{stamp}.bundle")
    try:
        s3 = offsite.client(s)
        got = {"n": 0, "said_at": 0.0}

        def progress(n: int) -> None:
            got["n"] += n
            if time.time() - got["said_at"] > 2:
                got["said_at"] = time.time()
                _mark("fetching", copy=copy, got=got["n"])

        fd = os.open(sealed, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        s3.download_file(s["bucket"], copy["key"], sealed, Callback=progress)
        want = (s3.head_object(Bucket=s["bucket"], Key=copy["key"]).get("Metadata") or {}).get("sha256")
        if want and bundle.sha256_of(sealed) != want:
            raise Refused("The copy that arrived is not the one that was sent (its SHA-256 differs). Try again.")
        _mark("opening", copy=copy, got=got["n"])
        fd = os.open(opened, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with open(sealed, "rb") as src, os.fdopen(fd, "wb") as dst:
            agefile.decrypt(src, dst, passphrase=password)
        os.unlink(sealed)
        try:
            about = bundle.read_about(opened)
        except bundle.NotABundle as exc:
            raise Refused("What opened is not a copy Rouh made, so nothing was changed: this is still your new Rouh.") from None
        address = _address_in(opened)
        os.replace(opened, final)
        # The helper takes the copy once this file is there, so it is written last, whole.
        _write(os.path.join(drop, "ready.json"), {"bundle": os.path.basename(final), "replace": True})
        _mark("handed", copy=copy, got=got["n"], made_on=str(about.get("made_on") or ""),
              made_at=str(about.get("made_at") or ""), address=address)
        log.info("hosted: a copy of %s bytes was opened and handed to the cell's helper", got["n"])
    except Exception as exc:  # noqa: BLE001 - said on the page, never with a key
        said = str(exc) if isinstance(exc, (Refused, agefile.AgeError)) else (
            f"The copy could not be fetched ({type(exc).__name__}). Try again.")
        if isinstance(exc, agefile.AgeError):
            said = f"The copy would not open: {exc}."
        log.warning("hosted: bringing a copy back failed: %s", type(exc).__name__)
        _mark("failed", copy=copy, said=said)
        for path in (sealed, opened):
            try:
                os.unlink(path)
            except OSError:
                pass
