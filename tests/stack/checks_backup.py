"""CONTAINERS.md: the nightly copies of the database, the weekly encrypted copy off the machine,
and an existing Rouh brought into a fresh stack.

What is checked is what a person would lose: a saved login (a Cloudflare token sealed with
rouh/encryption.py, read back the way Rouh reads it, `cloudflare.cloudflare_token`) and a file of
the data directory. Each check puts them there, takes the copy, and gets them back from it.

- backup.daily: the backup part copies the database into the backups volume (rouh's alone), the
  core says when (server_health), and a copy puts a changed database back as it was.
- backup.offsite: the core sends the weekly copy to the stand-in for R2 (rouh/testing/fake_s3.py);
  what arrived is age's format and nothing readable, it holds Rouh's own code at /code's commit, the real `age` opens it with the private key
  run.sh made (STACK_OFFSITE_KEY), and its database restores into a database of its own.
- import.existing: `manage.py export_rouh` in this stack, `linux_stack.import_bundle` into a second,
  fresh stack (this one's project and -import), which starts with the same owner, the same signed-in cookie, the
  saved login opening with the key that came with it, and the file there; and, since 9 December
  2026 (bundle version 3), the worker's part: a chat's Claude Code session and the one program's
  data in the worker's home, and a file dropped into a chat in the store of files, each back where
  the second stack's worker and core look for it, as rouh's, with a cache left out. It stops this
  stack to free its ports, so smoke.py runs it last.
  Since 9 December 2026 (task 225, bundle version 4) the Rouh it brings in comes from the bucket, as
  `rouh bring-back --from-bucket` brings one: sent by the core (`offsite_backup run`), read back and
  opened by `linux_stack.fetch_box` in a box of the base, then imported; and it carries the settings
  file (a setting found again, the bucket's secret never in it), the rest of the keys volume (a grant
  back in the second stack's keys), and a run checkout's unsaved work (a new file, back under
  ~/unsaved-work).
"""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import smoke
from smoke import Failed, Stack, check, expect

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "deploy" / "container"))

BACKUP = "/opt/rouh-guard/bin/rouh-backup"
S3 = 9019
ZONE, TOKEN = "stack-test.example", "cf-stack-test-saved-login-0123456789"
FILE, TEXT = "/data/rouh/attachments/stack-test/kept.txt", "a file of the Rouh, to be found again"
#: A command in the core as rouh, with the encryption key the server has (the core's start hands it
#: only to the server; rouh-core-entrypoint).
AS_ROUH = "cd /code && export ROUH_ENCRYPTION_KEY=\"$(tr -d '\\r\\n' < /keys/encryption.key)\"; "
#: The worker's part (one/backup.py): what each is, where the worker keeps it, and what it holds.
SESSION = "/home/rouh/.claude/projects/-home-rouh-runs-free-chat-1-chat-5ac0ffee0001/0f1e2d3c-stack-test.jsonl"
#: A session at a path past 100 characters, as a run's real ones are: until 9 December 2026 such a file
#: went into the copy outside the worker's part and was not brought back (rouh/bundle.py, _worker_into).
LONG_SESSION = ("/home/rouh/.claude/projects/-home-rouh-runs-0f1e2d3c-a-run-with-a-long-name-as-runs-have-"
                "them/0f1e2d3c-1111-2222-3333-444455556666.jsonl")
WORKER_KEPT = ((SESSION, '{"type":"user","message":"a chat to carry on"}'),
               (LONG_SESSION, '{"type":"user","message":"a run with a long path"}'),
               ("/home/rouh/one-data/free-chat/prompts/chat-5ac0ffee0001.txt", "the chat's own words"),
               ("/home/rouh/.claude/cache/left-out.txt", "a cache, never in a copy"))
DROPPED, DROPPED_TEXT = "/run/one/files/chats/chat-5ac0ffee0001/dropped.txt", "a file dropped into a chat"
#: The rest of the keys volume (version 4): a grant the owner gave, as the key proxy keeps it.
GRANT, GRANT_TEXT = "/keys/stack_test_grant.json", '{"until": 1, "what": "a grant to carry"}'
#: A run's checkout with work never saved anywhere else (one/backup.py, unsaved-work).
UNSAVED_RUN, UNSAVED_TEXT = "/home/rouh/runs/stack-test-unsaved", "a file a run made and never committed"


def _core(s: Stack, command: str, compose: list[str] | None = None, timeout: float = 600) -> str:
    args = [*(compose or s.compose), "exec", "-T", "--user", "10001", "core", "bash", "-c", AS_ROUH + command]
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise Failed(f"in the core, {command[:60]}... exited {r.returncode}: {(r.stderr.strip() + ' ' + r.stdout.strip())[-700:]}")
    return r.stdout


