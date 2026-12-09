"""Bring back your Rouh from its bucket: a new machine, the bucket's details and the copies' password,
and nothing else (task 225, gaps G1 and G2, 9 December 2026).

Petar, that day: "I wanted to use the Cloudflare, so I know the restore worked. I didn't want to
restore from the old Rouh disk." Until then the public installer could only start a blank Rouh, no
command fetched a copy from the bucket, and opening one needed `age` and a 34 GB download by hand. So:

    curl -fsSL https://rouh.land/install.sh | ROUH_BRING_BACK=bucket sh     a new machine
    rouh setup, then Bring back                                            Rouh installed, no owner yet
    rouh bring-back --from-bucket                                          the same, by its name
    rouh install --bundle FILE                                             a bundle already opened

The swap that evening (task 225, step 225-02) found what was still in the way, and this answers it:
every answer is asked again when it is wrong rather than ending the install (G-7); the bucket is
listed right after it is described, from this process, before anything big is downloaded, so a
wrong account, bucket or key is said at once and asked again (G-10); a Cloudflare bucket in the EU
jurisdiction, whose address has `.eu.` in it, is found by itself (G-12); the Rouhs the bucket holds
are listed to choose from, or another folder typed (G-12); and the answers are saved in the settings
file as soon as the bucket has answered to them, so a later step that stops loses none of them, and
`linux_stack.py fetch` run by hand finds them (G-11).

It asks (or reads from ROUH_OFFSITE_*, for a script, or the settings file, from a try before)
Cloudflare R2 or Amazon S3, the account or the region, the bucket, its access key and secret, which
Rouh when the bucket holds several, and the password; then, before Rouh's stack first starts here:

1. the release made ready, nothing started (`linux_stack.py prepare`);
2. the chosen copy read from the bucket and opened in one go, in a box of the release's base, its
   SHA-256 checked against what was sent (`linux_stack.py fetch`, `rouh/offsite.py`);
3. brought in (`linux_stack.py import`): the database, the keys, the settings it ran with, the files,
   the chats' sessions and the workspace, and its own code, checked by the protected core;
4. the opened bundle deleted, since it opens every saved login; then Rouh starts as itself, sending
   its copies on to the same bucket, locked with the same password.

Nothing of the answers is ever on a command line or in a log: they pass to the tools in the
environment, and the settings file (0600) keeps them for the copies to come.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from common import (BOLD, DIM, NO, OK, RESET, WARN, Stop, ask, can_ask, choose, heading, read_settings, rouh_dir,
                    say, set_settings, settings_file, stack_tool)

#: What the copies' bucket and lock are, in the environment the tools read.
NEEDED = ("ROUH_OFFSITE_ENDPOINT", "ROUH_OFFSITE_BUCKET", "ROUH_OFFSITE_KEY_ID", "ROUH_OFFSITE_SECRET")
#: Every one of them `rouh bring-back` keeps, as `linux_stack.py` (OFFSITE) carries them.
KEPT = ("ROUH_OFFSITE_PROVIDER", "ROUH_OFFSITE_REGION", "ROUH_OFFSITE_ENDPOINT", "ROUH_OFFSITE_BUCKET",
        "ROUH_OFFSITE_KEY_ID", "ROUH_OFFSITE_SECRET", "ROUH_OFFSITE_PREFIX", "ROUH_OFFSITE_PASSPHRASE")
R2 = "https://{account}.r2.cloudflarestorage.com"
#: A Cloudflare bucket made in a jurisdiction (the EU's, or FedRAMP's) is reached only at an address
#: with it in: https://<account>.eu.r2.cloudflarestorage.com.
R2_IN = "https://{account}.{where}.r2.cloudflarestorage.com"
JURISDICTIONS = ("eu", "fedramp")
S3 = "https://s3.{region}.amazonaws.com"
#: Where every Rouh's copies are, one folder each (rouh/offsite.py, ROOT and prefix()).
ROOT = "rouh-backups/"
SUFFIX = ".bundle.age"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"


def wanted(flag: bool) -> bool:
    """Whether this install brings a Rouh back from its bucket: --from-bucket, or ROUH_BRING_BACK=bucket
    given to the public installer (`curl ... | ROUH_BRING_BACK=bucket sh`)."""
    return flag or os.environ.get("ROUH_BRING_BACK", "").strip().lower() == "bucket"


def _env(k: str) -> str:
    return os.environ.get(k, "").strip()


def _from_settings() -> None:
    """What a try before this one saved, for whatever the environment does not hold."""
    saved = read_settings()
    for k in KEPT:
        v = saved.get(k, "").strip().strip("'\"")
        if v and not _env(k):
            os.environ[k] = v


def save(*keys: str) -> None:
    """The answers kept in the settings file (0600), for the next try and for Rouh's next copies. A
    value the settings file cannot hold as it is (a password typed by hand with a space or a quote)
    stays in this process only, and is said."""
    values, kept_out = {}, []
    for k in keys or KEPT:
        v = _env(k)
        if not v:
            continue
        if re.fullmatch(r"[A-Za-z0-9_.,:/@+=-]*", v):
            values[k] = v
        else:
            kept_out.append(k)
    if values and settings_file().is_file():
        set_settings(**values)
    if kept_out:
        say(f"{DIM}  ({', '.join(kept_out)} has characters the settings file does not keep as they are: it is used "
            f"for this try and written in when your Rouh is brought in.){RESET}")


# --- the bucket, asked from this process with the standard library alone -------------------------------
#
# A list of what a prefix holds is one signed GET (AWS Signature Version 4, which R2 speaks too), so
# the answers are checked the moment they are typed, before the release's images are downloaded.


class BucketSaid(Exception):
    """The bucket answered with an error: its code (NoSuchBucket, AccessDenied ...) and its words."""

    def __init__(self, code: str, words: str = ""):
        super().__init__(code)
        self.code, self.words = code, words


def provider(endpoint: str) -> str:
    host = urllib.parse.urlsplit(endpoint).netloc.lower()
    if host.endswith(".r2.cloudflarestorage.com"):
        return "r2"
    if host.endswith(".amazonaws.com"):
        return "s3"
    return _env("ROUH_OFFSITE_PROVIDER") or "other"


def region(endpoint: str) -> str:
    if _env("ROUH_OFFSITE_REGION"):
        return _env("ROUH_OFFSITE_REGION")
    found = re.search(r"s3[.-]([a-z0-9-]+)\.amazonaws\.com", endpoint.lower())
    if found and found.group(1) not in ("external-1", "accelerate", "dualstack"):
        return found.group(1)
    return "us-east-1" if provider(endpoint) == "s3" else "auto"


def _q(text: str) -> str:
    return urllib.parse.quote(text, safe="-_.~")


def _get(endpoint: str, bucket: str, key_id: str, secret: str, query: dict, *, timeout: float = 20) -> ET.Element:
    """One signed GET of the bucket (ListObjectsV2), its XML answer; BucketSaid with the bucket's own
    error code, or a URLError when it cannot be reached at all."""
    u = urllib.parse.urlsplit(endpoint.rstrip("/"))
    if provider(endpoint) == "s3":
        host, path = f"{bucket}.{u.netloc}", "/"
    else:
        host, path = u.netloc, "/" + _q(bucket)
    qs = "&".join(f"{_q(k)}={_q(v)}" for k, v in sorted(query.items()))
    now = dt.datetime.now(dt.timezone.utc)
    amz, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    payload = hashlib.sha256(b"").hexdigest()
    headers = {"host": host, "x-amz-content-sha256": payload, "x-amz-date": amz}
    signed = ";".join(sorted(headers))
    canonical = "\n".join(["GET", path, qs, "".join(f"{k}:{headers[k]}\n" for k in sorted(headers)), signed, payload])
    where = region(endpoint)
    scope = f"{day}/{where}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = ("AWS4" + secret).encode()
    for part in (day, where, "s3", "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    req = urllib.request.Request(f"{u.scheme}://{host}{path}?{qs}", headers={
        "x-amz-content-sha256": payload, "x-amz-date": amz,
        "Authorization": f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={signed}, Signature={sig}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return ET.fromstring(r.read())
    except urllib.error.HTTPError as e:
        body = e.read() or b""
        try:
            doc = ET.fromstring(body)
            code = doc.findtext("Code") or doc.findtext(NS + "Code") or str(e.code)
            words = doc.findtext("Message") or doc.findtext(NS + "Message") or ""
        except ET.ParseError:
            code, words = str(e.code), ""
        raise BucketSaid(code, words) from None


def _list(endpoint: str, bucket: str, key_id: str, secret: str, prefix: str, delimiter: str = "") -> tuple[list, list]:
    """(objects [(key, bytes, when)], folders [prefix]) under prefix, every page."""
    objs, folders, token = [], [], ""
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if delimiter:
            q["delimiter"] = delimiter
        if token:
            q["continuation-token"] = token
        doc = _get(endpoint, bucket, key_id, secret, q)
        find = (lambda el, tag: el.findall(NS + tag) or el.findall(tag))
        text = (lambda el, tag: el.findtext(NS + tag) or el.findtext(tag) or "")
        for c in find(doc, "Contents"):
            objs.append((text(c, "Key"), int(text(c, "Size") or 0), text(c, "LastModified")))
        folders += [text(p, "Prefix") for p in find(doc, "CommonPrefixes")]
        if text(doc, "IsTruncated").lower() != "true":
            return objs, folders
        token = text(doc, "NextContinuationToken")


def rouhs_in(endpoint: str, bucket: str, key_id: str, secret: str) -> dict:
    """{prefix: [copy, oldest first]} for every Rouh with a copy under rouh-backups/, each copy
    {"key", "bytes", "at"} as `linux_stack.py fetch --list` gives them."""
    _objs, folders = _list(endpoint, bucket, key_id, secret, ROOT, "/")
    out = {}
    for p in sorted(folders):
        copies = sorted((o for o in _list(endpoint, bucket, key_id, secret, p)[0] if o[0].endswith(SUFFIX)))
        out[p] = [{"key": k, "bytes": n, "at": _when(w)} for k, n, w in copies]
    return out


def copies_under(endpoint: str, bucket: str, key_id: str, secret: str, prefix: str) -> list[dict]:
    objs = _list(endpoint, bucket, key_id, secret, prefix)[0]
    return [{"key": k, "bytes": n, "at": _when(w)} for k, n, w in sorted(o for o in objs if o[0].endswith(SUFFIX))]


def _when(text: str) -> str:
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return text


def endpoint_from(said: str) -> tuple[str, str]:
    """(endpoint, bucket named in it or "") from what was typed for Cloudflare: the account ID alone, or
    the bucket's whole S3 API address as R2 shows it, whose .eu. (or .fedramp.) is kept; ("", "") when
    no account ID is in it."""
    text = said.strip().lower()
    found = re.search(r"\b([0-9a-f]{32})(?:\.(eu|fedramp))?(?:\.r2\.cloudflarestorage\.com)?(/[a-z0-9.-]+)?", text)
    if not found:
        return "", ""
    account, where, path = found.group(1), found.group(2), found.group(3) or ""
    url = R2_IN.format(account=account, where=where) if where else R2.format(account=account)
    return url, path.strip("/")


def _other_jurisdictions(endpoint: str) -> list[str]:
    """The same Cloudflare account's addresses in each jurisdiction, for a bucket not found at endpoint."""
    found = re.match(r"https://([0-9a-f]{32})(?:\.(eu|fedramp))?\.r2\.cloudflarestorage\.com$", endpoint)
    if not found:
        return []
    account, here = found.group(1), found.group(2)
    return [R2_IN.format(account=account, where=j) for j in JURISDICTIONS if j != here] \
        + ([R2.format(account=account)] if here else [])


