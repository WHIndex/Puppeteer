import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from experiments.hipporag2_full_dataset_generalization.full_openie import (
    AuthorizedFullClient,
)


class PersistentRecoveryTests(unittest.TestCase):
    def client(self, root):
        return AuthorizedFullClient(
            Path(root),
            {"max_attempts_per_key": 1000000},
            transport=lambda payload: None,
        )

    def test_stale_inflight_is_recovered_without_deleting_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = self.client(tmp)
            old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
            with c.db() as db:
                db.execute(
                    "INSERT INTO requests VALUES(?,?,?,?,?)",
                    ("k", "{}", "IN_FLIGHT", None, None),
                )
                db.execute(
                    "INSERT INTO attempts(key,state,at) VALUES(?,?,?)",
                    ("k", "IN_FLIGHT", old),
                )
            c._recover_stale_inflight()
            with c.db() as db:
                self.assertEqual(
                    db.execute("SELECT state FROM requests WHERE key='k'").fetchone()[0],
                    "UNKNOWN",
                )
                state, error = db.execute(
                    "SELECT state,error_type FROM attempts WHERE key='k'"
                ).fetchone()
                self.assertEqual(state, "UNKNOWN")
                self.assertEqual(error, "RecoveredStaleInFlightLease")

    def test_historical_400_gets_exactly_one_streaming_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = self.client(tmp)
            payload = {"model": "gpt-4o-mini", "messages": []}
            from budget_client import canonical

            with c.db() as db:
                db.execute(
                    "INSERT INTO requests VALUES(?,?,?,?,?)",
                    ("k", canonical(payload), "UNKNOWN", None, None),
                )
                db.execute(
                    "INSERT INTO attempts(key,state,http_status,at) VALUES(?,?,?,?)",
                    ("k", "UNKNOWN", 400, datetime.now(timezone.utc).isoformat()),
                )
            cached, attempt_id = c._cache_or_reserve("k", payload, 1)
            self.assertIsNone(cached)
            self.assertIsInstance(attempt_id, int)
            with c.db() as db:
                db.execute("UPDATE requests SET state='UNKNOWN' WHERE key='k'")
                db.execute(
                    "UPDATE attempts SET state='UNKNOWN',http_status=400 WHERE id=?",
                    (attempt_id,),
                )
            from budget_client import BudgetStop

            with self.assertRaises(BudgetStop):
                c._cache_or_reserve("k", payload, 1)


if __name__ == "__main__":
    unittest.main()
