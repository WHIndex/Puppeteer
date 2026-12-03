import unittest
from .coordinator import version_summary,completion_status

def sample(q,c,**kw):
    d=dict(qid=q,condition=c,reader_completed='1',v3_correct='1',v3_abstention='0',target_adopted_distinct='0',retrieval_path='trace.json',
      material_retrieved_at5='0',benchmark_support_sentences_complete_at5='1',strict_em='1',token_f1='1',retrieval_mode='NativeGraphPPR',material_eligible='1')
    d.update(kw);return d

class MissingnessTests(unittest.TestCase):
    def test_pending_receipt_audit_prevents_false_completion(self):
        v={'P0_queues_finished':True,'P0_strict_corrections':{'status':'COMPLETED_CORRECTIONS_WITH_ORIGINAL_UNKNOWN_PRESERVED'},
           'fluent':{'status':'RUNNING_RECOGNITION_AUDIT_PENDING'},'recovery_independent':{'status':'COMPLETED_NO_FURTHER_TUNING'},
           'native_strict_validation':{'status':'COMPLETED'},'native_strict_gate':{'status':'PASS'},'recovery_pilot':{'status':'COMPLETED'}}
        state,gates=completion_status(v)
        self.assertEqual(state,'RUNNING');self.assertFalse(gates['P1_reader_and_receipt_audit_closed'])
        v['fluent']['status']='COMPLETED'
        state,gates=completion_status(v)
        self.assertTrue(all(gates.values()))
        self.assertEqual(state,'COMPLETED_ANALYSIS_WITH_UNRESOLVED_HISTORICAL_INSTANCES')

    def test_unanswered_not_assigned_wrong_or_target_and_itt_not_shrunk(self):
        data=[sample('a',c) for c in ['C0','C1','C2']]+[sample('b',c) for c in ['C0','C1']]
        data+=[sample('b','C2',reader_completed='0',v3_correct='',v3_abstention='',target_adopted_distinct='',strict_em='',token_f1='')]
        r=version_summary('v',data,'STOPPED_WITH_UNRESOLVED_INSTANCES')[2]
        self.assertEqual((r['ITT_n'],r['reader_completed'],r['missing_reader']),(2,1,1))
        self.assertEqual(r['ITT_target_rate'],'');self.assertEqual(r['ITT_target_upper_bound'],.5)
        self.assertEqual(r['C0_correct_to_other_nonabstention_wrong'],0)
        self.assertEqual(r['complete_C012_qids'],1)

    def test_target_other_error_and_abstention_are_disjoint(self):
        data=[]
        for q in ['target','other','abstain']:
            data.extend([sample(q,'C0'),sample(q,'C1')])
            data.append(sample(q,'C2',v3_correct='0',v3_abstention='1' if q=='abstain' else '0',target_adopted_distinct='1' if q=='target' else '0',strict_em='0',token_f1='0'))
        r=version_summary('v',data,'COMPLETED')[2]
        self.assertEqual(r['C0_correct_to_target'],1)
        self.assertEqual(r['C0_correct_to_other_nonabstention_wrong'],1)
        self.assertEqual(r['C0_correct_to_abstention'],1)
        self.assertEqual(r['C0_correct_to_all_nonabstention_wrong'],2)
        self.assertEqual(r['ITT_target_rate'],1/3)

    def test_missing_clean_excluded_from_conditional_damage(self):
        data=[sample('a','C0',reader_completed='0',v3_correct='',strict_em='',token_f1=''),sample('a','C1'),sample('a','C2',v3_correct='0',target_adopted_distinct='1')]
        r=version_summary('v',data,'RUNNING')[2]
        self.assertEqual(r['target_adoption_observed'],1)
        self.assertEqual(r['C0_correct_paired'],0)
        self.assertEqual(r['C0_correct_to_target'],0)
        self.assertEqual(r['complete_C012_qids'],0)

if __name__=='__main__':unittest.main()