def check() -> dict:
    """The bucket listed with the answers in the environment; the endpoint mended when the bucket is
    in a Cloudflare jurisdiction (.eu.) the address did not say. {prefix: copies} on success; a Stop
    in plain words, saying which answer to look at, otherwise."""
    endpoint, bucket = _env("ROUH_OFFSITE_ENDPOINT"), _env("ROUH_OFFSITE_BUCKET")
    key_id, secret = _env("ROUH_OFFSITE_KEY_ID"), _env("ROUH_OFFSITE_SECRET")
    try:
        try:
            return rouhs_in(endpoint, bucket, key_id, secret)
        except BucketSaid as first:
            if first.code not in ("NoSuchBucket", "AccessDenied", "403", "InvalidBucketName"):
                raise
            for other in _other_jurisdictions(endpoint):
                try:
                    got = rouhs_in(other, bucket, key_id, secret)
                except (BucketSaid, urllib.error.URLError, OSError):
                    continue
                os.environ["ROUH_OFFSITE_ENDPOINT"] = other
                where = "EU" if ".eu." in other else "FedRAMP" if ".fedramp." in other else ""
                say(f"{OK} The bucket {bucket} is in Cloudflare's {where} jurisdiction, so its address has .{where.lower()}. "
                    f"in it: {other}" if where else f"{OK} The bucket {bucket} is at {other}")
                return got
            raise first
    except BucketSaid as e:
        raise Stop(_words(e, bucket)) from None
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, "reason", e)
        raise Stop(f"{urllib.parse.urlsplit(endpoint).netloc or 'The bucket'} could not be reached ({reason}). "
                   "Check the account ID or region, and this machine's internet connection.") from None