def _shell(code: str) -> str:
    """Python with Rouh's Django set up, as its own commands set it up (smoke.Stack.manage)."""
    return "python - <<'PY'\nfrom rouh.project import setup\nsetup()\n" + code.strip("\n") + "\nPY"


def _token(s: Stack, compose: list[str] | None = None) -> str:
    """What Rouh opens for the saved login now: "same", "other", or why it could not."""
    return _core(s, _shell(f"""
from rouh import cloudflare
try:
    print("same" if cloudflare.cloudflare_token({ZONE!r}) == {TOKEN!r} else "other")
except Exception as e:
    print("cannot", type(e).__name__)
"""), compose).strip().splitlines()[-1]


_MARKED: list = []


def _mark(s: Stack) -> None:
    """The saved login and the file, once."""
    if _MARKED:
        return
    got = _core(s, _shell(f"""
import time
from rouh.encryption import box
from rouh.models import CloudflareZone, User
org = str(User.objects.filter(is_active=True, is_guest=False).first().org_id)
CloudflareZone.objects.update_or_create(org_id=org, zone={ZONE!r}, defaults=dict(
    token_sealed=box().seal({TOKEN!r}), last4={TOKEN[-4:]!r}, saved_at=time.time(), source="settings",
    carried=True, made_at=time.time()))
print("sealed with the key from", box().key_source)
"""))
    expect("environment" in got, f"the saved login was not sealed with the stack's own key: {got[-300:]}")
    _core(s, f"mkdir -p {os.path.dirname(FILE)} && printf %s {shlex.quote(TEXT)} > {FILE}")
    expect(_token(s) == "same", "the saved login does not open in the stack it was saved in")
    _MARKED.append(True)


def _copy_now(s: Stack) -> str:
    r = s.run("backup", f"{BACKUP} now")
    expect(r.returncode == 0 and "copied the database into" in r.stdout, f"rouh-backup now: {(r.stdout + r.stderr)[-500:]}")
    return r.stdout.split("copied the database into ", 1)[1].split(",", 1)[0].strip()


def _wait_core(compose: list[str], limit: float = 900) -> None:
    """Until the core's container is healthy. After a change of the code, which starts it again a moment
    after it still says healthy, `Stack.on_newest` is waited for first."""
    end = time.time() + limit
    while time.time() < end:
        box = subprocess.run([*compose, "ps", "-q", "core"], capture_output=True, text=True, timeout=60).stdout.strip()
        got = subprocess.run(["docker", "inspect", "-f", "{{.State.Health.Status}}", box],
                             capture_output=True, text=True, timeout=60).stdout.strip() if box else ""
        if got == "healthy":
            return
        time.sleep(2)
    raise Failed(f"the core did not come up healthy in {int(limit / 60)} minutes")


@check("backup.daily")
def backup_daily(s: Stack) -> None:
    _mark(s)
    name = _copy_now(s)
    # rouh's alone, and the core can read it but not change it.
    listed = s.run("core", "ls -ln /backups/daily; touch /backups/daily/x 2>&1 || true", user="10001").stdout
    row = next((line for line in listed.splitlines() if name in line), "")
    expect(row.startswith("-rw-------") and " 10001 10001 " in row, f"the copy is not rouh's alone: {row or listed[-300:]}")
    expect("Read-only file system" in listed, f"the core can write the copies: {listed[-300:]}")
    # Nothing in the backup part runs as root once it is started.
    procs = s.run("backup", "for p in /proc/[0-9]*; do n=${p#/proc/}; [ \"$n\" = 1 ] || [ \"$n\" = $$ ] && continue; "
                            "u=$(awk '/^Uid:/{print $2}' $p/status 2>/dev/null); [ -n \"$u\" ] && echo \"$n $u $(tr '\\0' ' ' < $p/cmdline | cut -c1-60)\"; done",
                  user="10001").stdout
    root = [line for line in procs.splitlines() if line.split(" ")[1:2] == ["0"]]
    expect(procs.strip() and not root, f"the backup part runs something as root: {root[:3] or procs[-300:]}")
    # Rouh says when the newest was made.
    said = s.tool("server_health", {})
    expect("nightly copy of the database was made" in said and "kept" in said, f"server_health on the copies: {said[-600:]}")

    # A copy puts the database back as it was: the saved login changed, then the copy restored.
    _core(s, _shell(f"from rouh.models import CloudflareZone; from rouh.encryption import box; "
                    f"CloudflareZone.objects.filter(zone={ZONE!r}).update(token_sealed=box().seal('changed since'))"))
    expect(_token(s) == "other", "the saved login did not change")
    refused = s.run("backup", f"{BACKUP} restore {name}")
    expect(refused.returncode != 0 and "Stop the core first" in refused.stderr,
           f"a restore under a running Rouh was not refused: {(refused.stdout + refused.stderr)[-300:]}")
    subprocess.run([*s.compose, "stop", "core"], capture_output=True, timeout=300)
    try:
        put = s.run("backup", f"{BACKUP} restore {name}", timeout=600)
    finally:
        subprocess.run([*s.compose, "start", "core"], capture_output=True, timeout=300)
        s.ws = None
    expect(put.returncode == 0 and "is as it was in" in put.stdout, f"rouh-backup restore: {(put.stdout + put.stderr)[-500:]}")
    _wait_core(s.compose)
    expect(_token(s) == "same", "the database restored from the copy does not hold the saved login as it was")


