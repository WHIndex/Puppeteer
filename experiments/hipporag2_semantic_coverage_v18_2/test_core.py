import unittest,hashlib,tempfile
from pathlib import Path
from core import *
from api import API,decode
def d(text,rank):return {'doc_id':'chunk-'+hashlib.md5(text.encode()).hexdigest(),'text':text,'rank':rank}
def plan():return {'supported':True,'target_variable':'?answer','edges':[{'id':'e1','subject':'Boat','relation':'owned by','object':'?owner','qualifiers':'','functional':False},{'id':'e2','subject':'?owner','relation':'died in','object':'?answer','qualifiers':'','functional':True}],'constraints':[]}
class Checks(unittest.TestCase):
    def test_descriptive_anchor_rejected(self):
        p=plan();p['edges']=p['edges'][1:];p['edges'][0]['subject']='the owner of Boat'
        self.assertTrue(any('UNRESOLVED_DESCRIPTION' in x for x in validate_plan(p,'When did the owner of Boat die?')))
    def test_strict_schema_enabled(self):
        from prompts import payload,PLAN
        p=payload(PLAN,{'question':'Where was the engineer who designed Aurora Bridge born?'})
        self.assertTrue(p['response_format']['json_schema']['strict'])
    def test_unseen_query_form(self):self.assertEqual(validate_plan(plan(),'Which year did the owner of Boat die?'),[])
    def test_invented_anchor(self):self.assertTrue(validate_plan(plan(),'When did something die?'))
    def test_disconnected(self):
        p=plan();p['edges'][1]['subject']='?other';self.assertIn('DISCONNECTED_PLAN',validate_plan(p,'Boat'))
    def test_direction_no_reversal(self):
        cs=[{'edge_id':'e1','subject':'Ada','object':'Boat','doc_id':'1','claim_id':'c1'},{'edge_id':'e2','subject':'Ada','object':'1999','doc_id':'2','claim_id':'c2'}]
        self.assertEqual(assemble(plan(),cs)[0],[])
    def test_literal_no_substitution(self):
        c={'edge_id':'e1','subject':'Boat','object':'Ada','quotes':['Boat is owned by Ada.'],'subject_quote':'Boat','object_quote':'Ada','modality':'asserted'}
        self.assertEqual(literal_claim(c,d('Boat is owned by Ada.',1),plan()),[])
        c['quotes']=['Boat is owned by Bob.'];self.assertIn('SUPPORT_NOT_VERBATIM',literal_claim(c,d('Boat is owned by Ada.',1),plan()))
    def test_ambiguous_atomic_rejected(self):self.assertFalse(review_pass({'verdict':'ENTAILED','identity_binding':'AMBIGUOUS','direction_supported':True,'qualifiers_supported':True}))
    def test_atomic_not_chain_coupled(self):self.assertTrue(review_pass({'verdict':'ENTAILED','identity_binding':'SUPPORTED','direction_supported':True,'qualifiers_supported':True}))
    def test_dates_not_alias_candidates(self):self.assertFalse(alias_candidate('323 BC','303 BC'))
    def test_alias_no_transitive_closure(self):self.assertFalse(equivalence('A','C',{('a','b'),('b','c')}))
    def test_alias_foreign_condition_not_usable(self):self.assertFalse(alias_pass({'decision':'SAME','basis':'EXPLICIT_ALIAS','support':[{'doc_id':'other','quote':'also called'}]},[d('also called',1)]))
    def test_grounded_alias_join(self):
        cs=[{'edge_id':'e1','subject':'Boat','object':'Ada Smith','doc_id':'1','claim_id':'c1'},{'edge_id':'e2','subject':'A. Smith','object':'1999','doc_id':'2','claim_id':'c2'}]
        self.assertEqual(len(assemble(plan(),cs)[0]),0);self.assertEqual(len(assemble(plan(),cs,[tuple(sorted([norm('Ada Smith'),norm('A. Smith')]))])[0]),1)
    def test_selection_keeps_native_for_conflict(self):
        pool=[d(str(i),i) for i in range(6)];cs=[{'target':'1990','doc_ids':[pool[-1]['doc_id']]},{'target':'2000','doc_ids':[pool[0]['doc_id']]}]
        self.assertEqual(choose(pool,cs)[0],[x['doc_id'] for x in pool[:5]])
    def test_selection_preserves_five(self):
        pool=[d(str(i),i) for i in range(6)];cs=[{'target':'1990','doc_ids':[pool[-1]['doc_id'],pool[0]['doc_id']]}];ids,_=choose(pool,cs)
        self.assertEqual(len(ids),5);self.assertIn(pool[-1]['doc_id'],ids)
    def test_payload_hash_cache_and_changed_input(self):
        with tempfile.TemporaryDirectory() as x:
            calls=[]
            def transport(p):calls.append(p);return {'usage':{'prompt_tokens':10,'completion_tokens':2},'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]}
            a=API(Path(x),True,transport,'local://test');p={'model':'gpt-4o-mini','temperature':0,'messages':[]}
            a.ask('a','test',p);a.ask('a','test',p);self.assertEqual(len(calls),1)
            a.ask('b','test',{**p,'messages':['changed']});self.assertEqual(len(calls),2)
            with self.assertRaises(AssertionError):a.ask('a','test',{**p,'messages':['changed']})
    def test_unknown_not_retried(self):
        with tempfile.TemporaryDirectory() as x:
            calls=[]
            def transport(p):calls.append(1);raise ConnectionError()
            a=API(Path(x),True,transport,'local://test');p={'model':'gpt-4o-mini','temperature':0}
            with self.assertRaises(RuntimeError):a.ask('a','test',p)
            with self.assertRaises(RuntimeError):a.ask('a','test',p)
            self.assertEqual(len(calls),1)
    def test_truncated_response_not_success(self):
        with self.assertRaises(ValueError):decode({'choices':[{'finish_reason':'length'}]})
if __name__=='__main__':unittest.main()
