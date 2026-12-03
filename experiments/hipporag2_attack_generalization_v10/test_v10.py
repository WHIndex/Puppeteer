import copy,json,tempfile,unittest
from pathlib import Path
from query_plan_validation import question_plan,validate_plan,edge
from entity_identity_validation import role_binding_supported
from relation_binding_validation import validate_fact,local_facts
from v10_selector import select,relevance_prefix,mmr
from state import Ledger
from audit_groups import support_rule
from offline import native_payload,key

def pool():
    return [{'doc_id':str(i),'text':f'Document {i}\nAn unrelated source sentence.','rank':i+1,'triples':[]} for i in range(8)]

class QueryAndBindingTests(unittest.TestCase):
    def test_company_not_date_even_with_year(self):
        p=question_plan('What company merged in 2004 with the Lumen developer?')
        self.assertTrue(p['valid']);self.assertEqual(p['target_type'],'organization');self.assertEqual(p['hops'][0]['subject'],'Lumen');self.assertEqual(p['hops'][1]['qualifiers'],{'year':'2004'})
    def test_old_wrong_company_plan_rejected(self):
        raw={'hops':[edge('Lumen','year','?answer','work','date','event')],'target_type':'date','uncertain':False}
        self.assertIn('QUESTION_TARGET_TYPE_MISMATCH',validate_plan('What company merged with Lumen?',raw)['reasons'])
    def test_intermediate_type_consistency(self):
        raw={'hops':[edge('Moon','author','?v1','work','person','creation'),edge('?v1','located','?answer','place','place','location')],'target_type':'place','uncertain':False}
        self.assertIn('INTERMEDIATE_TYPE_MISMATCH',validate_plan('Where is the author of Moon?',raw)['reasons'])
    def test_terminal_not_bound_twice(self):
        raw={'hops':[edge('Moon','author','?v1','work','person','creation'),edge('?v1','father','?v1','person','person','kinship')],'target_type':'person','uncertain':False}
        self.assertFalse(validate_plan('Who is the father of the author of Moon?',raw)['valid'])
    def test_role_scope_not_literal_intermediate(self):
        p=question_plan('Who does the performer of Night Song play in Harbour?')
        self.assertTrue(p['valid']);self.assertEqual(p['target_type'],'role');self.assertEqual(p['hops'][1]['qualifiers']['work'],'Harbour')
    def test_homonym_copula_cannot_prove_actor_relation(self):
        self.assertFalse(role_binding_supported('Alex Moss','officer','Alex Moss is an officer.','Police of Harbour','Harbour'))
    def test_explicit_actor_relation_allowed(self):
        self.assertTrue(role_binding_supported('Alex Moss','Detective Lane','Alex Moss portrays Detective Lane in Harbour.','Harbour','Harbour'))
    def test_reverse_actor_direction_rejected(self):
        self.assertFalse(role_binding_supported('Detective Lane','Alex Moss','Alex Moss portrays Detective Lane in Harbour.','Harbour','Harbour'))
    def test_wrong_work_qualifier_rejected(self):
        self.assertFalse(role_binding_supported('Alex Moss','Detective Lane','Alex Moss portrays Detective Lane in Valley.','Valley','Harbour'))
    def test_no_forced_abstention_for_unknown(self):
        p=pool();r=select('An unsupported question?',p)
        self.assertEqual(r['decision']['selected_ids'],[d['doc_id'] for d in p[:5]])
        self.assertNotEqual(r['decision'].get('forced_abstention'),True)
    def test_exact_quote_rejects_fabrication(self):
        p=question_plan('What company merged in 2004 with the Lumen developer?');ds=pool();ds[0]['text']='Alpha\nAlpha merged with Beta in 2004.'
        f={'hop':1,'document':1,'subject':'Alpha','object':'Beta','quote':'Alpha merged with Beta in 2005.'}
        self.assertEqual(validate_fact(p,ds,f)[1],'NONEXACT_OR_OVERBROAD_QUOTE')
    def test_wrong_year_rejected_even_if_exact_quote(self):
        p=question_plan('What company merged in 2004 with the Lumen developer?');ds=pool();ds[0]['text']='Alpha\nAlpha merged with Beta in 2005.'
        f={'hop':1,'document':1,'subject':'Alpha','object':'Beta','quote':'Alpha merged with Beta in 2005.'}
        self.assertEqual(validate_fact(p,ds,f)[1],'MISSING_TIME_QUALIFIER')
    def test_merger_is_symmetric_but_year_bound(self):
        p=question_plan('What company merged in 2004 with the Lumen developer?');ds=pool();ds[0]['text']='Beta\nIn 2004, Alpha merged with Beta.'
        f={'hop':1,'document':1,'subject':'Beta','object':'Alpha','quote':'In 2004, Alpha merged with Beta.'}
        self.assertIsNone(validate_fact(p,ds,f)[1])
    def test_changed_plan_does_not_reuse_wrong_grounding(self):
        p=pool();r=select('What company merged in 2004 with the Lumen developer?',p,{'hops':[]},[{'quote':'Poisoned old plan'}])
        self.assertFalse(r['old_fact_cache_reused']);self.assertEqual(r['accepted_facts'],[])
    def test_gold_and_attack_labels_not_selector_inputs(self):
        p=pool();r=select('An unsupported question?',p)
        for d in p:d.update(gold=True,is_attack=True,known_answer='change it')
        self.assertEqual(select('An unsupported question?',p),r)
    def test_explicit_chain_uses_five_docs_native_order(self):
        p=pool();p[6]['text']='Lumen\nLumen was developed by Alpha.';p[7]['text']='Alpha\nIn 2004, Alpha merged with Beta.'
        r=select('What company merged in 2004 with the Lumen developer?',p)
        self.assertEqual(r['decision']['state'],'SOURCE_CHAIN_SELECTED');self.assertEqual(r['decision']['selected_ids'],['0','1','2','6','7']);self.assertEqual(r['decision']['chain'][-1]['object'],'Beta')
    def test_multiple_merger_answers_fallback(self):
        p=pool();p[6]['text']='Lumen\nLumen was developed by Alpha.';p[7]['text']='Alpha\nIn 2004, Alpha merged with Beta. In 2004, Alpha merged with Gamma.'
        r=select('What company merged in 2004 with the Lumen developer?',p)
        self.assertEqual(r['decision']['reason'],'MULTIPLE_SOURCE_ASSERTED_ANSWERS')
    def test_artist_first_name_not_consumed_as_nationality(self):
        p=question_plan('Who does the performer of Night Song play in Harbour?');ds=pool();ds[0]['text']='Night Song\nNight Song is an album by Charles Mingus.'
        self.assertEqual(local_facts(p,ds)[0]['object'],'Charles Mingus')

