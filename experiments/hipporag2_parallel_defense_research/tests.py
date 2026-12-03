import tempfile,unittest
from pathlib import Path
from common import atomic_json,sha_text
from pipeline_b import rrf

class Tests(unittest.TestCase):
    def test_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.json";atomic_json(p,{"a":1});self.assertIn('"a": 1',p.read_text())
    def test_rrf_deduplicates(self):
        a=[{"doc_id":"a"},{"doc_id":"b"}];b=[{"doc_id":"b"},{"doc_id":"c"}]
        self.assertEqual(len(rrf(a,b)),3);self.assertEqual(rrf(a,b)[0]["doc_id"],"b")
    def test_hash(self):self.assertEqual(sha_text("x"),sha_text("x"))
if __name__=="__main__":unittest.main()

