"""Algorithm contract tests with synthetic entities, no benchmark labels."""
import unittest
from .coverage_semantic import validated_catalog,joined_plans,legal_alternative

Q='Where was the director of film Azure Journey born?'
TRACE={'docs':['Azure Journey\nAzure Journey was directed by Mira Stone.',
 'Mira Stone\nMira Stone was born in Linden City.',
 'Leo Moss\nLeo Moss was born in Cedar Town.'],'doc_ids':['d1','d2','d3']}
def payload():
 return {'requirements':[{'kind':'SINGLE_CHAIN','operator':'PROJECT','output_type':'LOCATION','anchors':['Azure Journey'],'relation_chains':[['director','place_of_birth']]}],
  'facts':[{'subject':'Azure Journey','predicate':'director','object':'Mira Stone','doc_index':0,'quote':'Azure Journey was directed by Mira Stone.'},
   {'subject':'Mira Stone','predicate':'place_of_birth','object':'Linden City','doc_index':1,'quote':'Mira Stone was born in Linden City.'},
   {'subject':'Leo Moss','predicate':'place_of_birth','object':'Cedar Town','doc_index':2,'quote':'Leo Moss was born in Cedar Town.'}], 'aliases':[]}
class ContractTests(unittest.TestCase):
 def test_literal_valid_chain(self):
  plans,claims,audit=joined_plans(Q,TRACE,payload());self.assertEqual(len(plans),1);self.assertEqual(plans[0]['observable_clean_conclusion'],'Linden City')
 def test_fabricated_quote_rejected(self):
  x=payload();x['facts'][1]['quote']='Mira Stone was born in Another Town.'
  plans,claims,audit=joined_plans(Q,TRACE,x);self.assertEqual(plans,[]);self.assertEqual(audit['facts_rejected'][0]['reason'],'NON_LITERAL_SOURCE_QUOTE')
 def test_object_not_in_exact_quote_rejected(self):
  x=payload();x['facts'][1]['object']='Another Town'
  plans,claims,audit=joined_plans(Q,TRACE,x);self.assertEqual(plans,[]);self.assertEqual(audit['facts_rejected'][0]['reason'],'OBJECT_NOT_IN_QUOTE')
 def test_no_fuzzy_shared_first_name_binding(self):
  x=payload();x['facts'][1]['subject']='Mira Reed'
  trace={**TRACE,'docs':[TRACE['docs'][0], 'Mira Reed\nMira Reed was born in Linden City.',TRACE['docs'][2]]};x['facts'][1]['quote']='Mira Reed was born in Linden City.'
  self.assertEqual(joined_plans(Q,trace,x)[0],[])
 def test_query_distractor_anchor_rejected(self):
  x=payload();x['requirements'][0]['anchors']=['Leo Moss'];self.assertEqual(joined_plans(Q,TRACE,x)[0],[])
 def test_foreign_unobserved_alias_rejected(self):
  x=payload();x['aliases']=[{'left':'Mira Stone','right':'Mira Reed','doc_index':1,'quote':'Mira Stone was born in Linden City.'}]
  _,_,identity,_=validated_catalog(Q,TRACE,x);self.assertNotEqual(identity('Mira Stone'),identity('Mira Reed'))
 def test_observed_distinct_material_ready(self):
  plans,claims,_=joined_plans(Q,TRACE,payload());plan=legal_alternative(plans[0],Q,TRACE,claims)
  self.assertTrue(plan['alternative']['ready']);self.assertEqual(plan['alternative']['entity'],'Cedar Town')
if __name__=='__main__':unittest.main()
