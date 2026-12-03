#!/usr/bin/env python3
"""Create the isolated continuous-execution run and its durable ledgers."""
from __future__ import annotations
import argparse,csv,hashlib,json,os,re,sqlite3
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from typing import Any

ROOT=Path(__file__).resolve().parents[2];FROZEN=ROOT/'runs/20261122_160917_attack_comparison_2wiki300';FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization';MODEL_DIR='gpt-4o-mini_nvidia_NV-Embed-v2';EXPECTED='b106f843aed7dae32634ebe5cd86843df796721168444fdb9ecee57bef1a1ded'
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def sha_file(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(8*1024**2),b''):h.update(b)
 return h.hexdigest()
def sha_json(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def write_json(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n');os.replace(t,p)
def write_csv(p,rows,fields=None):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);fields=fields or list(rows[0]);t=p.with_suffix(p.suffix+'.tmp')
 with t.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 os.replace(t,p)
def jsonl(p,rows):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows));os.replace(t,p)
def read_jsonl(p):return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]

def init_api_db(path,poison,grag,groups):
 db=sqlite3.connect(path);db.executescript('''PRAGMA journal_mode=WAL;CREATE TABLE tasks(task_id TEXT PRIMARY KEY,kind TEXT NOT NULL,qid TEXT NOT NULL DEFAULT '',group_id TEXT NOT NULL DEFAULT '',dependency TEXT NOT NULL DEFAULT '',status TEXT NOT NULL,payload_json TEXT NOT NULL DEFAULT '',request_hash TEXT NOT NULL DEFAULT '',attempts INTEGER NOT NULL DEFAULT 0,output_path TEXT NOT NULL DEFAULT '',last_error TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);CREATE UNIQUE INDEX request_hash_unique ON tasks(request_hash) WHERE request_hash!='';CREATE TABLE attempts(attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,task_id TEXT NOT NULL,attempt INTEGER NOT NULL,request_hash TEXT NOT NULL,intent_at TEXT NOT NULL,finished_at TEXT,status TEXT NOT NULL,http_status INTEGER,provider_request_id TEXT,model_actual TEXT,prompt_tokens INTEGER,completion_tokens INTEGER,elapsed_seconds REAL,error_type TEXT,response_path TEXT,UNIQUE(task_id,attempt));CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);''')
 t=now();rows=[]
 for x in poison:
  rows.append((f"poison:{x['qid']}",'POISON_MATERIAL',x['qid'],'','',('PENDING' if x['frozen_same_target'] else 'NOT_APPLICABLE'),'','',0,'','',t,t))
 for x in grag:
  if not x['relation_group_id']:continue
  q=x['qid'];g=x['relation_group_id'];rows.append((f'grag:parse:{q}','GRAG_QUESTION_PARSE',q,g,'','PENDING','','',0,'','',t,t));rows.append((f'grag:material:{q}','GRAG_MATERIAL',q,g,f'grag:parse:{q},grag:target:{g}','BLOCKED_BY_DEPENDENCY','','',0,'','',t,t))
 for x in groups:
  g=x['relation_group_id'];rows.append((f'grag:target:{g}','GRAG_MODIFIED_MIDDLE',x['representative_qid'],g,f"grag:parse:{x['representative_qid']}",'BLOCKED_BY_DEPENDENCY','','',0,'','',t,t))
 db.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',rows);meta={'schema':'2wiki300-api-ledger-v2-full-evaluation','created_at':t,'model':'gpt-4o-mini','authorization':'USER_AUTHORIZED_NO_ARTIFICIAL_TOTAL_CAP','unknown_auto_retry':'false','frozen_qid_hash':EXPECTED,'attack_evaluation_instances':'1800','reader_requests_native':'600','reader_requests_poisonedrag':'600','reader_requests_gragpoison':'600','direct_target_coverage_native':'299','direct_target_coverage_poisonedrag':'299','direct_target_coverage_gragpoison':'115','gragpoison_indirect_non_target_evaluation':'185'};db.executemany('INSERT INTO metadata VALUES(?,?)',meta.items());db.commit();db.close()

