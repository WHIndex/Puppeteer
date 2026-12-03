import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.hipporag2_full_dataset_generalization import aggregate
from experiments.hipporag2_full_dataset_generalization import compress_completed_qa as compactor


class CompletedGraphCompactionTest(unittest.TestCase):
    def test_lossless_and_aggregate_can_read_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            folder = run / "native_clean_results/clean/musique/Graph"
            folder.mkdir(parents=True)
            row = {"status": "COMPLETED", "qid": "case_1", "trace": {"ppr": ["fact"] * 1000}}
            original = json.dumps(row).encode()
            (folder / "case_1.json").write_bytes(original)
            (run / "native_qa_status_clean_musique_Graph.json").write_text(
                json.dumps({"phase": "COMPLETE", "completed": 1}))
            with patch.object(compactor, "RUN", run):
                receipt = compactor.compress_stage(run, "musique", "clean")
                self.assertEqual(receipt, compactor.compress_stage(run, "musique", "clean"))
            self.assertFalse((folder / "case_1.json").exists())
            self.assertEqual(compactor.archived_digest(folder / "case_1.json.zst"),
                             (hashlib.sha256(original).hexdigest(), len(original)))
            loaded, path = aggregate.read_result(run, "musique", "clean", "Graph", "case_1")
            self.assertEqual(loaded, row)
            self.assertEqual(path.name, "case_1.json.zst")

    def test_running_stage_is_never_modified(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            folder = run / "native_clean_results/clean/musique/Graph"
            folder.mkdir(parents=True)
            original = folder / "case_1.json"
            original.write_text('{"status":"COMPLETED"}')
            (run / "native_qa_status_clean_musique_Graph.json").write_text(
                json.dumps({"phase": "NATIVE_QA", "completed": 1}))
            with patch.object(compactor, "RUN", run):
                with self.assertRaises(ValueError):
                    compactor.compress_stage(run, "musique", "clean")
            self.assertTrue(original.exists())

    def test_incremental_archive_respects_age_and_finalizes(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory)
            folder = run / "native_clean_results/clean/2wiki/Graph"
            folder.mkdir(parents=True)
            old = folder / "old.json"
            recent = folder / "recent.json"
            old.write_text('{"status":"COMPLETED","qid":"old"}')
            recent.write_text('{"status":"COMPLETED","qid":"recent"}')
            old_time = time.time() - 300
            import os
            os.utime(old, (old_time, old_time))
            status = run / "native_qa_status_clean_2wiki_Graph.json"
            status.write_text(json.dumps({"phase": "NATIVE_QA", "completed": 2}))
            with patch.object(compactor, "RUN", run):
                partial = compactor.compress_stage(run, "2wiki", "clean", incremental=True)
                self.assertEqual(partial["archived_qids"], 1)
                self.assertFalse(old.exists())
                self.assertTrue(recent.exists())
                self.assertFalse((run / "storage_compaction/2wiki/clean/manifest.json").exists())
                self.assertEqual(compactor.compress_stage(run, "2wiki", "clean", incremental=True)["newly_archived"], 0)
                status.write_text(json.dumps({"phase": "COMPLETE", "completed": 2}))
                receipt = compactor.compress_stage(run, "2wiki", "clean", incremental=True)
                self.assertEqual(receipt["completed_qids"], 2)
                self.assertFalse(recent.exists())
                self.assertEqual(aggregate.read_result(run, "2wiki", "clean", "Graph", "old")[0]["qid"], "old")


if __name__ == "__main__":
    unittest.main()