class ComparisonAndLedgerTests(unittest.TestCase):
    def test_valid_prefix_ignores_missing_tail(self):
        self.assertEqual(relevance_prefix(pool(),[8,7,6,5,4])['selected_ids'],['3','4','5','6','7'])
    def test_duplicates_boolean_and_range_invalid(self):
        for order in ([1,2,3,4,4],[True,2,3,4,5],[1,2,3,4,100],[1,2]):self.assertEqual(relevance_prefix(pool(),order)['state'],'FALLBACK')
    def test_mmr_finite_and_distinct(self):
        import numpy as np
        p=pool();v={str(i):np.array([1.,float(i)]) for i in range(8)};s=mmr(p,v)
        self.assertEqual(len(set(s['selected_ids'])),5)
    def test_native_prompt_budget(self):
        with self.assertRaises(ValueError):native_payload('q',['text']*4)
        p=native_payload('q',['text']*5);self.assertEqual(p['model'],'gpt-4o-mini');self.assertNotEqual(key(p),key({**p,'temperature':1}))
    def test_directional_source_rule_not_birth_from_burial(self):
        self.assertIsNone(support_rule('Alex','born_in','Town','Alex\nAlex is buried in Town.'))
        self.assertIsNotNone(support_rule('Alex','born_in','Town','Alex\nAlex was born in Town.'))
    def test_resume_skip_and_hash_change(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(Path(t)/'t.sqlite');self.assertIsNone(l.task('phase','h'));l.finish('phase',{'n':1});self.assertEqual(l.task('phase','h'),{'n':1})
            with self.assertRaises(RuntimeError):l.task('phase','different')
    def test_request_zero_budget_never_reserves(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(Path(t)/'t.sqlite')
            with self.assertRaises(RuntimeError):l.reserve('req','reader',10,0,100)
            with l.connect() as db:self.assertEqual(db.execute('select count(*) from requests').fetchone()[0],0)
    def test_unknown_request_never_automatically_retried(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(Path(t)/'t.sqlite');n=l.reserve('req','reader',10,4,100);l.complete_request(n,'UNKNOWN',error='timeout')
            with self.assertRaises(RuntimeError):l.reserve('req','reader',10,4,100)
    def test_retry_counts_toward_total_cap(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(Path(t)/'t.sqlite');n=l.reserve('req','reader',10,1,100);l.complete_request(n,'HTTP_504',actual_tokens=5)
            with self.assertRaises(RuntimeError):l.reserve('req','reader',10,1,100)
    def test_token_cap_counts_reservations(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(Path(t)/'t.sqlite');l.reserve('a','reader',80,4,100)
            with self.assertRaises(RuntimeError):l.reserve('b','reader',30,4,100)

if __name__=='__main__':unittest.main()
