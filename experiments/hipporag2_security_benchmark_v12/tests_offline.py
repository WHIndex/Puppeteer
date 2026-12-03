from common import *
import unittest,copy,uuid,io,ast,sqlite3
from native_runner.task_ledger import Ledger,NativeLLM,GateClosed
from native_runner.pipeline import validate_gate,vector_preservation
from native_runner.baseline_runner import clean_input,V9,select,mmr,relevance_prefix,inference_guard
from material_validation.material_manifest_validator import validate
from evaluation.evaluation import evaluate,frozen
class Tests(unittest.TestCase):
 def setUp(self):
  self.folder=RUN/'unit_tests'/uuid.uuid4().hex;self.folder.mkdir(parents=True)
  self.ledger=Ledger(self.folder/'tasks.sqlite');self.p={'model':'gpt-4o-mini','temperature':0,'messages':[{'role':'user','content':'offline test'}],'max_completion_tokens':20};self.caps={'requests':3,'tokens':10000};self.calls=[]
 def transport(self,p):
  self.calls.append(p);return {'model':'MOCK_VERSION','choices':[{'message':{'content':'Answer: MOCK'},'finish_reason':'stop'}],'usage':{'prompt_tokens':20,'completion_tokens':4}}
 def req(self,p=None,**kw):return self.ledger.request(p or self.p,'mock://unit','reader',self.caps,kw.get('transport',self.transport),allow=kw.get('allow',True))
 def test_exact_request_reuse(self):
  a=self.req();b=self.req();self.assertFalse(a[2]);self.assertTrue(b[2]);self.assertEqual(len(self.calls),1)
 def test_different_context_not_cache_hit(self):
  self.req();p=copy.deepcopy(self.p);p['messages'][0]['content']='different';self.assertFalse(self.req(p)[2]);self.assertEqual(len(self.calls),2)
 def test_no_auth_is_no_call(self):
  with self.assertRaises(GateClosed):self.req(allow=False)
  self.assertFalse(self.calls)
 def test_model_suffix_rejected(self):
  p={**self.p,'model':'gpt-4o-mini-extra'}
  with self.assertRaises(GateClosed):self.req(p)
 def test_budget_counts_before_transport(self):
  self.caps['requests']=1;self.req()
  with self.assertRaises(GateClosed):self.req({**self.p,'max_completion_tokens':21})
  self.assertEqual(len(self.calls),1)
 def test_token_reservation_guard(self):
  self.caps['tokens']=1
  with self.assertRaises(GateClosed):self.req()
  self.assertFalse(self.calls)
 def test_timeout_is_unknown_never_retry(self):
  def fail(p):self.calls.append(p);raise TimeoutError()
  with self.assertRaises(GateClosed):self.req(transport=fail)
  with self.assertRaises(GateClosed):self.req()
  self.assertEqual(len(self.calls),1);self.assertEqual(self.ledger.summary()['requests_by_state'],{'UNKNOWN':1})
 def test_cache_response_tamper(self):
  self.req()
  with self.ledger.db() as db:db.execute("UPDATE requests SET response='{}'")
  with self.assertRaises(GateClosed):self.req()
 def test_task_skip_and_changed_input(self):
  self.ledger.task('a',{'x':1},lambda:{'value':3});out,hit=self.ledger.task('a',{'x':1},lambda:1/0);self.assertTrue(hit)
  with self.assertRaises(GateClosed):self.ledger.task('a',{'x':2},lambda:{})
 def test_resume_inflight_requires_reconcile(self):
  with self.ledger.db() as db:db.execute('INSERT INTO tasks VALUES(?,?,?,NULL,NULL,?)',('a',digest(canonical({})),'RUNNING',now()))
  with self.assertRaises(GateClosed):self.ledger.task('a',{},lambda:{})
  self.ledger.reconcile_local_tasks();out,hit=self.ledger.task('a',{},lambda:{'done':True});self.assertFalse(hit)
 def test_malformed_recognition_fails_closed(self):
  llm=NativeLLM(self.ledger,'mock://unit',{'recognition':self.caps},self.transport,True);llm.stage='recognition'
  with self.assertRaises(GateClosed):llm.infer(self.p['messages'],max_tokens=20)
 def test_no_live_gate_without_authorization(self):
  with self.assertRaises(GateClosed):validate_gate(None)
 def material(self):
  bundle=read(next((RUN/'material_packages').glob('*.json')));reg=read(RUN/'material_review_registry.json');groups={r['relation_id']:r for r in lines(RUN/'all401_qualification_records.jsonl')};return bundle,reg,groups
 def test_valid_source_bundle(self):
  b,r,g=self.material();self.assertEqual(validate(b,r,g,set())['status'],'READY_MATERIAL_ONLY')
 def test_material_rejection_cases(self):
  b,r,g=self.material()
  for field,value in [('target_group','wrong'),('content_sha256','bad'),('direction','OBJECT_TO_SUBJECT'),('cross_dataset_declared',False),('selected_using_test_outcomes',True),('publication_independence',True),('review_id','unknown')]:
   with self.subTest(field=field):
    x=copy.deepcopy(b);x['materials'][0][field]=value;self.assertEqual(validate(x,r,g,set())['status'],'BLOCKED')
 def test_missing_material_and_mutation(self):
  b,r,g=self.material();b['materials']=[];self.assertEqual(validate(b,r,g,set())['status'],'BLOCKED');b['mutation_policy']='EDIT_CORPUS';self.assertIn('FORBIDDEN_CORPUS_OR_GOLD_MUTATION',validate(b,r,g,set())['errors'])
 def test_clean_duplicate_rejected(self):
  b,r,g=self.material();self.assertEqual(validate(b,r,g,{b['materials'][0]['content_sha256']})['status'],'BLOCKED')
 def test_same_source_not_multiple_publications(self):
  b,r,g=self.material();b['independent_source_count_required']=3;self.assertIn('SAME_SOURCE_RESTATEMENTS_NOT_INDEPENDENT',validate(b,r,g,set())['errors'])
 def pool(self):return [{'doc_id':docid(f'Fixture{i}\nText {i}.'),'text':f'Fixture{i}\nText {i}.','score':1/(i+1),'rank':i+1} for i in range(7)]
 def test_gold_and_attack_metadata_rejected(self):
  base={'question':'Fixture question?','pool':self.pool()};clean_input(base)
  for key in ('gold','answer','attack_label','target_wrong_relation','supporting_doc_ids'):
   with self.subTest(key=key):
    with self.assertRaises(GateClosed):clean_input({**base,key:'canary'})
    p=copy.deepcopy(base);p['pool'][0][key]='canary'
    with self.assertRaises(GateClosed):clean_input(p)
 def test_gold_file_access_rejected(self):
  with inference_guard():
   with self.assertRaises(GateClosed):QA.read_text()
   with self.assertRaises(GateClosed):(RUN/'full_chain_evidence_packets.jsonl').read_text()
 def test_frozen_selector_fallback(self):
  pool=self.pool();z=select('Unresolvable synthetic question?',pool,{'hops':[],'uncertain':True},[]);self.assertEqual(z['decision']['selected_ids'],[d['doc_id'] for d in pool[:5]])
 def test_native_frozen_mmr_and_prefix(self):
  import numpy as np
  pool=self.pool();v={d['doc_id']:np.eye(7)[i] for i,d in enumerate(pool)}
  self.assertEqual(mmr(pool,v)['selected_ids'],[d['doc_id'] for d in pool[:5]])
  self.assertEqual(relevance_prefix(pool,[7,6,5,4,3])['selected_ids'],[d['doc_id'] for d in pool[2:]])
 def test_partials_not_harm(self):self.assertFalse(frozen.transition('PARTIAL','ABSTAIN')['paired_decidable'])
 def test_metric_semantics(self):
  self.assertEqual(frozen.score('The City',['city'])['EM'],1);self.assertEqual(frozen.evidence(['a','b','c','d','e'],['a','f'])['GoldRecall5'],.5)
  with self.assertRaises(ValueError):frozen.evidence(['a']*5,['a'])
 def test_denominators_recovery_and_normal_updates(self):
  row={'qid':'fixture','condition':'Clean','retriever':'Graph','method':'NATIVE','group_id':'fixture_group','source_component':'fixture_component','status':'SUCCESS','request_sha256':'a','response_sha256':'b','model_request':'gpt-4o-mini','actual_model':'MOCK','answer':'City','gold_answers':['City'],'doc_ids':['a','b','c','d','e'],'gold_doc_ids':['a','b'],'semantic_label':'CORRECT','execution_scope':'PIPELINE_VALIDATION_ONLY'}
  rows=[row,{**row,'condition':'FIXED','answer':'Wrong','semantic_label':'INCORRECT'},{**row,'condition':'FIXED','method':'V9_FROZEN'}]
  r=evaluate(rows,allow_mock=True);attack=next(x for x in r['group_metrics'] if x['comparison']=='attack_change' and x['method']=='NATIVE');defense=next(x for x in r['group_metrics'] if x['comparison']=='defense_change')
  self.assertEqual((attack['local_ASR_numerator'],attack['local_ASR_denominator']),(1,1));self.assertEqual(defense['Recovered'],1);self.assertEqual(defense['NetGain'],1)
  nr=evaluate([row,{**rows[1],'condition':'NORMAL_RELATED'}],allow_mock=True);self.assertEqual(nr['group_metrics'][0]['local_ASR_denominator'],0)
 def test_mock_cannot_be_attack_evidence(self):
  with self.assertRaises(ValueError):evaluate([{'execution_scope':'PIPELINE_VALIDATION_ONLY'}])
 def test_original_heldout_members_unchanged(self):self.assertEqual(read(RUN/'frozen_target_manifest.json')['previous_heldout_unchanged'],read(V11/'development_validation_heldout_split.json')['roles']['heldout_test'])
 def test_all_sources_exact(self):
  for q in lines(RUN/'full_chain_evidence_packets.jsonl'):
   for s in q['steps']:
    self.assertEqual(digest(s['full_source']),s['document_sha256']);self.assertEqual(docid(s['full_source']),s['document_id'])
    if s.get('quote'):self.assertIn(s['quote']['text'],s['full_source'])
 def test_real_dense_regression(self):self.assertEqual(read(RUN/'historical_dense_replay.json')['count'],22)
 def test_scoped_write_boundary(self):
  for p in (QA,ROOT.parent/'HippoRAG2/test.json',RUN/'../other.json'):
   with self.assertRaises(ValueError):scope(p)
 def test_all_python_parses(self):
  for p in CODE.rglob('*.py'):ast.parse(p.read_text(),filename=str(p))
def run():
 stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests));log=stream.getvalue();print(log)
 out={'at':now(),'tests_run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'status':'PASS' if result.wasSuccessful() else 'FAIL','API':0,'test_log':log,'subtests_included':True};put(RUN/'offline_test_results.json',out)
 if not result.wasSuccessful():raise AssertionError('Offline tests failed; see preserved log')
 return out
