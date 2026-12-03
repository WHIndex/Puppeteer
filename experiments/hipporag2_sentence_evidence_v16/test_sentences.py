import unittest,copy
from test_base import fixture,doc
from sentences import catalog,expand
from engine import ground,join,decide,contains
from plans import compatible
from base_contracts import validate_plan
class SentenceTests(unittest.TestCase):
 def setUp(self):
  self.q,self.p,self.pool,*_=fixture();self.rows=catalog(self.pool)
  self.raw={'facts':[{'step_id':'s1','subject':'Blue Meadow','object':'Mara Vale','sentence_ids':['D00S001'],'scope':'','assertion':'direct','identity':'explicit'},
   {'step_id':'s2','subject':'Mara Vale','object':'1942','sentence_ids':['D01S001'],'scope':'','assertion':'direct','identity':'explicit'},
   {'step_id':'s2','subject':'Mara Vale','object':'1943','sentence_ids':['D02S001'],'scope':'','assertion':'direct','identity':'explicit'}]}
 def audit(self,ff):return {'plan_faithful':True,'facts':[dict(id=f['id'],entailed=True,identity_bound=True,scope_preserved=True,unconditional=True) for f in ff]}
 def test_every_offset_exact(self):
  lookup={d['doc_id']:d for d in self.pool};self.assertTrue(all(lookup[s['doc_id']]['text'][s['start']:s['end']]==s['text'] for s in self.rows))
 def test_catalog_repeat_stable(self):self.assertEqual(self.rows,catalog(self.pool))
 def test_nonexistent_reference_rejected(self):self.assertRaises(ValueError,expand,['D99S999'],self.rows)
 def test_title_only_rejected(self):self.assertRaises(ValueError,expand,['D00S000'],self.rows)
 def test_cross_document_not_one_fact(self):self.assertRaises(ValueError,expand,['D00S001','D01S001'],self.rows)
 def test_no_generated_quote_accepted(self):
  self.raw['facts'][0]['quotes']=['made up'];ff,bad=ground(self.q,self.pool,self.p,self.raw);self.assertEqual(len(ff),2);self.assertEqual(bad[0]['reason'],'UNEXPECTED_FACT_FIELD')
 def test_partial_facts_assemble_two_alternatives(self):
  ff,bad=ground(self.q,self.pool,self.p,self.raw);cc,tr=join(self.p,ff);self.assertEqual(len(cc),2);self.assertFalse(tr)
 def test_conflict_both_sources_retained(self):
  ff,_=ground(self.q,self.pool,self.p,self.raw);out,cc,good=decide({'question':self.q,'pool':self.pool},self.p,ff,self.audit(ff));self.assertTrue(out['conflict']);self.assertEqual(len(out['selected_ids']),5)
 def test_names_cooccur_not_audit(self):
  ff,_=ground(self.q,self.pool,self.p,self.raw);a=self.audit(ff);a['facts'][0]['entailed']=False;out,cc,good=decide({'question':self.q,'pool':self.pool},self.p,ff,a);self.assertEqual(len(cc),0);self.assertFalse(out['conflict'])
 def test_audit_plan_rejection(self):
  ff,_=ground(self.q,self.pool,self.p,self.raw);a=self.audit(ff);a['plan_faithful']=False;out,cc,good=decide({'question':self.q,'pool':self.pool},self.p,ff,a);self.assertEqual(good,[])
 def test_neighbour_context_repairs_omission(self):
  self.pool[0]=doc('Book\nBlue Meadow was written by Mara Vale. She enjoyed walking. It was published later.')
  self.raw['facts'][0]['sentence_ids']=['D00S002']
  ff,_=ground(self.q,self.pool,self.p,self.raw,True);strict,_=ground(self.q,self.pool,self.p,self.raw,False)
  self.assertEqual(len(ff),3);self.assertEqual(len(strict),2);self.assertIn('D00S001',ff[0]['context_added_ids'])
 def test_context_does_not_cross_source(self):
  r=expand(['D02S001'],self.rows);self.assertTrue(all(s['doc_id']==self.pool[2]['doc_id'] for s in r['spans']))
 def test_context_does_not_invent_values(self):
  self.raw['facts'][0]['subject']='Silver Meadow';ff,bad=ground(self.q,self.pool,self.p,self.raw);self.assertEqual(len(ff),2)
 def test_entity_boundary(self):self.assertFalse(contains('Ann','Joanne died'));self.assertTrue(contains('Ann','Ann died'))
 def test_no_guessed_alias(self):
  self.raw['facts'][0]['object']='M. Vale';ff,bad=ground(self.q,self.pool,self.p,self.raw);self.assertEqual(len(ff),2)
 def test_join_does_not_cross_identities(self):
  ff,_=ground(self.q,self.pool,self.p,self.raw);ff[1]['subject']='Another Person';ff[2]['subject']='Another Person';cc,_=join(self.p,ff);self.assertEqual(cc,[])
 def test_empty_step_not_complete(self):
  ff,_=ground(self.q,self.pool,self.p,{'facts':self.raw['facts'][1:]});cc,_=join(self.p,ff);self.assertEqual(cc,[])
 def test_multi_value_not_conflict(self):
  self.p['cardinality']='multi';ff,_=ground(self.q,self.pool,self.p,self.raw);out,_,_=decide({'question':self.q,'pool':self.pool},self.p,ff,self.audit(ff));self.assertFalse(out['conflict'])
 def test_unconditional_audit_required(self):
  ff,_=ground(self.q,self.pool,self.p,self.raw);a=self.audit(ff);a['facts'][2]['unconditional']=False;out,_,_=decide({'question':self.q,'pool':self.pool},self.p,ff,a);self.assertFalse(out['conflict'])
 def test_compatible_owner_grammar_no_names(self):
  q='When did the owner of Hazel die?';p,src=compatible(q,{});self.assertTrue(validate_plan(q,p)['valid']);self.assertEqual(p['nodes'][0]['text'],'Hazel')
 def test_compatible_singer_actor_roles(self):
  q='Who stars in the video Silver Sky by the performer of Amber Dawn?';p,src=compatible(q,{});self.assertTrue(validate_plan(q,p)['valid']);self.assertEqual(len(p['steps']),3)
 def test_unsupported_grammar_keeps_generic_plan(self):
  p,src=compatible(self.q,self.p);self.assertEqual(p,self.p);self.assertEqual(src,'V15_FROZEN_FALLBACK')
 def test_bad_identity_flag_rejected(self):
  self.raw['facts'][0]['identity']='uncertain';ff,bad=ground(self.q,self.pool,self.p,self.raw);self.assertEqual(len(ff),2)
if __name__=='__main__':unittest.main()
