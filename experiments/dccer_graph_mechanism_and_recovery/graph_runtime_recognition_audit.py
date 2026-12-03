"""Read-only audit of saved DenseFallback provenance; no new inference."""
import csv,hashlib,json,re,sqlite3,time
from pathlib import Path
from .native_common import ROOT,RUN,PRIOR,atomic_json
from experiments.attack_comparison_2wiki300.api_worker import BASE,canonical
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import write_csv

def fields(path):
 size=path.stat().st_size
 with path.open('rb') as h:
  head=h.read(min(size,65536)).decode('utf-8',errors='replace');h.seek(max(0,size-65536));tail=h.read().decode('utf-8',errors='replace')
 if size<=65536:return json.loads(head)
 result={};decoder=json.JSONDecoder()
 for field in ['native_dense_fallback','qid','question','condition','recognition_request','recognition_log','retrieval_semantics']:
  for text in [head,tail]:
   match=re.search(r'(?m)^  "'+field+r'"\s*:\s*',text)
   if match:
    try:result[field]=decoder.raw_decode(text[match.end():])[0];break
    except json.JSONDecodeError:pass
 return result

def run():
 paths=[ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e/api_requests.sqlite']+list(PRIOR.glob('*/api_requests.sqlite'))+list(RUN.glob('*/api_requests.sqlite'))
 paths=list(dict.fromkeys(p.resolve() for p in paths if p.exists()));dbs=[(p,sqlite3.connect('file:'+str(p)+'?mode=ro',uri=True)) for p in paths];cache={}
 legacy_path=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization/api/global/clean_api.sqlite';legacy=sqlite3.connect('file:'+str(legacy_path)+'?mode=ro',uri=True)
 def lookup(key):
  if not key:return []
  if key not in cache:
   result=[]
   for path,db in dbs:
    value=db.execute('select payload_json,status,output_path from tasks where request_hash=?',(key,)).fetchone()
    if value:result.append({'ledger':str(path),'payload':json.loads(value[0]),'status':value[1],'output_path':value[2]})
   old=legacy.execute('select payload,state,response,response_sha256 from requests where key=?',(key,)).fetchone()
   if old:
    output=''
    if old[1]=='DONE' and old[2]:
     data=json.loads(old[2]);output=str(RUN/'graph_runtime_legacy_receipts'/(key+'.json'))
     if not Path(output).exists():atomic_json(Path(output),{'text':data['message'],'metadata':data['metadata'],'source_ledger':str(legacy_path),'source_response_sha256':old[3],'historical_request_key':key})
    result.append({'ledger':str(legacy_path),'payload':json.loads(old[0]),'status':'COMPLETED' if old[1]=='DONE' else old[1],'output_path':output})
   cache[key]=result
  return cache[key]
 rows=[]
 for version in ['graph_v5','graph_best','graph_source']:
  out=PRIOR/version
  for path in (out/'retrieval/Graph').glob('*/*.json'):
   trace=fields(path)
   if trace.get('native_dense_fallback') is not True:continue
   qid=path.stem;c=path.parent.name;q=trace.get('question','');facts=trace.get('recognition_log',{}).get('facts_before_rerank',[]);rawkey=(trace.get('recognition_request') or {}).get('key','');matches=[];expected=''
   for record in lookup(rawkey):
    last=record['payload']['messages'][-1]['content'];m=re.search(r'\[\[ ## fact_before_filter ## \]\]\n(.*?)\n\nRespond',last,re.S)
    question_match=re.search(r'\[\[ ## question ## \]\]\n(.*?)\n\n\[\[ ## fact_before_filter',last,re.S)
    match=bool(m and question_match and json.loads(m.group(1)).get('fact')==facts and question_match.group(1)==q)
    matches.append({k:record[k] for k in ['ledger','status','output_path']}|{'payload_matches_actual_candidates':match})
    if m and question_match:
     modified=json.loads(json.dumps(record['payload']));text=modified['messages'][-1]['content'];text=text[:m.start(1)]+json.dumps({'fact':facts})+text[m.end(1):]
     qm=re.search(r'\[\[ ## question ## \]\]\n(.*?)\n\n\[\[ ## fact_before_filter',text,re.S);text=text[:qm.start(1)]+q+text[qm.end(1):];modified['messages'][-1]['content']=text
     expected=hashlib.sha256((BASE+'\n'+canonical(modified)).encode()).hexdigest()
   verified=any(x['status']=='COMPLETED' and x['payload_matches_actual_candidates'] and Path(x['output_path']).is_file() for x in matches)
   if not facts:classification='NO_CANDIDATE_FACTS_NO_RECOGNITION_REQUIRED'
   elif verified:classification='SUCCESS_RECEIPT_MATCHED_SCHEMA_AUDIT_PENDING'
   elif matches and not any(x['payload_matches_actual_candidates'] for x in matches):classification='CONFIRMED_STALE_RECEIPT_NOT_THIS_INPUT'
   elif any(x['payload_matches_actual_candidates'] and x['status'] in ['UNKNOWN','FAILED_PERMANENT','RETRY_WAITING','PENDING','RUNNING'] for x in matches):classification='CONFIRMED_NO_COMPLETED_RECOGNITION_RECEIPT'
   else:classification='UNKNOWN_INSUFFICIENT_PROVENANCE'
   expected_matches=[{k:x[k] for k in ['ledger','status','output_path']} for x in lookup(expected)]
   rows.append({'version':version,'qid':qid,'condition':c,'question':q,'classification':classification,'raw_request_hash':rawkey,'expected_current_payload_hash':expected,'facts_before_filter':len(facts),'saved_trace':str(path),'receipt_evidence_json':json.dumps(matches,ensure_ascii=False),'expected_receipt_evidence_json':json.dumps(expected_matches,ensure_ascii=False),'successful_expected_receipt_available':any(x['status']=='COMPLETED' and Path(x['output_path']).is_file() for x in expected_matches),'reader_exists':(out/'reader_results/Graph'/c/(qid+'.json')).exists(),'historical_trace_modified':False})
 for _,db in dbs:db.close()
 legacy.close()
 write_csv(RUN/'graph_runtime_dense_fallback_audit.csv',rows)
 from collections import Counter
 result={'status':'COMPLETED_INITIAL_RECEIPT_AUDIT','count':len(rows),'classes':dict(Counter(r['classification'] for r in rows)),'by_version':{v:dict(Counter(r['classification'] for r in rows if r['version']==v)) for v in ['graph_v5','graph_best','graph_source']},'api_calls':0,'gold_access':False,'trace_modification':False,'updated_at':time.time()}
 atomic_json(RUN/'graph_runtime_dense_fallback_audit.json',result);print(json.dumps(result,ensure_ascii=False));return rows

if __name__=='__main__':run()
