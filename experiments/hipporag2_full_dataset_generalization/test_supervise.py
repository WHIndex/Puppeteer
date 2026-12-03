from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import supervise


class SupervisorTest(unittest.TestCase):
    def test_completed_stage_is_not_restarted(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            receipt = run / "status.json"
            receipt.write_text(json.dumps({"phase": "COMPLETE"}))
            with patch.object(supervise, "RUN", run), \
                 patch.object(supervise, "plan", return_value=[("unit", receipt, "COMPLETE", ["script"])]), \
                 patch.object(supervise, "active", side_effect=AssertionError("should not check completed unit")):
                state = supervise.supervise_once()
            self.assertEqual(state["status"], "MONITORING")
            self.assertEqual(state["services"], {})

    def test_safe_pause_blocks_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            (run / "STOP_REQUESTED").write_text("pause")
            with patch.object(supervise, "RUN", run), \
                 patch.object(supervise, "plan", side_effect=AssertionError("should not plan during pause")):
                state = supervise.supervise_once()
            self.assertEqual(state["status"], "SAFE_PAUSE_REQUESTED")


if __name__ == "__main__":
    unittest.main()
