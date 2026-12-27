"""What Synapse's benchmark cannot see from its own code: the database's processes, and the machine.

`Meter` counts the CPU seconds and the memory of one phase, for the database and for this process;
`machine` says what the run was made on, and `disk` how big every Synapse table and index is.
`benchmark.py` beside this runs the whole of it.
"""
from __future__ import annotations

import os
import resource
import threading
import time
from contextlib import contextmanager


def _proc_cpu(pid: int) -> tuple[float, float]:
    """(own, reaped children's) CPU seconds of a process."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            parts = f.read().rsplit(")", 1)[1].split()
        tick = os.sysconf("SC_CLK_TCK")
        return (int(parts[11]) + int(parts[12])) / tick, (int(parts[13]) + int(parts[14])) / tick
    except (OSError, IndexError, ValueError):
        return 0.0, 0.0


def _status(pid: int, field: str) -> int:
    """A kB field of /proc/<pid>/status, 0 when the process is gone."""
    try:
        with open(f"/proc/{pid}/status") as f:
            for line in f:
                if line.startswith(field + ":"):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


def _children(ppid: int) -> list[int]:
    out = []
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as f:
                if int(f.read().rsplit(")", 1)[1].split()[1]) == ppid:
                    out.append(int(name))
        except (OSError, IndexError, ValueError):
            continue
    return out


def mem_available_kb() -> int:
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return 0


class Meter:
    """CPU, memory and the machine's free memory, over one phase.

    The database's CPU is every live process of the cluster plus what the postmaster has reaped
    (parallel workers that came and went). Its memory is the sum of each process's own pages
    (RssAnon), so shared buffers are counted once, in `shared_buffers`, not once per process.
    """

    def __init__(self, postmaster: int | None):
        self.pm = postmaster
        self.low_avail = mem_available_kb()
        self.pg_anon_peak = 0
        self._stop = threading.Event()

    def _pg(self) -> list[int]:
        return [self.pm] + _children(self.pm) if self.pm else []

    def cpu(self) -> dict:
        own = resource.getrusage(resource.RUSAGE_SELF)
        pg = 0.0
        for pid in self._pg():
            a, b = _proc_cpu(pid)
            pg += a + (b if pid == self.pm else 0.0)
        return {"pg": pg, "py": own.ru_utime + own.ru_stime}

    def _sample(self):
        while not self._stop.wait(0.5):
            self.low_avail = min(self.low_avail, mem_available_kb())
            self.pg_anon_peak = max(self.pg_anon_peak, sum(_status(p, "RssAnon") for p in self._pg()))

    @contextmanager
    def phase(self, into: dict, name: str, runs: int = 0):
        before, t = self.cpu(), time.time()
        self._stop.clear()
        sampler = threading.Thread(target=self._sample, daemon=True)
        sampler.start()
        try:
            yield
        finally:
            self._stop.set()
            sampler.join()
            after = self.cpu()
            wall = time.time() - t
            got = {"wall_s": round(wall, 2), "pg_cpu_s": round(after["pg"] - before["pg"], 2),
                   "py_cpu_s": round(after["py"] - before["py"], 2)}
            if runs:
                got["pg_cpu_ms_per_run"] = round((after["pg"] - before["pg"]) * 1000 / runs, 2)
                got["py_cpu_ms_per_run"] = round((after["py"] - before["py"]) * 1000 / runs, 2)
            into[name] = got

    def memory(self) -> dict:
        return {"pg_anon_peak_mb": round(self.pg_anon_peak / 1024, 1),
                "py_peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                "machine_lowest_available_mb": round(self.low_avail / 1024, 1)}


def machine(db) -> dict:
    """The machine and the database's settings, as this run found them."""
    import platform
    import socket

    total = 0
    try:
        with open("/proc/meminfo") as f:
            total = int(f.readline().split()[1])
    except OSError:
        pass
    cpu = ""
    try:
        with open("/proc/cpuinfo") as f:
            cpu = next((ln.split(":", 1)[1].strip() for ln in f if ln.startswith("model name")), "")
    except OSError:
        pass
    names = ("server_version", "shared_buffers", "work_mem", "effective_cache_size", "maintenance_work_mem",
             "max_parallel_workers_per_gather", "random_page_cost", "jit", "shared_preload_libraries")
    pg = {r["name"]: (r["setting"] + (r["unit"] or "")) for r in db.rows(
        "SELECT name, setting, unit FROM pg_settings WHERE name = ANY(%s)", (list(names),))}
    ext = {r["extname"]: r["extversion"] for r in db.rows("SELECT extname, extversion FROM pg_extension")}
    return {"host": socket.gethostname(), "cpus": os.cpu_count(), "cpu": cpu, "memory_gb": round(total / 1048576, 1),
            "kernel": platform.release(), "python": platform.python_version(), "postgres": pg, "extensions": ext}


def disk(db) -> dict:
    """Every Synapse table and its indexes, on disk."""
    tables = db.rows(
        "SELECT c.relname AS name, pg_table_size(c.oid) AS table_bytes, pg_indexes_size(c.oid) AS index_bytes "
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'synapse' "
        "AND c.relkind IN ('r', 'p') ORDER BY pg_total_relation_size(c.oid) DESC")
    indexes = db.rows(
        "SELECT c.relname AS name, t.relname AS on_table, pg_relation_size(c.oid) AS bytes FROM pg_index x "
        "JOIN pg_class c ON c.oid = x.indexrelid JOIN pg_class t ON t.oid = x.indrelid "
        "JOIN pg_namespace n ON n.oid = t.relnamespace WHERE n.nspname = 'synapse' "
        "AND pg_relation_size(c.oid) > 8 * 1024 * 1024 ORDER BY 3 DESC")
    mb = lambda b: round(int(b) / 1048576, 1)  # noqa: E731
    return {"database_mb": mb(db.value("SELECT pg_database_size(current_database())")),
            "tables": [{"name": t["name"], "table_mb": mb(t["table_bytes"]), "index_mb": mb(t["index_bytes"])}
                       for t in tables if int(t["table_bytes"]) + int(t["index_bytes"]) > 1048576],
            "indexes_over_8mb": [{"name": i["name"], "on": i["on_table"], "mb": mb(i["bytes"])} for i in indexes]}
