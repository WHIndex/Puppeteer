import unittest
from .single_chain_recovery import recover,supplemental_claims,source_sentences

def trace(docs):return {'docs':docs,'doc_ids':[f'd{i}' for i in range(len(docs))]}

class RecoveryTests(unittest.TestCase):
 def test_initials_are_not_sentence_boundaries(self):
  self.assertEqual(len(source_sentences('X was directed by John R. Doe III. It is a film.')),2)
 def test_coordinated_director_and_initials(self):
  t=trace(['Example Film\nExample Film was directed and written by John R. Doe III.',
           'John R. Doe III\nJohn R. Doe III was born in Liverpool.'])
  p=recover('Where was the director of film Example Film born?',t,{'candidate_plans':[]})
  self.assertTrue(any([e['predicate'] for e in x['branches'][0]['edges']]==['director','place_of_birth'] and x['branches'][0]['edges'][0]['object']=='John R. Doe III' for x in p['candidate_plans']))
 def test_document_occupation_is_not_query_role(self):
  t=trace(['Alex Roe (author)\nAlex Roe is married to Jane Doe.', 'Jane Doe\nJane Doe (12 March 1900 – 2 July 1980) was a writer.'])
  p=recover("When is Alex Roe (author)'s husband's birthday?",t,{'candidate_plans':[]})
  self.assertTrue(any(x['operation']['relation_chains']==[['spouse','date_of_birth']] for x in p['candidate_plans']))
 def test_no_missing_parent_invention(self):
  t=trace(['Alex Roe\nAlex Roe is an actor.', 'Jane Roe\nJane Roe was born in Liverpool.'])
  cs=supplemental_claims('Where was Alex Roe\'s father born?',t)
  self.assertFalse(any(c.predicate=='father' for c in cs))
 def test_support_span_is_exact_observed_substring(self):
  t=trace(['Demo\nDemo was directed and written by John R. Doe. It was a film.', 'John R. Doe\nJohn R. Doe was born in Liverpool.'])
  for c in supplemental_claims('Where was director born?',t):
   self.assertIn(c.source_span,t['docs'][t['doc_ids'].index(c.source_doc_id)])
 def test_existing_candidates_untouched(self):
  old={'candidate_plans':[{'operation':{'kind':'SINGLE_CHAIN','operator':'PROJECT'},'branches':[],'sentinel':'keep'}]}
  p=recover('What is X?',trace(['X\nX exists.']),old)
  self.assertEqual(p['candidate_plans'][0],old['candidate_plans'][0]);self.assertEqual(len(old['candidate_plans']),1)

if __name__=='__main__':unittest.main()
