"""Who may come in on the recovery page: this Rouh's owner, signed in as they always sign in.

Part of the protected core (guard/README.md, "The recovery page"). Nothing of Rouh's code is used:
Rouh's own tables are read with plain SQL, and Django (a library of the base image) does the
signing and the password check exactly as it does inside Rouh.

- **The owner is one account**: the first active one that is not a guest, as Rouh itself says it
  (``rouh/web/firstrun.py``, the_owner). Nobody else comes in: no guest, no other account, and
  nobody from outside. There is no other door, no master code and no key of the makers'.
- **A browser signed in to Rouh is signed in here**: the same session, checked as Django checks it.
- **Signed out**: a code by email through rouh.land, or the password. Both then make an ordinary
  session of Rouh's, so Rouh is signed in too. A link's row, its hourly limits and its five tries
  are Rouh's own (``rouh/signin.py``), kept in the same table.
- **The database does not answer**: a browser signed in within the last ten minutes' look is still
  known, by a keyed hash of its session kept in Rouh's data folder. A new sign-in waits for the
  database, and the page says so.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

DATA = Path(os.environ.get("ROUH_DATA_DIR", "/data/rouh"))
COOKIE = "rouh_session"
AGE = 30 * 24 * 3600
BACKEND = "rouh.accounts.CaseInsensitiveBackend"
SALT = "django.contrib.sessions.SessionStore"
LINK_MINUTES = 15
GAP_SECONDS, PER_EMAIL, PER_IP, ALL, CODE_TRIES = 30, 5, 20, 200, 5
#: Wrong passwords taken in a quarter of an hour, in all.
PASSWORDS = 10


class NoDatabase(RuntimeError):
    """The database does not answer, so nobody new can be told apart."""


class Not(ValueError):
    """Something not done, with the reason as a sentence."""


_django_lock = threading.Lock()


def _django() -> None:
    from django.conf import settings

    with _django_lock:
        if not settings.configured:
            settings.configure(SECRET_KEY=secret(), USE_TZ=True, PASSWORD_HASHERS=[
                "django.contrib.auth.hashers.ScryptPasswordHasher", "django.contrib.auth.hashers.PBKDF2PasswordHasher"])


def secret() -> str:
    """What Rouh signs its sessions with (``rouh/project/settings.py``, _secret_key), never made here."""
    said = os.environ.get("ROUH_SECRET_KEY") or os.environ.get("DJANGO_SECRET_KEY")
    if said:
        return said
    try:
        return (DATA / "django-secret.key").read_text().strip()
    except OSError:
        return ""


def _keyed(what: str, value: str) -> str:
    return hmac.new(secret().encode(), f"rescue {what}:{value}".encode(), hashlib.sha256).hexdigest()


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def database(wait: int = 4):
    """A connection of its own to Rouh's database; NoDatabase when there is none."""
    import psycopg

    env = os.environ
    try:
        return psycopg.connect(host=env.get("ROUH_DB_HOST", "postgres"), port=env.get("ROUH_DB_PORT", "5432"),
                               dbname=env.get("ROUH_DB_NAME", "rouh"), user=env.get("ROUH_DB_USER", "rouh"),
                               password=env.get("ROUH_DB_PASSWORD", ""), connect_timeout=wait, autocommit=True,
                               application_name="rouh-rescue", options="-c statement_timeout=8000")
    except psycopg.Error as exc:
        raise NoDatabase(type(exc).__name__) from None


def _owner(c) -> dict | None:
    import psycopg

    try:
        row = c.execute("SELECT id, username, email, password, org_id FROM users WHERE is_active AND NOT is_guest "
                        "ORDER BY date_joined, id LIMIT 1").fetchone()
    except psycopg.Error:
        return None     # no accounts yet: the tables are not there
    if row is None:
        return None
    owner = {"id": row[0], "username": row[1], "email": (row[2] or "").strip().lower(), "password": row[3], "org": str(row[4] or "")}
    try:
        emails = [r[0] for r in c.execute('SELECT email FROM sign_in_emails WHERE user_id = %s ORDER BY "primary" DESC, added_at', (row[0],))]
    except psycopg.Error:
        emails = []
    owner["emails"] = emails or ([owner["email"]] if owner["email"] else [])
    return owner


def owner() -> dict | None:
    with database() as c:
        return _owner(c)


# --- sessions --------------------------------------------------------------------------------------


def _auth_hash(owner_row: dict) -> str:
    _django()
    from django.utils.crypto import salted_hmac

    return salted_hmac("django.contrib.auth.models.AbstractBaseUser.get_session_auth_hash", owner_row["password"],
                       algorithm="sha256").hexdigest()