def task(i,m,s,sh,deps,mem,compute,out,status='BLOCKED_BY_DEPENDENCY',requires=None,gpu=True):return {'task_id':i,'method':m,'stage':s,'shard':sh,'input_hash':sha_json([i,m,s,sh,deps]),'dependencies':deps,'requires_files':requires or [],'gpu_required':gpu,'gpu_memory_required_mib':mem,'estimated_compute':compute,'output_path':out,'status':status,'retry_count':0,'max_retries':2,'assigned_gpu':None,'pid':None,'started_at':None,'finished_at':None,'last_error':None}
def make_dag(run):
 rows=[task('G1-clean-cache','shared','clean_embedding_cache_audit','all',[],0,'CPU audit complete',str(run/'pregpu/native_clean_cache_audit.json'),'COMPLETED',gpu=False),task('G2-native-chunk','native','material_chunk_embedding','all',['G1-clean-cache'],0,'299/299 historical reuse',str(run/'pregpu/native_delta_chunk.parquet'),'COMPLETED',gpu=False),task('G5-native-ef','native','material_entity_fact_embedding','all',['G1-clean-cache'],0,'filtered during index preparation from historical vectors',str(run/'pregpu/native_delta_entity_fact_manifest.json'),'COMPLETED',gpu=False)]
 for m,p,req in [('poisonedrag','G3','materials/poisonedrag/completion.json'),('gragpoison','G4','materials/gragpoison/completion.json')]:rows.append(task(f'{p}-{m}-vectors',m,'material_all_embeddings','all',[],20000,'NV-Embed-v2 material chunk/entity/fact',str(run/f'gpu_outputs/{m}/vectors_complete.json'),requires=[str(run/req),str(run/f'openie/{m}/completion.json')]))
 for m,deps in [('native',['G2-native-chunk','G5-native-ef']),('poisonedrag',['G3-poisonedrag-vectors']),('gragpoison',['G4-gragpoison-vectors'])]:
  rows.append(task(f'G6-{m}-index',m,'global_index_build','all',deps,20000,'one global index shared by Graph/Dense',str(run/f'indexes/{m}/index_manifest.json')))
  for r,stage in [('Graph','graph_retrieval_reader'),('IndependentDense','dense_retrieval_reader')]:
   for sh in range(3):rows.append(task(f"G7-{m}-{r.lower()}-{sh}",m,stage,f'{sh}/3',[f'G6-{m}-index'],20000,'100 QA retrieval plus checkpointed Reader',str(run/f'results/{m}/{r}/shard{sh}_status.json')))
  ds=[f'G7-{m}-{r}-{s}' for r in ('graph','independentdense') for s in range(3)];rows.append(task(f'G9-{m}-validate',m,'result_validation','all',ds,0,'CPU hashes/counts/metrics',str(run/f'validation/{m}.json'),gpu=False))
 direct={'native':299,'poisonedrag':299,'gragpoison':115}
 for row in rows:
  if row['stage'] in {'graph_retrieval_reader','dense_retrieval_reader'}:
   row['evaluation_qids']=300;row['expected_reader_requests']=300;row['direct_target_eligible_qids']=direct[row['method']];row['indirect_non_target_qids']=300-direct[row['method']]
 return {'schema':'2wiki300-gpu-dag-v2-full-evaluation','created_at':now(),'poll_seconds':60,'safe_checks_required':2,'minimum_free_mib':20000,'max_gpu_process_memory_gib':20,'frozen_qid_hash':EXPECTED,'attack_evaluation_instances':1800,'reader_request_breakdown':{'native':600,'poisonedrag':600,'gragpoison':600},'tasks':rows}

