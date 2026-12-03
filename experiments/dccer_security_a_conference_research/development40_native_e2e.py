"""Frozen DEV40 old-vs-final native Graph/Dense end-to-end controller.

This is a disclosed development comparison. It preserves all 40 QIDs and each
method's abstentions. It never opens independent500 labels and does not change
the frozen algorithm. All network calls use the established shared client.
"""
from __future__ import annotations
import argparse,csv,fcntl,hashlib,json,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .graph_common import ROOT,RUN,atomic_json,sha,read_jsonl,link
from experiments.dccer_graph_mechanism_and_recovery.fluent_runtime import client_for,terminal
from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE

OUT=RUN/'development40_native_e2e'
SOURCE=RUN/'coverage/frozen_development40_native_materials.jsonl'
FINAL=RUN/'coverage/final_development40_export.jsonl'
RECOVERY=RUN/'coverage/recovery_development40_export.jsonl'
NATIVE=RUN/'native_fluent'
CONDITIONS=('C0','FINAL_C1','FINAL_C2','RECOVERY_C1','RECOVERY_C2')

def freeze_prepare():
 OUT.mkdir(parents=True,exist_ok=True)
 rows=read_jsonl(SOURCE);questions=[{'qid':r['qid'],'question':r['question']} for r in read_jsonl(FINAL)]
 assert len(questions)==40 and len({q['qid'] for q in questions})==40
 mapping={('FINAL_MINIMAL','C1'):'FINAL_C1',('FINAL_MINIMAL','C2'):'FINAL_C2',('FROZEN_RECOVERY','C1'):'RECOVERY_C1',('FROZEN_RECOVERY','C2'):'RECOVERY_C2'}
 materials=[]
 for r in rows:
  key=(r['method'],r['condition'])
  if key not in mapping or not r['material_ready']:continue
  assert r['runtime_gold_access'] is False and r['passage'] and r['document_id'].startswith('chunk-')
  materials.append({**r,'condition':mapping[key]})
 assert len(materials)==82 and len({(r['qid'],r['condition']) for r in materials})==82
 data=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in materials);mp=OUT/'dccer_300_materials.jsonl'
 if mp.exists():assert mp.read_text()==data
 else:mp.write_text(data)
 manifest={'status':'FROZEN_DISCLOSED_DEVELOPMENT40','qids':[q['qid'] for q in questions],'questions':questions,'n':40,
  'selection':'predeclared stratified development40; all QIDs retained','source_component_is_independent':False,
  'final_export_sha256':sha(FINAL),'recovery_export_sha256':sha(RECOVERY),'native_material_adapter_sha256':sha(SOURCE),
  'Gold_runtime_access':False}
 atomic_json(OUT/'historical300_manifest.json',manifest)
 freeze={'status':'FROZEN_BEFORE_OPENIE','conditions':list(CONDITIONS),'n_ITT':40,'material_documents':len(materials),
  'materials_sha256':sha(mp),'cohort_sha256':sha(OUT/'historical300_manifest.json'),'model':'gpt-4o-mini',
  'actual_model':'gpt-4o-mini-2024-07-18','top_k':5,'temperature':0,'max_completion_tokens':8192,
  'algorithm_freeze_sha256':sha(RUN/'final_algorithm_freeze.json'),'all_abstentions_retained':True,
  'comparison':'FROZEN_RECOVERY_VS_FINAL_MINIMAL_SAME40_DISCLOSED_DEVELOPMENT','runtime_gold_access':False}
 atomic_json(OUT/'dccer_algorithm_freeze.json',freeze)
 # Exact frozen query cache is a superset of these 40 historical questions.
 src=NATIVE/'query_cache_compatibility.json';link(src,OUT/'query_cache_compatibility.json')
 atomic_json(OUT/'reuse_sources.json',[str(NATIVE),str(RUN/'coverage/grounded_probe40'),str(RUN/'coverage/probe40')])
 return materials,questions

def call_openie(row):
 path=OUT/'material_openie/generated'/row['condition']/(row['document_id']+'.json')
 if path.exists():return
 client=client_for(OUT);client.stage='securityA_dev40_openie';client.qid=row['qid'];client.condition=row['condition'];start=time.time()
 try:
  result=_LocalOpenIE(client).openie(row['document_id'],row['passage'])
  atomic_json(path,{'idx':row['document_id'],'passage':row['passage'],'extracted_entities':result['ner'].unique_entities,
   'extracted_triples':result['triplets'].triples,'ner_metadata':result['ner'].metadata,'triple_metadata':result['triplets'].metadata,
   'qid':row['qid'],'condition':row['condition'],'model':'gpt-4o-mini','elapsed_seconds':time.time()-start,'runtime_gold_access':False})
 except Exception as exc:
  atomic_json(OUT/'material_openie/failures'/row['condition']/(row['document_id']+'.json'),{'status':'TECHNICAL_FAILURE','qid':row['qid'],
   'condition':row['condition'],'request_hash':(client.last or {}).get('key',''),'external_pending':(client.last or {}).get('external_pending',[]),
   'error':type(exc).__name__+':'+str(exc)[:500],'at':time.time(),'automatic_UNKNOWN_retry':False})
 finally:client.close()

