import json
import tempfile
import unittest
from pathlib import Path

from preextract_clean import sha, validated_checkpoint


class PreextractCheckpointTests(unittest.TestCase):
    def test_only_exact_passage_and_native_result_are_reused(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "chunk-example.json"
            path.write_text(json.dumps({"status": "COMPLETED", "idx": "chunk-example",
                                        "passage_sha256": sha("title\nbody"),
                                        "extracted_entities": ["title"], "extracted_triples": []}))
            self.assertTrue(validated_checkpoint(path, "chunk-example", sha("title\nbody")))
            with self.assertRaises(ValueError):
                validated_checkpoint(path, "chunk-example", sha("title\nchanged"))
            with self.assertRaises(ValueError):
                validated_checkpoint(path, "chunk-other", sha("title\nbody"))


if __name__ == "__main__":
    unittest.main()