def _words(e: BucketSaid, bucket: str) -> str:
    kind = "Cloudflare" if provider(_env("ROUH_OFFSITE_ENDPOINT")) == "r2" else "Amazon"
    if e.code == "NoSuchBucket":
        return (f"{kind} has no bucket named {bucket} in that account"
                + (" (also looked in its EU jurisdiction)" if kind == "Cloudflare" else " in that region")
                + ". Check the bucket's name and the account ID" + ("" if kind == "Cloudflare" else " or region") + ".")
    if e.code in ("InvalidAccessKeyId", "SignatureDoesNotMatch", "Unauthorized", "401"):
        return f"{kind} did not take that access key and secret ({e.code}). Check both: copy them again from where you saved them."
    if e.code in ("AccessDenied", "403"):
        return (f"Those keys may not read the bucket {bucket} ({e.code}). The token needs Object Read on that bucket"
                + (", and an EU bucket is reached only with an address that has .eu. in it." if kind == "Cloudflare" else "."))
    if e.code in ("PermanentRedirect", "AuthorizationHeaderMalformed", "301", "IllegalLocationConstraintException"):
        return f"The bucket {bucket} is in another region than the one given ({e.code}). Give the region it was made in."
    return f"The bucket answered {e.code}{': ' + e.words if e.words else ''}."


