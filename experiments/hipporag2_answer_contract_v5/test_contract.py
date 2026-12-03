import unittest,copy
from answer_contract import contract,apply,diagnostic
class Tests(unittest.TestCase):
 def test_types(self):
  for q,t in [('How many devices are there?','COUNT'),('What maximum load is allowed?','QUANTITY'),('When was the group established?','EVENT_TIME'),('Who played the role?','PERSON_OR_ROLE'),('Where is the source?','LOCATION_OR_DESTINATION')]:self.assertEqual(contract(q)['type'],t)
 def test_model_context_params_preserved(self):
  p={'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8192,'messages':[{'role':'user','content':'question and five docs'}]};before=copy.deepcopy(p);z,c=apply('How many?',p)
  self.assertEqual(p,before);self.assertEqual(z['messages'][:-1],p['messages']);self.assertEqual(z['model'],p['model']);self.assertIsNone(c['inferred_answer'])
 def test_no_gold_specific_constants(self):
  for name in ('PowerShare','500 mA','five unit loads','Vito','USB','Gold','2hop__'):
   self.assertNotIn(name,apply('How much?',{'messages':[]})[0]['messages'][-1]['content'])
 def test_flag_does_not_rewrite(self):
  tr={'complete_chain':True,'chosen_chain':[{'scope':{'dimension':'current'},'fact_id':'x','span':'test source'}]}
  self.assertEqual(diagnostic('3 W',tr)['status'],'QUANTITY_DIMENSION_MISMATCH');self.assertFalse(diagnostic('3 W',tr)['rewritten'])
 def test_no_incomplete_chain_claim(self):self.assertEqual(diagnostic('3 W',{'complete_chain':False})['status'],'NOT_ESTIMABLE_NO_VERIFIED_CHAIN')
if __name__=='__main__':unittest.main()
