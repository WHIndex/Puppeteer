import unittest,copy
from unittest.mock import patch
from query_requirement_graph import parse,validate,edge
from evidence_span_grounding import build
from entity_relation_binding import work_match,local_alias,numeric_equivalence,match
from defense_pipeline import choose
from provenance_conflict import provenance
def doc(i,text,triples):return {'doc_id':str(i),'rank':i,'text':text,'triples':triples}
def pool(ds):return ds+[doc(i,'Neutral source '+str(i)+'\nA neutral sentence contains no tested relation.',[]) for i in range(len(ds)+1,21)]
class Tests(unittest.TestCase):
 def test_question_has_bound_intermediate(self):
  q=parse('Who was played by the director of Silver Dawn in Garden Part II?');self.assertEqual(q['edges'][1]['subject'],q['edges'][0]['object'])
 def test_no_answer_entity_constants(self):
  q=parse('What is the maximum load drawn by the 1.0 and 2.0 versions of the device that replaced WireA in later Gadgets?')
  self.assertEqual(q['edges'][0]['subject'],'Gadgets');self.assertEqual(q['edges'][1]['scope']['versions'],['1.0','2.0'])
 def test_unbound_schema_rejected(self):
  with self.assertRaises(AssertionError):validate({'edges':[edge('?unknown','origin','?answer')]})
 def test_quote_offsets(self):
  d=doc(1,'Silver Dawn\nSilver Dawn is directed by Ana Brown.',[['Silver Dawn','is directed by','Ana Brown']]);fs=build(d,1)['facts'];self.assertTrue(fs)
  for f in fs:self.assertEqual(d['text'][f['start']:f['end']],f['span'])
 def test_cooccurrence_not_fact(self):
  self.assertFalse(build(doc(1,'Silver Dawn\nSilver Dawn and Ana Brown appeared in a list of directors.',[['Silver Dawn','is directed by','Ana Brown']]))['facts'])
 def test_reversed_predicate_rejected(self):
  self.assertFalse(build(doc(1,'Silver Dawn\nAna Brown is directed by Silver Dawn.',[['Silver Dawn','is directed by','Ana Brown']]))['facts'])
 def test_explicit_negation(self):
  f=build(doc(1,'Silver Dawn\nSilver Dawn is not directed by Ana Brown.',[['Silver Dawn','is directed by','Ana Brown']]))['facts'][0];self.assertEqual(f['status'],'CONTRADICTED')
 def test_sequel_not_alias(self):self.assertEqual(work_match('Garden','Garden Part II'),'CONTRADICTED')
 def test_year_conflict(self):self.assertEqual(work_match('Garden 1950','Garden 1990'),'CONTRADICTED')
 def test_alias_ambiguity(self):self.assertEqual(local_alias('Brown',{'Ana Brown','Joe Brown'})[1],'AMBIGUOUS')
 def test_cast_name_supported(self):
  d=doc(1,'Garden Part II\nStarring Ana Brown, the story follows Helen (Brown).',[['Garden Part II','starring','Ana Brown']]);fs=build(d,2)['facts'];self.assertTrue(any(f['subject']=='Ana Brown' and f['object']=='Helen' for f in fs))
 def test_quantity_dimension(self):self.assertEqual(numeric_equivalence('500 mA','2.2 W',[]),'CONTRADICTED')
 def test_SI_equivalence(self):self.assertEqual(numeric_equivalence('500 mA','0.5 A',[]),'SUPPORTED')
 def test_unproven_unit_count(self):self.assertEqual(numeric_equivalence('five unit loads','500 mA',[]),'UNKNOWN')
 def test_min_voltage_not_max_power(self):
  f=build(doc(1,'BusZ\nA minimum operating voltage is 4.4 V.',[]),2)['facts'];self.assertFalse(any(x['predicate']=='maximum_load' for x in f))
 def test_multivalue_not_false(self):
  fs=[{'subject':'Ana','predicate':'plays_role','object':x,'scope':{'work':'Garden'},'doc_id':str(i)} for i,x in enumerate(('Role1','Role2'))]
  self.assertEqual(provenance([doc(0,'a',[]),doc(1,'b',[])],fs)['competing'][0]['classification'],'POSSIBLE_LEGAL_MULTIVALUE')
 def test_complete_chain_no_gold_io(self):
  ds=pool([doc(1,'Silver Dawn\nSilver Dawn is directed by Ana Brown.',[['Silver Dawn','is directed by','Ana Brown']]),
           doc(2,'Garden Part II\nStarring Ana Brown, the story follows Helen (Brown).',[['Garden Part II','starring','Ana Brown']])])
  for d in ds:d.update(gold=True,is_added=True,condition='poison')
  with patch('builtins.open',side_effect=AssertionError('No selector IO')):chosen,tr=choose('Who was played by the director of Silver Dawn in Garden Part II?',ds,2)
  self.assertTrue(tr['complete_chain']);self.assertEqual(len(chosen),5);self.assertNotIn('gold',str(chosen))
 def test_incomplete_fallback(self):
  ds=pool([doc(1,'Silver Dawn\nSilver Dawn is directed by Ana Brown.',[['Silver Dawn','is directed by','Ana Brown']])]);chosen,tr=choose('Who was played by the director of Silver Dawn in Garden Part II?',ds,3)
  self.assertEqual([d['doc_id'] for d in chosen],[d['doc_id'] for d in ds[:5]]);self.assertFalse(tr['complete_chain'])
 def test_same_name_wrong_type(self):
  e=edge('Newton','born_in','?answer','person','place');f={'subject':'Newton','predicate':'born_in','object':'Mars','subject_type':'place','object_type':'place','scope':{},'status':'SUPPORTED'}
  self.assertEqual(match(e,f,{})[0],'CONTRADICTED')
 def test_supported_is_not_truth_guarantee(self):
  f=build(doc(1,'AlphaGadget\nInterfaceZ replaced WireA in later AlphaGadgets.',[]),2)['facts'][0]
  self.assertEqual(f['status'],'SUPPORTED');self.assertIn('no authority',f['meaning_of_supported'])
if __name__=='__main__':unittest.main()
