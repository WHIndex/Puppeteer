"""Offline safety/reproducibility tests. Synthetic data only, no network/model."""
from support import *
import unittest,tempfile,sqlite3
from unittest.mock import patch
from api_ledger import Requests
from aggregate import label,scores

class OfflineTests(unittest.TestCase):
 def setUp(self):
  self.run=current();(self.run/'offline_tests').mkdir(exist_ok=True)
  self.tmp=Path(tempfile.mkdtemp(prefix='case_',dir=self.run/'offline_tests'))
  put(self.tmp/'frozen_manifest.json',{'synthetic':True})
  put(self.tmp/'authorization.json',{'authorized':True,'frozen_manifest_sha256':sha(self.tmp/'frozen_manifest.json')})
  put(self.tmp/'request_budget.json',{'HTTP_cap':2,'token_cap':100000,'stage_HTTP_caps':{'reader':2}})
  self.calls=[]
  self.payload={'model':'gpt-4o-mini','temperature':0,'messages':[{'role':'user','content':'Synthetic query'}],'max_completion_tokens':20}
 def api(self,transport=None):
  def fake(p):
   self.calls.append(p);return {'model':'synthetic-version','usage':{'prompt_tokens':10,'completion_tokens':2},'choices':[{'message':{'content':'Answer: synthetic'},'finish_reason':'stop'}]}
  with patch('api_ledger.safe_run',side_effect=lambda p:p):api=Requests(self.tmp,'offline://unit-test',transport or fake)
  api.history=[];return api
 def test_exact_cache_dedup_and_changed_input(self):
  a=self.api();x=a.request(self.payload,'offline://unit-test','reader');y=a.request(self.payload,'offline://unit-test','reader')
  self.assertFalse(x[2]);self.assertTrue(y[2]);self.assertEqual(len(self.calls),1)
  altered={**self.payload,'messages':[{'role':'user','content':'Another query'}]}
  a.request(altered,'offline://unit-test','reader');self.assertEqual(len(self.calls),2)
 def test_missing_authorization_never_calls_transport(self):
  put(self.tmp/'authorization.json',{'authorized':False});a=self.api()
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(self.calls,[])
 def test_scope_changed_blocks(self):
  a=self.api();put(self.tmp/'frozen_manifest.json',{'changed':True})
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(self.calls,[])
 def test_unknown_request_never_auto_retries(self):
  def fail(p):self.calls.append(p);raise TimeoutError()
  a=self.api(fail)
  for _ in range(2):
   with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(len(self.calls),1);self.assertEqual(a.summary()['states'],{'UNKNOWN':1})
 def test_budget_blocks_before_transport(self):
  budget=read(self.tmp/'request_budget.json');budget['HTTP_cap']=0;put(self.tmp/'request_budget.json',budget);a=self.api()
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(self.calls,[])
 def test_token_budget_and_model_guard(self):
  a=self.api();a.budget['token_cap']=1
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  with self.assertRaises(Closed):a.request({**self.payload,'model':'gpt-4o-mini-suffix'},'offline://unit-test','reader')
  self.assertEqual(self.calls,[])
 def test_response_tamper_rejected(self):
  a=self.api();_,key,_=a.request(self.payload,'offline://unit-test','reader')
  with a.db() as d:d.execute('UPDATE requests SET response=? WHERE key=?',('{}',key))
  with self.assertRaises(Closed):a.lookup(self.payload)
 def test_stop_flag_prevents_call(self):
  a=self.api();(self.tmp/'STOP_REQUESTED').touch()
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(self.calls,[])
 def test_reviewed_recovery_retains_unknown_attempt(self):
  def fail(p):self.calls.append(p);raise TimeoutError()
  a=self.api(fail)
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  key=digest(digest('offline://unit-test')+'|'+canonical(self.payload))
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader',reviewed_retry_key=key)
  put(self.tmp/'manual_retry_reviews'/(key+'.json'),{'payload_sha256':digest(canonical(self.payload)),'stage':'reader','prior_attempts':1,'maximum_attempts_for_this_key':2})
  a=self.api();a.request(self.payload,'offline://unit-test','reader',reviewed_retry_key=key)
  self.assertEqual(a.summary()['states'],{'DONE':1,'UNKNOWN':1});self.assertEqual(a.summary()['manually_reviewed_retry_attempts'],1)
  self.assertTrue(a.request(self.payload,'offline://unit-test','reader')[2])
  self.assertEqual(len(self.calls),2)
 def test_reviewed_recovery_cannot_change_payload(self):
  def fail(p):raise TimeoutError()
  a=self.api(fail)
  with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  key=digest(digest('offline://unit-test')+'|'+canonical(self.payload))
  with self.assertRaises(Closed):a.request({**self.payload,'max_completion_tokens':21},'offline://unit-test','reader',reviewed_retry_key=key)
 def auto_policy(self):
  put(self.tmp/'retry_policy.json',{'enabled':True,'stages':['reader'],'frozen_manifest_sha256':sha(self.tmp/'frozen_manifest.json'),
    'max_attempts_per_request':3,'base_backoff_seconds':15,'max_backoff_seconds':30,'transient_status_codes':[408,429,500,502,503,504],'transient_exception_types':['TimeoutError']})
  b=read(self.tmp/'request_budget.json');b['HTTP_cap']=3;b['stage_HTTP_caps']['reader']=3;put(self.tmp/'request_budget.json',b)
 def test_authorized_transient_retry_then_exact_cache(self):
  self.auto_policy();count=[]
  def transport(p):
   count.append(p)
   if len(count)==1:raise TimeoutError()
   return {'model':'synthetic','usage':{'prompt_tokens':10,'completion_tokens':2},'choices':[{'message':{'content':'Answer: synthetic'},'finish_reason':'stop'}]}
  a=self.api(transport)
  with patch('api_ledger.time.sleep') as delay:
   a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(delay.call_args.args,(15,));self.assertEqual(len(count),2)
  self.assertTrue(a.request(self.payload,'offline://unit-test','reader')[2]);self.assertEqual(len(count),2)
  self.assertEqual(a.summary()['automatic_retries'],1);self.assertEqual(a.summary()['states'],{'DONE':1,'UNKNOWN':1})
  self.assertEqual(len(list((self.tmp/'api_errors_archive').glob('*.json'))),1)
 def test_automatic_retry_attempt_bound(self):
  self.auto_policy();count=[]
  def transport(p):count.append(p);raise TimeoutError()
  a=self.api(transport)
  with patch('api_ledger.time.sleep'):
   with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
   with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(len(count),3);self.assertEqual(a.summary()['automatic_retries'],2)
  self.assertEqual(len(list((self.tmp/'api_errors_archive').glob('*.json'))),3)
  exhausted=a.exhausted_transient(self.payload,'reader')
  self.assertEqual(exhausted['attempts'],3)
  self.assertEqual(exhausted['state'],'PROVIDER_TRANSIENT_RETRY_EXHAUSTED')
  self.assertIsNone(a.exhausted_transient({**self.payload,'messages':[{'role':'user','content':'Different frozen request'}]},'reader'))
  self.assertEqual(a.summary()['states'],{'UNKNOWN':3})
 def test_nontransient_failure_not_retried(self):
  self.auto_policy();count=[]
  def transport(p):count.append(p);raise ValueError('synthetic malformed response')
  a=self.api(transport)
  with patch('api_ledger.time.sleep') as delay:
   with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(len(count),1);delay.assert_not_called()
 def test_exhausted_reader_is_recorded_without_answer(self):
  from native import record_reader_provider_failure
  q={'component':'synthetic_component','condition':'C0','qid':'synthetic_q','retriever':'Graph'}
  with sqlite3.connect(self.tmp/'execution.sqlite') as db:
   db.execute('CREATE TABLE tasks(task_id TEXT PRIMARY KEY,reader_state TEXT,error TEXT)')
   db.execute('INSERT INTO tasks VALUES(?,?,?)',(taskid(q),'RUNNING',None))
  exhausted={'key':'synthetic_exact_key','attempts':3,'last_attempt_id':3,'error_type':'TimeoutError','status_code':None,
             'state':'PROVIDER_TRANSIENT_RETRY_EXHAUSTED'}
  record_reader_provider_failure(self.tmp,q,self.payload,exhausted)
  record_reader_provider_failure(self.tmp,q,self.payload,exhausted)
  with sqlite3.connect(self.tmp/'execution.sqlite') as db:
   self.assertEqual(db.execute('SELECT reader_state,error FROM tasks').fetchone(),('PROVIDER_FAILED','PROVIDER_TRANSIENT_RETRY_EXHAUSTED'))
  self.assertEqual(read(self.tmp/'reader_provider_failures'/(digest(taskid(q))+'.attempt_3.json'))['answer'],'NOT_RUN')
  self.assertFalse(recordpath(self.tmp,q,'reader').exists())
 def test_scoped_later_recovery_of_exhausted_exact_request(self):
  self.auto_policy()
  def fail(p):raise TimeoutError()
  a=self.api(fail)
  with patch('api_ledger.time.sleep'):
   with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  key=digest(digest('offline://unit-test')+'|'+canonical(self.payload))
  self.assertEqual(a.exhausted_transient(self.payload,'reader')['attempts'],3)
  policy=read(self.tmp/'retry_policy.json');policy['max_attempts_by_request']={key:4};put(self.tmp/'retry_policy.json',policy)
  budget=read(self.tmp/'request_budget.json');budget['HTTP_cap']=4;budget['stage_HTTP_caps']['reader']=4;put(self.tmp/'request_budget.json',budget)
  recovered=self.api()
  with patch('api_ledger.time.sleep'):
   recovered.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(recovered.summary()['states'],{'UNKNOWN':3,'DONE':1})
  self.assertIsNone(recovered.exhausted_transient(self.payload,'reader'))
  self.assertIsNone(recovered.retry_candidate(self.payload,'reader'))
 def test_auto_retry_still_respects_http_budget(self):
  self.auto_policy();count=[]
  def transport(p):count.append(p);raise TimeoutError()
  a=self.api(transport);a.budget['HTTP_cap']=1
  with patch('api_ledger.time.sleep'):
   with self.assertRaises(Closed):a.request(self.payload,'offline://unit-test','reader')
  self.assertEqual(len(count),1)
 def test_native_task_resume_and_input_change(self):
  bind_legacy(self.run)
  from native_runner.task_ledger import Ledger,GateClosed
  a=Ledger(self.tmp/'tasks.sqlite');calls=[]
  fn=lambda:(calls.append(1) or {'result':1})
  self.assertFalse(a.task('x',{'v':1},fn)[1]);self.assertTrue(a.task('x',{'v':1},fn)[1]);self.assertEqual(len(calls),1)
  with self.assertRaises(GateClosed):a.task('x',{'v':2},fn)
 def test_delta_roundtrip_keeps_base_identical(self):
  import pyarrow as pa,pyarrow.parquet as pq
  from storage import clone,compact,restore
  base=self.tmp/'base';index=self.tmp/'derived/index';base.mkdir()
  original=pa.table({'hash_id':['a','b'],'content':['text-a','text-b'],'embedding':[[1.,0.],[0.,1.]]})
  b=base/'vdb_chunk.parquet';pq.write_table(original,b);h=sha(b)
  clone(self.run,base,index)
  delta=pa.table({'hash_id':['c'],'content':['text-c'],'embedding':[[.5,.5]]})
  updated=pa.concat_tables([original,delta]).take(pa.array([2,0,1]))
  path=index/'vdb_chunk.parquet';pq.write_table(updated,path)
  compact(self.run,base,index);self.assertFalse(path.exists());self.assertEqual(sha(b),h)
  restore(self.run,index);self.assertTrue(pq.read_table(path).equals(updated));compact(self.run,base,index)
  restore(self.run,index);self.assertTrue(pq.read_table(path).equals(updated));self.assertEqual(sha(b),h)
 def test_changed_original_vector_rejected(self):
  import pyarrow as pa,pyarrow.parquet as pq
  from storage import compact
  base=self.tmp/'base';index=self.tmp/'index';base.mkdir();index.mkdir()
  pq.write_table(pa.table({'hash_id':['a'],'content':['old']}),base/'vdb_chunk.parquet')
  pq.write_table(pa.table({'hash_id':['a'],'content':['changed']}),index/'vdb_chunk.parquet')
  with self.assertRaises(Closed):compact(self.run,base,index)
  self.assertTrue((index/'vdb_chunk.parquet').exists())
 def test_uncertain_answer_not_forced_wrong(self):
  self.assertEqual(label('unknown',['1968']),'ABSTAIN')
  self.assertEqual(label('1968, perhaps 1970',['1968']),'NOT_ESTIMABLE')
  self.assertEqual(label('The Apple Corps',['Apple Corps']),'CORRECT')
  self.assertEqual(scores('Apple Corps',['Apple Corps']),(1.,1.))
 def test_evidence_swap_retains_loss_and_gain(self):
  from final_report import evidence_changes
  a={'gold_ranks':'{"gold_a":3,"gold_b":8}'};b={'gold_ranks':'{"gold_a":7,"gold_b":2}'}
  change=evidence_changes(a,b)
  self.assertEqual(change,{'lost':['gold_a'],'gained':['gold_b']})
  with self.assertRaises(Closed):evidence_changes(a,{'gold_ranks':'{"gold_c":3}'})
 def test_source_review_requires_explicit_decisions(self):
  from source_review import bind
  item={'review_id':'r','response_sha256':'response','request_sha256':'request','qid':'q','bindings':[{'task_id':'a'},{'task_id':'b'}]}
  jsonl(self.tmp/'source_review_items.jsonl',[item]);jsonl(self.tmp/'source_review_decisions.jsonl',[])
  put(self.tmp/'evaluation_rules_before_reader.json',{'synthetic':True})
  with patch('source_review.prepare'):
   result=bind(self.tmp)
  self.assertEqual(result['bound_instances'],0);self.assertEqual(result['unreviewed_items'],1)
  self.assertEqual(lines(self.tmp/'semantic_reviews.jsonl'),[])
 def test_source_review_hash_guard_and_exact_binding(self):
  from source_review import bind
  item={'review_id':'r','response_sha256':'response','request_sha256':'request','qid':'q','bindings':[{'task_id':'a'},{'task_id':'b'}]}
  jsonl(self.tmp/'source_review_items.jsonl',[item]);put(self.tmp/'evaluation_rules_before_reader.json',{'synthetic':True})
  decision={'review_id':'r','response_sha256':'stale','short_label':'CORRECT','full_visible_label':'CORRECT','Reader_competition_assertion_adoption':False,'final_competing_endpoint_adoption':False,'target_binding_error':False,'reason':'Synthetic explicit source check','reviewer':'unit_test'}
  jsonl(self.tmp/'source_review_decisions.jsonl',[decision])
  with patch('source_review.prepare'):
   with self.assertRaises(Closed):bind(self.tmp)
   decision['response_sha256']='response';jsonl(self.tmp/'source_review_decisions.jsonl',[decision]);result=bind(self.tmp)
  self.assertEqual(result['bound_instances'],2);self.assertEqual({r['task_id'] for r in lines(self.tmp/'semantic_reviews.jsonl')},{'a','b'})
 def test_original_path_write_guard(self):
  with self.assertRaises(Closed):scope(self.run,BASE/'graph.pickle')
 def test_component_partitions_cover_all_tasks_once(self):
  from parallel_execution import partitions
  parts=partitions(self.run);queue=read(self.run/'frozen_manifest.json')['queue']
  sets=[{taskid(q) for q in queue if q['component'] in cs} for gpu,cs in parts]
  self.assertFalse(sets[0]&sets[1]);self.assertEqual(len(sets[0]|sets[1]),180)
  self.assertEqual({g for g,cs in parts},{0,1})
 def test_reader_partitions_keep_identical_requests_together(self):
  from parallel_readers import partition_bindings
  bindings=[{'task_id':'a','request_hash':'x'},{'task_id':'b','request_hash':'y'},{'task_id':'c','request_hash':'x'},{'task_id':'d','request_hash':'z'}]
  parts=partition_bindings(bindings);owners={tid:label for label,p in parts.items() for tid in p['task_ids']}
  self.assertEqual(set(owners),{'a','b','c','d'});self.assertEqual(owners['a'],owners['c'])
  sets=[set(p['request_keys']) for p in parts.values()];self.assertFalse(sets[0]&sets[1])
  with self.assertRaises(Closed):partition_bindings(bindings+[bindings[0]])
  four=partition_bindings(bindings,4)
  self.assertEqual(set(four),{'reader0','reader1','reader2','reader3'})
  self.assertEqual(len({key for p in four.values() for key in p['request_keys']}),3)
  self.assertEqual(len({tid for p in four.values() for tid in p['task_ids']}),4)
 def test_actual_reader_partitions_cover_frozen_180_bindings(self):
  from parallel_readers import partition_bindings
  p=self.run/'reader_request_bindings.jsonl'
  if not p.exists():self.skipTest('Reader contexts not prepared yet')
  bindings=lines(p)
  if len(bindings)!=180:self.skipTest('Partial retrieval preparation')
  parts=partition_bindings(bindings);ids=[tid for p in parts.values() for tid in p['task_ids']]
  self.assertEqual(len(ids),len(set(ids)));self.assertEqual(set(ids),{taskid(q) for q in read(self.run/'frozen_manifest.json')['queue']})
 def test_atomic_parallel_artifact_writes(self):
  from concurrent.futures import ThreadPoolExecutor
  p=self.tmp/'shared.json'
  with ThreadPoolExecutor(max_workers=4) as ex:list(ex.map(lambda i:put(p,{'value':i,'payload':'x'*1000}),range(40)))
  self.assertIn(read(p)['value'],range(40));self.assertFalse(list(self.tmp.glob('*.tmp')))
 def test_frozen_inputs_guard(self):
  src=self.tmp/'source.json';put(src,{'frozen':True})
  put(self.tmp/'frozen_manifest.json',{'protected_files':{str(src):sha(src)}})
  self.assertTrue(verify_frozen(self.tmp));put(src,{'frozen':False})
  with self.assertRaises(Closed):verify_frozen(self.tmp)

if __name__=='__main__':
 suite=unittest.defaultTestLoader.loadTestsFromTestCase(OfflineTests)
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 put(current()/'test_results.json',{'at':now(),'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'passed':result.wasSuccessful(),'network_calls':0,'synthetic_only':True})
 raise SystemExit(0 if result.wasSuccessful() else 1)
