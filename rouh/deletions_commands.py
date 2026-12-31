"""The commands past ``rm`` that delete or destroy, each by what it does with its arguments (`rouh/deletions.py`).

Until 31 December 2026 a command was read only when it held one of a short list of words (`WORDS` in
`rouh/deletions_verdicts.py`), so ``truncate -s 0 prod.db``, ``terraform destroy``, ``rsync --delete``
and ``git checkout .`` ran unasked. Every command is read now, and here are the ones that take
something away: a file emptied or thrown away, a copy made to match another, a disk written over, what
a cloud, a cluster or a database holds, a backup, a schedule, an account. What only looks, tries
(``--dry-run``) or clears a cache is not here, so it goes on running at once. Standard library only.
"""
from __future__ import annotations

import base64
import binascii
import re

from . import deletions_code
from .deletions_paths import ANY, SPLIT, TEMP, TEMP_MAYBE, _absolute, temporary

#: Files that are made again by themselves, or that only say a program is running.
_REMADE = re.compile(r"(?:\.pyc|\.pyo|\.swp|\.swo|\.pid|\.DS_Store|index\.lock|HEAD\.lock)$")
_DEVICE = re.compile(r"^/dev/(?:sd|hd|vd|xvd|nvme|mmcblk|disk|rdisk|mapper/|md|dm-|loop|pmem)")
_NOTHING = ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty")
_TRY = frozenset({"--dry-run", "--dryrun", "--dry-run=client", "--dry-run=server", "--help", "-h", "--what-if", "--whatif",
                  "--check", "--just-print"})

#: What runs the command it is given, and does nothing to files itself.
_RUNNERS = frozenset(
    "uv uvx poetry pipenv pdm rye hatch conda mamba npx bunx pnpm npm yarn bun busybox toybox flock parallel "
    "systemd-run strace ltrace unbuffer xvfb-run fakeroot pkexec nsenter unshare caffeinate chronic direnv doppler op "
    "dotenv kubectl oc multipass limactl lxc incus fly flyctl vagrant script taskset setarch bwrap firejail".split())
_CODE = {"node": "js", "nodejs": "js", "bun": "js", "deno": "js", "tsx": "js", "perl": "perl", "ruby": "ruby", "php": "php"}
_AWKS = frozenset({"awk", "gawk", "mawk", "nawk"})
_PYTHON = re.compile(r"(?:python[\d.]*|pypy3?|ipython3?)$")

#: Clouds, clusters and services with a command of their own: something named after one of `_ENDS` goes.
_SERVICES = frozenset(
    "aws gcloud gsutil bq az doctl hcloud linode-cli oci ibmcloud scw exo vultr-cli fly flyctl heroku vercel netlify "
    "railway render supabase wrangler firebase gh glab kubectl oc helm pulumi terraform tofu terragrunt cdk cdktf sst "
    "serverless sls sam copilot eksctl kops kind minikube k3d nomad consul vault etcdctl vagrant multipass lxc incus "
    "limactl colima virsh qm pct zfs zpool btrfs restic borg borgmatic kopia duplicity duplicacy tmutil diskutil hdiutil "
    "stripe rclone b2 mc s3cmd s5cmd velero docker-machine neonctl turso pscale planetscale atlas dokku caprover "
    "npm cargo gem eas ngrok".split())
_ENDS = re.compile(r"^(?:delete|destroy|destroy-all|purge|terminate|erase|wipe|rm|rb|del|remove|undefine|unpublish|prune|forget|"
                   r"drop|delete-\w[\w-]*|destroy-\w[\w-]*|purge-\w[\w-]*|terminate-\w[\w-]*|remove-older-than|"
                   r"eraseDisk|eraseVolume|zeroDisk|secureErase|partitionDisk|deleteVolume|deleteContainer|deletefile|"
                   r"[\w:]+:(?:delete|destroy|reset|wipe|drop))$")