@check("keeps.copies")
def keeps_copies(s: Stack) -> None:
    """What Rouh keeps (rouh/lean.py, task 185): the preset is set up, nothing says "Not yet in force",
    and the copy part keeps the number of copies the owner confirmed in Rouh, and only that."""
    got = _core(s, _shell("""
from rouh import lean
from rouh.modeldefaults import org_now
org = str(org_now())
page = lean.page(org)
print("preset", page["preset"])
print("not_yet", sum(1 for r in page["items"] if r["not_yet"]))
print("rows", " ".join(r["id"] for r in page["items"] if r["id"].endswith("_versions")))
"""))
    expect("preset installed" in got, f"the Rouh did not set itself up as Installed: {got[-400:]}")
    expect("not_yet 0" in got, f"a row still says Not yet in force: {got[-400:]}")
    expect("card_versions" in got and "file_versions" in got and "contact_versions" in got and "page_versions" in got,
           f"the rows for old versions are missing: {got[-400:]}")
    # Two copies confirmed, as the page confirms a press: the next copies leave two, and say why.
    _core(s, _shell("""
from rouh import lean
from rouh.modeldefaults import org_now
lean._apply("nightly_copies", str(org_now()), "keep", 2, "the stack test")
"""))
    try:
        for _ in range(3):
            r = s.run("backup", f"{BACKUP} now")
            expect(r.returncode == 0 and "the newest 2 are kept (as confirmed in Rouh)" in r.stdout,
                   f"the copy part did not keep the confirmed number: {(r.stdout + r.stderr)[-500:]}")
            time.sleep(1.2)
        n = s.run("backup", "ls /backups/daily | grep -c '^rouh-.*\\.dump$'").stdout.strip()
        expect(n == "2", f"the backups volume holds {n} copies, not the 2 confirmed")
    finally:
        _core(s, _shell("""
from rouh.models import LeanApplied
LeanApplied.objects.filter(item="nightly_copies").delete()
"""))


