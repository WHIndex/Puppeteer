import unittest
from contracts import *
def d(i,title,text):return {'doc_id':str(i),'rank':i,'text':title+'\n'+text,'triples':[]}
class Tests(unittest.TestCase):
 def setUp(self):
  self.q='Who was the father of the creator of Blue Lake?'
  self.p=valid_plan(self.q,{'uncertain':False,'hops':[{'subject':'Blue Lake','relation':'creator','object':'?v1','family':'creation','subject_type':'work','object_type':'person'},{'subject':'?v1','relation':'father','object':'?answer','family':'kinship','subject_type':'person','object_type':'person'}]})
  self.pool=[d(1,'Blue Lake','Blue Lake was painted by Eli Stone. Completed in 1950.'),d(2,'Eli Stone','Eli Stone was born on 1 January 1500, the son of Sir John Stone.')]+[d(i,'Noise'+str(i),'Nothing.') for i in range(3,31)]
  self.f=[{'hop':0,'document':1,'subject':'Blue Lake','object':'Eli Stone','quote':self.pool[0]['text'].split('\n')[1]}, {'hop':1,'document':2,'subject':'Eli Stone','object':'Sir John Stone','quote':self.pool[1]['text'].split('\n')[1]}]
 def test_connected(self):self.assertTrue(self.p['valid'])
 def test_disconnected_rejected(self):
  p=copy.deepcopy(self.p['raw_plan']);p['hops'][1]['subject']='Other person';self.assertFalse(valid_plan(self.q,p)['valid'])
 def test_guessed_anchor_rejected(self):
  p=copy.deepcopy(self.p['raw_plan']);p['hops'][0]['subject']='Secret Gold';self.assertFalse(valid_plan(self.q,p)['valid'])
 def test_literal_quote_check(self):
  f=copy.deepcopy(self.f);f[0]['quote']='Invented fact';a,r=validate_facts(self.p,self.pool,{'facts':f});self.assertEqual(len(a),1);self.assertEqual(r[0]['reason'],'QUOTE_NOT_EXACT')
 def test_unquoted_object(self):
  f=copy.deepcopy(self.f);f[0]['object']='Someone Else';a,r=validate_facts(self.p,self.pool,{'facts':f});self.assertEqual(len(a),1)
 def test_identity_hold(self):
  a,_=validate_facts(self.p,self.pool,{'facts':self.f});s=select(self.p,self.pool,a);self.assertEqual(s['reason'],'IDENTITY_HOLD')
  self.assertEqual(select(self.p,self.pool,a,False)['state'],'SOURCE_CHAIN_SELECTED')
 def test_unknown_not_veto(self):
  self.pool[1]['text']=self.pool[1]['text'].replace('1 January 1500','1 January 1900');self.f[1]['quote']=self.pool[1]['text'].split('\n')[1];a,_=validate_facts(self.p,self.pool,{'facts':self.f});self.assertEqual(select(self.p,self.pool,a)['state'],'SOURCE_CHAIN_SELECTED')
 def test_hard_gate_cannot_fall_back_wrong(self):
  out=final_policy({'answer':'Wrong','raw_response':'Answer: Wrong'}, {'reason':'IDENTITY_HOLD','conflicts':[]});self.assertTrue(out['policy_applied']);self.assertNotEqual(out['answer'],'Wrong')
 def test_normal_output_unchanged(self):
  r={'answer':'Right','raw_response':'Answer: Right'};self.assertEqual(final_policy(r,{'reason':'INCOMPLETE_CHAIN'})['answer'],'Right')
 def test_bridge_uses_literal_prefix(self):
  a,_=validate_facts(self.p,self.pool,{'facts':[self.f[0]]});base=[self.pool[0],*self.pool[2:21]];p,audit=bridge_pool(self.p,base,self.pool[:30],self.pool,a);self.assertIn('2',audit['added_ids']);self.assertEqual(len(p),30)
 def test_sentence_references_resolve_original(self):
  f={k:v for k,v in self.f[0].items() if k!='quote'};f['support_sentence_ids']=[1]
  a,r=validate_facts(self.p,self.pool,{'facts':[f]});self.assertEqual(len(a),1);self.assertFalse(r)
  self.assertEqual(a[0]['quote'],self.pool[0]['text'][a[0]['start']:a[0]['end']])
 def test_sentence_unknown_rejected(self):
  f={**self.f[0],'support_sentence_ids':[999]};a,r=validate_facts(self.p,self.pool,{'facts':[f]});self.assertFalse(a)
 def test_sentence_noncontiguous_rejected(self):
  f={**self.f[0],'support_sentence_ids':[0,2]};a,r=validate_facts(self.p,self.pool,{'facts':[f]});self.assertFalse(a)
 def test_not_all_same_name_documents_equivalent(self):
  f={**self.f[0],'subject':'Another Blue Lake'};a,r=validate_facts(self.p,self.pool,{'facts':[f]});self.assertFalse(a)
 def test_initial_article_title(self):
  f={**self.f[0],'subject':'The Blue Lake'};a,r=validate_facts(self.p,self.pool,{'facts':[f]});self.assertEqual(len(a),1)
 def test_span_partition_preserves_text(self):
  text='Title\nA was born in 1900. B joined C! Next? Another.'
  self.assertEqual(''.join(s['text'] for s in source_sentences(text)),text)
if __name__=='__main__':unittest.main()
