"""Durable history storage for open_window_detection (FR-5).

SQLite database owned by the integration, separate from the HA
recorder, at a user-selectable path. Nothing is ever deleted by
default (retention 0 = keep forever); the schema is versioned and
migrations are additive so restarts, reloads and upgrades never lose
data (FR-5 AC5.3). Framework-free: standard library only (NFR-1).
"""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from functools import wraps
from pathlib import Path
from typing import Optional

from .models import Sample

SCHEMA_VERSION = 2

_SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS samples (
    ts INTEGER PRIMARY KEY,
    indoor REAL NOT NULL,
    outdoor REAL NOT NULL,
    humidity REAL,
    trm REAL NOT NULL,
    tcomf REAL NOT NULL,
    p_algo REAL NOT NULL,
    algo_open INTEGER,
    p_ml REAL,
    ml_open INTEGER,
    ref_open INTEGER
);
"""

_SCHEMA_V2 = _SCHEMA_V1 + """
CREATE TABLE IF NOT EXISTS models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created TEXT NOT NULL,
    features TEXT NOT NULL,
    weights TEXT NOT NULL,
    train_rows INTEGER NOT NULL,
    metrics TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 0
);
"""


def open_database(path: Path) -> sqlite3.Connection:
    """Open (or create) the history database with WAL journaling.

    check_same_thread=False is required because the store is created
    on an executor thread and then shared with other executor threads
    and the event loop (issue #16); every HistoryStore method
    serializes access through the store lock, so the connection is
    never used by two threads at once.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _locked(method):
    """Serialize a HistoryStore method (reentrant: the store lock
    is an RLock, so locked methods may call each other from the same
    thread, and the lock is never held across an await or an
    executor job)."""
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class HistoryStore:
    """Append-oriented store: samples, models, running-mean state."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self.conn = open_database(self.path)
        self._migrate()

    # -- schema ----------------------------------------------------

    @_locked
    def _migrate(self) -> None:
        version = self._read_version()
        if version < 1:
            self.conn.executescript(_SCHEMA_V1)
            version = 1
        if version < SCHEMA_VERSION:
            self.conn.executescript(_SCHEMA_V2)
            version = SCHEMA_VERSION
        self.set_meta("schema_version", str(version))
        self.conn.commit()

    @_locked
    def _read_version(self) -> int:
        try:
            row = self.conn.execute(
                "SELECT value FROM meta WHERE key='schema_version'"
            ).fetchone()
        except sqlite3.OperationalError:
            return 0
        return int(row["value"]) if row else 0

    # -- meta / running mean ---------------------------------------

    @_locked
    def set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value))
        self.conn.commit()

    @_locked
    def get_meta(self, key: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    @_locked
    def set_json(self, key: str, value: dict) -> None:
        self.set_meta(key, json.dumps(value))

    @_locked
    def get_json(self, key: str) -> Optional[dict]:
        raw = self.get_meta(key)
        return json.loads(raw) if raw else None

    # -- samples ---------------------------------------------------

    @_locked
    def add_sample(self, sample: Sample) -> None:
        """Insert one sample; the unique ts replaces, never duplicates
        (FR-5 AC5.5)."""
        self.conn.execute(
            "INSERT INTO samples(ts, indoor, outdoor, humidity, trm,"
            " tcomf, p_algo, algo_open, p_ml, ml_open, ref_open)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(ts) DO UPDATE SET"
            " indoor=excluded.indoor, outdoor=excluded.outdoor,"
            " humidity=excluded.humidity, trm=excluded.trm,"
            " tcomf=excluded.tcomf, p_algo=excluded.p_algo,"
            " algo_open=excluded.algo_open, p_ml=excluded.p_ml,"
            " ml_open=excluded.ml_open, ref_open=excluded.ref_open",
            (sample.ts, sample.indoor, sample.outdoor, sample.humidity,
             sample.trm, sample.tcomf, sample.p_algo,
             _as_int(sample.algo_open), sample.p_ml,
             _as_int(sample.ml_open), _as_int(sample.ref_open)))
        self.conn.commit()

    @_locked
    def samples(self, since: Optional[int] = None) -> list:
        """All samples (optionally from ``since`` on), ts ascending."""
        query = "SELECT * FROM samples"
        params: tuple = ()
        if since is not None:
            query += " WHERE ts >= ?"
            params = (since,)
        query += " ORDER BY ts"
        return [_row_to_sample(r) for r in
                self.conn.execute(query, params)]

    @_locked
    def last_sample(self) -> Optional[Sample]:
        row = self.conn.execute(
            "SELECT * FROM samples ORDER BY ts DESC LIMIT 1").fetchone()
        return _row_to_sample(row) if row else None

    @_locked
    def sample_count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS n FROM samples"
                                ).fetchone()
        return int(row["n"])

    # -- retention (only with an explicit positive retention) -------

    @_locked
    def prune(self, retention_days: int, now: int) -> int:
        """Delete samples strictly older than ``retention_days``.

        Returns the number of deleted samples. With retention 0
        nothing is ever deleted (FR-5 AC5.2); the running-mean state
        and models are never pruned.
        """
        if retention_days <= 0:
            return 0
        cutoff = int(now) - int(retention_days) * 86400
        cur = self.conn.execute(
            "DELETE FROM samples WHERE ts < ?", (cutoff,))
        self.conn.commit()
        return cur.rowcount

    # -- models ----------------------------------------------------

    @_locked
    def save_model(self, features: list, weights: dict, train_rows: int,
                   metrics: dict, created: str) -> None:
        """Store a model snapshot and make it the active one."""
        self.conn.execute("UPDATE models SET is_active=0 WHERE is_active=1")
        self.conn.execute(
            "INSERT INTO models(created, features, weights, train_rows,"
            " metrics, is_active) VALUES(?,?,?,?,?,1)",
            (created, json.dumps(features), json.dumps(weights),
             int(train_rows), json.dumps(metrics)))
        self.conn.commit()

    @_locked
    def active_model(self) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM models WHERE is_active=1"
            " ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "created": row["created"],
            "features": json.loads(row["features"]),
            "weights": json.loads(row["weights"]),
            "train_rows": row["train_rows"],
            "metrics": json.loads(row["metrics"]),
        }

    @_locked
    def model_count(self) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS n FROM models").fetchone()
        return int(row["n"])

    # -- export / delete -------------------------------------------

    @_locked
    def export_csv(self, target: Path) -> int:
        """Write the full sample history to ``target`` (FR-5 AC5.4).

        Returns the number of exported rows.
        """
        target.parent.mkdir(parents=True, exist_ok=True)
        columns = ("ts", "indoor", "outdoor", "humidity", "trm",
                   "tcomf", "p_algo", "algo_open", "p_ml", "ml_open",
                   "ref_open")
        count = 0
        with open(target, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            for sample in self.samples():
                writer.writerow([
                    sample.ts, sample.indoor, sample.outdoor,
                    sample.humidity, sample.trm, sample.tcomf,
                    sample.p_algo, _as_int(sample.algo_open),
                    sample.p_ml, _as_int(sample.ml_open),
                    _as_int(sample.ref_open)])
                count += 1
        return count

    @_locked
    def delete_all_data(self) -> int:
        """Explicit deletion (delete_data service): samples and models.

        Returns the number of deleted samples.
        """
        samples = self.sample_count()
        self.conn.execute("DELETE FROM samples")
        self.conn.execute("DELETE FROM models")
        self.conn.commit()
        return samples

    @_locked
    def close(self) -> None:
        self.conn.close()


def _as_int(value: Optional[bool]) -> Optional[int]:
    if value is None:
        return None
    return int(value)


def _row_to_sample(row: sqlite3.Row) -> Sample:
    return Sample(
        ts=int(row["ts"]),
        indoor=float(row["indoor"]),
        outdoor=float(row["outdoor"]),
        trm=float(row["trm"]),
        tcomf=float(row["tcomf"]),
        p_algo=float(row["p_algo"]),
        algo_open=_opt_bool(row["algo_open"]),
        humidity=_opt_float(row["humidity"]),
        p_ml=_opt_float(row["p_ml"]),
        ml_open=_opt_bool(row["ml_open"]),
        ref_open=_opt_bool(row["ref_open"]),
    )


def _opt_bool(value) -> Optional[bool]:
    return None if value is None else bool(value)


def _opt_float(value) -> Optional[float]:
    return None if value is None else float(value)
