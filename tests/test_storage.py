"""Tests for FR-5: durable separate storage."""

import csv
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from owd_core.models import Sample
from owd_core.storage import (
    SCHEMA_VERSION,
    HistoryStore,
)


def _sample(ts: int, indoor: float = 21.0, outdoor: float = 15.0,
            ref_open=None, p_ml=None, ml_open=None) -> Sample:
    return Sample(
        ts=ts, indoor=indoor, outdoor=outdoor, trm=15.0,
        tcomf=21.5, p_algo=0.4, algo_open=False, ref_open=ref_open,
        p_ml=p_ml, ml_open=ml_open)


class TestHistoryStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "history.db"
        self.store = HistoryStore(self.path)
        self.addCleanup(self.store.close)

    def test_roundtrip(self):
        # AC5.5/AC5.3: reopen restores everything.
        self.store.add_sample(_sample(1000, ref_open=True))
        self.store.add_sample(_sample(2000))
        self.store.close()
        reopened = HistoryStore(self.path)
        self.addCleanup(reopened.close)
        samples = reopened.samples()
        self.assertEqual([s.ts for s in samples], [1000, 2000])
        self.assertTrue(samples[0].ref_open)
        self.assertFalse(samples[0].algo_open)
        self.assertEqual(reopened.sample_count(), 2)

    def test_unique_ts_replaces(self):
        # AC5.5: the same ts replaces, never duplicates.
        self.store.add_sample(_sample(1000, indoor=20.0))
        self.store.add_sample(_sample(1000, indoor=22.0))
        self.assertEqual(self.store.sample_count(), 1)
        self.assertEqual(self.store.samples()[0].indoor, 22.0)

    def test_samples_since(self):
        self.store.add_sample(_sample(1000))
        self.store.add_sample(_sample(2000))
        self.store.add_sample(_sample(3000))
        self.assertEqual(
            [s.ts for s in self.store.samples(since=2000)],
            [2000, 3000])

    def test_last_sample(self):
        self.assertIsNone(self.store.last_sample())
        self.store.add_sample(_sample(1000))
        self.store.add_sample(_sample(2000))
        self.assertEqual(self.store.last_sample().ts, 2000)

    def test_retention_zero_never_deletes(self):
        # AC5.2: retention 0 keeps everything, whatever the age.
        self.store.add_sample(_sample(1000))
        deleted = self.store.prune(0, now=10_000_000)
        self.assertEqual(deleted, 0)
        self.assertEqual(self.store.sample_count(), 1)

    def test_retention_prunes_only_old_samples(self):
        self.store.add_sample(_sample(1000))
        self.store.add_sample(_sample(9000))
        # Retention 1 day: cutoff = now - 86400.
        deleted = self.store.prune(1, now=90_000)
        self.assertEqual(deleted, 1)
        remaining = [s.ts for s in self.store.samples()]
        self.assertEqual(remaining, [9000])

    def test_retention_never_touches_meta(self):
        self.store.set_json("running_mean", {"value": 12.0, "ts": 1})
        self.store.add_sample(_sample(1000))
        self.store.prune(1, now=10_000)
        self.assertEqual(self.store.get_json("running_mean"),
                         {"value": 12.0, "ts": 1})

    def test_wal_mode(self):
        mode = self.store.conn.execute(
            "PRAGMA journal_mode").fetchone()[0]
        self.assertEqual(mode.lower(), "wal")

    def test_migration_v1_to_v2_preserves_rows(self):
        # AC5.3: an existing v1 database upgrades without data loss.
        self.store.close()
        self.path.unlink()
        conn = sqlite3.connect(str(self.path))
        conn.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE samples (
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
                ref_open INTEGER);
            INSERT INTO meta VALUES('schema_version', '1');
            INSERT INTO samples VALUES(1000, 21.0, 15.0, 50.0,
                15.0, 21.5, 0.4, 0, NULL, NULL, 1);
        """)
        conn.commit()
        conn.close()
        upgraded = HistoryStore(self.path)
        self.addCleanup(upgraded.close)
        self.assertEqual(
            upgraded.get_meta("schema_version"),
            str(SCHEMA_VERSION))
        samples = upgraded.samples()
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0].ts, 1000)
        self.assertTrue(samples[0].ref_open)
        # The models table exists and is empty.
        self.assertEqual(upgraded.model_count(), 0)

    def test_model_save_and_load(self):
        weights = {"means": [0.0], "stds": [1.0], "weights": [2.0],
                   "bias": -1.0}
        self.store.save_model(["indoor"], weights, 300,
                              {"accuracy": 0.9}, "2026-12-09")
        active = self.store.active_model()
        self.assertEqual(active["features"], ["indoor"])
        self.assertEqual(active["weights"], weights)
        self.assertEqual(active["train_rows"], 300)
        self.assertEqual(active["metrics"], {"accuracy": 0.9})
        # A new model replaces the active one without deleting history.
        self.store.save_model(["indoor"], weights, 400, {},
                              "2026-12-10")
        self.assertEqual(self.store.model_count(), 2)
        self.assertEqual(self.store.active_model()["train_rows"], 400)

    def test_export_csv(self):
        # AC5.4: full history export.
        self.store.add_sample(_sample(1000, ref_open=True,
                                      p_ml=0.7, ml_open=True))
        self.store.add_sample(_sample(2000))
        target = Path(self.tmp.name) / "export.csv"
        rows = self.store.export_csv(target)
        self.assertEqual(rows, 2)
        with open(target, encoding="utf-8") as handle:
            written = list(csv.reader(handle))
        self.assertEqual(written[0][0], "ts")
        self.assertEqual(len(written), 3)
        self.assertEqual(written[1][1], "21.0")
        self.assertEqual(written[2][7], "0")  # algo_open of sample 2

    def test_delete_all_data(self):
        # AC5.4: explicit deletion only.
        self.store.add_sample(_sample(1000))
        self.store.save_model(["indoor"], {"means": [], "stds": [],
                                           "weights": [], "bias": 0.0},
                              10, {}, "2026-12-09")
        deleted = self.store.delete_all_data()
        self.assertEqual(deleted, 1)
        self.assertEqual(self.store.sample_count(), 0)
        self.assertEqual(self.store.model_count(), 0)

    def test_cross_thread_access(self):
        # Issue #16: the coordinator creates the store on an executor
        # thread and reuses it from other executor threads and from
        # the event loop. The store must serialize access itself
        # instead of raising sqlite3.ProgrammingError ("SQLite
        # objects created in a thread can only be used in that same
        # thread") on the first cross-thread call.
        self.store.set_json("running_mean", {"value": 20.0, "ts": 1000})
        seen = {}

        def worker():
            seen["mean"] = self.store.get_json("running_mean")
            self.store.add_sample(_sample(5000, indoor=23.0))
            seen["last"] = self.store.last_sample()
            seen["count"] = self.store.sample_count()

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(seen["mean"], {"value": 20.0, "ts": 1000})
        self.assertEqual(seen["last"].ts, 5000)
        self.assertEqual(seen["count"], 1)

    def test_concurrent_writes_from_many_threads(self):
        # Issue #16: serialized writes from several threads at once
        # never lose a sample and never corrupt the database.
        threads = []
        for worker in range(8):
            threads.append(threading.Thread(
                target=self._add_range, args=(worker * 100, 5)))
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)
        for thread in threads:
            self.assertFalse(thread.is_alive())
        self.assertEqual(self.store.sample_count(), 40)

    def _add_range(self, base: int, count: int) -> None:
        for offset in range(count):
            self.store.add_sample(_sample(base + offset))


if __name__ == "__main__":
    unittest.main()