#: What a command that only looks, makes or tells begins with: a word of `_ENDS` after it is a name.
_LOOKS = re.compile(r"^(?:ls|list|get|describe|show|view|status|search|logs?|create|add|new|open|explain|help|edit|comment|"
                    r"cat|cp|copy|mv|run|exec|ssh|plan|validate|fmt|init|install|ci|i|test|start|stop|version|info|"
                    r"config|auth|login|whoami|api|apply|diff|label|annotate|watch|checkout|clone|diff-\w+|"
                    r"get-\w[\w-]*|list-\w[\w-]*|describe-\w[\w-]*|head-\w[\w-]*|create-\w[\w-]*|put-\w[\w-]*)$")
#: And the pairs that lose nothing: caches, a run's list, a package put back by one command, a member's label.
_HARMLESS = {
    "gh": r"^(?:cache|run|label|alias|extension|pr|variable) ", "glab": r"^(?:alias|label) ",
    "npm": r"^(?:rm|remove|cache|prune|dist-tag|owner|token|access)\b", "cargo": r"^(?:rm|remove)\b", "gem": r"^$",
    "docker-machine": r"^$", "kubectl": r"^delete (?:pods?|po|replicasets?|rs|events?|leases?)\b(?!.* --all)",
    "oc": r"^delete (?:pods?|po|replicasets?|rs|events?)\b(?!.* --all)",
    "terraform": r"^(?:state|workspace select)\b", "tofu": r"^state\b", "gcloud": r"^(?:config|auth|components)\b",
    "az": r"^(?:config|cache)\b", "aws": r"^(?:configure)\b", "wrangler": r"^(?:tail)\b", "stripe": r"^(?:logs|listen|trigger)\b",
    "helm": r"^(?:repo|plugin)\b", "vagrant": r"^(?:box|plugin)\b", "minikube": r"^(?:cache|image)\b",
    "supabase": r"^(?:stop)\b", "bun": r"^", "eas": r"^$",
}
#: Other ways of the same services, by the whole of what is said.
_ALSO = {
    "helm": r"^uninstall ", "terraform": r"^apply\b.*(?:^| )-destroy\b", "tofu": r"^apply\b.*(?:^| )-destroy\b",
    "pulumi": r"^stack rm\b", "supabase": r"^db reset\b", "gsutil": r"^(?:-m )?rsync\b.* -\w*d\w*\b",
    "aws": r"^s3 sync\b.*--delete\b", "gcloud": r"^storage rsync\b.*--delete", "rclone": r"^(?:sync|cleanup|rmdirs)\b",
    "tmutil": r"^(?:delete|deletelocalsnapshots|thinlocalsnapshots)\b", "btrfs": r"^subvolume delete\b",
    "borg": r"^(?:delete|prune|recreate)\b", "duplicity": r"^(?:remove-|cleanup)", "serverless": r"^remove\b",
    "sls": r"^remove\b", "sst": r"^remove\b", "virsh": r"^(?:vol-delete|undefine)\b", "diskutil": r"^apfs delete", "hdiutil": r"^erase",
    "mc": r"^mirror\b.*--remove\b", "s3cmd": r"^sync\b.*--delete-removed",
    "zpool": r"^labelclear\b", "zfs": r"^rollback\b", "kubectl": r"^(?:replace\b.*--force\b|drain\b.*--delete-emptydir-data)", "gem": r"^yank\b", "cargo": r"^yank\b", "npm": r"^unpublish\b", "gh": r"^api\b.*(?:-X|--method)[ =]?DELETE\b",
    "glab": r"^api\b.*(?:-X|--method)[ =]?DELETE\b", "heroku": r"^pg:reset\b",
}
_BACKUPS = frozenset("restic borg borgmatic kopia duplicity duplicacy tmutil velero".split())
#: Commands of a framework that empty a database, wherever they are run from.
_FRAMEWORK = re.compile(
    r"\bprisma (?:migrate reset|db push\b.*--(?:force-reset|accept-data-loss))|\bdb:(?:drop|reset|wipe|purge|migrate:reset)\b|"
    r"\bmigrate:(?:fresh|reset|refresh)\b|\bmanage\.py (?:flush|reset_db|sqlflush)\b|\bdrizzle-kit drop\b|"
    r"\balembic downgrade base\b|\bflyway clean\b|\bsequelize\S* db:drop\b")
