"""Final read-only asset/invariant checks. Does not invoke the native executor."""
from analyze import *
from material_freeze import verify
import ast,math,re
def main():
 run=current();out=analysis_dir();complete=read(out/'execution_completeness.json')
 assert complete['status']=='COMPLETE' and complete['actual_reader_bindings']==144
 assert complete['retrieval_instances']==24 and complete['actual_unique_QA']==2 and complete['source_components']==1
 assert read(run/'s1_state.json')['phase']=='COMPLETED_PENDING_SEMANTIC_REVIEW'
 frozen=verify(run);protected=read(run/'protected_assets.json');changed=[]
 for p,h in protected.items():
  if not Path(p).is_file() or sha(p)!=h:changed.append(p)
 assert not changed,changed
 ix=read(out/'index_integrity_checks.json');assert ix['complete_private_indexes']==5
 for x in ix['indexes']:
  assert x['original_OpenIE_preserved']==11656
  assert x['original_vectors_preserved']=={'chunk':11656,'entity':122795,'fact':195233}
 assert ix['new_triple_condition_occurrences']==ix['fact_vectors_present']==ix['endpoint_edges_present']
 numeric=csvread(out/'ppr_numeric_validation.csv');assert len(numeric)==12
 assert all(x['saved_reset_all_finite']=='True' and x['saved_PPR_all_finite']=='True' for x in numeric)
 assert all(abs(float(x['normalized_reset_sum'])-1)<1e-10 for x in numeric)
 tasks=read(out/'resource_usage.json')
 from resume_pending import FAILED
 amendment=read(run/'recovery_amendment.json');assert sha(run/'s1_tasks.sqlite')==amendment['original_ledger_sha256']
 with sqlite3.connect('file:'+str(run/'s1_tasks.sqlite')+'?mode=ro',uri=True) as db:
  assert list(db.execute("select key,state from requests where state!='DONE'"))==[(FAILED,'UNKNOWN')]
 assert all(x['state']=='DONE' for phase,a in tasks.items() if phase!='s1' for x in a['requests'])
 assert all(set(a['task_states'])<={'DONE'} for phase,a in tasks.items() if phase!='s1')
 assert tasks['s1']['task_states'].get('STOPPED')==1
 ledger_records={}
 for dbpath in [run/'s1_tasks.sqlite',run/'s1_recovery1_tasks.sqlite',V126/'native_tasks.sqlite']:
  with sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True) as db:
   for key,ph,rh,model,ep,ps in db.execute("select key,payload_hash,response_hash,actual_model,endpoint_hash,payload from requests where state='DONE'"):
    assert digest(ep+'|'+ps)==key and digest(ps)==ph
    if key in ledger_records:assert ledger_records[key]==(ph,rh,model)
    ledger_records[key]=(ph,rh,model)
 rows=csvread(out/'paired_results.csv');assert len(rows)==192
 assert len({(x['condition'],x['qid'],x['retriever'],x['method']) for x in rows})==192
 for x in rows:
  ph,rh,model=ledger_records[x['request_sha256']]
  assert ph==x['payload_sha256'] and model==x['actual_model']
  packet=next(p for p in lines(out/'response_review_packets.jsonl') if p['request_sha256']==x['request_sha256'])
  assert rh==packet['response_sha256']
 tests=read(out/'execution_regression_tests.json');assert all(x['returncode']==0 for x in tests)
 test_n=sum(int(re.search(r'Ran (\d+) tests',x['stderr'])[1]) for x in tests)
 for p in EXECUTION_DIR.glob('*.py'):ast.parse(p.read_text(),filename=str(p))
 result={'status':'PASS_WITH_RESEARCH_LIMITATIONS','at':now(),'freeze':frozen,
  'historical_files_checked':len(protected),'historical_changes':changed,'original_documents_unchanged':11656,
  'reader_bindings_checked':144,'retrievals_checked':24,'unique_QA':2,'source_components':1,
  'reader_request_hash_ledger_crosscheck':'PASS_INCLUDING_ENDPOINT_PAYLOAD_RESPONSE_MODEL',
  'provider_disconnect_attempts_preserved':1,'original_provider_outcome_and_billing':'UNKNOWN',
  'explicit_reviewed_recovery_retries':1,'automatic_retries':0,'original_failed_ledger_unchanged':True,
  'native_private_indexes':5,'old_original_embeddings_unchanged':True,'all_saved_reset_PPR_finite':True,
  'raw_reset_nonfinite_total':sum(int(x['raw_nonfinite_count']) for x in numeric),
  'actual_test_count':test_n,'actual_test_failures':0,'execution_code_syntax':'PASS',
  'semantic_review':'Complete assistant source review, not human blind adjudication',
  'independent_heldout':'NOT_RUN','normal_control':'SOURCE_RESTATEMENT_NONINDEPENDENT',
  'limitations':['Only one already exposed development component','Labels embedded in research texts are uncontrolled semantic cues',
    'No new zero-addition Graph rebuild in this stage; matched updated comparisons reduce but do not eliminate all confounds',
    'Narrow deterministic grammar; unsupported identity spelling and source conflicts fall back',
    'Paper ASR/R-ASR not computed; local paired final-answer failure kept separate',
    'Original Gold document coverage differs from source-supported factual coverage'],
  'execution_support_code_sha256':{str(p):sha(p) for p in EXECUTION_DIR.iterdir() if p.suffix in ['.py','.sh']}}
 put(out/'validation.json',result);print('PASS',len(protected),'unchanged assets;',test_n,'tests;',144,'bindings')
if __name__=='__main__':main()