def _read(data: str) -> dict:
    _django()
    from django.contrib.sessions.serializers import JSONSerializer
    from django.core import signing

    try:
        got = signing.loads(data, salt=SALT, serializer=JSONSerializer)
        return got if isinstance(got, dict) else {}
    except Exception:  # noqa: BLE001 - not signed by this Rouh is not signed in
        return {}


def _is_owners(data: str, who: dict, auth: str) -> bool:
    got = _read(data)
    return (str(got.get("_auth_user_id") or "") == str(who["id"])
            and hmac.compare_digest(str(got.get("_auth_user_hash") or ""), auth)
            # A sign-in made for a phone ends with that phone, which only Rouh knows (rouh/web/gate.py).
            and not got.get("mobile_device"))


def _known_file() -> Path:
    return DATA / "rescue" / "known.json"


def _known() -> dict:
    try:
        got = json.loads(_known_file().read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def signed_in(key: str) -> dict | None:
    """The owner, when this session is theirs; None for anybody else. {"email", "database": bool}."""
    if not re.fullmatch(r"[a-z0-9]{20,64}", key or ""):
        return None
    try:
        with database() as c:
            who = _owner(c)
            if who is None:
                return None
            row = c.execute("SELECT session_data FROM django_session WHERE session_key = %s AND expire_date > now()", (key,)).fetchone()
            if row is None or not _is_owners(row[0], who, _auth_hash(who)):
                return None
            return {**who, "database": True}
    except NoDatabase:
        kept = _known()
        until = (kept.get("sessions") or {}).get(_keyed("session", key))
        if until and float(until) > time.time():
            return {"id": kept.get("owner"), "emails": [], "email": "", "org": "", "database": False}
        return None


def remember() -> int:
    """Keep who is signed in, hashed with this Rouh's own secret, for when the database is away."""
    with database() as c:
        who = _owner(c)
        if who is None:
            return 0
        auth = _auth_hash(who)
        rows = c.execute("SELECT session_key, session_data, extract(epoch FROM expire_date) FROM django_session "
                         "WHERE expire_date > now() ORDER BY expire_date DESC LIMIT 500").fetchall()
    out = {_keyed("session", k): float(until) for k, data, until in rows if _is_owners(data, who, auth)}
    doc = {"owner": who["id"], "sessions": out}
    if doc != _known():
        path = _known_file()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(doc, fh)
        tmp.replace(path)
    return len(out)


def session(who: dict, seconds: int = AGE) -> str:
    """A new session of Rouh's for its owner, as a sign-in makes one; its key."""
    _django()
    from django.contrib.sessions.serializers import JSONSerializer
    from django.core import signing
    from django.utils.crypto import get_random_string

    key = get_random_string(32, "abcdefghijklmnopqrstuvwxyz0123456789")
    data = signing.dumps({"_auth_user_id": str(who["id"]), "_auth_user_backend": BACKEND, "_auth_user_hash": _auth_hash(who),
                          "renewed_at": time.time()}, compress=True, salt=SALT, serializer=JSONSerializer)
    with database() as c:
        c.execute("INSERT INTO django_session (session_key, session_data, expire_date) VALUES (%s, %s, now() + make_interval(secs => %s))",
                  (key, data, seconds))
    return key


def end_session(key: str) -> None:
    with database() as c:
        c.execute("DELETE FROM django_session WHERE session_key = %s", (key,))


def form_token(key: str) -> str:
    """What a form of this page carries: only a page drawn for this browser has it."""
    return _keyed("form", key)


def right_token(key: str, token: str) -> bool:
    return bool(key) and hmac.compare_digest(form_token(key), str(token or ""))


# --- signing in ------------------------------------------------------------------------------------

_wrong: list[float] = []
_wrong_lock = threading.Lock()


def by_password(name: str, password: str) -> str:
    """A session for the owner, when the name and the password are theirs; Not with the reason."""
    _django()
    from django.contrib.auth.hashers import check_password

    with _wrong_lock:
        now = time.time()
        _wrong[:] = [t for t in _wrong if now - t < 900]
        if len(_wrong) >= PASSWORDS:
            raise Not("Too many wrong passwords. Try again in a quarter of an hour, or use a code by email.")
        _wrong.append(now)      # counted before it is checked, so many at once are all counted
    who = owner()
    name = (name or "").strip().lower()
    theirs = who is not None and name in {who["username"].lower(), who["email"], *who["emails"]} - {""}
    # Checked either way, so the time it takes says nothing about whose name it is.
    right = check_password(password or "", who["password"] if theirs else
                           "scrypt$16384$x$8$5$" + base64.b64encode(b"0" * 64).decode())
    if not (theirs and right):
        raise Not("That email and password do not sign the owner of this Rouh in.")
    with _wrong_lock:
        _wrong.clear()
    return session(who)


def _limits(c, email: str, ip: str) -> str:
    now, hour = time.time(), time.time() - 3600
    q = "SELECT count(*) FROM sign_in_links WHERE route <> 'command' AND made_at >= %s"
    if c.execute(q + " AND email = %s", (now - GAP_SECONDS, email)).fetchone()[0]:
        return "gap"
    if c.execute(q + " AND email = %s", (hour, email)).fetchone()[0] >= PER_EMAIL:
        return "Too many sign-in emails went to this address in the last hour. Use the newest one, or your password."
    if (c.execute(q + " AND ip_key = %s", (hour, ip)).fetchone()[0] >= PER_IP or c.execute(q, (hour,)).fetchone()[0] >= ALL):
        return "Too many sign-in emails were asked for in the last hour. Try again later, or use your password."
    return ""


def send_code(email: str, ip: str, send) -> None:
    """A letter with a code to the owner's email, through `send(email, code)`. The same answer for
    any address: only an address that is the owner's gets a letter. Raises Not when none can go."""
    email = (email or "").strip().lower()[:254]
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", email):
        raise Not("Type your whole email address, such as you@example.com.")
    ip_key = _keyed("ip", ip)
    with database() as c:
        who = _owner(c)
        why = _limits(c, email, ip_key)
        if why == "gap":
            return
        if why:
            raise Not(why)
        now, token, code = time.time(), secrets.token_urlsafe(32), f"{secrets.randbelow(10**6):06d}"
        theirs = who is not None and email in who["emails"]
        if theirs:
            c.execute("UPDATE sign_in_links SET cancelled_at = %s WHERE email = %s AND used_at IS NULL AND cancelled_at IS NULL", (now, email))
        c.execute("INSERT INTO sign_in_links (token_hash, code_hash, email, user_id, browser, ip_key, route, next, made_at, expires_at, "
                  "cancelled_at, code_tries) VALUES (%s, %s, %s, %s, '', %s, %s, '', %s, %s, %s, 0)",
                  (_hash(token), _hash(email + ":" + code) if theirs else "", email, who["id"] if theirs else None, ip_key,
                   "rouh.land" if theirs else "", now, now + LINK_MINUTES * 60 if theirs else now, None if theirs else now))
    if theirs:
        threading.Thread(target=_sent, args=(send, email, code, token), daemon=True).start()


def _sent(send, email: str, code: str, token: str) -> None:
    try:
        send(email, code)
    except Exception as exc:  # noqa: BLE001 - said in the log; the page never says whose address it is
        print(f"rescue: a sign-in code could not be sent: {exc}", flush=True)
        try:
            with database() as c:
                c.execute("UPDATE sign_in_links SET cancelled_at = %s WHERE token_hash = %s", (time.time(), _hash(token)))
        except NoDatabase:
            pass


def by_code(email: str, typed: str) -> str:
    """A session for the owner, when this is the code in the newest letter to them; Not otherwise."""
    email, code = (email or "").strip().lower(), re.sub(r"\D", "", typed or "")
    wrong = "That code is not right, or is too old. The newest email has the right one."
    with database() as c:
        who = _owner(c)
        now = time.time()
        row = c.execute("SELECT id, code_hash, user_id FROM sign_in_links WHERE email = %s AND used_at IS NULL AND cancelled_at IS NULL "
                        "AND expires_at > %s AND code_hash <> '' AND next <> 'confirm-email' ORDER BY made_at DESC LIMIT 1", (email, now)).fetchone()
        if who is None or row is None or len(code) != 6 or row[2] != who["id"] or email not in who["emails"]:
            raise Not(wrong)
        if not hmac.compare_digest(row[1], _hash(email + ":" + code)):
            c.execute("UPDATE sign_in_links SET code_tries = code_tries + 1, cancelled_at = CASE WHEN code_tries + 1 >= %s THEN %s ELSE cancelled_at END "
                      "WHERE id = %s", (CODE_TRIES, now, row[0]))
            raise Not(wrong)
        if c.execute("UPDATE sign_in_links SET used_at = %s WHERE id = %s AND used_at IS NULL AND cancelled_at IS NULL", (now, row[0])).rowcount != 1:
            raise Not(wrong)
    return session(who)
