from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from full_openie import AuthorizedFullClient, frozen, historical, inspect


class FullOpenIETest(unittest.TestCase):
    def test_exact_request_cache_and_no_old_total_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []

            def fake(payload):
                calls.append(payload)
                return {"model": "gpt-4o-mini", "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                        "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]}

            client = AuthorizedFullClient(Path(tmp), {"max_attempts_per_key": 2,
                "HTTP_cap": 0, "token_cap": 0}, transport=fake)
            a = [{"role": "user", "content": "one"}]
            b = [{"role": "user", "content": "two"}]
            self.assertFalse(client.infer(a)[2])
            self.assertTrue(client.infer(a)[2])
            self.assertFalse(client.infer(b)[2])
            self.assertEqual(len(calls), 2)
            self.assertEqual(client.summary()["attempts_by_state"], {"DONE": 2})

    def test_full_audit_and_historical_subset(self):
        run = Path(__file__).resolve().parents[2] / "runs/20261120_105508_hipporag2_full_dataset_generalization"
        if not (run / "eligibility_v2/corpus_manifest.json").exists():
            self.skipTest("Full offline audit not present")
        for dataset in ("2wiki", "musique"):
            manifest, passages = frozen(run, dataset)
            old, receipt = historical(run, dataset, passages)
            self.assertEqual(len(passages), manifest["corpus_documents"])
            self.assertEqual(len(old), receipt["same_corpus_passages"])
            self.assertTrue(set(old).issubset(passages))
            _m, _r, reused, todo, complete, failed = inspect(run, dataset)
            self.assertEqual(len(reused) + len(todo) + complete + failed, len(passages))


if __name__ == "__main__":
    unittest.main()