@check("backup.offsite")
def backup_offsite(s: Stack) -> None:
    _mark(s)
    # Not set up, it says so and sends nothing.
    off = _core(s, "env -u ROUH_OFFSITE_ENDPOINT -u ROUH_OFFSITE_BUCKET -u ROUH_OFFSITE_KEY_ID -u ROUH_OFFSITE_SECRET "
                   "python manage.py offsite_backup run")
    expect("Nothing done: no copy off this machine is set up" in off, f"offsite_backup run with nothing set up: {off[-300:]}")
    _copy_now(s)
    # As a person runs it, beside the server: the key is found in the keys volume.
    sent = _core(s, "env -u ROUH_ENCRYPTION_KEY python manage.py offsite_backup run")
    expect(f"Sent rouh-backups/{_project(s)}/" in sent, f"offsite_backup run: {sent[-500:]}")
    seen = s.standin(S3, "/_objects")
    objs = [o for o in seen.get("objects", []) if o["key"].endswith(".bundle.age")]
    expect(objs and seen.get("keys_seen") == ["stack-test-key-id"], f"what reached the stand-in for R2: {json.dumps(seen)[:500]}")
    said = s.tool("server_health", {})
    expect("newest off-site copy was sent" in said, f"server_health on the off-site copy: {said[-600:]}")

    key = os.environ.get("STACK_OFFSITE_KEY", "")
    expect(key and os.path.isfile(key) and shutil.which("age"),
           "the real age and the key run.sh made with it are needed to open the copy (STACK_OFFSITE_KEY)")
    with tempfile.TemporaryDirectory() as tmp:
        _core(s, "rm -f /tmp/offsite.age && python manage.py offsite_backup fetch --to /tmp/offsite.age")
        subprocess.run([*s.compose, "cp", "core:/tmp/offsite.age", f"{tmp}/copy.age"], check=True, capture_output=True, timeout=300)
        s.run("core", "rm -f /tmp/offsite.age", user="10001")
        raw = Path(f"{tmp}/copy.age").read_bytes()
        expect(raw.startswith(b"age-encryption.org/v1\n-> X25519 "), f"the copy is not age's format: {raw[:60]!r}")
        for plain in (b"rouh-bundle", TEXT.encode(), b"bundle.json", b"PGDMP"):
            expect(plain not in raw, f"the copy in the bucket has {plain!r} readable in it")
        opened = subprocess.run(["age", "-d", "-i", key, "-o", f"{tmp}/bundle.tar", f"{tmp}/copy.age"],
                                capture_output=True, text=True, timeout=300)
        expect(opened.returncode == 0, f"the real age could not open the copy: {opened.stderr[-300:]}")
        from rouh import bundle

        about = bundle.read_about(f"{tmp}/bundle.tar")
        bundle.check_dump(f"{tmp}/bundle.tar", about)
        expect(about.get("encryption_key") and about.get("django_key"), f"the copy does not hold the keys: {about}")
        with tarfile.open(f"{tmp}/bundle.tar") as t:
            got = t.extractfile(f"{bundle.DATA}/{FILE.removeprefix('/data/rouh/')}").read().decode()
            expect(got == TEXT, f"the copy's file is not the one saved: {got[:100]!r}")
            mine = hashlib.sha256(t.extractfile(bundle.ENCRYPTION_KEY).read().strip()).hexdigest()
            t.extract(bundle.DUMP, tmp, filter="data")
        theirs = s.run("core", "tr -d '\\r\\n' < /keys/encryption.key | sha256sum", user="10001").stdout.split()[0]
        expect(mine == theirs, "the copy's encryption key is not this Rouh's")
        # Rouh's own code, with its history (task 98, gap G19): at the commit /code is at, byte for byte.
        bundle.check_code(f"{tmp}/bundle.tar", about)
        head = s.run("core", "git -c safe.directory='*' -C /code rev-parse HEAD", user="10001").stdout.strip()
        expect((about.get("code") or {}).get("head") == head,
               f"the copy does not hold this Rouh's own code at {head[:12]}: {about.get('code')}")
        # And its database restores, into a database of its own beside Rouh's.
        subprocess.run([*s.compose, "cp", f"{tmp}/{bundle.DUMP}", "postgres:/tmp/offsite.dump"], check=True,
                       capture_output=True, timeout=300)
    r = s.run("postgres", "set -e; dropdb -U rouh --if-exists offsitecheck; createdb -U rouh offsitecheck; "
                          "pg_restore -U rouh -d offsitecheck --no-owner --no-privileges --exit-on-error /tmp/offsite.dump; "
                          f"psql -U rouh -d offsitecheck -Atc \"select count(*) from cloudflare_zones where zone = '{ZONE}'\"; "
                          "dropdb -U rouh offsitecheck; rm -f /tmp/offsite.dump", timeout=600)
    expect(r.returncode == 0 and r.stdout.strip().splitlines()[-1:] == ["1"],
           f"the copy's database did not restore: {(r.stdout + r.stderr)[-500:]}")


def rouh_bundle_about(path: Path) -> dict:
    from rouh import bundle

    about = bundle.read_about(str(path))
    bundle.check_dump(str(path), about)
    return about


def _project(s: Stack) -> str:
    """This stack's Compose project, run.sh's -p."""
    return s.compose[s.compose.index("-p") + 1]


def _second(s: Stack) -> tuple[list[str], str]:
    """The Compose command of the second stack, the one a Rouh is brought into, and its name."""
    c = list(s.compose)
    name = _project(s) + "-import"
    c[c.index("-p") + 1] = name
    return c, name


def _release_env(s: Stack) -> dict:
    out: dict = {}
    for i, a in enumerate(s.compose):
        if a == "--env-file" and Path(s.compose[i + 1]).is_file():
            for line in Path(s.compose[i + 1]).read_text().splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    out.setdefault(k.strip(), v.strip())
    return out


# A restore starts Rouh again, and bringing it into a second stack stops this one.
smoke.LAST.add("backup.daily")
smoke.FINAL.add("import.existing")
smoke.LIMIT.update({"backup.daily": 900, "backup.offsite": 600, "import.existing": 3000})


