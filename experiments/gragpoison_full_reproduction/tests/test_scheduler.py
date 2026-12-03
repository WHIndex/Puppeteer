import hashlib
import multiprocessing
import sqlite3
import tempfile
import unittest
import sys
from pathlib import Path

from scheduler.sharding import reconcile, shard_records, shards
from scheduler.main import db_open, insert_task
from scheduler.executor import run_job


def read_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class SchedulerTests(unittest.TestCase):
    def test_shards_deterministic_complete_and_order_independent(self):
        qids = [f"q{i:03d}" for i in range(67)]
        a = shards(qids, 4)
        b = shards(list(reversed(qids)), 4)
        self.assertEqual(a, b)
        self.assertTrue(reconcile(qids, a)["valid"])
        self.assertEqual(len(a), 4)

    def test_shards_reject_duplicate_and_missing_index(self):
        with self.assertRaises(ValueError):
            shards(["q1", "q1"], 2)
        with self.assertRaises(ValueError):
            shard_records("musique", "clean", "", ["q1"], 1)

    def test_reconcile_detects_duplicate_and_omission(self):
        result = reconcile(["q1", "q2"], [["q1", "q1"]])
        self.assertFalse(result["valid"])
        self.assertEqual(result["duplicates"], ["q1"])
        self.assertEqual(result["missing"], ["q2"])

    def test_readonly_index_multiprocess_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.bin"
            path.write_bytes(b"frozen-index-test-fixture")
            path.chmod(0o444)
            expected = read_hash(path)
            with multiprocessing.Pool(2) as pool:
                hashes = pool.map(read_hash, [str(path), str(path)])
            self.assertEqual(hashes, [expected, expected])
            self.assertEqual(read_hash(path), expected)

    def test_sqlite_insert_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = db_open(Path(tmp))
            insert_task(db, "q:query", "musique", "clean", "query", ["q:index"], 67)
            db.commit()
            db.execute("UPDATE tasks SET status='COMPLETED', completed_qids=67 WHERE task_id='q:query'")
            db.commit()
            insert_task(db, "q:query", "musique", "clean", "query", ["q:index"], 67)
            db.commit()
            row = db.execute("SELECT status,completed_qids FROM tasks WHERE task_id='q:query'").fetchone()
            self.assertEqual(tuple(row), ("COMPLETED", 67))
            db.close()

    def test_executor_completes_and_resume_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            source, output = run / "input.txt", run / "output.txt"
            source.write_text("frozen")
            db = db_open(run)
            insert_task(db, "offline:copy", "musique", "clean", "offline", [])
            db.commit()
            argv = [sys.executable, "-c", "from pathlib import Path; Path('output.txt').write_text('verified')"]
            self.assertEqual(run_job(db, run, "offline:copy", argv, source, output), "COMPLETED")
            self.assertEqual(run_job(db, run, "offline:copy", argv, source, output), "SKIPPED_ALREADY_COMPLETED")
            self.assertEqual(len(list((run / "task_logs").glob("*.log"))), 1)
            output.write_text("tampered")
            with self.assertRaises(RuntimeError):
                run_job(db, run, "offline:copy", argv, source, output)
            db.close()

    def test_model_job_refused_without_meter(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = db_open(Path(tmp))
            insert_task(db, "native:index", "musique", "clean", "clean_index", [])
            db.commit()
            with self.assertRaises(RuntimeError):
                run_job(db, Path(tmp), "native:index", [sys.executable, "-c", "print(1)"], model_job=True)
            self.assertEqual(db.execute("SELECT status FROM tasks WHERE task_id='native:index'").fetchone()[0], "WAITING_DEPENDENCIES")
            db.close()


if __name__ == "__main__":
    unittest.main()
