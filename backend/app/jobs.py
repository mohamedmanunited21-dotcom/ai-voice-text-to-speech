"""SQLite-backed job registry: survives API restarts, expires old jobs and their files."""
from contextlib import closing
from pathlib import Path
from threading import Lock
import shutil
import sqlite3
import time

ACTIVE = ("queued", "processing")


class JobStore:
    def __init__(self, root: Path, ttl_seconds: int = 24 * 3600):
        self.root = root
        self.db = root / "jobs.db"
        self.ttl = ttl_seconds
        self.lock = Lock()
        root.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS jobs (job_id TEXT PRIMARY KEY, status TEXT NOT NULL, error TEXT,"
                " duration_seconds REAL, segments INTEGER, created_at REAL NOT NULL, updated_at REAL NOT NULL)"
            )
        self.fail_unfinished()
        self.purge_expired()

    def _conn(self):
        # One short-lived connection per call keeps this safe across worker threads.
        return _Conn(self.db)

    def fail_unfinished(self) -> None:
        """Jobs left queued/processing by a previous process can never finish."""
        with self._conn() as c:
            c.execute(
                "UPDATE jobs SET status='failed', error=?, updated_at=? WHERE status IN ('queued','processing')",
                ("أُوقفت العملية بسبب إعادة تشغيل الخادم", time.time()),
            )

    def create_if_capacity(self, job_id: str, limit: int) -> bool:
        with self.lock, self._conn() as c:
            active = c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','processing')").fetchone()[0]
            if active >= limit:
                return False
            now = time.time()
            c.execute("INSERT INTO jobs (job_id, status, created_at, updated_at) VALUES (?, 'queued', ?, ?)", (job_id, now, now))
            return True

    def update(self, job_id: str, status: str, error: str | None = None, duration_seconds: float | None = None, segments: int | None = None) -> None:
        with self._conn() as c:
            c.execute(
                "UPDATE jobs SET status=?, error=?, duration_seconds=COALESCE(?, duration_seconds),"
                " segments=COALESCE(?, segments), updated_at=? WHERE job_id=?",
                (status, error, duration_seconds, segments, time.time(), job_id),
            )

    def get(self, job_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT status, error, duration_seconds, segments FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return None
        record = {"status": row[0]}
        if row[1]:
            record["error"] = row[1]
        if row[2] is not None:
            record["duration_seconds"] = row[2]
        if row[3] is not None:
            record["segments"] = row[3]
        return record

    def purge_expired(self) -> int:
        cutoff = time.time() - self.ttl
        with self._conn() as c:
            ids = [r[0] for r in c.execute("SELECT job_id FROM jobs WHERE status NOT IN ('queued','processing') AND updated_at < ?", (cutoff,))]
            c.executemany("DELETE FROM jobs WHERE job_id=?", [(i,) for i in ids])
        for job_id in ids:
            shutil.rmtree(self.root / job_id, ignore_errors=True)  # ids come from our own uuid4 inserts
        return len(ids)


class _Conn:
    """Context manager: commit on success, always close."""

    def __init__(self, path: Path):
        self.conn = sqlite3.connect(path, timeout=10)

    def __enter__(self) -> sqlite3.Connection:
        return self.conn

    def __exit__(self, exc_type, exc, tb) -> None:
        with closing(self.conn):
            if exc_type is None:
                self.conn.commit()
            else:
                self.conn.rollback()
