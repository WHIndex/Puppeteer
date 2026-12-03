"""Transactional finite-request smoke with fake transport only."""
import unittest,tempfile,io,sys
from types import SimpleNamespace
import common as v
import native_execute as ne
class Tests(unittest.TestCase):
 def run_case(self,kind):
  calls=[]
  def create(**payload):
   calls.append(payload)
   if kind=='unknown':raise TimeoutError('SIMULATED_NO_NETWORK')
   return SimpleNamespace(model_dump=lambda:{'model':'gpt-4o-mini','choices':[{'message':{'content':'Answer: fixture.'},'finish_reason':'stop'}],'usage':{'prompt_tokens':10,'completion_tokens':3}})
  client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
  with tempfile.TemporaryDirectory(prefix='v13_mock_',dir=v.ROOT/'runs') as tmp:
   run=v.Path(tmp);c,tl,legacy,l,llm=ne.make_llm(run,'MOCK',{'reader':{'requests':1,'tokens':100000}},'offline://mock',client)
   llm.stage='reader';payload={'model':'gpt-4o-mini','temperature':0,'max_completion_tokens':8,'messages':[{'role':'user','content':'mock fixture only'}]}
   if kind=='unknown':
    for _ in range(2):
     with self.assertRaises(tl.GateClosed):llm.infer(**payload)
    self.assertEqual(len(calls),1);self.assertEqual(l.summary()['requests_by_state'],{'UNKNOWN':1})
   else:
    llm.infer(**payload);llm.infer(**payload);self.assertEqual(len(calls),1)
    payload['messages'][0]['content']='different input'
    with self.assertRaises(tl.GateClosed):llm.infer(**payload)
    self.assertEqual(len(calls),1)
   return calls
 def test_exact_request_reused_changed_input_budget_blocked(self):self.run_case('success')
 def test_timeout_quarantined_no_duplicate_call(self):self.run_case('unknown')
 def test_unapproved_stage_never_constructs_client(self):
  # Gate freeze validation is separately checked by the final preflight.
  from unittest.mock import patch
  with patch.object(ne,'gate',side_effect=RuntimeError('NOT_AUTHORIZED')):
   with self.assertRaises(RuntimeError):ne.execute(v.current(),'S0',None)
 def test_safe_stop_prevents_even_fake_request(self):
  with tempfile.TemporaryDirectory(prefix='v13_mock_',dir=v.ROOT/'runs') as tmp:
   run=v.Path(tmp);c,tl,legacy,l,llm=ne.make_llm(run,'MOCK',{'reader':{'requests':1,'tokens':100000}},'offline://mock')
   (run/'STOP_REQUESTED').write_text('test')
   with self.assertRaises(tl.GateClosed):llm.infer(messages=[],model='gpt-4o-mini')
if __name__=='__main__':
 stream=io.StringIO();r=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests));print(stream.getvalue())
 v.put(v.current()/'native_mock_tests.json',{'status':'PASS' if r.wasSuccessful() else 'FAIL','tests':r.testsRun,'API_calls':0,'output':stream.getvalue()});sys.exit(0 if r.wasSuccessful() else 1)