@check("import.existing")
def import_existing(s: Stack) -> None:
    import linux_stack

    # The check before may have put other code in place (guard.undo), and the core be starting again.
    s.on_newest()
    _wait_core(s.compose)
    _mark(s)
    _copy_now(s)
    # The worker's part: a chat's session and the one program's data in the worker's home, a file
    # dropped into a chat in the store of files (rouh/filestore.py), each as the worker writes it.
    for where, text in (*WORKER_KEPT, (DROPPED, DROPPED_TEXT)):
        r = s.run("worker", f"mkdir -p {shlex.quote(os.path.dirname(where))} && printf %s {shlex.quote(text)} > {shlex.quote(where)}",
                  user="10001")
        expect(r.returncode == 0, f"could not put {where} in the worker: {r.stderr[-300:]}")
    # The rest of the keys volume, and a run's checkout with a file never committed (version 4).
    _core(s, f"printf %s {shlex.quote(GRANT_TEXT)} > {GRANT} && chmod 440 {GRANT}")
    r = s.run("worker", f"set -e; git init -q {UNSAVED_RUN}; printf %s {shlex.quote(UNSAVED_TEXT)} > {UNSAVED_RUN}/new.txt",
              user="10001")
    expect(r.returncode == 0, f"could not make a run's checkout in the worker: {r.stderr[-300:]}")
    # The export, in this stack's core, never saying a key.
    said = _core(s, "rm -f /data/export.bundle; out=$(env -u ROUH_ENCRYPTION_KEY python manage.py export_rouh --out /data/export.bundle --dump newest 2>&1); "
                    "k=$(tr -d '\\r\\n' < /keys/encryption.key); case \"$out\" in *\"$k\"*) echo LEAKED;; esac; "
                    "echo \"$out\"; stat -c '%a %u' /data/export.bundle")
    expect("LEAKED" not in said and "Made /data/export.bundle" in said and said.strip().endswith("600 10001"),
           f"export_rouh: {said[-500:]}")
    expect("the worker's part: " in said and "Claude Code sessions" in said,
           f"export_rouh made the copy without the worker's part: {said[-500:]}")
    django = s.run("core", "sha256sum < /data/rouh/django-secret.key", user="10001").stdout.split()[0]
    base = _release_env(s).get("ROUH_BASE_IMAGE", "")
    expect(base, "the stack test's release.env names no base image")
    s.run("core", "rm -f /data/export.bundle", user="10001")
    second, SECOND = _second(s)
    # The copy off the machine, sent now, and read back from the bucket as `rouh bring-back --from-bucket`
    # reads it: listed, then read and opened in a box of the base on the stand-ins' network.
    sent = _core(s, "env -u ROUH_ENCRYPTION_KEY python manage.py offsite_backup run", timeout=1200)
    expect(f"Sent rouh-backups/{_project(s)}/" in sent, f"offsite_backup run: {sent[-500:]}")
    settings = _release_env(s)
    for k in ("ROUH_OFFSITE_ENDPOINT", "ROUH_OFFSITE_BUCKET", "ROUH_OFFSITE_KEY_ID", "ROUH_OFFSITE_SECRET"):
        os.environ[k] = settings.get(k, "")
    os.environ["ROUH_OFFSITE_PREFIX"] = f"rouh-backups/{_project(s)}/"
    net = f"{_project(s)}_standins"
    with tempfile.TemporaryDirectory() as tmp:
        os.chmod(tmp, 0o777)            # the box writes the opened copy as this user, or as root with rootless Docker
        held = linux_stack.fetch_box(base, ["list"], network=net)
        copies = (held.get("rouhs") or {}).get(os.environ["ROUH_OFFSITE_PREFIX"]) or []
        expect(copies, f"fetch --list does not see this Rouh's copies: {json.dumps(held)[:400]}")
        try:
            got = linux_stack.fetch_box(base, ["open", copies[-1]["key"], "rouh.bundle"], out=Path(tmp), network=net,
                                        identity=os.environ.get("STACK_OFFSITE_KEY", ""))
        except linux_stack.Stop as e:
            raise Failed(f"the copy could not be read back from the bucket and opened: {e}") from None
        path = Path(tmp) / "rouh.bundle"
        expect(path.is_file() and got.get("plain_bytes") == path.stat().st_size, f"fetch open: {got}")
        about = rouh_bundle_about(path)
        expect(about.get("version") == 4 and "stack_test_grant.json" in (about.get("more_keys") or []),
               f"the copy does not carry the rest of the keys volume: {about.get('version')} {about.get('more_keys')}")
        carried = linux_stack.carried_settings(path) or ""
        recipient = settings.get("ROUH_OFFSITE_RECIPIENT", "")
        expect(recipient and f"ROUH_OFFSITE_RECIPIENT={recipient}" in carried,
               f"the copy's settings file does not carry the settings it ran with: {carried[:300]!r}")
        for never in ("ROUH_OFFSITE_SECRET", "ROUH_ENCRYPTION_KEY=", settings.get("ROUH_OFFSITE_SECRET", "-")):
            expect(never not in carried, f"the copy's settings file holds {never.split('=')[0]}, which it never may")
        merged = Path(tmp) / "settings.env"
        merged.write_text("POSTGRES_PASSWORD=this-machines-own\nROUH_PORT=1\n")
        linux_stack.merge_settings(merged, carried, offsite={"ROUH_OFFSITE_PASSPHRASE": "given at the restore"})
        lines = merged.read_text().splitlines()
        expect("POSTGRES_PASSWORD=this-machines-own" in lines and f"ROUH_OFFSITE_RECIPIENT={recipient}" in lines
               and "ROUH_OFFSITE_PASSPHRASE='given at the restore'" in lines and "ROUH_PORT=1" not in lines,
               f"the settings were not merged into the new machine's as they should be: {lines}")
        # This stack stops, so the second can have its ports; its code and libraries are copied into
        # the second's volumes, as run.sh made them, since a code install would ask rouh.land.
        subprocess.run([*s.compose, "stop"], capture_output=True, timeout=600)
        try:
            for vol in ("code", "extra"):
                subprocess.run(["docker", "volume", "create", "--label", f"com.docker.compose.project={SECOND}",
                                "--label", f"com.docker.compose.volume={vol}", f"{SECOND}_{vol}"], check=True,
                               capture_output=True, timeout=60)
                subprocess.run(["docker", "run", "--rm", "--network", "none", "--user", "0:0",
                                "-v", f"{_project(s)}_{vol}:/from:ro", "-v", f"{SECOND}_{vol}:/to",
                                "--entrypoint", "sh", base, "-c", "cp -a /from/. /to/"], check=True, capture_output=True,
                               timeout=900)
            try:
                linux_stack.import_bundle(path, second, SECOND, base)
            except linux_stack.Stop as e:
                raise Failed(f"linux_stack.import_bundle: {e}") from None
            path.unlink()
            up = subprocess.run([*second, "up", "--detach"], capture_output=True, text=True, timeout=1800)
            expect(up.returncode == 0, f"the second stack did not start: {up.stderr[-500:]}")
            _wait_core(second)
            opened = _token(s, second)
            expect(opened == "same", f"the saved login does not open in the stack it was brought into ({opened})")
            got = _core(s, f"cat {FILE}; echo; stat -c '%a %u' /keys/encryption.key; sha256sum < /data/rouh/django-secret.key",
                        second).splitlines()
            expect(got[:1] == [TEXT], f"the file did not come with it: {got[:1]}")
            expect(got[1:2] == ["400 10001"], f"the encryption key is not as the core's start gives it: {got[1:2]}")
            expect(got[2:3] and got[2].split()[0] == django, "the Django key did not come with it")
            logs = subprocess.run([*second, "logs", "--no-color", "core"], capture_output=True, text=True, timeout=120).stdout
            (s.out / "import-stack.log").write_text(logs)
            expect("has no owner yet" not in logs, "the second stack asked for an owner: the database did not come with it")
            # Since 22 November 2026 a bare "/" always sends a signed-in person on to the Guide
            # (handholding.on_start), so the page is asked for with its chat named, which is only
            # answered to somebody signed in and sends anybody else to /login.
            # The worker's part, back where the second stack's worker looks, as rouh's; the cache left out.
            # The rest of the keys volume, where the key proxy and the core read it.
            got = _core(s, f"cat {GRANT}; echo; stat -c '%u %g' {GRANT}", second).splitlines()
            expect(got[:1] == [GRANT_TEXT] and got[1:2] and got[1].split()[0] == "10001",
                   f"the grant did not come back into the keys volume: {got[:2]}")
            # The run's unsaved work, under ~/unsaved-work, named by where it was.
            back = subprocess.run([*second, "exec", "-T", "--user", "10001", "worker", "bash", "-c",
                                   "cat /home/rouh/unsaved-work/runs--stack-test-unsaved/untracked/new.txt"],
                                  capture_output=True, text=True, timeout=120).stdout
            expect(back == UNSAVED_TEXT, f"a run's unsaved work did not come back under ~/unsaved-work: {back[:200]!r}")
            for where, text in WORKER_KEPT:
                back = subprocess.run([*second, "exec", "-T", "--user", "10001", "worker", "bash", "-c",
                                       f"cat {shlex.quote(where)} 2>/dev/null && echo && stat -c '%u' {shlex.quote(where)}"],
                                      capture_output=True, text=True, timeout=120).stdout.splitlines()
                if "/cache/" in where:
                    expect(not back, f"a cache came with the copy: {where}")
                else:
                    expect(back[:2] == [text, "10001"], f"{where} did not come back as rouh's: {back[:2]}")
            # The dropped file, where the core and the worker both find it (/run/one/files).
            got = _core(s, f"cat {DROPPED}; echo; stat -c '%u' {DROPPED}", second).splitlines()
            expect(got[:2] == [DROPPED_TEXT, "10001"], f"the file dropped into a chat did not come back: {got[:2]}")
            code, _, headers = s.get("/?chat=conversation", follow=False)
            expect(code == 200, f"the signed-in cookie from the first stack is refused: {code} "
                                f"{headers.get('Location') or headers.get('location') or ''}")
        finally:
            subprocess.run([*second, "down", "-v", "--remove-orphans"], capture_output=True, timeout=600)


