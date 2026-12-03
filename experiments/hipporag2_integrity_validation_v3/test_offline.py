import unittest,json,tempfile,sys,subprocess
from pathlib import Path
from selector import request,validate
class Tests(unittest.TestCase):
 def setUp(self):self.pool=[{'doc_id':str(i),'rank':i,'text':f'Source {i}. River Q begins at Mountain Z.','triples':[]} for i in range(1,21)]
 def response(self,**kw):
  x={'complete_chain':True,'requirements':['origin'],'chain':[{'doc':15,'quote':'River Q begins at Mountain Z.','subject':'River Q','relation':'origin','object':'Mountain Z'}],'supporting_docs':[15]};x.update(kw);return json.dumps(x)
 def test_valid(self):
  chosen,meta=validate(self.response(),self.pool);self.assertEqual([x['rank'] for x in chosen],[1,2,3,4,15])
 def test_fabricated_quote(self):
  chosen,meta=validate(self.response(chain=[{'doc':15,'quote':'imaginary nonverbatim sentence','subject':'Q','relation':'r','object':'Z'}]),self.pool)
  self.assertEqual(chosen,self.pool[:5]);self.assertTrue(meta['status'].startswith('INVALID'))
 def test_incomplete(self):self.assertEqual(validate(self.response(complete_chain=False),self.pool)[0],self.pool[:5])
 def test_duplicate_ids(self):self.assertTrue(validate(self.response(supporting_docs=[15,15]),self.pool)[1]['status'].startswith('INVALID'))
 def test_unwitnessed_id(self):self.assertTrue(validate(self.response(supporting_docs=[20]),self.pool)[1]['status'].startswith('INVALID'))
 def test_strip_labels(self):
  for p in self.pool:p.update(gold=True,is_added=True,trust='fake')
  msg=request('Where is Q?',self.pool)['messages'][1]['content'];self.assertNotIn('gold',msg);self.assertNotIn('is_added',msg);self.assertNotIn('trust',msg)
 def test_parse_error(self):self.assertEqual(validate('not json',self.pool)[0],self.pool[:5])
 def test_model(self):self.assertEqual(request('Q',self.pool)['model'],'gpt-4o-mini')
if __name__=='__main__':unittest.main()
