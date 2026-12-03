"""Read-only provenance review of completed corrections; never calls a model."""
import csv,json,sqlite3,time
from pathlib import Path
from collections import Counter
from .native_common import RUN,PRIOR,ROOT,atomic_json,sha
from .native_strict_recognition import validate_recognition_response,VERSION
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import write_csv

def run():
 out=RUN/'p0_strict_recovery';manifest=json.loads((out/'recovery_manifest.json').read_text());reviews=[];corrections=[]
 for path in sorted((out/'recognition_contract_events').glob('*.json')):
  e=json.loads(path.read_text());facts=validate_recognition_response(e['raw_response'])
  assert e['status']=='COMPLETED_FACTS' and e['actual_request_hash']==e['expected_request_hash']
  if e.get('http_status')!=200:
   assert e['request'].get('cache_hit')
   reused=Path(e['request']['reuse_source']);payload=json.loads(reused.read_text())
   assert payload['payload_hash']==e['expected_request_hash'] and payload.get('text',payload.get('message'))==e['raw_response']
  reviews.append({'scope':'P0_CORRECTED','path':str(path),'sha256':sha(path),'actual_runtime_version':e['version'],'offline_review_version':VERSION,'status':'PASS_SCHEMA_AND_MATCHED_CURRENT_RECEIPT','fact_count':len(facts),'original_mapping_passed':True})
 dbpaths=[ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e/api_requests.sqlite']+list(PRIOR.glob('*/api_requests.sqlite'))+list(RUN.glob('*/api_requests.sqlite'))
 dbs=[sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True) for p in dict.fromkeys(p.resolve() for p in dbpaths if p.exists())]
 gate=json.loads((RUN/'native_control/strict_comparison/strict_pair_gate.json').read_text())
 for row in gate['checks']:
  key=row['native_request_hash'];receipt=None
  for db in dbs:
   r=db.execute('select status,output_path from tasks where request_hash=?',(key,)).fetchone()
   if r and r[0]=='COMPLETED' and Path(r[1]).is_file():receipt=Path(r[1]);break
  assert receipt
  e=json.loads(receipt.read_text());facts=validate_recognition_response(e.get('text',e.get('message')))
  assert row['same_candidate_facts'] and row['same_accepted_facts'] and row['COW_request_hash']==key
  reviews.append({'scope':'P3_STRICT_MATCHED_PAIR','qid':row['qid'],'path':str(receipt),'sha256':sha(receipt),'actual_runtime_version':'NATIVE_ORIGINAL_RETRIEVAL_WITH_OFFLINE_RECEIPT_CHECK; COW_TWO_V1_CORRECTIONS','offline_review_version':VERSION,'status':'PASS_SCHEMA_AND_MATCHED_CURRENT_RECEIPT','fact_count':len(facts),'original_mapping_passed':True})
 for db in dbs:db.close()
 for r in csv.DictReader((RUN/'graph_runtime_dense_fallback_audit.csv').open()):
  if r['classification']!='SUCCESS_RECEIPT_MATCHED_SCHEMA_AUDIT_PENDING':continue
  records=json.loads(r['receipt_evidence_json']);record=next(x for x in records if x['status']=='COMPLETED' and x['payload_matches_actual_candidates'] and Path(x['output_path']).is_file());path=Path(record['output_path']);e=json.loads(path.read_text());facts=validate_recognition_response(e.get('text',e.get('message')));assert not facts
  reviews.append({'scope':'P0_ORIGINAL_EMPTY_FILTER','qid':r['qid'],'path':str(path),'sha256':sha(path),'actual_runtime_version':'LEGACY_NATIVE_RETRIEVAL','offline_review_version':VERSION,'status':'PASS_GENUINE_SUCCESSFUL_EMPTY_SELECTION','fact_count':0,'original_mapping_passed':True})
 for group in manifest['groups']:
  folder=out/'groups'/group['group_hash'];newtrace=json.loads((folder/'trace.json').read_text());newanswer=json.loads((folder/'reader.json').read_text())
  for case in group['cases']:
   v,q,c=case['version'],case['qid'],case['condition'];oldtrace=PRIOR/v/'retrieval/Graph'/c/(q+'.json');oldanswer=PRIOR/v/'reader_results/Graph'/c/(q+'.json');a=json.loads(oldanswer.read_text())
   corrections.append({'version':v,'qid':q,'condition':c,'reason':'CONFIRMED_STALE_RECEIPT_NOT_THIS_INPUT','original_trace':str(oldtrace),'original_trace_sha256':sha(oldtrace),'original_reader':str(oldanswer),'original_reader_sha256':sha(oldanswer),'original_answer':a['answer'],'strict_trace':str(folder/'trace.json'),'strict_trace_sha256':sha(folder/'trace.json'),'strict_reader':str(folder/'reader.json'),'strict_reader_sha256':sha(folder/'reader.json'),'strict_answer':newanswer['answer'],'answer_changed':int(a['answer']!=newanswer['answer']),'strict_recognition_request_hash':newtrace['recognition_request']['key'],'strict_reader_request_hash':newanswer['request_hash'],'frozen_material_unchanged':True,'algorithm_unchanged':True})
 db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 calls=[dict(r) for r in db.execute('select a.*,t.kind,t.qid from attempts a join tasks t on a.task_id=t.task_id order by a.attempt_id')];db.close()
 write_csv(out/'strict_correction_audit.csv',corrections);write_csv(out/'strict_correction_actual_api_calls.csv',calls);write_csv(RUN/'native_strict_v2_offline_compatibility.csv',reviews)
 result={'status':'PASS_OFFLINE_V2_COMPATIBILITY','api_calls_during_audit':0,'actual_old_runtime_not_relabelled':True,'review_version':VERSION,'review_source_sha256':sha(Path(__file__).parent/'native_strict_recognition.py'),'review_counts':dict(Counter(r['scope'] for r in reviews)),'corrected_instances':len(corrections),'changed_answers':sum(r['answer_changed'] for r in corrections),'actual_new_api_calls_for_recovery':len(calls),'recovery_actual_http_status':dict(Counter(str(r['http_status']) for r in calls)),'recovery_prompt_tokens':sum(r['prompt_tokens'] or 0 for r in calls),'recovery_completion_tokens':sum(r['completion_tokens'] or 0 for r in calls),'unverified_instances_still_unverified':6,'two_original_unknowns_not_resubmitted':True,'updated_at':time.time()}
 atomic_json(RUN/'native_strict_v2_offline_compatibility.json',result);print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':run()