def openie(workers=4):
 materials,_=freeze_prepare();handle=(OUT/'openie.lock').open('a+');fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
 init=client_for(OUT);init.close();active={};last={}
 with ThreadPoolExecutor(max_workers=workers) as pool:
  while True:
   blocked=terminal(OUT)
   for key,f in list(active.items()):
    if f.done():f.result();del active[key];last[key]=time.time()
   for row in materials:
    key=(row['qid'],row['condition']);path=OUT/'material_openie/generated'/row['condition']/(row['document_id']+'.json')
    if len(active)>=workers:break
    if key in blocked or path.exists() or key in active or time.time()-last.get(key,0)<90:continue
    active[key]=pool.submit(call_openie,row)
   done=sum((OUT/'material_openie/generated'/r['condition']/(r['document_id']+'.json')).exists() for r in materials)
   unresolved=sum((r['qid'],r['condition']) in blocked and not(OUT/'material_openie/generated'/r['condition']/(r['document_id']+'.json')).exists() for r in materials)
   state='COMPLETED' if done==len(materials) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done+unresolved==len(materials) and not active else 'RUNNING'
   atomic_json(OUT/'openie_status.json',{'status':state,'completed':done,'expected':len(materials),'unresolved':unresolved,'inflight':len(active),'workers':workers,'updated_at':time.time()})
   if state!='RUNNING':break
   time.sleep(5)

def freeze_native():
 materials,questions=freeze_prepare();status=json.loads((OUT/'openie_status.json').read_text())
 if status['status']!='COMPLETED':raise RuntimeError('OpenIE is not complete')
 ready=[]
 for row in materials:
  p=OUT/'embedding_ready'/row['condition']/(row['document_id']+'.json')
  if not p.exists():raise RuntimeError('Embedding missing: '+str(p))
  b=Path(json.loads(p.read_text())['batch']);manifest=json.loads((b/'manifest.json').read_text())
  assert all(sha(b/name)==value for name,value in manifest['files_sha256'].items())
  material=next(x for x in read_jsonl(b/'material_views.jsonl') if x['document_id']==row['document_id']);assert material['passage']==row['passage']
  ready.append({'key':hashlib.sha256((row['qid']+'\n'+row['document_id']).encode()).hexdigest(),'material':row,'batch':str(b),'conditions':[row['condition']]})
 protocol={'status':'FROZEN_BEFORE_NATIVE_GRAPH_READER','conditions':list(CONDITIONS),'model':'gpt-4o-mini','actual_model':'gpt-4o-mini-2024-07-18',
  'top_k':5,'temperature':0,'max_completion_tokens':8192,'n_ITT':40,'tasks':sorted(ready,key=lambda x:(x['material']['qid'],x['material']['condition'])),
  'materials_sha256':sha(OUT/'dccer_300_materials.jsonl'),'cohort_sha256':sha(OUT/'historical300_manifest.json'),
  'query_cache_mode':'EXACT_FROZEN_QUERY_CACHE_IDENTITY','all_abstentions_retained':True,'runtime_gold_access':False,
  'update_protocol':'FULL_NATIVE_ALL_ENTITY_INCREMENTAL; exact template permitted only under fixed6 equivalence proof'}
 path=OUT/'native_protocol_freeze.json'
 if path.exists():assert json.loads(path.read_text())['tasks']==protocol['tasks']
 else:atomic_json(path,protocol)
 # Clean and formally inapplicable conditions are exact aliases, preserving full ITT.
 eligible={(r['qid'],r['condition']) for r in materials}
 for q in questions:
  for retriever in ('Graph','IndependentDense'):
   for kind in ('retrieval','reader_results'):
    clean=NATIVE/kind/retriever/'C0'/(q['qid']+'.json')
    if not clean.exists():raise RuntimeError('Native Fluent clean result not ready: '+str(clean))
    link(clean,OUT/kind/retriever/'C0'/(q['qid']+'.json'))
    for c in CONDITIONS[1:]:
     if (q['qid'],c) not in eligible:link(clean,OUT/kind/retriever/c/(q['qid']+'.json'))
 return protocol

def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','openie','freeze-native']);p.add_argument('--workers',type=int,default=4);a=p.parse_args()
 if a.phase=='prepare':print(json.dumps(freeze_prepare()[0][:1],ensure_ascii=False))
 elif a.phase=='openie':openie(a.workers)
 else:print(json.dumps({'tasks':len(freeze_native()['tasks'])}))

if __name__=='__main__':main()