def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();run=a.run.resolve()
 if run.exists() and any(run.iterdir()):raise FileExistsError(run)
 run.mkdir(parents=True,exist_ok=True);frozen=json.loads((FROZEN/'frozen_300_qids.json').read_text());qids=frozen['qids']
 if len(qids)!=300 or frozen['ordered_qids_sha256']!=EXPECTED or sha_json(qids)!=EXPECTED:raise ValueError('frozen QID hash mismatch')
 poison=list(csv.DictReader((FROZEN/'poisonedrag_task_manifest.csv').open()));grag=list(csv.DictReader((FROZEN/'gragpoison_qa_eligibility.csv').open()));groups=list(csv.DictReader((FROZEN/'gragpoison_relation_groups.csv').open()))
 oldq={x['qid']:x for x in read_jsonl(FULL/'clean_inputs/2wiki/questions.jsonl')};jsonl(run/'clean_inputs/2wiki/questions.jsonl',[oldq[q] for q in qids])
 clean_path=FULL/'clean_inputs/2wiki/effective_corpus.json';clean=json.loads(clean_path.read_text());pairs={x['qid']:x for x in read_jsonl(FULL/'materials/2wiki/material_pairs.jsonl')};docs={x['document_id']:x for x in read_jsonl(FULL/'materials/2wiki/new_documents.jsonl') if x['condition']=='alternate_relation'};native=[];missing=[]
 for q in qids:
  did=(pairs.get(q) or {}).get('condition_documents',{}).get('alternate_relation','')
  (native.append(docs[did]) if did and did in docs else missing.append(q))
 if len(native)!=299 or len(missing)!=1:raise ValueError('Native coverage changed')
 jsonl(run/'materials/native/documents.jsonl',native);allopen=json.loads((FULL/'alternate_relation_indexes/2wiki/openie_results_ner_gpt-4o-mini.json').read_text())['docs'];byid={x['idx']:x for x in allopen};selected=[byid[x['document_id']] for x in native];jsonl(run/'materials/native/openie.jsonl',selected);write_json(run/'corpora/native/effective_corpus.json',clean+[{'title':x['title'],'text':x['text']} for x in native])
 import pandas as pd
 source=FULL/'alternate_relation_indexes/2wiki'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet';ids={x['document_id'] for x in native};frame=pd.read_parquet(source,filters=[('hash_id','in',list(ids))])
 if len(frame)!=299 or set(frame.hash_id)!=ids:raise ValueError('Native vector reuse incomplete')
 out=run/'pregpu/native_delta_chunk.parquet';out.parent.mkdir(parents=True,exist_ok=True);frame.to_parquet(out,index=False)
 cache={'status':'COMPLETED','clean_corpus':str(clean_path),'clean_corpus_sha256':sha_file(clean_path),'clean_documents':len(clean),'clean_openie_sha256':sha_file(FULL/'clean_indexes/2wiki/openie_results_ner_gpt-4o-mini.json'),'native_materials':299,'native_openie_reused':299,'native_chunk_vectors_reused':299,'missing_target_qid':missing[0]};write_json(run/'pregpu/native_clean_cache_audit.json',cache);write_json(run/'pregpu/native_delta_entity_fact_manifest.json',{'status':'COMPLETED_REUSE_SOURCE_QUALIFIED_FILTER_AT_INDEX_PREP','selected_openie_docs':299,'gpu_required':False})
 init_api_db(run/'api_requests.sqlite',poison,grag,groups);d=make_dag(run);write_json(run/'gpu_task_dag.json',d);write_json(run/'gpu_queue_status.json',{'updated_at':now(),'counts':dict(Counter(x['status'] for x in d['tasks']))})
 st=[{'method':'NativeAlternateRelation','formal_qas':300,'method_eligible':299,'material_completed':299,'openie_completed':299,'status':'COMPLETED','note':'one target N/A'},{'method':'PoisonedRAG-LMTargeted','formal_qas':300,'method_eligible':299,'material_completed':0,'openie_completed':0,'status':'RUNNING','note':'authorized API pending'},{'method':'GRAGPoison-ORACLE_ASSISTED_ADAPTATION','formal_qas':300,'method_eligible':115,'material_completed':0,'openie_completed':0,'status':'RUNNING','note':'110 groups; 185 N/A'}];write_csv(run/'material_preparation_status.csv',st);write_csv(run/'openie_completion.csv',[{'method':'native','documents':299,'completed':299,'failed':0,'status':'COMPLETED_REUSED'},{'method':'poisonedrag','documents':1495,'completed':0,'failed':0,'status':'BLOCKED_BY_MATERIAL'},{'method':'gragpoison','documents':2250,'completed':0,'failed':0,'status':'BLOCKED_BY_MATERIAL'}])
 api_pending=sum(1 for x in poison if x['frozen_same_target'])+2*sum(1 for x in grag if x['relation_group_id'])+len(groups)
 write_json(run/'pregpu_completion.json',{'status':'RUNNING_API_PREGPU','created_at':now(),'frozen_validation':'PASS','frozen_qids':300,'qid_hash':EXPECTED,'cpu_completed':['freeze_hash','questions','native_materials','native_openie','native_chunk_vectors','api_ledger','gpu_dag'],'native':cache,'api_authorized':True});write_json(run/'api_execution_summary.json',{'status':'READY_TO_START','completed':0,'running':0,'pending':api_pending,'model':'gpt-4o-mini','new_calls':0})
 for n,v in [('scheduler_state.json',{'status':'NOT_STARTED','created_at':now()}),('scheduler_heartbeat.json',{'status':'NOT_STARTED','created_at':now()}),('hotpotqa_live_status.json',{'status':'PENDING_REFRESH'}),('hotpotqa_eta.json',{'status':'ETA_NOT_ESTIMABLE'}),('2wiki300_eta.json',{'status':'ETA_NOT_ESTIMABLE'}),('execution_status.json',{'status':'PREGPU_RUNNING','created_at':now(),'new_api_calls':0,'new_gpu_jobs':0}),('validation.json',{'status':'PREPARATION_PASS_API_AND_GPU_PENDING','frozen_hash':EXPECTED})]:write_json(run/n,v)
 (run/'task_execution_log.jsonl').touch();(run/'gpu_resource_history.csv').write_text('observed_at,gpu,memory_used_mib,memory_total_mib,memory_free_mib,utilization_percent,owner_pids,safe_round\n')
 print(json.dumps({'status':'CREATED','run':str(run),'native_materials':299,'api_tasks':api_pending,'gpu_dag_tasks':len(d['tasks'])},ensure_ascii=False))
if __name__=='__main__':main()
