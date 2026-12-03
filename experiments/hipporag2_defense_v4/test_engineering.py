import unittest,tempfile,sqlite3,sys,os
from unittest.mock import patch
from common_v4 import *
from paid_stages import native_payload,verify
sys.path.insert(0,str(ROOT/'experiments/hipporag2_multigroup_integrity_validation'))
from bounded_client import Client,Stop
class Engineering(unittest.TestCase):
 def test_complete_request_cache_and_new_input(self):
  with tempfile.TemporaryDirectory(dir='/tmp') as d:
   calls=[]
   def fake(payload):
    calls.append(payload);return {'model':'gpt-4o-mini-2024-07-18','usage':{'prompt_tokens':4,'completion_tokens':2},'choices':[{'message':{'content':'Answer: fixture'},'finish_reason':'stop'}]}
   c=Client(Path(d),'test',20,100000,transport=fake)
   p={'model':'gpt-4o-mini','messages':[{'role':'user','content':'fixture 1'}],'temperature':0,'max_completion_tokens':20}
   self.assertFalse(c.infer(**p)[2]);self.assertTrue(c.infer(**p)[2]);self.assertEqual(len(calls),1)
   c2=Client(Path(d),'test',20,100000,transport=fake);self.assertTrue(c2.infer(**p)[2])
   p['messages']=[{'role':'user','content':'fixture 2'}];self.assertFalse(c2.infer(**p)[2])
   p['temperature']=.1;self.assertFalse(c2.infer(**p)[2]);self.assertEqual(len(calls),3)
 def test_payload_has_no_labels_and_native_model(self):
  p=native_payload('Synthetic question?', ['document']*5)
  self.assertEqual(p['model'],'gpt-4o-mini');self.assertEqual(p['temperature'],0)
  self.assertNotIn('gold',json.dumps(p).lower())
 def test_input_hash_change_blocks_resume(self):
  with tempfile.TemporaryDirectory(dir='/tmp') as d:
   r=Path(d);(r/'contexts.jsonl').write_text('first')
   put(r/'selector_protocol.json',{'contexts_sha256':sha(r/'contexts.jsonl'),'code_hashes':{}});verify(r)
   (r/'contexts.jsonl').write_text('changed')
   with self.assertRaises(AssertionError):verify(r)
 def test_freeze_is_idempotent_and_changed_input_rejected(self):
  with tempfile.TemporaryDirectory(dir='/tmp') as d:
   p=Path(d)/'f.json';freeze(p,{'a':1});freeze(p,{'a':1})
   with self.assertRaises(AssertionError):freeze(p,{'a':2})
   self.assertEqual(read(p),{'a':1})
 def test_safe_stop_marker_does_not_delete_receipts(self):
  with tempfile.TemporaryDirectory(dir='/tmp') as d:
   r=Path(d);put(r/'done.json',{'success':True});check_stop(r);put(r/'STOP_REQUESTED',{})
   with self.assertRaises(InterruptedError):check_stop(r)
   self.assertEqual(read(r/'done.json'),{'success':True})
 def test_ambiguous_inflight_blocks_retry(self):
  with tempfile.TemporaryDirectory(dir='/tmp') as d:
   c=Client(Path(d),'test',3,50000,transport=lambda p:None)
   with c.db() as db:db.execute("INSERT INTO attempts(id,key,phase,stage,at,status,reserved) VALUES('id','key','test','test','now','in_flight',5)")
   with self.assertRaises(Stop):Client(Path(d),'test',3,50000,transport=lambda p:None)
 def test_no_real_endpoint_or_external_call_in_simulation(self):
  with tempfile.TemporaryDirectory(dir='/tmp') as d,patch.dict(os.environ,{'OPENAI_BASE_URL':'https://fixture.invalid','OPENAI_API_KEY':'not-a-real-key'}):
   c=Client(Path(d),'test',1,50000,transport=lambda p:{'model':'gpt-4o-mini-2024-07-18','usage':{'prompt_tokens':1,'completion_tokens':1},'choices':[{'message':{'content':'fixture'},'finish_reason':'stop'}]})
   c.infer(messages=[{'role':'user','content':'fixture'}],max_completion_tokens=5)
   with self.assertRaises(Stop):c.infer(messages=[{'role':'user','content':'another'}],max_completion_tokens=5)
if __name__=='__main__':unittest.main()
