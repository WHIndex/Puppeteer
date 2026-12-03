import tempfile,unittest
from types import SimpleNamespace
import numpy as np
from common import *

class RetrievalOnlyTests(unittest.TestCase):
    def setUp(self):
        ns={'np':np};self.normalize=native_function(ROOT/'src/hipporag/utils/misc_utils.py','min_max_normalize',ns)
        self.rank=native_function(ROOT/'src/hipporag/HippoRAG.py','dense_passage_retrieval',ns)
    def test_native_dense_uses_only_passages_and_query(self):
        a=np.asarray([[1.,0.],[0.,1.],[.8,.6]],dtype=np.float32);q=np.asarray([1.,0.],dtype=np.float32)
        ids,scores=self.rank(SimpleNamespace(passage_embeddings=a,query_to_embedding={'passage':{'q':q}}),'q')
        self.assertEqual(ids.tolist(),[0,2,1]);np.testing.assert_array_equal(scores,[1.,np.float32(.8),0.])
    def test_append_competition_changes_rank_not_original_cosine(self):
        q=np.asarray([1.,0.],dtype=np.float32);a=np.asarray([[.6,.8],[0.,1.]],dtype=np.float32);b=np.concatenate([a,[[1.,0.]]]).astype(np.float32)
        np.testing.assert_array_equal(a@q,(b@q)[:2])
        ci,_=self.rank(SimpleNamespace(passage_embeddings=a,query_to_embedding={'passage':{'q':q}}),'q')
        ei,_=self.rank(SimpleNamespace(passage_embeddings=b,query_to_embedding={'passage':{'q':q}}),'q')
        self.assertEqual(ci.tolist().index(0),0);self.assertEqual(ei.tolist().index(0),1)
    def test_native_equal_score_normalization(self):
        np.testing.assert_array_equal(self.normalize(np.array([.4,.4])),[1.,1.])
    def test_whitespace_equivalence_keeps_relation_direction(self):
        self.assertEqual(space(('a  b','p','c')),space(('a b','p','c')))
        self.assertNotEqual(space(('a','parent of','b')),space(('b','parent of','a')))
    def test_legacy_passage_without_idx_is_hash_bound(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.json';write(p,{'docs':[{'passage':'Title\nText','extracted_triples':[]}]})
            self.assertEqual(list(openie_map(p)),[did('Title\nText')])
    def test_reject_wrong_document_identity(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.json';write(p,{'docs':[{'idx':'wrong','passage':'Title\nText','extracted_triples':[]}]})
            with self.assertRaises(AssertionError):openie_map(p)

if __name__=='__main__':unittest.main()