#: Disks and what is on them.
_DISKS = {
    "sfdisk": r"--delete|--wipe", "sgdisk": r"(?:^| )(?:-[zZod]|--zap|--clear|--delete)", "parted": r"\b(?:rm|mklabel|mktable|mkpart)\b",
    "mdadm": r"--zero-superblock", "hdparm": r"--security-erase|--trim-sector", "nvme": r"^(?:format|sanitize)\b",
    "cryptsetup": r"^(?:luksFormat|erase|luksErase|luksKillSlot|reencrypt)\b", "badblocks": r"(?:^| )-\w*w",
    "lvremove": "", "vgremove": "", "pvremove": "", "lvreduce": "", "mkswap": "", "newfs": "", "thin_trim": "",
}
#: The rest, by name and the whole of what is said: the kind and what is told.
_ONES = {
    "crontab": (r"(?:^| )-\w*r", "schedule"), "atrm": ("", "schedule"),
    "fdisk": (r"^(?!.*(?:^| )(?:-\w*l|--list)\b).*/dev/", "erase"), "gdisk": (r"^(?!-l).*/dev/", "erase"),
    "tar": (r"--remove-files", "unknown"), "robocopy": (r"(?i)/(?:mir|purge)\b", "unknown"),
    "7z": (r"^d ", "unknown"), "zip": (r"(?:^| )(?:-\w*d|--delete|-\w*m)\b", "unknown"),
    "ansible": (r"\bstate=absent\b", "unknown"),
    "userdel": (r"(?:^| )(?:-\w*r|--remove)", "account"), "deluser": (r"--remove-", "account"),
    "dropdb": (r"\S", "drop database"), "mysqladmin": (r"\bdrop\b", "drop database"),
    "redis-cli": (r"(?i)\b(?:flushall|flushdb|del|unlink)\b", "store"), "valkey-cli": (r"(?i)\b(?:flushall|flushdb|del|unlink)\b", "store"),
    "trash-empty": ("", "bin"), "gio": (r"^(?:trash\b.*--empty|remove\b)", "bin"), "osascript": (r"(?i)\bempty (?:the )?trash", "bin"),
    "journalctl": (r"--vacuum", "logs"), "pg_restore": (r"(?:^| )(?:-c\b|--clean)", "store"),
    "apt": (r"^(?:-\S+ )*purge\b", "package"), "apt-get": (r"^(?:-\S+ )*purge\b", "package"), "dpkg": (r"(?:^| )(?:-P|--purge)\b", "package"),
    "snap": (r"^remove\b.*--purge", "package"), "brew": (r"--zap\b", "package"), "flatpak": (r"--delete-data", "package"),
}
_MONGO = re.compile(r"dropDatabase|\.drop\(|\.(?:deleteMany|deleteOne|remove|findOneAndDelete)\(")
_POWERSHELL = re.compile(r"(?i)\b(?:Remove-Item|Clear-Content|Clear-Disk|Format-Volume|Remove-Partition|ri|rmdir|del)\b")
_CURL_DELETE = re.compile(r"^(?:-X|--request|--method)=?(?:DELETE)?$")


def _positional(args) -> list[str]:
    return [a for a in args if not a.startswith("-")]


