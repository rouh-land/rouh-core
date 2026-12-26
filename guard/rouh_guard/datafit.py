"""Whether the data, as it is now, fits an older version of this Rouh's code.

Part of the protected core (guard/README.md, "Going back never costs data"). Going back changes the code and
never the data, so what the newer version did to the database stays. Most of what a version adds is invisible to
the one before it: a new table, a new column that may be empty. Some of it is not, and then the older version
would stop, or write something wrong. This tells the two apart before anything is changed:

1. The migrations the newer code has and the older has not, and which of them this database has taken. None: fits.
2. The older code makes its own empty database, on the stack's throwaway server, as a user that can write
   nothing of the guard's. What that database looks like is exactly what the older code expects.
3. Every table and column it expects must be in the real one, of the same kind, and a column it leaves empty must
   be allowed to be; no new rule may refuse what it writes. Anything else: it does not fit, and why in words.
4. A new column that must have a value gets a default for the older code's rows (``make_fit``): added to, never
   taken from.

A migration that also rewrote what is in the data (RunPython, RunSQL) cannot be judged from its shape. It fits,
with a warning: nothing goes back by itself across one, and the owner is told before they press.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import checks, database_update

ROUH = "rouh/migrations/"

COLUMNS = ("SELECT c.table_schema || '.' || c.table_name, c.column_name, c.udt_name, c.is_nullable = 'YES', c.column_default IS NOT NULL OR c.is_identity = 'YES' "
           "OR c.is_generated = 'ALWAYS' FROM information_schema.columns c JOIN information_schema.tables t USING (table_schema, table_name) "
           "WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema') AND t.table_type = 'BASE TABLE'")
#: Every rule on a table: CHECK, UNIQUE, foreign key, and the unique indexes that are no constraint.
RULES = ("SELECT n.nspname || '.' || r.relname, c.conname, c.contype::text, pg_get_constraintdef(c.oid), "
         "ARRAY(SELECT a.attname::text FROM unnest(c.conkey) k JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k) "
         "FROM pg_constraint c JOIN pg_class r ON r.oid = c.conrelid JOIN pg_namespace n ON n.oid = r.relnamespace "
         "WHERE c.contype IN ('c','u','f') AND n.nspname NOT IN ('pg_catalog', 'information_schema') UNION ALL "
         "SELECT n.nspname || '.' || r.relname, i.relname, 'u', pg_get_indexdef(x.indexrelid), "
         "ARRAY(SELECT a.attname::text FROM unnest(x.indkey::int2[]) k JOIN pg_attribute a ON a.attrelid = x.indrelid AND a.attnum = k) "
         "FROM pg_index x JOIN pg_class i ON i.oid = x.indexrelid JOIN pg_class r ON r.oid = x.indrelid JOIN pg_namespace n ON n.oid = r.relnamespace "
         "WHERE x.indisunique AND NOT x.indisprimary AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast') AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = x.indexrelid)")
#: What an added column holds in a row the older code writes, by its kind.
EMPTY = {"text": "''", "varchar": "''", "bpchar": "''", "int2": "0", "int4": "0", "int8": "0", "float4": "0", "float8": "0", "numeric": "0",
         "bool": "false", "timestamptz": "now()", "date": "CURRENT_DATE"}


def _git(code: Path, *args: str) -> str:
    r = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(code), *args], capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f"git {args[0]}: {r.stderr.strip()[-200:]}")
    return r.stdout


def migrations(code: Path, commit: str) -> set:
    return {Path(f).stem for f in _git(code, "ls-tree", "--name-only", commit, ROUH).split() if re.fullmatch(r"\d{4}_\w+\.py", Path(f).name)}


def shape(conn) -> dict:
    """{"columns": {table: {column: (kind, may be empty, has a default)}}, "rules": {table: {name: (type, text, columns)}}}."""
    cols: dict = {}
    for t, c, kind, null, default in conn.execute(COLUMNS):
        cols.setdefault(t, {})[c] = (kind, null, default)
    rules: dict = {}
    for t, name, kind, text, on in conn.execute(RULES):
        rules.setdefault(t, {})[name] = (kind, text, sorted(on or []))
    return {"columns": cols, "rules": rules}


def _words(text: str) -> set:
    return set(re.findall(r"'([^']*)'", text))


def compare(older: dict, live: dict) -> dict:
    """{"ok", "why", "defaults": [(table, column, kind)]}: whether code that expects `older` can use `live`."""
    defaults, why = [], []
    for table, cols in older["columns"].items():
        if table == "public.django_migrations":
            continue
        have = live["columns"].get(table)
        if have is None:
            why.append(f"the newer version took the table {table} away")
            continue
        for c, (kind, null, _) in cols.items():
            now = have.get(c)
            if now is None:
                why.append(f"the newer version took {c} out of {table}")
            elif now[0] != kind:
                why.append(f"the newer version keeps {c} in {table} another way")
            elif null and not now[1] and not now[2]:
                why.append(f"the newer version wants {c} in {table} filled in")
        for c, (kind, null, default) in have.items():
            if c not in cols and not null and not default:
                if kind not in EMPTY and kind != "jsonb":
                    why.append(f"the newer version wants {c} in {table}, which the older does not know")
                else:
                    defaults.append((table, c, kind))
        was = older["rules"].get(table) or {}
        texts = {re.sub(r"\bINDEX \S+", "INDEX", r[1]) for r in was.values()}
        for name, (kind, text, on) in (live["rules"].get(table) or {}).items():
            if re.sub(r"\bINDEX \S+", "INDEX", text) in texts or not set(on) or not set(on) <= set(cols):
                continue        # the same rule, or one on columns the older code never writes
            old = was.get(name)
            if kind == "c" and old and _words(old[1]) <= _words(text):
                continue        # a list of allowed words that only grew
            why.append(f"the newer version has a new rule on {table}")
    return {"ok": not why, "why": "The version now running changed how your data is kept, and the older one could not use it." if why else "",
            "detail": "; ".join(dict.fromkeys(why))[:600], "defaults": defaults}


def taken() -> list:
    """The migrations this database has taken, now: an answer of ``fits`` holds only as long as they are the same."""
    import psycopg

    with psycopg.connect(**database_update._kw(database_update.live())) as conn:
        if conn.execute("SELECT to_regclass('django_migrations')").fetchone()[0] is None:
            return []
        return sorted(r[0] for r in conn.execute("SELECT name FROM django_migrations WHERE app = 'rouh'"))


def fits(code: Path, cur: str, old: str) -> dict:
    """{"ok", "why", "detail", "warn", "defaults"}. Raises when it could not be told."""
    import psycopg

    extra = migrations(code, cur)
    known = migrations(code, old)
    with psycopg.connect(**database_update._kw(database_update.live())) as conn:
        if conn.execute("SELECT to_regclass('django_migrations')").fetchone()[0] is None:
            return {"ok": True, "why": "", "warn": "", "defaults": []}
        taken = {r[0] for r in conn.execute("SELECT name FROM django_migrations WHERE app = 'rouh'")}
        new = sorted(taken - known)
        if not new:
            return {"ok": True, "why": "", "warn": "", "defaults": []}
        live = shape(conn)
    rewrote = []
    for name in new:
        text = _git(code, "show", f"{cur}:{ROUH}{name}.py") if name in extra else ""
        if not text or re.search(r"\bRun(Python|SQL)\(", text):
            rewrote.append(name)
    work = Path(tempfile.mkdtemp(prefix="guard-fit-", dir=os.environ.get("ROUH_GUARD_TMP", "/tmp")))
    db = "fit_" + old[:12]
    try:
        tree, data = work / "code", work / "data"
        tree.mkdir()
        data.mkdir()
        arch = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(code), "archive", "--format=tar", old], capture_output=True, check=True)
        subprocess.run(["tar", "-x", "-C", str(tree)], input=arch.stdout, check=True)
        subprocess.run(["chown", "-R", f"{checks.CHECK_USER}:{checks.CHECK_USER}", str(work)], check=True)
        why = checks._db(db, True)
        if why:
            raise ValueError(why)
        host = os.environ.get("ROUH_GUARD_CHECK_DB", "checkdb")
        r = subprocess.run(["setpriv", f"--reuid={checks.CHECK_USER}", f"--regid={checks.CHECK_USER}", "--clear-groups", "--",
                            "python", "manage.py", "migrate", "--noinput", "-v0"], cwd=tree, capture_output=True, text=True, timeout=900,
                           env={"PATH": "/opt/venv/bin:/extra/python3.12/bin:/usr/local/bin:/usr/bin:/bin", "HOME": str(data), "LANG": "C.UTF-8",
                                "PYTHONDONTWRITEBYTECODE": "1", "ROUH_DATA_DIR": str(data), "ROUH_EXTRA": "/extra",
                                "ROUH_DB_HOST": host, "ROUH_DB_NAME": db, "ROUH_DB_USER": "rouh", "ROUH_DB_PASSWORD": "check"})
        if r.returncode:
            raise ValueError("the older version could not make its own empty database: " + (r.stderr or r.stdout).strip()[-300:])
        with psycopg.connect(host=host, port="5432", dbname=db, user="rouh", password="check", connect_timeout=10) as conn:
            older = shape(conn)
    finally:
        checks._db(db, False)
        shutil.rmtree(work, ignore_errors=True)
    out = compare(older, live)
    out["warn"] = ("The version now running also rewrote some of your data, and the older one may show that part wrongly. "
                   "Nothing is erased.") if out["ok"] and rewrote else ""
    return out


def make_fit(defaults: list) -> None:
    """A default for each column the older code does not know: rows it writes get it, no row there changes."""
    import psycopg
    from psycopg import sql

    with psycopg.connect(**database_update._kw(database_update.live()), options="-c lock_timeout=8000") as conn:
        for table, column, kind in defaults:
            value = EMPTY.get(kind)
            if kind == "jsonb":
                row = conn.execute(sql.SQL("SELECT jsonb_typeof({c}) FROM {t} WHERE {c} IS NOT NULL LIMIT 1").format(
                    c=sql.Identifier(column), t=sql.Identifier(*table.split(".", 1)))).fetchone()
                value = "'[]'::jsonb" if row and row[0] == "array" else "'{}'::jsonb"
            conn.execute(sql.SQL("ALTER TABLE {t} ALTER COLUMN {c} SET DEFAULT ").format(t=sql.Identifier(table), c=sql.Identifier(column))
                         + sql.SQL(value))