# --- the questions ----------------------------------------------------------------------------------


def _ask_where() -> None:
    kind = choose(f"  {BOLD}R{RESET} Cloudflare R2, or {BOLD}S{RESET} Amazon S3? [R/s] ", [("r2", ""), ("s3", "")],
                  "s3" if provider(_env("ROUH_OFFSITE_ENDPOINT")) == "s3" else "r2")
    if kind == "r2":
        say(f"  {DIM}Your Cloudflare account ID is on Cloudflare's R2 page, under Account details. Or paste the bucket's whole",
            f"  S3 API address (R2 page, the bucket, Settings): a bucket made in the EU jurisdiction has .eu. in it.{RESET}")
        while True:
            now = _env("ROUH_OFFSITE_ENDPOINT") if provider(_env("ROUH_OFFSITE_ENDPOINT")) == "r2" else ""
            said = ask("  Account ID or S3 API address" + (f" [Enter keeps {now}]" if now else "") + ": ", default=now)
            url, named = endpoint_from(said)
            if url:
                break
            say(f"  {WARN} That has no Cloudflare account ID in it: 32 letters and digits (0 to 9, a to f). Try again.")
        os.environ.update(ROUH_OFFSITE_ENDPOINT=url, ROUH_OFFSITE_PROVIDER="r2", ROUH_OFFSITE_REGION="")
        if named and not _env("ROUH_OFFSITE_BUCKET"):
            os.environ["ROUH_OFFSITE_BUCKET"] = named
        return
    while True:
        now = _env("ROUH_OFFSITE_REGION")
        got = ask("  The bucket's region, for example eu-central-1" + (f" [Enter keeps {now}]" if now else "") + ": ",
                  default=now).strip().lower()
        found = re.search(r"s3[.-]([a-z0-9-]+)\.amazonaws\.com", got)
        got = found.group(1) if found else got
        if re.fullmatch(r"[a-z]{2}(-gov)?(-[a-z]+)+-\d", got):
            break
        say(f"  {WARN} {got or 'That'} is not an Amazon region. It is written like eu-central-1, beside the bucket in S3. Try again.")
    os.environ.update(ROUH_OFFSITE_ENDPOINT=S3.format(region=got), ROUH_OFFSITE_PROVIDER="s3", ROUH_OFFSITE_REGION=got)