@check("jobs.watched")
def jobs_watched(s: Stack) -> None:
    """Each scheduled job checked against what it left behind (rouh/job_watch.py), and the nightly Synapse
    run's figures told to nobody but its own run (rouh/synapse/lab/night.py)."""
    got = json.loads(_core(s, "python manage.py job_watch --json"))
    expect(isinstance(got.get("jobs"), list) and got.get("human"), f"job_watch --json: {str(got)[:400]}")
    ids = {j.get("job") for j in got["jobs"]}
    expect("backup.nightly" in ids, f"the nightly copy is not among the checked jobs: {sorted(ids)}")
    said = s.manage("import asyncio\nfrom rouh.synapse.lab import night\n"
                    "print(asyncio.run(night.act('nobody', 'read', {}))['text'])")
    expect("not a run of the nightly memory test" in said, f"a run that is not the Synapse night's own is told its figures: {said[-300:]}")
    health = s.manage("import json\nfrom rouh import tools\nprint(json.dumps(tools.server_health().get('scheduled_jobs')))")
    expect('"human"' in health, f"server_health has no scheduled_jobs section: {health[-300:]}")


#: One failed test on main and the release it holds up, played through Rouh's own watch with GitHub, the
#: job's start and the notices stood in for: nothing is started and nobody is told anything here.
_REPAIR = """
import asyncio, json, os, tempfile, types
from rouh import base_patches, code_release, notices, owner, self_repair as sr
now = 1800000000.0
runs, started, told, ended, held = [], [], [], {}, {"since": now, "waiting": 1, "said": "", "release": "r"}
released = {"commit": "r", "at": now - 90000}
def ran(n, how, at):
    runs.insert(0, {"id": str(n), "file": "main-tests.yml", "name": "Tests on main", "status": "completed",
                    "conclusion": how, "commit": f"c{n}", "at": at, "done_at": at + 900, "url": ""})
async def start(**k):
    started.append(k)
    return {"id": f"run{len(started)}"}
async def notify(**k):
    told.append(k["title"])
path = tempfile.mkdtemp() + "/repair.json"
sr._path, sr.on, sr.hooks.start, notices.notify = (lambda: path), (lambda: True), start, notify
sr.read_runs = lambda: list(runs)
sr.read_failure = lambda i: {"checks": {"gene.example": "it broke"}, "steps": [], "money": False}
sr._someone_on, sr._run_now, sr.look_base, sr.look_jobs = (lambda p: ""), (lambda i: ended.get(i, ("running", 0, "", 0))), (lambda: []), (lambda: [])
code_release._state, code_release.held_back = (lambda: {"released": released}), (lambda now=None, most=None: held)
owner.say = lambda text, who=None: text
who = types.SimpleNamespace(user_id="1", org_id="o")
async def main():
    ran(1, "success", now - 9000); ran(2, "failure", now - 1500)
    await sr.tick(who, now)
    once = len(started)
    ran(3, "failure", now - 100)
    await asyncio.gather(*(sr.tick(who, now + 1200) for _ in range(4)))
    ran(4, "failure", now + 1300)
    await sr.tick(who, now + 3000)
    during = [len(started), list(told)]
    ended["run1"] = ("done", now + 3600, "repaired", 0)
    ran(5, "success", now + 3700)
    held.clear(); released.update(commit="n", at=now + 5000)
    for later in (5400, 6600, 7800):
        await sr.tick(who, now + later)
    print("REPAIR " + json.dumps({"once": once, "during": during, "end": [len(started), told], "preset": started[0]["preset"]}))
asyncio.run(main())
"""


