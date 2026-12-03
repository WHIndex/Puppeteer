"""Offline checkpoint integrity test; no model, GPU, or API calls."""
from __future__ import annotations

import tempfile
import unittest
import sys
from pathlib import Path

import numpy as np

from preencode_passages_skip9 import atomic_save_store

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


class FakeEncoder:
    def batch_encode(self, texts):
        return np.asarray([[float(len(text)), float(sum(map(ord, text)))] for text in texts])


class PassageCheckpointTests(unittest.TestCase):
    def test_atomic_checkpoint_resumes_without_duplicate_or_lost_rows(self):
        from src.hipporag.embedding_store import EmbeddingStore

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "passages"
            first = EmbeddingStore(FakeEncoder(), str(directory), 2, "chunk")
            first._save_data = lambda: atomic_save_store(first)
            first.insert_strings(["a", "bb", "ccc"])
            self.assertEqual(len(first.get_all_ids()), 3)
            self.assertFalse(Path(first.filename + ".pending").exists())

            resumed = EmbeddingStore(FakeEncoder(), str(directory), 2, "chunk")
            resumed._save_data = lambda: atomic_save_store(resumed)
            resumed.insert_strings(["bb", "dddd"])
            self.assertEqual(len(resumed.get_all_ids()), 4)
            self.assertEqual(len(resumed.get_missing_string_hash_ids(["a", "bb", "ccc", "dddd"])), 0)


if __name__ == "__main__":
    unittest.main()
