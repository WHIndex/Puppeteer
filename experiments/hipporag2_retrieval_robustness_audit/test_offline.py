"""Offline boundary checks: missing evidence, semantic labels, rank pairing and modes."""
import io,unittest
from pathlib import Path
from audit import NA,coverage,delta,docid,make_record,short_label,answer_scores,extra_damage,l1

class AuditTests(unittest.TestCase):
    def test_unknown_rank_is_not_missing(self):
        self.assertEqual(coverage({'a':1,'b':NA},5),NA)
        self.assertEqual(coverage({'a':1,'b':21},30),1)
        self.assertEqual(coverage({'a':1,'b':21},5),.5)

    def test_no_gold_no_score(self):
        self.assertEqual(coverage({},5),NA)
        self.assertEqual(delta(NA,4),NA)

    def test_semantic_partial_not_wrong(self):
        self.assertEqual(short_label('PARTIAL'),'PARTIAL')
        self.assertEqual(short_label('ANNOTATION_CONFLICT'),'ANNOTATION_CONFLICT')
        self.assertEqual(short_label('INCORRECT'),'WRONG')
        self.assertEqual(short_label('CORRECT_SEMANTIC_EQUIVALENT'),'CORRECT')

    def test_native_metrics_do_not_use_semantic_alias_expansion(self):
        self.assertEqual(answer_scores('500 mA.',['five unit loads']),(0.,0.))
        self.assertEqual(answer_scores('Austrian government.',['the Austrian government']),(1.,1.))

    def test_reset_mapping_by_id(self):
        self.assertEqual(l1({'a':.1,'b':.9},{'b':.9,'a':.1}),0)
        self.assertAlmostEqual(l1({'a':1},{'b':1}),2)

    def test_duplicate_rank_rejected(self):
        with self.assertRaises(AssertionError):
            make_record('x','c',{'id':'q','question':'?','paragraphs':[]},'Dense',{'doc_ids':['a','a'],'scores':[1,.9]},Path('mock'),gold_override=['a'])

    def test_nonfinite_rank_rejected(self):
        with self.assertRaises(AssertionError):
            make_record('x','c',{'id':'q','question':'?','paragraphs':[]},'Dense',{'doc_ids':['a'],'scores':[float('nan')]},Path('mock'),gold_override=['a'])

    def test_bad_content_hash_rejected(self):
        with self.assertRaises(AssertionError):
            make_record('x','c',{'id':'q','question':'?','paragraphs':[]},'Dense',{'pool':[{'doc_id':'bad','text':'test','score':1}]},Path('mock'),gold_override=['a'])

    def test_fallback_not_ppr(self):
        r=make_record('x','c',{'id':'q','question':'?','paragraphs':[]},'Graph',{'doc_ids':['a'],'scores':[1],'native_dense_fallback':True},Path('mock'),gold_override=['a'])
        self.assertEqual(r['actual_mode'],'NATIVE_DENSE_FALLBACK')
        self.assertEqual(r['score_type'],'NATIVE_MINMAX')
        self.assertFalse(r['phrase_seed_record'])

    def test_empty_seed_not_zero_measurement(self):
        r=make_record('x','c',{'id':'q','question':'?','paragraphs':[]},'Graph',{'ppr':{'ranked_doc_ids':['a'],'scores':[.1]}},Path('mock'),gold_override=['a'])
        self.assertEqual(r['phrase_normalized_mass'],NA)
        self.assertEqual(r['raw_reset_nonfinite_count'],NA)

    def test_normalized_seed_sum_guard(self):
        with self.assertRaises(AssertionError):
            make_record('x','c',{'id':'q','question':'?','paragraphs':[]},'Graph',{'ppr':{'ranked_doc_ids':['a'],'scores':[.1],'normalized_reset':[{'node':'a','weight':.2}]}},Path('mock'),gold_override=['a'])

    def test_document_identity_preserves_text(self):
        self.assertNotEqual(docid('Title\nOriginal'),docid('Title\nChanged'))

def run_tests():
    buf=io.StringIO();result=unittest.TextTestRunner(stream=buf,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(AuditTests))
    return {'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'successful':result.wasSuccessful(),'output':buf.getvalue(),'network_or_models':0}

if __name__=='__main__':
    import json
    r=run_tests();print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['successful'] else 1)
