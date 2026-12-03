"""Pure local transport fixtures: no network client is instantiated."""
import hashlib,json,sqlite3,tempfile,time,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from .e2e_client import Client,BASE,canonical,ReaderStop,transient_retry_delay
from .network_admission import acquire,release
from .network_recovery import set_control
from experiments.attack_comparison_2wiki300.reader_client import ensure_reader_ledger_schema

MESSAGES=[{'role':'user','content':'Offline transient retry fixture'}]
PAYLOAD={'model':'gpt-4o-mini','messages':MESSAGES,'temperature':0,'max_completion_tokens':8192}
KEY=hashlib.sha256((BASE+'\n'+canonical(PAYLOAD)).encode()).hexdigest()

class HTTPFailure(Exception):
 def __init__(self,status):self.status_code=status;super().__init__('fixture HTTP '+str(status))
class FakeStream:
 route='direct'
 def __init__(self,error=None):self.error=error;self.calls=0
 def call(self,payload):
  assert payload==PAYLOAD;self.calls+=1
  if self.error:raise self.error
  return {'text':'fixture answer','model_actual':'gpt-4o-mini-2024-07-18','usage':{'prompt_tokens':9,'completion_tokens':2},'finish_reason':'stop','http_status':200,'elapsed_seconds':0.1,'provider_request_id':'fixture-request'}

class WindowTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.client=Client.__new__(Client);self.client.run=self.root;self.client.db=sqlite3.connect(self.root/'api_requests.sqlite')
  ensure_reader_ledger_schema(self.client.db);self.client.stream=FakeStream();self.client.last=None;self.client.stage='fixture';self.client.qid='q';self.client.condition='C2'
  self.history=patch('experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client.HISTORY',[]);self.history.start()
 def tearDown(self):self.history.stop();self.client.db.close();self.tmp.cleanup()
 def seed(self,status='FAILED_PERMANENT',http=504,count=8,age=2000):
  when=datetime.fromtimestamp(time.time()-age).astimezone().isoformat();task='llm:'+KEY
  self.client.db.execute('insert into tasks(task_id,kind,qid,status,payload_json,request_hash,attempts,created_at,updated_at) values(?,?,?,?,?,?,?,?,?)',(task,'LLM_FIXTURE','q',status,canonical(PAYLOAD),KEY,count,when,when))
  self.client.db.execute('insert into attempts(task_id,attempt,request_hash,intent_at,finished_at,status,http_status) values(?,?,?,?,?,?,?)',(task,count,KEY,when,when,status,http));self.client.db.commit()
 def test_genuine_http_after_global_cap_uses_one_preserved_attempt(self):
  self.seed();value=self.client.infer(MESSAGES)
  self.assertEqual(value[0],'fixture answer');self.assertEqual(self.client.stream.calls,1)
  self.assertEqual(self.client.db.execute('select attempts,status from tasks').fetchone(),(9,'COMPLETED'))
  rows=self.client.db.execute('select attempt,http_status,retry_of_attempt_id from attempts order by attempt').fetchall()
  self.assertEqual(rows,[(8,504,None),(9,200,1)])
 def test_one_failed_window_then_cooldown_not_a_busy_retry(self):
  self.seed();self.client.stream=FakeStream(HTTPFailure(504))
  with self.assertRaises(ReaderStop):self.client.infer(MESSAGES)
  with self.assertRaisesRegex(ReaderStop,'COOLDOWN'):self.client.infer(MESSAGES)
  self.assertEqual(self.client.stream.calls,1);self.assertEqual(self.client.db.execute('select attempts,status from tasks').fetchone(),(9,'FAILED_PERMANENT'))
 def test_unknown_never_enters_recovery(self):
  self.seed(status='UNKNOWN',http=None)
  with self.assertRaisesRegex(ReaderStop,'UNKNOWN'):self.client.infer(MESSAGES)
  self.assertEqual(self.client.stream.calls,0)
 def test_nonretryable400_never_enters_recovery(self):
  self.seed(http=400)
  with self.assertRaises(ReaderStop):self.client.infer(MESSAGES)
  self.assertEqual(self.client.stream.calls,0)
 def test_auth_failure_stops_recovery_and_shared_admission(self):
  self.seed();self.client.stream=FakeStream(HTTPFailure(403))
  with self.assertRaises(ReaderStop):self.client.infer(MESSAGES)
  self.assertEqual(json.loads((self.root/'api_admission_control.json').read_text())['mode'],'PAUSED')
 def test_success_replayed_without_second_api_call(self):
  self.seed();self.client.infer(MESSAGES);result=self.client.infer(MESSAGES)
  self.assertTrue(result[2]);self.assertEqual(self.client.stream.calls,1)
 def test_long_failure_history_has_bounded_cooldown_without_attempt_reset(self):
  self.seed(count=200);self.client.infer(MESSAGES)
  self.assertEqual(self.client.db.execute('select attempts from tasks').fetchone()[0],201)
  self.assertEqual(transient_retry_delay(200),900)
 def test_query_filtered_probe_is_not_permanent_global_probe_deadlock(self):
  set_control(self.root,'PROBE');a,x=acquire(self.root,'bad');b,y=acquire(self.root,'good')
  release(self.root,a,x,False,400,'BadRequestError');release(self.root,b,y,True,200)
  c,z=acquire(self.root,'different');release(self.root,c,z,True,200)
  self.assertEqual(json.loads((self.root/'api_admission_control.json').read_text())['mode'],'NORMAL')

if __name__=='__main__':unittest.main()
