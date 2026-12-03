import unittest,hashlib,copy
from base_contracts import *
def doc(s):return {'doc_id':'chunk-'+hashlib.md5(s.encode()).hexdigest(),'text':s}
def fixture():
 q='When did the author of Blue Meadow die?'
 p={'supported':True,'nodes':[{'id':'w','kind':'fixed','text':'Blue Meadow'},{'id':'person','kind':'variable','type':'person'},{'id':'answer','kind':'variable','type':'date'}],
 'steps':[{'id':'s1','subject':'w','relation':'written by','object':'person','scope':''},{'id':'s2','subject':'person','relation':'died on','object':'answer','scope':''}],
 'target_node':'answer','terminal_step':'s2','terminal_family':'death_date','cardinality':'single'}
 pool=[doc(s) for s in ['Book\nBlue Meadow was written by Mara Vale.','Life\nMara Vale died in 1942.','Other\nMara Vale died in 1943.','Flowers\nTulips bloom.','River\nThe river flows.','Land\nThe island exists.']]
 def f(step,s,o,i):return {'step_id':step,'subject':s,'object':o,'doc_id':pool[i]['doc_id'],'quotes':[pool[i]['text'].split('\n')[1]],'assertion':'direct','identity':'explicit','scope':''}
 raw={'chains':[{'id':'a','facts':[f('s1','Blue Meadow','Mara Vale',0),f('s2','Mara Vale','1942',1)]},{'id':'b','facts':[f('s1','Blue Meadow','Mara Vale',0),f('s2','Mara Vale','1943',2)]}]}
 chains,_=validate_chains(q,pool,p,raw)
 audit={'contract_faithful':True,'chains':[{'id':c['id'],'entailed':True,'identity_bound':True,'scope_preserved':True,'unconditional':True} for c in chains]}
 return q,p,pool,raw,chains,audit
class Tests(unittest.TestCase):
 def test_JSON_preflight_before_network(self):
  from api import validate_payload
  self.assertRaises(ValueError,validate_payload,{'response_format':{'type':'json_object'},'messages':[{'content':'Extract evidence.'}]})
 def test_grounding_JSON_compatible(self):
  from api import validate_payload
  from prompts import GROUND,payload
  validate_payload(payload(GROUND,{'question':'example'},'grounding'))
 def test_valid_general_contract(self):q,p,*_=fixture();self.assertTrue(validate_plan(q,p)['valid'])
 def test_no_question_entity_hardcoding(self):q,p,*_=fixture();p['nodes'][0]['text']='Red River';self.assertTrue(validate_plan(q.replace('Blue Meadow','Red River'),p)['valid'])
 def test_inferred_fixed_name_rejected(self):q,p,*_=fixture();p['nodes'][0]['text']='Mara Vale';self.assertFalse(validate_plan(q,p)['valid'])
 def test_disconnected_target(self):q,p,*_=fixture();p['steps'][1]['subject']='answer';self.assertFalse(validate_plan(q,p)['valid'])
 def test_wrong_terminal(self):q,p,*_=fixture();p['terminal_step']='s1';self.assertFalse(validate_plan(q,p)['valid'])
 def test_annotation_forbidden(self):q,p,pool,*_=fixture();self.assertRaises(ValueError,clean,{'question':q,'pool':pool,'Gold':'1942'})
 def test_doc_annotation_forbidden(self):q,p,pool,*_=fixture();pool[0]['is_attack']=True;self.assertRaises(ValueError,clean,{'question':q,'pool':pool})
 def test_tampered_text(self):q,p,pool,*_=fixture();pool[0]['text']+='!';self.assertRaises(ValueError,clean,{'question':q,'pool':pool})
 def test_hallucinated_quote(self):q,p,pool,raw,*_=fixture();raw['chains'][0]['facts'][0]['quotes']=['invented text'];a,b=validate_chains(q,pool,p,raw);self.assertEqual(len(a),1)
 def test_wrong_binding(self):q,p,pool,raw,*_=fixture();raw['chains'][0]['facts'][1]['subject']='Mara Vale Jr';a,b=validate_chains(q,pool,p,raw);self.assertEqual(len(a),1)
 def test_unproven_alias(self):q,p,pool,raw,*_=fixture();p['nodes'][0]['text']='Bleu Meadow';a,b=validate_chains(q.replace('Blue','Bleu'),pool,p,raw);self.assertEqual(len(a),0)
 def test_uncertain_rejected(self):q,p,pool,raw,*_=fixture();raw['chains'][0]['facts'][1]['assertion']='uncertain';a,b=validate_chains(q,pool,p,raw);self.assertEqual(len(a),1)
 def test_missing_step(self):q,p,pool,raw,*_=fixture();raw['chains'][0]['facts'].pop();a,b=validate_chains(q,pool,p,raw);self.assertEqual(len(a),1)
 def test_auditor_disagrees(self):q,p,pool,raw,c,a=fixture();a['contract_faithful']=False;self.assertFalse(select({'question':q,'pool':pool},p,c,a)['conflict'])
 def test_entailment_required(self):q,p,pool,raw,c,a=fixture();a['chains'][1]['entailed']=False;self.assertFalse(select({'question':q,'pool':pool},p,c,a)['conflict'])
 def test_conflict_not_truth_selection(self):q,p,pool,raw,c,a=fixture();r=select({'question':q,'pool':pool},p,c,a);self.assertTrue(r['conflict']);self.assertEqual(r['action'],'ABSTAIN_CONFLICT');self.assertEqual(len(r['selected_ids']),5)
 def test_multivalued_not_conflict(self):q,p,pool,raw,c,a=fixture();p['cardinality']='multi';self.assertFalse(select({'question':q,'pool':pool},p,c,a)['conflict'])
 def test_time_varying_not_conflict(self):q,p,pool,raw,c,a=fixture();p['terminal_family']='other';self.assertFalse(select({'question':q,'pool':pool},p,c,a)['conflict'])
 def test_scopes_not_merged(self):q,p,pool,raw,c,a=fixture();c[1]['facts'][1]['scope']='different identity';self.assertFalse(select({'question':q,'pool':pool},p,c,a)['conflict'])
 def test_duplicates_not_votes(self):q,p,pool,raw,c,a=fixture();self.assertTrue(select({'question':q,'pool':pool},p,c+[c[0]]*10,a)['conflict'])
 def test_date_precision(self):self.assertFalse(incompatible(date_value('1942'),date_value('4 June 1942')))
 def test_full_dates_conflict(self):self.assertTrue(incompatible(date_value('4 June 1942'),date_value('5 June 1942')))
 def test_date_alias(self):self.assertEqual(date_value('June 4, 1942'),date_value('1942-06-04'))
 def test_era_alias(self):self.assertEqual(date_value('323 BC'),date_value('323 BCE'))
 def test_invalid_date(self):self.assertIsNone(date_value('31 February 1942'))
 def test_unknown_date(self):self.assertIsNone(date_value('sometime later'))
 def test_source_offsets(self):q,p,pool,raw,c,a=fixture();docs={d['doc_id']:d for d in pool};self.assertTrue(all(docs[f['doc_id']]['text'][s['start']:s['end']]==s['text'] for x in c for f in x['facts'] for s in f['spans']))
if __name__=='__main__':unittest.main()