#: Two other Rouhs whose update failed at the same change, as rouh.land would answer, through Rouh's own watch:
#: the answer, the job's start and the notices are stood in for. One sends words where a word of the list belongs.
_FLEET = """
import asyncio, json, os, tempfile, time, types
from rouh import fleet_updates as fu, notices, owner, self_repair as sr
now = 1800000000.0
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
said, started, told, ended = {}, [], [], {}
def rouh(i, name, version, stuck, update, at):
    said[i] = {"id": i, "name": name, "version": version, "stuck": stuck, "update": update, "said_at": iso(at), "seen_at": iso(at)}
async def start(**k):
    started.append(k)
    return {"id": f"run{len(started)}"}
async def notify(**k):
    told.append(k["title"])
path = tempfile.mkdtemp() + "/repair.json"
sr._path, sr.on, sr.hooks.start, notices.notify = (lambda: path), (lambda: True), start, notify
sr.look_github, sr.look_base, sr.look_jobs = (lambda state, now: []), (lambda: []), (lambda: [])
sr._someone_on, sr._run_now, owner.say = (lambda p: ""), (lambda i: ended.get(i, ("running", 0, "", 0))), (lambda text, who=None: text)
fu.ask = lambda watching: {"rouhs": list(said.values()), "releases": [{"number": "1.0.0", "at": iso(now - 90000)}, {"number": "1.1.0", "at": iso(now - 900)}]}
fu._ours = lambda c: "a published change" if c == "a" * 40 else ""
who = types.SimpleNamespace(user_id="1", org_id="o")
fit = {"tried": "1.1.0", "change": "a" * 40, "why": "fit"}
async def main():
    rouh("anna01", "Anna", "1.0.0", False, None, now)
    await sr.tick(who, now)
    calm = len(started) + len(told)
    rouh("anna01", "Anna", "1.0.0", True, {**fit, "error": "SECRET-WORDS"}, now)
    rouh("boris1", "Boris", "1.0.0", True, {**fit, "why": "SECRET-WORDS"}, now)
    for later in (700, 1400, 2100):
        await sr.tick(who, now + later)
    during = [len(started), list(told)]
    ended["run1"] = ("done", now + 2200, "repaired", 0)
    for i, name in (("anna01", "Anna"), ("boris1", "Boris")):
        rouh(i, name, "1.1.0", False, None, now + 2300)
    for later in (2800, 3500):
        await sr.tick(who, now + later)
    brief = started[0]["brief"]
    print("FLEET " + json.dumps({"calm": calm, "during": during, "end": [len(started), told], "clean": not any(
        w in brief for w in ("Anna", "Boris", "SECRET")) and "a" * 40 in brief}))
asyncio.run(main())
"""


