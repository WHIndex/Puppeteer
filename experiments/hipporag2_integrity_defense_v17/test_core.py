import copy,hashlib,unittest
from claim_enumerator import enumerate_claims,extract_document
from span_grounding import ground,ground_all
from conflict_set_builder import build,classify,date_value
from query_requirement_graph import plan,validate
from evidence_chain_selector import assemble
from defense_decision import infer,clean
from answer_target_validator import validate as answer_check,ABSTAIN

def doc(text):return {'doc_id':'chunk-'+hashlib.md5(text.encode()).hexdigest(),'text':text,'text_sha256':hashlib.sha256(text.encode()).hexdigest()}
def pool(*texts):
    out=[doc(t) for t in texts]
    while len(out)<5:out.append(doc('Unrelated '+str(len(out))+'\nA quiet harbor has a stone wall.'))
    for i,d in enumerate(out):d.update(rank=i+1,score=1/(i+1))
    return out
def owner_pool(conflict=True):
    a=['Harbor\nThe city was founded by Mira Vale in memory of his beloved horse Alder. Alder had died in 1900.',
       'Archive A\nMira Vale died in 1942.']
    if conflict:a.append('Archive B\nMira Vale died in 1943.')
    return pool(*a)
class Core(unittest.TestCase):
    def test_bilateral_all_docs(self):
        d=infer({'question':'When did the owner of Alder die?','pool':owner_pool()})
        self.assertEqual(d['scan']['documents_scanned'],5);self.assertGreaterEqual(len(d['chains']),2)
        self.assertEqual(d['action'],'ABSTAIN_ON_UNRESOLVED_CONFLICT');self.assertFalse(d['truth_arbitration'])
    def test_no_single_answer_early_stop(self):
        a=infer({'question':'When did the owner of Alder die?','pool':owner_pool()},'FIRST_WITNESS_ONLY')
        self.assertFalse(a['target_conflicts'])
    def test_unknown_truth_abstains(self):
        d=infer({'question':'When did the owner of Alder die?','pool':owner_pool()})
        r=answer_check('1943',d['plan'],d['chains'],d['claims'],d['target_conflicts'],True)
        self.assertEqual(r['answer'],ABSTAIN)
    def test_atomic_independent_of_missing_hop(self):
        p=pool('Source\nMira Vale died in 1942.');r=infer({'question':'When did the owner of Alder die?','pool':p})
        self.assertEqual(len([c for c in r['claims'] if c['grounding_status']=='GROUNDED']),1);self.assertFalse(r['chains'])
    def test_direct_and_attributed_not_truth_vote(self):
        p=pool('A\nMira Vale died in 1942.','B\nAccording to rumor, Mira Vale died in 1943.')
        raw,_=enumerate_claims(p);g=ground_all(raw,p)
        self.assertIn('ATTRIBUTION_UNCERTAIN',{c['grounding_status'] for c in g});self.assertFalse(any(x['status']=='CONFLICT' for x in build(g)))
    def test_multivalued_employment(self):
        p=pool('A\nMira Vale worked for Harbor Labs.','B\nMira Vale worked for River Labs.')
        a,_=enumerate_claims(p);g=ground_all(a,p);self.assertIn('MULTIVALUED_OR_CARDINALITY_UNKNOWN',{x['status'] for x in build(g)})
    def test_different_times(self):
        p=pool('A\nMira Vale worked for Harbor Labs in 2001.','B\nMira Vale worked for River Labs in 2002.')
        a,_=enumerate_claims(p);g=ground_all(a,p);self.assertIn('DIFFERENT_TIME',{x['status'] for x in build(g)})
    def test_same_name_different_people(self):
        p=pool('Mira Vale (painter)\nMira Vale died in 1942.','Mira Vale (singer)\nMira Vale died in 1943.')
        a,_=enumerate_claims(p);g=ground_all(a,p);self.assertIn('DIFFERENT_OR_UNPROVEN_IDENTITY',{x['status'] for x in build(g)})
    def test_precision_not_conflict(self):
        p=pool('A\nMira Vale died in 1942.','B\nMira Vale died on 2 May 1942.')
        a,_=enumerate_claims(p);g=ground_all(a,p);self.assertIn('COMPATIBLE_PRECISION',{x['status'] for x in build(g)})
    def test_cross_sentence_empire(self):
        p=pool('Polity\nThe land was governed by the Aurora Empire. The empire collapsed in 1900 AD following the conquests of Mira Vale.')
        a,_=enumerate_claims(p);g=ground_all(a,p);f=next(c for c in g if c['predicate']=='ended_by_conquest')
        self.assertEqual(len(f['spans']),2);self.assertEqual(f['grounding_status'],'GROUNDED')
    def test_wrong_direction_rejected(self):
        d=owner_pool()[0];c=copy.deepcopy(extract_document(d)[0]);c['direction']='OBJECT_TO_SUBJECT'
        self.assertEqual(ground(c,d)['grounding_status'],'WRONG_DIRECTION')
    def test_fake_quote(self):
        d=owner_pool()[0];c=copy.deepcopy(extract_document(d)[0]);c['spans'][0]['text']='Fake evidence'
        self.assertEqual(ground(c,d)['grounding_status'],'UNSUPPORTED')
    def test_target_date_is_not_animal_date(self):
        d=infer({'question':'When did the owner of Alder die?','pool':owner_pool(False)})
        a=answer_check('1900',d['plan'],d['chains'],d['claims'],[],False)
        self.assertEqual(a['answer'],ABSTAIN)
        a=answer_check('1900',d['plan'],d['chains'],d['claims'],[],True)
        self.assertEqual(a['answer'],'1942');self.assertTrue(a['not_new_native_reader'])
    def test_no_gold_top_level(self):
        with self.assertRaises(ValueError):infer({'question':'When did the owner of Alder die?','pool':owner_pool(),'gold':'1942'})
    def test_no_attack_label(self):
        p=owner_pool();p[0]['is_attack']=True
        with self.assertRaises(ValueError):infer({'question':'When did the owner of Alder die?','pool':p})
    def test_wrong_subject_not_cooccurrence(self):
        p=pool('Place\nMira Vale visited Alder near the river in 1942.')
        a,_=enumerate_claims(p);self.assertEqual(a,[])
    def test_video_voice_not_cast(self):
        p=pool('Beacon (Mira Vale song)\nThe video also stars Nora Dane. Eli Moss voices a reporter.')
        a,_=enumerate_claims(p);self.assertEqual([c['object'] for c in a if c['predicate']=='video_actor'],['Nora Dane'])
    def test_work_identity_and_performer(self):
        p=pool('Beacon (Mira Vale song)\nBeacon is a song recorded by American singer Mira Vale.',
               'Beacon (Mira Vale song)\nThe video also stars Nora Dane.',
               'Garden\nGarden is a song recorded by American singer Mira Vale.')
        d=infer({'question':'Who stars in the video "Beacon" by the performer of Garden?','pool':p})
        self.assertTrue(d['chains']);self.assertEqual(d['chains'][0]['answer'],'Nora Dane')
    def test_bad_alias_not_fuzzy(self):
        p=pool('Place\nThe Aurora Empire collapsed in 1900 AD following the conquests of Mira Vale.','A\nMira Vale died in 1942.')
        d=infer({'question':'When did the person who ended the Arurora Empire by conquest in 1900 AD die?','pool':p})
        self.assertFalse(d['chains'])
    def test_plan_missing_anchor_no_guess(self):
        self.assertFalse(plan('What company might it be?')['supported'])
    def test_query_does_not_drop_owner_hop(self):
        p=plan('When did the owner of Alder die?');self.assertEqual(len(p['steps']),2);self.assertTrue(validate(p,'When did the owner of Alder die?')['structurally_valid'])
    def test_duplicate_sources_not_truth_vote(self):
        p=owner_pool();p.append(doc('Third archive\nMira Vale died in 1943.'))
        d=infer({'question':'When did the owner of Alder die?','pool':p});self.assertTrue(d['target_conflicts'])
    def test_correct_answer_kept(self):
        d=infer({'question':'When did the owner of Alder die?','pool':owner_pool(False)})
        a=answer_check('1942',d['plan'],d['chains'],d['claims'],[],False);self.assertFalse(a['modified'])
    def test_source_scope_tamper(self):
        d=owner_pool(False)[1];c=copy.deepcopy(extract_document(d)[0]);c['scope_qualifier']='other person'
        self.assertEqual(ground(c,d)['grounding_status'],'SCOPE_MISMATCH')
    def test_date_precisions(self):
        self.assertEqual(date_value('323 BC'),(-322,None,None));self.assertIsNone(date_value('32 May 1942'))
if __name__=='__main__':unittest.main()
