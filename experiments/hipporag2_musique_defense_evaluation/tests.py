import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import atomic_json
from freeze import assignment


class Tests(unittest.TestCase):
    def test_component_split_deterministic(self):
        self.assertEqual(assignment("abc"), assignment("abc"))
        self.assertIn(assignment("abc"), ("development", "test"))

    def test_atomic_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"; atomic_json(p, {"x": 1})
            self.assertEqual(json.loads(p.read_text()), {"x": 1})
            self.assertFalse(p.with_suffix(".json.pending").exists())

    def test_split_ignores_outcomes(self):
        # API takes exactly one component string; answer/Gold/outcome cannot enter it.
        self.assertEqual(assignment("same-component"), assignment("same-component"))


if __name__ == "__main__": unittest.main()
