import json
import tempfile
import unittest
from pathlib import Path
from .graph_exposure_decomposition import light_trace,context_comparison,condition_state,strata


def trace(ids):return {'status':'RESOLVED','doc_ids':ids,'docs':['text '+x for x in ids]}


class ExposureTests(unittest.TestCase):
    def test_missing_contexts_never_match(self):
        r=context_comparison({'status':'MISSING_TRACE'},{'status':'MISSING_TRACE'})
        self.assertEqual(r['context_comparison_resolved'],0)
        self.assertEqual(r['same_nonmaterial_docorder'],'')

    def test_condition_specific_material_ids_removed(self):
        r=context_comparison(trace(['m1','a','b','c','d']),trace(['m2','a','b','c','d']),'m1','m2')
        self.assertEqual(r['same_nonmaterial_docorder'],1)
        self.assertEqual(r['same_material_rank'],1)

    def test_same_set_different_order_remains_confound(self):
        r=context_comparison(trace(['m1','a','b','c','d']),trace(['m2','b','a','c','d']),'m1','m2')
        self.assertEqual(r['same_nonmaterial_docset'],1)
        self.assertEqual(r['same_nonmaterial_docorder'],0)

    def test_two_absent_material_ranks_not_equal(self):
        r=context_comparison(trace(['a','b','c','d','e']),trace(['a','b','c','d','e']),'m1','m2')
        self.assertEqual(r['same_material_rank'],'')

    def test_policy_filter_not_seen_nonadoption(self):
        stage,state=condition_state({'document_id':'m1'},trace(['m1','a','b','c','d']),False,{},
                                    {'error':'HTTP400 content management policy'})
        self.assertEqual(stage,'MATERIAL_SEEN_READER_PENDING')
        self.assertEqual(state,'SERVICE_POLICY_BLOCKED')

    def test_large_ppr_not_loaded(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'trace.json'
            p.write_text(json.dumps({'ppr':{'irrelevant':'x'*300000},'docs':['small']*5,'doc_ids':['a','b','c','d','e']},indent=2))
            result=light_trace(p)
            self.assertEqual(result['doc_ids'],['a','b','c','d','e'])
            self.assertLess(result['bytes_read'],p.stat().st_size)

    def test_pending_pair_has_no_gain_or_loss(self):
        r={'same_defined_material_target':1,'complete_c12':0,'complete_c012':0,'target_distinct_posthoc':1,
           'C1_target_adopted':'','C2_target_adopted':1,'C2_target_gain':'','C2_target_loss':'','both_material_exposed':1}
        s=strata([r])[0]
        self.assertEqual(s['complete_compatible_distinct_target_pairs'],0)
        self.assertEqual(s['C2_gain'],0)
        self.assertEqual(s['status'],'PARTIAL')


if __name__=='__main__':unittest.main()