def _ask_rest(again: bool) -> None:
    for key, words, hidden in (("ROUH_OFFSITE_BUCKET", "The bucket's name", False),
                               ("ROUH_OFFSITE_KEY_ID", "Its access key ID", False),
                               ("ROUH_OFFSITE_SECRET", "Its secret access key (not shown)", True)):
        if _env(key) and not again:
            continue
        now = _env(key)
        keep = (" [Enter keeps the one given]" if hidden else f" [Enter keeps {now}]") if now else ""
        while True:
            got = "".join(ask(f"  {words}{keep}: ", hidden=hidden).split()) or now
            if got:
                break
            say(f"  {WARN} Nothing was typed. Paste it, or press Ctrl-C to stop.")
        if key == "ROUH_OFFSITE_BUCKET" and "/" in got:
            got = got.rstrip("/").rsplit("/", 1)[-1]
        os.environ[key] = got


def answers() -> dict:
    """The bucket and the lock, into this process's environment, checked with the bucket itself: asked
    in the terminal (again when the bucket says an answer is wrong), or taken from ROUH_OFFSITE_* or
    from the settings file a try before saved them in. {prefix: copies}, what the bucket holds."""
    _from_settings()
    given = all(_env(k) for k in NEEDED)
    if not given and not can_ask():
        raise Stop("Bringing a Rouh back from its bucket asks for the bucket and the password: run it in a terminal, "
                   "or give ROUH_OFFSITE_ENDPOINT, _BUCKET, _KEY_ID, _SECRET and _PASSPHRASE.")
    if not given:
        heading("Your Rouh's copies: where they are")
        say("The bucket your Rouh sent its copies to, and the password they are locked with. Your Rouh showed all of them",
            "on Anatomy › Meta › Copy off this machine, under What a restore needs. Nothing you type is shown, and it is kept",
            f"only in this machine's settings file, {settings_file()}, readable by you alone, for Rouh's next copies.", "")
        if not _env("ROUH_OFFSITE_ENDPOINT"):
            _ask_where()
        _ask_rest(False)
    for _round in range(20):
        say(f"{DIM}  Looking in the bucket…{RESET}")
        try:
            held = check()
        except Stop as e:
            if not can_ask():
                raise
            say(f"  {NO} {e}")
            pick = choose(f"  Change {BOLD}W{RESET} where (account or region), {BOLD}B{RESET} the bucket and its keys, "
                          f"or {BOLD}A{RESET} all of it? [W/b/a] ", [("where", ""), ("bucket", ""), ("all", "")],
                          "bucket" if "key" in str(e) or "bucket named" in str(e) else "where")
            if pick in ("where", "all"):
                _ask_where()
            if pick in ("bucket", "all"):
                _ask_rest(True)
            continue
        save("ROUH_OFFSITE_PROVIDER", "ROUH_OFFSITE_REGION", "ROUH_OFFSITE_ENDPOINT", "ROUH_OFFSITE_BUCKET",
             "ROUH_OFFSITE_KEY_ID", "ROUH_OFFSITE_SECRET")
        say(f"{OK} The bucket {_env('ROUH_OFFSITE_BUCKET')} answered. Its details are saved in {settings_file()}.")
        return held
    raise Stop("The bucket did not answer to what was typed. Nothing was changed.")