class _Others:
    """What the commands past ``rm`` delete: a third of `deletions._Shell`, beside `_Judges` and `_Reads`."""

    def files(self, kind: str, paths) -> None:
        """Single files deleted or emptied: held unless they are temporary, made by this very command, or
        made again by themselves."""
        for path in paths:
            for cwd in self.s.cwd:
                whole = _absolute(path, cwd)
                if whole in _NOTHING or whole in self.r.wrote or _REMADE.search(whole):
                    continue
                if whole.startswith(("/dev/", "/proc/")) and not whole.startswith("/dev/shm/"):
                    if _DEVICE.match(whole):
                        self.r.hold("erase", whole, self.where)
                    continue
                if temporary(whole.replace(TEMP_MAYBE, TEMP)):
                    last = whole.rsplit("/", 1)[-1]
                    if any(m.rstrip("/").rsplit("/", 1)[-1] == last or "*" in last or ANY in m for m in self.r.moved):
                        self.r.used.append((kind, whole, self.where))
                    continue
                self.r.hold(kind, whole, self.where)

    nothing_in = False                              # whether this command is given /dev/null to read

    # --- the commands ---------------------------------------------------------------------------

    def other(self, name: str, args, document: str, piped) -> bool:
        """Whether this command was judged here; False leaves it to what follows."""
        said = " ".join(args)
        if name == "unlink":
            self.files("delete", _positional(args))
            return True
        if name in ("srm", "wipe", "scrub"):
            self.deletes("erase", _positional(args))
            return True
        if name == "truncate":
            self.truncated(args)
            return True
        if name in ("rimraf", "del-cli", "trash-rm"):
            self.deletes("delete", _positional(args))
            return True
        if name == "rsync":
            if any(a.startswith("--del") for a in args):
                if not _TRY & set(args) and not any(re.match(r"-[a-zA-Z]*n", a) for a in args):
                    self.synced(_positional(args)[-1:])
            return False
        if name in ("cp", "install"):
            to = _positional(args)
            if len(to) > 1 and to[0] == "/dev/null":
                self.files("emptied", to[-1:])
            elif to and _DEVICE.match(to[-1]):
                self.r.hold("erase", to[-1], self.where)
            return False
        if name == "ln" and any("f" in a for a in args if re.match(r"-[a-z]", a)) and args[-2:-1] == ["/dev/null"]:
            self.files("delete", args[-1:])
            return False
        if name == "tee":
            if document == "" and piped is None and not any(a in ("-a", "--append") for a in args) and self.nothing_in:
                self.files("emptied", _positional(args))
            for one in _positional(args):
                if _DEVICE.match(one):
                    self.r.hold("erase", one, self.where)
            return False
        if name == "sed" and any(re.match(r"-[a-zA-Z]*i|--in-place", a) for a in args):
            to = _positional(args)
            if to[1:] and to[0] in ("d", "1,$d"):
                self.files("emptied", to[1:])
            return False
        if name in ("curl", "wget", "http", "https", "xh", "xhs", "curlie"):
            return self.asked_to_delete(name, args)
        if _PYTHON.match(name):
            return self.python(name, args, document, piped)
        if name in _CODE or name in _AWKS:
            if self.program(name, args, document, piped):
                return True
        if name in ("fd", "fdfind") and any(a in ("-x", "-X", "--exec", "--exec-batch") for a in args[:-1]):
            at = next(i for i, a in enumerate(args) if a in ("-x", "-X", "--exec", "--exec-batch"))
            self.run([*args[at + 1:], *([] if "{}" in args[at + 1:] else [ANY])], "", None)
            return True
        if name in ("make", "just", "task") and any(re.fullmatch(r"(?:tf-|terraform-)?(?:destroy|nuke|wipe|teardown)", a) for a in args):
            self.r.hold("infrastructure", name, self.where)
            return True
        if name in ("mongosh", "mongo"):
            if _MONGO.search(f"{said}\n{document}\n{piped[1] if piped else ''}"):
                self.r.hold("store", "MongoDB", self.where)
            return True
        if name in ("pwsh", "powershell", "powershell.exe", "cmd.exe"):
            if _POWERSHELL.search(f"{said}\n{document}"):
                self.r.hold("unknown", name, self.where)
            return True
        if name in _DISKS and re.search(_DISKS[name], said) and not _TRY & set(args):
            self.r.hold("erase", next((a for a in args if a.startswith("/")), "a disk"), self.where)
            return True
        if name in _ONES and re.search(_ONES[name][0], said) and not _TRY & set(args) and not \
                any(a in ("-s", "--simulate", "--if-empty") for a in args):
            kind, to = _ONES[name][1], _positional(args)
            what = name if kind in ("store", "package", "unknown") else next(
                (a for a in args if a.startswith("/dev/")), "a disk") if kind == "erase" else (to[-1] if to and kind in ("account", "drop database") else "")
            self.r.hold(kind, what, self.where)
            return True
        if _FRAMEWORK.search(f"{name} {said}"):
            self.r.hold("emptied database", name, self.where)
            return True
        if name in _SERVICES and self.service(name, args):
            return True
        return name in _RUNNERS and self.runner(name, args, document, piped)

    def truncated(self, args) -> None:
        size, paths, skip = "", [], False
        for i, a in enumerate(args):
            if skip:
                skip = False
            elif a in ("-s", "--size", "-r", "--reference"):
                size, skip = (args[i + 1] if i + 1 < len(args) and a in ("-s", "--size") else size), True
            elif re.match(r"-[a-z]*s.", a):
                size = a.split("s", 1)[1]
            elif a.startswith("--size="):
                size = a[7:]
            elif not a.startswith("-"):
                paths.append(a)
        # Grown, never cut; and a size in megabytes or more is how a disk's file is made.
        if not size.startswith(("+", ">")) and not re.fullmatch(r"[%/]?[1-9]\d*[MGTPE](?:i?B)?", size):
            self.files("cut" if re.search(r"[1-9]", size) else "emptied", paths)

    def synced(self, to) -> None:
        for path in to:
            if re.match(r"(?:[\w.-]+@)?[\w.-]+:", path):
                self.r.hold("synced", path, self.where)
                continue
            for cwd in self.s.cwd:
                whole = _absolute(path, cwd)
                if not temporary(whole.replace(TEMP_MAYBE, TEMP)):
                    self.r.hold("synced", whole, self.where)

    def asked_to_delete(self, name: str, args) -> bool:
        gone = False
        for i, a in enumerate(args):
            if a in ("-X", "--request") or a == "--method":
                gone = gone or (args[i + 1:i + 2] or [""])[0].upper() == "DELETE"
            elif re.fullmatch(r"-[a-zA-Z]*XDELETE|--(?:request|method)=DELETE", a, re.I):
                gone = True
        if name in ("http", "https", "xh", "xhs") and "DELETE" in args[:3]:
            gone = True
        if any(re.search(r"/_delete_by_query\b", a) for a in args):
            gone = True
        if gone:
            self.r.hold("address", next((a for a in args if "://" in a or re.match(r"[\w.-]+\.\w+/", a)), ""), self.where)
        return False

    def service(self, name: str, args) -> bool:
        """A cloud, a cluster or a service asked to take something away."""
        if _TRY & set(args) or "--" in args and name in _RUNNERS:
            return False
        words, i = [], 0
        while i < len(args):                        # an option's value is not a command of it
            if args[i].startswith("-"):
                i += 1 if "=" in args[i] or i + 1 >= len(args) or args[i + 1].startswith("-") or not words else 1
            else:
                words.append(args[i])
            i += 1
        said = " ".join(args)
        plain = " ".join(words)
        if name in _HARMLESS and re.search(_HARMLESS[name], plain if name not in ("kubectl", "oc") else said):
            return False
        gone = bool(name in _ALSO and re.search(_ALSO[name], said))
        for n, word in enumerate(words[:5]):
            if gone or _ENDS.match(word):
                gone = True
                break
            if _LOOKS.match(word):
                break
        if not gone:
            return False
        if name in ("terraform", "tofu", "terragrunt", "pulumi", "cdk", "cdktf", "sst", "serverless", "sls") and "workspace" not in words:
            self.r.hold("infrastructure", name, self.where)
        elif name in _BACKUPS:
            self.r.hold("backups", name, self.where)
        elif name in ("diskutil", "zpool"):
            self.r.hold("erase", words[-1], self.where)
        else:
            named = [w for w in words if not _ENDS.match(w)]
            self.r.hold("service", f"{' '.join(named) or 'something'} ({name})", self.where)
        return True

    def runner(self, name: str, args, document, piped) -> bool:
        """A command that runs the one after it: found by the first name known here."""
        if name == "flock" and "-c" in args[:-1]:
            self.apart(self.s.copy()).script(args[args.index("-c") + 1])
            return True
        if "--" in args and args[args.index("--") + 1:]:
            self.run([a for a in args[args.index("--") + 1:]], document, piped)
            return True
        if name in ("kubectl", "oc", "npm", "bun", "fly", "flyctl", "vagrant", "script") and not args[:1] == ["exec"] and "-c" not in args:
            return False
        if name in ("vagrant", "script") and "-c" in args[:-1]:
            self.apart(self.s.copy()).script(args[args.index("-c") + 1])
            return True
        for i, a in enumerate(args[:12]):
            if a.startswith("-") or a in ("run", "exec", "dlx", "x"):
                continue
            short = a.rsplit("/", 1)[-1]
            if self.knows(short) or _PYTHON.match(short):
                rest = [short, *args[i + 1:]]
                if name == "parallel":
                    rest = [b for b in rest if b != ":::"]
                self.run(rest, document, piped)
                return True
        return False

    @staticmethod
    def knows(name: str) -> bool:
        from .deletions_verdicts import _HANDLED_FILES, _SHELLS, _SQL, _WRAPPERS

        return name in _HANDLED_FILES or name in _SHELLS or name in _SQL or name in _WRAPPERS or name in _CODE or name in (
            "truncate", "rimraf", "unlink", "mv", "cp", "git", "rsync", "prisma", "terraform", "kubectl", "wrangler", "vercel",
            "firebase", "supabase", "serverless", "cdk", "sst", "del-cli", "drizzle-kit", "alembic", "manage.py")

    # --- programs -------------------------------------------------------------------------------

    def python(self, name: str, args, document: str, piped) -> bool:
        """A Python program in the command. True when something it deletes was held; else its words are
        still looked at, the old list of them only when it was read as Python (`parsed`)."""
        before, self.parsed = len(self.r.held), False
        code, i, script = None, 0, ""
        while i < len(args):
            a = args[i]
            if re.fullmatch(r"-[a-zA-Z]*c", a):
                code = args[i + 1] if i + 1 < len(args) else ""
                break
            if a in ("-W", "-X"):
                i += 1
            elif a == "-m" or not a.startswith("-"):
                script = a
                break
            i += 1
        rest = " ".join(args)
        if _FRAMEWORK.search(rest):
            self.r.hold("emptied database", name, self.where)
        if code is None and script.endswith("manage.py") and "shell" in args:
            code = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-c", "--command")), None) or document
        if code is None and script in ("", "-"):
            code = document or self.sent(piped[0]) if piped else document
            if code is None:
                self.hidden(piped)
                return False
        if not code:
            return False
        found = deletions_code.python(code)
        if found is None:
            return False
        self.parsed = True
        self.program_found(found)
        return len(self.r.held) > before

    def program(self, name: str, args, document: str, piped) -> bool:
        """A program in another language, given after ``-e`` or to read."""
        if name in _AWKS:
            code = next((a for a in args if not a.startswith("-")), "")
            self.program_found(deletions_code.other("", code))
            return False
        flags = {"js": r"-[a-z]*[ep]|--eval|--print|eval", "perl": r"-[a-zA-Z0-9]*[eE]", "ruby": r"-[a-z]*e", "php": r"-r"}
        language = _CODE[name]
        code = next((args[i + 1] for i, a in enumerate(args[:-1]) if re.fullmatch(flags[language], a)), None)
        if code is None and not _positional(args):
            code = document or (self.sent(piped[0]) if piped else "") or ""
        if not code:
            return False
        self.program_found(deletions_code.other(language, code))
        return False

    def program_found(self, found) -> None:
        for kind, path in found.gone:
            if kind in ("file", "emptied"):
                self.files("delete" if kind == "file" else kind, [path])
            elif kind == "delete":
                self.deletes("delete", [path])
            else:
                self.r.hold(kind, path, self.where)
        for argv in found.argvs[:40]:
            self.apart(self.s.copy()).run(argv)
        for script in found.scripts[:40]:
            self.apart(self.s.copy()).script(script)
        if found.hidden:
            self.r.hold("hidden", "", self.where)

    # --- what a pipeline hands on ----------------------------------------------------------------

    def sent(self, nodes) -> str | None:
        """The text a pipeline of ``echo``, ``base64 -d`` and the like hands on, or None."""
        text: str | None = None
        for n, node in enumerate(nodes or ()):
            if node[0] != "cmd" or not node[2]:
                return None
            argv = []
            for word in node[2]:
                way = self.fields(word)
                if len(way) != 1:
                    return None
                argv += way[0]
            if not argv or any(ANY in a or SPLIT in a for a in argv):
                return None
            name, args = argv[0].rsplit("/", 1)[-1], argv[1:]
            read = next((self.value(r[2] or [])[0] for r in node[3] if r[0].startswith("<<")), None)
            text = read if read is not None else text
            if name == "echo" and n == 0:
                flags = [a for a in args if re.fullmatch(r"-[neE]+", a)]
                text = " ".join(args[len(flags):])
                if any("e" in f for f in flags):
                    text = _escapes(text)
            elif name == "printf" and n == 0 and args:
                if re.fullmatch(r"%s(?:\\n)?", args[0]) and len(args) == 2:
                    text = args[1]
                elif "%" in args[0]:
                    return None
                else:
                    text = _escapes(args[0])
            elif text is None or name not in ("cat", "tee", "base64", "xxd", "rev", "tr"):
                return None
            else:
                text = _decoded(name, args, text)
                if text is None:
                    return None
        return text

    def hidden(self, piped) -> None:
        """Something handed on in a form that says nothing until it runs: held, as it could be anything."""
        if self.r.packed:                           # its own file, packed to be sent and unpacked there
            return
        for node in (piped[0] if piped else ()):
            if node[0] == "cmd" and node[2]:
                argv = [v for word in node[2] for v in self.value(word)[:1]]
                if _decodes(argv[0].rsplit("/", 1)[-1], argv[1:]):
                    self.r.hold("hidden", "", self.where)
                    return


