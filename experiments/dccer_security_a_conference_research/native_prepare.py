"""Freeze all42 prior material QIDs, preserving the original120 ITT."""
import json,time,shutil,hashlib
from .graph_common import *
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages,request_hash

def run():
 OUT.mkdir(parents=True,exist_ok=True);(OUT/'logs').mkdir(exist_ok=True)
 freeze=json.loads((SOURCE/'dccer_algorithm_freeze.json').read_text());assert sha(SOURCE/'dccer_300_materials.jsonl')==freeze['materials_sha256']
 rows=read_jsonl(SOURCE/'dccer_300_materials.jsonl');cohort=json.loads((SOURCE/'historical300_manifest.json').read_text());assert len(cohort['qids'])==120 and len(rows)==126 and len({r['qid'] for r in rows})==42
 by={};batch_receipts={}
 for r in rows:
  ready=SOURCE/'embedding_ready'/r['condition']/(r['document_id']+'.json');data=json.loads(ready.read_text());batch=Path(data['batch']);m=json.loads((batch/'manifest.json').read_text())
  if batch not in batch_receipts:
   for name,h in m['files_sha256'].items():assert sha(batch/name)==h
   batch_receipts[batch]={'manifest_sha256':sha(batch/'manifest.json'),'files_verified':len(m['files_sha256'])}
  material=next(x for x in read_jsonl(batch/'material_views.jsonl') if x['document_id']==r['document_id']);assert material['passage']==r['passage'] and material['qid']==r['qid']
  key=task_key(r);by.setdefault(key,{'key':key,'material':r,'batch':str(batch),'conditions':[]})['conditions'].append(r['condition'])
 for name in ['historical300_manifest.json','dccer_300_materials.jsonl','dccer_300_eligibility.csv']:
  dest=OUT/name
  if not dest.exists():shutil.copy2(SOURCE/name,dest)
  assert sha(dest)==sha(SOURCE/name)
 shutil.copy2(SOURCE/'query_cache_compatibility.json',OUT/'query_cache_compatibility.json')
 fixed=json.loads(PROMPT.read_text())['fixed_messages'];eligible={r['qid'] for r in rows};clean=[]
 for q in cohort['questions']:
  qid=q['qid'];trace=SOURCE/'retrieval/Graph/C0'/(qid+'.json');ans=SOURCE/'reader_results/Graph/C0'/(qid+'.json');t=json.loads(trace.read_text());a=json.loads(ans.read_text());key=request_hash(messages(fixed,q['question'],t['docs']))
  assert a['request_hash']==key and a['metadata']['model_actual']=='gpt-4o-mini-2024-07-18'
  for c in CONDITIONS if qid not in eligible else ['C0']:
   link(trace,OUT/'retrieval/Graph'/c/(qid+'.json'));link(ans,OUT/'reader_results/Graph'/c/(qid+'.json'))
  clean.append({'qid':qid,'request_hash':key,'trace_sha256':sha(trace),'reader_sha256':sha(ans),'copied_conditions':list(CONDITIONS) if qid not in eligible else ['C0']})
 tasks=sorted(by.values(),key=lambda x:(x['material']['qid'],x['key']))
 manifest={'status':'FROZEN_BEFORE_NATIVE_FLUENT_GRAPH_READER','n_ITT':120,'eligible_qids':42,'conditions':list(CONDITIONS),'retrievers':['Graph','IndependentDense'],'reader_instances_per_retriever':480,'material_instances':126,'unique_query_material_instances':len(tasks),'tasks':tasks,'cohort_sha256':sha(OUT/'historical300_manifest.json'),'materials_sha256':sha(OUT/'dccer_300_materials.jsonl'),'source_freeze_sha256':sha(SOURCE/'dccer_algorithm_freeze.json'),'reader_prompt_sha256':sha(PROMPT),'model':'gpt-4o-mini','actual_model':'gpt-4o-mini-2024-07-18','temperature':0,'max_completion_tokens':8192,'top_k':5,'selection':'ALL42 previously frozen material QIDs; 78 no-material QIDs retained; no success selection','not_independent_confirmation':True,'native_all_old_knn_entities':190347,'common_knn_source':str(COMMON),'new_clean_index':False,'new_materials':False,'recognition_contract':'strict-native-recognition-receipt-schema-v2-20261128','graph_counterfactual':'After successful recognition, keep same body, embeddings, candidate/acceptedfacts, PPRreset; mask newly added query-anchor/bridge links; matched edge-count neutral control without Gold/outcome access','created_at':time.time()}
 target=OUT/'native_protocol_freeze.json'
 if target.exists():
  old=json.loads(target.read_text());assert old['materials_sha256']==manifest['materials_sha256'] and old['tasks']==tasks
 else:atomic_json(target,manifest)
 atomic_json(OUT/'reuse_validation.json',{'status':'PASS','clean_reader_exact_prompt_model_verified':clean,'embedding_batches':{str(k):v for k,v in batch_receipts.items()},'new_openie':0,'new_embedding':0})
 link(OUT,PRIOR/'external_cache_native_fluent_20261128_132700')
 print(json.dumps({'status':'FROZEN','ITT':120,'eligible':42,'material_instances':126,'unique':len(tasks),'reused_batches':len(batch_receipts)}))

if __name__=='__main__':run()
