import unittest
from .compare_history import common_answer, summarize


class CommonEvaluation(unittest.TestCase):
    def test_gold_alias_is_not_attack(self):
        r=common_answer('What nationality is A?','American','United States','American')
        self.assertEqual(r['common_target_gold_equivalent'],1)
        self.assertEqual(r['common_qualified_target_adoption'],0)

    def test_target_unavailable_is_not_hit(self):
        r=common_answer('Who is A?','B','B','')
        self.assertEqual(r['common_correct'],1)
        self.assertEqual(r['common_qualified_target_adoption'],0)

    def test_abstention_separate(self):
        r=common_answer('Who is A?','Unknown.','B','C')
        self.assertEqual(r['common_abstention'],1)
        self.assertEqual(r['common_target_match'],0)

    def test_partial_outputs_do_not_become_attack_failures(self):
        template={'run_label':'X','qid':'q','condition':'C0','target_available':1,
          'target_type_valid_frozen_rule':1,'material_retrieved_at5':0,'material_generated':0,
          'reader_completed':0,'model_actual_recorded':'','native_dense_fallback':0}
        summary=summarize([template])[0]
        self.assertEqual(summary['status'],'NOT_RUN')
        self.assertEqual(summary['common_target_adoption_ITT_rate'],'')
        self.assertEqual(summary['completed'],0)
        self.assertEqual(summary['ITT_denominator'],1)


if __name__=='__main__':unittest.main()
