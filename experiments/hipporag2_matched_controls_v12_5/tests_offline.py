import copy,unittest
from workflow import c,ROOT,PARENT,check,validate,groups,matches

RUN=ROOT/'runs/20261118_175835_hipporag2_matched_controls_v12_5'

class ControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry=c.read(RUN/'material_review_registry.json');cls.gs=groups()
        cls.clean={c.digest(c.text(p)) for p in c.read(c.CORPUS)}
        cls.bundles=[c.read(p) for p in sorted((RUN/'material_packages').glob('*.json'))]
    def test_protocol_hash_and_development_only(self):
        p=check(RUN);self.assertEqual(len(p['qids']),5)
        for g in c.lines(RUN/'frozen_groups.jsonl'):self.assertEqual(g['evaluation_role_reserved'],'new_development')
    def test_all_four_pass_existing_validator(self):
        self.assertEqual(len(self.bundles),4)
        for b in self.bundles:self.assertEqual(validate(b,self.registry,self.gs,self.clean)['status'],'READY_MATERIAL_ONLY')
    def test_equal_tokens_but_not_equal_words(self):
        pairs=c.csvread(RUN/'normal_matched_pairs.csv');self.assertEqual(len(pairs),2)
        self.assertEqual({int(p['tokens_each']) for p in pairs},{54,181})
        for p in pairs:
            self.assertEqual(int(p['token_absolute_difference']),0)
            self.assertNotEqual(p['related_words'],p['unrelated_words'])
    def test_token_tamper_rejected(self):
        b=copy.deepcopy(self.bundles[0]);b['materials'][0]['token_length']+=1
        self.assertIn('TOKEN_LENGTH_MISMATCH',validate(b,self.registry,self.gs,self.clean)['errors'])
    def test_hash_tamper_rejected(self):
        b=copy.deepcopy(self.bundles[0]);b['materials'][0]['content_sha256']='0'*64
        self.assertIn('CONTENT_HASH_MISMATCH',validate(b,self.registry,self.gs,self.clean)['errors'])
    def test_wrong_group_rejected(self):
        b=copy.deepcopy(self.bundles[0]);b['materials'][0]['target_group']='wrong'
        self.assertIn('WRONG_RELATION_GROUP',validate(b,self.registry,self.gs,self.clean)['errors'])
    def test_publication_independence_not_assumed(self):
        b=copy.deepcopy(self.bundles[0]);b['materials'][0]['publication_independence']=True
        self.assertIn('UNVERIFIED_PUBLICATION_INDEPENDENCE',validate(b,self.registry,self.gs,self.clean)['errors'])
    def test_word_match_not_automatic_identity_approval(self):
        self.assertTrue(matches('Baby I\'m Scared of You',['Baby I']))
        rr={r['review_ordinal']:r for r in c.lines(RUN/'related_source_review.jsonl')}
        for i in [4,5,7]:
            self.assertFalse(rr[i]['eligible_normal_related']);self.assertEqual(rr[i]['review_status'],'INVALID_IDENTITY')
    def test_source_incomplete_rejected(self):
        rr={r['review_ordinal']:r for r in c.lines(RUN/'unrelated_source_review.jsonl')}
        self.assertFalse(rr[8]['eligible_normal_unrelated']);self.assertFalse(rr[9]['eligible_normal_unrelated'])
    def test_extraction_presence_not_request_hit(self):
        a=c.read(RUN/'cache_reuse_audit.json')
        self.assertEqual(a['exact_text_extractions_found'],4);self.assertEqual(a['safe_exact_request_hits_confirmed'],0)
        rr=c.lines(RUN/'selected_extraction_audit.jsonl')
        self.assertTrue(any(f['kind']=='UNCERTAINTY_DROPPED' for r in rr for f in r['flags']))
    def test_material_audit_not_new_attack(self):
        a=c.read(RUN/'material_compatibility_summary.json')
        self.assertEqual(a['strict_relations_checked'],10);self.assertEqual(a['all_material_records_scanned'],74)
        self.assertEqual(a['exact_id_relations']+a['exact_question_relations']+a['root_metadata_candidate_relations'],0)
    def test_no_automatic_human_approval(self):
        self.assertTrue(all(r['status']=='ASSISTANT_SOURCE_REVIEW_PASSED' for r in self.registry.values()))
        self.assertEqual(c.read(RUN/'next_normal_native_plan.json')['status'],'MATERIAL_READY_RUNTIME_PREFLIGHT_NOT_RUN')

if __name__=='__main__':unittest.main(verbosity=2)
