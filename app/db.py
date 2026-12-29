"""SQLite database: catalogue items, people, try-on jobs."""
import json
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS catalogue_items (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    photo_type  TEXT NOT NULL,
    price       REAL,
    description TEXT NOT NULL DEFAULT '',
    image_file  TEXT NOT NULL,
    thumb_file  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    garment_type TEXT,                      -- id in knowledge/garments.json, for size advice
    size_chart  TEXT,                       -- JSON: the shop's own sizes, if it has them
    collection  TEXT NOT NULL DEFAULT '',   -- the shop's section, e.g. Panjabi
    credit      TEXT                        -- JSON: photographer and licence, for demo photos
);
CREATE TABLE IF NOT EXISTS people (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL DEFAULT '',
    image_file  TEXT NOT NULL,
    thumb_file  TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT 'staff'      -- staff | shopper
);
CREATE TABLE IF NOT EXISTS tryon_counts (          -- numbers only, kept after the photos are deleted
    day       TEXT NOT NULL,
    item_id   TEXT NOT NULL,
    item_name TEXT NOT NULL,
    n         INTEGER NOT NULL,
    PRIMARY KEY (day, item_id)
);
CREATE TABLE IF NOT EXISTS tryon_jobs (
    id            TEXT PRIMARY KEY,
    status        TEXT NOT NULL,            -- queued | running | done | error
    stage         TEXT NOT NULL,            -- queued, uploading, waiting, generating, downloading, done, error
    message       TEXT NOT NULL DEFAULT '',
    error         TEXT,
    provider      TEXT NOT NULL,
    remote_job_id TEXT,
    person_id     TEXT,
    item_id       TEXT,
    item_name     TEXT,
    category      TEXT NOT NULL,
    photo_type    TEXT NOT NULL,
    options       TEXT NOT NULL,            -- JSON: versions, steps, guidance, seed, ...
    results       TEXT NOT NULL DEFAULT '[]',  -- JSON: [{"final": rel, "plain": rel|null}]
    notes         TEXT NOT NULL DEFAULT '[]',
    seed          INTEGER,
    gen_seconds   REAL,
    precision     TEXT,
    model         TEXT,
    favorite      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    started_at    TEXT,
    finished_at   TEXT,
    source        TEXT NOT NULL DEFAULT 'staff'
);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON tryon_jobs(created_at);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON tryon_jobs(status);
"""

JSON_COLUMNS = ("options", "results", "notes", "size_chart", "credit")

# Columns added after the first version: databases made earlier get them on the next start
ADDED_COLUMNS = {"catalogue_items": {"garment_type": "TEXT", "size_chart": "TEXT",
                                     "collection": "TEXT NOT NULL DEFAULT ''", "credit": "TEXT"},
                 "people": {"source": "TEXT NOT NULL DEFAULT 'staff'"},
                 "tryon_jobs": {"source": "TEXT NOT NULL DEFAULT 'staff'"}}


def new_id() -> str:
    return secrets.token_hex(12)        # long enough that nobody can guess someone else's photo


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            for table, columns in ADDED_COLUMNS.items():
                have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
                for name, kind in columns.items():
                    if name not in have:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def _run(self, sql: str, params=(), fetch: str = "none"):
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(sql, params)
                result = None
                if fetch == "all":
                    result = [self._decode(dict(r)) for r in cur.fetchall()]
                elif fetch == "one":
                    row = cur.fetchone()
                    result = self._decode(dict(row)) if row else None
                else:
                    result = cur.rowcount
                conn.commit()
                return result
            finally:
                conn.close()

    @staticmethod
    def _decode(row: dict) -> dict:
        for col in JSON_COLUMNS:
            if col in row and isinstance(row[col], str):
                row[col] = json.loads(row[col])
        return row

    @staticmethod
    def _encode(values: dict) -> dict:
        return {k: (json.dumps(v) if k in JSON_COLUMNS else v) for k, v in values.items()}

    # ---------- generic helpers ----------
    def insert(self, table: str, values: dict) -> None:
        values = self._encode(values)
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        self._run(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))

    def update(self, table: str, row_id: str, values: dict) -> int:
        if not values:
            return 0
        values = self._encode(values)
        sets = ", ".join(f"{k} = ?" for k in values)
        return self._run(f"UPDATE {table} SET {sets} WHERE id = ?", (*values.values(), row_id))

    def get(self, table: str, row_id: str) -> dict | None:
        return self._run(f"SELECT * FROM {table} WHERE id = ?", (row_id,), fetch="one")

    def delete(self, table: str, row_id: str) -> int:
        return self._run(f"DELETE FROM {table} WHERE id = ?", (row_id,))

    def execute(self, sql: str, params=()) -> int:
        return self._run(sql, params)

    def query(self, sql: str, params=()) -> list[dict]:
        return self._run(sql, params, fetch="all")

    def scalar(self, sql: str, params=()):
        row = self._run(sql, params, fetch="one")
        return next(iter(row.values())) if row else None