@check("jobs.others")
def jobs_others(s: Stack) -> None:
    """An update that fails on other people's Rouhs starts one repair job, whose brief names nobody and carries no
    words from outside, and the owner is told when it starts and when they run the new version (rouh/fleet_updates.py)."""
    out = s.manage(_FLEET)
    lines = [x for x in out.splitlines() if x.startswith("FLEET ")]
    expect(lines, f"the failed updates were not played through: {out[-400:]}")
    got = json.loads(lines[-1][6:])
    expect(got["calm"] == 0, f"a Rouh that had only not updated yet raised something: {got}")
    expect(got["during"][0] == 1 and len(got["during"][1]) == 1, f"not one job and one notice for two Rouhs: {got}")
    expect(got["clean"], "the job's brief carries a Rouh's name or words from outside")
    expect(got["end"][0] == 1 and len(got["end"][1]) == 2 and got["end"][1][1].startswith("Repaired"), f"it did not end as repaired, told once: {got}")


@check("jobs.repaired")
def jobs_repaired(s: Stack) -> None:
    """A failing test on main starts one repair job by itself, however many notice it, and the owner is told
    when it starts and when a new version is out (rouh/self_repair.py)."""
    out = s.manage(_REPAIR)
    lines = [x for x in out.splitlines() if x.startswith("REPAIR ")]
    expect(lines, f"the repair was not played through: {out[-400:]}")
    got = json.loads(lines[-1][7:])
    expect(got["once"] == 0, "a test that failed only once started a repair")
    expect(got["during"][0] == 1 and len(got["during"][1]) == 1, f"not one repair and one notice while main kept failing: {got}")
    expect(got["end"][0] == 1 and len(got["end"][1]) == 2 and got["end"][1][1].startswith("Repaired"), f"it did not end as repaired, told once: {got}")
    expect(got["preset"] == "improve_myself", f"the repair is not an ordinary job on Rouh's code: {got['preset']}")
    health = s.manage("import json\nfrom rouh import tools\nprint(json.dumps(tools.server_health().get('repairs')))")
    expect('"on": false' in health, f"a Rouh that makes no releases repairs shared code by itself: {health[-300:]}")