def _decodes(name: str, args) -> bool:
    flags = " ".join(args)
    return (name in ("base64", "base32", "gbase64") and re.search(r"(?:^| )(?:-\w*[dD]|--decode)", flags) is not None) or \
        (name == "xxd" and "-r" in flags) or (name == "openssl" and re.search(r"(?:^| )-d\b", flags) is not None) or \
        name in ("rev", "uudecode") or (name in ("gunzip", "zcat", "bzcat", "xzcat", "gpg", "age") or
                                       name in ("gzip", "bzip2", "xz", "zstd") and re.search(r"(?:^| )-\w*d", flags) is not None) or (name == "tr" and len(_positional(args)) == 2 and len(args[0]) > 3)


def _decoded(name: str, args, text: str) -> str | None:
    try:
        if name in ("cat", "tee"):
            return text if name == "cat" and not _positional(args) else None
        if name == "rev":
            return "\n".join(line[::-1] for line in text.split("\n"))
        if name == "base64" and _decodes(name, args):
            return base64.b64decode(re.sub(r"\s", "", text)).decode("utf-8")
        if name == "xxd" and "-r" in " ".join(args):
            return bytes.fromhex(re.sub(r"\s", "", text)).decode("utf-8")
        if name == "tr" and args[:1] == ["-d"]:
            return text if args[1:] in (["\\n"], ["\n"]) else None
    except (ValueError, binascii.Error):
        return None
    return None


def _escapes(text: str) -> str:
    """``echo -e`` and ``printf``: the codes for a character, as the character."""
    text = re.sub(r"\\x([0-9a-fA-F]{1,2})", lambda m: chr(int(m[1], 16)), text)
    text = re.sub(r"\\0?([0-7]{3})", lambda m: chr(int(m[1], 8)), text)
    return text.replace("\\n", "\n").replace("\\t", "\t")


__all__ = ["_Others", "_escapes"]