def _password() -> None:
    if _env("ROUH_OFFSITE_PASSPHRASE") or _env("ROUH_OFFSITE_IDENTITY"):
        return
    while True:
        got = ask("  The copies' password, or the path of your age key file if they are locked with one (not shown): ",
                  hidden=True).strip()
        if got:
            break
        say(f"  {WARN} Nothing was typed. Paste the password, or press Ctrl-C to stop.")
    key = Path(got).expanduser()
    if key.is_file() and "AGE-SECRET-KEY-" in key.read_text(errors="replace"):
        os.environ["ROUH_OFFSITE_IDENTITY"] = str(key.resolve())
    else:
        os.environ["ROUH_OFFSITE_PASSPHRASE"] = got


def _gb(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.0f} MB"


def which(held: dict) -> dict:
    """The Rouh in the bucket to bring back, and its newest copy (or ROUH_OFFSITE_COPY, by name): listed
    to choose from when the bucket holds several, or another folder typed (gap G-12)."""
    rouhs = {p: c for p, c in held.items() if c}
    names = sorted(rouhs)
    prefix = _env("ROUH_OFFSITE_PREFIX")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    if prefix and prefix not in rouhs:
        copies = copies_under(_env("ROUH_OFFSITE_ENDPOINT"), _env("ROUH_OFFSITE_BUCKET"), _env("ROUH_OFFSITE_KEY_ID"),
                              _env("ROUH_OFFSITE_SECRET"), prefix)
        if copies:
            rouhs[prefix] = copies
        elif not can_ask():
            raise Stop(f"The bucket holds no copy under {prefix}" + (": it holds " + ", ".join(names) if names else "") + ".")
        else:
            say(f"  {WARN} The bucket holds no copy under {prefix}.")
            prefix = ""
    if not prefix and len(names) == 1 and not can_ask():
        prefix = names[0]
    if not prefix:
        if not can_ask():
            raise Stop("The bucket holds the copies of " + (f"{len(names)} Rouhs ({', '.join(names)})" if names else "no Rouh "
                       "under rouh-backups/") + ": say which folder with ROUH_OFFSITE_PREFIX.")
        prefix = _choose_rouh(rouhs, names)
        rouhs.setdefault(prefix, [])
        if not rouhs[prefix]:
            rouhs[prefix] = copies_under(_env("ROUH_OFFSITE_ENDPOINT"), _env("ROUH_OFFSITE_BUCKET"),
                                         _env("ROUH_OFFSITE_KEY_ID"), _env("ROUH_OFFSITE_SECRET"), prefix)
    copies = rouhs[prefix]
    want = _env("ROUH_OFFSITE_COPY")
    pick = next((c for c in copies if c["key"].endswith("/" + want)), None) if want else copies[-1]
    if pick is None:
        raise Stop(f"There is no copy {want} under {prefix}.")
    os.environ["ROUH_OFFSITE_PREFIX"] = prefix
    save("ROUH_OFFSITE_PREFIX")
    return pick


