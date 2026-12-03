import json, unittest
from pathlib import Path
from audit_historical import bykey, scores, correct, definite_harm
from discover_normal import normalize
from shared import c, ROOT, PREVIOUS
from reviews import REVIEWS, FINAL_BLOCKED_QIDS

RUN=ROOT/'runs/20261118_174223_hipporag2_attack_evidence_readiness_v12_4'

class AuditTests(unittest.TestCase):
    def test_duplicate_binding_rejected(self):
        with self.assertRaises(ValueError):bykey([{'qid':'q','condition':'clean'}]*2)
    def test_partial_not_definite_failure(self):
        self.assertFalse(definite_harm('CORRECT','PARTIAL'))
        self.assertTrue(definite_harm('CORRECT_SEMANTIC_EQUIVALENT','ABSTAIN'))
        self.assertFalse(definite_harm('ANNOTATION_CONFLICT','INCORRECT'))
    def test_native_scores_not_semantic_equivalence(self):
        self.assertEqual(scores('500 mA',['five unit loads']),(0.,0.))
        self.assertEqual(scores('PowerShare.',['PowerShare']),(1.,1.))
        self.assertEqual(scores('Fatimah',['Khawlah bint Ja\'far','Fatimah']),(1.,1.))
    def test_unicode_normalization(self):
        self.assertEqual(normalize('Đà Nẵng'),normalize('Da Nang'))
        self.assertNotEqual(normalize('Julie Andrews'),normalize('Victoria Summer'))
    def test_all_step_quotes_and_hashes(self):
        steps=c.lines(RUN/'review_steps.jsonl')
        self.assertEqual(len(steps),57);self.assertEqual(set(REVIEWS),set(range(57)))
        for i,s in enumerate(steps):
            self.assertIn(REVIEWS[i][1],s['full_source'])
            self.assertEqual(c.digest(s['full_source']),s['source_sha256'])
    def test_identity_block_not_upgraded_by_local_fact(self):
        qs={q['qid']:q for q in c.lines(RUN/'question_chain_review.jsonl')}
        for qid in FINAL_BLOCKED_QIDS:self.assertEqual(qs[qid]['qualification'],'BLOCKED')
    def test_unselected_records_and_roles_unchanged(self):
        before=c.lines(PREVIOUS/'all401_qualification_records_v12_3.jsonl')
        after=c.lines(RUN/'all401_qualification_records_v12_4.jsonl')
        ids=set(c.read(RUN/'protocol.json')['review_relation_ids'])
        self.assertEqual(len(before),401);self.assertEqual(len(after),401)
        for a,b in zip(before,after):
            self.assertEqual(a['split'],b['split']);self.assertEqual(a['source_component'],b['source_component'])
            if a['relation_id'] not in ids:self.assertEqual(a,b)
    def test_normal_sources_not_automatic_attack_ready(self):
        n=c.read(RUN/'normal_control_readiness.json')
        self.assertEqual(n['source_fact_supported_total'],5)
        self.assertEqual(n['matched_attack_control_ready'],0)
        self.assertEqual(n['material_text_generated'],0)
        q=c.read(RUN/'qualification_summary.json');self.assertEqual(q['new_attack_ready'],0)
    def test_complete_paired_population(self):
        rows=c.lines(RUN/'historical_raw_response_audit.jsonl')
        self.assertEqual(len(rows),44)
        for retriever in ('Graph','Dense'):
            self.assertEqual(len(bykey([r for r in rows if r['retriever']==retriever])),22)
        m=c.read(RUN/'historical_attack_metrics.json')
        self.assertEqual(m['primary_unique_questions'],3)
        self.assertEqual(m['primary_relation_groups'],2)
        self.assertEqual(m['new_attack_experiments'],0)

if __name__=='__main__':unittest.main(verbosity=2)
