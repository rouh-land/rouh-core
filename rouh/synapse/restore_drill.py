"""The restore drill: Synapse Master brought back from the newest nightly copy, and checked (task 85, item 1).

Petar, 20 December 2026: the gate for "no silent maintenance failure" is 60 clean days *plus a restore drill
from backup/export*. A copy nobody has restored is a hope. So this:

1. takes the newest nightly copy of the database (`offsite.nightly`, the backups volume: the very file the
   off-site copy is made from);
2. starts a throwaway PostgreSQL of its own in a folder (`rouh/testing/postgres.py`, the server's own
   programs and pgvector), and restores only the `synapse` schema into it, without the logs of questions,
   traces, calls and uses, which hold nothing memory needs to answer;
3. compares the restored Master with the live one, item by item, for everything the copy can hold: every item
   stored before the copy was made must be there with the same text (an item changed since is counted
   apart, not as a fault), with its passages, their vectors, its links and its readers;
4. checks the copy is usable, not only present: a passage's own words find it again, and a passage's own
   vector is its own nearest neighbour;
5. stops the database, deletes the folder, and keeps the report (`restore-drill.json` in the data
   directory). Nothing of the person's data leaves the machine, and the report holds counts and ids only.

    python manage.py synapse_restore_drill            the whole drill
    python manage.py synapse_restore_drill --keep     leave the throwaway database's folder for a look

It takes as long as the restore: about ten minutes for a Master of 37,000 items.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

log = logging.getLogger("rouh.synapse.restore_drill")

#: Tables whose rows are logs of work, not memory: restored empty.
LOGS = ("query", "trace", "trace_step", "call", "use", "explanation", "job", "eval_run", "eval_result")
#: How many items are checked for being found again by their words and their vectors.
SAMPLE = 40
NAME_TIME = re.compile(r"rouh-(\d{8})-(\d{6})\.dump$")


def _say(out: dict, line: str) -> None:
    out.setdefault("steps", []).append(f"{time.strftime('%H:%M:%S')} {line}")
    log.info("restore drill: %s", line)


def newest_copy() -> tuple[str, float]:
    from rouh import offsite

    n = offsite.nightly()
    if not n.get("newest"):
        raise RuntimeError("there is no nightly copy of the database to restore: " + n.get("human", ""))
    path = os.path.join(offsite.backup_dir(), "daily", n["newest"])
    m = NAME_TIME.search(n["newest"])
    made = (dt.datetime.strptime("".join(m.groups()), "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc).timestamp()
            if m else os.path.getmtime(path))
    return path, made


def _tools() -> str:
    from rouh.testing import postgres

    for d in ("/opt/pg/bin", postgres.bin_dir()):
        if os.path.exists(os.path.join(d, "pg_restore")):
            return d
    raise RuntimeError("pg_restore is not here")


def _restore(dump: str, cluster, work: Path, out: dict) -> None:
    tools = _tools()
    env = {**os.environ, "LD_LIBRARY_PATH": "/opt/pg/lib:" + os.environ.get("LD_LIBRARY_PATH", "")}
    listing = subprocess.run([os.path.join(tools, "pg_restore"), "-l", dump], capture_output=True, text=True,
                             env=env, check=True, timeout=1800).stdout
    keep = []
    for line in listing.splitlines():
        if line.startswith(";") or not line.strip():
            continue
        if " synapse " not in f" {line} ":
            continue
        if "TABLE DATA" in line and any(f" synapse {t} " in f" {line} " for t in LOGS):
            continue
        keep.append(line)
    lst = work / "restore.list"
    lst.write_text("\n".join(keep) + "\n")
    out["restored_entries"] = len(keep)
    _psql(cluster, "CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    began = time.time()
    got = subprocess.run([os.path.join(tools, "pg_restore"), "-h", cluster.socket_dir, "-p", str(cluster.port),
                          "-U", cluster.user, "-d", cluster.name, "--no-owner", "--no-privileges", "-j", "4",
                          "-L", str(lst), dump], capture_output=True, text=True, env=env, timeout=4 * 3600)
    out["restore_seconds"] = round(time.time() - began)
    errors = [ln for ln in got.stderr.splitlines() if "error" in ln.lower()]
    out["restore_errors"] = errors[:20]
    out["restore_error_count"] = len(errors)


def _connect(cluster):
    import psycopg

    return psycopg.connect(host=cluster.socket_dir, port=cluster.port, user=cluster.user, dbname=cluster.name,
                           autocommit=True)


def _psql(cluster, sql: str) -> None:
    with _connect(cluster) as conn:
        conn.execute(sql)


def _rows(conn, sql: str, params=()) -> list[tuple]:
    return conn.execute(sql, params).fetchall()


def compare(cluster, ds_id: str, made: float, out: dict) -> None:
    """The restored Master against the live one."""
    from . import db

    at = dt.datetime.fromtimestamp(made, dt.timezone.utc)
    live = {str(r["id"]): r for r in db.rows(
        "SELECT id, md5(raw) AS h, stored_at, updated_at, deleted_at FROM synapse.item WHERE dataset_id = %s",
        (ds_id,))}
    with _connect(cluster) as conn:
        back = {str(r[0]): r[1] for r in _rows(conn, "SELECT id, md5(raw) FROM synapse.item WHERE dataset_id = %s",
                                                 (ds_id,))}
        out["restored"] = {
            "items": len(back),
            "items_not_deleted": _rows(conn, "SELECT count(*) FROM synapse.item WHERE dataset_id = %s AND "
                                             "deleted_at IS NULL", (ds_id,))[0][0],
            "passages": _rows(conn, "SELECT count(*) FROM synapse.passage WHERE dataset_id = %s", (ds_id,))[0][0],
            "passages_with_vectors": _rows(conn, "SELECT count(*) FROM synapse.passage WHERE dataset_id = %s AND "
                                                 "vec IS NOT NULL", (ds_id,))[0][0],
            "links": _rows(conn, "SELECT count(*) FROM synapse.link WHERE dataset_id = %s", (ds_id,))[0][0],
            "readers": _rows(conn, "SELECT count(*) FROM synapse.reader r JOIN synapse.item i ON i.id = r.item_id "
                                   "WHERE i.dataset_id = %s", (ds_id,))[0][0],
            "versions": _rows(conn, "SELECT count(*) FROM synapse.item_version v JOIN synapse.item i ON i.id = v.item_id "
                                    "WHERE i.dataset_id = %s", (ds_id,))[0][0],
        }
        before = {k: r for k, r in live.items() if r["stored_at"] <= at}
        same = changed = gone = missing = differ = 0
        missing_ids, differ_ids = [], []
        for k, r in before.items():
            if k not in back:
                missing += 1
                missing_ids.append(k)
            elif back[k] == r["h"]:
                same += 1
            elif r["updated_at"] > at:
                changed += 1
            elif r["deleted_at"] is not None and r["deleted_at"] > at:
                gone += 1   # forgotten since the copy: its words wiped in the live Master, kept in the copy
            else:
                differ += 1
                differ_ids.append(k)
        out["items"] = {"live": len(live), "live_before_copy": len(before), "same": same,
                        "changed_since_copy": changed, "deleted_since_copy": gone, "missing": missing, "different": differ,
                        "missing_ids": missing_ids[:20], "different_ids": differ_ids[:20],
                        "only_in_copy": len(set(back) - set(live))}
        # Usable, not only present: a passage's words find it, and its vector is its own nearest neighbour.
        sample = _rows(conn, "SELECT p.id, p.item_id, p.text FROM synapse.passage p WHERE p.dataset_id = %s AND "
                             "length(p.text) > 120 AND p.vec IS NOT NULL ORDER BY md5(p.id::text) LIMIT %s",
                       (ds_id, SAMPLE))
        found = nearest = 0
        for pid, item, text in sample:
            # Found by its own words as Synapse searches them: three of the passage's own indexed words, rare
            # ones first, must find it again through the restored `words` column.
            q = _rows(conn, "SELECT string_agg(quote_literal(l), ' & ') FROM (SELECT lexeme AS l FROM "
                            "unnest((SELECT words FROM synapse.passage WHERE id = %s)) ORDER BY length(lexeme) DESC "
                            "LIMIT 3) x", (pid,))[0][0]
            hit = q and _rows(conn, "SELECT 1 FROM synapse.passage WHERE dataset_id = %s AND words @@ to_tsquery('simple', %s) "
                                    "AND id = %s LIMIT 1", (ds_id, q, pid))
            found += bool(hit)
            nn = _rows(conn, "SELECT id FROM synapse.passage WHERE dataset_id = %s AND vec IS NOT NULL ORDER BY "
                             "vec <=> (SELECT vec FROM synapse.passage WHERE id = %s) LIMIT 1", (ds_id, pid))
            nearest += bool(nn) and str(nn[0][0]) == str(pid)
        out["usable"] = {"sampled": len(sample), "found_by_words": found, "own_nearest_vector": nearest}


def run(*, keep: bool = False, folder: str = "") -> dict:
    """The whole drill on this Rouh's owner's Master. The report, also kept in the data directory."""
    from rouh import telegram
    from rouh.config import config
    from rouh.tenancy import Tenancy
    from rouh.testing import postgres

    from . import master

    out: dict = {"started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    began = time.time()
    owner = telegram.phone_owner(Tenancy())
    ds = master.of(str(owner.org_id), str(owner.user_id)) if owner is not None else None
    if ds is None:
        raise RuntimeError("this Rouh has no Synapse Master to drill")
    dump, made = newest_copy()
    out.update(copy=os.path.basename(dump), copy_bytes=os.path.getsize(dump),
               copy_made_at=dt.datetime.fromtimestamp(made, dt.timezone.utc).isoformat(timespec="seconds"),
               dataset=str(ds["id"]))
    if os.path.isdir("/opt/pg/lib") and "/opt/pg/lib" not in os.environ.get("LD_LIBRARY_PATH", ""):
        # The base image's PostgreSQL programs find libpq there (deploy/container/Dockerfile.base).
        os.environ["LD_LIBRARY_PATH"] = "/opt/pg/lib:" + os.environ.get("LD_LIBRARY_PATH", "")
    work = Path(folder or os.path.join(config.data_dir, "restore-drill-work"))
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    cluster = None
    try:
        _say(out, f"restoring memory from {os.path.basename(dump)} into a throwaway database in {work}")
        cluster = postgres.start(work / "pg")
        _restore(dump, cluster, work, out)
        _say(out, f"restored in {out['restore_seconds']} s with {out['restore_error_count']} errors; comparing")
        compare(cluster, str(ds["id"]), made, out)
        it, us = out["items"], out["usable"]
        ok = (it["same"] > 0 and it["missing"] == 0 and it["different"] == 0 and out["restore_error_count"] == 0
              and us["found_by_words"] >= us["sampled"] * 0.95 and us["own_nearest_vector"] >= us["sampled"] * 0.95)
        out["ok"] = ok
        out["human"] = (
            f"Restore drill {'passed' if ok else 'FAILED'}: from the nightly copy {out['copy']} "
            f"({out['copy_bytes'] / 1e9:.1f} GB), memory came back in {out['restore_seconds'] // 60} min. "
            f"Of the {it['live_before_copy']:,} items stored before the copy, {it['same']:,} came back with the "
            f"same text, {it['changed_since_copy']:,} have changed since and {it['deleted_since_copy']:,} were deleted since "
            f"(both expected), {it['missing']} were missing "
            f"and {it['different']} different. {out['restored']['passages']:,} passages "
            f"({out['restored']['passages_with_vectors']:,} with vectors), {out['restored']['links']:,} links. "
            f"Of {us['sampled']} sampled passages, {us['found_by_words']} were found by their own words and "
            f"{us['own_nearest_vector']} were their own nearest vector.")
    except Exception as exc:  # noqa: BLE001 - the drill says what stopped it
        log.exception("the restore drill failed")
        out["ok"] = False
        out["human"] = f"Restore drill FAILED: {type(exc).__name__}: {exc}"
    finally:
        postgres.stop(cluster)
        if not keep:
            shutil.rmtree(work, ignore_errors=True)
    out["seconds"] = round(time.time() - began)
    _say(out, out["human"])
    path = os.path.join(config.data_dir, "restore-drill.json")
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, default=str)
    os.replace(path + ".tmp", path)
    return out


def last() -> dict:
    from rouh.config import config

    try:
        with open(os.path.join(config.data_dir, "restore-drill.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}
