"""The checks on what would leave for the Gene Pool: what they look for (a secret, which blocks a gene
in every mode; an address, a number, a path, a person's name, an outside account or money, which ask
for a person's look), what they find in a body (`checks`), and which genes may go at all (`eligible`).
"""
from __future__ import annotations

import json
import re

from .genepool_wire import _cut

#: What a sub-gene must ask about before it is sent: an outside account it adds, or money.
MONEY = re.compile(r"\b(pay|paid|payment|charge|card|stripe|money|invoice|price|buy|sell|donat\w*)\b|[€$£]", re.I)

#: What the checks find. A secret blocks a node in every mode; the rest ask for a person's look, so
#: auto never sends them by itself.
SECRETS = (
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("an API key", re.compile(r"\b(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}"
                              r"|gh[pousr]_[A-Za-z0-9]{30,}|xox[abprs]-[A-Za-z0-9-]{10,}|glpat-[A-Za-z0-9_-]{20,}"
                              r"|sk_live_[A-Za-z0-9]{16,}|rk_live_[A-Za-z0-9]{16,}|whsec_[A-Za-z0-9]{16,})")),
    ("a password or token written out", re.compile(
        r"(?i)\b(?:password|passwd|secret|api[_ -]?key|access[_ -]?token|bearer)\b\s*[:=]\s*[\"']?[^\s\"',;]{8,}")),
    ("a web address with a password in it", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@")),
)
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<![\w.])\+?\d[\d ()-]{7,}\d(?![\w.])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}\b")
PATH = re.compile(r"(?:/home/|/Users/|/srv/|/var/www/|/root/|/etc/|[A-Z]:\\Users\\)[^\s\"']*")
IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
#: Addresses anybody may write: the documentation domains and the Pool's own.
OPEN_DOMAINS = re.compile(r"(?i)(?:^|\.)(?:example(?:\.com|\.org|\.net)?|test|invalid|localhost)$")


def _texts(b: dict):
    yield "name", b.get("name") or ""
    yield "sentence", b.get("sentence") or ""
    yield "contract", json.dumps(b.get("contract") or {}, ensure_ascii=False)
    yield "brief", b.get("brief") or ""


def _mask(found: str) -> str:
    found = found.strip()
    return found if len(found) <= 6 else found[:3] + "…" + found[-2:]


def checks(b: dict, n, parent, names_re=None) -> list[dict]:
    """What a person should see before this body leaves: {"level": "block"|"look", "what", "where",
    "found"}. A secret is shown masked, never whole."""
    out = []
    seen = set()

    def add(level, what, where, found, mask=False):
        k = (what, where, found)
        if k in seen:
            return
        seen.add(k)
        out.append({"level": level, "what": what, "where": where, "found": _mask(found) if mask else _cut(found, 80)})
    for where, text in _texts(b):
        for what, rx in SECRETS:
            for mm in rx.finditer(text):
                add("block", f"It holds {what}.", where, mm.group(0), mask=True)
        for mm in EMAIL.finditer(text):
            if not OPEN_DOMAINS.search(mm.group(0).split("@")[1]):
                add("look", "An email address.", where, mm.group(0))
        for mm in PHONE.finditer(text):
            if sum(ch.isdigit() for ch in mm.group(0)) >= 9:
                add("look", "A phone number, or a number like one.", where, mm.group(0))
        for mm in IBAN.finditer(text):
            add("look", "A bank account number.", where, mm.group(0), mask=True)
        for mm in PATH.finditer(text):
            add("look", "A path on this machine.", where, mm.group(0))
        for mm in IP.finditer(text):
            if not mm.group(0).startswith(("127.", "0.")):
                add("look", "A machine's address.", where, mm.group(0))
        if names_re is not None:
            for mm in names_re.finditer(text):
                add("look", "A person's or the company's name.", where, mm.group(0))
    if parent is not None:
        why = asks(n, parent)
        if why:
            add("look", "It " + why.removeprefix("it ") + ".", "contract", why.split(": ", 1)[-1])
    elif n.relation != "sub":
        accounts = (n.contract.get("touches") or {}).get("accounts") or []
        if accounts:
            add("look", "It uses an outside account: whoever installs it needs their own.", "contract", ", ".join(accounts[:4]))
    return out


def eligible(root) -> tuple[bool, str]:
    """Whether a family may go to the Pool at all, and why not in words."""
    from . import genelog

    can, why = genelog.shareable(root)
    if not can:
        return False, why
    if genelog.is_core(root.manifest or root.key):
        return False, "It is part of Rouh's core: every Rouh already has it."
    if _creator_only_gene(root.manifest or root.key):
        return False, "It works only on the Rouh that makes Rouh's releases, so no other Rouh could use it."
    return True, ""


#: Genes that work only on the Rouh that makes Rouh's releases, with no manifest flag of their own:
#: the hosted Rouhs on rouh.land (its calls take only a release maker's key, `tools.RELEASE_MAKER_ONLY`)
#: and the purple creator-only marks. Found in the Pool's catalogue on 15 December 2026 (185-09, reading
#: rouh.land): every Rouh was offered them.
CREATOR_ONLY_GENES = frozenset({"hosted-rouhs", "creator-marks"})


def _creator_only_gene(key) -> bool:
    """Whether a gene is only the Creator Rouh's: listed above, or `creator_only` in its manifest."""
    key = str(key or "")
    if key in CREATOR_ONLY_GENES:
        return True
    try:
        from . import genes

        return any(m.get("id") == key and m.get("creator_only") for m in genes.GENES)
    except Exception:  # noqa: BLE001 - not told: the other checks decide
        return False


def asks(node, parent) -> str:
    """What a sub-gene adds that the gene it grew from did not have: an outside account, or money.
    "" when nothing."""
    if node.relation != "sub":
        return ""
    have = set((parent.contract.get("touches") or {}).get("accounts") or [])
    new = [a for a in (node.contract.get("touches") or {}).get("accounts") or [] if a not in have]
    if new:
        return "it adds an outside account: " + ", ".join(new[:4])
    said = json.dumps(node.contract, ensure_ascii=False)
    if MONEY.search(said) and not MONEY.search(json.dumps(parent.contract, ensure_ascii=False)):
        return "it has to do with money"
    return ""