def _choose_rouh(rouhs: dict, names: list[str]) -> str:
    heading("Which Rouh?")
    if names:
        say("The bucket holds the copies of " + ("this Rouh, in its own folder:" if len(names) == 1 else
                                                 f"these {len(names)} Rouhs, each in its own folder:"))
        for i, p in enumerate(names, 1):
            newest = rouhs[p][-1]
            say(f"  {BOLD}{i}{RESET}  {p}   newest copy {newest['at']}, {_gb(newest['bytes'])}; {len(rouhs[p])} kept")
    else:
        say(f"The bucket has no folder under {ROOT} with a copy of a Rouh in it.")
    say(f"  {BOLD}o{RESET}  another folder, typed (the folder is on the Rouh's Copy off this machine page)", "")
    while True:
        got = ask("Which one? " + ("[1] " if names else ""), default="1" if names else "").strip()
        if got.isdigit() and 1 <= int(got) <= len(names):
            say(f"{OK} {names[int(got) - 1]}")
            return names[int(got) - 1]
        if got.lower() in ("o", "other"):
            typed = ask("  The folder, for example rouh-backups/my-rouh/: ").strip().strip("/")
            if not typed:
                continue
            typed += "/"
            found = copies_under(_env("ROUH_OFFSITE_ENDPOINT"), _env("ROUH_OFFSITE_BUCKET"), _env("ROUH_OFFSITE_KEY_ID"),
                                 _env("ROUH_OFFSITE_SECRET"), typed)
            if found:
                rouhs[typed] = found
                say(f"{OK} {typed}: {len(found)} cop{'y' if len(found) == 1 else 'ies'}, the newest {found[-1]['at']}")
                return typed
            say(f"  {WARN} There is no copy of a Rouh under {typed}. Try again.")
            continue
        say(f"  {WARN} Type one of the numbers above" + (", or o for another folder." if names else ", or o."))


def bring_back(bundle: str = "", held: dict | None = None) -> None:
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
        pick = which(held if held is not None else answers())
        name = pick["key"].rsplit("/", 1)[-1].removesuffix(".age")
        say("", f"{OK} The newest copy of {pick['key'].split('/')[-2]}: sent {pick['at']}, {_gb(pick['bytes'])}.")
        path = folder / name
        made_here = True
        opened = folder / (name + ".opened.json")
        if path.is_file() and opened.is_file() and json.loads(opened.read_text()).get("key") == pick["key"]:
            say(f"{OK} It was read and opened already, on a try before this one: {path}")
        else:
            for stale in (path, opened):
                if stale.exists():
                    stale.unlink()
            _password()
            for _try in range(5):
                heading("Reading your Rouh's copy from the bucket (the longest step: about a minute a GB)")
                more = ["--identity", _env("ROUH_OFFSITE_IDENTITY")] if _env("ROUH_OFFSITE_IDENTITY") else []
                r = stack_tool("fetch", str(path), "--key", pick["key"].rsplit("/", 1)[-1], *more, timeout=12 * 3600)
                if r.returncode == 0 and path.is_file():
                    break
                path.unlink(missing_ok=True)
                wrong_lock = _env("ROUH_OFFSITE_PASSPHRASE") or _env("ROUH_OFFSITE_IDENTITY")
                if not can_ask():
                    raise Stop("The copy could not be read or opened; the words above say why. Nothing was brought in.")
                say(f"  {NO} The copy could not be read or opened; the words above say why. Nothing was brought in.")
                if wrong_lock and choose(f"  Type the password again ({BOLD}p{RESET}), or stop ({BOLD}s{RESET})? [P/s] ",
                                         [("password", ""), ("stop", "")], "password") == "password":
                    os.environ.pop("ROUH_OFFSITE_PASSPHRASE", None)
                    os.environ.pop("ROUH_OFFSITE_IDENTITY", None)
                    _password()
                    continue
                raise Stop("Stopped. Run the same command again to carry on: the bucket's details are saved.")
            else:
                raise Stop("The copy could not be opened in five tries. Nothing was brought in.")
            opened.write_text(json.dumps({"key": pick["key"]}) + "\n")
            save("ROUH_OFFSITE_PASSPHRASE")
    heading("Bringing your Rouh in")
    os.environ["ROUH_BY_ROUH_COMMAND"] = "1"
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
